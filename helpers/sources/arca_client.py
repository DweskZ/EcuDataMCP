"""Statistical bulletins of ARCA, the water regulator (regulacionagua.gob.ec).

Checked 2027-01-01: one page links the "Boletín Estadístico de Agua Potable y
Saneamiento", a benchmarking of the public providers with indicators by canton
(coverage, continuity, unit cost, non-revenue water, sample conformity). It is
the open official source for Quito's water figures: EPMAPS's own site rejects
automated requests.
"""

from __future__ import annotations

import html
import re
from typing import Any
from urllib.parse import unquote

from helpers.cache import TtlCache
from helpers.download import download_bytes
from helpers.text_match import matches_all_words

_URL = "https://www.regulacionagua.gob.ec/boletin-estadistico-agua-potable-y-saneamiento/"

_cache = TtlCache(ttl_seconds=21600.0, max_entries=1, persist="arca")


def parse_boletines(page: str) -> list[dict[str, Any]]:
    links = re.findall(r'(?:href|src)="([^"]+/Bolet[^"/]+\.pdf)"', page)
    return [
        {
            "titulo": re.sub(r"[-_]+", " ", unquote(url.rsplit("/", 1)[-1][:-4])),
            "url": html.unescape(url),
            "formato": "PDF",
        }
        for url in dict.fromkeys(links)
    ]


async def _boletines() -> list[dict[str, Any]]:
    cached = _cache.get("boletines")
    if cached is not None:
        return cached
    try:
        raw, truncated = await download_bytes(_URL)
        if truncated:
            raise ValueError(f"La página {_URL} superó el límite de descarga.")
        items = parse_boletines(raw.decode("utf-8", errors="replace"))
        if not items:
            raise ValueError(f"No se reconocieron los boletines en {_URL}.")
    except Exception as exc:
        stale = _cache.serve_stale("boletines", exc)
        if stale is None:
            raise
        return stale
    _cache.set("boletines", items)
    return items


async def search_archivos(query: str = "") -> dict[str, Any]:
    """Water and sanitation bulletins, as the page lists them."""
    return {
        "source": "ARCA (Agencia de Regulación y Control del Agua)",
        "url_fuente": _URL,
        "nota": (
            "Benchmarking de prestadores públicos con indicadores por cantón, Quito incluido "
            "(cobertura, continuidad, costo del m³, agua no contabilizada, calidad). Los años "
            "del nombre son de publicación: mira la portada para el año de los datos. Varias "
            "cifras están en gráficos. read_pdf llega a 50 MB: el boletín 2024 pesa más y "
            "hay que descargarlo aparte."
        ),
        "archivos": [a for a in await _boletines() if matches_all_words(query, a["titulo"])],
    }
