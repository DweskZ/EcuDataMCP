from typing import Annotated, Literal

from mcp.server.mcpserver import MCPServer
from mcp.types import CallToolResult

from helpers.format_out import render_structured
from helpers.logging import log_tool
from helpers.result_types import ResultadoBusqueda
from helpers.sources import sgr_publicaciones_client
from helpers.tool_errors import tool_errors
from helpers.tool_meta import READ_ONLY


def register_search_sgr_sitreps_tool(mcp: MCPServer) -> None:
    @mcp.tool(
        title="Buscar informes de situación (SITREP) del SGR",
        description=(
            "SGR's archive of ~57 adverse-event dossiers 2016-2026 (earthquakes, "
            "rainy and fire seasons, volcanic activity) with status. Next: "
            "get_sgr_sitrep_archivos(evento_url) for the SITREP PDFs."
        ),
        annotations=READ_ONLY,
    )
    @log_tool
    async def search_sgr_sitreps(
        query: str = "", format: Literal["text", "json"] = "text"
    ) -> Annotated[CallToolResult, ResultadoBusqueda]:
        """
        List SGR's SITREP ("Informes de Situación") archive of adverse-event
        dossiers (gestionderiesgos.gob.ec), 2016-2026.

        This is a DIFFERENT source from search_eventos_riesgo, which reads
        SGR's live ArcGIS COE2 snapshot (current/in-progress events only,
        no history). This tool instead lists ~57 multi-year dossiers —
        earthquakes, forest-fire seasons, rainy seasons, landslides,
        volcanic activity — each a real event with a status (EN CURSO /
        CERRADO / EN OBSERVACIÓN) and its own page. Follow up with
        get_sgr_sitrep_archivos(url) on one event's "url" to get its
        actual SITREP PDF report links.

        Args:
            query: Free text matched (accent-insensitive) against the
                event's titulo, estado, or descripcion, e.g. "terremoto",
                "en curso", "manabi". Empty returns all events.
            format: text | json
        """
        with tool_errors("Error al consultar el archivo SITREP de SGR"):
            result = await sgr_publicaciones_client.list_eventos_sitrep(query=query)

        def to_text(data: dict) -> str:
            eventos = data.get("eventos") or []
            parts = [
                (
                    f"SGR — Informes de Situación (SITREP) — {data['total']} resultado(s) "
                    f"de {data['total_en_pagina']} eventos (2016-2026)"
                ),
                "",
            ]
            if data.get("aviso"):
                parts += [f"⚠ {data['aviso']}", ""]
            if not eventos:
                parts.append("Sin resultados.")
                return "\n".join(parts)
            for i, e in enumerate(eventos, 1):
                parts.append(f"{i}. {e.get('titulo')} [{e.get('estado')}]")
                parts.append(f"   Fecha: {e.get('fecha_texto')}")
                if e.get("descripcion"):
                    parts.append(f"   {e['descripcion']}")
                parts.append(f"   {e.get('url')}")
            parts.append("")
            parts.append(f"Fuente: {data.get('url_fuente')}")
            return "\n".join(parts)

        return render_structured(result, format, text_builder=to_text)
