from typing import Annotated, Literal

from mcp.server.mcpserver import MCPServer
from mcp.types import CallToolResult

from helpers.format_out import render_structured
from helpers.logging import log_tool
from helpers.result_types import ResultadoTabla
from helpers.sources import arconel_anda_client
from helpers.tool_errors import tool_errors
from helpers.tool_meta import READ_ONLY

Archivo = Literal[
    "cobertura",
    "redes_media_tension",
    "luminarias",
    "redes_secundarias",
    "acometidas",
    "medidores",
    "energia_producida",
    "balance_produccion",
    "energia_vendida",
    "facturacion_regulados",
    "facturacion_no_regulados",
    "energia_comprada",
    "perdidas",
    "balance_energia",
    "facturacion_historica",
    "hoja4",
    "hoja5",
    "hoja6",
    "fact_total",
]


def register_get_estadistica_electrica_tool(mcp: MCPServer) -> None:
    @mcp.tool(
        title="Estadística del Sector Eléctrico (ARCONEL)",
        description=(
            "ARCONEL's 2012-2024 electricity statistics by distributor and month: customers, "
            "losses, energy balance, billing, networks, generation (INEC ANDA). ANDA's 2013 "
            "and 2014 are the 2012 files; some others are damaged or incomplete: read the "
            "ADVERTENCIA notes. Without `archivo`, lists them."
        ),
        annotations=READ_ONLY,
    )
    @log_tool
    async def get_estadistica_electrica(
        archivo: Archivo | None = None,
        empresa: str = "",
        provincia: str = "",
        canton: str = "",
        parroquia: str = "",
        mes: str = "",
        limit: int = 50,
        offset: int = 0,
        format: Literal["text", "json"] = "text",
        anio: int = 2024,
    ) -> Annotated[CallToolResult, ResultadoTabla]:
        """
        Rows of ARCONEL's "Estadística del Sector Eléctrico Ecuatoriano"
        (2012-2024), the 14 distributor and generator forms published in INEC's
        ANDA: coverage (customers by company, province, canton, parish, month
        and urban/rural area), medium-voltage and secondary networks, street
        lights, service connections, meters, energy produced, sold and bought,
        billing to regulated and unregulated customers, losses and the monthly
        energy balance, monthly by distributor. In 2015, 2017, 2018 and 2019
        some files only have December.

        `filas` holds the detail rows; published totals and subtotals come
        apart in `filas_totales`, so do not add the two.

        Values are served as ANDA publishes them; damaged, mislabelled or
        incomplete files carry ADVERTENCIA notes. ANDA's 2013 and 2014 catalogs
        repeat the 2012 files: for real 2013 or 2014 figures use
        get_arconel_reporte, or the annual books in
        get_archivo_seccion(seccion="estadistica"). 2016 also has the extra
        sheets of its billing workbook: `facturacion_historica`, `hoja5`,
        `fact_total`, `hoja4` and `hoja6`.

        `cobertura` is the only file below distributor level: filter by
        `parroquia` or `canton` there. EEQ's concession area is not the
        Distrito Metropolitano de Quito: with `empresa="quito"` the file also
        has parishes of Mejía, Cayambe, Rumiñahui and others; filter
        `canton="distrito metropolitano de quito"` for the DMQ.

        Column headers say "Suma de ..."; some carry the unit in parentheses
        (e.g. "(MWh)"), the rest are in the catalog's Plan de tabulados.
        Empty cells are null, not 0. Text filters ignore case and accents and
        match "contains"; a filter on a column the file lacks is an error.
        Listing the files goes through ANDA's one-click research-use terms, as
        download_anda_microdata does.

        Args:
            archivo: One of the files. Empty lists them.
            empresa: Distributor, e.g. "quito", "centro sur", "cnel-guayas".
            provincia: Province (cobertura, luminarias).
            canton: Canton (cobertura, luminarias).
            parroquia: Parish (cobertura only).
            mes: Month: "ene", "enero", 1-12 or "2024-01"; anything else is an error.
            anio: 2012 to 2024 (default).
            limit: Rows per page (default 50, max 500).
            offset: Rows to skip.
            format: text | json
        """
        with tool_errors(
            "Error al leer la estadística eléctrica de ARCONEL", labels={ValueError: "Error"}
        ):
            if archivo is None:
                result = arconel_anda_client.list_archivos(anio)
            else:
                result = await arconel_anda_client.query_archivo(
                    archivo,
                    empresa=empresa,
                    provincia=provincia,
                    canton=canton,
                    parroquia=parroquia,
                    mes=mes,
                    limit=max(1, min(limit, 500)),
                    offset=max(0, offset),
                    anio=anio,
                )

        def to_text(data: dict) -> str:
            if "archivos" in data:
                lines = [f"{data['fuente']} — {data['total']} archivos ({data['anio']}):", ""]
                lines += [
                    f"- {a['archivo']} ({a['formulario']}): {a['contenido']}"
                    for a in data["archivos"]
                ]
                lines += ["", f"Fuente: {data['url_fuente']}"]
                return "\n".join(lines)
            lines = [
                f"{data['archivo']} ({data['formulario']}) — {data['contenido']}",
                f"{data['total']} fila(s); mostrando {len(data['filas'])} desde {data['offset']}",
                *(n for n in data["notas"] if n.startswith("ADVERTENCIA")),
                "",
                " | ".join(data["columnas"]),
            ]
            for fila in data["filas"]:
                lines.append(" | ".join("" if v is None else str(v) for v in fila))
            if data["total_filas_totales"]:
                lines += [
                    "",
                    f"Totales publicados ({data['total_filas_totales']}), no sumar con lo anterior:",
                ]
                lines += [
                    " | ".join("" if v is None else str(v) for v in fila)
                    for fila in data["filas_totales"]
                ]
            lines.append("")
            lines.extend(
                f"Nota: {nota}" for nota in data["notas"] if not nota.startswith("ADVERTENCIA")
            )
            lines.append(f"Fuente: {data['url_fuente']}")
            return "\n".join(lines)

        return render_structured(result, format, text_builder=to_text)
