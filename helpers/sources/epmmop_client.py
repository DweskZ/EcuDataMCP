"""EPMMOP (Quito's mobility and public-works company), transparency files.

epmmop.quito.gob.ec publishes the monthly transparency-law (LOTAIP) files in two
layouts (checked 2026-12-23 from a connection in Ecuador):

- 2011 to April 2025: a table with one row per file. One page per year up to
  2024 (`/transparencia-2024/`), one per month in 2025 (`/lotaip-abril-2025/`).
  PDF until August 2023, CSV with dictionary and metadata from then on.
- May 2025 on: one page per month and topic
  (`/6-presupuesto-de-la-institucion-noviembre-2026/`), whose file list the page
  loads from the site's FileBird document library with a POST that repeats the
  request embedded in the page (`data-json`). Every topic and month from May 2025
  to November 2026 had its page.

Only the seven topics about works, money and plans are listed. The rest is left
out: staff directory, pay, leave and travel, the authorities' meetings, requests
from citizens (these carry people's names) and boilerplate such as forms.

The host does not answer from Canada or from the Bogotá VM (2026-12): it needs a
server in Ecuador.
"""

from __future__ import annotations

import asyncio
import html
import json
import re
from datetime import date
from typing import Any

import httpx

from helpers.cache import TtlCache
from helpers.download import download_bytes, post_json_bytes
from helpers.geo_proxy import unreachable_hint
from helpers.text_utils import SPANISH_MONTHS_FULL, strip_accents

_SITE = "https://epmmop.quito.gob.ec"
_LIBRARY_URL = f"{_SITE}/wp-json/filebird/v1/get-attachments"
_FIRST_YEAR = 2011
# First month of the page-per-topic layout.
_LIBRARY_FROM = (2025, 5)
# Each topic-month costs two requests, so a call reads the newest ones only.
_MAX_LIBRARY_PAGES = 14
_CONCURRENCY = 4

_MES_NOMBRE = {n: name for name, n in SPANISH_MONTHS_FULL.items() if name != "setiembre"}

# tema -> (page slug, LOTAIP letter used until 2023, words in titles, words in a query)
_TEMAS: dict[str, tuple[str, str, str, str]] = {
    "presupuesto": (
        "6-presupuesto-de-la-institucion",
        "g",
        r"presupuest|\b20\d{4} (gastos|ing)\b",
        r"presupuest\w*|cedulas?|gastos?|ingresos?",
    ),
    "contratacion": (
        "8-procesos-de-contratacion-publica",
        "i",
        r"procesos? de contratacion",
        r"contratacion(es)?|contratos?|compras?",
    ),
    "metas": (
        (
            "1-3-metas-y-objetivos-de-las-unidades-administrativas-de-conformidad-con-sus-"
            "programas-operativos"
        ),
        "a4",
        r"\bmetas\b",
        r"metas?|objetivos?",
    ),
    "planes": ("10-planes-y-programas", "k", r"planes y programas", r"plan(es)?|programas?"),
    "convenios": (
        "18-detalle-de-convenios-nacionales-e-internacionales",
        "",
        r"convenios nacionales",
        r"convenios?",
    ),
    "auditorias": (
        "7-resultados-de-las-auditorias-internas-y-gubernamentales",
        "h",
        r"auditorias?",
        r"auditorias?",
    ),
    "credito": (
        "11-contratos-de-credito-externos-o-internos",
        "l",
        r"contratos de credito",
        r"creditos?|deudas?",
    ),
}
_TIPOS = ("datos", "diccionario", "metadatos", "documento")

_ROW_RE = re.compile(
    r'<tr data-group="([^"]*)" data-format="([^"]*)" data-search="([^"]*)">(.*?)</tr>', re.DOTALL
)
_ROW_LINK_RE = re.compile(r'class="doc-title" href="([^"]+)"[^>]*>(.*?)</a>', re.DOTALL)
_LIBRARY_RE = re.compile(r'class="njt-fbdl" data-json="([^"]*)"')
_MONTH_PAGE_RE = re.compile(r"/lotaip-([a-z]+)(?:-(20\d\d))?/")

_cache = TtlCache(ttl_seconds=21600.0, max_entries=400, persist="epmmop")


def _today() -> date:
    return date.today()


def _plain(fragment: str) -> str:
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", fragment)).split())


def _tipo(plain: str) -> str:
    # "dirccionario", "direccion_datos" and "medadatos" are the source's typos.
    if re.search(r"dicc?ionario|dirccionario|direccion_datos", plain):
        return "diccionario"
    if re.search(r"me[td]a[ _-]?datos", plain):
        return "metadatos"
    return "datos" if "conjunto" in plain else "documento"


def _tema(title: str, everything: str) -> str | None:
    letter = re.match(r"literal ([a-z]\d?)\)", title)
    if letter:
        return next((t for t, (_, code, _, _) in _TEMAS.items() if code == letter[1]), None)
    return next((t for t, (_, _, words, _) in _TEMAS.items() if re.search(words, everything)), None)


def _item(
    tema: str, tipo: str, anio: int, mes: int | None, url: str, archivo: str, formato: str
) -> dict[str, Any]:
    periodo = f"{anio}-{mes:02d}" if mes else str(anio)
    return {
        "titulo": f"EPMMOP {tema} {periodo}: {archivo}",
        "url": url,
        "formato": formato,
        "tipo": tipo,
        "categoria": tema,
        "anio": anio,
        "mes": mes,
        "periodo": periodo,
    }


def parse_table(page: str, anio: int, mes: int | None = None) -> list[dict[str, Any]]:
    """Rows of a yearly page, or of a monthly one when `mes` is given."""
    out = []
    for group, formato, search, body in _ROW_RE.findall(page):
        link = _ROW_LINK_RE.search(body)
        if link is None:  # a row without its file
            continue
        title = strip_accents(_plain(link[2]))
        everything = strip_accents(f"{title} {html.unescape(search)}")
        tema = _tema(title, everything)
        if tema is None:
            continue
        month = mes or SPANISH_MONTHS_FULL.get(strip_accents(_plain(group)))
        out.append(
            _item(
                tema,
                _tipo(everything),
                anio,
                month,
                html.unescape(link[1]),
                _plain(link[2]),
                formato,
            )
        )
    return out


def parse_library(payload: dict[str, Any], tema: str, anio: int, mes: int) -> list[dict[str, Any]]:
    return [
        _item(
            tema,
            _tipo(strip_accents(f["title"])),
            anio,
            mes,
            f["url"],
            f["title"],
            str(f.get("type") or "").upper(),
        )
        for f in payload.get("files") or []
    ]


async def _page(url: str) -> str:
    try:
        raw, truncated = await download_bytes(url)
    except (httpx.ConnectError, httpx.ConnectTimeout) as exc:
        raise httpx.ConnectError(
            f"No se pudo conectar a {httpx.URL(url).host} ({type(exc).__name__}). "
            f"{unreachable_hint(url)}"
        ) from exc
    if truncated:
        raise ValueError(f"La página {url} superó el límite de descarga.")
    return raw.decode("utf-8", errors="replace")


def _unrecognised(path: str) -> ValueError:
    """A 200 page without its file list is a failure, not "no files"."""
    return ValueError(
        f"La página {_SITE}/{path}/ no trae la lista de archivos (mantenimiento o cambio de "
        "diseño). Reintenta más tarde."
    )


async def _fetch_table(anio: int, mes: int | None) -> list[dict[str, Any]]:
    path = f"lotaip-{_MES_NOMBRE[mes]}-{anio}" if mes else f"transparencia-{anio}"
    page = await _page(f"{_SITE}/{path}/")
    if not _ROW_RE.search(page):
        raise _unrecognised(path)
    return parse_table(page, anio, mes)


async def _fetch_library(tema: str, anio: int, mes: int) -> list[dict[str, Any]]:
    path = f"{_TEMAS[tema][0]}-{_MES_NOMBRE[mes]}-{anio}"
    blocks = _LIBRARY_RE.findall(await _page(f"{_SITE}/{path}/"))
    if not blocks:
        raise _unrecognised(path)
    out = []
    for embedded in blocks:
        request = json.loads(html.unescape(embedded))["request"]
        request["pagination"] = {"current": 1, "limit": 100}
        raw, _ = await post_json_bytes(_LIBRARY_URL, request)
        out.extend(parse_library(json.loads(raw), tema, anio, mes))
    return out


async def _cached(key: tuple[Any, ...], fetch: Any) -> list[Any]:
    cached = _cache.get(key)
    if cached is not None:
        return cached
    try:
        items = await fetch()
    except Exception as exc:
        stale = _cache.serve_stale(key, exc)
        if stale is None:
            raise
        return stale
    if items:
        _cache.set(key, items)
    return items


async def _published_months(anio: int) -> list[int]:
    """Months of a 2025+ year that the site already links."""

    async def fetch() -> list[int]:
        page = await _page(f"{_SITE}/transparencia-{anio}/")
        found = {
            SPANISH_MONTHS_FULL[name]
            for name, year in _MONTH_PAGE_RE.findall(page)
            # July 2025 is linked as "/lotaip-julio/", without its year.
            if year in ("", str(anio)) and name in SPANISH_MONTHS_FULL
        }
        # Only the running year can have a page with no month linked yet, and
        # that page still names the section.
        if not found and (anio < _today().year or "transparencia" not in page.lower()):
            raise _unrecognised(f"transparencia-{anio}")
        return sorted(found)

    try:
        return await _cached(("meses", anio), fetch)
    except httpx.HTTPStatusError as exc:
        if exc.response.status_code == 404:  # no page for the year yet
            return []
        raise


def _parse_query(query: str) -> tuple[list[int], list[int], list[str], list[str], list[str]]:
    """Years, months, topics, file kinds and the words left over."""
    years: list[int] = []
    months: list[int] = []
    temas: list[str] = []
    tipos: list[str] = []
    rest: list[str] = []
    for word in re.findall(r"[a-z0-9]+", strip_accents(query)):
        tema = next((t for t, spec in _TEMAS.items() if re.fullmatch(spec[3], word)), None)
        if re.fullmatch(r"20\d\d", word):
            years.append(int(word))
        elif word in SPANISH_MONTHS_FULL:
            months.append(SPANISH_MONTHS_FULL[word])
        elif tema:
            temas.append(tema)
        elif word in _TIPOS:
            tipos.append(word)
        elif word not in {"de", "del", "la", "las", "los", "el", "y", "epmmop"}:
            rest.append(word)
    return years, months, temas, tipos, rest


async def search_archivos(query: str = "") -> dict[str, Any]:
    """Transparency files by topic, year and month named in `query`."""
    years, months, temas, tipos, rest = _parse_query(query)
    temas = temas or list(_TEMAS)
    sin_anio = not years
    if sin_anio:
        this_year = _today().year
        # In January the current year has no month published yet.
        years = [this_year if await _published_months(this_year) else this_year - 1]

    tables: list[tuple[int, int | None]] = []
    library: list[tuple[int, int, str]] = []
    for year in sorted(set(years), reverse=True):
        if year < _FIRST_YEAR:
            continue
        if year < _LIBRARY_FROM[0]:
            tables.append((year, None))
            continue
        for month in reversed(await _published_months(year)):
            if months and month not in months:
                continue
            if (year, month) < _LIBRARY_FROM:
                tables.append((year, month))
            else:
                library.extend((year, month, tema) for tema in _TEMAS if tema in temas)
    omitted = library[_MAX_LIBRARY_PAGES:]
    library = library[:_MAX_LIBRARY_PAGES]

    gate = asyncio.Semaphore(_CONCURRENCY)

    async def table(year: int, month: int | None) -> list[dict[str, Any]]:
        async with gate:
            return await _cached(("tabla", year, month), lambda: _fetch_table(year, month))

    async def topic(year: int, month: int, tema: str) -> list[dict[str, Any]]:
        async with gate:
            return await _cached(
                ("tema", year, month, tema), lambda: _fetch_library(tema, year, month)
            )

    results = await asyncio.gather(
        *(topic(*args) for args in library),
        *(table(*args) for args in tables),
        return_exceptions=True,
    )
    failures = [r for r in results if isinstance(r, BaseException)]
    if failures and len(failures) == len(results):
        raise failures[0]

    archivos = [
        a
        for r in results
        if not isinstance(r, BaseException)
        for a in r
        if a["categoria"] in temas
        and (not months or a["mes"] in months)
        and (not tipos or a["tipo"] in tipos)
        and all(w in strip_accents(a["titulo"]) for w in rest)
    ]
    # Newest month first; within a topic the data before its dictionary.
    archivos.sort(key=lambda a: (list(_TEMAS).index(a["categoria"]), _TIPOS.index(a["tipo"])))
    archivos.sort(key=lambda a: (a["anio"], a["mes"] or 0), reverse=True)

    nota = (
        "Archivos mensuales de transparencia (LOTAIP) de la EPMMOP desde 2011: presupuesto y su "
        "ejecución, contratación, metas, planes, convenios, auditorías y crédito. CSV con "
        "diccionario desde septiembre de 2023, PDF antes. Nombra en `query` el tema y el año "
        "('presupuesto 2026', 'contratacion noviembre 2026 datos'). Los CSV usan `;` y latin-1, "
        "y el formato de las cifras cambia según el mes (13.417.694,13; 6,735,455.39; 6768556.06): "
        "revisa el separador decimal antes de sumar. La ejecución presupuestaria es acumulada del "
        "año: no sumes meses. No se listan los archivos de personal ni las solicitudes ciudadanas. El "
        "sitio no responde desde algunas redes fuera de Ecuador."
    )
    if sin_anio:
        nota += f" Sin año en `query` se busca solo en {years[0]}."
    if omitted:
        year, month, _ = library[-1]
        nota += (
            f" Se leyeron las {len(library)} páginas más recientes (hasta {year}-{month:02d}) y "
            f"quedaron {len(omitted)} sin leer: nombra el tema o el mes para verlas."
        )
    if failures:
        nota += (
            f" {len(failures)} página(s) del sitio no respondieron o no se pudieron leer: la "
            "lista está incompleta."
        )
    return {
        "source": "EPMMOP, Empresa Pública Metropolitana de Movilidad y Obras Públicas (Quito)",
        "url_fuente": f"{_SITE}/",
        "nota": nota,
        "archivos": archivos,
    }
