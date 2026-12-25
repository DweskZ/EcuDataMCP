"""HTTP downloads with the SSRF guard, size caps and the TLS fallbacks."""

import asyncio
import logging
import os
from collections.abc import Callable
from typing import Any

import httpx

from helpers.http_client import (
    base_client,
    insecure_client,
    new_client,
    verified_client,
    with_tls_fallback,
)
from helpers.logging import MAIN_LOGGER_NAME
from helpers.safe_download import UnsafeUrlError, iter_body, safe_stream

logger = logging.getLogger(MAIN_LOGGER_NAME)

MAX_DOWNLOAD_BYTES = 5 * 1024 * 1024  # 5 MB
_TIMEOUT = 30.0
# _TIMEOUT is per read, so a server sending one byte at a time could hold a
# request slot for hours. The whole download gets a minute plus the time its cap
# takes at 50 KB/s; the slowest official host measured gives 160 KB/s.
_DEADLINE_BASE_SECONDS = 60.0
_DEADLINE_BYTES_PER_SECOND = 50_000


# The TLS client factories live in helpers/http_client.py; these names stay
# because the Range readers and tests use them.
_insecure_client = insecure_client
_plain_client = verified_client


_ON_CHUNK_FLUSH_BYTES = 1024 * 1024


def _should_raise(resp: httpx.Response, raise_for_status: bool | frozenset[int]) -> bool:
    if isinstance(raise_for_status, bool):
        return raise_for_status
    return resp.status_code not in raise_for_status


async def _download(
    session: httpx.AsyncClient,
    url: str,
    *,
    raise_for_status: bool | frozenset[int] = True,
    max_bytes: int = MAX_DOWNLOAD_BYTES,
    on_chunk: Callable[[bytes], None] | None = None,
) -> tuple[bytes, bool]:
    truncated = False
    # `url` comes from CKAN resource metadata -- external, not first-party --
    # so every hop (including redirects) must be checked against the SSRF
    # guard rather than trusting httpx's own follow_redirects.
    async with safe_stream(session, url, timeout=_TIMEOUT) as resp:
        if _should_raise(resp, raise_for_status):
            resp.raise_for_status()

        # Content-Length is advisory only: a server can overstate it (and a
        # fully received file must not be refused for it) or send garbage;
        # the byte counter below is what decides `truncated`.
        chunks: list[bytes] = []
        total = held = 0
        async for chunk in iter_body(resp):
            chunks.append(chunk)
            total += len(chunk)
            held += len(chunk)
            if on_chunk is not None and held >= _ON_CHUNK_FLUSH_BYTES:
                # The callback may write to disk: off the event loop, and in
                # pieces big enough that the thread hop does not dominate.
                await asyncio.to_thread(on_chunk, b"".join(chunks))
                chunks, held = [], 0
            if total > max_bytes:
                truncated = True
                break
        if on_chunk is not None:
            if chunks:
                await asyncio.to_thread(on_chunk, b"".join(chunks))
            return b"", truncated

    return b"".join(chunks), truncated


async def download_bytes(
    url: str,
    session: httpx.AsyncClient | None = None,
    *,
    raise_for_status: bool | frozenset[int] = True,
    max_bytes: int = MAX_DOWNLOAD_BYTES,
    on_chunk: Callable[[bytes], None] | None = None,
) -> tuple[bytes, bool]:
    """Download up to `max_bytes` (default MAX_DOWNLOAD_BYTES) with TLS
    fallback for portal hosts.

    raise_for_status also accepts a frozenset of status codes to tolerate
    while still raising on any other non-2xx -- a narrow escape hatch for a
    confirmed host quirk (a WordPress/Elementor bug on censoecuador.gob.ec's
    /data-y-resultados/ page serves a real, substantial page under an HTTP
    404: callers pass frozenset({404})). Plain False tolerates every status;
    default stays True so every other caller keeps failing loudly on a
    genuine error response.

    max_bytes is an explicit override for callers whose format offers no
    partial-download benefit -- a ZIP-container spreadsheet (.xlsx/.xlsb/
    .ods) needs its central directory, which lives at the end of the file,
    so a truncated download at the default cap fails outright rather than
    degrading gracefully the way a truncated CSV still yields some rows.
    Raising the cap for those formats specifically (see preview_xlsx/
    preview_xlsb/preview_ods) trades a bounded amount of extra worst-case
    bandwidth for turning a guaranteed failure into a successful preview.

    on_chunk hands the download to a callback (a file or a SpooledBlob), about
    1 MB at a time and in a worker thread, instead of keeping it, and the
    returned bytes are then empty, so a file far past memory can be downloaded
    without its disk writes holding up other requests. A TLS retry only happens when the handshake
    fails, before any chunk, so the callback never sees a partial first attempt.
    """
    logger.debug("Downloading from %s (max %d bytes)", url, max_bytes)

    # follow_redirects is deliberately not set on the client: safe_stream()
    # makes its own per-request follow_redirects=False and handles redirects
    # itself (validating each hop).
    deadline = _DEADLINE_BASE_SECONDS + max_bytes / _DEADLINE_BYTES_PER_SECOND
    try:
        async with asyncio.timeout(deadline):
            return await with_tls_fallback(
                url,
                session,
                lambda client: _download(
                    client,
                    url,
                    raise_for_status=raise_for_status,
                    max_bytes=max_bytes,
                    on_chunk=on_chunk,
                ),
            )
    except TimeoutError as exc:
        raise httpx.ReadTimeout(f"La descarga no terminó en {deadline:.0f} s") from exc


async def post_json_bytes(
    url: str,
    body: dict[str, Any],
    *,
    timeout: float = 60.0,
    max_bytes: int = MAX_DOWNLOAD_BYTES,
) -> tuple[bytes, bool]:
    """POST a JSON body to a fixed first-party API and read the response up
    to `max_bytes`, the same cap download_bytes applies to GETs. Returns
    (content, truncated). Not for URLs taken from external metadata: there
    is no SSRF hop validation here because redirects are not followed."""
    chunks: list[bytes] = []
    total = 0
    async with (
        new_client(url, timeout=timeout, follow_redirects=False) as client,
        client.stream("POST", url, json=body) as resp,
    ):
        resp.raise_for_status()
        async for chunk in iter_body(resp):
            chunks.append(chunk)
            total += len(chunk)
            if total > max_bytes:
                return b"".join(chunks), True
    return b"".join(chunks), False


async def probe_headers(url: str) -> httpx.Headers | None:
    """Response headers of a GET on `url`, read without downloading the body.

    Same safe_stream() path (and TLS fallback) a real download takes, so a
    host that only answers GET still reports its Content-Length. None when
    the request fails; callers treat that as "size unknown".
    """

    # Identity: a host that gzips the response (descargas.sri.gob.ec does)
    # drops Content-Length, and the size wanted is the stored file's anyway.
    async def _do(client: httpx.AsyncClient) -> httpx.Headers:
        async with safe_stream(
            client, url, timeout=_TIMEOUT, headers={"Accept-Encoding": "identity"}
        ) as resp:
            resp.raise_for_status()
            return resp.headers

    try:
        return await with_tls_fallback(url, None, _do)
    except (httpx.HTTPError, UnsafeUrlError):
        return None


async def sniff_content_type(url: str, session: httpx.AsyncClient | None = None) -> str | None:
    """Best-effort Content-Type sniff for a resource with no recognizable
    URL extension and no useful declared CKAN format.

    Opens the same safe_stream() a real download would use but returns as
    soon as headers arrive, without reading the body -- costs a connection,
    not a download. Best-effort: any failure just means no hint, callers
    fall back to their existing "unsupported format" handling.
    """
    own = session is None
    if own:
        session = base_client(url)
    assert session is not None
    try:
        async with safe_stream(session, url, timeout=_TIMEOUT) as resp:
            return resp.headers.get("content-type")
    except (httpx.HTTPError, UnsafeUrlError):
        return None
    finally:
        if own:
            await session.aclose()


# A .zip on a host without Range support is downloaded whole, up to this
# cap (see helpers/remote_zip.py); preview_zip quotes it in its error.
_MAX_NO_RANGE_ZIP_BYTES = 400 * 1024 * 1024
_NO_RANGE_ZIP_ENV = "ECUADOR_MCP_NO_RANGE_ZIP_MB"
_NO_RANGE_ZIP_MAX_MB = 1024


def _no_range_zip_limit() -> int:
    """Cap for a .zip downloaded whole: 400 MB, or ECUADOR_MCP_NO_RANGE_ZIP_MB.

    The SRI's province RUC files are 2 to 156 MB on a host without Range. Up to
    20 MB they stay in memory; beyond that they go to a temporary file (and stay
    there for the 5-minute cache, up to two files), so the ceiling is a disk
    size, 1024 MB, that an operator can lower or raise.
    """
    raw = os.getenv(_NO_RANGE_ZIP_ENV, "").strip()
    if raw.isdigit() and int(raw) > 0:
        return min(int(raw), _NO_RANGE_ZIP_MAX_MB) * 1024 * 1024
    return _MAX_NO_RANGE_ZIP_BYTES
