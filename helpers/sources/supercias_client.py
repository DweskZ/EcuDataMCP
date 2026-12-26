"""Client for the Superintendencia de Compañías, Valores y Seguros company registry.

Supercías publishes the full "Directorio de Companias" (226k+ companies) as a
single static Excel export, refreshed daily, with no auth or pagination
needed:
https://mercadodevalores.supercias.gob.ec/reportes/excel/directorio_companias.xlsx

That file (~35 MB) can't be parsed with openpyxl's normal `read_only=True`
streaming mode: the worksheet's `<dimension>` tag is wrong (it declares only
"A1" even though the sheet has 226k+ rows), which makes openpyxl's read-only
iterator stop after a single row. A full (non-read-only) load works but takes
roughly a minute for a file this size. Instead, `_parse_xlsx` streams the
worksheet XML directly with `ElementTree.iterparse`, which is correct
regardless of the bad dimension tag and several times faster.

The export also has a few title/metadata rows (report name, row count,
generation timestamp) before the real header row, so the header is detected
by content — a row containing both "RUC" and "NOMBRE" once normalized — not
assumed to be a fixed row number. The worksheet path itself is resolved from
`xl/workbook.xml`'s sheet relationships rather than assumed to be
`sheet1.xml`, so an export that ever gains a second/leading sheet doesn't
silently get parsed against the wrong one.

The parsed table lives in a SQLite file, `data_dir()/supercias_directorio.sqlite3`,
not in memory: 230k rows of 25 text columns took ~400 MB as Python tuples,
and ~630 MB during a refresh, when the old and new tables coexisted -- more
than a 512 MB host has. The export is streamed row by row into a new file
that replaces the old one only once complete (`_build_directory`), so queries
keep reading the previous copy during a refresh and after a failed one.

The download itself took ~90 s on 2026-10-07 and the load ~30 s more, longer
than MCP clients wait for one tool call, so both run as a background task
(`_download_task`): a cold call waits `_INLINE_WAIT_SECONDS`, then asks the
caller to retry while the task continues. A saved copy is reused across
processes (every stdio session is a new one); past `_DISK_MAX_AGE_SECONDS` it
is still served, with its date, while a refresh runs, so a Supercías outage
doesn't take the tools down with it.

The same host also publishes a second, much smaller export: the registry of
firms/individuals authorized to act as external auditors (~190 KB / 1,447
rows). Same title-rows-before-header quirk, same parsing approach, but a
different id column ("IDENTIFICACION" instead of "RUC") — see
`_fetch_auditores`/`search_auditores`/`get_auditor_info` below. Small enough
that no memory tradeoff worth documenting applies to it.
"""

from __future__ import annotations

import asyncio
import io
import itertools
import json
import logging
import os
import re
import sqlite3
import time
import zipfile
from collections.abc import Iterator
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
from typing import IO, Any
from xml.etree import ElementTree as ET

import httpx

from helpers.cache import TtlCache
from helpers.geo_proxy import unreachable_hint
from helpers.http_client import base_client
from helpers.logging import MAIN_LOGGER_NAME
from helpers.paths import data_dir
from helpers.sources.supercias_financials_build import _replace_with_retry
from helpers.text_utils import strip_accents as _strip
from helpers.tls import should_retry_insecure

logger = logging.getLogger(MAIN_LOGGER_NAME)

_EXCEL_URL = "https://mercadodevalores.supercias.gob.ec/reportes/excel/directorio_companias.xlsx"
# Connecting takes well under a second when the host is reachable; from a
# network it drops (Render, 2026-10-07) only a timeout ends the attempt, so
# keep that short instead of letting it run to the 90 s read timeout.
_DOWNLOAD_TIMEOUT = httpx.Timeout(90.0, connect=15.0)
# A cold call waits this long for the background download before asking the
# caller to retry, staying under the ~60 s MCP clients allow a tool call.
_INLINE_WAIT_SECONDS = 30.0
# Supercías regenerates the export daily; past this age the saved copy is
# still served, but a refresh is started.
_DISK_MAX_AGE_SECONDS = 12 * 3600
# The real file is ~35 MB; this is a safety ceiling, not the expected size.
_MAX_DOWNLOAD_BYTES = 80 * 1024 * 1024
_HEADER_SCAN_LIMIT = 20
_NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
_REL_NS = "{http://schemas.openxmlformats.org/package/2006/relationships}"
_R_NS = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"

# Bump when the layout of the directory's SQLite file changes: older files are
# rebuilt instead of read.
_DIRECTORY_SCHEMA = 1
_DIRECTORY_BATCH = 2000
# With an old copy to serve, a failed refresh is retried at most this often
# instead of on every query.
_REFRESH_RETRY_SECONDS = 3600
_last_refresh_at = 0.0
_download_task: asyncio.Task | None = None
# When the export behind the last answer was downloaded (epoch seconds).
_directory_saved_at: float | None = None


class DirectorioEnDescarga(Exception):
    """The directory export is still downloading in the background."""


class RucAmbiguo(ValueError):
    """One RUC belongs to several companies in the directory."""


def _normalize_header(header: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", _strip(header)).strip("_")


def _col_index(ref: str) -> int:
    """Convert a cell reference like 'AC12' to a 0-based column index."""
    letters = "".join(c for c in ref if c.isalpha())
    idx = 0
    for c in letters:
        idx = idx * 26 + (ord(c.upper()) - ord("A") + 1)
    return idx - 1


def _first_worksheet_path(z: zipfile.ZipFile) -> str:
    """Resolve the first sheet listed in xl/workbook.xml via its relationship.

    Not assumed to be "xl/worksheets/sheet1.xml": that's true for the current
    export, but only because of how its generator happens to lay out the zip,
    not because OOXML guarantees it. Reading the actual sheet ->
    relationship -> target mapping means an export that gains a second or
    reordered sheet still resolves to the right one instead of silently
    parsing the wrong worksheet.
    """
    try:
        with z.open("xl/workbook.xml") as f:
            wb_root = ET.parse(f).getroot()
        sheet_elem = wb_root.find(f"{_NS}sheets/{_NS}sheet")
        if sheet_elem is None:
            raise ValueError("xl/workbook.xml no declara ninguna hoja")
        r_id = sheet_elem.get(f"{_R_NS}id")

        with z.open("xl/_rels/workbook.xml.rels") as f:
            rels_root = ET.parse(f).getroot()
        for rel in rels_root.findall(f"{_REL_NS}Relationship"):
            if rel.get("Id") == r_id:
                target = rel.get("Target") or ""
                # OPC relationship targets are either package-root-relative
                # ("/xl/worksheets/sheet1.xml", seen from openpyxl) or
                # relative to the referencing part's directory
                # ("worksheets/sheet1.xml", relative to "xl/" since this
                # relates from xl/workbook.xml — seen in the real Supercías
                # export).
                if target.startswith("/"):
                    return target.lstrip("/")
                return f"xl/{target}"
        raise ValueError(f"No se encontró la relación '{r_id}' de la primera hoja")
    except KeyError as exc:
        raise ValueError(
            "El export de Supercías no tiene la estructura OOXML esperada "
            "(falta xl/workbook.xml o xl/_rels/workbook.xml.rels)"
        ) from exc


def _iter_children(f: IO[bytes], parent_tag: str, tag: str) -> Iterator[ET.Element]:
    """Stream the `tag` children of `parent_tag`, dropping each once consumed.

    Clearing only the child would leave its empty element attached to the
    parent: over a million of them in this export.
    """
    parent: ET.Element | None = None
    for event, elem in ET.iterparse(f, events=("start", "end")):
        if event == "start":
            if elem.tag == _NS + parent_tag:
                parent = elem
        elif elem.tag == _NS + tag:
            yield elem
            if parent is not None:
                parent.clear()


def _read_shared_strings(z: zipfile.ZipFile) -> list[str]:
    # Present when strings are stored by index (the real Supercías export);
    # absent for writers that use inline strings instead (e.g. some openpyxl
    # configurations, including this project's own test fixtures).
    if "xl/sharedStrings.xml" not in z.namelist():
        return []
    shared: list[str] = []
    with z.open("xl/sharedStrings.xml") as f:
        for elem in _iter_children(f, "sst", "si"):
            texts = elem.findall(f".//{_NS}t")
            shared.append("".join(t.text or "" for t in texts))
    return shared


def _row_cells(elem: ET.Element, shared: list[str]) -> dict[int, str]:
    cells: dict[int, str] = {}
    for c in elem.findall(_NS + "c"):
        ref = c.get("r")
        if not ref:
            continue
        cell_type = c.get("t")
        if cell_type == "inlineStr":
            inline = c.find(_NS + "is")
            if inline is None:
                continue
            texts = inline.findall(f".//{_NS}t")
            cells[_col_index(ref)] = "".join(t.text or "" for t in texts)
            continue
        v = c.find(_NS + "v")
        if v is None or v.text is None:
            continue
        val = v.text
        if cell_type == "s":
            val = shared[int(val)]
        cells[_col_index(ref)] = val
    return cells


def _iter_xlsx(source: IO[bytes] | Path, header_markers: tuple[str, ...]) -> Iterator[tuple]:
    """Stream a Supercías Excel export: the header fields first, then each row.

    `header_markers` are the normalized column names used to detect which
    scanned row is the real header — every Supercías export has a few
    title/metadata rows before it. Different reports use different id
    columns (the company directory has "RUC", the external-auditors report
    has "IDENTIFICACION" instead), so this isn't hardcoded to one report.

    Raises after the last row if any row was wider than the header, so a
    caller must exhaust it before trusting what it read.
    """
    with zipfile.ZipFile(source) as z:
        shared = _read_shared_strings(z)
        sheet_path = _first_worksheet_path(z)
        fields: tuple[str, ...] | None = None
        scanned = 0
        max_seen_col = -1
        header_label = "/".join(m.upper() for m in header_markers)
        with z.open(sheet_path) as f:
            for elem in _iter_children(f, "sheetData", "row"):
                cells = _row_cells(elem, shared)
                row_max = max(cells, default=-1)
                max_seen_col = max(max_seen_col, row_max)
                if fields is None:
                    scanned += 1
                    if scanned > _HEADER_SCAN_LIMIT:
                        raise ValueError(
                            f"No se encontró la fila de encabezado ({header_label}) "
                            "en el reporte de Supercías"
                        )
                    candidate = tuple(
                        _normalize_header(cells.get(i, "")) for i in range(row_max + 1)
                    )
                    if all(marker in candidate for marker in header_markers):
                        fields = candidate
                        yield fields
                    continue
                yield tuple(cells.get(i, "") for i in range(len(fields)))
        if fields is None:
            raise ValueError(
                f"No se encontró la fila de encabezado ({header_label}) en el reporte de Supercías"
            )
        if max_seen_col >= len(fields):
            # A data row has a cell past the last column the header row
            # produced — the header itself must be missing trailing
            # columns (most likely a blank header cell dropped entirely
            # from the row's XML rather than an empty string). Fail loudly
            # instead of silently truncating every row to fewer columns
            # than the file actually has.
            raise ValueError(
                f"El reporte de Supercías tiene datos en la columna "
                f"{max_seen_col + 1}, más allá de las {len(fields)} columnas "
                "detectadas en el encabezado; el encabezado parece estar "
                "incompleto"
            )


def _parse_xlsx(
    raw: bytes, header_markers: tuple[str, ...] = ("ruc", "nombre")
) -> tuple[tuple[str, ...], list[tuple[str, ...]]]:
    """Parse a small Supercías export into (fields, rows), all in memory."""
    fields, *rows = _iter_xlsx(io.BytesIO(raw), header_markers)
    return fields, rows


async def _download_once(url: str, verify: bool = True) -> bytes:
    async with (
        base_client(
            url,
            # The unverified retry stays on the original host: a redirect would
            # otherwise be followed to any host without certificate checks.
            follow_redirects=verify,
            timeout=_DOWNLOAD_TIMEOUT,
            verify=verify,
        ) as session,
        session.stream("GET", url) as resp,
    ):
        resp.raise_for_status()
        chunks: list[bytes] = []
        total = 0
        async for chunk in resp.aiter_bytes(chunk_size=256 * 1024):
            chunks.append(chunk)
            total += len(chunk)
            if total > _MAX_DOWNLOAD_BYTES:
                raise ValueError(
                    f"El export de Supercías superó el límite de "
                    f"{_MAX_DOWNLOAD_BYTES // (1024 * 1024)} MB; se abortó la descarga"
                )
    return b"".join(chunks)


async def _download_full(url: str) -> bytes:
    try:
        try:
            return await _download_once(url)
        except httpx.ConnectError as exc:
            if not should_retry_insecure(exc, url):
                raise
            logger.warning(
                "Fallo la verificación TLS para %s (¿certificado de Supercías con "
                "problemas?); reintentando sin verificación",
                url,
            )
            return await _download_once(url, verify=False)
    except httpx.HTTPStatusError:
        # Already actionable: the message carries the URL and status code.
        raise
    except httpx.RequestError as exc:
        # A bare ConnectTimeout stringifies to "", so the tool layer reported
        # an empty error. Name the host and failure kind; Supercías' export
        # hosts drop connections from outside the region instead of answering.
        raise RuntimeError(
            f"No se pudo conectar a {httpx.URL(url).host} ({type(exc).__name__}). "
            + unreachable_hint(url)
        ) from exc


def _directory_path() -> Path:
    return data_dir() / "supercias_directorio.sqlite3"


def _legacy_directory_path() -> Path:
    """The raw export earlier versions saved and re-parsed in every process."""
    return data_dir() / "supercias_directorio.xlsx"


def directory_status() -> dict[str, str]:
    """Download date of the export being served, plus a warning if it is old.

    A copy past `_DISK_MAX_AGE_SECONDS` keeps being served while Supercías is
    down, for as long as that lasts, so the answer has to carry its date.
    """
    if _directory_saved_at is None:
        return {}
    fecha = datetime.fromtimestamp(_directory_saved_at, UTC).isoformat(timespec="seconds")
    status = {"directorio_descargado_en": fecha}
    age = time.time() - _directory_saved_at
    if age > _DISK_MAX_AGE_SECONDS:
        antiguedad = f"{age / 86400:.0f} días" if age >= 2 * 86400 else f"{age / 3600:.0f} horas"
        aviso = (
            f"Copia guardada del directorio, descargada el {fecha} (hace {antiguedad}); "
            "puede no reflejar cambios posteriores."
        )
        task = _download_task
        if task is not None and task.done() and not task.cancelled() and task.exception():
            aviso += f" El último intento de actualizarla falló: {task.exception()}"
        status["aviso"] = aviso
    return status


def _build_directory(export: Path, saved_at: float) -> None:
    """Stream the export into a new SQLite file, then swap it in.

    A broken export raises before the swap, so it never replaces a good copy.
    """
    path = _directory_path()
    # Per process: two servers can share the data directory.
    building = path.with_name(f"{path.name}.{os.getpid()}.building")
    building.unlink(missing_ok=True)
    try:
        with closing(sqlite3.connect(building)) as conn:
            # A half-written file is discarded, so there is nothing to recover.
            conn.execute("PRAGMA journal_mode = OFF")
            conn.execute("PRAGMA synchronous = OFF")
            rows = _iter_xlsx(export, ("ruc", "nombre"))
            fields = next(rows)
            ruc, expediente = fields.index("ruc"), fields.index("expediente")
            # Accent-free copies of the searched columns.
            searched = [fields.index(name) for name in ("nombre", "provincia", "situacion_legal")]
            # Columns go by position; their names come from the file.
            columns = [f"c{i}" for i in range(len(fields))]
            conn.execute(
                f"CREATE TABLE companias (id INTEGER PRIMARY KEY, {', '.join(columns)}, "
                "n_nombre, n_provincia, n_situacion)"
            )
            marks = ", ".join("?" for _ in range(len(fields) + 3))
            insert = f"INSERT INTO companias VALUES (NULL, {marks})"
            total = 0
            while batch := [
                (*row, *(_strip(row[i]) for i in searched))
                for row in itertools.islice(rows, _DIRECTORY_BATCH)
            ]:
                conn.executemany(insert, batch)
                total += len(batch)
            if not total:
                raise ValueError("El directorio de Supercías vino sin compañías")
            conn.execute(f"CREATE INDEX idx_ruc ON companias(c{ruc})")
            conn.execute(f"CREATE INDEX idx_expediente ON companias(c{expediente})")
            conn.execute("CREATE TABLE meta (campos TEXT, descargado REAL)")
            conn.execute("INSERT INTO meta VALUES (?, ?)", (json.dumps(fields), saved_at))
            conn.execute(f"PRAGMA user_version = {_DIRECTORY_SCHEMA}")
            conn.commit()
        _replace_with_retry(building, path)
    finally:
        building.unlink(missing_ok=True)
    logger.info("Directorio de Supercías cargado: %d compañías", total)


def _connect_directory() -> sqlite3.Connection:
    return sqlite3.connect(f"{_directory_path().as_uri()}?mode=ro", uri=True)


def _directory_date() -> float | None:
    """Download time of the saved directory; None if there is no usable one."""
    if not _directory_path().is_file():
        return None
    try:
        with closing(_connect_directory()) as conn:
            if conn.execute("PRAGMA user_version").fetchone()[0] != _DIRECTORY_SCHEMA:
                return None
            return conn.execute("SELECT descargado FROM meta").fetchone()[0]
    except sqlite3.DatabaseError:
        logger.exception("Copia guardada del directorio de Supercías ilegible; se reconstruye")
        return None


def _convert_legacy_directory() -> bool:
    """Load the .xlsx an earlier version saved, so an upgrade needs no download."""
    legacy = _legacy_directory_path()
    if _directory_path().is_file() or not legacy.is_file():
        return False
    try:
        _build_directory(legacy, legacy.stat().st_mtime)
    except (OSError, ValueError, zipfile.BadZipFile, ET.ParseError):
        logger.exception("Copia guardada del directorio de Supercías ilegible; se descarta")
        return False
    finally:
        legacy.unlink(missing_ok=True)
    return True


def _save_directory(raw: bytes) -> None:
    export = _directory_path().with_name(f"supercias_directorio.{os.getpid()}.part")
    export.parent.mkdir(parents=True, exist_ok=True)
    try:
        export.write_bytes(raw)
        _build_directory(export, time.time())
    finally:
        export.unlink(missing_ok=True)
    _legacy_directory_path().unlink(missing_ok=True)


async def _download_directory() -> None:
    # Loading is CPU-bound and takes ~30 s; inline it would block the event
    # loop for every other request.
    if await asyncio.to_thread(_convert_legacy_directory):
        return
    logger.info("Descargando el directorio de Supercías (~37 MB)")
    await asyncio.to_thread(_save_directory, await _download_full(_EXCEL_URL))


def _log_download_outcome(task: asyncio.Task) -> None:
    # Retrieving the exception here also keeps asyncio from warning that it
    # was never retrieved when no caller is waiting any more.
    if not task.cancelled() and task.exception() is not None:
        logger.error("Fallo la descarga del directorio de Supercías: %s", task.exception())


def _start_download() -> asyncio.Task:
    global _download_task, _last_refresh_at
    if _download_task is None or _download_task.done():
        _last_refresh_at = time.time()
        _download_task = asyncio.create_task(_download_directory())
        _download_task.add_done_callback(_log_download_outcome)
    return _download_task


async def _ensure_directory() -> None:
    """Return once there is a directory to query, starting a refresh if it is old."""
    saved_at = await asyncio.to_thread(_directory_date)
    if saved_at is not None:
        now = time.time()
        if (
            now - saved_at > _DISK_MAX_AGE_SECONDS
            and now - _last_refresh_at > _REFRESH_RETRY_SECONDS
        ):
            _start_download()
        return

    task = _start_download()
    done, _ = await asyncio.wait({task}, timeout=_INLINE_WAIT_SECONDS)
    if not done:
        raise DirectorioEnDescarga(
            "El directorio de Supercías (~37 MB) se está descargando en segundo "
            "plano; suele tardar 1-2 minutos. Reintenta la consulta en un momento."
        )
    task.result()


def _directory_meta(conn: sqlite3.Connection) -> tuple[tuple[str, ...], str]:
    """(fields, their SQL column list), noting the date of the copy being read."""
    global _directory_saved_at
    campos, _directory_saved_at = conn.execute("SELECT campos, descargado FROM meta").fetchone()
    fields = tuple(json.loads(campos))
    return fields, ", ".join(f"c{i}" for i in range(len(fields)))


def _companias_by(field: str, value: str) -> list[dict[str, str]]:
    with closing(_connect_directory()) as conn:
        fields, columns = _directory_meta(conn)
        cur = conn.execute(
            f"SELECT {columns} FROM companias WHERE c{fields.index(field)} = ? ORDER BY id",
            (value,),
        )
        return [_row_to_dict(fields, row) for row in cur]


def _name_words(query: str) -> list[str]:
    """Words of a normalized query, written as in a name without its dots."""
    # "S.A." and "SA" are the same company form, and the commas are the user's.
    words = [word.replace(".", "").strip(",;") for word in query.split()]
    return [word for word in words if word]


def _query_companias(
    query: str, provincia: str, situacion_legal: str, limit: int, offset: int
) -> tuple[int, list[dict[str, str]]]:
    q = " ".join(_strip(query).split())
    prov = " ".join(_strip(provincia).split())
    situ = _strip(situacion_legal).strip()
    with closing(_connect_directory()) as conn:
        fields, columns = _directory_meta(conn)
        clauses: list[str] = []
        params: list[Any] = []
        order, order_params = "id", []
        if q:
            # Every word, in any order: the registry writes "S.A." where people
            # type "SA", and names carry connectors people leave out.
            name = "replace(n_nombre, '.', '')"
            words = _name_words(q)
            by_name = " AND ".join(f"instr({name}, ?)" for _ in words) or "0"
            clauses.append(f"(({by_name}) OR instr(c{fields.index('ruc')}, ?))")
            params += [*words, q]
            # Names with the words together, as typed, go first.
            order, order_params = f"instr({name}, ?) = 0, id", [" ".join(words)]
        if prov:
            clauses.append("instr(n_provincia, ?)")
            params.append(prov)
        if situ:
            # Few distinct statuses, so match those once instead of every row.
            pattern = re.compile(rf"\b{re.escape(situ)}")
            situaciones = [
                s
                for (s,) in conn.execute("SELECT DISTINCT n_situacion FROM companias")
                if pattern.search(s)
            ]
            clauses.append(f"n_situacion IN ({', '.join('?' for _ in situaciones)})")
            params += situaciones
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        total = conn.execute(f"SELECT COUNT(*) FROM companias {where}", params).fetchone()[0]
        cur = conn.execute(
            f"SELECT {columns} FROM companias {where} ORDER BY {order} LIMIT ? OFFSET ?",
            (*params, *order_params, limit, offset),
        )
        return total, [_row_to_dict(fields, row) for row in cur]


def _row_to_dict(fields: tuple[str, ...], row: tuple[str, ...]) -> dict[str, str]:
    return dict(zip(fields, row, strict=True))


async def search_companias(
    query: str = "",
    provincia: str = "",
    situacion_legal: str = "",
    limit: int = 20,
    offset: int = 0,
) -> dict[str, Any]:
    """
    Search the saved copy of the Supercías company directory.

    Args:
        query: Words that must all appear in the company name, in any order
            (accents and dots ignored), or a RUC.
        provincia: Optional substring filter on province (accent-insensitive).
        situacion_legal: Optional filter on legal status, matched from the
            start of a word: "activa" must not return "INACTIVA" companies.
        limit: Max results returned.
        offset: Pagination offset over the matched set.
    """
    await _ensure_directory()
    total, companias = await asyncio.to_thread(
        _query_companias, query, provincia, situacion_legal, limit, offset
    )
    return {
        "total": total,
        "offset": offset,
        "source": "Superintendencia de Compañías, Valores y Seguros — Directorio de Companias",
        "url_fuente": _EXCEL_URL,
        **directory_status(),
        "companias": companias,
    }


async def get_compania_by_ruc(ruc: str) -> dict[str, str] | None:
    """Look up a single company by exact RUC match.

    Raises RucAmbiguo, listing the candidates, when several companies share it.
    """
    ruc = (ruc or "").strip()
    if not ruc:
        return None  # thousands of companies have no RUC yet
    await _ensure_directory()
    matches = await asyncio.to_thread(_companias_by, "ruc", ruc)
    if not matches:
        return None
    if len(matches) > 1:
        candidatos = "; ".join(
            f"expediente {c['expediente']} ({c['nombre']}, {c['situacion_legal']})" for c in matches
        )
        raise RucAmbiguo(
            f"El RUC '{ruc}' corresponde a varias compañías en Supercías: {candidatos}. "
            f"Usa search_companias(query='{ruc}') para ver el registro de cada una."
        )
    return matches[0]


async def get_compania_by_expediente(expediente: str) -> dict[str, str] | None:
    """Look up a single company by exact expediente match.

    search_companias's free-text query only matches name/RUC, not
    expediente, so it cannot be used as a substitute for this -- a caller
    that tried `search_companias(query=str(expediente))` would silently
    get no match for almost every real expediente.
    """
    expediente = (expediente or "").strip()
    if not expediente:
        return None
    await _ensure_directory()
    matches = await asyncio.to_thread(_companias_by, "expediente", expediente)
    return matches[0] if matches else None


# Separate, much smaller export (~190 KB / 1,447 rows vs. ~35 MB / 226k) --
# the registry of firms/individuals authorized to act as external auditors
# in Ecuador. Same host, same title-rows-before-header quirk, but its id
# column is "IDENTIFICACION" rather than "RUC", so it needs its own header
# markers when calling the shared _parse_xlsx.
_AUDITORES_EXCEL_URL = (
    "https://mercadodevalores.supercias.gob.ec/reportes/excel/auditores_externos.xlsx"
)
_auditores_cache = TtlCache(ttl_seconds=21600.0, max_entries=1)
_auditores_fetch_lock = asyncio.Lock()

_identificacion_index_state: tuple[list[tuple[str, ...]], dict[str, tuple[str, ...]]] | None = None


async def _fetch_auditores() -> tuple[tuple[str, ...], list[tuple[str, ...]], list[str], list[str]]:
    """Return (fields, rows, normalized_names, normalized_provincias), from cache or fresh."""
    cached = _auditores_cache.get("auditores")
    if cached is not None:
        return cached

    async with _auditores_fetch_lock:
        cached = _auditores_cache.get("auditores")
        if cached is not None:
            return cached

        logger.info("Descargando y parseando el listado de auditores externos de Supercías")
        try:
            raw = await _download_full(_AUDITORES_EXCEL_URL)
            fields, rows = _parse_xlsx(raw, header_markers=("identificacion", "nombre"))
        except Exception:
            logger.exception("Fallo al descargar/parsear el listado de auditores externos")
            raise

        nombre_pos = fields.index("nombre")
        provincia_pos = fields.index("provincia")
        normalized_names = [_strip(row[nombre_pos]) for row in rows]
        normalized_provincias = [_strip(row[provincia_pos]) for row in rows]

        bundle = (fields, rows, normalized_names, normalized_provincias)
        _auditores_cache.set("auditores", bundle)
        logger.info("Listado de auditores externos cargado: %d registros", len(rows))
        return bundle


def _identificacion_index_for(
    fields: tuple[str, ...], rows: list[tuple[str, ...]]
) -> dict[str, tuple[str, ...]]:
    """Build (and cache, by identity of `rows`) the identificación -> row lookup."""
    global _identificacion_index_state
    if _identificacion_index_state is not None and _identificacion_index_state[0] is rows:
        return _identificacion_index_state[1]

    id_pos = fields.index("identificacion")
    index: dict[str, tuple[str, ...]] = {}
    for row in rows:
        identificacion = row[id_pos]
        if identificacion:
            index[identificacion] = row
    _identificacion_index_state = (rows, index)
    return index


async def search_auditores(
    query: str = "",
    provincia: str = "",
    limit: int = 20,
    offset: int = 0,
) -> dict[str, Any]:
    """
    Search the Supercías external-auditors registry client-side.

    Args:
        query: Words that must all appear in the auditor name, in any order
            (accents and dots ignored), or an identificación (RUC/cédula).
        provincia: Optional substring filter on province (accent-insensitive).
        limit: Max results returned.
        offset: Pagination offset over the matched set.
    """
    fields, rows, normalized_names, normalized_provincias = await _fetch_auditores()
    id_pos = fields.index("identificacion")

    q = " ".join(_strip(query).split())
    words = _name_words(q)
    prov = " ".join(_strip(provincia).split())

    matched: list[int] = []
    for i, row in enumerate(rows):
        name = normalized_names[i].replace(".", "")
        by_name = bool(words) and all(word in name for word in words)
        if q and not by_name and q not in row[id_pos]:
            continue
        if prov and prov not in normalized_provincias[i]:
            continue
        matched.append(i)

    page = matched[offset : offset + limit]
    return {
        "total": len(matched),
        "offset": offset,
        "source": (
            "Superintendencia de Compañías, Valores y Seguros — Listado de Auditores Externos"
        ),
        "url_fuente": _AUDITORES_EXCEL_URL,
        "auditores": [_row_to_dict(fields, rows[i]) for i in page],
    }


async def get_auditor_info(identificacion: str) -> dict[str, str] | None:
    """Look up a single external auditor by exact identificación (RUC/cédula) match."""
    fields, rows, *_ = await _fetch_auditores()
    id_index = _identificacion_index_for(fields, rows)
    row = id_index.get((identificacion or "").strip())
    if row is None:
        return None
    return _row_to_dict(fields, row)
