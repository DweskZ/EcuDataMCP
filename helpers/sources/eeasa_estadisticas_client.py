"""EEASA (Empresa Eléctrica Ambato: Tungurahua, Pastaza, Napo and part of
Morona Santiago) yearly statistics, one file per year.

https://www.eeasa.com.ec/estadisticas/ is a plain table of links: name, size
and file. On 2026-12-25 it listed 2008 to 2024 without gaps, .xls up to 2013
and PDF with a text layer from 2014. The reports carry monthly energy by
province and billing against collection; none of it is on CKAN.

CNEL's `/intranet-indicadores/` (FMIK/TTIK, losses, collection, 2011 to April
2024) was the other candidate: it now answers 404 and its WordPress API no
longer returns the page.
"""

from __future__ import annotations

import asyncio
import re
from html import unescape
from typing import Any

from helpers.cache import TtlCache
from helpers.http_client import get_with_retry, new_client

_URL = "https://www.eeasa.com.ec/estadisticas/"
_SECCION = {
    "seccion": "estadistica_anual",
    "nombre": "Estadística anual (un archivo por año, desde 2008)",
    "url": _URL,
}
_ROW_RE = re.compile(r"<tr>(.*?)</tr>", re.DOTALL)
_CELL_RE = re.compile(r"<td[^>]*>(.*?)</td>", re.DOTALL)
_HREF_RE = re.compile(r'href="(https://www\.eeasa\.com\.ec/content/uploads/[^"]+)"')
_ANIO_RE = re.compile(r"\b(20\d\d)\b")

_cache = TtlCache(ttl_seconds=21600.0, max_entries=1)
_lock = asyncio.Lock()


def list_secciones() -> list[dict[str, str]]:
    return [dict(_SECCION)]


def _parse(html: str) -> list[dict[str, Any]]:
    archivos = []
    for row in _ROW_RE.findall(html):
        cells = _CELL_RE.findall(row)
        href = _HREF_RE.search(row)
        if len(cells) < 3 or not href:
            continue
        titulo = unescape(re.sub(r"<[^>]+>", "", cells[0])).strip()
        anio = _ANIO_RE.search(titulo)
        url = unescape(href.group(1))
        archivos.append(
            {
                "titulo": titulo,
                "anio": int(anio.group(1)) if anio else None,
                "formato": url.rsplit(".", 1)[-1].upper(),
                "tamano": unescape(re.sub(r"<[^>]+>", "", cells[1])).strip() or None,
                "url": url,
            }
        )
    return archivos


async def get_seccion_archivos(seccion: str) -> dict[str, Any]:
    if seccion != _SECCION["seccion"]:
        raise ValueError(f"Sección '{seccion}' no reconocida. Válidas: {_SECCION['seccion']}")
    async with _lock:
        archivos = _cache.get(seccion)
        if archivos is None:
            async with new_client(_URL) as client:
                response = await get_with_retry(client, _URL)
            response.raise_for_status()
            archivos = _parse(response.text)
            if not archivos:
                raise ValueError(
                    "La página de estadísticas de EEASA no trae la tabla de archivos "
                    "(¿mantenimiento o cambio de diseño?)."
                )
            _cache.set(seccion, archivos)
    anios = sorted(a["anio"] for a in archivos if a["anio"])
    descripcion = (
        "Informes anuales de EEASA (energía mensual por provincia, facturación y recaudación)."
    )
    if anios:
        descripcion += f" Último año publicado: {anios[-1]}."
        faltan = sorted(set(range(anios[0], anios[-1] + 1)) - set(anios))
        if faltan:
            descripcion += f" Años sin archivo: {', '.join(map(str, faltan))}."
    return {**_SECCION, "descripcion": descripcion, "archivos": archivos}
