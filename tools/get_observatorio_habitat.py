from typing import Annotated, Literal

from mcp.server.mcpserver import MCPServer
from mcp.types import CallToolResult

from helpers.format_out import render_structured
from helpers.logging import log_tool
from helpers.result_types import ResultadoSerie
from helpers.sources import observatorio_habitat_client
from helpers.tool_errors import tool_errors
from helpers.tool_meta import READ_ONLY


def register_get_observatorio_habitat_tool(mcp: MCPServer) -> None:
    @mcp.tool(
        title="Indicadores del Observatorio del Hábitat de Quito",
        description=(
            "Housing, services, income and urban-growth series for the Distrito "
            "Metropolitano de Quito vs Ecuador (15 indicators, 2019-2025, ENEMDU with "
            "standard errors). Without `indicador`, lists them."
        ),
        annotations=READ_ONLY,
    )
    @log_tool
    async def get_observatorio_habitat(
        indicador: str = "",
        anio_desde: int | None = None,
        anio_hasta: int | None = None,
        categoria: str = "",
        format: Literal["text", "json"] = "text",
    ) -> Annotated[CallToolResult, ResultadoSerie]:
        """
        Series from the Observatorio del Hábitat de Quito
        (geoquito.quito.gob.ec/observatorio_habitat), edition Anual 2025: a
        zip of 15 small CSVs, one per indicator, comparing Quito (cantón
        1701, the DMQ) with Ecuador. Housing deficit (DH_01, DH_02),
        overcrowding (DH_03), tenure (AT_01), basic services (SB_01), sewerage
        (SB_02), garbage collection (SB_03), households (CT_01), population
        (CT_02), household income (IN_01), new-housing starts (ED_01, ED_02),
        urban footprint and expansion (MU_01, MU_02) and green cover in parks
        (EP_01).

        Most indicators come from the INEC's ENEMDU household survey (2019 and
        2021-2025; there is no 2020 ENEMDU) and carry `se_*` (standard error)
        and `cv_*` (coefficient of variation, %), computed with the survey
        design. Keep them when quoting a figure: a Quito estimate with a high
        cv is imprecise. Urban and rural are the survey's areas, not the
        DMQ's parishes; there is no parish breakdown. An empty cell is
        returned as null (not published), never 0.

        Without `indicador` it lists the 15 codes with name, unit, primary
        source, years and the PDF methodological sheet of each.

        Args:
            indicador: Code such as "SB_02". Empty lists all.
            anio_desde: First year to return.
            anio_hasta: Last year to return.
            categoria: Filter rows by category code or label, e.g. "alcantarillado".
            format: text | json
        """
        with tool_errors(
            "Error al obtener el Observatorio del Hábitat", labels={ValueError: "Error"}
        ):
            if indicador.strip():
                result = await observatorio_habitat_client.get_indicador(
                    indicador, anio_desde, anio_hasta, categoria
                )
            else:
                result = await observatorio_habitat_client.list_indicadores()

        def to_text(data: dict) -> str:
            if "indicadores" in data:
                lines = [
                    f"Observatorio del Hábitat de Quito — edición {data['edicion']}",
                    f"{data['total']} indicadores (pasa `indicador` para ver la serie):",
                    "",
                ]
                for item in data["indicadores"]:
                    anios = item["anios"]
                    rango = f"{anios[0]}-{anios[-1]}" if anios else "s/d"
                    lines.append(
                        f"- {item['codigo']} {item['nombre']} [{item['unidad']}] "
                        f"{rango}, fuente: {item['fuente_primaria']}"
                    )
                lines.append("")
                lines.append(f"Fuente: {data['url_fuente']}")
                return "\n".join(lines)
            lines = [
                f"{data['codigo']} — {data['nombre']} [{data['unidad']}]",
                f"Fuente primaria: {data['fuente_primaria']}. Ficha: {data['ficha_url']}",
                f"{data['total']} fila(s)",
                "",
                " | ".join(data["columnas"]),
            ]
            for fila in data["filas"]:
                lines.append(
                    " | ".join(
                        "" if fila.get(c) is None else str(fila[c]) for c in data["columnas"]
                    )
                )
            lines.append("")
            lines.extend(f"Nota: {nota}" for nota in data["notas"])
            return "\n".join(lines)

        return render_structured(result, format, text_builder=to_text)
