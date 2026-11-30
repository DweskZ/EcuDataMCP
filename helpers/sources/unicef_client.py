"""Client for UNICEF's SDMX data warehouse (`sdmx.data.unicef.org`), no key.
Checked live 2026-11-29 (docs/RESEARCH.md § Quincuagésima segunda pasada).

NOT Ecuador-only: the warehouse covers every country; pulls default to
Ecuador.

- `GET /dataflow/UNICEF?detail=allstubs&format=sdmx-json` lists the 46
  dataflows (~25 KB): child mortality (CME), nutrition, immunisation, WASH,
  education, child protection, child poverty, demography...
- `GET /data/UNICEF,{flow}/{key}?format=sdmx-json` returns SDMX-JSON 1.0
  wrapped in a `data` object. The version can be left out (the server
  takes the latest), and a short key is accepted: `ECU` alone returns every
  indicator of the flow for Ecuador (CME: 78 series, ~20 KB with one
  observation each). REF_AREA was the first dimension in every flow tried
  (CME, GLOBAL_DATAFLOW). A key with no data is a 404 with a JSON error.
"""

from __future__ import annotations

import asyncio
import re
from typing import Any

from helpers import sdmx_json
from helpers.cache import TtlCache
from helpers.intl_http import SourceHTTPError, get_json
from helpers.text_utils import strip_accents as _strip

_BASE = "https://sdmx.data.unicef.org/ws/public/sdmxapi/rest"
_FORMAT = "sdmx-json"
_EXPLORER = "https://data.unicef.org/resources/data_explorer/unicef_f/"

_flows_cache = TtlCache(ttl_seconds=43200.0, max_entries=1)
_data_cache = TtlCache(ttl_seconds=3600.0, max_entries=128)
_flows_lock = asyncio.Lock()

_FLOW_ID = re.compile(r"^[A-Za-z0-9_]{1,80}$")
_KEY = re.compile(r"^[A-Za-z0-9_.+*-]{0,200}$")
_PERIOD = re.compile(r"^\d{4}(-\d{2})?$")
_DEFAULT_LAST_N = 3
_MAX_LAST_N = 100


async def _fetch_flows() -> list[dict[str, str]]:
    cached = _flows_cache.get("flows")
    if cached is not None:
        return cached
    async with _flows_lock:
        cached = _flows_cache.get("flows")
        if cached is not None:
            return cached
        payload = await get_json(
            f"{_BASE}/dataflow/UNICEF",
            fuente="UNICEF",
            params={"detail": "allstubs", "format": _FORMAT},
        )
        flows = [
            {"flujo": f["id"], "nombre": f.get("name") or ""}
            for f in ((payload or {}).get("data") or {}).get("dataflows", [])
            if f.get("id")
        ]
        if flows:
            _flows_cache.set("flows", flows)
        return flows


async def search_flujos(query: str = "", limit: int = 30) -> dict[str, Any]:
    """List UNICEF dataflows whose id or name contains `query`."""
    flows = await _fetch_flows()
    q = _strip(query)
    matched = [f for f in flows if not q or q in _strip(f["flujo"]) or q in _strip(f["nombre"])]
    return {
        "total": len(matched),
        "total_catalogo": len(flows),
        "flujos": matched[: max(1, min(limit, 200))],
        "source": "UNICEF — Data Warehouse (SDMX)",
        "url_fuente": "https://data.unicef.org/dv_index/",
    }


async def get_serie(
    flujo: str,
    clave: str = "",
    pais: str = "ECU",
    desde: str = "",
    hasta: str = "",
    ultimos: int = 0,
) -> dict[str, Any]:
    """Series of one UNICEF dataflow; `clave` empty means every indicator of
    the flow for `pais`."""
    flujo = flujo.strip().upper()
    if not _FLOW_ID.match(flujo):
        raise ValueError(f"Código de flujo inválido: {flujo!r}")
    key = clave.strip() or pais.strip().upper()
    if not key or not _KEY.match(key):
        raise ValueError(f"Clave SDMX inválida: {key!r} (ej. ECU o ECU.CME_MRY0T4)")
    for name, value in (("desde", desde), ("hasta", hasta)):
        if value and not _PERIOD.match(value):
            raise ValueError(f"`{name}` debe ser AAAA o AAAA-MM para UNICEF.")
    params: dict[str, Any] = {"format": _FORMAT}
    if desde:
        params["startPeriod"] = desde
    if hasta:
        params["endPeriod"] = hasta
    if ultimos > 0 or not (desde or hasta):
        params["lastNObservations"] = max(1, min(ultimos or _DEFAULT_LAST_N, _MAX_LAST_N))

    cache_key = (flujo, key, tuple(sorted(params.items())))
    cached = _data_cache.get(cache_key)
    if cached is not None:
        return cached
    try:
        payload = await get_json(
            f"{_BASE}/data/UNICEF,{flujo}/{key}", fuente="UNICEF", params=params
        )
    except SourceHTTPError as e:
        if e.status == 404:
            raise ValueError(
                f"UNICEF no tiene datos para {flujo}/{key} (flujo o clave inexistente, o "
                "sin observaciones en el rango). Busca el flujo con `query`."
            ) from e
        raise
    if payload is None:
        raise ValueError(f"UNICEF no devolvió datos para {flujo}/{key}.")
    result = {
        "flujo": flujo,
        "clave_consulta": key,
        **sdmx_json.parse(payload),
        "source": "UNICEF — Data Warehouse (SDMX)",
        "url_fuente": f"{_EXPLORER}?ag=UNICEF&df={flujo}",
    }
    if result["series"]:
        _data_cache.set(cache_key, result)
    return result
