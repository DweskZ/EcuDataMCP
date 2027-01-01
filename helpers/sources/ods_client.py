"""Files of ODS Ecuador (odsecuador.ec), the Secretaría de Planificación's SDG site.

Checked 2027-01-01: progress reports and national voluntary reviews, local
voluntary reviews, and on the documents page the PND 2025-2029 to SDG alignment
workbook. The indicator figures are not files: they are in the site's Power BI
report (query_sut_indicador fuente="pnd", indicador="ods").
"""

from __future__ import annotations

import html
import re
from typing import Any
from urllib.parse import unquote, urljoin

from helpers.cache import TtlCache
from helpers.download import download_bytes
from helpers.text_match import matches_all_words

_URL = "https://www.odsecuador.ec/"
# page id -> (tipo, extensions listed from it)
_PAGES = {
    362: ("informe_avance", "pdf"),
    376: ("informe_local", "pdf"),
    1142: ("alineacion_pnd", "xlsx"),
}

_cache = TtlCache(ttl_seconds=21600.0, max_entries=1, persist="ods")


def parse_archivos(page: str, tipo: str, extension: str) -> list[dict[str, Any]]:
    items = []
    for href in dict.fromkeys(re.findall(rf'<a\b[^>]*href="([^"]+\.{extension})"', page)):
        url = urljoin(_URL, html.unescape(href))
        nombre = unquote(url.rsplit("/", 1)[-1].rsplit(".", 1)[0])
        item: dict[str, Any] = {
            "titulo": re.sub(r"[-_]+", " ", nombre),
            "url": url,
            "formato": extension.upper(),
            "tipo": tipo,
        }
        if anios := re.findall(r"(?<!\d)20[12]\d(?!\d)", nombre):
            item["anio"] = int(anios[-1])
        items.append(item)
    return items


async def _archivos() -> list[dict[str, Any]]:
    cached = _cache.get("archivos")
    if cached is not None:
        return cached
    try:
        items = []
        for page_id, (tipo, extension) in _PAGES.items():
            url = f"{_URL}?p={page_id}"
            raw, truncated = await download_bytes(url)
            if truncated:
                raise ValueError(f"La página {url} superó el límite de descarga.")
            found = parse_archivos(raw.decode("utf-8", errors="replace"), tipo, extension)
            if not found:
                raise ValueError(f"No se reconocieron archivos en {url}.")
            items += found
    except Exception as exc:
        stale = _cache.serve_stale("archivos", exc)
        if stale is None:
            raise
        return stale
    _cache.set("archivos", items)
    return items


async def search_archivos(query: str = "") -> dict[str, Any]:
    """SDG reports and the PND to SDG alignment workbook."""
    archivos = [a for a in await _archivos() if matches_all_words(query, a["titulo"], a["tipo"])]
    return {
        "source": "ODS Ecuador (Secretaría Nacional de Planificación)",
        "url_fuente": _URL,
        "nota": (
            "Informes, no series: las cifras de los indicadores ODS 2018-2025 están en "
            'query_sut_indicador(fuente="pnd", indicador="ods") y, hasta 2024, en el CSV de '
            "CKAN 'matriz-de-indicadores-ods'."
        ),
        "archivos": archivos,
    }
