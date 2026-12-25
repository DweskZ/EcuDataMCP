from typing import Annotated, Literal

from mcp.server.mcpserver import MCPServer
from mcp.types import CallToolResult

from helpers.format_out import render_structured
from helpers.logging import log_tool
from helpers.result_types import ResultadoBusqueda
from helpers.sources import igepn_client
from helpers.tool_errors import tool_errors
from helpers.tool_meta import READ_ONLY

_ESTADOS = {
    "confirmed": "revisado por analista",
    "automatic": "solución automática (preliminar)",
    "preliminary": "preliminar",
}


def register_search_sismos_tool(mcp: MCPServer) -> None:
    @mcp.tool(
        title="Buscar sismos recientes en Ecuador",
        description=(
            "Recent earthquakes from the IG-EPN catalog feed: magnitude, depth, "
            "coordinates, time and place. Filter by text, minimum magnitude and "
            "days."
        ),
        annotations=READ_ONLY,
    )
    @log_tool
    async def search_sismos(
        query: str = "",
        magnitud_minima: float = 0.0,
        dias: int = 0,
        limit: int = 15,
        format: Literal["text", "json"] = "text",
    ) -> Annotated[CallToolResult, ResultadoBusqueda]:
        """
        Search recent earthquakes in Ecuador from the Instituto Geofísico (IG-EPN).

        Returns the IG-EPN seismic catalog feed: magnitude, depth, coordinates,
        local/UTC time, review status and nearest-place description. Events
        carry the IG-EPN event id but no page link: IG-EPN's static per-event
        pages have not been updated since June 2026, so links to recent events
        return 404. The source is the feed in `url_fuente`. Data is cached ~2
        minutes.

        Args:
            query: Free text over location/id (e.g. "Quito", "Esmeraldas")
            magnitud_minima: Minimum magnitude (e.g. 4.0)
            dias: Only events from the last N days (0 = all available). The
                feed holds only about the last month (`feed_desde`); a longer
                period comes back with an `aviso` and is not a full count
            limit: Max events to return (default 15, max 100)
            format: text | json
        """
        with tool_errors("Error al consultar sismos IG-EPN"):
            result = await igepn_client.list_earthquakes(
                query=query,
                min_magnitud=magnitud_minima,
                dias=dias,
                limit=limit,
            )

        def to_text(data: dict) -> str:
            events = data.get("events") or []
            cobertura = (
                f"El feed cubre del {data['feed_desde'][:10]} al {data['feed_hasta'][:10]} (UTC)."
                if data.get("feed_desde")
                else "El feed no trae ningún sismo en este momento."
            )
            if data.get("aviso"):
                cobertura += f"\n⚠ {data['aviso']}"
            if not events:
                return (
                    "No se encontraron sismos con esos filtros. "
                    f"Prueba bajar magnitud_minima o ampliar dias.\n{cobertura}"
                )
            parts = [
                "Sismos recientes en Ecuador (Instituto Geofísico - EPN)",
                (
                    f"Total coincidencias: {data.get('total', len(events))} "
                    f"(mostrando {len(events)})"
                ),
                cobertura,
                "",
            ]
            for i, ev in enumerate(events, 1):
                estado = _ESTADOS.get(ev.get("estado", ""), ev.get("estado", "?"))
                parts.append(f"{i}. M {ev.get('magnitud')} — {ev.get('localizacion', '?')}")
                parts.append(
                    f"   Hora local: {ev.get('tiempo_local')} (UTC: {ev.get('tiempo_utc')})"
                )
                parts.append(
                    f"   Profundidad: {ev.get('profundidad_km')} km — "
                    f"lat={ev.get('latitud')}, lon={ev.get('longitud')} — "
                    f"estado: {estado}"
                )
                parts.append(f"   ID: {ev.get('id')}")
                parts.append("")
            parts.append(
                f"Fuente: IG-EPN, {data.get('url_fuente')}. Información pública de "
                "apoyo; no sustituye los canales oficiales de alerta."
            )
            return "\n".join(parts)

        return render_structured(result, format, text_builder=to_text)
