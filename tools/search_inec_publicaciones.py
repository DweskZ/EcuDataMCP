from typing import Annotated, Literal

from mcp.server.mcpserver import MCPServer
from mcp.types import CallToolResult

from helpers.format_out import render_structured
from helpers.logging import log_tool
from helpers.result_types import ResultadoBusqueda
from helpers.sources import inec_client
from helpers.tool_errors import tool_errors
from helpers.tool_meta import READ_ONLY


def register_search_inec_publicaciones_tool(mcp: MCPServer) -> None:
    @mcp.tool(
        title="Buscar publicaciones de Ecuador en Cifras",
        description=(
            "Every INEC post on Ecuador en Cifras; posts matching the whole query come "
            "first, latest update on top. Use for the latest release of an operation "
            "(topic pages can go stale). Next: "
            "get_inec_publicacion_archivos."
        ),
        annotations=READ_ONLY,
    )
    @log_tool
    async def search_inec_publicaciones(
        query: str = "",
        limit: int = 20,
        offset: int = 0,
        format: Literal["text", "json"] = "text",
    ) -> Annotated[CallToolResult, ResultadoBusqueda]:
        """
        Search every post INEC has published on Ecuador en Cifras, via its
        public WordPress REST API -- always current.

        Posts whose title or summary has every word of the query come first
        ("coincidencia": "completa"), the most recently updated on top; then
        posts with some word only in their body ("en_texto"), then posts
        missing some word ("parcial"). INEC reuses a post for each new release
        of a statistic, so check fecha_modificacion as well as
        fecha_publicacion. "total" counts the three groups, "total_completas"
        only the first.

        Complements search_inec_estadisticas: that tool's topic pages are
        curated landing pages that can go stale for months or years even
        while INEC keeps publishing the same operation (confirmed live:
        ENEMDU's old "Empleo" topic page stopped at April 2023 while INEC
        kept releasing it monthly under dated posts this tool finds). Use
        this tool for "what's the latest bulletin/release for X" questions.
        Use search_inec_estadisticas/get_inec_estadistica_files instead when
        you want one operation's fixed overview page rather than a specific
        dated release.

        A REESS query (registered employment in social security) also returns
        "sin_publicacion": the months after the last published one whose files
        are already on INEC's server but have no publication of their own.

        Follow up with get_inec_publicacion_archivos(id) for one
        publication's file links.

        Args:
            query: Free text matched against title/content (e.g. "ENEMDU
                anual 2025", "inflación julio", "censo"); up to 6 words are
                used. "último"/"reciente" are not searched for: the order
                already covers them. Empty returns the most recent posts
                regardless of topic.
            limit: Max results (default 20, max 100).
            offset: Pagination offset over the matched set.
            format: text | json
        """
        limit = min(max(limit, 1), 100)
        offset = max(offset, 0)

        with tool_errors("Error al buscar publicaciones de Ecuador en Cifras (INEC)"):
            result = await inec_client.search_publicaciones(query=query, limit=limit, offset=offset)

        def to_text(data: dict) -> str:
            posts = data.get("publicaciones") or []
            total = data.get("total")
            header = (
                f"Publicaciones de Ecuador en Cifras (INEC) — {total} resultado(s) "
                f"(mostrando {len(posts)}, offset={data['offset']})"
                if total is not None
                else f"Publicaciones de Ecuador en Cifras (INEC) — mostrando {len(posts)}"
            )
            parts = [header]
            if "total_completas" in data:
                parts.append(
                    f"{data['total_completas']} con todas las palabras en el título o resumen, "
                    "primero la actualizada más recientemente; luego las demás."
                )
            if data.get("palabras_ignoradas"):
                parts.append(f"Palabras no usadas: {', '.join(data['palabras_ignoradas'])}")
            if data.get("descartadas"):
                parts.append(
                    f"{data['descartadas']} más descartadas: WordPress las devolvió, pero no se "
                    "pudo comprobar que contengan la palabra completa."
                )
            parts.append("")
            parts.extend(inec_client.unpublished_lines(data))
            if not posts:
                parts.append("Sin resultados.")
                return "\n".join(parts)
            for i, p in enumerate(posts, 1):
                parts.append(f"{i}. {p.get('titulo')}")
                parts.append(
                    f"   ID: {p.get('id')} · Publicado: {p.get('fecha_publicacion')} · "
                    f"Modificado: {p.get('fecha_modificacion')}"
                )
                if p.get("coincidencia") == "en_texto":
                    parts.append("   Coincidencia solo en el texto de la publicación")
                elif p.get("coincidencia") == "parcial":
                    parts.append("   Coincidencia parcial: faltan palabras de la consulta")
                categorias = p.get("categorias") or []
                if categorias:
                    parts.append(f"   Categorías: {', '.join(categorias)}")
                parts.append(f"   {p.get('url')}")
                parts.append("")
            parts.append(
                "Usa get_inec_publicacion_archivos(post=...) para los archivos de una publicación."
            )
            return "\n".join(parts)

        return render_structured(result, format, text_builder=to_text)
