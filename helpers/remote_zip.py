"""Remote .zip archives read over HTTP Range: listing, member reads, spooling."""

import asyncio
import difflib
import io
import logging
import re
import struct
import tempfile
import weakref
import zipfile
import zlib
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from typing import IO, Any
from urllib.parse import parse_qsl, unquote, urlsplit

import httpx

from helpers.cache import TtlCache
from helpers.download import (
    _TIMEOUT,
    MAX_DOWNLOAD_BYTES,
    _no_range_zip_limit,
    _plain_client,
    download_bytes,
)
from helpers.http_client import with_tls_fallback
from helpers.logging import MAIN_LOGGER_NAME
from helpers.safe_download import iter_body, safe_stream
from helpers.table_format import _HEADER_SCAN_ROWS, _tidy_report_table
from helpers.tabular import (
    _MAX_DECOMPRESSED_BYTES,
    _check_zip_container_size,
    _inflate_capped,
    _parse_csv_bytes,
    _parse_ods_bytes,
    _parse_xls_bytes,
    _parse_xlsb_bytes,
    _parse_xlsx_bytes,
    run_parser_off_loop,
)
from helpers.zip_blob import SpooledBlob

logger = logging.getLogger(MAIN_LOGGER_NAME)

# A .zip's central directory lives at the end of the file and lists every
# member's name/size without decompressing anything, so it can be listed via
# HTTP Range requests for archives far larger than MAX_DOWNLOAD_BYTES (e.g.
# INEC/censo multi-hundred-MB microdata ZIPs). The central directory also
# gives each member's local header offset, so read_zip_member (below) can
# Range-fetch one member's bytes without the rest of the archive.
_EOCD_SIGNATURE = b"PK\x05\x06"
_CD_HEADER_SIGNATURE = b"PK\x01\x02"
_EOCD_TAIL_BYTES = 65557 + 22  # max comment (65535) + EOCD record, plus slack
_MAX_CENTRAL_DIR_BYTES = 20 * 1024 * 1024  # same bound as _gunzip_capped's cap

_CONTENT_RANGE_RE = re.compile(r"bytes\s+(\d+)-(\d+)/(\d+)")

# A host that ignores Range (the SRI's, for one, answers 200 with the whole
# file) cannot be read piece by piece. The .zip is downloaded whole, kept in
# memory up to _NO_RANGE_ZIP_RAM_BYTES and in a temporary file beyond that, and
# read through the same parsing as the Range path. _MAX_NO_RANGE_ZIP_BYTES is
# the largest download accepted: the SRI's province RUC zips are 2 to 156 MB.
_NO_RANGE_ZIP_RAM_BYTES = 20 * 1024 * 1024
# The SRI's host gave 0.16 to 0.5 MB/s from a home connection on 2026-11-27, so the
# 156 MB Pichincha zip needs 5 to 16 minutes there; a stalled read still fails at
# _TIMEOUT, and this only bounds a transfer that keeps trickling in.
_NO_RANGE_ZIP_DEADLINE_SECONDS = 600.0
# So that list_zip_contents followed by read_zip_member downloads it once.
_BLOB_CACHE_SECONDS = 300.0
_blob_cache = TtlCache(ttl_seconds=_BLOB_CACHE_SECONDS, max_entries=2, stale_seconds=0.0)
# One download per URL at a time: two calls for the same 150 MB zip share it.
_zip_locks: weakref.WeakValueDictionary[str, asyncio.Lock] = weakref.WeakValueDictionary()
# Big transfers that go to a temporary file are counted, so the disk in use has
# a ceiling whatever the number of requests in flight: two whole-zip downloads
# (_download_whole_zip) and, in csv_aggregate, two zip members being summed.
# The rest wait their turn. Without this, eight concurrent requests (the
# default MCP_MAX_CONCURRENT_REQUESTS) could each hold a 300 or 400 MB file.
ZIP_WORK_SLOTS = 2
_slots_by_loop: weakref.WeakKeyDictionary[
    asyncio.AbstractEventLoop, dict[str, asyncio.Semaphore]
] = weakref.WeakKeyDictionary()
# A member being fetched by Range right now, so a second call for the same
# member waits for that file instead of downloading it again.
_spools_in_flight: dict[tuple[str, int, int], asyncio.Task[SpooledBlob]] = {}


def zip_work_slots(kind: str) -> asyncio.Semaphore:
    """The semaphore that counts one kind of big zip work on the running loop."""
    slots = _slots_by_loop.setdefault(asyncio.get_running_loop(), {})
    if kind not in slots:
        slots[kind] = asyncio.Semaphore(ZIP_WORK_SLOTS)
    return slots[kind]


class _RangeUnsupported(ValueError):
    """The host did not honor an HTTP Range request (no 206, or the wrong range)."""


async def _fetch_range(
    url: str,
    range_header: str,
    cap: int,
    session: httpx.AsyncClient | None = None,
) -> tuple[bytes, httpx.Headers, int]:
    """GET a byte range, capped at `cap` bytes, returning (body, headers, status_code).

    Mirrors download_bytes' TLS-retry ladder (SSRF-guarded via safe_stream,
    then OS-trust-store retry, then insecure retry) since range requests hit
    the same portal hosts with the same TLS quirks. Reads are capped the same
    way _download() caps a full download, rather than trusting the server to
    honor the Range header size -- a server that ignores Range and 200s the
    whole file must not be allowed to stream an unbounded response here.
    """

    async def _do(sess: httpx.AsyncClient) -> tuple[bytes, httpx.Headers, int]:
        # httpx offers gzip by default, and the SRI's download host (descargas.sri.gob.ec,
        # checked 2026-11-27) answers 200 with the whole file when it sees that offer,
        # then honors the same Range with 206 once the request says identity. Byte
        # offsets into a .zip mean the stored bytes, so identity is also the right ask.
        async with safe_stream(
            sess,
            url,
            timeout=_TIMEOUT,
            headers={"Range": range_header, "Accept-Encoding": "identity"},
        ) as resp:
            if resp.status_code not in (200, 206):
                resp.raise_for_status()
            chunks: list[bytes] = []
            total = 0
            async for chunk in iter_body(resp):
                chunks.append(chunk)
                total += len(chunk)
                if total > cap:
                    break
            return b"".join(chunks)[:cap], resp.headers, resp.status_code

    return await with_tls_fallback(url, session, _do)


async def _ranged(
    url: str,
    range_header: str,
    cap: int,
    session: httpx.AsyncClient | None,
    blob: bytes | SpooledBlob | None,
) -> tuple[bytes, httpx.Headers, int]:
    """_fetch_range, or the same answer served from `blob` (a whole .zip, kept
    in memory or in a temporary file).

    The in-memory answer is always a well-formed 206, so every check and parse
    built on the Range path runs unchanged on a zip that was downloaded whole.
    """
    if blob is None:
        return await _fetch_range(url, range_header, cap=cap, session=session)
    total = len(blob)
    match = re.fullmatch(r"bytes=(\d*)-(\d*)", range_header)
    if match is None or match.group(1) == match.group(2) == "":
        raise ValueError(f"Rango no válido: {range_header!r}.")
    first, last = match.groups()
    if first == "":  # suffix form: the last N bytes
        start, end = max(total - int(last), 0), total - 1
    else:
        start, end = int(first), min(int(last or total - 1), total - 1)
    if start >= total or end < start:
        raise ValueError(
            f"El .zip está corrupto (el rango {range_header} queda fuera del "
            f"archivo, de {total} bytes)."
        )
    last = min(end, start + cap - 1)
    if isinstance(blob, SpooledBlob) and blob.on_disk:
        body = await asyncio.to_thread(blob.__getitem__, slice(start, last + 1))
    else:
        body = blob[start : last + 1]
    return body, httpx.Headers({"content-range": f"bytes {start}-{end}/{total}"}), 206


async def _download_whole_zip(url: str, session: httpx.AsyncClient | None) -> SpooledBlob:
    """Download a .zip whose host does not support Range, up to the no-Range cap."""
    limit = _no_range_zip_limit()
    blob = SpooledBlob(_NO_RANGE_ZIP_RAM_BYTES)
    try:
        _empty, truncated = await asyncio.wait_for(
            download_bytes(url, session=session, max_bytes=limit, on_chunk=blob.write),
            timeout=_NO_RANGE_ZIP_DEADLINE_SECONDS,
        )
    except TimeoutError as exc:
        blob.close()
        raise ValueError(
            "El servidor no soporta HTTP Range y la descarga completa del .zip no "
            f"terminó en {int(_NO_RANGE_ZIP_DEADLINE_SECONDS)} s; reintenta en unos minutos."
        ) from exc
    except BaseException:
        blob.close()
        raise
    if truncated:
        blob.close()
        raise ValueError(
            "El servidor no soporta HTTP Range y este .zip pesa más de "
            f"{limit // (1024 * 1024)} MB, así que no se puede leer sin "
            "descargarlo completo. Descarga el enlace directo del archivo."
        )
    return blob


async def _zip_source(
    url: str, session: httpx.AsyncClient | None
) -> tuple[list[dict[str, Any]], int, int, bytes | SpooledBlob | None]:
    """Return (members, total_size, total_entries, blob) for a remote .zip.

    The central directory is read with Range requests (blob is None). When the
    host does not honor Range, the .zip is downloaded whole (see
    _MAX_NO_RANGE_ZIP_BYTES), in memory or in a temporary file, and kept for
    five minutes; blob holds those bytes and later reads of the same .zip are
    served from them. Only a Range failure triggers the fallback; any other
    error propagates.
    """
    blob = _blob_cache.get(url)
    if blob is None:
        try:
            members, total_size, entries = await _fetch_central_directory(url, session)
            return members, total_size, entries, None
        except _RangeUnsupported:
            lock = _zip_locks.get(url)
            if lock is None:
                lock = _zip_locks[url] = asyncio.Lock()
            async with lock:
                blob = _blob_cache.get(url)
                if blob is None:
                    logger.info("%s no soporta HTTP Range; descargando el .zip completo", url)
                    async with zip_work_slots("whole_zip"):
                        blob = await _download_whole_zip(url, session)
                    try:
                        members, total_size, entries = await _fetch_central_directory(
                            url, session, blob=blob
                        )
                    except BaseException:
                        blob.close()  # not a readable .zip: free the file now
                        raise
                    _blob_cache.set(url, blob)
                    if blob.on_disk:
                        # Free the temporary file when the entry expires, not
                        # only when another .zip happens to need the slot.
                        asyncio.get_running_loop().call_later(
                            _BLOB_CACHE_SECONDS + 5, _blob_cache.get, url
                        )
                    return members, total_size, entries, blob
    members, total_size, entries = await _fetch_central_directory(url, session, blob=blob)
    return members, total_size, entries, blob


def _parse_content_range(headers: httpx.Headers) -> tuple[int, int]:
    """Return (range_start, total_size) from a 206 response's Content-Range header."""
    header = headers.get("content-range")
    if not header:
        raise _RangeUnsupported(
            "El servidor no devolvió un rango parcial (falta el header "
            "Content-Range) -- no soporta HTTP Range requests, así que este "
            ".zip no se puede listar sin descargarlo completo."
        )
    m = _CONTENT_RANGE_RE.search(header)
    if not m:
        raise ValueError(f"Header Content-Range con formato inesperado: {header!r}")
    start, _end, total = (int(g) for g in m.groups())
    return start, total


def _parse_eocd(tail: bytes) -> tuple[int, int, int]:
    """Return (cd_offset, cd_size, total_entries) from the End Of Central
    Directory record found by scanning `tail` (the last bytes of a .zip)."""
    idx = tail.rfind(_EOCD_SIGNATURE)
    if idx == -1 or idx + 22 > len(tail):
        raise ValueError(
            "No se encontró el registro 'End Of Central Directory' -- puede "
            "que no sea un .zip válido."
        )
    _sig, _disk, _disk_start, _entries_disk, total_entries, cd_size, cd_offset, _comment_len = (
        struct.unpack_from("<4sHHHHIIH", tail, idx)
    )
    if total_entries == 0xFFFF or cd_offset == 0xFFFFFFFF or cd_size == 0xFFFFFFFF:
        raise _Zip64Required(idx)
    return cd_offset, cd_size, total_entries


class _Zip64Required(ValueError):
    """The classic EOCD holds ZIP64 sentinels; the real values live in the
    ZIP64 end-of-central-directory record found through its locator."""

    def __init__(self, eocd_index: int) -> None:
        super().__init__(
            "Este .zip usa ZIP64 (más de 65535 archivos o más de 4 GB) y no "
            "trae el registro ZIP64 que lo describe; parece corrupto."
        )
        self.eocd_index = eocd_index


_ZIP64_LOCATOR_SIGNATURE = b"PK\x06\x07"
_ZIP64_EOCD_SIGNATURE = b"PK\x06\x06"


async def _read_zip64_eocd(
    url: str,
    tail: bytes,
    tail_start: int,
    eocd_index: int,
    session: httpx.AsyncClient | None,
    blob: bytes | SpooledBlob | None = None,
) -> tuple[int, int, int]:
    """Return (cd_offset, cd_size, total_entries) from the ZIP64 EOCD record."""
    loc = eocd_index - 20
    if loc < 0 or tail[loc : loc + 4] != _ZIP64_LOCATOR_SIGNATURE:
        raise _Zip64Required(eocd_index)
    _sig, _disk, record_offset, _disks = struct.unpack_from("<4sIQI", tail, loc)

    if tail_start <= record_offset and record_offset + 56 <= tail_start + len(tail):
        record = tail[record_offset - tail_start : record_offset - tail_start + 56]
    else:
        record, headers, status = await _ranged(
            url,
            f"bytes={record_offset}-{record_offset + 55}",
            cap=56,
            session=session,
            blob=blob,
        )
        _check_partial(status, headers, record_offset)
    if len(record) < 56 or record[:4] != _ZIP64_EOCD_SIGNATURE:
        raise _Zip64Required(eocd_index)
    (
        _sig,
        _size,
        _made,
        _needed,
        _disk,
        _cd_disk,
        _entries_disk,
        total_entries,
        cd_size,
        cd_offset,
    ) = struct.unpack_from("<4sQHHIIQQQQ", record, 0)
    return cd_offset, cd_size, total_entries


def _decode_zip_name(raw: bytes, flags: int) -> str:
    """Decode a member name: UTF-8 when the archive says so, else cp850.

    The zip spec says cp437 for names without the UTF-8 flag, but the archivers
    on Spanish-language Windows (INEC's, for one) write the OEM code page 850.
    The two agree on lowercase accents and ñ, and differ on capitals: 0xD6 is
    "Í" in cp850 and a box-drawing "╓" in cp437, so "RÍOS" came out "R╓OS" in
    56 of the 507 INEC archives checked.
    """
    return raw.decode("utf-8" if flags & 0x0800 else "cp850", errors="replace")


def _nested_member_name(info: zipfile.ZipInfo) -> str:
    """The same name rule for zipfile, which always decodes non-UTF-8 as cp437."""
    if info.flag_bits & 0x0800:
        return info.filename
    return _decode_zip_name(info.filename.encode("cp437", errors="replace"), 0)


def _apply_zip64_extra(extra: bytes, sizes: dict[str, int]) -> None:
    """Replace 0xFFFFFFFF sizes/offset with the 8-byte values of extra field 0x0001.

    The ZIP64 extra field lists only the fields whose 32-bit slot holds the
    sentinel, in a fixed order: uncompressed size, compressed size, local
    header offset.
    """
    pos = 0
    while pos + 4 <= len(extra):
        header_id, size = struct.unpack_from("<HH", extra, pos)
        body = extra[pos + 4 : pos + 4 + size]
        pos += 4 + size
        if header_id != 0x0001:
            continue
        cursor = 0
        for key in ("uncompressed_size", "compressed_size", "local_header_offset"):
            if sizes[key] == 0xFFFFFFFF and cursor + 8 <= len(body):
                (sizes[key],) = struct.unpack_from("<Q", body, cursor)
                cursor += 8
        return


def _parse_central_directory(data: bytes, expected_entries: int) -> list[dict[str, Any]]:
    members: list[dict[str, Any]] = []
    pos = 0
    while pos < len(data) and len(members) < expected_entries:
        # A short or hostile central directory must end the listing, not
        # surface as a struct.error from unpack_from.
        if pos + 46 > len(data) or data[pos : pos + 4] != _CD_HEADER_SIGNATURE:
            break
        (
            _sig,
            _made_by,
            _needed,
            flags,
            compression,
            _mtime,
            _mdate,
            crc32,
            compressed_size,
            uncompressed_size,
            name_len,
            extra_len,
            comment_len,
            _disk_start,
            _internal_attrs,
            _external_attrs,
            local_offset,
        ) = struct.unpack_from("<4sHHHHHHIIIHHHHHII", data, pos)
        pos += 46
        name = _decode_zip_name(data[pos : pos + name_len], flags)
        sizes = {
            "uncompressed_size": uncompressed_size,
            "compressed_size": compressed_size,
            "local_header_offset": local_offset,
        }
        if 0xFFFFFFFF in sizes.values():
            extra = data[pos + name_len : pos + name_len + extra_len]
            _apply_zip64_extra(extra, sizes)
            uncompressed_size = sizes["uncompressed_size"]
            compressed_size = sizes["compressed_size"]
            local_offset = sizes["local_header_offset"]
        pos += name_len + extra_len + comment_len
        members.append(
            {
                "name": name,
                "is_dir": name.endswith("/"),
                "compressed_size": compressed_size,
                "uncompressed_size": uncompressed_size,
                "compression": {0: "stored", 8: "deflate"}.get(compression, str(compression)),
                # Internal fields for read_zip_member; list_zip_contents
                # projects them out (_PUBLIC_MEMBER_KEYS).
                "compression_method": compression,
                "flags": flags,
                "crc32": crc32,
                "local_header_offset": local_offset,
            }
        )
    return members


_PUBLIC_MEMBER_KEYS = (
    "name",
    "is_dir",
    "compressed_size",
    "uncompressed_size",
    "compression",
)
_RANGE_UNSUPPORTED = (
    "El servidor no respondió con el rango pedido (HTTP 206 con el mismo "
    "inicio) -- no soporta HTTP Range requests, así que este .zip no se "
    "puede leer sin descargarlo completo."
)


async def _fetch_central_directory(
    url: str,
    session: httpx.AsyncClient | None = None,
    blob: bytes | SpooledBlob | None = None,
) -> tuple[list[dict[str, Any]], int, int]:
    """Return (members with internal fields, total_size, total_entries).

    Read with Range requests, or from `blob` when the .zip was downloaded whole.
    """
    tail, tail_headers, tail_status = await _ranged(
        url,
        f"bytes=-{_EOCD_TAIL_BYTES}",
        cap=_EOCD_TAIL_BYTES,
        session=session,
        blob=blob,
    )
    if tail_status != 206:
        raise _RangeUnsupported(
            "El servidor respondió con HTTP 200 en vez de 206 (Partial "
            "Content) -- no soporta HTTP Range requests, así que este .zip "
            "no se puede listar sin descargarlo completo."
        )
    tail_start, total_size = _parse_content_range(tail_headers)

    try:
        cd_offset, cd_size, total_entries = _parse_eocd(tail)
    except _Zip64Required as zip64:
        cd_offset, cd_size, total_entries = await _read_zip64_eocd(
            url, tail, tail_start, zip64.eocd_index, session, blob
        )

    if cd_offset >= tail_start:
        cd_data = tail[cd_offset - tail_start : cd_offset - tail_start + cd_size]
    else:
        if cd_size > _MAX_CENTRAL_DIR_BYTES:
            raise ValueError(
                f"El directorio central de este .zip pesa {cd_size} bytes, "
                f"por encima del límite de {_MAX_CENTRAL_DIR_BYTES} bytes "
                "que este listado soporta."
            )
        cd_data, _cd_headers, cd_status = await _ranged(
            url,
            f"bytes={cd_offset}-{cd_offset + cd_size - 1}",
            cap=_MAX_CENTRAL_DIR_BYTES,
            session=session,
            blob=blob,
        )
        if cd_status != 206:
            raise _RangeUnsupported(
                "El servidor respondió con HTTP 200 en vez de 206 (Partial "
                "Content) al pedir el directorio central -- no se puede "
                "listar este .zip sin descargarlo completo."
            )

    return _parse_central_directory(cd_data, total_entries), total_size, total_entries


async def list_zip_contents(url: str, session: httpx.AsyncClient | None = None) -> dict[str, Any]:
    """
    List a .zip archive's members (name, size, compression) via HTTP Range
    requests, without downloading the archive itself.

    Works for archives far past MAX_DOWNLOAD_BYTES since only the End Of
    Central Directory record and the central directory itself are fetched --
    both tiny relative to the archive, proportional to entry count rather
    than entry content. Requires the server to honor Range requests (returns
    HTTP 206); raises ValueError otherwise. Reads ZIP64 end records and
    extra fields, so archives past 4 GB or 65535 entries list too.
    """
    members, total_size, total_entries, _blob = await _zip_source(url, session)
    return {
        "url": url,
        "total_size_bytes": total_size,
        "total_entries": total_entries,
        "members": [{k: m[k] for k in _PUBLIC_MEMBER_KEYS} for m in members],
    }


_ZIP_TEXT_EXTS = (".csv", ".tsv", ".txt")
_ZIP_SHEET_PARSERS: dict[str, Callable[..., dict[str, Any]]] = {
    ".xlsx": _parse_xlsx_bytes,
    ".xls": _parse_xls_bytes,
    ".xlsb": _parse_xlsb_bytes,
    ".ods": _parse_ods_bytes,
}
_LOCAL_HEADER_SIGNATURE = b"PK\x03\x04"
_LOCAL_HEADER_SLACK = 1024  # room for a local name/extra longer than the CD's


def _resolve_member(members: list[dict[str, Any]], member: str) -> dict[str, Any]:
    """Exact name, then a unique case-insensitive or path-suffix match, else ValueError.

    A bare file name matches in any folder. A folder the caller wrote must match
    too: "2020/enemdu.csv" must not return 2019/enemdu.csv.
    """
    by_name = {m["name"]: m for m in members}
    if member in by_name:
        return by_name[member]

    wanted = member.casefold()
    for candidates in (
        [m for m in members if m["name"].casefold() == wanted],
        [
            m
            for m in members
            if f"/{m['name'].casefold()}".endswith(f"/{wanted.removeprefix('./').lstrip('/')}")
        ],
    ):
        if len(candidates) == 1:
            return candidates[0]

    names = [m["name"] for m in members if not m["is_dir"]]
    close = difflib.get_close_matches(member, names, n=5, cutoff=0.5)
    hint = ", ".join(close) if close else ", ".join(names[:5])
    raise ValueError(
        f"No hay ningún archivo '{member}' dentro del .zip. "
        f"¿Quisiste decir: {hint}? Usa list_zip_contents para ver los nombres exactos."
    )


def _check_partial(status: int, headers: httpx.Headers, expected_start: int) -> None:
    """Require a 206 whose Content-Range starts where we asked."""
    if status != 206:
        raise _RangeUnsupported(_RANGE_UNSUPPORTED)
    start, _total = _parse_content_range(headers)
    if start != expected_start:
        raise _RangeUnsupported(_RANGE_UNSUPPORTED)


def _ext_of(name: str) -> str:
    base = name.rsplit("/", 1)[-1]
    return "." + base.rsplit(".", 1)[-1].lower() if "." in base else ""


_ZIP_NESTED_EXTS = (".zip",)
# A .zip inside the .zip past 20 MB goes through a temporary file (REEM's is 32 MB).
_MAX_NESTED_ZIP_BYTES = 200 * 1024 * 1024


def _check_readable_ext(name: str, ext: str, *, allow_zip: bool) -> None:
    # `allow_zip` marks a member of the .zip at the URL, which read_pdf can reach.
    if ext == ".pdf" and allow_zip:
        raise ValueError(f"'{name}' es un PDF: léelo con read_pdf(url, member='{name}').")
    allowed = (*_ZIP_TEXT_EXTS, *_ZIP_SHEET_PARSERS, *(_ZIP_NESTED_EXTS if allow_zip else ()))
    if ext not in allowed:
        raise ValueError(
            f"'{name}' no tiene un formato legible ({ext or 'sin extensión'}). "
            f"Formatos soportados: {', '.join(allowed)}."
        )


async def _parse_table_bytes(
    name: str,
    ext: str,
    out: bytes,
    truncated: bool,
    max_rows: int,
    skip_rows: int,
    sheet: str,
) -> dict[str, Any]:
    """Parse a text or spreadsheet file and tidy its report layout."""
    # Read past max_rows so a title block above the real header still leaves
    # max_rows data rows once it is skipped.
    parse_rows = max_rows + (_HEADER_SCAN_ROWS if skip_rows < 0 else skip_rows)
    if ext in _ZIP_SHEET_PARSERS:
        result = await run_parser_off_loop(_ZIP_SHEET_PARSERS[ext], out, parse_rows, False, sheet)
    else:
        if sheet.strip():
            raise ValueError(
                f"'{name}' es un archivo de texto ({ext}); el parámetro sheet solo "
                "aplica a hojas de cálculo."
            )
        result = _parse_csv_bytes(out, parse_rows, truncated=truncated)
        result["format"] = ext.lstrip(".")

    more = result["truncated"]
    tidy = _tidy_report_table([result["headers"], *result["rows"]], skip_rows)
    rows = tidy["rows"]
    result.update(
        {
            "headers": tidy["headers"],
            "rows": rows[:max_rows],
            "total_rows_in_preview": min(len(rows), max_rows),
            "truncated": more or len(rows) > max_rows,
            "header_row": tidy["header_row"],
            "preamble": tidy["preamble"],
            "dropped_empty_columns": tidy["dropped_empty_columns"],
        }
    )
    return result


def _read_nested_member(
    outer_name: str, outer: bytes | IO[bytes], inner_member: str
) -> tuple[str, bytes, bool, int, int]:
    """Pick one file out of a .zip that was itself a member of the remote .zip.

    Returns (display name, bytes, truncated, compressed size, uncompressed
    size) of the inner file, so the caller reports the sizes of what it read.
    """
    # A file on disk is only read up to the cap below, so its total size is moot.
    if isinstance(outer, bytes):
        _check_zip_container_size(outer, outer_name)
    try:
        zf = zipfile.ZipFile(io.BytesIO(outer) if isinstance(outer, bytes) else outer)
    except zipfile.BadZipFile as e:
        raise ValueError(f"'{outer_name}' no es un .zip válido ({e}).") from e
    with zf:
        infos = zf.infolist()
        members = [
            {"name": _nested_member_name(i), "is_dir": i.is_dir(), "size": i.file_size}
            for i in infos
        ]
        zip_infos = {m["name"]: i for m, i in zip(members, infos, strict=True)}
        files = [m["name"] for m in members if not m["is_dir"]]
        if not inner_member.strip():
            listed = ", ".join(files[:50])
            more = f" (y {len(files) - 50} más)" if len(files) > 50 else ""
            raise ValueError(
                f"'{outer_name}' es un .zip dentro del .zip. Indica cuál de sus "
                f"archivos leer con inner_member: {listed}{more}."
            )
        # member_name comes back as "outer.zip/inner.csv": accept it as given.
        info = _resolve_member(members, inner_member.removeprefix(f"{outer_name}/"))
        name = info["name"]
        if info["is_dir"]:
            raise ValueError(f"'{name}' es una carpeta dentro de '{outer_name}'.")
        ext = _ext_of(name)
        _check_readable_ext(name, ext, allow_zip=False)
        is_sheet = ext in _ZIP_SHEET_PARSERS
        cap = _MAX_DECOMPRESSED_BYTES if is_sheet else MAX_DOWNLOAD_BYTES
        if is_sheet and info["size"] > cap:
            raise ValueError(
                f"'{name}' se expande a {info['size']} bytes, por encima del "
                f"límite de {cap // (1024 * 1024)} MB para hojas de cálculo."
            )
        with zf.open(zip_infos[name]) as fh:
            data = fh.read(cap + 1)
        truncated = len(data) > cap
        return (
            f"{outer_name}/{name}",
            data[:cap],
            truncated,
            zip_infos[name].compress_size,
            info["size"],
        )


async def _read_direct_file(
    url: str, session: httpx.AsyncClient | None
) -> tuple[str, str, bytes, bool, int]:
    """Download a spreadsheet or text file published directly at `url`."""
    parts = urlsplit(url)
    # Nextcloud share links name the file in the query, not in the path.
    path = dict(parse_qsl(parts.query)).get("files") or parts.path
    name = unquote(path.rsplit("/", 1)[-1]) or url
    ext = _ext_of(path)
    _check_readable_ext(name, ext, allow_zip=False)
    is_sheet = ext in _ZIP_SHEET_PARSERS
    cap = _MAX_DECOMPRESSED_BYTES if is_sheet else MAX_DOWNLOAD_BYTES
    raw, truncated = await download_bytes(url, session=session, max_bytes=cap)
    if is_sheet and truncated:
        raise ValueError(
            f"'{name}' supera el límite de {cap // (1024 * 1024)} MB; una hoja de "
            "cálculo no se puede abrir incompleta."
        )
    return name, ext, raw, truncated, len(raw)


def _unsupported_method_error(name: str, method: int) -> ValueError:
    message = (
        f"'{name}' usa un método de compresión no soportado ({method}); "
        "solo se leen miembros sin comprimir (stored) o deflate."
    )
    if method == 9:
        message += (
            " El método 9 es Deflate64, que este servidor no descomprime; "
            "abra el .zip con 7-Zip y extraiga el archivo."
        )
    return ValueError(message)


async def read_zip_member(
    url: str,
    member: str,
    max_rows: int = 50,
    session: httpx.AsyncClient | None = None,
    skip_rows: int = -1,
    sheet: str = "",
    inner_member: str = "",
) -> dict[str, Any]:
    """Read one member of a remote .zip by fetching only that member's bytes.

    `skip_rows`: rows above the column header (-1 detects it, see
    _tidy_report_table). Empty columns are dropped from the result.
    `sheet`: for spreadsheets, a sheet name or 1-based number ("" = the
    workbook's active/first sheet). The result lists every sheet in `sheets`.
    `inner_member`: when `member` is itself a .zip (INEC publishes CSV
    tabulados as a zip of zips), the file to read inside it.
    An empty `member` reads `url` itself as a spreadsheet or text file
    (e.g. a .xlsx published directly, outside any .zip).

    Uses the central directory (as list_zip_contents does) to locate the
    member, then Range-fetches its local header and compressed data. Caps:
    a CSV/text member of any size is read from its first MAX_DOWNLOAD_BYTES
    (compressed) and its output stops at MAX_DOWNLOAD_BYTES (marked
    truncated); spreadsheets and nested .zip members are opened whole, so
    they must fit in _MAX_DECOMPRESSED_BYTES both compressed and expanded.
    Only stored and deflate members, no encryption; ZIP64 is supported.
    """
    if not member.strip():
        if inner_member.strip():
            raise ValueError(
                "inner_member solo aplica a un .zip dentro del .zip; con member='' "
                "se lee la URL misma."
            )
        name, ext, out, truncated, size = await _read_direct_file(url, session)
        result = await _parse_table_bytes(name, ext, out, truncated, max_rows, skip_rows, sheet)
        result.update(
            {
                "member_name": name,
                "compressed_size": size,
                "uncompressed_size": size,
                "url": url,
            }
        )
        return result

    members, total_size, _entries, blob = await _zip_source(url, session)
    info = _resolve_member(members, member)
    name = info["name"]

    if info["is_dir"]:
        raise ValueError(f"'{name}' es una carpeta dentro del .zip, no un archivo.")
    if info["flags"] & 0x1:
        raise ValueError(f"'{name}' está cifrado con contraseña; no se puede leer.")
    method = info["compression_method"]
    if method not in (0, 8):
        raise _unsupported_method_error(name, method)
    if 0xFFFFFFFF in (
        info["compressed_size"],
        info["uncompressed_size"],
        info["local_header_offset"],
    ):
        raise ValueError(f"'{name}': el .zip está corrupto (tamaño ZIP64 sin su campo extra).")
    compressed_size = info["compressed_size"]

    ext = _ext_of(name)
    _check_readable_ext(name, ext, allow_zip=True)
    is_nested = ext in _ZIP_NESTED_EXTS
    if inner_member.strip() and not is_nested:
        raise ValueError(
            f"'{name}' no es un .zip; inner_member solo aplica a un .zip dentro del .zip."
        )
    if is_nested and max(compressed_size, info["uncompressed_size"]) > _MAX_DECOMPRESSED_BYTES:
        return await _read_large_nested(
            url, name, inner_member, max_rows, skip_rows, sheet, session
        )
    # Spreadsheets and nested zips are opened whole, so they must be complete
    # and fit the 20 MB cap, compressed (what is downloaded) and expanded.
    is_sheet = ext in _ZIP_SHEET_PARSERS or is_nested
    if is_sheet and compressed_size > _MAX_DECOMPRESSED_BYTES:
        raise ValueError(
            f"'{name}' pesa {compressed_size} bytes comprimido, por encima del "
            f"límite de {_MAX_DECOMPRESSED_BYTES // (1024 * 1024)} MB para hojas de "
            "cálculo y .zip internos. Descarga el .zip directamente."
        )
    if is_sheet and info["uncompressed_size"] > _MAX_DECOMPRESSED_BYTES:
        raise ValueError(
            f"'{name}' se expande a {info['uncompressed_size']} bytes, por encima "
            f"del límite de {_MAX_DECOMPRESSED_BYTES // (1024 * 1024)} MB para hojas "
            "de cálculo y .zip internos."
        )
    # Text is only previewed, so a member of any size is readable from its first
    # bytes: fetch at most MAX_DOWNLOAD_BYTES of it and mark the result truncated.
    head_only = not is_sheet and compressed_size > MAX_DOWNLOAD_BYTES
    fetch_size = MAX_DOWNLOAD_BYTES if head_only else compressed_size

    # One request: local header, the central directory's name/extra length
    # plus slack (the local extra field can differ), and the data itself.
    start = info["local_header_offset"]
    if start + 30 > total_size:
        raise ValueError(f"'{name}': el .zip está corrupto (offset fuera del archivo).")
    guess_len = 30 + len(name.encode("utf-8")) + _LOCAL_HEADER_SLACK + fetch_size
    end = min(start + guess_len, total_size) - 1
    buf, headers, status = await _ranged(
        url, f"bytes={start}-{end}", cap=end - start + 1, session=session, blob=blob
    )
    _check_partial(status, headers, start)
    if len(buf) < 30 or buf[:4] != _LOCAL_HEADER_SIGNATURE:
        raise ValueError(f"'{name}': el .zip está corrupto (cabecera local inválida).")
    local_name_len, local_extra_len = struct.unpack_from("<HH", buf, 26)
    data_start = start + 30 + local_name_len + local_extra_len
    data_end = data_start + fetch_size

    if data_end <= start + len(buf):
        data = buf[data_start - start : data_end - start]
    else:
        data, headers, status = await _ranged(
            url,
            f"bytes={data_start}-{data_end - 1}",
            cap=fetch_size,
            session=session,
            blob=blob,
        )
        _check_partial(status, headers, data_start)
    if len(data) != fetch_size:
        raise ValueError(f"'{name}': el .zip está corrupto (datos incompletos).")

    cap = _MAX_DECOMPRESSED_BYTES if is_sheet else MAX_DOWNLOAD_BYTES
    if method == 0:
        out, truncated = data[:cap], len(data) > cap
    else:
        try:
            out, truncated = _inflate_capped(data, -zlib.MAX_WBITS, cap)
        except zlib.error as e:
            raise ValueError(f"'{name}': el .zip está corrupto ({e}).") from e
    # A head is cut by construction, even when it inflates to under the cap.
    truncated = truncated or head_only

    complete = not truncated and len(out) == info["uncompressed_size"]
    if not truncated and not complete:
        raise ValueError(f"'{name}': el .zip está corrupto (tamaño descomprimido inesperado).")
    if complete and zlib.crc32(out) != info["crc32"]:
        raise ValueError(f"'{name}': el .zip está corrupto (CRC32 no coincide).")
    if is_sheet and not complete:
        raise ValueError(
            f"'{name}' supera el límite de {_MAX_DECOMPRESSED_BYTES // (1024 * 1024)} MB "
            "descomprimido; una hoja de cálculo no se puede abrir incompleta."
        )

    read_name = name
    sizes = (compressed_size, info["uncompressed_size"])
    if is_nested:
        # Decompressing up to 20 MB is blocking work: keep it off the event loop.
        read_name, out, truncated, *inner_sizes = await run_parser_off_loop(
            _read_nested_member, name, out, inner_member
        )
        sizes = (inner_sizes[0], inner_sizes[1])
        ext = _ext_of(read_name)

    result = await _parse_table_bytes(read_name, ext, out, truncated, max_rows, skip_rows, sheet)
    result.update(
        {
            "member_name": read_name,
            "compressed_size": sizes[0],
            "uncompressed_size": sizes[1],
            "url": url,
        }
    )
    if is_nested:
        # member_name and the sizes describe the inner file that was read.
        result["outer_member"] = name
    return result


@dataclass(frozen=True)
class ZipMemberSpan:
    """A text member of a remote .zip whose compressed bytes can be read here.

    `source[offset : offset + compressed_size]` is the member's stored or
    deflate data: the whole .zip held by a host without Range, or the member
    alone, fetched with Range requests into a temporary file (offset 0).
    """

    name: str
    method: int
    compressed_size: int
    uncompressed_size: int
    crc32: int
    source: bytes | SpooledBlob
    offset: int


_SPAN_REQUEST_BYTES = 8 * 1024 * 1024
_SPAN_DEADLINE_SECONDS = 600.0
_STREAM_READ_BYTES = 1024 * 1024
_STREAM_OUT_BYTES = 4 * 1024 * 1024


def _nested_from_disk(span: ZipMemberSpan, inner_member: str) -> tuple[str, bytes, bool, int, int]:
    """Expand a .zip member to a temporary file and read one file inside it."""
    with tempfile.TemporaryFile() as fh:
        for chunk in iter_zip_member(span):
            fh.write(chunk)
        return _read_nested_member(span.name, fh, inner_member)


async def _read_large_nested(
    url: str,
    member: str,
    inner_member: str,
    max_rows: int,
    skip_rows: int,
    sheet: str,
    session: httpx.AsyncClient | None,
) -> dict[str, Any]:
    async with zip_work_slots("member"):
        span = await locate_zip_member(
            url,
            member,
            max_compressed=_MAX_NESTED_ZIP_BYTES,
            max_uncompressed=_MAX_NESTED_ZIP_BYTES,
            session=session,
            nested=True,
        )
        read_name, out, truncated, packed, size = await run_parser_off_loop(
            _nested_from_disk, span, inner_member
        )
    result = await _parse_table_bytes(
        read_name, _ext_of(read_name), out, truncated, max_rows, skip_rows, sheet
    )
    result.update(
        {
            "member_name": read_name,
            "compressed_size": packed,
            "uncompressed_size": size,
            "url": url,
            "outer_member": span.name,
        }
    )
    return result


async def _spool_member_data(
    url: str, start: int, end: int, session: httpx.AsyncClient | None
) -> SpooledBlob:
    """Range-fetch bytes [start, end) of a remote .zip into a SpooledBlob."""
    spool = SpooledBlob(_NO_RANGE_ZIP_RAM_BYTES)
    # One connection for the whole span, not a TLS handshake per request.
    own = session is None
    if own:
        session = _plain_client(url)
    try:
        position = start
        while position < end:
            last = min(position + _SPAN_REQUEST_BYTES, end) - 1
            chunk, headers, status = await _ranged(
                url, f"bytes={position}-{last}", cap=last - position + 1, session=session, blob=None
            )
            _check_partial(status, headers, position)
            if len(chunk) != last - position + 1:
                raise ValueError("El .zip está corrupto (datos incompletos).")
            await asyncio.to_thread(spool.write, chunk)
            position = last + 1
    except BaseException:
        spool.close()
        raise
    finally:
        if own and session is not None:
            await session.aclose()
    return spool


async def _shared_member_spool(
    url: str, start: int, end: int, session: httpx.AsyncClient | None
) -> SpooledBlob:
    """_spool_member_data within its deadline; calls for the same bytes share one fetch.

    The fetch runs as its own task, so a caller that gives up does not cancel
    it for the others; it still ends at _SPAN_DEADLINE_SECONDS. A caller that
    brings its own session fetches alone, since that session is its to close.
    """
    if session is not None:
        return await asyncio.wait_for(
            _spool_member_data(url, start, end, session), timeout=_SPAN_DEADLINE_SECONDS
        )
    key = (url, start, end)
    task = _spools_in_flight.get(key)
    if task is None or task.get_loop() is not asyncio.get_running_loop():
        task = asyncio.ensure_future(
            asyncio.wait_for(
                _spool_member_data(url, start, end, None), timeout=_SPAN_DEADLINE_SECONDS
            )
        )
        _spools_in_flight[key] = task

        def _forget(done: asyncio.Task[SpooledBlob], key: tuple[str, int, int] = key) -> None:
            if _spools_in_flight.get(key) is done:
                del _spools_in_flight[key]

        task.add_done_callback(_forget)
    return await asyncio.shield(task)


async def locate_zip_member(
    url: str,
    member: str,
    *,
    max_compressed: int,
    max_uncompressed: int,
    session: httpx.AsyncClient | None = None,
    pdf: bool = False,
    nested: bool = False,
) -> ZipMemberSpan:
    """Find a CSV/TSV/TXT member (or, with `pdf`, a PDF) and get its bytes within reach.

    Meant for reading the whole member (iter_zip_member), however large: a
    member over `max_compressed` or `max_uncompressed` bytes is refused rather
    than read in part. A host that honors Range sends only this member's
    compressed bytes, to a temporary file; one that does not has already
    handed over the whole .zip (see _zip_source).
    """
    members, total_size, _entries, blob = await _zip_source(url, session)
    info = _resolve_member(members, member)
    name = info["name"]
    if info["is_dir"]:
        raise ValueError(f"'{name}' es una carpeta dentro del .zip, no un archivo.")
    if info["flags"] & 0x1:
        raise ValueError(f"'{name}' está cifrado con contraseña; no se puede leer.")
    method = info["compression_method"]
    if method not in (0, 8):
        raise _unsupported_method_error(name, method)
    compressed_size = info["compressed_size"]
    uncompressed_size = info["uncompressed_size"]
    if 0xFFFFFFFF in (compressed_size, uncompressed_size, info["local_header_offset"]):
        raise ValueError(f"'{name}': el .zip está corrupto (tamaño ZIP64 sin su campo extra).")
    ext = _ext_of(name)
    if pdf and ext != ".pdf":
        raise ValueError(
            f"'{name}' no es un PDF ({ext or 'sin extensión'}). Una tabla va por read_zip_member."
        )
    if not pdf and ext not in (_ZIP_NESTED_EXTS if nested else _ZIP_TEXT_EXTS):
        raise ValueError(
            f"'{name}' no es texto delimitado ({ext or 'sin extensión'}); este tool lee "
            f"{', '.join(_ZIP_TEXT_EXTS)}. Una hoja de cálculo va por read_zip_member."
        )
    for size, limit, what in (
        (compressed_size, max_compressed, "comprimido"),
        (uncompressed_size, max_uncompressed, "descomprimido"),
    ):
        if size > limit:
            raise ValueError(
                f"'{name}' pesa {size / (1024 * 1024):,.0f} MB {what}, por encima del "
                f"límite de {limit // (1024 * 1024)} MB: "
                + (
                    "un PDF incompleto no se puede abrir."
                    if pdf
                    else "sumarlo incompleto daría totales falsos, así que no se lee."
                )
            )

    start = info["local_header_offset"]
    if start + 30 > total_size:
        raise ValueError(f"'{name}': el .zip está corrupto (offset fuera del archivo).")
    header, headers, status = await _ranged(
        url, f"bytes={start}-{start + 29}", cap=30, session=session, blob=blob
    )
    _check_partial(status, headers, start)
    if len(header) < 30 or header[:4] != _LOCAL_HEADER_SIGNATURE:
        raise ValueError(f"'{name}': el .zip está corrupto (cabecera local inválida).")
    local_name_len, local_extra_len = struct.unpack_from("<HH", header, 26)
    data_start = start + 30 + local_name_len + local_extra_len
    data_end = data_start + compressed_size
    if data_end > total_size:
        raise ValueError(f"'{name}': el .zip está corrupto (datos fuera del archivo).")

    if blob is not None:
        source: bytes | SpooledBlob = blob
        offset = data_start
    else:
        try:
            source = await _shared_member_spool(url, data_start, data_end, session)
        except TimeoutError as exc:
            raise ValueError(
                f"La descarga de '{name}' no terminó en {int(_SPAN_DEADLINE_SECONDS)} s; "
                "reintenta en unos minutos."
            ) from exc
        offset = 0
    return ZipMemberSpan(
        name=name,
        method=method,
        compressed_size=compressed_size,
        uncompressed_size=uncompressed_size,
        crc32=info["crc32"],
        source=source,
        offset=offset,
    )


def iter_zip_member(span: ZipMemberSpan) -> Iterator[bytes]:
    """Yield a member's decompressed bytes in chunks, whatever its size.

    Blocking (disk reads, zlib): run it in a thread. Memory stays at a few
    megabytes, and no more output than the declared size is accepted, so a
    member that expands past it fails instead of filling the disk or memory.
    Once the data ends the size and the CRC32 are checked, so a damaged .zip
    raises ValueError rather than giving a total over wrong rows.
    """
    name = span.name
    corrupt = f"'{name}': el .zip está corrupto"
    inflater = zlib.decompressobj(-zlib.MAX_WBITS) if span.method == 8 else None
    produced = 0
    crc = 0
    position = span.offset
    end = span.offset + span.compressed_size

    def checked(out: bytes) -> bytes:
        nonlocal produced, crc
        produced += len(out)
        if produced > span.uncompressed_size:
            raise ValueError(f"{corrupt} (más datos que el tamaño declarado).")
        crc = zlib.crc32(out, crc)
        return out

    while position < end:
        raw = span.source[position : min(position + _STREAM_READ_BYTES, end)]
        if not raw:
            raise ValueError(f"{corrupt} (datos incompletos).")
        position += len(raw)
        if inflater is None:
            yield checked(raw)
            continue
        pending = raw
        while pending:
            before = len(pending)
            try:
                out = inflater.decompress(pending, _STREAM_OUT_BYTES)
            except zlib.error as exc:
                raise ValueError(f"{corrupt} ({exc}).") from exc
            pending = inflater.unconsumed_tail
            if out:
                yield checked(out)
            elif len(pending) >= before:
                raise ValueError(f"{corrupt} (flujo deflate detenido).")
    if inflater is not None:
        try:
            out = inflater.flush()
        except zlib.error as exc:
            raise ValueError(f"{corrupt} ({exc}).") from exc
        if out:
            yield checked(out)
        if not inflater.eof:
            raise ValueError(f"{corrupt} (datos incompletos).")
    if produced != span.uncompressed_size:
        raise ValueError(f"{corrupt} (tamaño descomprimido inesperado).")
    if crc != span.crc32:
        raise ValueError(f"{corrupt} (CRC32 no coincide).")


async def read_pdf_member(
    url: str, member: str, max_bytes: int, session: httpx.AsyncClient | None = None
) -> bytes:
    """The bytes of a PDF inside a remote .zip, checked against its CRC32."""
    span = await locate_zip_member(
        url,
        member,
        max_compressed=max_bytes,
        max_uncompressed=max_bytes,
        session=session,
        pdf=True,
    )
    return await asyncio.to_thread(lambda: b"".join(iter_zip_member(span)))
