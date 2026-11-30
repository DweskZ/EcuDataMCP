"""SHA-256 hashing of IEM catalog files for reproducible archive audits."""

from __future__ import annotations

import asyncio
import hashlib
from typing import Any

import httpx

from helpers.safe_download import safe_stream
from helpers.user_agent import USER_AGENT

_HASH_CONCURRENCY = 4
_MAX_HASH_FILES = 5000


async def _hash_url(url: str, session: httpx.AsyncClient) -> dict[str, Any]:
    """Hash one complete XLSX without applying the preview-size limit."""
    digest = hashlib.sha256()
    total = 0
    async with safe_stream(session, url, timeout=120.0) as response:
        response.raise_for_status()
        async for chunk in response.aiter_bytes(chunk_size=256 * 1024):
            digest.update(chunk)
            total += len(chunk)
    return {"sha256": digest.hexdigest(), "bytes": total}


async def hash_catalog_tables(
    tables: list[dict[str, Any]], max_files: int = _MAX_HASH_FILES
) -> dict[str, Any]:
    """Hash a bounded set of IEM file links for reproducible archive audits.

    Several table entries can share one URL -- every member of a pre-Oct-2016
    bulk ZIP carries that same ZIP's URL (see _fetch_legacy_zip_tables, which
    sets "url" to the ZIP itself for each of its ~60-90 members), so hashing
    per table entry would re-download and re-hash the identical file dozens
    of times per bulletin. Each unique URL is downloaded and hashed exactly
    once; the result is applied to every table entry that shares it.
    max_files therefore bounds actual downloads (unique URLs), not the
    (possibly much larger) count of table entries.
    """
    max_files = min(max(max_files, 1), _MAX_HASH_FILES)
    unique_urls: list[str] = []
    seen_urls: set[str] = set()
    for table in tables:
        url = table["url"]
        if url not in seen_urls:
            seen_urls.add(url)
            unique_urls.append(url)
    selected_urls = unique_urls[:max_files]
    selected_url_set = set(selected_urls)
    omitted = max(0, len(unique_urls) - len(selected_urls))
    semaphore = asyncio.Semaphore(_HASH_CONCURRENCY)

    async def hash_one(url: str, session: httpx.AsyncClient) -> tuple[str, dict[str, Any]]:
        async with semaphore:
            try:
                result = await _hash_url(url, session)
                return url, {**result, "ok": True}
            except Exception as exc:
                return url, {"ok": False, "error": str(exc)}

    async with httpx.AsyncClient(headers={"User-Agent": USER_AGENT}, timeout=120.0) as session:
        hashed_by_url = dict(
            await asyncio.gather(*(hash_one(url, session) for url in selected_urls))
        )

    results = [
        {**table, **hashed_by_url[table["url"]]}
        for table in tables
        if table["url"] in selected_url_set
    ]
    return {
        "total_archivos": len(tables),
        "urls_unicas": len(unique_urls),
        "archivos_consultados": len(results),
        "archivos_omitidos_por_limite": omitted,
        "archivos_exitosos": sum(1 for result in results if result["ok"]),
        "archivos_con_error": sum(1 for result in results if not result["ok"]),
        "resultados": results,
    }
