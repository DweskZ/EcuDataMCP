from typing import Annotated, Literal

from mcp.server.mcpserver import MCPServer
from mcp.types import CallToolResult

from helpers.format_out import render_structured
from helpers.logging import log_tool
from helpers.result_types import ResultadoArchivos
from helpers.sources import mef_proforma_client
from helpers.tool_errors import tool_errors
from helpers.tool_meta import READ_ONLY


def _to_text(data: dict) -> str:
    parts = [f"Proforma del Presupuesto General del Estado {data['anio']}", data["nota"], ""]
    parts += [
        f"Envío {e['envio']}: {e['documentos']} documentos, {e['url']}" for e in data["envios"]
    ]
    parts += [
        f"Presupuesto prorrogado, no es una proforma: {p['envio']}, {p['url']}"
        for p in data["presupuesto_prorrogado"]
    ]
    group = None
    for archivo in data["archivos"]:
        if group != (group := (archivo["envio"], archivo["seccion"])):
            parts += ["", f"{archivo['envio']} | {archivo['seccion'] or 'Sin sección'}"]
        url = archivo["url"] or "(enlace roto en la página del ministerio)"
        parts.append(f"- {archivo['titulo']}: {url}")
    if not data["archivos"]:
        parts += ["", "Ningún documento de ese año coincide con la búsqueda."]
    anios = data["anios_disponibles"]
    parts += ["", f"Años publicados: {anios[0]} a {anios[-1]}. Fuente: {data['url_fuente']}"]
    return "\n".join(parts)


def register_get_proforma_pge_tool(mcp: MCPServer) -> None:
    @mcp.tool(
        title="Ver la proforma del Presupuesto General del Estado",
        description=(
            "Documents of the state budget proposal (proforma) sent to the Assembly for one "
            "year, 2012 on, with section (income, spending, investment plan, annexes) and "
            "direct link. It is the submitted proposal, not the approved or codified budget."
        ),
        annotations=READ_ONLY,
    )
    @log_tool
    async def get_proforma_pge(
        anio: int | None = None,
        query: str = "",
        format: Literal["text", "json"] = "text",
    ) -> Annotated[CallToolResult, ResultadoArchivos]:
        """
        List the documents of one year's proforma of the Presupuesto General del
        Estado, as published by the finance ministry. Read one with read_pdf(url).

        Titles repeat between sections ("Por Entidad" is in both INGRESOS and
        GASTOS), so check `seccion`. A year may have two submissions (`envio`):
        2019 and 2020 were sent again in December.

        Args:
            anio: Fiscal year of the budget, not the year it was sent. Default:
                the newest published.
            query: Words to find in the title, section or submission, e.g.
                "gastos por entidad" or "subsidios".
            format: text | json
        """
        with tool_errors("Error al consultar la proforma del PGE", raw=(ValueError,)):
            result = await mef_proforma_client.get_proforma(anio=anio, query=query)
        return render_structured(result, format, text_builder=_to_text)
