from typing import Annotated, Literal

from mcp.server.mcpserver import MCPServer
from mcp.types import CallToolResult

from helpers.ecuador_time import today_ecuador
from helpers.format_out import render_structured
from helpers.logging import log_tool
from helpers.result_types import ResultadoSerie
from helpers.sources import bce_client
from helpers.text_utils import month_number
from helpers.tool_errors import tool_errors, unrecognised_page
from helpers.tool_meta import READ_ONLY

# BCEData 4.2.2. Group 65 ("salario nominal promedio") is not the SBU: it adds
# the monthly average of the 13th and 14th salaries.
_ID_GRUPO = 64
_SERIE = "Remuneraciones Unificadas"

# Shown only until the BCE series reaches the year. Checked 2026-12-26: the
# ministerial agreement was not in the Registro Oficial search or on trabajo.gob.ec.
_ANUNCIADO = {
    "anio": 2027,
    "valor_usd": 500,
    "vigente_desde": "2027-01",
    "estado": (
        "Dispuesto por el Decreto Ejecutivo 538 (Registro Oficial 419, tercer suplemento). "
        "Al 2026-12-26 no se encontró publicado el acuerdo ministerial que lo fija; "
        "confírmalo en trabajo.gob.ec antes de citarlo como vigente."
    ),
    "url": "https://www.registroficial.gob.ec/tercer-suplemento-no-419/",
}


def _filas(valores: dict, url_grid: str) -> list[dict]:
    """One row per year, plus another if the wage changed within the year."""
    filas: list[dict] = []
    for periodo, valor in valores.items():
        if valor is None:
            continue
        mes, anio = periodo.split()
        if filas and filas[-1]["anio"] == int(anio) and filas[-1]["valor_usd"] == valor:
            continue
        desde = f"{anio}-{month_number(mes):02d}"
        filas.append(
            {
                "anio": int(anio),
                "valor_usd": valor,
                "vigente_desde": desde,
                "url": (
                    f"{url_grid}?id_grupo={_ID_GRUPO}&frecuencia=Mensual&unidad=USD"
                    f"&desde={desde}&hasta={desde}"
                ),
            }
        )
    return filas


def register_get_salario_basico_tool(mcp: MCPServer) -> None:
    @mcp.tool(
        title="Ver el salario básico unificado (SBU)",
        description=(
            "Ecuador's national minimum wage (salario básico unificado, SBU) in USD per "
            "month, by year since 2005, with the month it took effect and a source link. "
            "For minimum wages by sector: search_archivos(fuente='salarios')."
        ),
        annotations=READ_ONLY,
    )
    @log_tool
    async def get_salario_basico(
        anio: int = 0,
        format: Literal["text", "json"] = "text",
    ) -> Annotated[CallToolResult, ResultadoSerie]:
        """
        Salario básico unificado (SBU) of private-sector workers, by year.

        Read from the BCE's monthly series (BCEData group 64), which starts in
        2005 and cites the Ministerio del Trabajo. The 13th and 14th salaries
        are not included. A year the series does not hold yet is reported in
        `aviso`; a wage decreed for it but not in the series goes in
        `anunciado`, never among the yearly figures.

        Args:
            anio: One year; 0 (default) returns every year.
            format: text | json
        """
        with tool_errors("Error al consultar el salario básico en el BCE"):
            serie = await bce_client.get_indicador(
                id_grupo=_ID_GRUPO, frecuencia="Mensual", unidad="USD"
            )
            valores: dict[str, float | None] = next(
                (s["valores"] for s in serie.get("series", []) if s["label"] == _SERIE), {}
            )
            filas = _filas(valores, serie.get("url_fuente", ""))
            if not filas:
                raise unrecognised_page(f"El grupo {_ID_GRUPO} de BCEData no trae '{_SERIE}'")

        primero, ultimo = filas[0]["anio"], filas[-1]["anio"]
        result = {
            "source": serie["source"],
            "url_fuente": serie["url_fuente"],
            "consultado_en": serie["consultado_en"],
            "unidad": "USD por mes",
            "desde": serie["desde"],
            "hasta": serie["hasta"],
            "salarios": [f for f in filas if anio in (0, f["anio"])],
        }
        buscado = anio or today_ecuador().year
        if not primero <= buscado <= ultimo:
            result["aviso"] = (
                f"La serie del BCE no trae {buscado}: va de {serie['desde']} a {serie['hasta']}."
            )
        if ultimo < _ANUNCIADO["anio"] and anio in (0, _ANUNCIADO["anio"]):
            result["anunciado"] = _ANUNCIADO

        def to_text(data: dict) -> str:
            parts = ["Salario básico unificado (SBU), USD por mes", ""]
            for fila in data["salarios"]:
                parts.append(
                    f"- {fila['anio']}: USD {fila['valor_usd']} "
                    f"(desde {fila['vigente_desde']}) {fila['url']}"
                )
            if data.get("aviso"):
                parts.append(f"Aviso: {data['aviso']}")
            if data.get("anunciado"):
                a = data["anunciado"]
                parts.append(
                    f"Anunciado para {a['anio']}, fuera de la serie: USD {a['valor_usd']} "
                    f"(desde {a['vigente_desde']}). {a['estado']} {a['url']}"
                )
            parts += ["", f"Fuente: {data['source']}, datos de {data['desde']} a {data['hasta']}"]
            return "\n".join(parts)

        return render_structured(result, format, text_builder=to_text)
