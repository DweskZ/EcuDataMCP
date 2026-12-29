from typing import Annotated, Literal

from mcp.server.mcpserver import MCPServer
from mcp.types import CallToolResult

from helpers.format_out import render_structured
from helpers.logging import log_tool
from helpers.result_types import ResultadoArchivos
from helpers.sources import inec_client
from helpers.tool_errors import tool_errors
from helpers.tool_meta import READ_ONLY


def register_get_inec_publicacion_archivos_tool(mcp: MCPServer) -> None:
    @mcp.tool(
        title="Ver archivos de una publicación del INEC",
        description=(
            "File links (PDF/XLSX/CSV/ZIP) in one INEC publication (id or URL from "
            "search_inec_publicaciones). For a ZIP, next: list_zip_contents, "
            "then read_zip_member."
        ),
        annotations=READ_ONLY,
    )
    @log_tool
    async def get_inec_publicacion_archivos(
        post: str, format: Literal["text", "json"] = "text"
    ) -> Annotated[CallToolResult, ResultadoArchivos]:
        """
        List the direct file links (PDF/XLSX/CSV/ZIP) embedded in one INEC
        publication found via search_inec_publicaciones. For a .zip link,
        list_zip_contents shows its files and read_zip_member reads one of
        them as a table without downloading the archive.

        A yearly index page has no files of its own: the files then come from
        the publications it links to, named in each file's "publicacion". For
        the REESS yearly page, "sin_publicacion" adds the later months whose
        files are already on INEC's server but have no publication yet.

        Args:
            post: Either the numeric "id" from search_inec_publicaciones, or
                the publication's full ecuadorencifras.gob.ec URL.
            format: text | json
        """
        identifier: int | str = int(post) if post.strip().isdigit() else post
        with tool_errors("Error al obtener la publicación", raw=(ValueError,)):
            result = await inec_client.get_publicacion_files(identifier)

        def to_text(data: dict) -> str:
            archivos = data.get("archivos") or []
            fechas = (
                f"Publicado: {data.get('fecha_publicacion')} · "
                f"Modificado: {data.get('fecha_modificacion')}"
            )
            parts = [
                f"Publicación: {data.get('titulo')}",
                fechas,
                f"URL: {data.get('url')}",
                "",
            ]
            if data.get("nota"):
                parts += [data["nota"], ""]
            parts.extend(inec_client.unpublished_lines(data))
            enlazadas = data.get("publicaciones_enlazadas") or []
            if enlazadas:
                parts.append(
                    "Esta página no tiene archivos propios; se revisaron las publicaciones que "
                    f"enlaza: {', '.join(p['titulo'] for p in enlazadas)}."
                )
            if data.get("enlaces_sin_revisar"):
                parts.append(
                    "Enlaces de la página que no son publicaciones y no se revisaron: "
                    f"{', '.join(data['enlaces_sin_revisar'])}"
                )
            if not archivos:
                parts.append("No se encontraron archivos descargables en esta publicación.")
                return "\n".join(parts)
            parts.append(f"{len(archivos)} archivo(s):")
            for i, f in enumerate(archivos, 1):
                origen = f" · {f['publicacion']}" if f.get("publicacion") else ""
                parts.append(f"{i}. {f.get('label')} [{f.get('format')}]{origen}")
                parts.append(f"   {f.get('url')}")
            if any((f.get("format") or "").upper() == "ZIP" for f in archivos):
                parts.append("")
                parts.append(
                    "Para un .zip: list_zip_contents(url) muestra sus archivos y "
                    "read_zip_member(url, member) lee uno como tabla sin bajar el .zip."
                )
            return "\n".join(parts)

        return render_structured(result, format, text_builder=to_text)
