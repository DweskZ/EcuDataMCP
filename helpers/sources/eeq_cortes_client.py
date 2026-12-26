"""Client for Empresa Eléctrica Quito's (EEQ — Quito and its concession
area in Pichincha/Napo) archive of scheduled power-cut PDFs ("Programación
cortes del servicio de energía eléctrica"), covering the 2023 and 2024
national blackout crises.

Investigated 2026-09-25 (see docs/RESEARCH.md § Trigésimo primera pasada). The PDFs
are Liferay Documents & Media files served live at
`www.eeq.com.ec/documents/d/empresa-electrica-quito/{slug}`, with slugs
named by hand and no date pattern (`vsd`, `s02-08`, `29_04_2024`,
`23-al-29-09-24`), so they cannot be guessed.

**What is closed:** the headless delivery API (`/o/headless-delivery/...`)
answers 403 to guests, and JSONWS (`/api/jsonws/dlapp/...`) answers `{}` to
every guest call even with the real site groupId (8361921) — it requires
authentication without saying so.

**What works — the site's own search page (`/search?q=horarios`):** from
mid-October 2024 EEQ published each weekly schedule as a web-content
article (structure "Horarios", tag `horarios`) whose search-result card
carries the title ("Horarios del 15 al 17 de noviembre"), the publication
date, and the PDF slug in its description. Parsing those cards enumerates
that period live, and will pick up any future article with the same tag.

**What doesn't:** the earlier PDFs (April 2024 rationing, June 2024,
September to mid-October 2024, and the October-November 2023 crisis) were
linked from pages that are not indexed as "Horarios" articles, so the site
search never returns them. They were recovered via search-engine indexing
and are kept here as `_SEED_ARCHIVOS`, each confirmed live and dated from
its own first page (2026-09-25, twelve more on 2026-12-25).

`elaborado` is the PDF's own creation date, filled where periods overlap and
on the files added later: EEQ replaced some weekly schedules midweek without
taking the first version down, and the later file is the revision.
`lunes-20-martes-21` prints no month; its creation date (2023-11-15) gives it.
"""

from __future__ import annotations

import asyncio
import html
import logging
import re
from typing import Any

from helpers.cache import TtlCache
from helpers.csv_reader import download_bytes
from helpers.http_client import os_trust_client
from helpers.logging import MAIN_LOGGER_NAME
from helpers.sources.eeq_cortes_pdf import parse_pdf
from helpers.text_utils import strip_accents as _strip

logger = logging.getLogger(MAIN_LOGGER_NAME)

_BASE = "https://www.eeq.com.ec"
_SEARCH_URL = f"{_BASE}/search"
_DOC_BASE = f"{_BASE}/documents/d/empresa-electrica-quito"
_TIMEOUT = 40.0
_SEARCH_TERM = "horarios"

# 60 is the largest page size the search portlet offers; the "horarios"
# query returned 57-61 results in total, so two pages cover it with room
# to grow.
_PAGE_SIZE = 60
_MAX_PAGES = 3

# Crisis archive, not a live feed — same long TTL as the Centrosur client.
_archivos_cache = TtlCache(ttl_seconds=21600.0, max_entries=1)
_fetch_lock = asyncio.Lock()

# Parsed schedules never change once published; one entry per PDF.
_horarios_cache = TtlCache(ttl_seconds=86400.0, max_entries=64)
# In-flight dedupe: concurrent misses for the same slug share one download +
# parse. Locks are popped once the fill finishes, so the dict stays bounded
# by the number of requests in flight.
_fill_locks: dict[str, asyncio.Lock] = {}

# Largest PDF in the archive is ~3.7 MB (`25-27`); the project default cap
# (5 MB) would leave little headroom, and a truncated PDF can't be parsed.
_MAX_PDF_BYTES = 15 * 1024 * 1024
# pypdf is CPU-bound and runs off the event loop; a pathological file must
# not stall every concurrent request on the HTTP transport.
_PARSE_TIMEOUT = 60.0
_SLUG_OK_RE = re.compile(r"^[A-Za-z0-9_.-]+$")

# Not reachable through the site search (see module docstring). Periods
# are copied from each PDF's first page, not inferred from the slug.
_SEED_ARCHIVOS: tuple[dict[str, str], ...] = (
    {
        "slug": "desconexion-30-31-01-1-",
        "periodo": "Lunes 30 de octubre de 2023",
        "fecha": "2023-10-30",
    },
    {
        "slug": "viernes-10-a-jueves-16",
        "periodo": "Lunes 13 a jueves 16 de noviembre de 2023",
        "fecha": "2023-11-13",
    },
    {
        "slug": "lunes-20-martes-21",
        "periodo": "Lunes 20 y martes 21 de noviembre de 2023",
        "fecha": "2023-11-20",
        "elaborado": "2023-11-15",
    },
    {
        "slug": "24-27-28-30",
        "periodo": "Viernes 24 a jueves 30 de noviembre de 2023",
        "fecha": "2023-11-24",
    },
    {
        "slug": "dic-05-06-y-07",
        "periodo": "Martes 5 a jueves 7 de diciembre de 2023",
        "fecha": "2023-12-05",
        "elaborado": "2023-11-29",
    },
    {
        "slug": "desconexion-8-a-14-de-diciembre-2023",
        "periodo": "Viernes 8 y lunes 11 a jueves 14 de diciembre de 2023",
        "fecha": "2023-12-08",
        "elaborado": "2023-12-07",
    },
    {
        "slug": "desconexion-15-18-19-20-y-21",
        "periodo": "Miércoles 20 y jueves 21 de diciembre de 2023",
        "fecha": "2023-12-20",
        "elaborado": "2023-12-18",
    },
    {
        "slug": "20-abril",
        "periodo": "Sábado 20 de abril de 2024",
        "fecha": "2024-04-20",
        "elaborado": "2024-04-20",
    },
    {"slug": "22-abril", "periodo": "Lunes 22 de abril de 2024", "fecha": "2024-04-22"},
    {
        "slug": "23-04-2024",
        "periodo": "Martes 23 de abril de 2024",
        "fecha": "2024-04-23",
    },
    {
        "slug": "25-04-2024",
        "periodo": "Jueves 25 de abril de 2024",
        "fecha": "2024-04-25",
    },
    {
        "slug": "26-04-2024",
        "periodo": "Viernes 26 de abril de 2024",
        "fecha": "2024-04-26",
    },
    {
        "slug": "29_04_2024",
        "periodo": "Lunes 29 de abril de 2024",
        "fecha": "2024-04-29",
    },
    {
        "slug": "30_04_2024",
        "periodo": "Martes 30 de abril de 2024",
        "fecha": "2024-04-30",
    },
    {
        "slug": "21-06-2024",
        "periodo": "Viernes 21 de junio de 2024",
        "fecha": "2024-06-21",
    },
    {
        "slug": "23-al-29-09-24",
        "periodo": "Lunes 23 a domingo 29 de septiembre de 2024",
        "fecha": "2024-09-23",
    },
    {
        "slug": "30-sep-al-06-oct",
        "periodo": "Lunes 30 de septiembre a domingo 6 de octubre de 2024",
        "fecha": "2024-09-30",
        "elaborado": "2024-09-26",
    },
    {
        "slug": "04-al-06-oct",
        "periodo": "Viernes 4 a domingo 6 de octubre de 2024",
        "fecha": "2024-10-04",
        "elaborado": "2024-10-02",
    },
    {
        "slug": "07-al-10-oct",
        "periodo": "Lunes 7 a jueves 10 de octubre de 2024",
        "fecha": "2024-10-07",
        "elaborado": "2024-10-06",
    },
    {
        "slug": "09-a-13-2024",
        "periodo": "Miércoles 9 a domingo 13 de octubre de 2024",
        "fecha": "2024-10-09",
        "elaborado": "2024-10-09",
    },
    # The one "Horarios"-era file whose article isn't tagged/titled
    # "Horarios": the site search only returns it for "programación".
    {
        "slug": "14-al-20-10-2024",
        "periodo": "Lunes 14 a domingo 20 de octubre de 2024",
        "fecha": "2024-10-14",
    },
    {
        "slug": "eeq-21-27-",
        "periodo": "Lunes 21 a domingo 27 de octubre de 2024",
        "fecha": "2024-10-21",
        "elaborado": "2024-10-18",
    },
    {
        "slug": "25-27",
        "periodo": "Viernes 25 a domingo 27 de octubre de 2024",
        "fecha": "2024-10-25",
        "elaborado": "2024-10-24",
    },
    {
        "slug": "eeq-28-3-1",
        "periodo": "Lunes 28 de octubre a domingo 3 de noviembre de 2024",
        "fecha": "2024-10-28",
        "elaborado": "2024-10-18",
    },
    {
        "slug": "eeq-d-28-30",
        "periodo": "Lunes 28 a miércoles 30 de octubre de 2024",
        "fecha": "2024-10-28",
        "elaborado": "2024-10-27",
    },
    {
        "slug": "mf-09-10-nov",
        "periodo": "Sábado 9 y domingo 10 de noviembre de 2024",
        "fecha": "2024-11-09",
        "elaborado": "2024-11-09",
    },
    {
        "slug": "13-14-nov-1",
        "periodo": "Miércoles 13 y jueves 14 de noviembre de 2024",
        "fecha": "2024-11-13",
        "elaborado": "2024-11-11",
    },
)

COBERTURA = (
    "Archivo de las crisis de 2023 y 2024, sin actualización. No se encontraron archivos de: "
    "antes del 30 de octubre de 2023; 31 de octubre al 12 de noviembre, 17 al 19 y 22 al 23 de "
    "noviembre, 1 al 4 y 15 al 19 de diciembre de 2023; 22 de diciembre de 2023 al 19 de abril "
    "de 2024; 21, 24, 27 y 28 de abril; 1 de mayo al 20 de junio; 22 de junio al 22 de "
    "septiembre; 4 de noviembre y 2 al 4 de diciembre de 2024; ni después del 19 de diciembre de 2024. Que falte un "
    "día no significa que no hubo cortes. Si dos archivos cubren el mismo día, el último en "
    "elaborarse o publicarse es la revisión."
)

_CARD_RE = re.compile(r'class="card-body">(.*?)</li', re.DOTALL)
# The search page always prints its hit count ("3 resultados para
# horarios"), even for zero hits; a response without it or any card is an
# anti-bot/maintenance page or a redesign, not a genuine empty result.
_RESULT_COUNT_RE = re.compile(r"\b\d+\s+resultados?\b", re.IGNORECASE)
_TITLE_RE = re.compile(r'class="card-title">(.*?)</h3>', re.DOTALL)
_DESC_RE = re.compile(r'class="card-description">(.*?)</p>', re.DOTALL)
_SLUG_RE = re.compile(r"/d/empresa-electrica-quito/([^\s\"<?&]+)")
_DATE_RE = re.compile(r"\b(20\d\d-\d\d-\d\d)\b")
_TAG_RE = re.compile(r"<[^>]+>")


def _clean(fragment: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(_TAG_RE.sub(" ", fragment))).strip()


def _parse_search_page(page: str) -> list[dict[str, Any]]:
    """Extract schedule entries from one page of search-result cards."""
    archivos = []
    for card in _CARD_RE.findall(page):
        desc_m = _DESC_RE.search(card)
        title_m = _TITLE_RE.search(card)
        if not desc_m or not title_m:
            continue
        desc = _clean(desc_m.group(1))
        slug_m = _SLUG_RE.search(desc)

        # News articles and forms also match "horarios"; only cards whose
        # description links a document are schedules.
        if not slug_m:
            continue
        date_m = _DATE_RE.search(desc)
        archivos.append(
            {
                "slug": slug_m.group(1),
                "periodo": _clean(title_m.group(1)),
                "fecha": date_m.group(1) if date_m else None,
                "origen": "busqueda_sitio",
            }
        )
    return archivos


def _with_url(archivo: dict[str, Any]) -> dict[str, Any]:
    return {**archivo, "url": f"{_DOC_BASE}/{archivo['slug']}"}


async def _fetch_archivos() -> list[dict[str, Any]]:
    cached = _archivos_cache.get("archivos")
    if cached is not None:
        return cached

    async with _fetch_lock:
        cached = _archivos_cache.get("archivos")
        if cached is not None:
            return cached

        encontrados: list[dict[str, Any]] = []
        logger.info("Descargando índice de cortes de EEQ (búsqueda: %s)", _SEARCH_TERM)
        # www.eeq.com.ec omits its Sectigo intermediate; the bundled one
        # completes the chain with verification still on (helpers/tls.py).
        async with os_trust_client(_BASE, follow_redirects=True) as session:
            for page_no in range(1, _MAX_PAGES + 1):
                resp = await session.get(
                    _SEARCH_URL,
                    params={"q": _SEARCH_TERM, "delta": _PAGE_SIZE, "start": page_no},
                    timeout=_TIMEOUT,
                )
                resp.raise_for_status()
                cards = _CARD_RE.findall(resp.text)
                if not cards and not _RESULT_COUNT_RE.search(resp.text):
                    raise ValueError(
                        "La búsqueda del sitio de EEQ no devolvió la lista de "
                        "resultados (¿bloqueo anti-bots o cambio de diseño?)."
                    )
                encontrados.extend(_parse_search_page(resp.text))
                if len(cards) < _PAGE_SIZE:
                    break

        # Seeds first so a live card for the same slug overrides them.
        by_slug = {s["slug"]: {**s, "origen": "semilla"} for s in _SEED_ARCHIVOS}
        by_slug.update({a["slug"]: a for a in encontrados})
        archivos = [_with_url(a) for a in by_slug.values()]
        archivos.sort(key=lambda a: a.get("fecha") or "", reverse=True)

        # Only cache when the live search contributed, so a broken search
        # page is retried instead of pinning the seed-only list for 6h.
        if encontrados:
            _archivos_cache.set("archivos", archivos)
        return archivos


async def search_eeq_cortes(query: str = "") -> dict[str, Any]:
    """
    List EEQ's (Quito) archive of scheduled power-cut PDFs from the 2023
    and 2024 blackout crises.

    Args:
        query: Free text matched (accent-insensitive) against periodo,
            fecha, or slug. Empty returns all files.
    """
    archivos = await _fetch_archivos()
    nota = COBERTURA
    if not any(a["origen"] == "busqueda_sitio" for a in archivos):
        nota = (
            "La búsqueda del sitio de EEQ no devolvió horarios en este momento; la lista trae solo "
            "los archivos fijos y faltan, entre otros, los posteriores al 14 de noviembre de 2024. "
            f"Reintenta más tarde. {COBERTURA}"
        )
    q = _strip(query)
    matched = [
        a
        for a in archivos
        if not q
        or q in _strip(a["periodo"])
        or q in _strip(a.get("fecha"))
        or q in _strip(a["slug"])
    ]
    return {
        "total": len(matched),
        "total_en_archivo": len(archivos),
        "source": (
            "Empresa Eléctrica Quito — Programación cortes del servicio de "
            "energía eléctrica (Quito y área de concesión)"
        ),
        "url_fuente": f"{_SEARCH_URL}?q={_SEARCH_TERM}",
        "nota": nota,
        "archivos": matched,
    }


async def _load_horarios(slug: str, url: str) -> dict[str, Any]:
    parsed = _horarios_cache.get(slug)
    if parsed is not None:
        return parsed
    lock = _fill_locks.setdefault(slug, asyncio.Lock())
    try:
        async with lock:
            parsed = _horarios_cache.get(slug)
            if parsed is None:
                logger.info("Descargando y procesando horario de cortes de EEQ: %s", slug)
                raw, truncated = await download_bytes(url, max_bytes=_MAX_PDF_BYTES)
                if truncated:
                    raise ValueError(f"el PDF {slug!r} supera {_MAX_PDF_BYTES // 2**20} MB")
                if not raw.startswith(b"%PDF"):
                    raise ValueError(f"{url} no devolvió un PDF")
                parsed = await asyncio.wait_for(
                    asyncio.to_thread(parse_pdf, raw), timeout=_PARSE_TIMEOUT
                )
                _horarios_cache.set(slug, parsed)
            return parsed
    finally:
        if _fill_locks.get(slug) is lock:
            _fill_locks.pop(slug, None)


async def get_eeq_cortes_horarios(slug: str, query: str = "") -> dict[str, Any]:
    """
    Parse one EEQ schedule PDF into rows of time block × substation ×
    sectors (see helpers/sources/eeq_cortes_pdf.py).

    Args:
        slug: The file's slug as returned by search_eeq_cortes (e.g.
            "vsd", "29_04_2024"), or its full URL.
        query: Free text matched (accent-insensitive) against substation
            and sectors, e.g. a neighbourhood. Empty returns every row.
    """
    slug = slug.strip().rstrip("/").rsplit("/", 1)[-1]
    if not _SLUG_OK_RE.match(slug):
        raise ValueError(f"slug inválido: {slug!r}")
    url = f"{_DOC_BASE}/{slug}"

    parsed = await _load_horarios(slug, url)

    q = _strip(query)
    filas = [
        f
        for f in parsed["filas"]
        if not q or q in _strip(f["subestacion"]) or q in _strip(f["sectores"])
    ]
    return {
        "slug": slug,
        "url": url,
        "paginas": parsed["paginas"],
        "total": len(filas),
        "total_en_archivo": len(parsed["filas"]),
        "filas_sin_subestacion": parsed["filas_sin_subestacion"],
        "filas_sin_horario": parsed["filas_sin_horario"],
        "filas": filas,
    }
