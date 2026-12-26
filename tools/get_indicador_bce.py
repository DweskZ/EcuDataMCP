import logging
from typing import Annotated, Literal

from mcp.server.mcpserver import MCPServer
from mcp.types import CallToolResult

from helpers.format_out import cap_rows, max_response_bytes, render_structured
from helpers.logging import MAIN_LOGGER_NAME, log_tool
from helpers.result_types import ResultadoSerie
from helpers.sources import bce_client
from helpers.tool_errors import tool_errors
from helpers.tool_meta import READ_ONLY

logger = logging.getLogger(MAIN_LOGGER_NAME)


def register_get_indicador_bce_tool(mcp: MCPServer) -> None:
    @mcp.tool(
        title="Ver serie de un indicador BCEData",
        description=(
            "Time series of one BCEData group (id_grupo from "
            "search_indicadores_bce), with optional YYYY-MM range, frequency and "
            "unit."
        ),
        annotations=READ_ONLY,
    )
    @log_tool
    async def get_indicador_bce(
        id_grupo: int,
        desde: str = "",
        hasta: str = "",
        frecuencia: Literal["", "Semanal", "Mensual", "Trimestral", "Anual"] = "",
        unidad: str = "",
        format: Literal["text", "json"] = "text",
    ) -> Annotated[CallToolResult, ResultadoSerie]:
        """
        Time series data for one Banco Central del Ecuador (BCE) indicator group.

        Use search_indicadores_bce first to find the id_grupo. Frequency
        and unit vary by group (e.g. "Mensual"/"Millones de USD" for money
        supply, "Trimestral"/"Porcentaje" for GDP growth) — omit them to
        get the group's default, or check the error message for the valid
        options if you guess wrong.

        Args:
            id_grupo: The group id from search_indicadores_bce.
            desde: Start period as YYYY-MM. Defaults to the earliest
                available period for the chosen frequency.
            hasta: End period as YYYY-MM. Defaults to the latest available
                period for the chosen frequency.
            frecuencia: Semanal | Mensual | Trimestral | Anual. Defaults to
                the group's first available frequency.
            unidad: Varies by group (e.g. "Millones de USD", "Indice",
                "Porcentaje"). Defaults to the first one available for the
                chosen frequency.
            format: text | json

        A group can hold over 100 series. When they do not fit in one
        response, series_omitidas names the ones left out: ask again with a
        shorter desde/hasta to get them all.
        """
        with tool_errors(
            "Error al consultar el indicador del BCE",
            logger=logger,
            log=("get_indicador_bce failed (id_grupo=%r)", id_grupo),
        ):
            result = await bce_client.get_indicador(
                id_grupo=id_grupo,
                desde=desde,
                hasta=hasta,
                frecuencia=frecuencia,
                unidad=unidad,
            )

        if result.get("error"):
            # Legitimate low-confidence/no-match result (caller can retry with
            # a different id_grupo/frecuencia), not an execution failure.
            return render_structured(
                result,
                format,
                text_builder=lambda d: (
                    f"No hay datos para el id_grupo {d['id_grupo']}"
                    + (f" en frecuencia {d['frecuencia']}" if d.get("frecuencia") else "")
                    + ". Prueba search_indicadores_bce para confirmar el id_grupo."
                ),
            )

        completo = result
        result = cap_rows(
            completo,
            "series",
            max_response_bytes(),
            hint="acotar desde/hasta (por ejemplo, un año a la vez)",
        )
        if result is not completo:
            result["series_omitidas"] = [
                f"{s.get('label')}" + (f" ({s['ruta']})" if s.get("ruta") else "")
                for s in completo["series"][len(result["series"]) :]
            ]

        def to_text(data: dict) -> str:
            periodos = data.get("periodos") or []
            series = data.get("series") or []
            parts = [
                f"{data.get('grupo')} (id_grupo {data.get('id_grupo')})",
                f"Frecuencia: {data.get('frecuencia')}  ·  Unidad: {data.get('unidad')}",
                (
                    f"Período: {data.get('desde')} a {data.get('hasta')}"
                    f" ({len(periodos)} datos por serie)"
                ),
                "",
            ]
            if not series:
                parts.append("Sin series de datos.")
                return "\n".join(parts)
            for s in series:
                parts.append(f"{s.get('label')}" + (f" ({s['ruta']})" if s.get("ruta") else ""))
                valores = s.get("valores") or {}
                if valores and periodos:
                    primero, ultimo = periodos[0], periodos[-1]
                    parts.append(
                        f"   {primero}: {valores.get(primero)}  →  {ultimo}: {valores.get(ultimo)}"
                    )
                parts.append("")
            if data.get("series_omitidas"):
                parts.append("Series omitidas: " + "; ".join(data["series_omitidas"]))
            return "\n".join(parts)

        return render_structured(result, format, text_builder=to_text)
