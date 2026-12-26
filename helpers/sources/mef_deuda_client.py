"""MEF monthly public-debt bulletin (Boletín de Deuda Pública).

The Ministerio de Economía y Finanzas (now inside the Ministerio de Desarrollo
Económico y Productivo; finanzas.gob.ec redirects to economicoproductivo.gob.ec)
still publishes the bulletin every month. What stopped in August 2021 is the
copy in the CKAN portal. The ministry's `/deuda-publica/` page links only files
from 2012-2013, so the useful listing is the WordPress media API, which returns
each file's real URL (checked 2026-11-29).

Two files per month: an XLSX workbook (`tipo` base_datos: balances, disbursements,
amortizations, interest and arrears of external and internal debt, in thousands of
USD; the April 2026 one has an index sheet and 20 tables, ~0.9 MB) and a PPTX deck
(`tipo` presentacion). Sizes are well under the 20 MB spreadsheet cap.

The media API's `search=deuda` misses the three newest workbooks (January,
February and April 2026), named `BOLETIN-<MES>-2026...xlsx` with no mention of
debt, so a second search on "boletin" is merged in and a monthly-named workbook
is accepted too. The April one was opened and is the debt bulletin (balances at
30-04-2026); the other two have the same name pattern and upload date as their
decks. The ministry's other bulletins on that search (`Boletin-PGE-*`, the
council's `Boletin-Nro-*`) are PDFs and are left out, as are the 2019 PDF
presentations: only XLSX and PPTX are listed.
"""

from __future__ import annotations

import json
import re
from typing import Any
from urllib.parse import quote, unquote, urlencode

from helpers.cache import TtlCache
from helpers.csv_reader import download_bytes
from helpers.text_utils import SPANISH_MONTHS_ABBR, strip_accents

_SITE = "https://www.economicoproductivo.gob.ec"
_MEDIA_URL = f"{_SITE}/wp-json/wp/v2/media"
_PAGE_URL = f"{_SITE}/deuda-publica/"
_SEARCHES = ("deuda", "boletin")
_PER_PAGE = 100
_MAX_PAGES = 5

_FORMATS = {".xlsx": ("XLSX", "base_datos"), ".pptx": ("PPTX", "presentacion")}
_MESES = {**SPANISH_MONTHS_ABBR, "set": 9}
_MES_ALTERNATIVES = "|".join(_MESES)
# The month right before the year, so a range such as ENE-DIC-2019 reads as
# December: the bulletin is cumulative within the year.
_PERIOD_RE = re.compile(rf"(?<![a-z])({_MES_ALTERNATIVES})[a-z]*[\s._-]*(20\d\d)")
# BOLETIN-ABRIL-2026_final.xlsx: the 2026 workbooks that do not say "deuda".
_MONTHLY_RE = re.compile(rf"^boletin[\s._-]+({_MES_ALTERNATIVES})[a-z]*[\s._-]*20\d\d")

_cache = TtlCache(ttl_seconds=21600.0, max_entries=1, persist="mef_deuda")


def period_from_name(name: str) -> tuple[int | None, int | None]:
    """(año, mes) the bulletin covers, read from its file name."""
    match = _PERIOD_RE.search(strip_accents(name))
    if not match:
        return None, None
    return int(match.group(2)), _MESES[match.group(1)]


def parse_media(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """XLSX and PPTX debt bulletins from media-API pages, newest period first."""
    out = []
    seen: set[str] = set()
    for item in items:
        url = item.get("source_url") or ""
        name = unquote(url.rsplit("/", 1)[-1])
        extension = "." + name.rsplit(".", 1)[-1].lower() if "." in name else ""
        if extension not in _FORMATS or url in seen:
            continue
        plain = strip_accents(name)
        if "deuda" not in plain and not _MONTHLY_RE.match(plain):
            continue
        seen.add(url)
        anio, mes = period_from_name(name)
        formato, tipo = _FORMATS[extension]
        out.append(
            {
                "titulo": re.sub(r"[-_]+", " ", name.rsplit(".", 1)[0]).strip(" ."),
                # The API can return raw accents in the path; a link must be encoded.
                "url": quote(url, safe=":/%"),
                "formato": formato,
                "tipo": tipo,
                "anio": anio,
                "mes": mes,
                "periodo": f"{anio}-{mes:02d}" if anio and mes else None,
                "fecha": str(item.get("date") or "")[:10] or None,
            }
        )
    # Workbook before deck within a month (sort is stable, `reverse` keeps ties in order).
    out.sort(key=lambda a: a["tipo"])
    out.sort(key=lambda a: (a["periodo"] or "", a["fecha"] or ""), reverse=True)
    return out


async def _fetch_fresh() -> list[dict[str, Any]]:
    cached = _cache.get("archivos")
    if cached is not None:
        return cached
    items: list[dict[str, Any]] = []
    for search in _SEARCHES:
        for page in range(1, _MAX_PAGES + 1):
            query = urlencode(
                {
                    "search": search,
                    "per_page": _PER_PAGE,
                    "page": page,
                    "_fields": "date,source_url",
                }
            )
            raw, truncated = await download_bytes(
                # WordPress answers 400 past the last page; on page 1 it is an
                # API error, not an empty catalog.
                f"{_MEDIA_URL}?{query}",
                raise_for_status=frozenset({400}) if page > 1 else True,
            )
            if truncated:
                raise ValueError(
                    "La API de medios de economicoproductivo.gob.ec superó el límite de descarga."
                )
            batch = json.loads(raw.decode("utf-8", errors="replace"))
            if not isinstance(batch, list):
                if page == 1:
                    raise ValueError(
                        "La API de medios de economicoproductivo.gob.ec no devolvió la lista de "
                        "archivos. Reintenta más tarde."
                    )
                break  # 400 past the last page
            items.extend(batch)
            if len(batch) < _PER_PAGE:
                break
    archivos = parse_media(items)
    if archivos:
        _cache.set("archivos", archivos)
    return archivos


async def _fetch() -> list[dict[str, Any]]:
    """Fresh fetch, or the last good copy when the source fails (see TtlCache.serve_stale)."""
    try:
        return await _fetch_fresh()
    except Exception as exc:
        stale = _cache.serve_stale("archivos", exc)
        if stale is None:
            raise
        return stale


async def search_boletines(query: str = "") -> dict[str, Any]:
    """Debt bulletins (workbook and deck per month), filtered by free text."""
    archivos = await _fetch()
    q = strip_accents(query)
    if q:
        archivos = [
            a
            for a in archivos
            if q in strip_accents(f"{a['titulo']} {a['tipo']} {a['periodo'] or ''}")
        ]
    return {
        "source": "MEF — Boletín mensual de Deuda Pública",
        "url_fuente": _PAGE_URL,
        "nota": (
            "tipo base_datos (XLSX): libro con saldos, desembolsos, amortizaciones, intereses "
            "y atrasos de la deuda pública externa e interna, en miles de USD; léelo hoja por "
            "hoja con read_zip_member(url, member='', sheet=...). tipo presentacion (PPTX): las "
            "láminas del boletín, un formato que los tools de lectura no abren. `periodo` es el "
            "mes que cubre (el último, en un acumulado); `fecha` "
            "es cuando se subió el archivo: si un mes tiene dos del mismo tipo, el de `fecha` "
            "más reciente es la revisión. Solo XLSX y PPTX; los PDF de 2019 no se listan."
        ),
        "archivos": archivos,
    }
