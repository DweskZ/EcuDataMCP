"""Client for INEC's Ecuador en Cifras site (ecuadorencifras.gob.ec).

Two independent discovery layers, kept separate because they cover
different things and neither subsumes the other:

1. **Topic pages** (`search_topics`/`get_topic_files`, the original layer).
   Each topic (IPC, ENEMDU, ENSANUT, pobreza, comercio exterior...) has its
   own plain WordPress page listing its latest technical bulletin,
   methodology, and historical series as direct file links
   (PDF/XLSX/CSV/ZIP) -- no JS involved, confirmed live. The topic list is
   scraped from the site's nav menu, which turns out to NOT be identical on
   every page (confirmed live: the menu on `estadisticas-laborales-enemdu/`
   has ~109 entries including `enemdu-anual/`/`enemdu-trimestral/` that
   never appear in the menu on the IPC seed page) -- so multiple seed pages
   are merged to reduce, not eliminate, that gap. Some topic pages are also
   themselves stale (a page can go years without a new file being linked
   from it, even while INEC keeps publishing that same topic -- see layer 2
   below), see RESEARCH.md § Novena pasada for the audit that found this.

2. **Publications via the WordPress REST API**
   (`search_publicaciones`/`get_publicacion_files`, layer 2). INEC's
   monthly/quarterly/annual bulletins are WordPress *posts*, not page edits,
   and the site exposes the public, unauthenticated core WP REST API at
   `/wp-json/wp/v2/`. This is authoritative and always current (confirmed
   live: 1,707 posts total, newest within days of being checked) --
   `/institucional/noticias/` and `/institucional/boletines/` are just
   category-filtered HTML views of this same collection, not a separate
   source. Prefer this layer for "what's the latest X" questions; prefer
   topic pages for "what operations does INEC even run" browsing, since the
   REST API has no single query that reconstructs the curated topic
   taxonomy (WP categories are broad subject buckets like "Economía
   Laboral", not one category per statistical operation).

This is INEC's aggregate/published-indicator layer overall: it covers
content ANDA's microdata catalog (`helpers/sources/anda_client.py`) structurally
cannot (index-type operations like IPC show up in ANDA as metadata-only
stubs with no downloadable microdata).

The bare domain root (`/`) and the `/estadisticas/` path are NOT usable as
topic-menu seeds: `/` serves a `W3 Total Cache`-cached meta-refresh shell
last generated 2021-06-16, and `/estadisticas/` serves an unrelated legacy
Liferay-era shell -- both dead ends confirmed live, see RESEARCH.md.
"""

from __future__ import annotations

import asyncio
import logging
import re
from datetime import UTC, datetime
from html import unescape
from typing import Any
from urllib.parse import unquote

import httpx

from helpers.cache import TtlCache
from helpers.csv_reader import download_bytes
from helpers.http_client import base_client
from helpers.logging import MAIN_LOGGER_NAME
from helpers.text_utils import strip_accents as _strip_accents

logger = logging.getLogger(MAIN_LOGGER_NAME)

# Two seed pages, not one: confirmed live that the site's nav menu differs
# by page, so a single seed misses real topics (e.g. the ENEMDU-specific
# pages only appear in the menu on an employment-related page, never on the
# IPC one). Merged and deduped in _fetch_topics.
_SEED_PAGE_URLS = (
    "https://www.ecuadorencifras.gob.ec/indice-de-precios-al-consumidor/",
    "https://www.ecuadorencifras.gob.ec/estadisticas-laborales-enemdu/",
)

# Confirmed-real pages that aren't reachable from either seed page's menu at
# all (same "menu isn't the same on every page" gap the seeds above exist to
# reduce) -- added by hand as they're found rather than hunting for a third
# seed page every time. The geoportal micrositio hosts the official
# Clasificador Geográfico Estadístico (DPA codes/shapefiles) for every year
# 2001-2026; confirmed live it has no menu entry pointing to it anywhere.
_SITE_PREFIX_EC = "https://www.ecuadorencifras.gob.ec/"
_EXTRA_TOPICS = (
    {
        "nombre": "Geoportal / Clasificador Geográfico Estadístico (DPA)",
        "url": (
            "https://www.ecuadorencifras.gob.ec/documentos/web-inec/"
            "Geografia_Estadistica/Micrositio_geoportal/index.html"
        ),
    },
    # Historical death-registry microdata: the menu only links the latest year
    # (Defunciones Generales 2024), so earlier years are invisible without these.
    {
        "nombre": "Defunciones generales y fetales: bases de datos 1990-2015",
        "url": _SITE_PREFIX_EC + "defunciones-generales-y-fetales-bases-de-datos/",
    },
    {
        "nombre": "Nacimientos y defunciones 2017",
        "url": _SITE_PREFIX_EC + "nacimientos-y-defunciones-2017/",
    },
    {
        "nombre": "Nacimientos y defunciones 2018",
        "url": _SITE_PREFIX_EC + "nacimientos-y-defunciones-2018/",
    },
    {
        "nombre": "Defunciones generales 2019",
        "url": _SITE_PREFIX_EC + "defunciones-generales-2019/",
    },
    {
        "nombre": "Laboratorio de Dinámica Laboral y Empresarial (LDLE)",
        "url": "https://www.ecuadorencifras.gob.ec/laboratorio-de-dinamica-laboral-y-empresarial/",
    },
)
_SITE_PREFIX = "https://www.ecuadorencifras.gob.ec/"
_API_BASE = "https://www.ecuadorencifras.gob.ec/wp-json/wp/v2"

# Topic list changes only when INEC restructures its nav (rare); topic pages
# themselves are refreshed with new bulletins roughly monthly.
_topics_cache = TtlCache(ttl_seconds=21600.0, max_entries=1, persist="inec_topics")
_topic_files_cache = TtlCache(ttl_seconds=21600.0, max_entries=128)
_categories_cache = TtlCache(ttl_seconds=21600.0, max_entries=1, persist="inec_categories")
_publicacion_files_cache = TtlCache(ttl_seconds=21600.0, max_entries=256)
_fetch_lock = asyncio.Lock()

_TOPIC_LINK_RE = re.compile(
    r'<a class="mega-menu-link" href="(https://www\.ecuadorencifras\.gob\.ec/[^"]+)">'
    r"([^<]+)</a>"
)
# Top-level mega-menu entries can have dropdown children that use a
# different markup shape (a plain <a>, no mega-menu-link class, wrapped in
# an <li class="menu-item ...">) -- confirmed live: this is how ENEMDU's
# anual/trimestral/telefonica sub-pages are actually linked, missed by
# _TOPIC_LINK_RE alone.
_SUBMENU_LINK_RE = re.compile(
    r'<li[^>]*class="menu-item[^"]*"[^>]*>\s*'
    r'<a(?:\s+title="[^"]*")?\s+href="(https://www\.ecuadorencifras\.gob\.ec/[^"]+)">'
    r"([^<]+)"
)
_FILE_LINK_RE = re.compile(
    # Any path on the INEC host, not just /documentos/: the monthly IPCO index
    # ZIPs live under /wp-content/uploads/ and the 2010 census provincial
    # reports under /wp-content/descargas/. Some links have a doubled slash
    # (".ec//documentos/..."), and ENEMDU dictionaries are .rar files.
    r'href="(https?://(?:www\.)?ecuadorencifras\.gob\.ec/'
    r'[^"?#]+\.(pdf|xlsx|xlsm|xlsb|xls|ods|csv|zip|rar|7z|sav|dta|docx?))"',
    re.IGNORECASE,
)
# A URL that is itself one of those files (three menu entries are PDFs).
_FILE_URL_RE = re.compile(
    r"\.(pdf|xlsx|xlsm|xlsb|xls|ods|csv|zip|rar|7z|sav|dta|docx?)$", re.IGNORECASE
)
_TITLE_RE = re.compile(r"<title>(.*?)</title>", re.IGNORECASE | re.DOTALL)


_YEAR = r"(?:19\d\d|20[0-3]\d)"
_YEAR_RE = re.compile(rf"(?<!\d)({_YEAR})(?!\d)")
# Compact periods INEC uses in file names: 202501, 20250131 and 122017.
_YEAR_MONTH_RE = re.compile(
    rf"(?<!\d)({_YEAR})(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01])?(?!\d)"
    rf"|(?<!\d)(?:0[1-9]|1[0-2])({_YEAR})(?!\d)"
)
# "1950-2050": a population projection. Alone, "2050" is more often a code.
_PROJECTION_RE = re.compile(rf"(?<!\d){_YEAR}\s*(?:[-_–a ]+)\s*(20[4-9]\d|2100)(?!\d)")
# "24_04_2014": the day the file was made, not the period it covers.
_DATE_STAMP_RE = re.compile(rf"(?<!\d)\d{{1,2}}[-_ ]\d{{1,2}}[-_ ]{_YEAR}(?!\d)")


def _years_in(text: str) -> list[int]:
    found = [m.group(1) for m in _YEAR_RE.finditer(text)]
    found += [m.group(1) for m in _PROJECTION_RE.finditer(text)]
    found += [m.group(1) or m.group(2) for m in _YEAR_MONTH_RE.finditer(text)]
    return sorted({int(y) for y in found})


def _period_from_url(url: str) -> tuple[int | None, int | None, str | None]:
    """(first year, last year, origin) of a file, from its name, else its folder.

    A name with several years ("Series_historicas_2014-2025") is a range.
    The folder year is often the publication year, so the origin says where the
    years come from ("nombre" or "carpeta"); an upload folder
    (/wp-content/uploads/2013/10/) says nothing about the period and is ignored.
    """
    path = unquote(url.split("://", 1)[-1])
    folder, _, name = path.rpartition("/")
    years = _years_in(_DATE_STAMP_RE.sub(" ", name)) or _years_in(name)
    if years:
        return years[0], years[-1], "nombre"
    if "/wp-content/" not in folder:
        years = _years_in(folder)
        if years:
            return years[0], years[-1], "carpeta"
    return None, None, None


def _file_entry(url: str, fmt: str) -> dict[str, Any]:
    """One file link; `year` is set only when the file covers a single year."""
    first, last, origin = _period_from_url(url)
    return {
        "label": _label_from_url(url),
        "url": url,
        "format": fmt,
        "year": first if first == last else None,
        "anio_inicio": first,
        "anio_fin": last,
        "origen_anio": origin,
    }


def _label_from_url(url: str) -> str:
    name = url.rstrip("/").rsplit("/", 1)[-1]
    name = name.rsplit(".", 1)[0]
    return name.replace("_", " ").replace("-", " ").strip()


async def _get_page(url: str) -> str:
    # download_bytes is SSRF-guarded (validates the URL and every redirect
    # hop resolve to a public IP) and already retries insecurely on the
    # shared TLS-fallback allowlist -- needed here because get_topic_files
    # takes a URL from the model, not just the hardcoded seed page constant.
    content, truncated = await download_bytes(url)
    if truncated:
        raise ValueError(f"La página en {url} superó el límite de descarga.")
    return content.decode("utf-8", errors="replace")


def _parse_topics(html: str) -> list[dict[str, str]]:
    seen: dict[str, str] = {}
    for url, name in _TOPIC_LINK_RE.findall(html) + _SUBMENU_LINK_RE.findall(html):
        # A handful of menu entries point at legacy static micrositios
        # (documentos/web-inec/Sitios/...) or directly at a PDF/XLSX instead
        # of a topic page; they have no further file listing to scrape (or
        # already are the file), but are harmless to keep discoverable.
        seen.setdefault(url, unescape(name).strip())
    return [{"nombre": name, "url": url} for url, name in seen.items()]


class PartialMenuError(ValueError):
    """Only some seed pages gave a menu; `topics` holds what they listed."""

    def __init__(self, topics: list[dict[str, str]]) -> None:
        super().__init__("No se pudo cargar una parte del menú de temas de Ecuador en Cifras")
        self.topics = topics


async def _fetch_topics() -> list[dict[str, str]]:
    """Fresh fetch, or the last good copy when the source fails (see TtlCache.serve_stale)."""
    try:
        return await _fetch_topics_fresh()
    except Exception as exc:
        stale = _topics_cache.serve_stale("topics", exc)
        if stale is None:
            raise
        return stale


async def _fetch_topics_fresh() -> list[dict[str, str]]:
    cached = _topics_cache.get("topics")
    if cached is not None:
        return cached

    async with _fetch_lock:
        cached = _topics_cache.get("topics")
        if cached is not None:
            return cached

        logger.info("Descargando el menú de temas de Ecuador en Cifras (INEC)")
        pages = await asyncio.gather(
            *(_get_page(url) for url in _SEED_PAGE_URLS), return_exceptions=True
        )
        seen: dict[str, str] = {}
        loaded = 0
        for url, page in zip(_SEED_PAGE_URLS, pages, strict=True):
            if isinstance(page, BaseException):
                if not isinstance(page, Exception):
                    raise page  # CancelledError etc. must propagate
                logger.warning("No se pudo cargar el menú desde %s: %s", url, page)
                continue
            page_topics = _parse_topics(page)
            if not page_topics:
                logger.warning("La página %s llegó sin el menú de temas", url)
                continue
            loaded += 1
            for topic in page_topics:
                seen.setdefault(topic["url"], topic["nombre"])
        if not loaded:
            raise ValueError("No se pudo cargar el menú de temas de Ecuador en Cifras")
        for topic in _EXTRA_TOPICS:
            seen.setdefault(topic["url"], topic["nombre"])

        topics = [{"nombre": name, "url": url} for url, name in seen.items()]
        if loaded < len(_SEED_PAGE_URLS):
            raise PartialMenuError(topics)
        _topics_cache.set("topics", topics)
        logger.info("Menú de temas de Ecuador en Cifras cargado: %d temas", len(topics))
        return topics


# Words people use for a topic whose menu name says something else, by slug.
_TOPIC_ALIASES = {
    "indice-de-precios-al-consumidor": "ipc inflacion",
    "indice-de-precios-al-consumidor-ipc": "inflacion",
    "canasta-familiar-basica-de-consumo-cfbc": "vital",
    "estadisticas-laborales-enemdu": "empleo desempleo subempleo mercado laboral",
    "enemdu-trimestral": "empleo desempleo subempleo mercado laboral",
    "enemdu-anual": "empleo desempleo subempleo mercado laboral",
    "comercio-internacional-y-balanza-de-pagos": "exterior exportaciones importaciones",
    "cuentas-economicas": "nacionales",
    "estadisticas-agropecuarias-2": "agropecuaria agricultura ganaderia superficie",
    "defunciones-generales": "mortalidad muertes",
    "nacidos-vivos-y-defunciones-fetales": "nacimientos natalidad",
    "sociedad-de-la-informacion": "internet tecnologias",
}
# Pages still in the menu that INEC stopped updating (checked live 2026-12-25).
_FROZEN_TOPICS = {
    "empleo-marzo-2018": "abril de 2023",
    "estadisticas-laborales-abril-2023-2": "abril de 2023",
}


def _slug(url: str) -> str:
    return url.rstrip("/").rsplit("/", 1)[-1].lower()


async def search_topics(query: str = "", limit: int = 30, offset: int = 0) -> dict[str, Any]:
    """
    Search INEC's statistical topic menu (ecuadorencifras.gob.ec) client-side.

    Every word of the query must match a word of the topic name (or of its
    aliases), in any order. Pages INEC no longer updates go last, with an
    `aviso`; a query without matches returns a `sugerencia`. When part of the
    menu could not be loaded and there is no saved copy, the result carries an
    `aviso`.

    Args:
        query: Free text (accent-insensitive). Empty returns all topics.
        limit: Max results returned.
        offset: Pagination offset over the matched set.
    """
    partial = False
    try:
        topics = await _fetch_topics()
    except PartialMenuError as exc:
        topics, partial = exc.topics, True
    q = _strip_accents(query).strip()
    tokens = _query_tokens(query)

    def matches(topic: dict[str, str]) -> bool:
        if not tokens:
            return q in _strip_accents(topic["nombre"])
        words = _text_words(f"{topic['nombre']} {_TOPIC_ALIASES.get(_slug(topic['url']), '')}")
        return all(_token_in_words(t, words) for t in tokens)

    matched = []
    for topic in topics:
        if matches(topic):
            until = _FROZEN_TOPICS.get(_slug(topic["url"]))
            matched.append(
                {**topic, "aviso": f"Página sin actualizar desde {until}."} if until else topic
            )
    matched.sort(key=lambda t: "aviso" in t)
    result: dict[str, Any] = {
        "total": len(matched),
        "total_temas": len(topics),
        "offset": offset,
        "temas": matched[offset : offset + limit],
    }
    if partial:
        result["aviso"] = (
            "Una parte del menú de temas del INEC no se pudo cargar: pueden faltar temas. "
            "Reintenta en unos minutos."
        )
    if not matched:
        donde = "de la parte cargada del menú" if partial else "del menú"
        result["sugerencia"] = (
            f"Ningún tema {donde} lleva esas palabras; no significa que el INEC no publique el "
            "dato. Prueba search_inec_publicaciones o search_anda con la misma consulta."
        )
    return result


def _parse_topic_files(html: str, topic_url: str) -> dict[str, Any]:
    title_match = _TITLE_RE.search(html)
    title = unescape(title_match.group(1)).strip(" |") if title_match else topic_url

    seen: dict[str, str] = {}
    for url, ext in _FILE_LINK_RE.findall(html):
        seen.setdefault(unescape(url), ext.upper())

    files = [_file_entry(url, fmt) for url, fmt in seen.items()]
    return {"titulo": title, "url": topic_url, "archivos": files}


# Related-page following: any on-site link, plus slug words too common to prove
# that a link belongs to the same survey as the topic page.
_ANY_LINK_RE = re.compile(r'href="(https://www\.ecuadorencifras\.gob\.ec/[^"#?]+)"')
_GENERIC_SLUG_WORDS = frozenset(
    {
        "encuesta",
        "nacional",
        "de",
        "del",
        "la",
        "el",
        "los",
        "las",
        "y",
        "en",
        "sobre",
        "para",
        "estadisticas",
        "estadistica",
        "web",
        "inec",
    }
)

# Bounds the extra requests per uncached topic; hubs seen so far have 1-2 rounds.
_MAX_RELATED_PAGES = 3
# A page whose newest file is this many years old gets a staleness notice.
_STALE_YEARS = 2
_IMAGE_EXTS = (".jpg", ".jpeg", ".png", ".gif", ".svg", ".webp")


def _slug_words(url: str) -> set[str]:
    """Non-generic, non-numeric words of a URL's last path segment."""
    slug = url.rstrip("/").rsplit("/", 1)[-1].lower()
    words = set(re.split(r"[-_]+", slug)) - _GENERIC_SLUG_WORDS
    return {w for w in words if w and not w.isdigit()}


def _related_pages(html: str, topic_url: str) -> list[str]:
    """Landing pages the topic page links to that share a topic word with it.

    Some topics (ENDI) are a hub whose downloads live on per-round landing
    pages linked by image buttons, e.g. ".../encuesta-nacional-sobre-
    desnutricion-infantil/" -> ".../encuesta_nacional_desnutricion_infantil/".
    The site menu also links to every other survey, so menu entries are skipped
    and a link only counts when its slug shares a non-generic word with the
    topic's own slug.
    """
    topic_words = _slug_words(topic_url)
    menu = {u for u, _ in _TOPIC_LINK_RE.findall(html) + _SUBMENU_LINK_RE.findall(html)}
    related: list[str] = []
    for url in _ANY_LINK_RE.findall(html):
        if url.rstrip("/") == topic_url.rstrip("/") or url in related or url in menu:
            continue
        if "/documentos/" in url or "/wp-content/" in url:
            continue
        if url.lower().endswith(_IMAGE_EXTS) or not topic_words & _slug_words(url):
            continue
        related.append(url)
    return related


async def _merge_related_pages(
    result: dict[str, Any], urls: list[str]
) -> tuple[dict[str, Any], list[str]]:
    """Add the files of related landing pages to a topic that lists none itself.

    Returns the merged result and the pages that failed to load, so a result
    missing their files is not cached and says so.
    """
    kept = urls[:_MAX_RELATED_PAGES]
    pages = await asyncio.gather(*(_get_page(u) for u in kept), return_exceptions=True)
    files: dict[str, dict[str, Any]] = {}
    used: list[str] = []
    failed: list[str] = []
    for url, page in zip(kept, pages, strict=True):
        if isinstance(page, Exception):
            logger.warning("No se pudo cargar la página relacionada %s: %s", url, page)
            failed.append(url)
            continue
        # Only a CancelledError can reach here: it must propagate, not be skipped.
        if isinstance(page, BaseException):
            raise page
        found = _parse_topic_files(page, url)["archivos"]
        if found:
            used.append(url)
        for f in found:
            files.setdefault(f["url"], f)
    if not files:
        return result, failed
    merged = {**result, "archivos": list(files.values()), "paginas_relacionadas": used}
    if len(urls) > len(kept):
        merged["paginas_omitidas"] = len(urls) - len(kept)
    return merged, failed


async def get_topic_files(topic_url: str, year: int | None = None) -> dict[str, Any]:
    """
    Fetch one topic page and extract its direct file links.

    Args:
        topic_url: A topic URL from search_topics's "url" field. Must be on
            ecuadorencifras.gob.ec.
        year: Keep only files whose period (from the name, else the folder)
            includes this year. `filtro_anio` counts what was left out, so a
            file without a recognisable year is declared, not silently lost.
    """
    if not topic_url.startswith(_SITE_PREFIX):
        raise ValueError(f"URL fuera de ecuadorencifras.gob.ec: {topic_url}")

    failed: list[str] = []
    result = _topic_files_cache.get(topic_url)
    ext = _FILE_URL_RE.search(topic_url)
    if ext:
        # The URL is the file itself: there is no page to read.
        entry = _file_entry(topic_url, ext.group(1).upper())
        result = {"titulo": entry["label"], "url": topic_url, "archivos": [entry]}
    if result is None:
        html = await _get_page(topic_url)
        result = _parse_topic_files(html, topic_url)
        if not result["archivos"]:
            # Hub topics (ENDI) keep their downloads on linked landing pages.
            related = _related_pages(html, topic_url)
            result, failed = await _merge_related_pages(result, related)
            if failed and not result["archivos"]:
                raise ValueError(
                    "Esta página no lista archivos y no respondieron las páginas enlazadas del "
                    f"INEC que pueden tenerlos: {', '.join(failed)}. Reintenta en unos minutos."
                )
        # A partial result after a failed fetch is likely transient, so it is
        # not cached for the full TTL.
        if result["archivos"] and not failed:
            _topic_files_cache.set(topic_url, result)
    todos = result["archivos"]
    avisos = []
    if failed:
        avisos.append(
            "Lista incompleta: no respondieron estas páginas enlazadas del INEC, que pueden "
            f"tener más archivos: {', '.join(failed)}. Reintenta en unos minutos."
        )
    ends = [f["anio_fin"] for f in todos if f["anio_fin"]]
    # Old pages stay online after INEC moves an operation to a new one.
    if ends and max(ends) <= datetime.now(UTC).year - _STALE_YEARS:
        avisos.append(
            f"El archivo más reciente de esta página es de {max(ends)}; puede estar "
            "desactualizada. Busca una edición más nueva con search_inec_publicaciones."
        )
    if avisos:
        result = {**result, "aviso": " ".join(avisos)}
    if year is None:
        return result
    kept = [f for f in todos if f["anio_inicio"] and f["anio_inicio"] <= year <= f["anio_fin"]]
    left_out = [f for f in todos if f not in kept]
    return {
        **result,
        "archivos": kept,
        "filtro_anio": {
            "anio": year,
            "total_pagina": len(todos),
            "excluidos_sin_anio": sum(f["anio_inicio"] is None for f in left_out),
            "excluidos_por_carpeta": sum(f["origen_anio"] == "carpeta" for f in left_out),
        },
    }


# -- WordPress REST API layer -------------------------------------------
#
# _API_BASE is a hardcoded, first-party-configured host (never derived from
# model/user input), same trust level as helpers.sources.bce_client's _BASE_URL --
# plain httpx is used here rather than the SSRF-guarded download_bytes,
# matching that precedent, and because header access (X-WP-Total) is needed
# for honest pagination totals.


async def _get_api_json(
    path: str, params: dict[str, Any], session: httpx.AsyncClient | None = None
) -> tuple[Any, httpx.Headers]:
    own = session is None
    if own:
        session = base_client(_API_BASE, timeout=25.0)
    assert session is not None
    try:
        resp = await session.get(f"{_API_BASE}/{path}", params=params)
        if resp.status_code >= 400:
            try:
                detail = resp.json().get("message")
            except Exception:
                detail = None
            raise ValueError(
                detail or f"La API de Ecuador en Cifras devolvió HTTP {resp.status_code}"
            )
        return resp.json(), resp.headers
    finally:
        if own:
            await session.aclose()


async def _fetch_categories() -> dict[int, str]:
    """Fresh fetch, or the last good copy when the source fails (see TtlCache.serve_stale)."""
    try:
        return await _fetch_categories_fresh()
    except Exception as exc:
        stale = _categories_cache.serve_stale("categories", exc)
        if stale is None:
            raise
        return stale


async def _fetch_categories_fresh() -> dict[int, str]:
    """id -> name map for every WordPress category, fetched once and cached.

    These are broad subject buckets (e.g. "Economía Laboral" holds both
    ENEMDU and REESS posts), not one category per statistical operation --
    useful as display context on a search result, not as a replacement
    topic taxonomy.
    """
    cached = _categories_cache.get("categories")
    if cached is not None:
        return cached

    names: dict[int, str] = {}
    async with base_client(_API_BASE, timeout=25.0) as session:
        page = 1
        while True:
            try:
                batch, _ = await _get_api_json(
                    "categories", {"per_page": 100, "page": page}, session=session
                )
            except ValueError:
                # WordPress answers 400 for a page past the end, which happens
                # when the category count is an exact multiple of 100.
                if page > 1:
                    break
                raise
            if not batch:
                break
            for cat in batch:
                names[cat["id"]] = unescape(cat.get("name", ""))
            if len(batch) < 100:
                break
            page += 1

    _categories_cache.set("categories", names)
    return names


def _summarize_post(post: dict[str, Any], categories: dict[int, str]) -> dict[str, Any]:
    return {
        "id": post["id"],
        "titulo": unescape(post.get("title", {}).get("rendered", "")).strip(),
        "url": post.get("link", ""),
        "fecha_publicacion": (post.get("date") or "")[:10],
        "fecha_modificacion": (post.get("modified") or "")[:10],
        "categorias": [categories.get(cid, str(cid)) for cid in post.get("categories", [])],
    }


_PUB_FIELDS = "id,link,date,modified,title,excerpt,categories"
_PUB_PAGE = 100
_PUB_MAX_PAGES = 20  # per token: 2,000 posts, above the ~1,700 INEC has published
_PUB_STOPWORDS = frozenset(
    {
        "a",
        "al",
        "con",
        "de",
        "del",
        "e",
        "el",
        "en",
        "la",
        "las",
        "lo",
        "los",
        "o",
        "para",
        "por",
        "u",
        "un",
        "una",
        "y",
    }
)
# "último IPC" asks for an order, not for posts containing the word "último".
_RECENCY_WORDS = frozenset(
    {"ultimo", "ultima", "ultimos", "ultimas", "reciente", "recientes", "latest"}
)
# One query costs up to _PUB_MAX_PAGES requests per word, so both are bounded.
_PUB_MAX_TOKENS = 6
_PUB_CONCURRENCY = 6
_pub_token_cache = TtlCache(ttl_seconds=1800.0, max_entries=64)


def _query_tokens(query: str) -> list[str]:
    """Distinct, accent-stripped, lowercase word tokens of `query`, without
    Spanish stopwords ("de", "la", ...), in order."""
    seen: dict[str, None] = {}
    for tok in re.findall(r"[a-z0-9]+", _strip_accents(query)):
        if tok not in _PUB_STOPWORDS:
            seen.setdefault(tok, None)
    return list(seen)


def _text_words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", _strip_accents(unescape(re.sub(r"<[^>]+>", " ", text or ""))))


def _token_in_words(token: str, words: list[str]) -> bool:
    """Word-boundary match: tokens of 4+ characters match as a word prefix
    ("tecnolog" -> "tecnologias"); shorter ones ("tic") only as a whole word,
    so they do not match inside "estadisticas" or "practica"."""
    if len(token) >= 4:
        return any(w.startswith(token) for w in words)
    return token in words


async def _fetch_token_posts(
    token: str, session: httpx.AsyncClient, sem: asyncio.Semaphore
) -> list[dict[str, Any]]:
    """Every post the WordPress search returns for one token (WordPress
    matches it as a substring of title, content or excerpt, so this is a
    superset the caller narrows down). `sem` bounds the concurrent pages."""
    cached = _pub_token_cache.get(token)
    if cached is not None:
        return cached
    base = {
        "per_page": _PUB_PAGE,
        "orderby": "date",
        "order": "desc",
        "_fields": _PUB_FIELDS,
        "search": token,
    }

    async def fetch(page: int) -> tuple[Any, httpx.Headers]:
        async with sem:
            return await _get_api_json("posts", {**base, "page": page}, session=session)

    first, headers = await fetch(1)
    posts = list(first)
    try:
        pages = min(int(headers.get("X-WP-TotalPages") or 1), _PUB_MAX_PAGES)
    except ValueError:
        pages = 1
    if pages > 1:
        rest = await asyncio.gather(*[fetch(n) for n in range(2, pages + 1)])
        for batch, _ in rest:
            posts.extend(batch)
    _pub_token_cache.set(token, posts)
    return posts


def _in_body_only(token: str, post: dict[str, Any]) -> bool:
    """WordPress returned `post` for `token` because of its body text.

    True when the token is nowhere in the title or excerpt. Tokens under 4
    letters prove nothing here: "tic" matches any body with "estadisticas".
    """
    shown = _strip_accents(
        unescape(
            post.get("title", {}).get("rendered", "")
            + " "
            + post.get("excerpt", {}).get("rendered", "")
        )
    )
    return len(token) >= 4 and token not in shown


def _effective_date(post: dict[str, Any], categories: dict[int, str]) -> str:
    """Date a post is current as of.

    INEC reuses statistics posts: "IPC – Canastas 2026" (March) is edited with
    every monthly release, and "Estadísticas Laborales – noviembre 2026" dates
    from 2023, so those count from their last edit. A news item is about its own
    day, and touching up a 2013 one does not make it recent.
    """
    published = post.get("date") or ""
    if any(categories.get(cid) == "Noticias" for cid in post.get("categories", [])):
        return published
    return max(published, post.get("modified") or "")


async def search_publicaciones(query: str = "", limit: int = 20, offset: int = 0) -> dict[str, Any]:
    """
    Search every post INEC has ever published on Ecuador en Cifras, via its
    public WordPress REST API.

    This is the authoritative, always-current layer -- confirmed live to
    hold 1,707 posts, the newest within days of being checked -- unlike
    search_topics, whose topic pages can go stale for years while INEC
    keeps publishing that same operation under a post the old page never
    got updated to link. Use this for "what's the latest bulletin for X"
    questions; use search_topics/get_topic_files for one operation's fixed
    landing page instead of a specific dated release.

    WordPress's own `search` is a substring LIKE ("tic" matches
    "estadisticas", "practica", "transito"...), so the posts it returns per
    token are re-checked here on word boundaries (see _token_in_words) and
    returned in tiers, named in each post's `coincidencia`:

    - "completa": every word is in the title or excerpt; newest first
      (_effective_date).
    - "en_texto": every word matches, some only in the body text.
    - "parcial": some words are missing; most words first, then rarer words.

    Words about recency ("último", "reciente") are not searched for, since the
    order already answers them. Only the first _PUB_MAX_TOKENS words are used;
    the rest come back in `palabras_ignoradas`. Posts WordPress returned only
    for a short word inside another one are counted in `descartadas`.

    Args:
        query: Free text (e.g. "ENEMDU anual 2025", "inflación julio",
            "censo"). Empty returns the most recent posts regardless of topic.
        limit: Max results returned (max 100, the WordPress REST API's own
            per-page ceiling).
        offset: Pagination offset over the matched set.
    """
    limit = min(max(limit, 1), 100)
    offset = max(offset, 0)
    all_tokens = [t for t in _query_tokens(query) if t not in _RECENCY_WORDS]
    tokens, ignored = all_tokens[:_PUB_MAX_TOKENS], all_tokens[_PUB_MAX_TOKENS:]

    if not tokens:
        params: dict[str, Any] = {
            "per_page": limit,
            "offset": offset,
            "orderby": "date",
            "order": "desc",
            "_fields": "id,link,date,modified,title,categories",
        }
        # Only stopwords/symbols: let WordPress decide. "lo último" is the listing itself.
        if query.strip() and not _RECENCY_WORDS & set(_query_tokens(query)):
            params["search"] = query
        async with base_client(_API_BASE, timeout=25.0) as session:
            posts, headers = await _get_api_json("posts", params, session=session)
            categories = await _fetch_categories()
        total_header = headers.get("X-WP-Total")
        return {
            "total": int(total_header) if total_header is not None else None,
            "offset": offset,
            "publicaciones": [_summarize_post(p, categories) for p in posts],
        }

    sem = asyncio.Semaphore(_PUB_CONCURRENCY)
    async with base_client(_API_BASE, timeout=25.0) as session:
        per_token = await asyncio.gather(*[_fetch_token_posts(t, session, sem) for t in tokens])
        categories = await _fetch_categories()

    candidates: dict[int, dict[str, Any]] = {}
    for posts in per_token:
        for post in posts:
            candidates.setdefault(post["id"], post)
    returned_for = {t: {p["id"] for p in posts} for t, posts in zip(tokens, per_token, strict=True)}

    # Rarer tokens weigh more among partial matches with the same number of
    # tokens ("TIC" over "2025" in "ENEMDU TIC 2025").
    weight = {t: 1.0 / max(len(p), 1) for t, p in zip(tokens, per_token, strict=True)}
    ranked: list[tuple[tuple[int, int, float, str], str, dict[str, Any]]] = []
    for post in candidates.values():
        words = _text_words(post.get("title", {}).get("rendered", ""))
        words += _text_words(post.get("excerpt", {}).get("rendered", ""))
        shown = [t for t in tokens if _token_in_words(t, words)]
        body = [
            t
            for t in tokens
            if t not in shown and post["id"] in returned_for[t] and _in_body_only(t, post)
        ]
        hits = shown + body
        if not hits:
            continue
        date = _effective_date(post, categories)
        if len(shown) == len(tokens):
            ranked.append(((2, 0, 0.0, date), "completa", post))
        elif len(hits) == len(tokens):
            ranked.append(((1, len(shown), 0.0, date), "en_texto", post))
        else:
            key = (0, len(hits), sum(weight[t] for t in hits), date)
            ranked.append((key, "parcial", post))
    ranked.sort(key=lambda r: r[0], reverse=True)

    result: dict[str, Any] = {
        "total": len(ranked),
        "total_completas": sum(kind == "completa" for _, kind, _ in ranked),
        "descartadas": len(candidates) - len(ranked),
        "offset": offset,
        "publicaciones": [
            {**_summarize_post(p, categories), "coincidencia": kind}
            for _, kind, p in ranked[offset : offset + limit]
        ],
    }
    if ignored:
        result["palabras_ignoradas"] = ignored
    return result


def _extract_files_from_html(html: str) -> list[dict[str, str]]:
    seen: dict[str, str] = {}
    for url, ext in _FILE_LINK_RE.findall(html):
        seen.setdefault(unescape(url), ext.upper())
    return [{"label": _label_from_url(url), "url": url, "format": fmt} for url, fmt in seen.items()]


async def get_publicacion_files(post: int | str) -> dict[str, Any]:
    """
    Fetch one INEC publication (a WordPress post) and extract its direct
    file links, by numeric id (from search_publicaciones's "id" field) or
    by its full ecuadorencifras.gob.ec URL.

    Args:
        post: A post id from search_publicaciones, or a post URL on
            ecuadorencifras.gob.ec.
    """
    if isinstance(post, str):
        if not post.startswith(_SITE_PREFIX):
            raise ValueError(f"URL fuera de ecuadorencifras.gob.ec: {post}")
        slug = post.rstrip("/").rsplit("/", 1)[-1]
        cache_key: int | str = post
        lookup: dict[str, Any] = {"slug": slug}
    else:
        cache_key = post
        lookup = {"include": post}

    cached = _publicacion_files_cache.get(cache_key)
    if cached is not None:
        return cached

    async with base_client(_API_BASE, timeout=25.0) as session:
        matches, _ = await _get_api_json("posts", lookup, session=session)
        if not matches:
            raise ValueError(f"No se encontró la publicación '{post}' en Ecuador en Cifras")
        data = matches[0]
        categories = await _fetch_categories()

    summary = _summarize_post(data, categories)
    result = {
        **summary,
        "archivos": _extract_files_from_html(data.get("content", {}).get("rendered", "")),
    }
    _publicacion_files_cache.set(cache_key, result)
    return result
