from typing import Annotated, Literal

from mcp.server.mcpserver import MCPServer
from mcp.types import CallToolResult

from helpers.format_out import render_structured
from helpers.logging import log_tool
from helpers.result_types import ResultadoBusqueda
from helpers.sources import cepalstat_client
from helpers.tool_errors import tool_errors
from helpers.tool_meta import READ_ONLY


def register_search_cepalstat_indicadores_tool(mcp: MCPServer) -> None:
    @mcp.tool(
        title="Buscar indicadores en CEPALSTAT",
        description=(
            "Search CEPALSTAT's 2,059 regional indicators (demographic, economic, "
            "environmental, SDG). Next: get_cepalstat_indicador for Ecuador's "
            "values."
        ),
        annotations=READ_ONLY,
    )
    @log_tool
    async def search_cepalstat_indicadores(
        query: str = "",
        lang: Literal["es", "en"] = "es",
        format: Literal["text", "json"] = "text",
    ) -> Annotated[CallToolResult, ResultadoBusqueda]:
        """
        Search CEPALSTAT (CEPAL/ECLAC's public statistics API,
        api-cepalstat.cepal.org) for an indicator by name — 2,059
        indicators across Demográficos y sociales, Económicos,
        Ambientales, and Temas transversales (incluye los ODS).

        NOT an Ecuador-only source: CEPALSTAT is CEPAL's regional catalog
        for all of Latin America and the Caribbean. Use this to find the
        indicator_id, then get_cepalstat_indicador to fetch Ecuador's
        observations specifically.

        Typical workflow: search_cepalstat_indicadores → get_cepalstat_indicador

        Args:
            query: Free text matched (accent-insensitive) against the
                indicator's name or its thematic-area breadcrumb, e.g.
                "poblacion", "pobreza", "comercio exterior", or "principales" for the
                main comparison indicators. Empty returns
                the full catalog (large — prefer a query).
            lang: "es" (default) or "en"
            format: text | json
        """
        with tool_errors("Error al buscar indicadores en CEPALSTAT"):
            result = await cepalstat_client.search_indicadores(query=query, lang=lang)

        def to_text(data: dict) -> str:
            indicadores = data.get("indicadores") or []
            parts = [
                (
                    f"CEPALSTAT — {data['total']} indicador(es) de {data['total_catalogo']} "
                    "en el catálogo"
                ),
                "",
            ]
            if not indicadores:
                parts.append("Sin resultados.")
                return "\n".join(parts)
            for i, ind in enumerate(indicadores[:50], 1):
                parts.append(f"{i}. {ind['nombre']} (indicator_id={ind['indicator_id']})")
                parts.append(f"   Área: {ind['area']}")
                if ind.get("limitacion"):
                    parts.append(f"   Limitación: {ind['limitacion']}")
            if len(indicadores) > 50:
                parts.append(
                    f"... y {len(indicadores) - 50} más (usa format=json para verlos todos)"
                )
            return "\n".join(parts)

        return render_structured(result, format, text_builder=to_text)
