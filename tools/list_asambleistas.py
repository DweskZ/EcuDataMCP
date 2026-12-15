from typing import Annotated, Literal

from mcp.server.mcpserver import MCPServer
from mcp.types import CallToolResult

from helpers.format_out import render_structured
from helpers.logging import log_tool
from helpers.result_types import ResultadoListado
from helpers.sources import observatorio_legislativo_client
from helpers.tool_errors import tool_errors
from helpers.tool_meta import READ_ONLY


def register_list_asambleistas_tool(mcp: MCPServer) -> None:
    @mcp.tool(
        title="Asambleístas en funciones (Observatorio Legislativo, FCD)",
        description=(
            "The 151 members of the Asamblea Nacional (2025-2029) from FCD's Observatorio "
            "Legislativo: party, caucus, gender, province or overseas district, committees "
            "and alternate, filtered by name, party, constituency or committee."
        ),
        annotations=READ_ONLY,
    )
    @log_tool
    async def list_asambleistas(
        query: str = "",
        organizacion: str = "",
        circunscripcion: str = "",
        comision: str = "",
        format: Literal["text", "json"] = "text",
    ) -> Annotated[CallToolResult, ResultadoListado]:
        """
        Current members of the Asamblea Nacional as profiled by the
        Observatorio Legislativo of the Fundación Ciudadanía y Desarrollo
        (observatoriolegislativo.ec/perfil): name, gender, party, caucus
        (bancada), constituency type (Provincial, Nacional, Exterior) and
        province or overseas district, committees, alternate and profile
        link, with counts by gender and caucus.

        Civil-society data, kept by FCD. It lacks the province or the
        committee for about a third of the members: an empty list is missing
        data. Filters are accent- and case-insensitive substrings. For how a
        legislator voted, use search_votaciones_asamblea with `votacion_id`.

        Args:
            query: Part of the member's or alternate's name.
            organizacion: Party or caucus, e.g. "ADN", "Revolución Ciudadana".
            circunscripcion: Province, overseas district or type, e.g. "Pichincha", "Nacional".
            comision: Committee, e.g. "Fiscalización".
            format: text | json
        """
        with tool_errors("Error al consultar el Observatorio Legislativo"):
            result = await observatorio_legislativo_client.list_asambleistas(
                query, organizacion, circunscripcion, comision
            )

        def to_text(data: dict) -> str:
            lines = [
                f"Asambleístas (Observatorio Legislativo, FCD): {data['total']}",
                "Por bancada: " + ", ".join(f"{k} {v}" for k, v in data["por_bancada"].items()),
                "Por género: " + ", ".join(f"{k} {v}" for k, v in data["por_genero"].items()),
                "",
            ]
            for a in data["asambleistas"]:
                lugar = ", ".join(a["circunscripcion"]) or a["tipo_circunscripcion"] or "s/d"
                comisiones = "; ".join(a["comisiones"]) or "s/d"
                lines.append(
                    f"- {a['asambleista']} [{a['organizacion_politica']}; {a['bancada']}] "
                    f"{lugar}. Comisión: {comisiones}. Suplente: {a['suplente'] or 's/d'}"
                )
            lines.append("")
            lines.extend(f"Nota: {n}" for n in data["notas"])
            return "\n".join(lines)

        return render_structured(result, format, text_builder=to_text)
