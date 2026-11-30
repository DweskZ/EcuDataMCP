"""IEM bulletin index and bulletin page parsing: no I/O, no state."""

from __future__ import annotations

import re
from datetime import UTC, datetime
from html import unescape
from typing import Any
from urllib.parse import urljoin

IEM_INDEX_URL = (
    "https://contenido.bce.fin.ec/documentos/informacioneconomica/"
    "PublicacionesGenerales/IndiceIEM.html"
)
IEM_LATEST_PUBLICATIONS_URL = "https://contenido.bce.fin.ec/ultimas-publicaciones/"
IEM_ARCHIVE_URL = "https://contenido.bce.fin.ec/iem-publicaciones/"
_LINK_RE = re.compile(
    r'<a\s+[^>]*href=["\'](?P<url>[^"\']+)["\'][^>]*>(?P<label>.*?)</a>',
    re.IGNORECASE | re.DOTALL,
)
_BULLETIN_RE = re.compile(
    r"m(?P<number>\d{4})(?P<month>\d{2})(?P<year>\d{4})\.html?(?:$|[?#])",
    re.IGNORECASE,
)
_TABLE_RE = re.compile(r"(?P<name>IEM-(?P<number>\d+[\w-]*)-e)\.xlsx$", re.IGNORECASE)
_TAG_RE = re.compile(r"<[^>]+>")
_WS_RE = re.compile(r"\s+")


def _clean(text: str) -> str:
    return _WS_RE.sub(" ", unescape(_TAG_RE.sub(" ", text))).strip()


def _parse_bulletins(html: str) -> list[dict[str, Any]]:
    """Extract monthly bulletin pages from the IEM index, newest first."""
    bulletins: list[dict[str, Any]] = []
    for match in _LINK_RE.finditer(html):
        raw_url = unescape(match.group("url"))
        parsed = _BULLETIN_RE.search(raw_url.split("?", 1)[0])
        if parsed is None:
            continue
        bulletins.append(
            {
                "numero": int(parsed.group("number")),
                "mes": int(parsed.group("month")),
                "anio": int(parsed.group("year")),
                "titulo": _clean(match.group("label")),
                "url": urljoin(IEM_INDEX_URL, raw_url),
            }
        )
    return sorted(bulletins, key=lambda item: item["numero"], reverse=True)


def _merge_bulletins(*bulletin_lists: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Merge bulletin discoveries, preferring the first occurrence per number."""
    merged: dict[int, dict[str, Any]] = {}
    for bulletins in bulletin_lists:
        for bulletin in bulletins:
            merged.setdefault(bulletin["numero"], bulletin)
    return sorted(merged.values(), key=lambda item: item["numero"], reverse=True)


def _parse_complete_files(html: str, bulletin: dict[str, Any]) -> list[dict[str, Any]]:
    """Catalog complete PDF/ZIP downloads linked by one bulletin page."""
    files: list[dict[str, Any]] = []
    seen: set[str] = set()
    for match in _LINK_RE.finditer(html):
        raw_url = unescape(match.group("url"))
        filename = raw_url.split("?", 1)[0].rsplit("/", 1)[-1]
        suffix = filename.lower()
        if not suffix.endswith((".pdf", ".zip")):
            continue
        url = urljoin(bulletin["url"], raw_url)
        if url in seen:
            continue
        seen.add(url)
        files.append(
            {
                "nombre": filename,
                "tipo": "pdf" if suffix.endswith(".pdf") else "zip",
                "titulo": _clean(match.group("label")) or filename,
                "url": url,
                "boletin_numero": bulletin["numero"],
                "boletin_mes": bulletin["mes"],
                "boletin_anio": bulletin["anio"],
            }
        )
    return files


def _section_before(html: str, position: int) -> str:
    """Best-effort section label immediately before a table link.

    IEM is hand-authored HTML rather than an API.  The table title is the
    authoritative searchable label; this breadcrumb is only helpful context.
    """
    nearby = _clean(html[max(0, position - 900) : position])
    matches = re.findall(r"(?:^|\s)([1-4](?:\.\d+){0,2}\s+[^\n]+)", nearby)
    return matches[-1].strip() if matches else ""


def _parse_tables(html: str, bulletin: dict[str, Any]) -> list[dict[str, Any]]:
    tables: list[dict[str, Any]] = []
    seen: set[str] = set()
    for match in _LINK_RE.finditer(html):
        raw_url = unescape(match.group("url"))
        filename = raw_url.split("?", 1)[0].rsplit("/", 1)[-1]
        file_match = _TABLE_RE.search(filename)
        if file_match is None:
            continue
        table_id = file_match.group("name").lower()
        if table_id in seen:
            continue
        seen.add(table_id)
        tables.append(
            {
                "table_id": table_id,
                "titulo": _clean(match.group("label")) or table_id,
                "seccion": _section_before(html, match.start()),
                "url": urljoin(bulletin["url"], raw_url),
                "boletin_numero": bulletin["numero"],
                "boletin_mes": bulletin["mes"],
                "boletin_anio": bulletin["anio"],
                "boletin_url": bulletin["url"],
                "catalogado_en": datetime.now(UTC).isoformat(),
            }
        )
    return tables
