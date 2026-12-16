from typing import Annotated, Literal

from mcp.server.mcpserver import MCPServer
from mcp.types import CallToolResult

from helpers.format_out import render_structured
from helpers.logging import log_tool
from helpers.result_types import ResultadoBusqueda
from helpers.sources import ojo_al_concejo_client
from helpers.tool_errors import tool_errors
from helpers.tool_meta import READ_ONLY


def register_search_proyectos_concejo_tool(mcp: MCPServer) -> None:
    @mcp.tool(
        title="Proyectos de ordenanza y resolución de concejos municipales (Ojo al Concejo, FCD)",
        description=(
            "Ordinance and resolution bills of the Quito, Guayaquil and Cuenca councils from "
            "FCD's Ojo al Concejo (civil society, to 2025): name, sponsor, filing date and "
            "stage, by text, stage, sponsor or year."
        ),
        annotations=READ_ONLY,
    )
    @log_tool
    async def search_proyectos_concejo(
        ciudad: ojo_al_concejo_client.Ciudad = "quito",
        tipo: ojo_al_concejo_client.Tipo = "ordenanza",
        query: str = "",
        estado: str = "",
        proponente: str = "",
        anio: int | None = None,
        limit: int = 20,
        offset: int = 0,
        format: Literal["text", "json"] = "text",
    ) -> Annotated[CallToolResult, ResultadoBusqueda]:
        """
        Bills handled by the municipal councils of Quito, Guayaquil and Cuenca
        as recorded by Ojo al Concejo, an observatory of the Fundación
        Ciudadanía y Desarrollo (ojoalconcejo.org): name, longer name when
        FCD has one, sponsor (proponente), filing date and stage (iniciativa,
        informe para primer o segundo debate, sanción u observación del
        alcalde, promulgación y publicación), with counts by stage.

        Civil-society data; the councils' records are the primary source.
        The site stopped updating in May 2025. Quito is the most complete
        (199 ordinances filed 2023-05 to 2025-04, 97 resolutions); Guayaquil
        (70) and Cuenca (15) have ordinances only, mostly undated. The stage
        is the last one FCD recorded, not necessarily today's.

        Args:
            ciudad: quito | guayaquil | cuenca
            tipo: ordenanza | resolucion
            query: Text in the bill's name, e.g. "tránsito", "patrimonio".
            estado: Stage, e.g. "primer debate", "promulgación".
            proponente: Sponsoring council member, e.g. "Analía Ledesma".
            anio: Filing year.
            limit: Bills per page (max 100).
            offset: Bills to skip.
            format: text | json
        """
        with tool_errors("Error al consultar Ojo al Concejo", labels={ValueError: "Error"}):
            result = await ojo_al_concejo_client.search_proyectos(
                ciudad, tipo, query, estado, proponente, anio, limit, offset
            )

        def to_text(data: dict) -> str:
            cobertura = data.get("cobertura") or {}
            rango = (
                f"{cobertura.get('desde')} a {cobertura.get('hasta')}"
                if cobertura
                else "sin fechas"
            )
            lines = [
                (
                    f"Ojo al Concejo (FCD), {data['ciudad']}, proyectos de {data['tipo']}: "
                    f"{data['total']} de {data['proyectos_en_el_archivo']} ({data['con_fecha']} con "
                    f"fecha, {rango})"
                ),
                "Por estado: " + ", ".join(f"{k} {v}" for k, v in data["por_estado"].items()),
                "",
            ]
            for p in data["proyectos"]:
                quien = f" · {p['proponente']}" if p["proponente"] else ""
                lines.append(
                    f"- {p['fecha_presentacion'] or 's/f'}{quien}: {p['nombre']} [{p['estado'] or 's/d'}]"
                )
            lines += ["", f"Fuente: {data['url_fuente']}"]
            lines.extend(f"Nota: {n}" for n in data["notas"])
            return "\n".join(lines)

        return render_structured(result, format, text_builder=to_text)
