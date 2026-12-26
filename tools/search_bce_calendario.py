from typing import Annotated, Literal

from mcp.server.mcpserver import MCPServer
from mcp.types import CallToolResult

from helpers.format_out import render_structured
from helpers.logging import log_tool
from helpers.result_types import ResultadoBusqueda
from helpers.sources import bce_calendario_client
from helpers.tool_errors import tool_errors
from helpers.tool_meta import READ_ONLY


def register_search_bce_calendario_tool(mcp: MCPServer) -> None:
    @mcp.tool(
        title="Buscar el calendario de publicaciones del BCE",
        description="BCE's forward-looking statistical release calendar: dates, category, periodicity and reference period. solo_proximas=true keeps upcoming releases. Says when data will be published, not the data itself; for values use get_indicador_bce.",
        annotations=READ_ONLY,
    )
    @log_tool
    async def search_bce_calendario(
        query: str = "",
        categoria: str = "",
        periodicidad: str = "",
        desde: str = "",
        hasta: str = "",
        solo_proximas: bool = False,
        limit: int = 50,
        offset: int = 0,
        format: Literal["text", "json"] = "text",
    ) -> Annotated[CallToolResult, ResultadoBusqueda]:
        """
        Search BCE's own statistical publication calendar — scheduled
        release dates for IEM, Cuentas Nacionales, IMAEc, balance of
        payments, and more, each with category, periodicity, reference
        period, and a direct link to the publication's page.

        Distinct from search_archivos(fuente='bce_publicaciones') (a rolling window of ~30
        already-published items, no future dates): this is BCE's own
        forward-looking release schedule for the full calendar year.

        Args:
            query: Free text matched against the publication name or its
                observations note (accent-insensitive). Empty matches all.
            categoria: Exact category filter (accent-insensitive), e.g.
                "cuentas nacionales", "balanza de pagos y comercio exterior".
            periodicidad: Exact periodicity filter, e.g. "Mensual", "Anual",
                "Trimestral", "Semanal".
            desde: Restrict to release date >= this date (YYYY-MM-DD).
            hasta: Restrict to release date <= this date (YYYY-MM-DD).
            solo_proximas: If true, only releases scheduled today or later.
            limit: Max results (1-200, default 50).
            offset: Pagination offset over the matched set.
            format: text | json
        """
        with tool_errors("Error al consultar el calendario de publicaciones del BCE"):
            result = await bce_calendario_client.search_calendario(
                query=query,
                categoria=categoria,
                periodicidad=periodicidad,
                desde=desde,
                hasta=hasta,
                solo_proximas=solo_proximas,
                limit=limit,
                offset=offset,
            )

        def to_text(data: dict) -> str:
            publicaciones = data.get("publicaciones") or []
            parts = [
                (
                    f"Calendario de Publicaciones (BCE) — {data['total']} resultado(s) de "
                    f"{data['total_calendario']} entradas"
                ),
                "",
            ]
            if not publicaciones:
                parts.append("Sin resultados.")
                if data.get("aviso"):
                    parts.append(f"Aviso: {data['aviso']}")
                if data.get("calendario_hasta"):
                    parts.append(
                        f"El calendario que publica el BCE llega hasta {data['calendario_hasta']}: "
                        "una fecha posterior no está cargada, no significa que no haya publicación."
                    )
                return "\n".join(parts)
            for p in publicaciones:
                parts.append(f"{p['fecha']} ({p['dia_semana']}) — {p['nombre']}")
                parts.append(f"   {p['categoria']} | {p['periodicidad']} | {p['tipo']}")
                if p.get("periodo_referencia"):
                    parts.append(f"   Período de referencia: {p['periodo_referencia']}")
                if p.get("observaciones"):
                    parts.append(f"   Nota: {p['observaciones']}")
                parts.append(f"   {p['enlace']}")
                parts.append("")
            siguiente = data["offset"] + len(publicaciones)
            if data["total"] > siguiente:
                parts.append(
                    f"Mostrando {len(publicaciones)} de {data['total']}; "
                    f"siguiente offset={siguiente}."
                )
            return "\n".join(parts)

        return render_structured(result, format, text_builder=to_text)
