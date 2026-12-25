from typing import Annotated, Literal

from mcp.server.mcpserver import MCPServer
from mcp.types import CallToolResult

from helpers.format_out import render_structured
from helpers.logging import log_tool
from helpers.result_types import ResultadoTabla
from helpers.sources import cenace_client
from helpers.tool_errors import tool_errors
from helpers.tool_meta import READ_ONLY


def register_get_cenace_tablero_tool(mcp: MCPServer) -> None:
    @mcp.tool(
        title="Ver un tablero en vivo de CENACE",
        description=(
            "CENACE live grid snapshot: energy produced today so far, demand now, last "
            "closed day, month or year to date, with units. No historical queries."
        ),
        annotations=READ_ONLY,
    )
    @log_tool
    async def get_cenace_tablero(
        tablero: Literal[
            "produccion_tiempo_real",
            "demanda_tiempo_real",
            "operativa_diaria",
            "acumulada_mensual",
            "acumulada_anual",
        ],
        format: Literal["text", "json"] = "text",
    ) -> Annotated[CallToolResult, ResultadoTabla]:
        """
        Fetch one tablero (tab) of CENACE's live grid-operations snapshot
        (Ecuador's national electricity operator) — generation mix and
        demand, always as-of-now.

        Tableros:
        - produccion_tiempo_real: energy produced since midnight (MWh), not
          the power being generated now.
        - demanda_tiempo_real: demand right now (MW), plus a per-distributor
          (empresa eléctrica/CNEL) MW breakdown.
        - operativa_diaria: total of the last closed day (MWh), one or two
          days back; `periodo` has the date.
        - acumulada_mensual: month-to-date total (MWh).
        - acumulada_anual: year-to-date total (GWh).

        Each returns `unidad` (MW, MWh or GWh, read from the page) and
        "resumen" (produccion total/exportación/importación/
        hidráulica/térmica/renovable no convencional, or the demand
        equivalent). There is no historical query here — CENACE's page
        has no date picker, only these 5 as-of-now views.

        Args:
            tablero: One of the 5 names above.
            format: text | json
        """
        with tool_errors("Error al consultar el tablero de CENACE", raw=(ValueError,)):
            result = await cenace_client.get_tablero(tablero)

        def to_text(data: dict) -> str:
            unidad = data["unidad"]
            parts = [f"{data['titulo']} — {data['periodo']}"]
            if data["tablero"] == "produccion_tiempo_real":
                parts.append("Energía acumulada en el día hasta ahora, no potencia instantánea.")
            parts.append("")
            for label, value in data["resumen"].items():
                parts.append(f"  {label}: {value:,}".replace(",", " ") + f" {unidad}")
            distribuidoras = data.get("por_distribuidora_mw")
            if distribuidoras:
                parts.append("")
                parts.append("Por distribuidora (MW):")
                for name, mw in sorted(distribuidoras.items(), key=lambda kv: -kv[1]):
                    parts.append(f"  {name}: {mw:,}".replace(",", " "))
            return "\n".join(parts)

        return render_structured(result, format, text_builder=to_text)
