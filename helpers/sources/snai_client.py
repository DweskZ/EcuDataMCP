"""SNAI (Servicio Nacional de Atención Integral a Personas Privadas de Libertad),
prison population reports and indicator files.

The statistics page (checked 2027-01-01) has one tab per year, 2017 on: a
workbook per month for the current year and one yearly workbook for earlier
years. Further down, a second tab widget holds the PND and ODS 16.3.2 indicator
files (xls, xlsx, zip, rar).

Its five .rar links point to formularios.atencionintegral.gob.ec, which has no
DNS address. The site's own media library (listed by /wp-json/wp/v2/media) has a
ZIP for each, which the page does not link.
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

_LINK_RE = re.compile(
    r'<h3 class="uk-accordion-title">([^<]*)</h3>'
    r'|<a\b[^>]*href="([^"]+\.(?:xlsx|xls|zip|rar))"[^>]*>(.*?)</a>',
    re.DOTALL,
)

_UPLOADS = "https://www.atencionintegral.gob.ec/wp-content/uploads"
_DEAD = "https://formularios.atencionintegral.gob.ec/wp-content/uploads"
# Dead .rar link -> ZIP copy. 2024/04/Anual.zip is the 2023 annual base with the
# 9.4.x indicators of the PND 2021-2025 tab.
_COPIAS = {
    f"{_DEAD}/2025/01/Anual-2024.rar": f"{_UPLOADS}/2025/01/Anual-2024.zip",
    f"{_DEAD}/2025/01/I-Semestre-2024.rar": f"{_UPLOADS}/2025/01/I-Semestre-2024.zip",
    f"{_DEAD}/2025/01/Anual-2023-1.rar": f"{_UPLOADS}/2025/01/Anual-2023.zip",
    f"{_DEAD}/2025/01/I-Semestre-2023.rar": f"{_UPLOADS}/2023/07/I-Semestre-2023.zip",
    f"{_DEAD}/2025/01/Anual-2.rar": f"{_UPLOADS}/2024/04/Anual.zip",
}

_COMO_ABRIR = {
    "XLS": "read_zip_member con member=''; sheet elige la hoja.",
    "XLSX": "read_zip_member con member=''; sheet elige la hoja.",
    "ZIP": (
        "list_zip_contents y luego read_zip_member con el nombre del archivo "
        "(read_pdf con member si es un PDF)."
    ),
    "RAR": "El servidor no abre .rar: hay que descargarlo y descomprimirlo aparte.",
}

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


def parse_indicadores(page: str) -> list[dict[str, Any]]:
    widgets = page.split('class="uk-subnav')
    if len(widgets) < 3:
        return []
    tabs = re.findall(r'<li><a href="">([^<]*)</a></li>', widgets[2])
    items: dict[str, dict[str, Any]] = {}
    for tab, panel in zip(tabs, widgets[2].split('<div class="uk-panel">')[1:]):
        grupo = html.unescape(tab).strip()
        heading = ""
        for title, href, text in _LINK_RE.findall(panel):
            if title:
                heading = html.unescape(title).strip()
                continue
            url = html.unescape(href)
            copia = _COPIAS.get(url, url)
            # The same 2025 files sit under two tabs: keep the first.
            if copia in items:
                continue
            boton = html.unescape(re.sub(r"<[^>]+>", "", text)).strip()
            if boton == "Descargar Documento":
                boton = ""
            formato = copia.rsplit(".", 1)[1].upper()
            item: dict[str, Any] = {
                "titulo": ", ".join(filter(None, [grupo, heading, boton])),
                "url": copia,
                "formato": formato,
                "tipo": "ficha_indicador" if heading.startswith("Fichas") else "indicador",
                "como_abrir": _COMO_ABRIR[formato],
            }
            anio = re.search(r"\b20\d\d\b", f"{boton} {heading}")
            if anio:
                item["anio"] = int(anio.group())
            if copia != url:
                item["nota"] = (
                    f"La página enlaza {url}, que no resuelve; esta es la copia ZIP "
                    "de la biblioteca de medios del SNAI y puede no ser idéntica."
                )
            items[copia] = item
    return list(items.values())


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
        items += parse_indicadores(page)
    except Exception as exc:
        stale = _cache.serve_stale("reportes", exc)
        if stale is None:
            raise
        return stale
    _cache.set("reportes", items)
    return items


async def search_archivos(query: str = "") -> dict[str, Any]:
    """Prison population workbooks, newest first, then the indicator files."""
    archivos = [a for a in await _reportes() if matches_all_words(query, a["titulo"], a["tipo"])]
    return {
        "source": "SNAI (Servicio Nacional de Atención Integral a Personas Privadas de Libertad)",
        "url_fuente": _URL,
        "nota": (
            "Población penitenciaria (tipo poblacion_penitenciaria): un XLSX por mes del "
            "año en curso y uno anual para años anteriores; ábrelos con read_zip_member "
            "(member=''). Las hojas cambian entre años. Indicadores del PND y ODS 16.3.2 "
            "(tipo indicador) y sus fichas (ficha_indicador): ver como_abrir. Cinco "
            "enlaces .rar de la página no resuelven y se sustituyen por copias ZIP "
            "de la biblioteca de medios del propio SNAI."
        ),
        "archivos": archivos,
    }
