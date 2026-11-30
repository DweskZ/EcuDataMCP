"""Client for the UNESCO Institute for Statistics data API
(`api.uis.unesco.org/api/public`), no key. Checked live 2026-11-29
(docs/RESEARCH.md § Quincuagésima segunda pasada).

NOT Ecuador-only: every country; pulls default to Ecuador.

- `GET /definitions/indicators` is the catalog: 5,302 indicators in four
  themes (EDUCATION, SCIENCE_TECHNOLOGY_INNOVATION, CULTURE,
  DEMOGRAPHIC_SOCIOECONOMIC), each with its code, name and years covered
  (~2 MB, cached and searched locally like the WDI catalog).
- `GET /data/indicators?indicator=CR.1&geoUnit=ECU&start=&end=` returns one
  record per year (`value`, plus `magnitude` and `qualifier` flags, usually
  null; values are single-precision floats, trimmed to six significant
  digits). An unknown indicator is still a 200, with empty `records` and a
  message in `hints`. `indicatorMetadata=true` adds the indicator's name.
"""

from __future__ import annotations

import asyncio
import re
from typing import Any

from helpers.cache import TtlCache
from helpers.intl_http import get_json
from helpers.text_utils import strip_accents as _strip

_BASE = "https://api.uis.unesco.org/api/public"

_catalog_cache = TtlCache(ttl_seconds=43200.0, max_entries=1)
_data_cache = TtlCache(ttl_seconds=3600.0, max_entries=256)
_catalog_lock = asyncio.Lock()

_INDICATOR = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,79}$")
_COUNTRY = re.compile(r"^[A-Za-z]{3}$")


def _value(raw: Any) -> Any:
    """The API stores single-precision floats (98.19999694824219 for 98.2);
    six significant digits is what that precision holds."""
    if isinstance(raw, float):
        return float(f"{raw:.6g}")
    return raw


async def _fetch_catalog() -> list[dict[str, Any]]:
    cached = _catalog_cache.get("uis")
    if cached is not None:
        return cached
    async with _catalog_lock:
        cached = _catalog_cache.get("uis")
        if cached is not None:
            return cached
        payload = await get_json(f"{_BASE}/definitions/indicators", fuente="UIS")
        catalog = []
        for i in payload if isinstance(payload, list) else []:
            if not i.get("indicatorCode"):
                continue
            timeline = (i.get("dataAvailability") or {}).get("timeLine") or {}
            catalog.append(
                {
                    "indicador": str(i["indicatorCode"]),
                    "nombre": i.get("name") or "",
                    "tema": i.get("theme") or "",
                    "desde": timeline.get("min"),
                    "hasta": timeline.get("max"),
                }
            )
        if catalog:
            _catalog_cache.set("uis", catalog)
        return catalog


async def search_indicadores(query: str = "", limit: int = 30) -> dict[str, Any]:
    """Search the UIS catalog by indicator code, name or theme."""
    catalog = await _fetch_catalog()
    q = _strip(query)
    matched = [
        i
        for i in catalog
        if not q or q in _strip(i["indicador"]) or q in _strip(f"{i['nombre']} {i['tema']}")
    ]
    return {
        "total": len(matched),
        "total_catalogo": len(catalog),
        "indicadores": matched[: max(1, min(limit, 200))],
        "source": "Instituto de Estadística de la UNESCO (UIS)",
        "url_fuente": "https://databrowser.uis.unesco.org/",
    }


async def get_indicador(
    indicador: str, pais: str = "ECU", desde: int | None = None, hasta: int | None = None
) -> dict[str, Any]:
    """One UIS indicator for one country (ISO3), optionally a year range."""
    indicador = indicador.strip()
    if not _INDICATOR.match(indicador):
        raise ValueError(f"Código de indicador inválido: {indicador!r}")
    if not _COUNTRY.match(pais):
        raise ValueError(f"Código de país inválido: {pais!r} (usa ISO3, p. ej. ECU)")
    if desde is not None and hasta is not None and desde > hasta:
        raise ValueError("`desde` no puede ser mayor que `hasta`.")
    params: dict[str, Any] = {
        "indicator": indicador,
        "geoUnit": pais.upper(),
        "indicatorMetadata": "true",
    }
    if desde is not None:
        params["start"] = desde
    if hasta is not None:
        params["end"] = hasta
    cache_key = tuple(sorted(params.items()))
    cached = _data_cache.get(cache_key)
    if cached is not None:
        return cached
    payload = await get_json(f"{_BASE}/data/indicators", fuente="UIS", params=params) or {}
    records = payload.get("records") or []
    if not records:
        hints = "; ".join(h.get("message", "") for h in payload.get("hints") or [] if h)
        raise ValueError(
            f"UIS no tiene datos de {indicador} para {pais.upper()}"
            + (f" ({hints})" if hints else " en ese rango")
            + ". Busca el código con `query`."
        )
    serie = [
        {
            "anio": r.get("year"),
            "valor": _value(r.get("value")),
            "magnitud": r.get("magnitude"),
            "calificador": r.get("qualifier"),
        }
        for r in records
    ]
    serie.sort(key=lambda r: (r["anio"] is None, r["anio"]))
    meta = next(iter(payload.get("indicatorMetadata") or []), {}) or {}
    result = {
        "indicador": indicador,
        "nombre": meta.get("name"),
        "pais": pais.upper(),
        "total_registros": len(serie),
        "serie": serie,
        "ultima_actualizacion": meta.get("lastDataUpdateDescription"),
        "source": "Instituto de Estadística de la UNESCO (UIS)",
        "url_fuente": "https://databrowser.uis.unesco.org/",
    }
    _data_cache.set(cache_key, result)
    return result
