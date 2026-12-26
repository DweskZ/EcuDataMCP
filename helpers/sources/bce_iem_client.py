"""Client for the BCE's *Información Estadística Mensual* (IEM).

The BCEData API is excellent for a compact set of ready-made time series.
IEM is different: its monthly bulletin pages link to dozens of individual
XLSX tables, including detailed cuts that do not appear in BCEData.  This
module indexes those links live; it deliberately does not guess file paths
from a bulletin number because the BCE occasionally points a new bulletin at
the previous month's directory.

The parsing, extraction, preview and audit code lives in helpers/sources/bce_iem/;
this module keeps the caches, locks and fetch orchestration and re-exports
those names, so existing imports and monkeypatch targets keep working.
"""

from __future__ import annotations

import asyncio
import hashlib
import io
import json
import logging
import os
import re
import zipfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from helpers.cache import TtlCache
from helpers.csv_reader import download_bytes
from helpers.logging import MAIN_LOGGER_NAME
from helpers.paths import data_dir
from helpers.sources.bce_client import raise_if_rejected
from helpers.sources.bce_iem.audit import (  # noqa: F401 -- re-exported
    _HASH_CONCURRENCY,
    _MAX_HASH_FILES,
    _hash_url,
    hash_catalog_tables,
)
from helpers.sources.bce_iem.legacy import (  # noqa: F401 -- re-exported
    _LEGACY_FRAMESET_LINK_RE,
    _LEGACY_FRAMESET_SECTION_RE,
    _LEGACY_FRAMESET_TITLE_RE,
    _LEGACY_XLS_MEMBER_RE,
    _MAX_FRAMESET_CELL_CHARS,
    _expand_table_grid,
    _fetch_legacy_frameset_tables,
    _legacy_frameset_table_id,
    _legacy_table_id,
    _TableGridParser,
)
from helpers.sources.bce_iem.pages import (  # noqa: F401 -- re-exported
    _BULLETIN_RE,
    _LINK_RE,
    _TABLE_RE,
    _TAG_RE,
    _WS_RE,
    IEM_ARCHIVE_URL,
    IEM_INDEX_URL,
    IEM_LATEST_PUBLICATIONS_URL,
    _clean,
    _merge_bulletins,
    _parse_bulletins,
    _parse_complete_files,
    _parse_tables,
    _section_before,
)
from helpers.sources.bce_iem.series import (  # noqa: F401 -- re-exported
    _FOOTNOTE_RE,
    _HEADER_JOINER,
    _HEADER_MARKER_RE,
    _MAX_HEADER_ROWS,
    _MIN_YEAR,
    _MONTH_RANGE_RE,
    _PERIOD_HEADER_TOKENS,
    _YEAR_ONLY_RE,
    _cell,
    _clean_header_part,
    _collect_blocks,
    _column_letter,
    _extract_long_table,
    _extract_matrix_series,
    _extract_wide_series,
    _flatten_headers,
    _is_number,
    _is_subheader_row,
    _max_year,
    _month_name,
    _month_range,
    _period_bounds,
    _period_columns,
    _period_in_bounds,
    _period_key,
    _period_key_unbounded,
    _selected_columns,
    _sheet_heading,
    _trim_trailing_blanks,
    _year,
    _year_only,
)
from helpers.sources.bce_iem.workbook import (  # noqa: F401 -- re-exported
    _inspect_frameset_table,
    _inspect_legacy_xls,
    _inspect_worksheet_rows,
    _inspect_xlsx,
    _open_legacy_zip_member,
    _XlsSheetAdapter,
    load_workbook,
)
from helpers.text_utils import strip_accents as _strip

logger = logging.getLogger(MAIN_LOGGER_NAME)

_SOURCE_NAME = "Banco Central del Ecuador — Información Estadística Mensual"
_DEFAULT_CATALOG_DIR = data_dir() / "iem_catalog_snapshots"
_catalog_cache = TtlCache(ttl_seconds=86400.0, max_entries=1, persist="bce_iem_catalog")
_bulletins_cache = TtlCache(ttl_seconds=86400.0, max_entries=1, persist="bce_iem_bulletins")

# Bulletin sources that failed on the most recent reconciliation.
_last_bulletin_failures: list[str] = []

_bulletin_tables_cache = TtlCache(ttl_seconds=86400.0, max_entries=512)

# Legacy bulletin ZIPs (pre-Oct-2016) are fetched whole -- both to list their
# members (building the table catalog) and later to read one member's bytes.
# Caching avoids a second ~1-2 MB download for the very common "list, then
# read one of the tables just listed" sequence.
_zip_bytes_cache = TtlCache(ttl_seconds=86400.0, max_entries=16)

_fetch_lock = asyncio.Lock()

# Keyed per bulletin number so concurrent historical fetches (bounded by
# _HISTORY_CONCURRENCY below) actually run in parallel instead of serializing
# on one shared lock. Safe to populate via plain dict access -- asyncio is
# single-threaded and no await happens between the get and the set.
_bulletin_fetch_locks: dict[int, asyncio.Lock] = {}

_HISTORY_CONCURRENCY = 12


class _SinTablasError(ValueError):
    """The bulletin page was read and lists no individual tables."""


AVISO_BOLETIN_PARCIAL = (
    "No respondieron todas las páginas del BCE que listan los boletines IEM; "
    "puede existir un boletín más reciente que el usado aquí."
)

# Caps the fan-out for an unbounded historico=True search (no desde_anio/
# hasta_anio): otherwise every bulletin the IEM index has ever listed would
# be fetched in one call. ~5 years of monthly bulletins.
_MAX_HISTORICAL_BULLETINS = 60
# desde_anio=1 used to lift the cap and read every bulletin ever published.
_MAX_RANGE_BULLETINS = 120


def _bulletin_lock(key: int) -> asyncio.Lock:
    lock = _bulletin_fetch_locks.get(key)
    if lock is None:
        lock = asyncio.Lock()
        _bulletin_fetch_locks[key] = lock
    return lock


def _bulletin_diagnostics(bulletins: list[dict[str, Any]]) -> dict[str, Any]:
    """Summarize the discovered archive without pretending numbers are dates."""
    numbers = sorted({int(item["numero"]) for item in bulletins})
    gaps = [number for number in range(numbers[0], numbers[-1] + 1) if number not in numbers]
    return {
        "boletines_descubiertos": len(numbers),
        "primer_boletin": numbers[0] if numbers else None,
        "ultimo_boletin": numbers[-1] if numbers else None,
        "numeros_faltantes": gaps,
        # Sources that failed while reconciling the bulletin list (see
        # _fetch_bulletins); non-empty means the newest bulletin may be missing.
        "fuentes_fallidas": list(_last_bulletin_failures),
    }


async def _fetch_catalog() -> dict[str, Any]:
    """Fresh fetch, or the last good copy when the source fails (see TtlCache.serve_stale)."""
    try:
        return await _fetch_catalog_fresh()
    except Exception as exc:
        stale = _catalog_cache.serve_stale("catalog", exc)
        if stale is None:
            raise
        return stale


async def _fetch_catalog_fresh() -> dict[str, Any]:
    """Fetch the current bulletin catalogue (the cheap/default path)."""
    cached = _catalog_cache.get("catalog")
    if cached is not None:
        return cached
    bulletins = await _fetch_bulletins()
    bulletin = bulletins[0]
    tables = await _fetch_tables_for_bulletin(bulletin)
    # An unset bulletin cache means the list is partial (a source failed) or
    # stale, so the newest bulletin may be missing: answer with this catalog,
    # but don't pin it for 24 h.
    complete = _bulletins_cache.get("bulletins") is not None
    return _catalog_result(bulletin, tables, cache=complete, **_bulletin_diagnostics(bulletins))


async def _fetch_bulletins() -> list[dict[str, Any]]:
    """Fresh fetch, or the last good copy when the source fails (see TtlCache.serve_stale)."""
    try:
        return await _fetch_bulletins_fresh()
    except Exception as exc:
        stale = _bulletins_cache.serve_stale("bulletins", exc)
        if stale is None:
            raise
        global _last_bulletin_failures
        _last_bulletin_failures = ["indice_iem"]
        return stale


async def _fetch_bulletins_fresh() -> list[dict[str, Any]]:
    cached = _bulletins_cache.get("bulletins")
    if cached is not None:
        return cached

    async with _fetch_lock:
        cached = _bulletins_cache.get("bulletins")
        if cached is not None:
            return cached

        raw_index, truncated = await download_bytes(IEM_INDEX_URL)
        if truncated:
            raise ValueError("El índice IEM del BCE superó el límite de descarga")
        index_bulletins = _parse_bulletins(raw_index.decode("utf-8", errors="replace"))
        latest_bulletins: list[dict[str, Any]] = []
        archive_bulletins: list[dict[str, Any]] = []
        failed_sources: list[str] = []
        try:
            raw_latest, latest_truncated = await download_bytes(IEM_LATEST_PUBLICATIONS_URL)
            raise_if_rejected(raw_latest)
            if latest_truncated:
                failed_sources.append("ultimas_publicaciones")
            else:
                latest_bulletins = _parse_bulletins(raw_latest.decode("utf-8", errors="replace"))
        except Exception as exc:
            # Keep the historical index as a safe fallback if the publications
            # page is temporarily unavailable or changes its markup.
            failed_sources.append("ultimas_publicaciones")
            logger.warning("No se pudo reconciliar Últimas publicaciones del BCE: %s", exc)
        try:
            raw_archive, archive_truncated = await download_bytes(IEM_ARCHIVE_URL)
            raise_if_rejected(raw_archive)
            if archive_truncated:
                failed_sources.append("archivo_historico")
            else:
                archive_bulletins = _parse_bulletins(raw_archive.decode("utf-8", errors="replace"))
        except Exception as exc:
            # The older archive is supplementary: preserve the current index
            # when it is temporarily unavailable or its WordPress markup moves.
            failed_sources.append("archivo_historico")
            logger.warning("No se pudo cargar el archivo histórico IEM del BCE: %s", exc)
        bulletins = _merge_bulletins(latest_bulletins, index_bulletins, archive_bulletins)
        if not bulletins:
            raise ValueError("No se encontraron boletines IEM en el índice del BCE")
        global _last_bulletin_failures
        _last_bulletin_failures = failed_sources
        # A list reconciled without one of its sources may be missing the
        # newest bulletin: serve it now, but don't pin it for 24 h -- the
        # next call retries the failed source.
        if not failed_sources:
            _bulletins_cache.set("bulletins", bulletins)
        return bulletins


async def _download_zip_cached(url: str) -> bytes:
    cached = _zip_bytes_cache.get(url)
    if cached is not None:
        return cached
    raw, truncated = await download_bytes(url)
    if truncated:
        raise ValueError("El ZIP del boletín IEM superó el límite de descarga")
    _zip_bytes_cache.set(url, raw)
    return raw


async def _fetch_legacy_zip_tables(
    bulletin: dict[str, Any], zip_info: dict[str, Any]
) -> list[dict[str, Any]]:
    """Build a table catalog for a bulletin whose page has no individual
    XLSX links, from the bulk ZIP's own member list instead."""
    raw = await _download_zip_cached(zip_info["url"])
    try:
        archive = zipfile.ZipFile(io.BytesIO(raw))
    except zipfile.BadZipFile as exc:
        raise ValueError(
            f"El ZIP del boletín IEM {bulletin['numero']} no es un archivo válido"
        ) from exc
    tables: list[dict[str, Any]] = []
    for name in archive.namelist():
        if not _LEGACY_XLS_MEMBER_RE.search(name):
            continue
        tables.append(
            {
                "table_id": _legacy_table_id(name),
                "titulo": name,
                "seccion": "",
                "url": zip_info["url"],
                "zip_member": name,
                "formato_origen": "xls_legado_zip",
                "boletin_numero": bulletin["numero"],
                "boletin_mes": bulletin["mes"],
                "boletin_anio": bulletin["anio"],
                "boletin_url": bulletin["url"],
                "catalogado_en": datetime.now(UTC).isoformat(),
            }
        )
    return tables


async def _fetch_tables_for_bulletin(bulletin: dict[str, Any]) -> list[dict[str, Any]]:
    key = bulletin["numero"]
    cached = _bulletin_tables_cache.get(key)
    if cached is not None:
        return cached

    async with _bulletin_lock(key):
        cached = _bulletin_tables_cache.get(key)
        if cached is not None:
            return cached

        raw_bulletin, truncated = await download_bytes(bulletin["url"])
        if truncated:
            raise ValueError("La página del boletín IEM superó el límite de descarga")
        raise_if_rejected(raw_bulletin)
        html = raw_bulletin.decode("utf-8", errors="replace")
        bulletin["archivos_completos"] = _parse_complete_files(html, bulletin)
        tables = _parse_tables(html, bulletin)
        if not tables:
            zip_info = next((f for f in bulletin["archivos_completos"] if f["tipo"] == "zip"), None)
            if zip_info is not None:
                tables = await _fetch_legacy_zip_tables(bulletin, zip_info)
        if not tables:
            tables = await _fetch_legacy_frameset_tables(bulletin, html)
        if not tables:
            raise _SinTablasError(
                f"El boletín IEM {bulletin['numero']} no expuso tablas XLSX individuales"
            )
        _bulletin_tables_cache.set(key, tables)
        return tables


def _build_catalog(
    bulletin: dict[str, Any], tables: list[dict[str, Any]], **extra: Any
) -> dict[str, Any]:
    return {
        "source": _SOURCE_NAME,
        "url_fuente": IEM_INDEX_URL,
        "boletin": bulletin,
        "catalogado_en": datetime.now(UTC).isoformat(),
        **extra,
        "total_tablas": len(tables),
        "tablas": tables,
    }


def _catalog_result(
    bulletin: dict[str, Any], tables: list[dict[str, Any]], *, cache: bool = True, **extra: Any
) -> dict[str, Any]:
    result = _build_catalog(bulletin, tables, **extra)
    if cache:
        _catalog_cache.set("catalog", result)
    logger.info("IEM BCE indexado: boletín %d, %d tablas", bulletin["numero"], len(tables))
    return result


def _iem_catalog_dir() -> Path:
    configured = os.getenv("IEM_CATALOG_DIR", "").strip()
    return Path(configured) if configured else _DEFAULT_CATALOG_DIR


def persist_catalog(catalog: dict[str, Any]) -> dict[str, Any]:
    """Persist a complete IEM catalog atomically for later inspection."""
    directory = _iem_catalog_dir()
    directory.mkdir(parents=True, exist_ok=True)
    now = datetime.now(UTC)
    stamp = re.sub(r"[^0-9A-Za-z_.-]+", "-", now.isoformat()).strip("-")
    payload = {
        **catalog,
        "persistido_en": now.isoformat(),
        "catalogo_id": stamp,
    }
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True, indent=2).encode("utf-8")
    path = directory / f"catalog-{stamp}.json"
    temporary = directory / f".{path.name}.tmp"
    temporary.write_bytes(raw)
    temporary.replace(path)
    latest = directory / "latest.json"
    temporary_latest = directory / ".latest.json.tmp"
    temporary_latest.write_bytes(raw)
    temporary_latest.replace(latest)
    return {"directorio": str(directory), "archivo": str(path)}


def _within_years(bulletin: dict[str, Any], desde_anio: int, hasta_anio: int) -> bool:
    return (not desde_anio or bulletin["anio"] >= desde_anio) and (
        not hasta_anio or bulletin["anio"] <= hasta_anio
    )


async def _fetch_historical_tables(
    bulletins: list[dict[str, Any]],
    desde_anio: int,
    hasta_anio: int,
    todos: bool = False,
    fallidos: list[int] | None = None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], int, int]:
    """Fetch tables for the newest bulletins in range.

    Returns (tables, selected_bulletins, loaded_count, omitted_count).
    ``bulletins`` is newest-first, so the caps keep the most recent ones.
    ``todos`` lifts them; only the operator's audit script asks for it.
    ``fallidos`` collects the numbers of the bulletins that could not be read,
    as opposed to those that were read and list no tables.
    """
    selected_bulletins = [
        bulletin for bulletin in bulletins if _within_years(bulletin, desde_anio, hasta_anio)
    ]
    if not selected_bulletins:
        raise ValueError("No hay boletines IEM en el rango solicitado")
    in_range = len(selected_bulletins)
    if not todos:
        bounded = desde_anio or hasta_anio
        cap = _MAX_RANGE_BULLETINS if bounded else _MAX_HISTORICAL_BULLETINS
        selected_bulletins = selected_bulletins[:cap]

    semaphore = asyncio.Semaphore(_HISTORY_CONCURRENCY)

    async def fetch(bulletin: dict[str, Any]) -> list[dict[str, Any]]:
        async with semaphore:
            return await _fetch_tables_for_bulletin(bulletin)

    batches = await asyncio.gather(*(fetch(b) for b in selected_bulletins), return_exceptions=True)
    tables: list[dict[str, Any]] = []
    loaded = 0
    failed: list[int] = []
    for bulletin, batch in zip(selected_bulletins, batches, strict=True):
        if isinstance(batch, BaseException):
            logger.warning(
                "No se pudo indexar el boletín IEM %d: %s",
                bulletin["numero"],
                batch,
            )
            if not isinstance(batch, _SinTablasError):
                failed.append(bulletin["numero"])
            continue
        loaded += 1
        tables.extend(batch)
    if fallidos is not None:
        fallidos.extend(failed)
    if not tables:
        if failed:
            raise ValueError(
                f"No se pudieron leer {len(failed)} boletines IEM del rango; "
                "reintenta en unos minutos"
            )
        raise ValueError("Ningún boletín IEM del rango expuso tablas XLSX")
    return tables, selected_bulletins, loaded, in_range - len(selected_bulletins)


def _merge_historical_tables(tables: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Present one result per table, retaining every bulletin version."""
    grouped: dict[str, list[dict[str, Any]]] = {}
    for table in tables:
        grouped.setdefault(table["table_id"], []).append(table)

    merged = []
    for versions in grouped.values():
        versions.sort(key=lambda item: item["boletin_numero"], reverse=True)
        current = dict(versions[0])
        current["versiones"] = [
            {
                "boletin_numero": version["boletin_numero"],
                "boletin_mes": version["boletin_mes"],
                "boletin_anio": version["boletin_anio"],
                "url": version["url"],
            }
            for version in versions
        ]
        current["boletines_disponibles"] = len(versions)
        merged.append(current)
    return sorted(merged, key=lambda item: item["titulo"].lower())


async def search_tables(
    query: str = "",
    limit: int = 20,
    offset: int = 0,
    historico: bool = False,
    desde_anio: int = 0,
    hasta_anio: int = 0,
    guardar_catalogo: bool = False,
    hash_archivos: bool = False,
    max_hash_archivos: int = _MAX_HASH_FILES,
    todos_los_boletines: bool = False,
) -> dict[str, Any]:
    """Search current tables, or versions across the IEM bulletin archive.

    The last four arguments write files or read the whole archive: they serve
    scripts/audit_bce_iem.py and no tool exposes them.
    """
    if desde_anio and hasta_anio and desde_anio > hasta_anio:
        raise ValueError("desde_anio no puede ser mayor que hasta_anio")
    hash_targets: list[dict[str, Any]] | None = None
    if historico or desde_anio or hasta_anio:
        bulletins = await _fetch_bulletins()
        fallidos: list[int] = []
        (
            all_tables,
            selected_bulletins,
            loaded_bulletins,
            omitted,
        ) = await _fetch_historical_tables(
            bulletins, desde_anio, hasta_anio, todos_los_boletines, fallidos
        )
        hash_targets = all_tables
        tables = _merge_historical_tables(all_tables)
        catalog = _build_catalog(
            selected_bulletins[0],
            tables,
            boletines_consultados=loaded_bulletins,
            boletines_sin_tablas=len(selected_bulletins) - loaded_bulletins - len(fallidos),
            boletines_fallidos=fallidos,
            boletines_omitidos=omitted,
            **_bulletin_diagnostics(bulletins),
        )
    else:
        catalog = await _fetch_catalog()
        hash_targets = catalog["tablas"]
    hash_result = None
    if hash_archivos:
        hash_result = await hash_catalog_tables(hash_targets or [], max_hash_archivos)
    if guardar_catalogo:
        catalogo = persist_catalog(catalog)
    else:
        catalogo = None
    q = _strip(query)
    tables = catalog["tablas"]
    matched = [
        table
        for table in tables
        if not q or q in _strip(f"{table['titulo']} {table['seccion']} {table['table_id']}")
    ]
    result = {
        **{key: value for key, value in catalog.items() if key != "tablas"},
        "total": len(matched),
        "offset": offset,
        "historico": historico or bool(desde_anio or hasta_anio),
        "tablas": matched[offset : offset + limit],
    }
    if catalogo is not None:
        result["catalogo_guardado"] = catalogo
    if hash_result is not None:
        result["hash_archivos"] = hash_result
    return result


# Decompression-bomb bounds (same 200 MB container figure as csv_reader's
# xlsx/ods check; kept local so this client stays import-free of private
# csv_reader names). A single legacy member is capped lower than the total.
_MAX_ZIP_MEMBER_BYTES = 50 * 1024 * 1024

_MAX_CONTAINER_UNCOMPRESSED_BYTES = 200 * 1024 * 1024


def _read_zip_member_capped(zip_raw: bytes, member: str) -> bytes:
    """Read one ZIP member after checking its declared size against the caps."""
    try:
        with zipfile.ZipFile(io.BytesIO(zip_raw)) as zf:
            try:
                info = zf.getinfo(member)
            except KeyError as exc:
                raise ValueError(
                    f"El miembro '{member}' ya no está en el ZIP del boletín IEM"
                ) from exc
            total = sum(i.file_size for i in zf.infolist())
            if info.file_size > _MAX_ZIP_MEMBER_BYTES or total > _MAX_CONTAINER_UNCOMPRESSED_BYTES:
                raise ValueError(
                    "El ZIP del boletín IEM se expande por encima del límite "
                    f"seguro ({_MAX_ZIP_MEMBER_BYTES // 2**20} MB por archivo, "
                    f"{_MAX_CONTAINER_UNCOMPRESSED_BYTES // 2**20} MB en total); "
                    "se rechaza para evitar una bomba de descompresión."
                )
            raw = zf.read(member)
    except zipfile.BadZipFile as exc:
        raise ValueError("El ZIP del boletín IEM está dañado") from exc
    _check_xlsx_container_size(raw)
    return raw


def _check_xlsx_container_size(raw: bytes) -> None:
    """Reject an XLSX whose parts expand far beyond the download cap."""
    if not raw.startswith(b"PK"):
        return
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as zf:
            total = sum(i.file_size for i in zf.infolist())
    except zipfile.BadZipFile:
        return  # the real parser reports the corrupt container
    if total > _MAX_CONTAINER_UNCOMPRESSED_BYTES:
        raise ValueError(
            "La tabla IEM se expande a más de "
            f"{_MAX_CONTAINER_UNCOMPRESSED_BYTES // 2**20} MB al descomprimirse; "
            "se rechaza para evitar una bomba de descompresión."
        )


def clear_caches() -> None:
    """Clear IEM discovery caches; useful for refresh jobs and tests."""
    _catalog_cache.clear()
    _bulletins_cache.clear()
    _bulletin_tables_cache.clear()
    _bulletin_fetch_locks.clear()
    _zip_bytes_cache.clear()


async def get_table(
    table_id: str,
    desde: str = "",
    hasta: str = "",
    max_rows: int = 20,
    boletin_numero: int = 0,
) -> dict[str, Any]:
    """Download one IEM table version and return structured data when safe."""
    if boletin_numero:
        bulletins = await _fetch_bulletins()
        bulletin = next((item for item in bulletins if item["numero"] == boletin_numero), None)
        if bulletin is None:
            raise ValueError(f"Boletín IEM '{boletin_numero}' no encontrado")
        tables = await _fetch_tables_for_bulletin(bulletin)
        catalog = _build_catalog(bulletin, tables)
    else:
        catalog = await _fetch_catalog()
    wanted = table_id.strip().lower()
    table = next((item for item in catalog["tablas"] if item["table_id"] == wanted), None)
    if table is None:
        raise ValueError(f"Tabla IEM '{table_id}' no encontrada en el boletín vigente")

    if table.get("zip_member"):
        # Pre-Oct-2016 bulletin: no individual XLSX URL, read one member
        # out of the bulk ZIP instead (see _fetch_legacy_zip_tables).
        zip_raw = await _download_zip_cached(table["url"])
        raw = _read_zip_member_capped(zip_raw, table["zip_member"])

        def _parse_legacy() -> dict[str, Any] | None:
            legacy_book, is_xlsx = _open_legacy_zip_member(raw)
            try:
                worksheet = (
                    legacy_book.active
                    if is_xlsx
                    else _XlsSheetAdapter(legacy_book.sheet_by_index(0), legacy_book)
                )
                found = _extract_wide_series(worksheet, desde, hasta, max_rows)
                if found is None:
                    found = _extract_long_table(worksheet, desde, hasta, max_rows)
                if found is None:
                    found = _extract_matrix_series(worksheet, desde, hasta, max_rows)
                return found
            finally:
                if is_xlsx:
                    legacy_book.close()

        structured = await asyncio.to_thread(_parse_legacy)
    elif table.get("formato_origen") == "html_frameset":
        # Pre-Aug-2006 bulletin: the table is a raw HTML <TABLE> on its own
        # section page, not a downloadable file (see
        # _fetch_legacy_frameset_tables). Never attempt structured
        # extraction here -- go straight to the grid preview.
        raw, truncated = await download_bytes(table["url"])
        if truncated:
            raise ValueError("La página de la sección IEM superó el límite de descarga")
        structured = None
    else:
        raw, truncated = await download_bytes(table["url"])
        if truncated:
            raise ValueError("La tabla IEM supera el límite seguro de descarga")
        if not raw.startswith(b"PK"):
            raise ValueError("La URL de la tabla IEM no devolvió un archivo XLSX válido")
        _check_xlsx_container_size(raw)

        def _parse_xlsx() -> dict[str, Any] | None:
            workbook = load_workbook(io.BytesIO(raw), read_only=True, data_only=True)
            try:
                found = _extract_wide_series(workbook.active, desde, hasta, max_rows)
                if found is None:
                    found = _extract_long_table(workbook.active, desde, hasta, max_rows)
                if found is None:
                    found = _extract_matrix_series(workbook.active, desde, hasta, max_rows)
                return found
            finally:
                workbook.close()

        structured = await asyncio.to_thread(_parse_xlsx)

    result = {
        "source": _SOURCE_NAME,
        "tabla": {**table, "sha256": hashlib.sha256(raw).hexdigest()},
        "archivo_truncado": False,
    }
    if catalog.get("fuentes_fallidas"):
        result["aviso_boletin"] = AVISO_BOLETIN_PARCIAL
    if structured is not None:
        return {**result, **structured}
    if table.get("zip_member"):
        inspector = _inspect_legacy_xls
    elif table.get("formato_origen") == "html_frameset":
        inspector = _inspect_frameset_table
    else:
        inspector = _inspect_xlsx
    if desde or hasta:
        result["aviso_periodos"] = (
            "No se aplicó desde/hasta: la tabla no tiene períodos en ese rango o no "
            "permite filtrar por período. Se muestra la hoja sin filtrar."
        )
    return {**result, "formato": "vista", **inspector(raw, max_rows=max_rows)}
