from typing import Annotated, Literal

from mcp.server.mcpserver import MCPServer
from mcp.types import CallToolResult

from helpers.format_out import render_structured
from helpers.logging import log_tool
from helpers.result_types import ResultadoListado
from helpers.sources import sgr_client
from helpers.tool_errors import tool_errors
from helpers.tool_meta import READ_ONLY


def register_list_sat_tsunami_tool(mcp: MCPServer) -> None:
    @mcp.tool(
        title="Listar estaciones del SAT de tsunami",
        description="SGR tsunami early-warning (SAT) stations with codes and coordinates: a static station list, not alerts. For recent seismic events use search_sismos.",
        annotations=READ_ONLY,
    )
    @log_tool
    async def list_sat_tsunami(
        limit: int = 30, format: Literal["text", "json"] = "text"
    ) -> Annotated[CallToolResult, ResultadoListado]:
        """
        List tsunami early-warning SAT stations published by SGR (Gestión de Riesgos).

        Returns station codes and coordinates from the public SAT MapServer.

        Args:
            limit: Max stations to include in the response (default 30)
            format: text | json
        """
        with tool_errors("Error al listar estaciones SAT"):
            result = await sgr_client.list_sat_stations(limit=limit)

        def to_text(data: dict) -> str:
            stations = data.get("stations") or []
            parts = [
                "Estaciones SAT tsunami (SGR)",
                (
                    f"Total en servicio: {data.get('total', len(stations))} "
                    f"(mostrando {len(stations)})"
                ),
                "",
            ]
            for i, st in enumerate(stations, 1):
                parts.append(
                    f"{i}. {st.get('name', '?')} — lon={st.get('lon')}, lat={st.get('lat')}"
                )
            return "\n".join(parts)

        return render_structured(result, format, text_builder=to_text)
