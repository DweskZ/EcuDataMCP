from typing import Annotated, Literal

from mcp.server.mcpserver import MCPServer
from mcp.types import CallToolResult

from helpers.format_out import render_structured
from helpers.logging import log_tool
from helpers.result_types import ResultadoBusqueda
from helpers.sources import inec_client
from helpers.tool_errors import tool_errors
from helpers.tool_meta import READ_ONLY


def register_search_inec_estadisticas_tool(mcp: MCPServer) -> None:
    @mcp.tool(
        title="Buscar temas estadísticos del INEC",
        description=(
            "INEC's ~75 statistical topic pages on ecuadorencifras.gob.ec (IPC, "
            "ENEMDU, pobreza, comercio exterior...), where published aggregate "
            "series live. Next: get_inec_estadistica_files."
        ),
        annotations=READ_ONLY,
    )
    @log_tool
    async def search_inec_estadisticas(
        query: str = "",
        limit: int = 30,
        offset: int = 0,
        format: Literal["text", "json"] = "text",
    ) -> Annotated[CallToolResult, ResultadoBusqueda]:
        """
        Search INEC's statistical topic pages (ecuadorencifras.gob.ec).

        Covers ~75 topics INEC publishes (IPC, ENEMDU, ENSANUT, pobreza,
        comercio exterior, cuentas nacionales, construcción, censos...),
        separate from both search_datasets (CKAN) and search_anda (INEC's
        microdata archive). This is where the actual published aggregate
        series live — technical bulletins, methodology, and full historical
        series in Excel/CSV — for operations that ANDA only catalogs as
        metadata with no downloadable microdata (e.g. price indices).

        Follow up with get_inec_estadistica_files(url) for one topic's file
        links.

        Args:
            query: Free text; every word must match the topic name or a common
                synonym (accent-insensitive, any order), e.g. "precios",
                "inflación", "empleo". Empty returns all topics. Pages INEC no
                longer updates come last, with an "aviso".
            limit: Max results (default 30, max 100)
            offset: Pagination offset over the matched set
            format: text | json
        """
        limit = min(max(limit, 1), 100)
        offset = max(offset, 0)

        with tool_errors("Error al buscar temas de Ecuador en Cifras (INEC)"):
            result = await inec_client.search_topics(query=query, limit=limit, offset=offset)

        def to_text(data: dict) -> str:
            temas = data.get("temas") or []
            parts = [
                (
                    f"Temas de Ecuador en Cifras (INEC) — {data['total']} resultado(s) de "
                    f"{data['total_temas']} temas (mostrando {len(temas)}, offset={data['offset']})"
                ),
                "",
            ]
            if data.get("aviso"):
                parts += [f"Aviso: {data['aviso']}", ""]
            if not temas:
                parts.append(f"Sin resultados. {data.get('sugerencia', '')}".strip())
                return "\n".join(parts)
            for i, t in enumerate(temas, 1):
                parts.append(f"{i}. {t.get('nombre')}")
                parts.append(f"   {t.get('url')}")
                if t.get("aviso"):
                    parts.append(f"   Aviso: {t['aviso']}")
            return "\n".join(parts)

        return render_structured(result, format, text_builder=to_text)
