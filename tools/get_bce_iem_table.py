import logging
from typing import Annotated, Literal

from mcp.server.mcpserver import MCPServer
from mcp.types import CallToolResult

from helpers.format_out import render_structured
from helpers.logging import MAIN_LOGGER_NAME, log_tool
from helpers.response_contract import with_response_metadata
from helpers.result_types import ResultadoTabla
from helpers.sources import bce_iem_client
from helpers.tool_errors import tool_errors
from helpers.tool_meta import READ_ONLY

logger = logging.getLogger(MAIN_LOGGER_NAME)


def register_get_bce_iem_table_tool(mcp: MCPServer) -> None:
    @mcp.tool(
        title="Ver una tabla del boletín IEM del BCE",
        description=(
            "One IEM XLSX table (table_id from search_bce_iem): date-filterable "
            "series for the standard layout, a faithful preview otherwise. "
            "boletin_numero selects a past bulletin."
        ),
        annotations=READ_ONLY,
    )
    @log_tool
    async def get_bce_iem_table(
        table_id: str,
        desde: str = "",
        hasta: str = "",
        boletin_numero: int = 0,
        rows: int = 20,
        format: Literal["text", "json"] = "text",
    ) -> Annotated[CallToolResult, ResultadoTabla]:
        """Inspect one official XLSX table from the latest BCE IEM bulletin.

        Get table_id from search_bce_iem. Tables with the common BCE layout
        (periods across columns and variables down rows) return structured,
        date-filterable series. Other layouts return a faithful preview
        rather than silently guessing columns. One-observation-per-row tables
        (formato "tabla_larga") flatten merged multi-row headers into one name
        per column ("TOTAL NACIONAL — Confianza del Consumidor"), carry the
        year down the month rows and merge year + month into a single
        "Período" ("2024-01", "2024" for annual rows, "2022 Enero - Marzo" for
        quarters); "Bloque" names the banner a row sits under (e.g.
        "Porcentaje del PIB"), is empty for rows under none, and starts with
        "Sin confirmar:" when the sheet does not settle it. Monthly tables
        whose years sit above a row of months return one "YYYY-MM" period per
        month. In the series formats, a block's "unidad" is the banner above
        those series: a unit or a section name. unidad_tabla is the unit line
        printed under the sheet's title ("Miles de USD"), null when the sheet
        states none; encabezado_hoja has every line above the table. Footnotes
        are not returned. aviso_periodos reports rows left out because their
        period could not be read, or a preview desde/hasta did not filter. Always includes the BCE file
        and bulletin URLs for verification. Pass boletin_numero to retrieve
        a historical version returned by search_bce_iem(historico=true).

        Args:
            table_id: A table_id from search_bce_iem.
            desde: Earliest period to include, as YYYY, YYYY-MM or a month-year
                label.
            hasta: Latest period to include, same formats as desde.
            boletin_numero: Past bulletin number from
                search_bce_iem(historico=true); 0 means the latest.
            rows: Max rows returned (1-100, default 20).
            format: text | json
        """
        rows = min(max(rows, 1), 100)
        with tool_errors(
            f"Error al leer la tabla {table_id!r} del IEM del BCE",
            logger=logger,
            log=("get_bce_iem_table failed (table_id=%r)", table_id),
        ):
            result = await bce_iem_client.get_table(table_id, desde, hasta, rows, boletin_numero)

        def to_text(data: dict) -> str:
            table = data["tabla"]
            parts = [
                table["titulo"],
                f"table_id: {table['table_id']}",
                f"Fuente: {table['url']}",
                f"SHA-256: {table['sha256']}",
            ]
            if data.get("aviso_boletin"):
                parts.append("Aviso: " + data["aviso_boletin"])
            if data.get("aviso_periodos"):
                parts.append("Aviso: " + data["aviso_periodos"])
            if data["formato"] != "vista":
                parts.append(
                    "Unidad (según la hoja): "
                    + (
                        data.get("unidad_tabla")
                        or "no declarada bajo el título; confírmala en los encabezados o "
                        "en el archivo antes de citar cifras"
                    )
                )
                if not data.get("unidad_tabla") and data.get("encabezado_hoja"):
                    parts.append("Encabezado de la hoja: " + " / ".join(data["encabezado_hoja"]))
            parts.append("")
            if data["formato"] in {"series_ancho", "series_matriz"}:
                parts.append("Períodos: " + ", ".join(data["periodos"]))
                if data["formato"] == "series_matriz":
                    parts.append(
                        "Columnas descriptivas: " + " | ".join(data["columnas_descriptivas"])
                    )
                parts.append("")
                for block in data["bloques"]:
                    parts.append(block["unidad"])
                    for series in block["series"]:
                        values = " | ".join(
                            f"{period}: {value}" for period, value in series["valores"].items()
                        )
                        parts.append(f"{series['nombre']}: {values}")
                    if block["truncada"]:
                        parts.append("[Series adicionales no mostradas]")
                    parts.append("")
                return "\n".join(parts)

            if data["formato"] == "tabla_larga":
                parts.append(" | ".join(data["encabezados"]))
                for row in data["filas"]:
                    parts.append(" | ".join(row))
                if data["truncada"]:
                    parts.append(f"[Vista truncada: {data['filas_totales']} filas coincidentes]")
                return "\n".join(parts)

            for sheet in data["hojas"]:
                parts.append(f"Hoja: {sheet['nombre']}")
                for row in sheet["vista"]:
                    parts.append(" | ".join(row))
                if sheet.get("columnas_totales"):
                    parts.append(
                        f"[Vista truncada: {sheet['columnas_mostradas']} de "
                        f"{sheet['columnas_totales']} columnas; las demás están en el archivo]"
                    )
                elif sheet["truncada"]:
                    parts.append("[Vista truncada]")
                parts.append("")
            return "\n".join(parts)

        table = result["tabla"]
        result = with_response_metadata(
            result,
            source=result["source"],
            source_url=table["url"],
            freshness="archivo_oficial_del_boletin",
            schema_name="bce_iem_tabla_v1",
            schema_fields=[
                "tabla",
                "formato",
                "unidad_tabla",
                "periodos",
                "bloques",
                "encabezados",
                "filas",
                "hojas",
            ],
            published_at=(
                f"{table.get('boletin_anio')}-{table.get('boletin_mes'):02d}"
                if table.get("boletin_anio") and table.get("boletin_mes")
                else None
            ),
            cutoff=(", ".join(result.get("periodos") or []) or None),
        )
        return render_structured(result, format, text_builder=to_text)
