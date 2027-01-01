from typing import Annotated, Literal

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import CallToolResult

from helpers.format_out import render_structured
from helpers.logging import log_tool
from helpers.result_types import ResultadoSerie
from helpers.sources import sut_powerbi_client
from helpers.tool_meta import READ_ONLY

_TEXT_ROW_CAP = 200


def register_query_sut_indicador_tool(mcp: MCPServer) -> None:
    @mcp.tool(
        title="Consultar datos de un tablero del SUT, la Judicatura, la CFN, el IESS o el PND",
        description="Live query of one SUT, Judicatura, CFN, IESS (monthly affiliates) or PND (development plan) dashboard's data model (fuente): choose campos, optional equality filtros (plain columns only) and a row limite. Take the indicador from list_catalogo(fuente) and its valid campos from get_sut_indicador_schema.",
        annotations=READ_ONLY,
    )
    @log_tool
    async def query_sut_indicador(
        indicador: str,
        campos: list[str],
        filtros: dict[str, str] | None = None,
        limite: int = 500,
        fuente: Literal["sut", "judicatura", "cfn", "iess", "pnd"] = "sut",
        format: Literal["text", "json"] = "text",
        periodo: Literal["", "mes", "anio"] = "",
    ) -> Annotated[CallToolResult, ResultadoSerie]:
        """
        Run a live query against one SUT Power BI dashboard's underlying
        data model — any combination of its fields, e.g. start date AND
        industry together for "contratos" (by CIIU industry, province,
        gender, contract status — none of this is in the
        ministerio-del-trabajo CKAN datasets, which are a single
        current-snapshot stock count with no time dimension). Its date,
        "public contratos.fecha_inicio_new", is daily: pass periodo="mes" or
        "anio" to get it added up. The first one, 2015-12-31, holds 3.45 million contracts
        (apparently all the earlier ones), and "Calendario_.Mes" merges the
        same month of every year.

        fuente="judicatura" queries the Consejo de la Judicatura dashboards
        (e.g. boletas by year: campos "CUB EST_CUB_BOLETAS.Periodo [Año]" and
        "CUB EST_CUB_BOLETAS.Contador [suma]").

        fuente="cfn" queries the Corporación Financiera Nacional report, e.g.
        guarantees by province: campos "Garantias FNG.nombre_provincia" and
        "Medidas FNG.Monto Garantizado (USD) [medida]". Combine fields of one
        table, or a column with a [medida]; some cross-table [suma]
        combinations come back without column names and raise an error.

        fuente="iess" queries the IESS active-affiliates dashboards, the most
        recent official count (monthly, up to the previous month):
        "afiliados_activos" with campos "CALENDARIO.Fecha" and
        "Medidas.Número Afiliados [medida]", or "afiliados_activos_cantonal"
        (monthly since 2018) with "CALENDARIO.Fecha [Año]", "CALENDARIO.Mes"
        and "Medidas.Número Afiiados [medida]". Always include those
        date fields: without them the measure would add up every month, so
        the query is rejected. The same happens with the CFN monthly
        statements without their "Periodo" and with
        "plan_nacional_desarrollo" without indicator, period and breakdown.

        fuente="pnd" queries the National Development Plan 2024-2025 viewer,
        national figures only: "metas_2024_2025" with "PND2024-2025.INDICADOR",
        "PND2024-2025.Periodo" and "PND2024-2025.Valor". "ods" holds the SDG
        indicators 2018-2025 (odsecuador.ec).

        If a measure has the same value on every row, the result carries an
        `aviso`: it is probably the grand total, repeated because the measure
        is not related to the other campos. The same goes for a total that
        repeats across one campo within each value of the others.

        Get valid campos from get_sut_indicador_schema(indicador) first —
        an unrecognized field name raises an error naming the tool to
        call instead of guessing. filtros only accepts plain-column
        fields (not "[medida]"/hierarchy-level fields) and matches exact
        text equality, e.g. {"public contratos.Estado contrato": "Vigente"}.

        Rows can run into the thousands for a wide breakdown (e.g. every
        month x every industry) — narrow with filtros or fewer campos
        rather than raising limite past what's actually needed; format
        "json" is exact but still subject to the same limite cap.

        Args:
            indicador: A key from list_catalogo(fuente=<fuente>).
            campos: Field labels exactly as returned by
                get_sut_indicador_schema.
            filtros: Optional {campo: valor} equality filters, plain
                columns only.
            limite: Row cap applied server-side by the query itself
                (clamped to 20000; the result carries truncado=true when
                the cap was reached).
            fuente: sut (default) | judicatura | cfn | iess | pnd
            format: text | json
            periodo: "mes" or "anio" adds up the daily dates of "contratos"
        """
        try:
            if periodo:
                result = await sut_powerbi_client.query_indicador_por_periodo(
                    indicador, campos, periodo, filtros=filtros, limite=limite, fuente=fuente
                )
            else:
                result = await sut_powerbi_client.query_indicador(
                    indicador, campos, filtros=filtros, limite=limite, fuente=fuente
                )
        except ValueError as e:
            raise ToolError(str(e)) from e
        except Exception as e:
            # httpx timeouts stringify to "", so name the exception type too;
            # without this a Power BI ReadTimeout reached the client as a bare
            # "Error executing tool query_sut_indicador".
            raise ToolError(
                f"Error al consultar el indicador en Power BI: {type(e).__name__} {e}".strip()
                + " (reintenta en unos minutos)"
            ) from e

        def to_text(data: dict) -> str:
            filas = data.get("filas") or []
            parts = [
                f"Indicador {data.get('fuente', 'sut')}: {data.get('nombre')}",
                f"{len(filas)} fila(s)",
                "",
            ]
            if not filas:
                parts.append("Sin resultados para esta combinación de campos/filtros.")
                if data.get("aviso"):
                    parts.append(data["aviso"])
                return "\n".join(parts)
            if data.get("aviso"):
                parts += [f"Aviso: {data['aviso']}", ""]
            shown = filas[:_TEXT_ROW_CAP]
            for row in shown:
                parts.append(" | ".join(f"{k}={v}" for k, v in row.items()))
            if len(filas) > _TEXT_ROW_CAP:
                parts.append(
                    f'... ({len(filas) - _TEXT_ROW_CAP} fila(s) más — usa format="json" '
                    "o acota con filtros/campos para verlas todas)"
                )
            if data.get("truncado"):
                parts.append(
                    f"Resultado truncado al límite de {data.get('limite')} filas: "
                    "acota con filtros o menos campos."
                )
            if data.get("nota"):
                parts += ["", f"Nota: {data['nota']}"]
            return "\n".join(parts)

        return render_structured(result, format, text_builder=to_text)
