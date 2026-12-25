"""INAMHI's weather REST API (servicios.inamhi.gob.ec/wp-json/inamhi/v1).

The API backs the widgets of INAMHI's own website. It is not documented and
publishes no terms of use, so every field is read defensively. Checked live
2026-11-29 (docs/RESEARCH.md § Quincuagésima segunda pasada). Three routes are
used, all GET and without a key:

- `tiempo-real/{lat}/{lon}`: automatic stations within `near_km` (15 km) of the
  point, each with its code, name, distance, rain rate (`mm_h`), rain in the
  last 15 minutes, an accumulated rain whose period is not documented
  (`precipitacion_mm`: Izobamba showed 1.5 mm with 0 in the last 15 minutes, so
  it is longer than that), observation time and age in minutes,
  plus a summary (`status`, stations raining, temperature now). Quito returned
  19 stations, Guayaquil 5 and Loja 14. Stations with no observation, or one
  older than `max_age_minutes` (20), are reported apart as without current data.
- `pronostico`: INAMHI's official daily forecast for 30 localities (minimum and
  maximum temperature and the sky by period of the day), relayed from
  inamhi.gob.ec/api_pronos. The locality nearest the point is returned.
- `advertencias`: active warnings, read by the server from the warning PDFs on
  inamhi.gob.ec. On 2026-11-29 the list was empty and the server said it could
  not find the period or phenomenon in either PDF, so an empty list does not
  prove there is no warning; the note says so.

Not used: `tiempo-real-horario` answered every station `sin_series` (an
upstream 403) in Quito and Guayaquil on 2026-11-29; `proyeccion` is a model
projection that says `pronostico_oficial: no`. Never called: `registro`,
`redes/actualizar` and `inconsistencias`, which look like maintenance routes.
"""

from __future__ import annotations

import asyncio
import math
from typing import Any

from helpers.cache import TtlCache
from helpers.intl_http import get_json
from helpers.text_utils import strip_accents

_BASE = "https://servicios.inamhi.gob.ec/wp-json/inamhi/v1"
_PORTAL = "https://www.inamhi.gob.ec/"
_FUENTE = "INAMHI"

# Station readings arrive every 5 minutes; the forecast and warnings change a
# few times a day.
_realtime_cache = TtlCache(ttl_seconds=300.0, max_entries=64)
_forecast_cache = TtlCache(ttl_seconds=3600.0, max_entries=1)
_warnings_cache = TtlCache(ttl_seconds=1800.0, max_entries=1)

_DEFAULT_MAX_AGE = 20
# A warning PDF with text has hundreds of characters; fewer means a scanned image.
_MIN_WARNING_CHARS = 50

# A locality farther than this from its canton's centroid is a homonym.
_MAX_SEAT_KM = 60.0

_NOTA = (
    "API sin documentar del sitio del INAMHI: las estaciones son automáticas y su dato "
    "no está validado. La cobertura es desigual: fuera de las ciudades puede no haber "
    "estaciones a menos de 15 km. El pronóstico es el oficial del INAMHI para la "
    "localidad más cercana, que puede estar lejos del punto (ver `distancia_km`). Una "
    "lista de advertencias vacía no garantiza que no haya advertencias: el servidor las "
    "lee de un PDF y a veces no lo consigue (ver `advertencias.lectura`). "
    "`precipitacion_mm` es un acumulado de la estación cuyo período la API no documenta."
)


def _number(raw: Any) -> float | None:
    if isinstance(raw, bool):
        return None
    if isinstance(raw, int | float):
        return float(raw) if math.isfinite(raw) else None
    if isinstance(raw, str):
        try:
            value = float(raw.replace(",", "."))
        except ValueError:
            return None
        return value if math.isfinite(value) else None
    return None


def _distance_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance (haversine), enough to pick the nearest locality."""
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def parse_realtime(payload: Any) -> dict[str, Any]:
    """Stations near the point, split into those with a current reading and
    those without one."""
    data = payload if isinstance(payload, dict) else {}
    max_age = _number(data.get("max_age_minutes")) or _DEFAULT_MAX_AGE
    con_dato: list[dict[str, Any]] = []
    sin_dato: list[dict[str, Any]] = []
    for s in data.get("stations") or []:
        if not isinstance(s, dict):
            continue
        row = {
            "codigo": s.get("codigo"),
            "nombre": s.get("nombre"),
            "distancia_km": _number(s.get("distancia_km")),
            "intensidad_mm_h": _number(s.get("mm_h")),
            "lluvia_15min_mm": _number(s.get("lluvia_15min_mm")),
            "precipitacion_mm": _number(s.get("precipitacion_mm")),
            "observado": s.get("observado_local"),
            "antiguedad_minutos": _number(s.get("antiguedad_minutos")),
        }
        age = row["antiguedad_minutos"]
        has_rain = row["precipitacion_mm"] is not None or row["lluvia_15min_mm"] is not None
        if not has_rain or age is None or age > max_age:
            sin_dato.append(row)
        else:
            con_dato.append(row)
    con_dato.sort(key=lambda r: (r["distancia_km"] is None, r["distancia_km"]))
    sin_dato.sort(key=lambda r: (r["distancia_km"] is None, r["distancia_km"]))
    temp = data.get("temp") if isinstance(data.get("temp"), dict) else {}
    return {
        "estado": data.get("status"),
        "radio_km": _number(data.get("near_km")),
        "antiguedad_maxima_minutos": max_age,
        "estaciones_lloviendo": len([r for r in con_dato if (r["lluvia_15min_mm"] or 0) > 0]),
        "temperatura_c": _number(temp.get("now_c")),
        # With no station nearby the API borrows a farther one and says so.
        "temperatura_aproximada": bool(temp.get("aproximada")),
        "temperatura_km": _number(temp.get("km")),
        "lecturas": data.get("source"),
        "actualizado": data.get("updated_at"),
        "estaciones": con_dato,
        "estaciones_sin_dato": sin_dato,
    }


def nearest_forecast(payload: Any, lat: float, lon: float) -> dict[str, Any] | None:
    """The forecast locality nearest the point, or None if no item has coordinates."""
    items = (payload or {}).get("items") if isinstance(payload, dict) else None
    best: tuple[float, dict[str, Any]] | None = None
    for item in items or []:
        if not isinstance(item, dict):
            continue
        ilat, ilon = _number(item.get("latitude")), _number(item.get("longitude"))
        if ilat is None or ilon is None:
            continue
        dist = _distance_km(lat, lon, ilat, ilon)
        if best is None or dist < best[0]:
            best = (dist, item)
    if best is None:
        return None
    dist, item = best
    return {
        "localidad": item.get("locality_name"),
        "provincia": item.get("province"),
        "fecha": item.get("date"),
        "distancia_km": round(dist, 1),
        "temp_min_c": _number(item.get("min_temperature")),
        "temp_max_c": _number(item.get("max_temperature")),
        "periodos": [
            {"periodo": p.get("period_name"), "condicion": p.get("condition_name")}
            for p in item.get("periods") or []
            if isinstance(p, dict)
        ],
        "localidades_con_pronostico": len(items or []),
    }


def _warning_unread(source: dict[str, Any]) -> bool:
    """Whether INAMHI's server failed to read this warning PDF.

    Its PDFs are often images: on 2026-12-24 it extracted 3 and 1 characters
    from them and answered an empty alert list.
    """
    chars = _number(source.get("text_chars"))
    return (
        source.get("downloaded") is False
        or (chars is not None and chars < _MIN_WARNING_CHARS)
        or str(source.get("result") or "").strip().lower().startswith("no se encontr")
    )


def locality_point(payload: Any, name: str, lat: float, lon: float) -> tuple[float, float] | None:
    """Coordinates of the forecast locality called `name` near (lat, lon), if any.

    A canton's centroid can be far from its city: Guayaquil's is 40 km away,
    with no station in range, while the city has nine.
    """
    items = payload.get("items") if isinstance(payload, dict) else None
    for item in items or []:
        if not isinstance(item, dict):
            continue
        if strip_accents(str(item.get("locality_name") or "")) != strip_accents(name):
            continue
        ilat, ilon = _number(item.get("latitude")), _number(item.get("longitude"))
        if ilat is None or ilon is None:
            continue
        if _distance_km(lat, lon, ilat, ilon) <= _MAX_SEAT_KM:
            return ilat, ilon
    return None


def parse_warnings(payload: Any) -> dict[str, Any]:
    """Active warnings; `aviso` is set when a PDF could not be read, since an
    empty list then says nothing about whether a warning is in force."""
    data = payload if isinstance(payload, dict) else {}
    alerts = [a for a in data.get("alerts") or [] if isinstance(a, dict)]
    sources = [s for s in data.get("sources") or [] if isinstance(s, dict)]
    lectura = [
        {
            "fuente": s.get("source"),
            "resultado": s.get("result"),
            "url": next(
                (
                    a["url"]
                    for a in s.get("attempts") or []
                    if isinstance(a, dict) and isinstance(a.get("url"), str)
                ),
                None,
            ),
            "leida": not _warning_unread(s),
        }
        for s in sources
    ]
    result = {"activas": alerts, "revisado": data.get("checked_at"), "lectura": lectura}
    no_leidas = [x for x in lectura if not x["leida"]]
    if no_leidas or not lectura:
        enlaces = ", ".join(x["url"] for x in no_leidas if x["url"]) or _PORTAL
        result["aviso"] = (
            "No se pudieron leer todas las advertencias del INAMHI: puede haber alguna vigente "
            f"que no aparece aquí. Revisa: {enlaces}"
        )
    return result


async def _realtime(lat: float, lon: float) -> dict[str, Any]:
    key = (round(lat, 3), round(lon, 3))
    cached = _realtime_cache.get(key)
    if cached is not None:
        return cached
    payload = await get_json(f"{_BASE}/tiempo-real/{key[0]}/{key[1]}", fuente=_FUENTE)
    result = parse_realtime(payload)
    _realtime_cache.set(key, result)
    return result


async def _forecast_payload() -> Any:
    cached = _forecast_cache.get("pronostico")
    if cached is not None:
        return cached
    payload = await get_json(f"{_BASE}/pronostico", fuente=_FUENTE)
    if isinstance(payload, dict) and payload.get("items"):
        _forecast_cache.set("pronostico", payload)
    return payload


async def _warnings() -> dict[str, Any]:
    cached = _warnings_cache.get("advertencias")
    if cached is not None:
        return cached
    # No `refresh`: that would make INAMHI's server download the PDFs again.
    result = parse_warnings(await get_json(f"{_BASE}/advertencias", fuente=_FUENTE))
    _warnings_cache.set("advertencias", result)
    return result


async def _safe(coro: Any) -> tuple[Any, str | None]:
    try:
        return await coro, None
    except Exception as exc:  # one failing route must not hide the others
        return None, str(exc)


async def get_tiempo(lat: float, lon: float, canton: str = "") -> dict[str, Any]:
    """Station rain near a point, the official forecast for the nearest
    locality and the active warnings; a route that fails is reported in
    `errores` and the others are still returned. With `canton`, the point
    moves from the canton's centroid to INAMHI's locality of that name."""
    if not (-6.0 <= lat <= 2.0 and -92.5 <= lon <= -75.0):
        raise ValueError(f"El punto ({lat}, {lon}) está fuera de Ecuador.")
    forecast, e2 = await _safe(_forecast_payload())
    seat = locality_point(forecast, canton, lat, lon) if canton else None
    if seat:
        lat, lon = seat
    (realtime, e1), (warnings, e3) = await asyncio.gather(
        _safe(_realtime(lat, lon)), _safe(_warnings())
    )
    errores = {
        name: err
        for name, err in (("tiempo_real", e1), ("pronostico", e2), ("advertencias", e3))
        if err
    }
    if len(errores) == 3:
        raise ValueError(f"La API del INAMHI no respondió: {errores['tiempo_real']}")
    return {
        "punto": {
            "latitud": lat,
            "longitud": lon,
            "referencia": "localidad" if seat else "centroide" if canton else "coordenadas",
        },
        "tiempo_real": realtime,
        "pronostico": nearest_forecast(forecast, lat, lon) if forecast is not None else None,
        "advertencias": warnings,
        "errores": errores,
        "nota": _NOTA,
        "source": "INAMHI — API del sitio (estaciones automáticas, pronóstico, advertencias)",
        "url_fuente": _PORTAL,
    }
