"""Client for the Instituto Geofísico EPN (IG-EPN) public earthquake feed.

The IG-EPN publishes machine-readable earthquake exports as flat CSV, but the
exact column names/order are not documented and have been observed to differ
across sources: the live map feed at
https://www.igepn.edu.ec/portal/eventos/www/events.csv is expected to use
`latitude,longitude,mag,depth,time,status,id,place`, while an archived
historical export uses `Mag,Lat,Long,Prof,Region,Hora UTC,Update,ID`. The
time column is UTC in both, although the live feed's header only says `time`:
its origin times match USGS's for the same events to within seconds (four
events checked on 2026-11-19, e.g. the 2026-11-19 05:49:27 Guayaquil event is
USGS's 05:49:26 UTC), so reading it as Ecuador local time (UTC-05:00) put every
event five hours off. The parser is header-driven: it recognizes common column
name variants (accent/case-insensitive) in whatever order they appear, and
only falls back to the `events.csv` column guess above when no header row is
detected. If the real feed uses yet another header spelling, add it to
`_COLUMN_SYNONYMS` below.

A `place`-like column is not quoted in any known source, so a comma inside a
place name (e.g. "a 53 km de Macas, Morona Santiago") spills into extra CSV
fields; those are re-joined back into the place column.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta, timezone
from typing import Any

from helpers.cache import TtlCache
from helpers.http_client import base_client
from helpers.logging import MAIN_LOGGER_NAME
from helpers.text_utils import strip_accents as _strip

logger = logging.getLogger(MAIN_LOGGER_NAME)

_TIMEOUT = 35.0
_EVENTS_CSV_URL = "https://www.igepn.edu.ec/portal/eventos/www/events.csv"
_ECUADOR_TZ = timezone(timedelta(hours=-5))
_DEFAULT_COLUMNS = ("latitude", "longitude", "mag", "depth", "time", "status", "id", "place")
_TIME_FORMATS = ("%Y/%m/%d %H:%M:%S", "%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S")

# Canonical field -> known header spellings seen across IG-EPN exports (already
# accent/case-normalized via _strip). Extend if a real feed uses another name.
_COLUMN_SYNONYMS: dict[str, set[str]] = {
    "latitude": {"latitude", "lat"},
    "longitude": {"longitude", "long", "lon", "lng"},
    "mag": {"mag", "magnitude", "magnitud"},
    "depth": {"depth", "prof", "profundidad"},
    "time": {"time", "hora utc", "hora", "fecha", "fecha utc"},
    "status": {"status", "estado"},
    "id": {"id"},
    "place": {"place", "region", "lugar", "zona", "sector"},
}
_HEADER_MATCH_THRESHOLD = 4  # min recognized columns to trust a row as a header

_FEED_ILEGIBLE = (
    "El feed de sismos del IG-EPN respondió algo que no es su catálogo (puede estar en "
    "mantenimiento). Esto no significa que no haya sismos: revisa https://www.igepn.edu.ec/"
)

_events_cache = TtlCache(ttl_seconds=120.0, max_entries=4)


def _match_column(token: str) -> str | None:
    norm = _strip(token.strip())
    for canonical, names in _COLUMN_SYNONYMS.items():
        if norm in names:
            return canonical
    return None


async def _get_text(url: str) -> str:
    async with base_client(
        url,
        headers={"Accept": "text/csv, text/plain, */*"},
        follow_redirects=True,
        timeout=_TIMEOUT,
    ) as session:
        logger.debug("IGEPN GET %s", url)
        resp = await session.get(url)
        resp.raise_for_status()
        return resp.text


def _parse_time(raw: str) -> tuple[str, str] | None:
    """Return (local ISO, UTC ISO) for a feed timestamp, or None if unparseable.

    The feed's time column is UTC (see the module docstring); the local value
    is that instant shown in Ecuador mainland time, UTC-05:00.
    """
    value = (raw or "").strip()
    for fmt in _TIME_FORMATS:
        try:
            naive = datetime.strptime(value, fmt)  # tz applied below
        except ValueError:
            continue
        utc = naive.replace(tzinfo=UTC)
        local = utc.astimezone(_ECUADOR_TZ)
        return local.isoformat(), utc.isoformat()
    return None


def _detect_columns(lines: list[str]) -> tuple[list[str | None], list[str]]:
    """
    Inspect the first line: if enough fields match known column names, treat
    it as a header (returning the mapped columns and the remaining data
    lines). Otherwise assume the events.csv guess and treat all lines as data.
    """
    first_fields = [f.strip() for f in lines[0].split(",")]
    mapped = [_match_column(f) for f in first_fields]
    if sum(1 for m in mapped if m) >= _HEADER_MATCH_THRESHOLD:
        return mapped, lines[1:]
    return list(_DEFAULT_COLUMNS), lines


def parse_events_csv(text: str) -> list[dict[str, Any]]:
    """Parse an IG-EPN earthquake CSV export into normalized event dicts.

    A header with no rows is a valid, empty feed. Anything else that gives no
    event (a maintenance page, an empty body, unknown columns) raises, so it is
    never reported as "no earthquakes".
    """
    lines = [line.strip() for line in (text or "").splitlines() if line.strip()]
    if not lines:
        raise ValueError(_FEED_ILEGIBLE)

    total_lines = len(lines)
    columns, lines = _detect_columns(lines)
    if not lines and total_lines == 1:
        return []
    # A comma-containing place/region name spills into extra fields; merge
    # any overflow back into the place column (or the last column if no
    # place-like column was recognized).
    merge_idx = columns.index("place") if "place" in columns else len(columns) - 1

    events: list[dict[str, Any]] = []
    for line in lines:
        parts = [p.strip() for p in line.split(",")]
        if len(parts) < len(columns):
            continue
        if len(parts) > len(columns):
            overflow = len(parts) - len(columns)
            merged = ", ".join(parts[merge_idx : merge_idx + 1 + overflow])
            parts = parts[:merge_idx] + [merged] + parts[merge_idx + 1 + overflow :]

        record: dict[str, str] = {}
        for col, val in zip(columns, parts, strict=True):
            if col:
                record[col] = val

        times = _parse_time(record.get("time", ""))
        try:
            event = {
                "id": record.get("id") or None,
                "magnitud": float(record["mag"]),
                "profundidad_km": round(float(record["depth"]), 1),
                "latitud": float(record["latitude"]),
                "longitud": float(record["longitude"]),
            }
        except (KeyError, TypeError, ValueError):
            continue
        if not event["id"] or times is None:
            continue
        event["tiempo_local"] = times[0]
        event["tiempo_utc"] = times[1]
        status = record.get("status", "")
        event["estado"] = "" if status.lower() == "none" else status
        event["localizacion"] = " ".join(record.get("place", "").split())
        # No per-event page link: IG-EPN's static export of event pages
        # (.../www/events/<id>/overview.html) has been frozen since 2026-06-13
        # while events.csv keeps updating, so every newer id returns 404.
        events.append(event)

    if not events:
        raise ValueError(_FEED_ILEGIBLE)
    events.sort(key=lambda ev: ev["tiempo_utc"], reverse=True)
    return events


async def _fetch_events() -> list[dict[str, Any]]:
    cached = _events_cache.get("events")
    if cached is not None:
        return cached
    events = parse_events_csv(await _get_text(_EVENTS_CSV_URL))
    _events_cache.set("events", events)
    return events


async def list_earthquakes(
    query: str = "",
    min_magnitud: float = 0.0,
    dias: int = 0,
    limit: int = 15,
    desde: str = "",
    hasta: str = "",
    orden: str = "fecha",
) -> dict[str, Any]:
    """
    Fetch recent earthquakes from the IG-EPN catalog and filter client-side.

    Args:
        query: Free text matched (accent-insensitive) against place/id/status.
        min_magnitud: Keep events with magnitude >= this value.
        dias: Keep events from the last N days (0 = no date filter). The feed
            holds about a month; `aviso` says when N goes further back.
        limit: Max events returned (1-100).
        desde, hasta: Local dates (YYYY-MM-DD), both inclusive.
        orden: "fecha" (newest first) or "magnitud" (largest first).
    """
    events = await _fetch_events()

    q = _strip(query)
    cutoff = (datetime.now(UTC) - timedelta(days=dias)).isoformat() if dias > 0 else ""

    matched = []
    for ev in events:
        if ev["magnitud"] < min_magnitud:
            continue
        if cutoff and ev["tiempo_utc"] < cutoff:
            continue
        day = ev["tiempo_local"][:10]
        if (desde and day < desde) or (hasta and day > hasta):
            continue
        if q:
            blob = _strip(f"{ev['localizacion']} {ev['id']} {ev['estado']}")
            if q not in blob:
                continue
        matched.append(ev)
    if orden == "magnitud":
        matched.sort(key=lambda ev: ev["magnitud"], reverse=True)

    limit = min(max(limit, 1), 100)
    # The feed is a rolling window of about a month, not the whole catalog.
    feed_desde = events[-1]["tiempo_utc"] if events else None
    feed_hasta = events[0]["tiempo_utc"] if events else None
    aviso = None
    if feed_desde:
        first_day = events[-1]["tiempo_local"][:10]
        # `dias` and `desde` both apply, so the later one starts the search.
        start = max(desde, cutoff[:10])
        if any(day and day < first_day for day in (start, hasta)):
            aviso = (
                f"El feed solo trae sismos desde {feed_desde[:10]}: no cubre todo el período "
                "pedido, y `total` no es el número de sismos de ese período. Para fechas "
                "anteriores usa fuente='usgs'."
            )
    return {
        "total": len(matched),
        "source": "IG-EPN catálogo sísmico (events.csv)",
        "url_fuente": _EVENTS_CSV_URL,
        "nota_horaria": (
            "tiempo_utc es la hora de origen que publica el feed (UTC); "
            "tiempo_local es la misma hora en hora continental de Ecuador "
            "(UTC-05:00)"
        ),
        "feed_desde": feed_desde,
        "feed_hasta": feed_hasta,
        **({"aviso": aviso} if aviso else {}),
        "events": matched[:limit],
    }
