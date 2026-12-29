"""Client for the USGS earthquake catalog (ComCat), limited to Ecuador's area.

The IG-EPN feed (helpers/sources/igepn_client.py) holds about a month, so it
cannot say which was the largest earthquake of a year. The USGS catalog can,
back to 1900, through the FDSN event service: public, no key, up to 20,000
events per query.

It is a second source, not a longer version of the first. The USGS locates the
events its global network records, so it misses most of those under about
magnitude 4, and its magnitude and epicentre can differ from the IG-EPN's.
"""

from __future__ import annotations

import csv
import io
from datetime import date, datetime, timedelta, timezone
from typing import Any

from helpers.cache import TtlCache
from helpers.http_client import get_with_retry, new_client
from helpers.text_utils import strip_accents

API_URL = "https://earthquake.usgs.gov/fdsnws/event/1/query"
SOURCE = "USGS, catálogo sísmico ComCat"
FIRST_DATE = "1900-01-01"
# Continental Ecuador, its sea and Galápagos. A box also takes in northern
# Peru and southern Colombia; the notes in the result say so.
BOX = {
    "minlatitude": "-5.1",
    "maxlatitude": "1.7",
    "minlongitude": "-92.2",
    "maxlongitude": "-75.1",
}
_MAX_EVENTS = 20_000
_ECUADOR_TZ = timezone(timedelta(hours=-5))

_cache = TtlCache(ttl_seconds=3600.0, max_entries=8, stale_seconds=0)


def parse_events(text: str) -> list[dict[str, Any]]:
    events = []
    for row in csv.DictReader(io.StringIO(text)):
        # Magnitude is blank for some old events, which then cannot be ranked.
        if not row.get("mag") or not row.get("time"):
            continue
        utc = datetime.fromisoformat(row["time"])
        events.append(
            {
                "id": row["id"],
                "magnitud": float(row["mag"]),
                "tipo_magnitud": row.get("magType") or None,
                "profundidad_km": float(row["depth"]) if row.get("depth") else None,
                "latitud": float(row["latitude"]),
                "longitud": float(row["longitude"]),
                "tiempo_local": utc.astimezone(_ECUADOR_TZ).isoformat(timespec="seconds"),
                "tiempo_utc": utc.isoformat(timespec="seconds"),
                "estado": row.get("status") or "",
                "localizacion": row.get("place") or "",
                "url": f"https://earthquake.usgs.gov/earthquakes/eventpage/{row['id']}",
            }
        )
    return events


async def _fetch(params: dict[str, str]) -> list[dict[str, Any]]:
    key = tuple(sorted(params.items()))
    cached = _cache.get(key)
    if cached is not None:
        return cached
    async with new_client(API_URL) as client:
        response = await get_with_retry(client, API_URL, params=params)
    if response.status_code == 400:
        raise ValueError(f"El USGS rechazó la consulta: {response.text.strip()[:200]}")
    response.raise_for_status()
    events = [] if response.status_code == 204 else parse_events(response.text)
    _cache.set(key, events)
    return events


async def list_earthquakes(
    query: str = "",
    min_magnitud: float = 0.0,
    desde: str = "",
    hasta: str = "",
    limit: int = 15,
    orden: str = "fecha",
) -> dict[str, Any]:
    """Earthquakes in and around Ecuador; dates are local and both inclusive."""
    desde = desde or FIRST_DATE
    if desde < FIRST_DATE or (hasta and hasta < FIRST_DATE):
        raise ValueError("el catálogo del USGS se consulta desde 1900-01-01.")
    params = {
        "format": "csv",
        **BOX,
        # Midnight in Ecuador is 05:00 UTC.
        "starttime": f"{desde}T05:00:00",
        "eventtype": "earthquake",
        "orderby": "time",
        "limit": str(_MAX_EVENTS),
    }
    if hasta:
        params["endtime"] = f"{date.fromisoformat(hasta) + timedelta(days=1)}T04:59:59"
    if min_magnitud > 0:
        params["minmagnitude"] = str(min_magnitud)
    events = await _fetch(params)
    words = strip_accents(query).split()
    matched = [
        event
        for event in events
        if all(word in strip_accents(f"{event['localizacion']} {event['id']}") for word in words)
    ]
    if orden == "magnitud":
        matched.sort(key=lambda event: event["magnitud"], reverse=True)
    return {
        "total": len(matched),
        "source": SOURCE,
        "url_fuente": "https://earthquake.usgs.gov/earthquakes/search/",
        "desde": desde,
        "hasta": hasta or None,
        "nota_horaria": "tiempo_local está en hora continental de Ecuador (UTC-05:00)",
        "nota": (
            "Catálogo del USGS, no del Instituto Geofísico: la magnitud y el epicentro de un "
            "mismo sismo pueden diferir. El área es un rectángulo que incluye el norte de Perú, "
            "el sur de Colombia y mar abierto. El lugar nombra la ciudad más cercana, no el país "
            "del epicentro: '105 km ESE of Yantzaza, Ecuador' queda en Perú. Antes de decir que un "
            "sismo fue en Ecuador, revisa la distancia y las coordenadas. Faltan muchos sismos "
            "menores a magnitud 4, casi todos los menores a 5 antes de 1970 y los que no tienen "
            "magnitud registrada, así que no sirve para comparar cantidades entre décadas."
        ),
        "events": matched[: min(max(limit, 1), 100)],
    }
