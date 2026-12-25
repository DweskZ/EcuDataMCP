import json
from typing import Annotated, Literal

from mcp.server.mcpserver import MCPServer
from mcp.types import CallToolResult

from helpers.format_out import render_structured
from helpers.logging import log_tool
from helpers.result_types import ResultadoTabla
from helpers.sources import observatorio_judicial_client
from helpers.tool_errors import tool_errors
from helpers.tool_meta import READ_ONLY


def register_get_observatorio_judicial_tool(mcp: MCPServer) -> None:
    @mcp.tool(
        title="Observatorio Judicial de FCD (datos históricos de justicia, 2009-2019)",
        description=(
            "Historical justice data from FCD's Observatorio Judicial (CC0, frozen in 2019): "
            "Corte Nacional caseload 2012-2019, dismissals of judges and staff 2009-2019, free "
            "legal-aid clinics, court-building accessibility, Judicatura staff. Without "
            "`dataset`, lists them."
        ),
        annotations=READ_ONLY,
    )
    @log_tool
    async def get_observatorio_judicial(
        dataset: observatorio_judicial_client.Dataset | None = None,
        provincia: str = "",
        anio: int | None = None,
        format: Literal["text", "json"] = "text",
    ) -> Annotated[CallToolResult, ResultadoTabla]:
        """
        The open-data API of the Observatorio Judicial of the Fundación
        Ciudadanía y Desarrollo (observatoriojudicial.ec), licence CC0. A
        historical snapshot: last modified in October 2019.

        Datasets: `movimiento_causas` (cases received, resolved and pending
        per chamber of the Corte Nacional de Justicia, 2012-2019),
        `destituciones` (dismissals of judges and judicial staff by province,
        year and ground, 2009-2019, with the total), `consultorios` (71 free
        legal-aid clinics with province, canton, lead lawyers and cases taken
        in 2019), `accesibilidad` (569 court buildings against 12
        accessibility criteria, 2015) and `servidores` (Consejo de la
        Judicatura staff, 2019). For current Judicatura data, use
        list_catalogo(fuente="judicatura").

        Args:
            dataset: One of the five; empty lists them.
            provincia: Province filter (destituciones, consultorios only;
                an error with the others).
            anio: Year filter (an error with consultorios, whose cases by
                year come in `patrocinios`).
            format: text | json
        """
        with tool_errors(
            "Error al consultar el Observatorio Judicial", labels={ValueError: "Error"}
        ):
            result = await observatorio_judicial_client.get_dataset(dataset or "", provincia, anio)

        def to_text(data: dict) -> str:
            if "datasets" in data:
                lines = ["Observatorio Judicial (FCD), datos abiertos (CC0, 2019):", ""]
                lines += [f"- {d['dataset']}: {d['descripcion']}" for d in data["datasets"]]
            else:
                lines = [f"{data['descripcion']} ({data['total']} filas)"]
                if "total_destituciones" in data:
                    lines.append(f"Total de destituciones: {data['total_destituciones']}")
                lines.append("")
                lines += [json.dumps(f, ensure_ascii=False) for f in data["filas"]]
            lines.append("")
            lines.extend(f"Nota: {n}" for n in data["notas"])
            return "\n".join(lines)

        return render_structured(result, format, text_builder=to_text)
