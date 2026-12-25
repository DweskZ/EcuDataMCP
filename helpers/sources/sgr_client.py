"""Client for Secretaría de Gestión de Riesgos (SGR) ArcGIS services."""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import Any

import httpx

from helpers.cache import TtlCache
from helpers.logging import MAIN_LOGGER_NAME
from helpers.text_utils import strip_accents as _strip
from helpers.user_agent import USER_AGENT

logger = logging.getLogger(MAIN_LOGGER_NAME)

_TIMEOUT = 35.0
_COE2_SERVICE = "https://sgrportal.gestionderiesgos.gob.ec/server/rest/services/COE2/MapServer"
_SAT_LAYER = "https://sgrportal.gestionderiesgos.gob.ec/server/rest/services/SAT/MapServer/0"

_events_cache = TtlCache(ttl_seconds=300.0, max_entries=8)


async def _get_json(url: str, params: dict[str, Any] | None = None) -> Any:
    async with httpx.AsyncClient(
        headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
        follow_redirects=True,
        timeout=_TIMEOUT,
    ) as session:
        logger.debug("SGR GET %s params=%s", url, params)
        resp = await session.get(url, params=params)
        resp.raise_for_status()
        data = resp.json()
        # ArcGIS reports query errors as HTTP 200 with an "error" object.
        if isinstance(data, dict) and "error" in data:
            raise RuntimeError(f"SGR (ArcGIS) devolvió un error: {data['error']}")
        return data


def _object_id(item: dict[str, Any]) -> int:
    try:
        return int(item.get("OBJECTID") or 0)
    except (TypeError, ValueError):
        return 0


def _iso_date(value: Any) -> Any:
    """ArcGIS date fields arrive as epoch milliseconds (UTC); text dates pass through."""
    if isinstance(value, int | float) and not isinstance(value, bool):
        return datetime.fromtimestamp(value / 1000, tz=UTC).date().isoformat()
    return value


async def _coe2_layer_url() -> str:
    cached = _events_cache.get("coe2_layer_url")
    if isinstance(cached, str):
        return cached
    meta = await _get_json(_COE2_SERVICE, params={"f": "pjson"})
    layers = meta.get("layers") or []
    if not layers:
        raise RuntimeError("COE2 MapServer no expone layers")
    layer_id = layers[0].get("id", 0)
    url = f"{_COE2_SERVICE}/{layer_id}"
    _events_cache.set("coe2_layer_url", url)
    return url


_MAX_PAGES = 20


async def _all_events(layer_url: str) -> tuple[list[dict[str, Any]], bool]:
    """Every event of the layer, and whether some are missing.

    ArcGIS cuts an answer at the layer's maxRecordCount and says so with
    exceededTransferLimit; the rest is asked for by offset. A server that
    can't page leaves the list flagged as incomplete.
    """
    params = {"where": "1=1", "outFields": "*", "returnGeometry": "false", "f": "json"}
    data = await _get_json(f"{layer_url}/query", params=params)
    features = list(data.get("features") or [])
    seen = {_object_id(f.get("attributes") or {}) for f in features}
    for _ in range(_MAX_PAGES):
        if not data.get("exceededTransferLimit"):
            return features, False
        try:
            data = await _get_json(
                f"{layer_url}/query", params={**params, "resultOffset": len(features)}
            )
        except (httpx.HTTPError, RuntimeError) as exc:
            logger.warning("SGR: no se pudo leer la página %d: %s", len(features), exc)
            return features, True
        page = data.get("features") or []
        ids = {_object_id(f.get("attributes") or {}) for f in page}
        if not page or ids & seen:
            # The offset was ignored or the order moved: rows may be missing.
            return features, True
        seen |= ids
        features.extend(page)
    return features, bool(data.get("exceededTransferLimit"))


async def list_risk_events(
    query: str = "",
    provincia: str = "",
    canton: str = "",
    evento: str = "",
    estado: str = "",
    limit: int = 20,
) -> dict[str, Any]:
    """
    Fetch COE emergency/risk events and filter client-side.

    The SGR layer snapshot name changes over time; we resolve layer 0 dynamically.
    """
    cache_key = "coe2_all_events"
    cached = _events_cache.get(cache_key)
    if cached is None:
        cached = await _all_events(await _coe2_layer_url())
        for feat in cached[0]:
            attrs = feat.get("attributes") or {}
            if "FechaDelEvento" in attrs:
                attrs["FechaDelEvento"] = _iso_date(attrs["FechaDelEvento"])
        _events_cache.set(cache_key, cached)
    features, incompleto = cached

    q = _strip(query)
    p = _strip(provincia)
    c = _strip(canton)
    e = _strip(evento)
    st = _strip(estado)

    matched: list[dict[str, Any]] = []
    for feat in features:
        attrs = feat.get("attributes") or {}
        blob = _strip(
            " ".join(
                str(attrs.get(k) or "")
                for k in (
                    "Provincia",
                    "Canton",
                    "Parroquia",
                    "Sector",
                    "Evento",
                    "Causa",
                    "CategoriaDelEvento",
                    "DescripcionGeneralDeEvento",
                    "EstadoDelEvento",
                    "Region",
                )
            )
        )
        if p and p not in _strip(str(attrs.get("Provincia", ""))):
            continue
        if c and c not in _strip(str(attrs.get("Canton", ""))):
            continue
        if e and e not in _strip(str(attrs.get("Evento", ""))):
            continue
        if st and st not in _strip(str(attrs.get("EstadoDelEvento", ""))):
            continue
        if q and q not in blob:
            continue
        matched.append(attrs)

    # Newest first (OBJECTID numeric, not string-sorted), then stable-sort
    # active/follow-up events to the front. A null date sorts last: str(None)
    # would rank above every "20..." date.
    matched.sort(key=lambda a: (str(a.get("FechaDelEvento") or ""), _object_id(a)), reverse=True)
    matched.sort(
        key=lambda a: 0 if "seguimiento" in _strip(str(a.get("EstadoDelEvento", ""))) else 1
    )
    limit = min(max(limit, 1), 100)
    return {
        "total": len(matched),
        "source": "SGR COE2 MapServer",
        "events": matched[:limit],
        **(
            {
                "aviso": (
                    f"Lista incompleta: el servidor del SGR entregó {len(features)} eventos y "
                    "tiene más. `total` cuenta solo los recibidos y pueden faltar eventos recientes."
                )
            }
            if incompleto
            else {}
        ),
    }


async def list_sat_stations(limit: int = 50) -> dict[str, Any]:
    """List tsunami early-warning SAT station points."""
    data = await _get_json(
        f"{_SAT_LAYER}/query",
        params={
            "where": "1=1",
            "outFields": "Name,FolderPath,FID",
            "returnGeometry": "true",
            "f": "json",
        },
    )
    features = data.get("features") or []
    stations = []
    for feat in features[: min(max(limit, 1), 200)]:
        attrs = feat.get("attributes") or {}
        geom = feat.get("geometry") or {}
        stations.append(
            {
                "name": attrs.get("Name"),
                "folder": attrs.get("FolderPath"),
                "lon": geom.get("x"),
                "lat": geom.get("y"),
            }
        )
    return {
        "total": len(features),
        "source": "SGR SAT MapServer",
        "stations": stations,
    }
