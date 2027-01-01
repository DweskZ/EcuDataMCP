"""Client for the World Bank's World Development Indicators (WDI), served by
the public v2 API (api.worldbank.org), no key. Verified live 2026-10-01
(docs/RESEARCH.md § Trigésimo quinta pasada).

NOT Ecuador-only: WDI covers ~200 economies and 1,400+ indicators; every
data pull here defaults to Ecuador (`pais="ECU"`) because that is this
project's scope. Three endpoints:

- `/v2/indicator?source=2` — the WDI indicator catalog (~1.4 MB, cached).
- `/v2/country/{iso3}/indicator/{id}` — one series for one country, one row
  per year, newest first; `date=YYYY:YYYY` restricts the range.
- `/v2/sources` — the 71 databases the Bank serves through the same two
  routes (checked 2026-11-29). `base` selects one: the catalog takes
  `source=<id>` and a series takes it too. Worldwide Governance Indicators
  (3) answered for Ecuador; International Debt Statistics (6) lists its
  catalog but answers "indicator not found" to a series on this route (it
  has a counterpart-area dimension), so read those from WDI (source 2) or
  the Bank's own site.
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urlencode

import httpx

from helpers.cache import TtlCache
from helpers.csv_reader import download_bytes
from helpers.http_client import retry
from helpers.logging import MAIN_LOGGER_NAME
from helpers.text_utils import strip_accents as _strip

logger = logging.getLogger(MAIN_LOGGER_NAME)

_BASE = "https://api.worldbank.org/v2"
_SOURCE_WDI = 2
_WDI_NAME = "World Development Indicators"
_FIRST_YEAR = 1960  # WDI series start in 1960 at the earliest
_MAX_PAGES = 10  # 10,000 observations: far beyond any one series for one country

# The catalog changes a few times a year; the series refresh with each WDI
# release, so a day is enough for data.
_catalog_cache = TtlCache(ttl_seconds=43200.0, max_entries=8)  # one catalog per database
_bases_cache = TtlCache(ttl_seconds=43200.0, max_entries=1)
_data_cache = TtlCache(ttl_seconds=3600.0, max_entries=256)
_catalog_lock = asyncio.Lock()

_INDICATOR_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{1,63}$")
_COUNTRY_ID = re.compile(r"^[A-Za-z]{2,3}$")
_LISTA_ISO = re.compile(r"[A-Za-z]{2,3}(\s*[,;]\s*[A-Za-z]{2,3})+")

# The 20 Latin American republics; pais="LATAM" adds the Bank's own regional
# aggregate (LCN, Latin America & Caribbean).
LATAM_ISO3 = [
    "ARG",
    "BOL",
    "BRA",
    "CHL",
    "COL",
    "CRI",
    "CUB",
    "DOM",
    "ECU",
    "SLV",
    "GTM",
    "HTI",
    "HND",
    "MEX",
    "NIC",
    "PAN",
    "PRY",
    "PER",
    "URY",
    "VEN",
]

# Main indicators for a country comparison, checked live 2027-01-01.
PRINCIPALES = {
    "NY.GDP.PCAP.PP.KD": "PIB per cápita, PPA (int$ constantes de 2021)",
    "NY.GDP.PCAP.CD": "PIB per cápita (US$ corrientes)",
    "NY.GDP.MKTP.KD.ZG": "Crecimiento del PIB (% anual)",
    "FP.CPI.TOTL.ZG": "Inflación, precios al consumidor (% anual)",
    "SL.UEM.TOTL.ZS": "Desempleo (% de la fuerza laboral, modelado OIT)",
    "SI.POV.DDAY": "Pobreza a 3,00 US$/día PPA 2021 (% de la población)",
    "SI.POV.UMIC": "Pobreza a 8,30 US$/día PPA 2021 (% de la población)",
    "SI.POV.GINI": "Índice de Gini (sin agregado regional)",
    "DT.DOD.DECT.GN.ZS": "Deuda externa (% del INB; sin agregado regional)",
    "BN.CAB.XOKA.GD.ZS": "Cuenta corriente (% del PIB; sin agregado regional)",
    "BX.KLT.DINV.WD.GD.ZS": "Inversión extranjera directa neta (% del PIB)",
    "SP.DYN.LE00.IN": "Esperanza de vida al nacer (años)",
    "SE.XPD.TOTL.GD.ZS": "Gasto público en educación (% del PIB)",
    "GC.DOD.TOTL.GD.ZS": "Deuda del gobierno central (% del PIB; sin datos de Ecuador)",
    "SI.POV.NAHC": (
        "Pobreza según la línea de cada país (% de la población; sin agregado regional; "
        "líneas no comparables entre países)"
    ),
}


async def _fetch_json(path: str, **params: Any) -> Any:
    query = urlencode({k: v for k, v in params.items() if v is not None})
    url = f"{_BASE}{path}?{query}"
    logger.info("WDI GET %s", url)
    # The streaming downloader has a 30 s inactivity timeout. Bound each
    # complete attempt as well, so two attempts fit within the MCP timeout.

    async def bounded_download() -> tuple[bytes, bool]:
        async with asyncio.timeout(35):
            return await download_bytes(url)

    content, truncated = await retry(
        bounded_download,
        attempts=2,
        retry_on=(
            TimeoutError,
            httpx.TimeoutException,
            httpx.NetworkError,
            httpx.RemoteProtocolError,
            httpx.HTTPStatusError,
        ),
        retry_if=lambda exc: (
            not isinstance(exc, httpx.HTTPStatusError)
            or exc.response.status_code in {502, 503, 504}
        ),
        backoff=lambda attempt: 0.5,
        label="WDI",
    )
    if truncated:
        raise ValueError(f"La respuesta de {url} superó el límite de descarga.")
    return json.loads(content)


def _check_api_error(payload: Any) -> list[Any]:
    """The API reports errors as a one-element list holding a `message` list
    (HTTP 200), so a bad indicator or country id must be detected here."""
    if not isinstance(payload, list) or not payload:
        raise ValueError("Respuesta inesperada de la API del Banco Mundial.")
    head = payload[0]
    if isinstance(head, dict) and head.get("message"):
        msg = head["message"][0]
        raise ValueError(f"{msg.get('key')}: {msg.get('value')}")
    return payload


async def _fetch_bases() -> list[dict[str, Any]]:
    cached = _bases_cache.get("bases")
    if cached is not None:
        return cached
    payload = _check_api_error(await _fetch_json("/sources", format="json", per_page=200))
    bases = [
        {
            "base": int(s["id"]),
            "codigo": s.get("code") or "",
            # Some names carry a leading space (" International Debt Statistics: DSSI").
            "nombre": (s.get("name") or "").strip(),
            "ultima_actualizacion": s.get("lastupdated") or None,
        }
        for s in payload[1] or []
    ]
    if bases:
        _bases_cache.set("bases", bases)
    return bases


async def list_bases(query: str = "", limit: int = 100) -> dict[str, Any]:
    """The World Bank databases `base` can select, filtered by code or name."""
    bases = await _fetch_bases()
    q = _strip(query)
    matched = [b for b in bases if not q or q in _strip(b["nombre"]) or q in _strip(b["codigo"])]
    return {
        "total": len(matched),
        "total_bases": len(bases),
        "bases": matched[: max(1, min(limit, 200))],
        "source": "Bases de datos del Banco Mundial",
        "url_fuente": "https://api.worldbank.org/v2/sources?format=json",
    }


async def _resolve_base(base: str) -> tuple[int, str]:
    """(id, name) of a database given its id or code; empty means WDI."""
    text = str(base or "").strip()
    if not text or text == str(_SOURCE_WDI):
        return _SOURCE_WDI, _WDI_NAME
    bases = await _fetch_bases()
    q = _strip(text)
    for b in bases:
        if q == str(b["base"]) or q == _strip(b["codigo"]):
            return b["base"], b["nombre"]
    raise ValueError(f"Base de datos desconocida: {base!r}; usa base='lista' para verlas.")


async def _fetch_catalog(source_id: int = _SOURCE_WDI) -> list[dict[str, Any]]:
    cached = _catalog_cache.get(source_id)
    if cached is not None:
        return cached
    async with _catalog_lock:
        cached = _catalog_cache.get(source_id)
        if cached is not None:
            return cached
        params: dict[str, Any] = {"source": source_id, "format": "json", "per_page": 5000}
        payload = _check_api_error(await _fetch_json("/indicator", **params))
        rows = list(payload[1] or [])
        # The biggest databases do not fit one page of 5,000.
        pages = int(payload[0].get("pages") or 1)
        if pages > _MAX_PAGES:
            raise ValueError(f"El catálogo de la base {source_id} tiene {pages} páginas.")
        for page in range(2, pages + 1):
            extra = _check_api_error(await _fetch_json("/indicator", **params, page=page))
            rows.extend(extra[1] or [])
        catalog = [
            {
                # The API sends null as well as "" for missing text fields.
                "indicador": i["id"],
                "nombre": i.get("name") or "",
                "descripcion": i.get("sourceNote") or "",
                "organizacion": i.get("sourceOrganization") or "",
            }
            for i in rows
        ]
        if catalog:
            _catalog_cache.set(source_id, catalog)
        return catalog


async def search_indicadores(query: str = "", limit: int = 30, base: str = "") -> dict[str, Any]:
    """Search one World Bank database's catalog (WDI unless `base` says
    otherwise) by indicator id, name or description."""
    source_id, base_name = await _resolve_base(base)
    catalog = await _fetch_catalog(source_id)
    q = _strip(query)
    matched = [
        i
        for i in catalog
        if not q
        or q in _strip(i["indicador"])
        or q in _strip(i["nombre"])
        or q in _strip(i["descripcion"])
    ]
    return {
        "total": len(matched),
        "total_catalogo": len(catalog),
        "indicadores": matched[: max(1, min(limit, 200))],
        "base": source_id,
        "source": f"{base_name} — Banco Mundial",
        "url_fuente": "https://databank.worldbank.org/source/world-development-indicators"
        if source_id == _SOURCE_WDI
        else f"{_BASE}/indicator?source={source_id}&format=json",
    }


async def get_indicador(
    indicador: str,
    pais: str = "ECU",
    desde: int | None = None,
    hasta: int | None = None,
    base: str = "",
) -> dict[str, Any]:
    """One series from WDI, or from the database `base` names, optionally a
    year range; a single bound runs from 1960 or up to the current year.

    `pais` is one ISO3/ISO2 code, several ("ECU,COL,PER") or "LATAM". A
    comparison keeps each country's latest value unless a range is given."""
    if not _INDICATOR_ID.match(indicador):
        raise ValueError(f"Código de indicador inválido: {indicador!r}")
    # "ALL" fits the pattern too, and the API takes it as every country; this reads one.
    pais = pais.strip()
    codigos: list[str] = []
    if pais.upper() == "LATAM":
        codigos = [*LATAM_ISO3, "LCN"]
    elif _LISTA_ISO.fullmatch(pais):
        codigos = [c.upper() for c in re.split(r"[\s,;]+", pais)]
    if codigos:
        pais = ";".join(codigos)
    if not codigos and (not _COUNTRY_ID.match(pais) or pais.upper() == "ALL"):
        raise ValueError(f"Código de país inválido: {pais!r} (usa ISO3, p. ej. ECU)")
    if "ALL" in codigos:
        raise ValueError("Código de país inválido: 'ALL'")
    ultimo_por_pais = bool(codigos) and desde is None and hasta is None
    # The API only takes a closed `date=YYYY:YYYY` range, so close an open one.
    if desde is not None and hasta is None:
        hasta = datetime.now(UTC).year
    elif hasta is not None and desde is None:
        desde = _FIRST_YEAR
    if desde is not None and hasta is not None and desde > hasta:
        raise ValueError("`desde` no puede ser mayor que `hasta`.")

    source_id, base_name = await _resolve_base(base)
    params: dict[str, Any] = {"format": "json", "per_page": 1000}
    if desde is not None:
        params["date"] = f"{desde}:{hasta}"
    # WDI is the default route; another database must be named, because an id
    # can exist in more than one.
    if source_id != _SOURCE_WDI:
        params["source"] = source_id
    cache_key = f"{pais.upper()}:{indicador}:{params.get('date')}:{source_id}"
    cached = _data_cache.get(cache_key)
    if cached is not None:
        return cached

    path = f"/country/{pais.upper()}/indicator/{indicador}"
    payload = _check_api_error(await _fetch_json(path, **params))
    meta, rows = payload[0], list(payload[1] or [])
    # A yearly series fits in one page of 1000, but a sub-annual one may
    # not; read the remaining pages rather than returning a silent prefix.
    pages = int(meta.get("pages") or 1)
    if pages > _MAX_PAGES:
        raise ValueError(
            f"La serie {indicador} para {pais.upper()} tiene {meta.get('total')} "
            f"observaciones en {pages} páginas; acota el rango con desde/hasta."
        )
    for page in range(2, pages + 1):
        extra = _check_api_error(await _fetch_json(path, **params, page=page))
        rows.extend(extra[1] or [])
    # Almost every WDI series is yearly; a quarterly/monthly one ("2020Q1")
    # keeps its period label instead of failing the int() conversion.
    serie = [
        {
            **({"pais": r["country"]["value"]} if codigos else {}),
            "anio": int(r["date"]) if str(r["date"]).isdigit() else r["date"],
            "valor": r["value"],
        }
        for r in rows
        if r.get("value") is not None
    ]
    serie.sort(key=lambda r: (r.get("pais", ""), str(r["anio"])))
    # Population estimates and projections (base 40) runs to 2050.
    this_year = datetime.now(UTC).year
    for r in serie:
        year = str(r["anio"])[:4]
        if year.isdigit() and int(year) > this_year:
            r["proyeccion"] = True
    if ultimo_por_pais:
        # Sorted by year within each country, so the last row of each wins. A
        # projection never replaces an observed year.
        latest: dict[str, dict[str, Any]] = {}
        for r in serie:
            if not r.get("proyeccion") or r["pais"] not in latest:
                latest[r["pais"]] = r
        serie = list(latest.values())
    if source_id == _SOURCE_WDI:
        url_fuente = f"https://data.worldbank.org/indicator/{indicador}?locations={pais.upper()}"
    else:
        url_fuente = (
            f"{_BASE}/country/{pais.upper()}/indicator/{indicador}?source={source_id}&format=json"
        )
    result = {
        "indicador": indicador,
        "nombre": rows[0]["indicator"]["value"] if rows else None,
        "pais": rows[0]["country"]["value"] if rows else pais.upper(),
        "base": source_id,
        "total_registros": len(serie),
        "anios_sin_dato": sum(1 for r in rows if r.get("value") is None),
        "serie": serie,
        "ultima_actualizacion": meta.get("lastupdated"),
        "source": f"{base_name} — Banco Mundial",
        "url_fuente": url_fuente,
    }
    if codigos:
        con_dato = {r["countryiso3code"] for r in rows if r.get("value") is not None}
        result["pais"] = "comparación"
        result["sin_dato"] = [c for c in codigos if c not in con_dato]
        del result["anios_sin_dato"]
    if "projection" in base_name.lower():
        result["aviso_proyecciones"] = (
            "Esta base mezcla estimaciones y proyecciones: los años recientes también "
            "pueden ser proyectados."
        )
    if serie:
        _data_cache.set(cache_key, result)
    return result
