"""Proforma of Ecuador's Presupuesto General del Estado, as sent to the Assembly.

The ministry keeps one index post, "Proformas enviadas a la Asamblea Nacional",
that links a post per submission, 2012 to 2027 (checked 2026-12-26); 2019 and 2020
have two. Both levels are read from the WordPress posts API by slug, so a new year
appears as soon as the index links it.

Every submission has the same layout: a table with one column per section, whose
first row names them (INGRESOS, GASTOS, PLAN ANUAL DE INVERSIÓN...). Link texts
repeat between columns ("Por Entidad"), so the column is what tells income from
spending. The index also links the extended budgets ("presupuesto prorrogado") of
2021, 2024 and 2025, which are not proformas and have no such table: only their
page is returned.

Older links use finanzas.gob.ec, which redirects to the current host, but without
`www` its certificate does not match; they are rewritten to the current host.
"""

from __future__ import annotations

import html
import json
import re
from typing import Any
from urllib.parse import quote, urlencode, urlsplit

from helpers.cache import TtlCache
from helpers.download import download_bytes
from helpers.text_match import matches_all_words
from helpers.text_utils import strip_accents
from helpers.tool_errors import unrecognised_page

_SITE = "https://www.economicoproductivo.gob.ec"
_POSTS_URL = f"{_SITE}/wp-json/wp/v2/posts"
_INDEX_SLUG = "proforma-enviada"

_OLD_HOST_RE = re.compile(r"^https?://(?:www\.)?finanzas\.gob\.ec(?=/)")
_LINK_RE = re.compile(r'<a\b[^>]*?\shref="([^"]*)"[^>]*>(.*?)</a>', re.DOTALL)
_CELL_RE = re.compile(r"<t[dh]\b[^>]*>")
_YEAR_RE = re.compile(r"20\d\d")

_cache = TtlCache(ttl_seconds=21600.0, max_entries=30)


def _plain(fragment: str) -> str:
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", fragment)).split())


def _links(fragment: str) -> list[tuple[str, str | None]]:
    """(text, url) of each link; url is None when the page's own link is broken."""
    out = []
    for href, text in _LINK_RE.findall(fragment):
        if titulo := _plain(text):
            url = _OLD_HOST_RE.sub(_SITE, html.unescape(href).strip())
            on_site = urlsplit(url).netloc == urlsplit(_SITE).netloc
            out.append((titulo, quote(url, safe=":/?&=%") if on_site else None))
    return out


def parse_documentos(content: str) -> list[dict[str, Any]]:
    """Documents of one submission, by section; [] when it has no section table."""
    # "Por Consejo Sectoria</a>l": a letter left out of the link.
    content = re.sub(r"</a>(\w+)", r"\1</a>", content)
    before, _, rest = content.partition("<table")
    table, _, after = rest.partition("</table>")
    secciones: list[str] = []
    columns: list[list[tuple[str, str | None]]] = []
    for row in table.split("<tr")[1:]:
        cells = _CELL_RE.split(row)[1:]
        if secciones:
            for column, cell in zip(columns, cells, strict=False):
                column.extend(_links(cell))
        elif cells and _plain(cells[0]).upper() == "INGRESOS":
            secciones = [_plain(cell) for cell in cells]
            columns = [[] for _ in cells]
    if not secciones:
        return []
    groups = [(None, _links(before + after)), *zip(secciones, columns, strict=True)]
    return [
        {"titulo": titulo, "seccion": seccion or None, "url": url}
        for seccion, links in groups
        for titulo, url in links
    ]


async def _contents(slugs: list[str]) -> dict[str, str]:
    """slug -> HTML content of those posts."""
    key = ",".join(slugs)
    cached = _cache.get(key)
    if cached is not None:
        return cached
    query = urlencode({"slug": key, "_fields": "slug,content"}, safe=",")
    raw, _ = await download_bytes(f"{_POSTS_URL}?{query}")
    contents = {post["slug"]: post["content"]["rendered"] for post in json.loads(raw)}
    if missing := [slug for slug in slugs if slug not in contents]:
        raise unrecognised_page(
            f"El sitio del ministerio no devolvió la página {', '.join(missing)}"
        )
    _cache.set(key, contents)
    return contents


async def get_proforma(anio: int | None = None, query: str = "") -> dict[str, Any]:
    """Documents of one year's proforma (default: the newest), filtered by free text."""
    index = (await _contents([_INDEX_SLUG]))[_INDEX_SLUG]
    pages: dict[int, dict[str, str]] = {}
    for label, url in _links(index):
        if url and (year := _YEAR_RE.search(label)):
            slug = urlsplit(url).path.strip("/")
            pages.setdefault(int(year.group()), {})[slug] = label.removeprefix("Proforma ")
    if not pages:
        raise unrecognised_page("El índice de proformas del ministerio no enlaza ningún año")
    anio = anio or max(pages)
    if anio not in pages:
        raise ValueError(
            f"El ministerio no publica una proforma de {anio}. "
            f"Años disponibles: {', '.join(map(str, sorted(pages)))}."
        )

    contents = await _contents(list(pages[anio]))
    archivos: list[dict[str, Any]] = []
    envios, prorrogados = [], []
    for slug, label in pages[anio].items():
        page = {"envio": label, "url": f"{_SITE}/{slug}/"}
        documentos = parse_documentos(contents[slug])
        if documentos:
            envios.append({**page, "documentos": len(documentos)})
            archivos += [{**documento, "envio": label} for documento in documentos]
        elif "prorrogado" in strip_accents(contents[slug]):
            prorrogados.append(page)
        else:
            raise unrecognised_page(f"La página {page['url']} no tiene la tabla de documentos")
    archivos = [
        a for a in archivos if matches_all_words(query, a["titulo"], a["seccion"], a["envio"])
    ]
    return {
        "source": "MEF (hoy Ministerio de Desarrollo Económico y Productivo): proforma del PGE",
        "url_fuente": f"{_SITE}/{_INDEX_SLUG}/",
        "nota": (
            "Es la proforma que el Ejecutivo envió a la Asamblea Nacional, no el presupuesto "
            "aprobado ni el codificado. Hay reportes que ponen al lado el codificado del año en "
            "curso: la cifra propuesta es la de la columna PROFORMA. Los presupuestos publicados "
            f"en el Registro Oficial están en {_SITE}/proformas-aprobadas/."
        ),
        "anio": anio,
        "anios_disponibles": sorted(pages),
        "envios": envios,
        "presupuesto_prorrogado": prorrogados,
        "total": len(archivos),
        "archivos": archivos,
    }
