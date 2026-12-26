"""Client for gestionderiesgos.gob.ec's main WordPress site's SITREP
("Informes de Situación") archive and Biblioteca section — NOT the same
source as helpers/sources/sgr_client.py, which talks to a *different* backend
(sgrportal.gestionderiesgos.gob.ec's ArcGIS COE2/SAT MapServer, a live
snapshot of current/in-progress emergency events and tsunami stations
only, no history). This module is the historical/document archive: a
flat, reverse-chronological index of ~57 adverse-event dossiers spanning
2016-2026 (earthquakes, forest-fire seasons, rainy seasons, landslides,
volcanic activity), each with its own page holding the actual SITREP PDF
reports, plus a 19-category document library (Biblioteca) with
resolutions, contingency plans, and threat/tsunami-evacuation maps. Where
helpers/sources/sgr_client.py answers "what's happening right now", this module
answers "what happened, when, and where's the report" — confirmed live
2026-09-03.

**SITREP archive**
(gestionderiesgos.gob.ec/informes-de-situacion-actual-por-eventos-adversos-ecuador/)
is a flat WordPress page: `<hr>`-separated blocks, each carrying a
`<a href="...">Título</a></strong></div>` title line immediately followed
by a "Fecha ...:" line ending in "| [ESTADO]" (EN CURSO/CERRADO/EN
OBSERVACIÓN) and usually a "Descripción:" line. 54 events confirmed live,
oldest "Terremoto 7.8 Mw Manabí, Pedernales" (16 abril 2016), newest
"Incendios Forestales 2026"/"Época Lluviosa 2026" (both EN CURSO as of the
confirmation date) — a real 2016-2026 span, not just recent events. Each
event's own page then lists its actual SITREP PDFs as plain
`<a href=".../wp-content/uploads/YYYY/MM/SitRep-No-NNN-....pdf">` links,
headed by "SITREP NACIONALES:" / "SITREP PROVINCIALES – <PROVINCIA>:" /
cantonal sub-headings for the larger multi-year events (the still-open
"Época Lluviosa 2026" page alone carries 700+ PDFs across
national/provincial/cantonal reports plus matching "Infografía" PDFs) —
get_sitrep_archivos tags each entry with its nearest such heading as
"grupo" so national vs. provincial reports don't get flattened together.

**Biblioteca** (gestionderiesgos.gob.ec/biblioteca/) is a WordPress
"download-monitor" accordion, structurally identical to
helpers/sources/cnig_client.py's pattern (a paired "ver"/"Descargar <TITLE>"
download.php?id=N link), but with real category nesting that page doesn't
have: 19 top-level categories confirmed live (an `id="cat-<N>"` `<li>`
that is a *direct* child of `<ul class="ul-downloads">` — Reformas,
Alojamientos Temporales, Normativas, Guías y Manuales, Mapas de rutas de
evacuación y puntos de encuentro ante tsunamis, Planes de Contingencia,
Taller UNGRD-JICA-BOGOTA, Asistencia Humanitaria, Publicaciones, Plan
Nacional de Seguridad Integral, Documentos, Material para Prevención,
Informes de Gestión, Resoluciones y Acuerdos, Informes Unidades
Provinciales, Mapas de Amenazas, Mapas de Probabilidad Generación
Incendios Forestales, Mapas de Tsunami, Mapas en Totems Informativos),
several of which nest a further level (province/place sub-categories,
e.g. "Mapas de Tsunami" > "Galápagos", "Mapas de Amenazas" > "EL ORO") —
confirmed by walking the real DOM, not assumed from the flatter CNIG
page. ~1660 documents total (3328 "ver"/"descarga" anchors, two per doc).

_top_level_categories walks `<ul`/`</ul>` depth from the root
`ul.ul-downloads` to tell a genuine top-level category header from a
nested one sharing the exact same markup (`li.li-gray1`, identical inline
style on the `<a>`) — naive regex matching on that markup alone conflates
the two. get_biblioteca_categoria_archivos then does a single linear scan
within one top-level category's own substring, tracking the most recently
seen nested category header as "subgrupo" (same technique
helpers/sources/superbancos_client.py's `_parse_tablepress_archivos` uses for
`current_grupo`), rather than building a full breadcrumb stack — every
nesting case confirmed live was exactly one level deep.

**Real gotcha, confirmed live 2026-09-03, not assumed:** a meaningful
share of Biblioteca's download-monitor ids 404 ("Página no encontrada")
instead of serving a file. Spot-checked across categories: ids 7891/7890/
8081 (Reformas), 6677 (Alojamientos Temporales), 4792/4120 (Planes de
Contingencia), 14183 (Normativas) all resolve to a real file (one
confirmed live as `application/pdf`, 1.2 MB, via
`.../download.php?id=7891&force=0`), while ids 1623 (Mapas de Tsunami >
Galápagos > "Puerto Villamil"), 4050 ("PLAN DE CONTINGENCIA NACIONAL
VOLCAN COTOPAXI"), 453 ("PLAN DE CONTINGENCIA FRENTE TSUNAMIS"), and 1920
("Informe de Gestión 2012") all 404 live — and the breakage isn't cleanly
explained by id range or category (id 4120 works; the adjacent id 4050 in
the very same Planes de Contingencia category doesn't). So this module
surfaces Biblioteca as a *candidate* catalog of what the page lists, not a
guarantee every id resolves — callers should expect some dead links.
Format is reported as "DESCONOCIDO" for every Biblioteca entry for the
same reason: download.php's URL carries no file extension, and verifying
each of ~1660 entries live isn't feasible here (unlike
helpers/sources/cnig_client.py's 20-item page, where a full-sample check was
practical and justified hardcoding "PDF").
"""

from __future__ import annotations

import asyncio
import logging
import re
import zlib
from html import unescape
from typing import Any
from urllib.parse import urljoin, urlparse

from helpers import download_monitor
from helpers.cache import TtlCache
from helpers.csv_reader import download_bytes
from helpers.logging import MAIN_LOGGER_NAME
from helpers.text_utils import strip_accents as _strip

logger = logging.getLogger(MAIN_LOGGER_NAME)

_BASE = "https://www.gestionderiesgos.gob.ec"
_SITREP_INDEX_URL = f"{_BASE}/informes-de-situacion-actual-por-eventos-adversos-ecuador/"
_BIBLIOTECA_URL = f"{_BASE}/biblioteca/"

# The archive index page (list of events) only grows when a new adverse
# event starts — infrequent. Biblioteca's category list is similarly
# hand-maintained. Both get a long TTL, matching
# helpers/sources/bce_remesas_client.py / helpers/sources/cnig_client.py's rationale.
_sitrep_index_cache = TtlCache(ttl_seconds=21600.0, max_entries=1, persist="sgr_sitrep_index")
_biblioteca_cache = TtlCache(ttl_seconds=21600.0, max_entries=1, persist="sgr_biblioteca")
# Not "eventos": that key held an index read by a parser that skipped dossiers.
_INDEX_KEY = "indice"
# One active event's own page (e.g. "Época Lluviosa 2026") can gain a new
# SITREP every few days while it's EN CURSO -- a much shorter TTL than the
# index, keyed per event URL since many event pages can be requested.
_sitrep_event_cache = TtlCache(ttl_seconds=3600.0, max_entries=64)

_index_lock = asyncio.Lock()
_biblioteca_lock = asyncio.Lock()
_event_locks: dict[str, asyncio.Lock] = {}
_EVENT_LOCK_POOL_SIZE = 32


def _event_lock_for(evento_url: str) -> asyncio.Lock:
    """Fixed-size lock pool keyed by URL hash (bounded memory)."""
    slot = str(zlib.crc32(evento_url.encode("utf-8")) % _EVENT_LOCK_POOL_SIZE)
    lock = _event_locks.get(slot)
    if lock is None:
        lock = asyncio.Lock()
        _event_locks[slot] = lock
    return lock


_TAG_RE = re.compile(r"<[^>]+>")
_WS_RE = re.compile(r"\s+")
_MAX_DESCRIPCION_LEN = 500


def _clean(text: str) -> str:
    return _WS_RE.sub(" ", unescape(_TAG_RE.sub(" ", text))).strip()


def _is_gestionderiesgos_url(url: str) -> bool:
    try:
        parsed = urlparse(url)
        host = (parsed.hostname or "").lower()
    except ValueError:
        return False
    if parsed.scheme not in ("http", "https") or parsed.username or parsed.password:
        return False
    if any(c.isspace() or ord(c) < 32 for c in url):
        return False
    return host == "gestionderiesgos.gob.ec" or host.endswith(".gestionderiesgos.gob.ec")


# --- SITREP archive (event index) ---

# Every dossier ends its "Fecha ...:" line with one [ESTADO] mark. Read
# 2026-12-25: 57 dossiers, whose markup differs in where the <strong> and
# <span> sit and whether an <hr> separates them, so the marks delimit the
# blocks and no exact tag sequence is assumed.
_ESTADO_RE = re.compile(r">\s*\[\s*(?P<estado>[A-ZÁÉÍÓÚÑ][A-ZÁÉÍÓÚÑ ]{3,30}?)\s*\]\s*<")
_FECHA_RE = re.compile(r"<strong[^>]*>\s*Fecha[^<:]*:", re.IGNORECASE)
_TITULO_RE = re.compile(
    r'<a\s[^>]*?href="(?P<url>https?://[^"]*gestionderiesgos\.gob\.ec/[^"#]+)"[^>]*>'
    r"(?P<titulo>.*?)</a>",
    re.IGNORECASE | re.DOTALL,
)
_DESCRIPCION_RE = re.compile(
    r"Descripci[oó]n[^<:]*:\s*</strong>\s*(?P<descripcion>.*?)</div>",
    re.IGNORECASE | re.DOTALL,
)


def _parse_sitrep_index(html: str) -> tuple[list[dict[str, Any]], int]:
    """Dossiers of the index page, and how many [ESTADO] marks gave none.

    A dossier is read only from its own block (from the previous mark to its
    own), so one that can't be read never takes the next one's status.
    """
    eventos: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()
    sin_interpretar = 0
    marks = list(_ESTADO_RE.finditer(html))
    for i, mark in enumerate(marks):
        block_start = marks[i - 1].end() if i else 0
        fechas = list(_FECHA_RE.finditer(html, block_start, mark.start()))
        enlaces = (
            [
                (m.group("url"), m.group("titulo"))
                for m in _TITULO_RE.finditer(html, block_start, fechas[-1].start())
                if _clean(m.group("titulo")) and _is_gestionderiesgos_url(m.group("url"))
            ]
            if fechas
            else []
        )
        if not enlaces:
            sin_interpretar += 1
            continue
        url = enlaces[-1][0]
        # A title can be split over consecutive links to the same page.
        partes: list[str] = []
        for enlace_url, texto in reversed(enlaces):
            if enlace_url != url:
                break
            partes.insert(0, texto)
        # Tags and soft hyphens fall mid-word ("Volcá</strong><strong>nica"): drop
        # them without leaving a space.
        titulo = _clean(_TAG_RE.sub("", "".join(partes)).replace("\xad", ""))
        if (url, titulo) in seen:
            continue
        seen.add((url, titulo))
        # The description follows the mark and ends before the next "Fecha" line.
        block_end = marks[i + 1].start() if i + 1 < len(marks) else len(html)
        siguiente = _FECHA_RE.search(html, mark.end(), block_end)
        desc_m = _DESCRIPCION_RE.search(
            html, mark.end(), siguiente.start() if siguiente else block_end
        )
        descripcion = _clean(desc_m.group("descripcion")) if desc_m else ""
        if len(descripcion) > _MAX_DESCRIPCION_LEN:
            descripcion = descripcion[:_MAX_DESCRIPCION_LEN].rstrip() + "…"
        eventos.append(
            {
                "titulo": titulo,
                "url": url,
                "fecha_texto": _clean(html[fechas[-1].end() : mark.start() + 1]).rstrip("| "),
                "estado": mark.group("estado"),
                "descripcion": descripcion,
            }
        )
    return eventos, sin_interpretar


async def _fetch_sitrep_index() -> dict[str, Any]:
    """Fresh fetch, or the last good copy when the source fails (see TtlCache.serve_stale)."""
    try:
        return await _fetch_sitrep_index_fresh()
    except Exception as exc:
        stale = _sitrep_index_cache.serve_stale(_INDEX_KEY, exc)
        if stale is None:
            raise
        return stale


async def _fetch_sitrep_index_fresh() -> dict[str, Any]:
    cached = _sitrep_index_cache.get(_INDEX_KEY)
    if cached is not None:
        return cached

    async with _index_lock:
        cached = _sitrep_index_cache.get(_INDEX_KEY)
        if cached is not None:
            return cached

        logger.info("Descargando el índice de Informes de Situación (SITREP) de SGR")
        content, truncated = await download_bytes(_SITREP_INDEX_URL)
        if truncated:
            raise ValueError(f"La página de {_SITREP_INDEX_URL} superó el límite de descarga.")
        html = content.decode("utf-8", errors="replace")

        eventos, sin_interpretar = _parse_sitrep_index(html)
        if not eventos:
            # The archive goes back to 2016, so none means the page is down or changed.
            raise ValueError(
                "La página de Informes de Situación del SGR no trae ningún evento reconocible; "
                "puede estar en mantenimiento o haber cambiado. Esto no significa que no haya "
                f"eventos: revisa {_SITREP_INDEX_URL}"
            )
        index = {"eventos": eventos, "sin_interpretar": sin_interpretar}
        _sitrep_index_cache.set(_INDEX_KEY, index)
        return index


async def list_eventos_sitrep(query: str = "") -> dict[str, Any]:
    """
    List the SGR SITREP archive's adverse-event dossiers (2016-2026).

    Args:
        query: Free text matched (accent-insensitive) against the event's
            titulo, estado, or descripcion, e.g. "terremoto", "en curso",
            "manabi". Empty returns all events.
    """
    index = await _fetch_sitrep_index()
    eventos = index["eventos"]
    q = _strip(query)
    matched = [
        e
        for e in eventos
        if not q
        or q in _strip(e["titulo"])
        or q in _strip(e["estado"])
        or q in _strip(e["descripcion"])
    ]
    return {
        "total": len(matched),
        "total_en_pagina": len(eventos),
        "source": "SGR — Informes de Situación (SITREP), gestionderiesgos.gob.ec",
        "url_fuente": _SITREP_INDEX_URL,
        "eventos": matched,
        **(
            {
                "aviso": (
                    f"{index['sin_interpretar']} evento(s) de la página no se pudieron leer y "
                    "faltan en esta lista; revisa la página de la fuente."
                )
            }
            if index["sin_interpretar"]
            else {}
        ),
    }


# --- SITREP archive (one event's PDF list) ---

_PDF_LINK_RE = re.compile(
    r'<a\s(?:[^>]*?\s)?href="'
    r'(?P<url>https?://[^"]*gestionderiesgos\.gob\.ec/wp-content/uploads/[^"]+\.pdf)"'
    r"[^>]*>(?P<label>.*?)</a>",
    re.IGNORECASE | re.DOTALL,
)
# Any link to an uploaded PDF, to count the ones the pattern above misses.
_PDF_HREF_RE = re.compile(
    r"""href\s*=\s*["'](?P<url>[^"']*/wp-content/uploads/[^"']+\.pdf)["']""", re.IGNORECASE
)
# Section headings on an event page (e.g. "SITREP NACIONALES:", "SITREP
# PROVINCIALES – AZUAY:") are plain bold/heading text ending in a colon --
# matched generically rather than enumerating every province name. They may
# hold a <span> or other inline tag, but not a link or another heading.
_HEADING_RE = re.compile(
    r"<(?:strong|h[1-6])\b[^>]*>(?P<heading>(?:(?!</?(?:strong|h[1-6]|a)\b).)*)"
    r"</(?:strong|h[1-6])>",
    re.DOTALL,
)
_HEADING_TEXT_RE = re.compile(r"[A-ZÁÉÍÓÚÑ0-9][^:]{2,80}:")


def _parse_sitrep_event(html: str) -> tuple[list[dict[str, Any]], int]:
    """The page's reports, and how many linked PDFs could not be read."""
    events: list[tuple[int, str, dict[str, Any] | None]] = []
    for m in _HEADING_RE.finditer(html):
        heading = _clean(m.group("heading"))
        if _HEADING_TEXT_RE.fullmatch(heading):
            events.append((m.start(), "heading", {"heading": heading}))
    for m in _PDF_LINK_RE.finditer(html):
        url = m.group("url")
        label = _clean(m.group("label"))
        if not label or not _is_gestionderiesgos_url(url):
            continue
        events.append((m.start(), "pdf", {"url": url, "label": label}))
    events.sort(key=lambda e: e[0])

    archivos: list[dict[str, Any]] = []
    seen: set[str] = set()
    current_grupo: str | None = None
    for _, kind, data in events:
        if kind == "heading":
            current_grupo = data["heading"]
            continue
        assert data is not None
        url = data["url"]
        if url in seen:
            continue
        seen.add(url)
        archivos.append(
            {"grupo": current_grupo, "titulo": data["label"], "url": url, "formato": "PDF"}
        )
    enlazados = {urljoin(_BASE, m.group("url")) for m in _PDF_HREF_RE.finditer(html)}
    sin_leer = sum(1 for url in enlazados - seen if _is_gestionderiesgos_url(url))
    return archivos, sin_leer


async def get_sitrep_archivos(evento_url: str) -> dict[str, Any]:
    """
    Fetch one SGR SITREP event page and list its PDF report links.

    Args:
        evento_url: An event URL from list_eventos_sitrep's "url" field.
    """
    if not _is_gestionderiesgos_url(evento_url):
        raise ValueError(
            f"URL '{evento_url}' no pertenece a gestionderiesgos.gob.ec — se esperaba una "
            "url obtenida de search_sgr_sitreps."
        )

    cached = _sitrep_event_cache.get(evento_url)
    if cached is not None:
        return cached

    lock = _event_lock_for(evento_url)
    async with lock:
        cached = _sitrep_event_cache.get(evento_url)
        if cached is not None:
            return cached

        logger.info("Descargando página de evento SITREP: %s", evento_url)
        content, truncated = await download_bytes(evento_url)
        if truncated:
            raise ValueError(f"La página de {evento_url} superó el límite de descarga.")
        html = content.decode("utf-8", errors="replace")

        archivos, sin_leer = _parse_sitrep_event(html)
        result = {
            "url": evento_url,
            "total": len(archivos),
            "source": "SGR — Informes de Situación (SITREP), gestionderiesgos.gob.ec",
            "archivos": archivos,
            **(
                {
                    "aviso": (
                        f"{sin_leer} enlace(s) a PDF de la página no se pudieron leer y pueden "
                        "faltar en esta lista; revisa la página del evento."
                    )
                }
                if sin_leer
                else {}
            ),
        }
        if archivos:
            _sitrep_event_cache.set(evento_url, result)
        return result


# --- Biblioteca ---

_ENTRY_RE = re.compile(
    r'href="(?P<url>https?://[^"]*gestionderiesgos\.gob\.ec/wp-content/plugins/'
    r'download-monitor/download\.php\?id=(?P<id>\d+)&(?:amp;)?force=1)"\s+'
    r'title="Descargar (?P<label>[^"]+)"'
)


def _top_level_categorias(html: str) -> list[dict[str, Any]]:
    return download_monitor.top_level_categorias(html, _clean)


def _categoria_archivos(html: str, categoria: dict[str, Any]) -> list[dict[str, Any]]:
    return download_monitor.categoria_archivos(html, categoria, _ENTRY_RE, _clean)


async def _fetch_biblioteca_html() -> str:
    """Fresh fetch, or the last good copy when the source fails (see TtlCache.serve_stale)."""
    try:
        return await _fetch_biblioteca_html_fresh()
    except Exception as exc:
        stale = _biblioteca_cache.serve_stale("html", exc)
        if stale is None:
            raise
        return stale


async def _fetch_biblioteca_html_fresh() -> str:
    cached = _biblioteca_cache.get("html")
    if cached is not None:
        return cached

    async with _biblioteca_lock:
        cached = _biblioteca_cache.get("html")
        if cached is not None:
            return cached

        logger.info("Descargando la página Biblioteca de SGR (%s)", _BIBLIOTECA_URL)
        content, truncated = await download_bytes(_BIBLIOTECA_URL)
        if truncated:
            raise ValueError(f"La página de {_BIBLIOTECA_URL} superó el límite de descarga.")
        html = content.decode("utf-8", errors="replace")
        if download_monitor.ROOT_UL_RE.search(html):
            # Same "don't cache an apparently-broken/empty scrape" rationale
            # as helpers/sources/bce_remesas_client.py / helpers/sources/cnig_client.py.
            _biblioteca_cache.set("html", html)
        return html


async def list_biblioteca_categorias() -> dict[str, Any]:
    """
    List Biblioteca's top-level categories (Reformas, Normativas, Mapas de
    Tsunami, Planes de Contingencia, etc.), each with its own document
    count. Several categories nest further sub-categories (e.g. by
    province) — get_biblioteca_categoria_archivos surfaces those as each
    entry's "subgrupo", not as a separate category to list here.
    """
    html = await _fetch_biblioteca_html()
    cats = _top_level_categorias(html)
    categorias = [
        {
            "id": c["id"],
            "nombre": c["nombre"],
            "total_archivos": len(_ENTRY_RE.findall(html[c["start"] : c["end"]])),
        }
        for c in cats
    ]
    return {
        "total": len(categorias),
        "source": "SGR — Biblioteca, gestionderiesgos.gob.ec",
        "url_fuente": _BIBLIOTECA_URL,
        "categorias": categorias,
    }


async def get_biblioteca_categoria_archivos(categoria: str) -> dict[str, Any]:
    """
    List one Biblioteca top-level category's documents.

    Args:
        categoria: A category "id" or "nombre" from
            list_biblioteca_categorias (nombre match is accent/case
            -insensitive).
    """
    html = await _fetch_biblioteca_html()
    cats = _top_level_categorias(html)
    q = _strip(categoria)
    match = next(
        (c for c in cats if c["id"] == categoria or _strip(c["nombre"]) == q),
        None,
    )
    if match is None:
        valid = ", ".join(f"{c['id']}:{c['nombre']}" for c in cats)
        raise ValueError(f"Categoría '{categoria}' no reconocida. Válidas: {valid}")

    archivos = _categoria_archivos(html, match)
    return {
        "id": match["id"],
        "nombre": match["nombre"],
        "total": len(archivos),
        "source": "SGR — Biblioteca, gestionderiesgos.gob.ec",
        "url_fuente": _BIBLIOTECA_URL,
        "archivos": archivos,
    }
