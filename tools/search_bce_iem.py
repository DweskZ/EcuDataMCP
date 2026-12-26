import logging
from typing import Annotated, Literal

from mcp.server.mcpserver import MCPServer
from mcp.types import CallToolResult

from helpers.format_out import render_structured
from helpers.logging import MAIN_LOGGER_NAME, log_tool
from helpers.response_contract import with_response_metadata
from helpers.result_types import ResultadoBusqueda
from helpers.sources import bce_iem_client
from helpers.tool_errors import tool_errors
from helpers.tool_meta import READ_ONLY

logger = logging.getLogger(MAIN_LOGGER_NAME)


def register_search_bce_iem_tool(mcp: MCPServer) -> None:
    @mcp.tool(
        title="Buscar tablas del boletín IEM del BCE",
        description=(
            "Search the Excel tables of BCE's monthly IEM bulletin (trade by "
            "country, debt, fiscal, oil, GDP detail). historico=true searches past "
            "bulletins. Next: get_bce_iem_table."
        ),
        annotations=READ_ONLY,
    )
    @log_tool
    async def search_bce_iem(
        query: str = "",
        limit: int = 20,
        offset: int = 0,
        historico: bool = False,
        desde_anio: int = 0,
        hasta_anio: int = 0,
        format: Literal["text", "json"] = "text",
    ) -> Annotated[CallToolResult, ResultadoBusqueda]:
        """Search individual Excel tables in the BCE's latest IEM bulletin.

        Use this for detailed BCE tables not conveniently available through
        search_indicadores_bce/BCEData: trade by country, debt, public
        finance by government level, oil, GDP breakdowns, and more. It lists
        tables from the current monthly bulletin; use get_bce_iem_table with
        a returned table_id to inspect one official XLSX file. Set
        historico=true (or provide desde_anio/hasta_anio) to search across
        all matching monthly bulletin pages; this is slower on the first call
        because the archive pages must be read, and each call reads at most
        the 120 newest bulletins of the range (60 without years);
        boletines_omitidos says how many were left out, and
        boletines_fallidos lists the ones that could not be read.

        Args:
            query: Free text matched against table titles and sections
                (accent-insensitive). Empty lists every table.
            limit: Max tables returned (default 20).
            offset: Pagination offset over the matched set.
            historico: Also search past monthly bulletins, not just the latest.
            desde_anio: Earliest bulletin year to search (implies historico).
            hasta_anio: Latest bulletin year to search (implies historico).
            format: text | json
        """
        limit = min(max(limit, 1), 100)
        offset = max(offset, 0)
        with tool_errors(
            "Error al buscar tablas del IEM del BCE",
            logger=logger,
            log=("search_bce_iem failed (query=%r)", query),
        ):
            result = await bce_iem_client.search_tables(
                query,
                limit,
                offset,
                historico,
                desde_anio,
                hasta_anio,
            )

        def to_text(data: dict) -> str:
            bulletin = data["boletin"]
            tables = data["tablas"]
            parts = [
                f"BCE IEM — boletín {bulletin['numero']} ({bulletin['titulo']})",
                f"{data['total']} tabla(s) encontrada(s); mostrando {len(tables)}.",
                "",
            ]
            if data.get("fuentes_fallidas"):
                parts.insert(1, "Aviso: " + bce_iem_client.AVISO_BOLETIN_PARCIAL)
            if data.get("boletines_descubiertos"):
                parts.insert(
                    1,
                    (
                        f"Archivo descubierto: {data['boletines_descubiertos']} boletines; "
                        f"del No. {data.get('primer_boletin')} al No. "
                        f"{data.get('ultimo_boletin')}."
                    ),
                )
                if data.get("numeros_faltantes"):
                    parts.insert(
                        2,
                        "Números faltantes detectados: "
                        + ", ".join(map(str, data["numeros_faltantes"][:30]))
                        + ("…" if len(data["numeros_faltantes"]) > 30 else "."),
                    )
            if data.get("historico"):
                parts.insert(
                    1,
                    f"Búsqueda histórica: {data.get('boletines_consultados', '?')} boletines.",
                )
                if data.get("boletines_sin_tablas"):
                    parts.insert(
                        2,
                        f"Boletines omitidos sin XLSX individual: {data['boletines_sin_tablas']}.",
                    )
                if data.get("boletines_fallidos"):
                    fallidos = data["boletines_fallidos"]
                    parts.insert(
                        2,
                        f"⚠ No se pudieron leer {len(fallidos)} boletines: "
                        + ", ".join(f"No. {numero}" for numero in fallidos[:30])
                        + ("…" if len(fallidos) > 30 else "")
                        + ". Pueden tener versiones que faltan aquí; reintenta en unos minutos.",
                    )
            if data.get("boletines_omitidos"):
                parts.insert(
                    1,
                    f"⚠ Quedaron fuera los {data['boletines_omitidos']} boletines más antiguos "
                    "del rango. Usa desde_anio y hasta_anio para leerlos por partes.",
                )
            for index, table in enumerate(tables, 1):
                parts.extend(
                    [
                        f"{index}. {table['titulo']}",
                        f"   table_id: {table['table_id']}",
                        (
                            f"   boletines disponibles: {table['boletines_disponibles']}"
                            if table.get("boletines_disponibles")
                            else ""
                        ),
                        f"   {table['seccion']}" if table["seccion"] else "",
                        "",
                    ]
                )
            if not tables:
                parts.append("Sin resultados.")
            else:
                parts.append("Usa get_bce_iem_table(table_id=...) para leer una tabla.")
            return "\n".join(part for part in parts if part is not None)

        bulletin = result["boletin"]
        result = with_response_metadata(
            result,
            source=result["source"],
            source_url=result["url_fuente"],
            freshness="boletin_mensual",
            schema_name="bce_iem_catalogo_v1",
            schema_fields=["boletin", "total", "tablas", "historico"],
            consulted_at=result["catalogado_en"],
            published_at=f"{bulletin.get('anio')}-{bulletin.get('mes'):02d}"
            if bulletin.get("anio") and bulletin.get("mes")
            else None,
        )
        return render_structured(result, format, text_builder=to_text)
