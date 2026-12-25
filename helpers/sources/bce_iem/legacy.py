"""Older IEM bulletin eras: bulk-ZIP member ids and frameset section tables.

Bulletins before No. 1976 (October 2016) never link individual XLSX; see the
comment above _LEGACY_XLS_MEMBER_RE for the two eras.
"""

from __future__ import annotations

import logging
import re
from datetime import UTC, datetime
from html import unescape
from html.parser import HTMLParser
from typing import Any
from urllib.parse import urljoin

from helpers.csv_reader import download_bytes
from helpers.logging import MAIN_LOGGER_NAME
from helpers.sources.bce_iem.pages import _WS_RE, _clean
from helpers.text_utils import strip_accents as _strip

logger = logging.getLogger(MAIN_LOGGER_NAME)

# One frameset-era "section" can be a prose methodology note instead of a
# data table (confirmed live, bulletin No. 1820: a single <TD colspan=30>
# wrapping several paragraphs) -- cap any one cell's text so it can't blow
# up an otherwise agent-sized response.
_MAX_FRAMESET_CELL_CHARS = 500

# Bulletins before No. 1976 (October 2016) never link individual XLSX on the
# bulletin page at all -- confirmed live 2026-09-02 there are actually two
# older eras, not one:
#   - No. 1854-1975 (Aug 2006 - Sep 2016, ~122 bulletins): modern-ish
#     href="..." markup, bulk-ZIP-only. The ZIP already has one legacy .xls
#     per table, same IEM-{n} numbering as today, just packaged differently
#     -- not an unknown format. Handled by bce_iem_client._fetch_legacy_zip_tables.
#   - No. 1727-1853 (Jan 1996 - Jul 2006, ~126 bulletins): pre-modern-HTML
#     frameset pages (uppercase, unquoted <A HREF = ... TARGET="_top">,
#     confirmed live on No. 1800/1780) that link to ~60 per-SECTION .htm
#     pages instead of a table or a ZIP directly. The table data lives
#     nowhere else -- it's a raw HTML <TABLE> embedded in each section
#     page, with real ROWSPAN/COLSPAN multi-level headers and no closing
#     </TR>/</TH>/</TD> tags (implicit-close markup, pre-XHTML). Handled
#     by _fetch_legacy_frameset_tables/_TableGridParser below as a
#     layout-preserving grid (like the existing "vista" fallback for
#     unrecognized XLSX shapes) -- the header hierarchy is genuinely
#     irregular enough across bulletins that guessing a semantic
#     wide/long shape isn't attempted, same philosophy as _inspect_xlsx.
_LEGACY_XLS_MEMBER_RE = re.compile(r"\.xls$", re.IGNORECASE)

_LEGACY_FRAMESET_LINK_RE = re.compile(r"<A\s+HREF\s*=\s*(?P<url>[^\s>]+)", re.IGNORECASE)
_LEGACY_FRAMESET_SECTION_RE = re.compile(r"/m\d+_\d+\.htm$", re.IGNORECASE)
_LEGACY_FRAMESET_TITLE_RE = re.compile(r"<H\d[^>]*>(?P<title>.*?)</H\d>", re.IGNORECASE | re.DOTALL)


def _legacy_table_id(filename: str) -> str:
    """table_id for one member of a pre-Oct-2016 bulk ZIP.

    Deliberately a different shape from _TABLE_RE's "iem-NNN-e": whether a
    legacy "IEM-315.xls" is the same table as the modern "iem-315-e" is not
    confirmed (BCE's own section numbering could have shifted across a
    decade), and some legacy members don't even follow the IEM-NNN pattern
    at all (e.g. "5_SectorPetrolero.xls", "7_GraficosIDEAC.xls"). Prefixing
    every legacy id avoids silently implying an equivalence this client
    hasn't verified.
    """
    stem = re.sub(r"\.xls$", "", filename, flags=re.IGNORECASE)
    normalized = re.sub(r"[^a-z0-9]+", "-", stem.lower()).strip("-")
    return f"iem-legado-{normalized}"


class _TableGridParser(HTMLParser):
    """Collect one or more HTML <TABLE>s worth of (text, rowspan, colspan)
    cells, tolerating the pre-XHTML BCE markup this era actually uses: no
    closing </TR>/</TH>/</TD> at all. A tokenizer, not a tree builder, so
    it replicates the browser's implicit-close inference itself -- a new
    TR/TH/TD start tag ends whatever same-level element was open before
    it, exactly like handle_endtag would for well-formed markup.
    """

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.tables: list[list[list[tuple[str, int, int]]]] = []
        self._in_table = False
        self._rows: list[list[tuple[str, int, int]]] | None = None
        self._row: list[tuple[str, int, int]] | None = None
        self._cell: list[str] | None = None
        self._cell_span = (1, 1)

    def _close_cell(self) -> None:
        if self._cell is None or self._row is None:
            return
        text = _WS_RE.sub(" ", "".join(self._cell)).strip()
        if len(text) > _MAX_FRAMESET_CELL_CHARS:
            # Some "sections" in this era are prose notes, not data -- one
            # <TD colspan=30> wrapping a multi-paragraph methodology note
            # (confirmed live, bulletin No. 1820) is a real page, not a
            # parser bug. Cap it so one such cell can't blow up an
            # otherwise agent-sized response.
            text = text[:_MAX_FRAMESET_CELL_CHARS] + "…"
        rowspan, colspan = self._cell_span
        self._row.append((text, max(rowspan, 1), max(colspan, 1)))
        self._cell = None

    def _close_row(self) -> None:
        self._close_cell()
        if self._row is not None and self._rows is not None:
            self._rows.append(self._row)
        self._row = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag = tag.lower()
        if tag == "table":
            self._in_table = True
            self._rows = []
            self._row = None
            self._cell = None
            return
        if not self._in_table:
            return
        if tag == "tr":
            self._close_row()
            self._row = []
        elif tag in {"th", "td"}:
            self._close_cell()
            if self._row is None:
                self._row = []
            values = dict(attrs)
            try:
                rowspan = int(values.get("rowspan") or 1)
            except ValueError:
                rowspan = 1
            try:
                colspan = int(values.get("colspan") or 1)
            except ValueError:
                colspan = 1
            self._cell_span = (rowspan, colspan)
            self._cell = []

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if tag == "table" and self._in_table:
            self._close_row()
            if self._rows:
                self.tables.append(self._rows)
            self._in_table = False
            self._rows = None

    def handle_data(self, data: str) -> None:
        if self._cell is not None:
            self._cell.append(data)


def _expand_table_grid(rows: list[list[tuple[str, int, int]]]) -> list[list[str]]:
    """Resolve ROWSPAN/COLSPAN cells into a plain rectangular grid.

    Standard algorithm: track cells still "hanging" into future rows from
    an earlier ROWSPAN, filling them in before placing each row's own new
    cells at the first free column.
    """
    grid: list[list[str]] = []
    carry: dict[int, tuple[int, str]] = {}  # column -> (rows_remaining, text)
    for row in rows:
        col = 0
        out_row: list[str] = []

        def fill_carried(col: int, out_row: list[str]) -> int:
            while col in carry:
                remaining, text = carry[col]
                out_row.append(text)
                if remaining > 1:
                    carry[col] = (remaining - 1, text)
                else:
                    del carry[col]
                col += 1
            return col

        col = fill_carried(col, out_row)
        for text, rowspan, colspan in row:
            col = fill_carried(col, out_row)
            for offset in range(colspan):
                out_row.append(text)
                if rowspan > 1:
                    carry[col + offset] = (rowspan - 1, text)
            col += colspan
        # Cells hanging right of this row's last own cell belong to this row
        # too; left pending, they would shift the next row's values.
        while any(pending >= col for pending in carry):
            if col not in carry:
                out_row.append("")
                col += 1
            col = fill_carried(col, out_row)
        grid.append(out_row)
    return grid


def _legacy_frameset_table_id(title: str, fallback_index: int) -> str:
    """table_id for a frameset-era section table, derived from its own
    title text rather than the m{boletin}_{k}.htm index -- that index
    isn't confirmed stable across bulletins, but the section title (e.g.
    "1.1 Principales Indicadores Monetarios") is the same kind of stable,
    human-assigned label BCE still uses today."""
    normalized = re.sub(r"[^a-z0-9]+", "-", _strip(title).lower()).strip("-")
    if not normalized:
        normalized = f"seccion-{fallback_index}"
    return f"iem-legado-frameset-{normalized}"


async def _fetch_legacy_frameset_tables(
    bulletin: dict[str, Any], html: str
) -> list[dict[str, Any]]:
    """Discover section pages linked from a pre-Aug-2006 bulletin's
    uppercase/unquoted <A HREF = ...> frameset markup, which
    _parse_tables/_parse_complete_files' href="..." regex never matches."""
    section_urls: list[str] = []
    seen: set[str] = set()
    for match in _LEGACY_FRAMESET_LINK_RE.finditer(html):
        raw_url = match.group("url").strip("'\"")
        if not _LEGACY_FRAMESET_SECTION_RE.search(raw_url):
            continue
        url = urljoin(bulletin["url"], raw_url)
        if url in seen:
            continue
        seen.add(url)
        section_urls.append(url)

    tables: list[dict[str, Any]] = []
    for index, url in enumerate(section_urls, start=1):
        try:
            raw_section, truncated = await download_bytes(url)
        except Exception as exc:
            logger.warning("No se pudo leer la sección %s del boletín IEM: %s", url, exc)
            continue
        if truncated:
            continue
        section_html = raw_section.decode("cp1252", errors="replace")
        title_match = _LEGACY_FRAMESET_TITLE_RE.search(section_html)
        title = _clean(unescape(title_match.group("title"))) if title_match else f"Sección {index}"
        tables.append(
            {
                "table_id": _legacy_frameset_table_id(title, index),
                "titulo": title or f"Sección {index}",
                "seccion": "",
                "url": url,
                "formato_origen": "html_frameset",
                "boletin_numero": bulletin["numero"],
                "boletin_mes": bulletin["mes"],
                "boletin_anio": bulletin["anio"],
                "boletin_url": bulletin["url"],
                "catalogado_en": datetime.now(UTC).isoformat(),
            }
        )
    return tables
