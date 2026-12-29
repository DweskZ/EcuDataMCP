from datetime import date, timedelta
from typing import Annotated, Literal

from mcp.server.mcpserver import MCPServer
from mcp.types import CallToolResult

from helpers.ecuador_time import today_ecuador
from helpers.format_out import render_structured
from helpers.logging import log_tool
from helpers.result_types import ResultadoBusqueda
from helpers.sources import igepn_client, usgs_client
from helpers.tool_errors import tool_errors
from helpers.tool_meta import READ_ONLY

_ESTADOS = {
    "confirmed": "revisado por analista",
    "reviewed": "revisado por analista",
    "automatic": "solución automática (preliminar)",
    "preliminary": "preliminar",
}


def _check_date(value: str, name: str) -> str:
    value = value.strip()
    try:
        return date.fromisoformat(value).isoformat() if value else ""
    except ValueError:
        raise ValueError(f"{name}='{value}' no es una fecha AAAA-MM-DD.") from None


def register_search_sismos_tool(mcp: MCPServer) -> None:
    @mcp.tool(
        title="Buscar sismos en Ecuador, recientes e históricos",
        description=(
            "Earthquakes in Ecuador: magnitude, depth, coordinates, time and place. "
            "fuente='igepn' (default) is the official feed, about the last month; "
            "fuente='usgs' goes back to 1900, e.g. the largest of a year with "
            "desde, hasta and orden='magnitud'."
        ),
        annotations=READ_ONLY,
    )
    @log_tool
    async def search_sismos(
        query: str = "",
        magnitud_minima: float = 0.0,
        dias: int = 0,
        limit: int = 15,
        fuente: Literal["igepn", "usgs"] = "igepn",
        desde: str = "",
        hasta: str = "",
        orden: Literal["fecha", "magnitud"] = "fecha",
        format: Literal["text", "json"] = "text",
    ) -> Annotated[CallToolResult, ResultadoBusqueda]:
        """
        Search earthquakes in Ecuador, from the Instituto Geofísico (IG-EPN) or the USGS.

        Returns the IG-EPN seismic catalog feed: magnitude, depth, coordinates,
        local/UTC time, review status and nearest-place description. Events
        carry the IG-EPN event id but no page link: IG-EPN's static per-event
        pages have not been updated since June 2026, so links to recent events
        return 404. The source is the feed in `url_fuente`. Data is cached ~2
        minutes. The feed holds only about the last month (`feed_desde`): a longer
        period comes back with an `aviso` and is not a full count.

        fuente="usgs" reads the USGS catalog instead, from 1900, for questions
        about a year or a longer period. It is another agency's catalog: its
        magnitude and epicentre can differ from the IG-EPN's, it misses many
        events under magnitude 4, and its area is a box that takes in northern
        Peru, southern Colombia and open sea. Its place names the nearest town,
        not the country: query="Ecuador" keeps epicentres in Peru that are
        near an Ecuadorian town and drops some in Ecuador near a foreign one.
        Check distance and coordinates before saying an event was in Ecuador.

        Args:
            query: Free text over location/id (e.g. "Quito", "Esmeraldas")
            magnitud_minima: Minimum magnitude (e.g. 4.0)
            dias: Only events from the last N days (0 = all available)
            limit: Max events to return (default 15, max 100)
            fuente: igepn (official, last month) | usgs (from 1900)
            desde: First local date, YYYY-MM-DD
            hasta: Last local date, YYYY-MM-DD, inclusive
            orden: fecha (newest first) | magnitud (largest first)
            format: text | json
        """
        with tool_errors("Error al consultar sismos", labels={ValueError: "Error"}):
            desde, hasta = _check_date(desde, "desde"), _check_date(hasta, "hasta")
            if fuente == "usgs" and dias > 0:
                desde = max(desde, (today_ecuador() - timedelta(days=dias)).isoformat())
            if desde and hasta and desde > hasta:
                raise ValueError("desde no puede ser posterior a hasta.")
            if fuente == "usgs":
                result = await usgs_client.list_earthquakes(
                    query=query,
                    min_magnitud=magnitud_minima,
                    desde=desde,
                    hasta=hasta,
                    limit=limit,
                    orden=orden,
                )
            else:
                result = await igepn_client.list_earthquakes(
                    query=query,
                    min_magnitud=magnitud_minima,
                    dias=dias,
                    limit=limit,
                    desde=desde,
                    hasta=hasta,
                    orden=orden,
                )

        def to_text(data: dict) -> str:
            events = data.get("events") or []
            notices = [data["nota"]] if data.get("nota") else []
            if data.get("feed_desde"):
                notices.append(
                    f"El feed cubre del {data['feed_desde'][:10]} al {data['feed_hasta'][:10]} (UTC)."
                )
            elif "feed_desde" in data:
                notices.append("El feed no trae ningún sismo en este momento.")
            if data.get("aviso"):
                notices.append(f"⚠ {data['aviso']}")
            if not events:
                return "\n".join(
                    [
                        (
                            "No se encontraron sismos con esos filtros. "
                            "Prueba bajar magnitud_minima o ampliar las fechas."
                        ),
                        *notices,
                    ]
                )
            parts = [
                f"Sismos en Ecuador y alrededores — {data['source']}",
                *notices,
                (
                    f"Total coincidencias: {data.get('total', len(events))} "
                    f"(mostrando {len(events)})"
                ),
                "",
            ]
            for i, ev in enumerate(events, 1):
                estado = _ESTADOS.get(ev.get("estado", ""), ev.get("estado", "?"))
                depth = ev.get("profundidad_km")
                depth = "sin dato" if depth is None else f"{depth} km"
                parts.append(f"{i}. M {ev.get('magnitud')} — {ev.get('localizacion', '?')}")
                parts.append(
                    f"   Hora local: {ev.get('tiempo_local')} (UTC: {ev.get('tiempo_utc')})"
                )
                parts.append(
                    f"   Profundidad: {depth} — "
                    f"lat={ev.get('latitud')}, lon={ev.get('longitud')} — "
                    f"estado: {estado}"
                )
                parts.append(f"   ID: {ev.get('id')}")
                parts.append("")
            parts.append(
                f"Fuente: {data['source']}, {data.get('url_fuente')}. Información pública de "
                "apoyo; no sustituye los canales oficiales de alerta."
            )
            return "\n".join(parts)

        return render_structured(result, format, text_builder=to_text)
