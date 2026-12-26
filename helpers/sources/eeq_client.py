"""Empresa Eléctrica Quito (EEQ): accountability reports and monthly transparency files.

www.eeq.com.ec (Liferay) puts both catalogs in tabbed pages, read live
2026-12-26 from a connection in Ecuador:

- `/es/rendicion-de-cuentas`: one tab per year, 2013-2025, with the management
  report, the form sent to the CPCCS and the slides. The rest of each tab is
  paperwork (memos, team, work plan, guest list) and is left out. The page
  repeats 2013-2022 in a second, older group of tabs.
- `/es/transparencia-<year>`: one tab per month with the LOTAIP files, one per
  letter. Only 2015-2023 are listed. 2012-2014 have no month tabs; the 2024 tabs
  mostly link the 2023 files again, or nothing; 2025 and 2026 link the Defensoría del
  Pueblo's portal. Only the letters about money, contracts and plans are kept.

`/es/eeq-en-cifras` has its figures in the HTML, dated December 2022, and no files.
"""

from __future__ import annotations

import asyncio
import html
import re
from collections.abc import Iterator
from typing import Any
from urllib.parse import unquote

from helpers.cache import TtlCache
from helpers.download import download_bytes
from helpers.text_match import matches_all_words
from helpers.text_utils import SPANISH_MONTHS_FULL, month_number, strip_accents
from helpers.tool_errors import unrecognised_page

_SITE = "https://www.eeq.com.ec"
_REPORTS_URL = f"{_SITE}/es/rendicion-de-cuentas"
_MONTHLY_YEARS = range(2015, 2024)

_MONTH_NAME = {n: name for name, n in SPANISH_MONTHS_FULL.items() if name != "setiembre"}

_SCRIPT_RE = re.compile(r"<(script|style)\b.*?</\1>", re.DOTALL)
_TAB_RE = re.compile(r'<button[^>]*\bid="tab(\d+-\w+)"[^>]*>(.*?)</button>', re.DOTALL)
_TOKEN_RE = re.compile(
    r'id="tabPanel(\d+-\w+)"|<a\b[^>]*href="([^"]*)"[^>]*>(.*?)</a>|>([^<>]*\w[^<>]*)<', re.DOTALL
)
# Metas, presupuesto, auditorías, contratación, planes and crédito.
_LETTER_RE = re.compile(r"(?:A4|G|H|I|K|L)\s*[-–]\s*([^(]+)")

_PAPERWORK_RE = re.compile(
    r"-me\b|conformacion|equipo|diseno|propuesta|socializacion|evaluacion|memorando|logistica"
    r"|delibera|streaming|clic aqui"
)
_FORM_RE = re.compile(r"formulario|cpccs|matriz|informacion registrada")

_cache = TtlCache(ttl_seconds=21600.0, max_entries=20, persist="eeq")


def _plain(fragment: str) -> str:
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", fragment)).split())


def _links(page: str) -> Iterator[tuple[str, str, str, str]]:
    """(tab label, document path, link text, text just before) of each document.

    Year tabs hold inner "FASE n" tabs; those do not change the current label.
    """
    page = _SCRIPT_RE.sub("", page)
    labels = {tab: _plain(label) for tab, label in _TAB_RE.findall(page)}
    current = before = ""
    for panel, href, link, text in _TOKEN_RE.findall(page):
        if panel:
            label = labels.get(panel, "")
            current = current if label.upper().startswith("FASE") else label
        elif text:
            before = _plain(text)
        elif current and "documents/" in href:
            # Some links lack the leading slash and would resolve under /es/.
            path = "/documents/" + html.unescape(href).split("documents/", 1)[1]
            yield current, path, _plain(link), before


def _file_name(path: str) -> str:
    """`/documents/d/<site>/<slug>` or `/documents/<id>/<id>/<name>.pdf/<uuid>`."""
    return unquote(path.split("?")[0].split("/")[4]).replace("+", " ")


def _item(titulo: str, path: str, categoria: str, anio: int, **extra: Any) -> dict[str, Any]:
    extension = re.search(r"\.(\w{3,4})$", _file_name(path))
    return {
        "titulo": titulo,
        "url": _SITE + path,
        "formato": extension[1].upper() if extension else "DESCONOCIDO",
        "categoria": categoria,
        "anio": anio,
        **extra,
    }


def parse_reports(page: str) -> list[dict[str, Any]]:
    found: dict[str, dict[str, Any]] = {}
    for label, path, link, before in _links(page):
        name = _file_name(path)
        own = strip_accents(f"{name} {link}")
        if not re.fullmatch(r"20\d\d", label) or path in found or _PAPERWORK_RE.search(own):
            continue
        if _FORM_RE.search(f"{own} {strip_accents(before)}"):
            tipo = "formulario"
        else:
            tipo = "presentacion" if "presentacion" in own else "informe"
        titulo = f"EEQ rendición de cuentas {label}, {tipo}: {name}"
        found[path] = _item(titulo, path, "rendicion_de_cuentas", int(label), tipo=tipo)
    return sorted(found.values(), key=lambda a: a["anio"], reverse=True)


def parse_monthly(page: str, anio: int) -> list[dict[str, Any]]:
    out = []
    for label, path, link, _ in _links(page):
        mes, topic = month_number(label), _LETTER_RE.match(link)
        if mes and topic:
            titulo = f"EEQ {_MONTH_NAME[mes]} {anio}: {topic[1].strip().capitalize()}"
            periodo = f"{anio}-{mes:02d}"
            out.append(_item(titulo, path, "transparencia_mensual", anio, mes=mes, periodo=periodo))
    return sorted(out, key=lambda a: a["mes"], reverse=True)


async def _catalog(url: str, anio: int | None = None) -> list[dict[str, Any]]:
    """The accountability page, or a year's transparency page when `anio` is given."""
    cached = _cache.get(url)
    if cached is not None:
        return cached
    try:
        raw, truncated = await download_bytes(url)
        page = raw.decode("utf-8", errors="replace")
        items = parse_monthly(page, anio) if anio else parse_reports(page)
        if truncated or not items:
            raise unrecognised_page(f"La página {url} no trae la lista de archivos completa")
    except Exception as exc:
        stale = _cache.serve_stale(url, exc)
        if stale is None:
            raise
        return stale
    _cache.set(url, items)
    return items


async def search_archivos(query: str = "") -> dict[str, Any]:
    """Accountability reports, plus the monthly files of the years in `query`."""
    named = {int(y) for y in re.findall(r"\b20\d\d\b", query)}
    years = sorted(named & set(_MONTHLY_YEARS), reverse=True) if named else [_MONTHLY_YEARS[-1]]
    pages = {_REPORTS_URL: None, **{f"{_SITE}/es/transparencia-{y}": y for y in years}}
    results = await asyncio.gather(
        *(_catalog(url, year) for url, year in pages.items()), return_exceptions=True
    )
    failed = {u: r for u, r in zip(pages, results, strict=True) if isinstance(r, BaseException)}
    if len(failed) == len(pages):
        raise next(iter(failed.values()))

    nota = (
        "Rendición de cuentas 2013-2025 (`tipo`: informe, formulario del CPCCS o presentacion) y "
        "archivos mensuales de transparencia 2015-2023: presupuesto, contratación, metas, planes, "
        "auditorías y crédito. El mes es el de la pestaña del sitio; el corte de las cifras puede "
        "ser el mes anterior: léelo en el archivo. La ejecución presupuestaria es acumulada del "
        "año: no sumes meses. DESCONOCIDO: el enlace no lleva extensión; casi siempre es PDF, y "
        "alguno pesa cientos de MB. Las pestañas mensuales de 2024 repiten en su mayoría archivos "
        "de 2023 y no se listan; para 2025 y 2026 el sitio remite a "
        "https://transparencia.dpe.gob.ec/entidades/1306."
    )
    if not named:
        nota += f" Sin año en `query`, de los mensuales solo se busca en {years[0]}."
    return {
        "source": "Empresa Eléctrica Quito (EEQ)",
        "url_fuente": _REPORTS_URL,
        "nota": nota,
        "archivos": [
            a
            for r in results
            if not isinstance(r, BaseException)
            for a in r
            if matches_all_words(query, a["titulo"], a["categoria"])
        ],
        "paginas_fallidas": list(failed),
    }
