"""Quito Cómo Vamos (civil society), perception survey and quality-of-life reports.

Four listings, all public (checked 2026-12-23):

- The perception-survey databases, 2020-2024, in a public Google Drive folder
  linked from the survey viewer (datos.quitocomovamos.org). One ZIP of 0.5-2.2
  MB per year with the respondent-level XLSX and, except in 2023, SPSS files.
  The viewer itself is static charts with no data behind it.
- The yearly survey reports (PDF), linked from the same viewer.
- The "Informe de Calidad de Vida", 2020 on (PDF).
- "Datos al Paso" fact sheets by topic (PDF).

The reports compile administrative figures from other institutions; the survey
is Quito Cómo Vamos's own.
"""

from __future__ import annotations

import asyncio
import html
import re
from collections.abc import Callable
from typing import Any
from urllib.parse import urljoin

from helpers.cache import TtlCache
from helpers.download import download_bytes
from helpers.text_utils import strip_accents

_VISOR_URL = "https://datos.quitocomovamos.org/index.html"
_INFORMES_URL = "https://quitocomovamos.org/explora-los-datos/"
_FICHAS_URL = "https://quitocomovamos.org/datos-al-paso/"

_DRIVE_FOLDER_RE = re.compile(r"drive\.google\.com/drive/folders/([\w-]+)")
_DRIVE_ENTRY_RE = re.compile(
    r'drive\.google\.com/file/d/([\w-]+)/[^"]*".*?class="flip-entry-title">(.*?)</div>', re.DOTALL
)
_PDF_LINK_RE = re.compile(r'<a\b[^>]*href="([^"]+\.pdf)"[^>]*>(.*?)</a>', re.DOTALL | re.IGNORECASE)
_YEAR_RE = re.compile(r"20[12]\d")

_cache = TtlCache(ttl_seconds=21600.0, max_entries=4, persist="quito_como_vamos")


def _text(fragment: str) -> str:
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", fragment)).split())


def _pdf_links(page: str, base: str) -> dict[str, str]:
    """PDF url -> visible text; an icon and its caption link the same file."""
    links: dict[str, str] = {}
    for href, inner in _PDF_LINK_RE.findall(page):
        url = urljoin(base, html.unescape(href))
        links[url] = f"{links.get(url, '')} {_text(inner)}".strip()
    return links


def parse_bases(listing: str) -> list[dict[str, Any]]:
    items = []
    for drive_id, name in _DRIVE_ENTRY_RE.findall(listing):
        year = _YEAR_RE.search(name)
        items.append(
            {
                "titulo": "Base de datos de la Encuesta de Percepción Ciudadana"
                + (f" {year[0]}" if year else ""),
                "url": f"https://drive.usercontent.google.com/download?id={drive_id}&export=download",
                "formato": _text(name).rsplit(".", 1)[-1].upper(),
                "tipo": "base_encuesta",
                "anio": int(year[0]) if year else None,
                "archivo": _text(name),
            }
        )
    return items


def parse_informes_encuesta(page: str) -> list[dict[str, Any]]:
    items = []
    for url in _pdf_links(page, _VISOR_URL):
        year = _YEAR_RE.search(url.rsplit("/", 1)[-1])
        items.append(
            {
                "titulo": "Informe de la Encuesta de Percepción Ciudadana"
                + (f" {year[0]}" if year else ""),
                "url": url,
                "formato": "PDF",
                "tipo": "informe_encuesta",
                "anio": int(year[0]) if year else None,
            }
        )
    return items


def parse_informes_calidad(page: str) -> list[dict[str, Any]]:
    items = []
    for url, text in _pdf_links(page, _INFORMES_URL).items():
        # The caption is the edition; file names carry it too, except the first.
        year = _YEAR_RE.search(text) or _YEAR_RE.search(url.rsplit("/", 1)[-1])
        items.append(
            {
                "titulo": "Informe de Calidad de Vida" + (f" {year[0]}" if year else ""),
                "url": url,
                "formato": "PDF",
                "tipo": "informe_calidad_vida",
                "anio": int(year[0]) if year else None,
            }
        )
    return items


def parse_fichas(page: str) -> list[dict[str, Any]]:
    items = []
    for url in _pdf_links(page, _FICHAS_URL):
        name = url.rsplit("/", 1)[-1][: -len(".pdf")]
        # "05_Fact_Seguridad", "10Factsheet_Economia2025": number, label, topic, year.
        year = re.search(r"20[12]\d$", name)
        topic = re.sub(r"^\d*_?Fact(sheet)?_|20\d\d$", "", name)
        topic = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", topic).replace("_", " ")
        uploaded = re.search(r"/uploads/(20\d\d)/", url)
        items.append(
            {
                "titulo": f"Datos al Paso: {topic}" + (f" {year[0]}" if year else ""),
                "url": url,
                "formato": "PDF",
                "tipo": "ficha",
                "anio": int(year[0]) if year else None,
                # The year the sheet was uploaded, not the year of its figures.
                "publicado": int(uploaded[1]) if uploaded else None,
            }
        )
    return items


async def _page(url: str) -> str:
    raw, truncated = await download_bytes(url)
    if truncated:
        raise ValueError(f"La página {url} superó el límite de descarga.")
    return raw.decode("utf-8", errors="replace")


async def _bases() -> list[dict[str, Any]]:
    folder = _DRIVE_FOLDER_RE.search(await _page(_VISOR_URL))
    if folder is None:
        raise ValueError(f"{_VISOR_URL} ya no enlaza la carpeta de bases de datos.")
    return parse_bases(
        await _page(f"https://drive.google.com/embeddedfolderview?id={folder[1]}#list")
    )


async def _from_page(
    url: str, parse: Callable[[str], list[dict[str, Any]]]
) -> list[dict[str, Any]]:
    return parse(await _page(url))


async def _cached(key: str) -> list[dict[str, Any]]:
    cached = _cache.get(key)
    if cached is not None:
        return cached
    try:
        if key == "bases":
            items = await _bases()
        elif key == "informes_encuesta":
            items = await _from_page(_VISOR_URL, parse_informes_encuesta)
        elif key == "informes_calidad":
            items = await _from_page(_INFORMES_URL, parse_informes_calidad)
        else:
            items = await _from_page(_FICHAS_URL, parse_fichas)
    except Exception as exc:
        stale = _cache.serve_stale(key, exc)
        if stale is None:
            raise
        return stale
    if items:
        _cache.set(key, items)
    return items


async def search_archivos(query: str = "") -> dict[str, Any]:
    """Survey databases, survey reports, quality-of-life reports and fact sheets."""
    groups = await asyncio.gather(
        *(_cached(k) for k in ("bases", "informes_encuesta", "informes_calidad", "fichas"))
    )
    archivos = [item for group in groups for item in group]
    words = strip_accents(query).split()
    if words:
        archivos = [
            a
            for a in archivos
            if all(
                w in strip_accents(f"{a['titulo']} {a['tipo']} {a.get('anio') or ''}")
                for w in words
            )
        ]
    return {
        "source": "Quito Cómo Vamos (sociedad civil)",
        "url_fuente": _INFORMES_URL,
        "nota": (
            "`base_encuesta` es la encuesta de percepción por persona (unas 1.000 entrevistas por "
            "ronda, 2020-2024): ábrela con list_zip_contents y read_zip_member. 2020, 2021 y 2022 "
            "traen ponderador (columna `wp` o 'Ponderación'); en 2023 y 2024 no se encontró uno. "
            "Las preguntas y códigos cambian entre años: compara el texto de la pregunta antes de "
            "armar una serie. La encuesta mide percepción, no registros administrativos. Los "
            "informes de calidad de vida recopilan cifras de otras instituciones: cita la fuente "
            "primaria que indica cada una. Citar a Quito Cómo Vamos; el informe de 2024 no permite "
            "el uso comercial."
        ),
        "archivos": archivos,
    }
