from typing import Annotated, Literal

from mcp.server.mcpserver import MCPServer
from mcp.types import CallToolResult

from helpers.format_out import render_structured
from helpers.logging import log_tool
from helpers.result_types import ResultadoBusqueda
from helpers.sources import supercias_client
from helpers.tool_errors import tool_errors
from helpers.tool_meta import READ_ONLY


def register_search_companias_tool(mcp: MCPServer) -> None:
    @mcp.tool(
        title="Buscar compañías en el registro de Supercías",
        description=(
            "Search Supercías' registry of 226k+ companies by name or RUC: legal "
            "status, incorporation, representative, capital, CIIU, address. The "
            "first call may ask you to retry in 1-2 min while the export downloads."
        ),
        annotations=READ_ONLY,
    )
    @log_tool
    async def search_companias(
        query: str = "",
        provincia: str = "",
        situacion_legal: str = "",
        limit: int = 20,
        offset: int = 0,
        format: Literal["text", "json"] = "text",
    ) -> Annotated[CallToolResult, ResultadoBusqueda]:
        """
        Search Ecuador's company registry (Superintendencia de Compañías).

        Covers 226k+ companies with legal status, incorporation date, legal
        representative, registered capital, economic activity (CIIU) and
        address. Source is a daily-refreshed government export (~37 MB, 226k
        rows) saved server-side and refreshed every 12h. Downloading it takes
        1-2 minutes, so a call with no saved copy yet returns an error asking
        to retry while the download continues in the background. If Supercías
        can't be reached, the last saved copy is served: `aviso` says so and
        `directorio_descargado_en` always gives its date.

        Args:
            query: RUC, or words of the company name: all must appear, in any order
                (accents and dots are ignored, so "SA" finds "S.A.")
            provincia: Optional province filter, e.g. "PICHINCHA" (substring match)
            situacion_legal: Optional legal status filter, e.g. "ACTIVA", "DISOLUCIÓN"
                (matched from the start of a word, so "ACTIVA" excludes "INACTIVA")
            limit: Max results (default 20, max 100)
            offset: Pagination offset over the matched set
            format: text | json
        """
        limit = min(max(limit, 1), 100)
        offset = max(offset, 0)

        with tool_errors("Error al consultar el directorio de Supercías"):
            result = await supercias_client.search_companias(
                query=query,
                provincia=provincia,
                situacion_legal=situacion_legal,
                limit=limit,
                offset=offset,
            )

        def to_text(data: dict) -> str:
            companias = data.get("companias") or []
            parts = [
                (
                    f"Directorio de Compañías — {data['total']} resultado(s) "
                    f"(mostrando {len(companias)}, offset={data['offset']})"
                ),
            ]
            if data.get("aviso"):
                parts.append(f"Aviso: {data['aviso']}")
            parts.append("")
            if not companias:
                parts.append("Sin resultados.")
                return "\n".join(parts)
            for i, c in enumerate(companias, 1):
                parts.append(f"{i}. {c.get('nombre')}")
                parts.append(f"   RUC: {c.get('ruc')}  ·  Expediente: {c.get('expediente')}")
                parts.append(f"   Situación legal: {c.get('situacion_legal')}")
                tipo_provincia = [
                    f"Tipo: {c['tipo']}" if c.get("tipo") else "",
                    f"Provincia: {c['provincia']}" if c.get("provincia") else "",
                ]
                tipo_provincia = [part for part in tipo_provincia if part]
                if tipo_provincia:
                    parts.append("   " + "  ·  ".join(tipo_provincia))
                if c.get("representante"):
                    parts.append(f"   Representante: {c['representante']} ({c.get('cargo')})")
                if c.get("capital_suscrito"):
                    parts.append(f"   Capital suscrito: {c['capital_suscrito']}")
                parts.append("")
            parts.append(f"Fuente: {data.get('url_fuente')}")
            if data.get("directorio_descargado_en"):
                parts.append(f"Directorio descargado: {data['directorio_descargado_en']}")
            return "\n".join(parts)

        return render_structured(result, format, text_builder=to_text)
