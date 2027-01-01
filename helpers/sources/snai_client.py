"""SNAI (Servicio Nacional de Atención Integral a Personas Privadas de Libertad),
prison population reports.

The statistics page (checked 2027-01-01) has one tab per year, 2017 on: a
workbook per month for the current year and one yearly workbook for earlier
years. The indicator files further down the page are not listed.
"""

from __future__ import annotations

import html
import re
from typing import Any

from helpers.cache import TtlCache
from helpers.download import download_bytes
from helpers.text_match import matches_all_words

_URL = "https://www.atencionintegral.gob.ec/estadisticas/"

_TAB_RE = re.compile(r'<li><a href="">\s*(20\d\d)\s*</a></li>')
_ENTRY_RE = re.compile(
    r'<h3 class="uk-accordion-title">([^<]*)</h3>|<a\b[^>]*href="([^"]+\.xlsx)"[^>]*>(.*?)</a>',
    re.DOTALL,
)

_cache = TtlCache(ttl_seconds=21600.0, max_entries=1, persist="snai")


def parse_reportes(page: str) -> list[dict[str, Any]]:
    # Only the first tab widget: a second one further down holds the indicators.
    widget = page.split('class="uk-subnav')[1]
    years = _TAB_RE.findall(widget)
    items = []
    for year, panel in zip(years, widget.split('<div class="uk-panel">')[1:]):
        heading = ""
        for title, href, text in _ENTRY_RE.findall(panel):
            if title:
                heading = title.strip()
                continue
            # Older years have no month heading; the button says the period.
            period = html.unescape(heading or re.sub(r"<[^>]+>", "", text)).strip()
            items.append(
                {
                    "titulo": f"Personas privadas de libertad (PPL), {period} {year}",
                    "url": html.unescape(href),
                    "formato": "XLSX",
                    "tipo": "poblacion_penitenciaria",
                    "anio": int(year),
                    "periodo": period,
                }
            )
    return items


async def _reportes() -> list[dict[str, Any]]:
    cached = _cache.get("reportes")
    if cached is not None:
        return cached
    try:
        raw, truncated = await download_bytes(_URL)
        if truncated:
            raise ValueError(f"La página {_URL} superó el límite de descarga.")
        page = raw.decode("utf-8", errors="replace")
        items = parse_reportes(page) if 'class="uk-subnav' in page else []
        if not items:
            raise ValueError(f"No se reconocieron los reportes en {_URL}.")
    except Exception as exc:
        stale = _cache.serve_stale("reportes", exc)
        if stale is None:
            raise
        return stale
    _cache.set("reportes", items)
    return items


async def search_archivos(query: str = "") -> dict[str, Any]:
    """Prison population workbooks, newest first."""
    archivos = [a for a in await _reportes() if matches_all_words(query, a["titulo"], a["tipo"])]
    return {
        "source": "SNAI (Servicio Nacional de Atención Integral a Personas Privadas de Libertad)",
        "url_fuente": _URL,
        "nota": (
            "Libros XLSX de población penitenciaria: uno por mes del año en curso y uno "
            "anual para años anteriores. Ábrelos con read_zip_member (member=''). Las "
            "hojas cambian entre años."
        ),
        "archivos": archivos,
    }
