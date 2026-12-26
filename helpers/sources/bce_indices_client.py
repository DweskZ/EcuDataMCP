"""Client for BCE's site-wide "índice" archive pages — a WordPress plugin
(`sistema-gestion-editorial-bce`, its own "gestor de índices") that BCE uses
to publish year-by-year (or week-by-week) file archives for ~35 named
series: sector bulletins (petroleum, mining, cement), trade price indices,
EMOE/confidence indices, FX buy/sell, balance of payments, remittances,
weekly monetary bulletins, and more. Confirmed live 2026-09-01: every page
whose slug ends in "-indice"/"-indices" (found via the site's own
`wp-sitemap-posts-page-1.xml`) renders one static widget, fully
present in the initial HTML -- no AJAX, no admin-ajax round trip needed
(a third one, the annual list, was found 2026-12-26):

- `.bce-gi` (annual/quarterly/monthly cadence): a year-tab bar plus one
  `.bce-gi-panel` per year, each holding `.bce-gi-card` entries (one per
  period) with a period label, a direct file link, and a format tag.
- `.bce-gi-weekly` (weekly cadence, e.g. the weekly monetary bulletin):
  year cards, each expanding to month groups of `.bce-gi-weekly-link`
  entries (week number + Spanish long-form date + direct file link).
- `.bce-gi-annual-compact` (one file per year, e.g. the statistical yearbook):
  a flat list of `.bce-gi-annual-card` entries (year, title, file link).

Not a duplicate of BCEData/IEM (helpers/sources/bce_client.py,
helpers/sources/bce_iem_client.py): these are named published documents (PDF/XLSX/
HTML reports), most with no equivalent numeric series in either. May
overlap in *topic* with helpers/sources/bce_remesas_client.py (there is a
"Boletín Analítico de Evolución de las Remesas" índice page) -- that is a
different artifact (an analytical bulletin, not the raw remittance series
BCEData/bce_remesas_client already expose) and is left as a separate,
distinctly-named catalog entry rather than merged.

Because building the catalog means fetching every discovered page once
(there is no lighter-weight index of titles), the catalog itself caches
the fully parsed archive per page -- `search_indices` returns summaries
only (to keep responses agent-sized); `get_archivo` reads the already-
cached items for one page, no second fetch needed.

2026-09-09: a full sitewide sweep (fetch every sitemap URL, check for the
widget's own CSS class directly instead of trusting the slug) found 6 more
pages rendering this widget whose slug doesn't end in "-indice(s)" --
4 real, non-duplicate additions (Mercado Interbancario, Entorno
Macroeconómico, Cifras Económicas del Ecuador, Información Histórica de
Tasas Máximas y Referenciales) hardcoded into `_EXTRA_SLUGS` below, and 2
confirmed duplicates deliberately excluded (see `_EXTRA_SLUGS` docstring).
Re-running that full sweep on every request would be far too expensive, so
`_discover_paginas` only looks up these hand-verified slugs' sitemap entry
directly, rather than repeating the sweep.
"""

from __future__ import annotations

import asyncio
import logging
import re
from html import unescape
from typing import Any
from urllib.parse import urljoin, urlsplit

from helpers.cache import TtlCache
from helpers.csv_reader import download_bytes
from helpers.logging import MAIN_LOGGER_NAME
from helpers.sources.bce_client import raise_if_rejected
from helpers.text_utils import month_number
from helpers.text_utils import strip_accents as _strip

logger = logging.getLogger(MAIN_LOGGER_NAME)

_BASE = "https://contenido.bce.fin.ec"
_SITEMAP_URL = f"{_BASE}/wp-sitemap-posts-page-1.xml"
_SOURCE_NAME = "Banco Central del Ecuador — Índices de publicaciones"

# The set of "-indice" pages themselves changes rarely (new pages are added
# a few times a year); the content within each (new periods) changes as
# often as weekly. 6h matches the TTL other publication-list clients in
# this project use (helpers/sources/bce_publicaciones_client.py, sri_client.py).
_PAGE_FETCH_CONCURRENCY = 6
_catalog_cache = TtlCache(ttl_seconds=21600.0, max_entries=1, persist="bce_indices_catalog")
_fetch_lock = asyncio.Lock()

_WS_RE = re.compile(r"\s+")
_SITEMAP_ENTRY_RE = re.compile(
    r"<url><loc>(?P<url>[^<]+)</loc><lastmod>(?P<lastmod>[^<]+)</lastmod></url>"
)
_INDICE_SLUG_RE = re.compile(r"-indices?(?:-\d+)?/?$", re.IGNORECASE)

# Pages confirmed live 2026-09-09 to render the same `.bce-gi`/`.bce-gi-weekly`
# widget but whose slug doesn't end in "-indice(s)" -- found by fetching
# every URL in the sitemap and checking for the widget's own CSS class
# directly, instead of trusting the slug pattern above. Same rationale as
# `_EXTRA_TOPICS` in helpers/sources/inec_client.py: a small, hand-verified set
# outside the slug-based discovery, since re-running that full sitewide
# sweep on every request would be far too expensive.
#
# Two sibling pages found in the same sweep were deliberately excluded as
# confirmed duplicates, not oversights:
#   - "reporte-monetario-semanal" -- identical file count and year range
#     (349 archivos, 2020-2026) to "reporte-monetario-semanal-indices",
#     already in the slug-based catalog. Same content, second URL.
#   - "iem-publicaciones" -- this is the IEM bulletin archive itself
#     (367 archivos, 1996-2026), already fully covered structurally by
#     helpers/sources/bce_iem_client.py's own IEM_ARCHIVE_URL (search_bce_iem/
#     get_bce_iem_table already parse each bulletin into individual
#     tables; this page is just its raw link list).
_EXTRA_SLUGS = (
    "tasas-de-interes-menu-tab",
    "presentacion-coyuntural",
    "cifras-economicas-del-ecuador",
    "informacion-historica-de-tasas-maximas-y-referenciales",
    "boletin-anuario",
)

_GI_ROOT_RE = re.compile(r'<section class="(?P<classes>bce-gi(?:\s[\w-]+)?)"', re.IGNORECASE)
_GI_WEEKLY_ROOT_RE = re.compile(
    r'<section class="bce-gi-weekly"[^>]*aria-label="(?P<titulo>[^"]*)"'
)
_GI_TITLE_RE = re.compile(r'<div class="bce-gi-title">.*?<h2>(?P<titulo>.*?)</h2>', re.DOTALL)
_GI_PANEL_RE = re.compile(
    r'<div class="bce-gi-panel[^"]*" data-year="(?P<anio>\d+)"\s*>(?P<body>.*?)'
    # "bce-gi-panel" is also a prefix of "bce-gi-panelhead" (the summary div
    # inside each panel's own body) -- the lookahead must require a quote or
    # space right after "panel", or it stops at the panel's own head instead
    # of the next year's panel.
    r'(?=<div class="bce-gi-panel(?:"|\s)|\Z)',
    re.DOTALL,
)
_GI_CARD_RE = re.compile(r'<article class="bce-gi-card[^"]*">(?P<body>.*?)</article>', re.DOTALL)
_CARD_HREF_RE = re.compile(r'<a[^>]*href="(?P<href>[^"]+)"')
_CARD_LABEL_RE = re.compile(r"<strong>(?P<label>.*?)</strong>", re.DOTALL)
_CARD_DESC_RE = re.compile(r'<p class="bce-gi-month-desc">(?P<desc>.*?)</p>', re.DOTALL)
_CARD_TAGS_RE = re.compile(r'<div class="bce-gi-tags">(?P<body>.*?)</div>', re.DOTALL)
_TAG_SPAN_RE = re.compile(r"<span>(?P<tag>.*?)</span>", re.DOTALL)

_GI_WEEKLY_TITLE_RE = re.compile(r'<h2 class="bce-gi-weekly-title">(?P<titulo>.*?)</h2>', re.DOTALL)
_GI_WEEKLY_PANEL_RE = re.compile(
    # A non-active panel carries a trailing `hidden` attribute instead of a
    # bare closing `>` (confirmed live: only the current year's panel omits
    # it) -- match any attributes between the year and the tag close.
    r'<section class="bce-gi-weekly-panel" data-year="(?P<anio>\d+)"[^>]*>(?P<body>.*?)'
    r'(?=<section class="bce-gi-weekly-panel|\Z)',
    re.DOTALL,
)
_GI_WEEKLY_LINK_RE = re.compile(
    r'<a class="bce-gi-weekly-link"[^>]*href="(?P<href>[^"]+)"[^>]*>'
    r'.*?<span class="week-nro">(?P<nro>.*?)</span>'
    r'.*?<span class="week-date">(?P<fecha>.*?)</span>',
    re.DOTALL,
)
_GI_ANNUAL_TITLE_RE = re.compile(
    r'<div class="bce-gi-annual-title">.*?<h2>(?P<titulo>.*?)</h2>', re.DOTALL
)
_GI_ANNUAL_CARD_RE = re.compile(
    r'<article class="bce-gi-annual-card">.*?<h3>(?P<anio>\d{4})</h3>.*?<p>(?P<desc>.*?)</p>'
    r'.*?href="(?P<href>[^"]+)".*?</article>',
    re.DOTALL,
)
_FECHA_TEXTO_RE = re.compile(r"(\d{1,2})\s+de\s+(\w+)\s+de\s+(\d{4})", re.IGNORECASE)


_FORMATOS_POR_EXTENSION = {
    "pdf": "PDF",
    "xlsx": "XLSX",
    "xls": "XLS",
    "csv": "CSV",
    "zip": "ZIP",
    "html": "HTML",
    "htm": "HTML",
}


def _clean_text(html_fragment: str) -> str:
    without_tags = re.sub(r"<[^>]+>", " ", html_fragment)
    return _WS_RE.sub(" ", without_tags).strip()


def _parse_fecha(texto: str) -> str | None:
    """ "9 de enero de 2026" -> "2026-01-09"; None if unrecognized."""
    m = _FECHA_TEXTO_RE.search(texto)
    if not m:
        return None
    dia, mes_texto, anio = m.groups()
    mes = month_number(mes_texto)
    if mes is None:
        return None
    return f"{int(anio):04d}-{mes:02d}-{int(dia):02d}"


def _formato_from_url(url: str) -> str:
    path = urlsplit(url).path
    if "." not in path.rsplit("/", 1)[-1]:
        return "DESCONOCIDO"
    ext = path.rsplit(".", 1)[-1].lower()
    return _FORMATOS_POR_EXTENSION.get(ext, ext.upper())


def _absolute(href: str) -> str:
    return href if href.startswith("http") else urljoin(_BASE, href)


def _parse_gi_cards(html: str) -> tuple[str, str, list[dict[str, Any]]]:
    """Parse a `.bce-gi` (year-tabs) widget. Returns (titulo, cadencia, items)."""
    root_m = _GI_ROOT_RE.search(html)
    cadencia = ""
    if root_m:
        classes = root_m.group("classes").split()
        cadencia = next((c[len("bce-gi-") :] for c in classes if c.startswith("bce-gi-")), "")
    title_m = _GI_TITLE_RE.search(html)
    titulo = _clean_text(title_m.group("titulo")) if title_m else ""

    items: list[dict[str, Any]] = []
    for panel_m in _GI_PANEL_RE.finditer(html):
        anio = int(panel_m.group("anio"))
        for card_m in _GI_CARD_RE.finditer(panel_m.group("body")):
            body = card_m.group("body")
            href_m = _CARD_HREF_RE.search(body)
            label_m = _CARD_LABEL_RE.search(body)
            if not href_m or not label_m:
                continue
            desc_m = _CARD_DESC_RE.search(body)
            tags_m = _CARD_TAGS_RE.search(body)
            formatos = (
                [_clean_text(t) for t in _TAG_SPAN_RE.findall(tags_m.group("body"))]
                if tags_m
                else []
            )
            url = _absolute(href_m.group("href"))
            items.append(
                {
                    "anio": anio,
                    "periodo": _clean_text(label_m.group("label")),
                    "descripcion": _clean_text(desc_m.group("desc")) if desc_m else None,
                    "fecha": None,
                    "fecha_texto": None,
                    "url": url,
                    "formato": "/".join(formatos) if formatos else _formato_from_url(url),
                }
            )
    return titulo, cadencia, items


def _parse_gi_weekly(html: str) -> tuple[str, list[dict[str, Any]]]:
    """Parse a `.bce-gi-weekly` widget. Returns (titulo, items)."""
    title_m = _GI_WEEKLY_TITLE_RE.search(html)
    if title_m:
        titulo = _clean_text(title_m.group("titulo"))
    else:
        root_m = _GI_WEEKLY_ROOT_RE.search(html)
        titulo = _clean_text(root_m.group("titulo")) if root_m else ""

    items: list[dict[str, Any]] = []
    for panel_m in _GI_WEEKLY_PANEL_RE.finditer(html):
        anio = int(panel_m.group("anio"))
        for link_m in _GI_WEEKLY_LINK_RE.finditer(panel_m.group("body")):
            fecha_texto = _clean_text(link_m.group("fecha"))
            url = _absolute(link_m.group("href"))
            items.append(
                {
                    "anio": anio,
                    "periodo": _clean_text(link_m.group("nro")),
                    "descripcion": None,
                    "fecha": _parse_fecha(fecha_texto),
                    "fecha_texto": fecha_texto,
                    "url": url,
                    "formato": _formato_from_url(url),
                }
            )
    return titulo, items


def _parse_gi_annual(html: str) -> tuple[str, list[dict[str, Any]]]:
    """Parse a `.bce-gi-annual-compact` widget. Returns (titulo, items)."""
    title_m = _GI_ANNUAL_TITLE_RE.search(html)
    items = [
        {
            "anio": int(m.group("anio")),
            "periodo": unescape(_clean_text(m.group("desc"))),
            "descripcion": None,
            "fecha": None,
            "fecha_texto": None,
            "url": (url := _absolute(m.group("href"))),
            "formato": _formato_from_url(url),
        }
        for m in _GI_ANNUAL_CARD_RE.finditer(html)
    ]
    return _clean_text(title_m.group("titulo")) if title_m else "", items


def _parse_pagina(url: str, html: str) -> dict[str, Any] | None:
    """Parse one índice page. Returns None if it carries no known widget
    (a false positive from the sitemap's slug-based filter)."""
    if _GI_WEEKLY_TITLE_RE.search(html) or _GI_WEEKLY_ROOT_RE.search(html):
        titulo, items = _parse_gi_weekly(html)
        cadencia = "semanal"
    elif _GI_ROOT_RE.search(html):
        titulo, cadencia, items = _parse_gi_cards(html)
    elif _GI_ANNUAL_TITLE_RE.search(html):
        titulo, items = _parse_gi_annual(html)
        cadencia = "anual"
    else:
        return None

    anios = [item["anio"] for item in items]
    slug = url.rstrip("/").rsplit("/", 1)[-1]
    return {
        "pagina_id": slug,
        "titulo": titulo or slug,
        "url": url,
        "cadencia": cadencia or None,
        "total_archivos": len(items),
        "rango_anios": [min(anios), max(anios)] if anios else None,
        "archivos": items,
    }


async def _discover_paginas() -> list[dict[str, str]]:
    content, truncated = await download_bytes(_SITEMAP_URL)
    if truncated:
        raise ValueError(f"El sitemap de {_SITEMAP_URL} superó el límite de descarga.")
    raise_if_rejected(content)
    xml = content.decode("utf-8", errors="replace")
    entries = {m.group("url"): m.group("lastmod") for m in _SITEMAP_ENTRY_RE.finditer(xml)}

    candidatos = [
        {"url": url, "lastmod": lastmod}
        for url, lastmod in entries.items()
        if _INDICE_SLUG_RE.search(url)
    ]
    candidatos_urls = {c["url"] for c in candidatos}
    for slug in _EXTRA_SLUGS:
        extra_url = next((url for url in entries if url.rstrip("/").endswith(f"/{slug}")), None)
        if extra_url is None or extra_url in candidatos_urls:
            continue
        candidatos.append({"url": extra_url, "lastmod": entries[extra_url]})
    return candidatos


async def _fetch_catalog() -> tuple[list[dict[str, Any]], list[str]]:
    """Fresh fetch, or the last good copy when the source fails (see TtlCache.serve_stale)."""
    try:
        catalog, paginas_fallidas = await _fetch_catalog_fresh()
        if catalog:
            return catalog, paginas_fallidas
        if paginas_fallidas:
            raise ValueError(
                "No se pudo leer ninguna página de índices del BCE; reintenta en unos minutos"
            )
    except Exception as exc:
        stale = _catalog_cache.serve_stale("catalog", exc)
        if stale is None:
            raise
        return stale, []
    # Everything answered and nothing was recognized: the site changed.
    stale = _catalog_cache.serve_stale(
        "catalog", ValueError("Ninguna página de índices del BCE tiene el formato conocido")
    )
    return (stale, []) if stale is not None else ([], [_SITEMAP_URL])


async def _fetch_catalog_fresh() -> tuple[list[dict[str, Any]], list[str]]:
    """The catalog plus the URLs of pages that failed to download.

    A page without a recognized widget is a valid "not an índice page"
    outcome, not a failure; a download error or a truncated body is.
    """
    cached = _catalog_cache.get("catalog")
    if cached is not None:
        return cached, []

    async with _fetch_lock:
        cached = _catalog_cache.get("catalog")
        if cached is not None:
            return cached, []

        logger.info("Descubriendo páginas de índices de publicaciones del BCE")
        candidatos = await _discover_paginas()
        semaphore = asyncio.Semaphore(_PAGE_FETCH_CONCURRENCY)

        async def fetch_one(
            candidato: dict[str, str],
        ) -> tuple[dict[str, Any] | None, str | None]:
            async with semaphore:
                try:
                    content, truncated = await download_bytes(candidato["url"])
                    if truncated:
                        logger.warning(
                            "La página de índice %s superó el límite de descarga",
                            candidato["url"],
                        )
                        return None, candidato["url"]
                    raise_if_rejected(content)
                    html = content.decode("utf-8", errors="replace")
                    parsed = _parse_pagina(candidato["url"], html)
                    if parsed is not None:
                        parsed["actualizado_sitemap"] = candidato["lastmod"]
                    return parsed, None
                except Exception as exc:
                    logger.warning(
                        "No se pudo leer la página de índice %s: %s", candidato["url"], exc
                    )
                    return None, candidato["url"]

        results = await asyncio.gather(*(fetch_one(c) for c in candidatos))
        catalog = [entry for entry, _ in results if entry is not None]
        paginas_fallidas = [url for _, url in results if url is not None]
        # Same "don't cache an apparently-broken/empty scrape" rationale as
        # helpers/sources/bce_remesas_client.py and helpers/sources/bce_publicaciones_client.py;
        # a partial catalog (one page failed) must not stick for the whole TTL
        # either (see helpers/sources/bce_client.py), so the next call retries it.
        if catalog and not paginas_fallidas:
            _catalog_cache.set("catalog", catalog)
        return catalog, paginas_fallidas


def clear_cache() -> None:
    """Clear the índices catalog cache; useful for refresh jobs and tests."""
    _catalog_cache.clear()


def _resumen(entry: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in entry.items() if k != "archivos"}


def _nota_catalogo_incompleto(paginas_fallidas: list[str]) -> str:
    if not paginas_fallidas:
        return ""
    return (
        f". El catálogo quedó incompleto: no se pudieron leer {len(paginas_fallidas)} "
        f"página(s) del BCE ({', '.join(paginas_fallidas[:3])}); reintenta en unos minutos"
    )


async def search_indices(query: str = "") -> dict[str, Any]:
    """
    List (optionally filtered) BCE "índice" archive pages — one per named
    publication series (sector bulletins, trade price indices, EMOE/
    confidence indices, FX buy/sell, balance of payments, weekly monetary
    bulletins, etc.), each with a year-by-year or week-by-week file archive.

    Returns summaries only (title, page URL, cadence, year range, file
    count) — call get_bce_indice_archivo with the returned pagina_id to read
    the actual file list for one page.

    Args:
        query: Free text matched (accent-insensitive) against the page's
            title or URL. Empty returns all discovered pages.
    """
    catalog, paginas_fallidas = await _fetch_catalog()
    q = _strip(query)
    matched = [
        entry
        for entry in catalog
        if not q or q in _strip(entry["titulo"]) or q in _strip(entry["url"])
    ]
    return {
        "total": len(matched),
        "total_paginas": len(catalog),
        "paginas_fallidas": paginas_fallidas,
        "source": _SOURCE_NAME,
        "paginas": [_resumen(entry) for entry in matched],
    }


_MAX_ARCHIVOS = 200
_DEFAULT_MAX_ARCHIVOS = 30


async def get_archivo(
    pagina_id: str, anio: int = 0, max_archivos: int = _DEFAULT_MAX_ARCHIVOS
) -> dict[str, Any]:
    """
    Read the file archive for one BCE "índice" page (from search_bce_indices).

    Args:
        pagina_id: The page's slug, from search_bce_indices' `pagina_id`
            field (e.g. "boletin-analitico-del-sector-petrolero-indice").
        anio: Restrict to one calendar year. 0 returns all years found.
        max_archivos: Cap on returned files (most recent first),
            1-200. Use `anio` to reach further back than the cap allows.
    """
    catalog, paginas_fallidas = await _fetch_catalog()
    entry = next((e for e in catalog if e["pagina_id"] == pagina_id.strip()), None)
    if entry is None:
        raise ValueError(
            f"Página de índice '{pagina_id}' no encontrada"
            + _nota_catalogo_incompleto(paginas_fallidas)
        )

    archivos = entry["archivos"]
    if anio:
        archivos = [item for item in archivos if item["anio"] == anio]
    # The BCE lists years newest first but each year from January on; reverse
    # inside the year, or the cap would drop the latest files (the sort is
    # stable, so it keeps the reversed order within a year).
    newest_last = archivos[::-1]
    archivos = sorted(newest_last, key=lambda item: -(item["anio"] or 0))
    cap = min(max(max_archivos, 1), _MAX_ARCHIVOS)
    limitado = archivos[:cap]
    return {
        "source": _SOURCE_NAME,
        "pagina": _resumen(entry),
        "total_archivos": len(archivos),
        "archivos_mostrados": len(limitado),
        "truncado": len(archivos) > len(limitado),
        "archivos": limitado,
    }
