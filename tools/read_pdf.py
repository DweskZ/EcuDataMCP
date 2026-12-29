from typing import Annotated, Literal

import httpx
from mcp.server.mcpserver import MCPServer
from mcp.types import CallToolResult

from helpers.format_out import render_structured
from helpers.logging import log_tool
from helpers.pdf_reader import MAX_HITS, MAX_PAGES_PER_CALL
from helpers.pdf_reader import read_pdf as extract_pdf_text
from helpers.result_types import ResultadoFicha
from helpers.tool_errors import tool_errors
from helpers.tool_meta import READ_ONLY


def _search_text(d: dict) -> str:
    parts = [
        f"PDF: {d['url']}",
        f"Búsqueda: «{d['query']}» en {d['pages_searched']} de {d['total_pages']} página(s)",
        f"Páginas con coincidencias: {len(d['hits'])}",
    ]
    if d["pages_without_text"]:
        parts.append(
            f"⚠ {d['pages_without_text']} de las páginas revisadas no tienen texto extraíble "
            "(probablemente escaneos, sin OCR): la búsqueda no las cubre."
        )
    if d["next_pages"]:
        reason = (
            f"al llegar al tope de {MAX_HITS} páginas con coincidencias"
            if len(d["hits"]) == MAX_HITS
            else "por límite de tiempo"
        )
        parts.append(
            f"⚠ Búsqueda parcial: se detuvo {reason}. Para seguir, repite con "
            f'pages="{d["next_pages"]}".'
        )
    if not d["hits"]:
        parts.append(
            "Algunos PDF pierden letras al extraer el texto (sobre todo «fi»): "
            "antes de descartar, prueba con una palabra más corta."
        )
    parts.append("")
    parts += [
        f"- Página {h['page']} (coincidencias: {h['matches']}): {h['excerpt']}" for h in d["hits"]
    ]
    return "\n".join(parts)


def register_read_pdf_tool(mcp: MCPServer) -> None:
    @mcp.tool(
        title="Extraer texto de un PDF",
        description=(
            "Extract text from a PDF at a direct URL (max 50 MB, 20 pages per call; "
            "pages selects a range), or pass query to find the pages where a text "
            "appears; member reads a PDF inside a ZIP; layout keeps table columns. "
            "No OCR: scanned PDFs come back empty."
        ),
        annotations=READ_ONLY,
    )
    @log_tool
    async def read_pdf(
        url: str,
        pages: str = "",
        query: str = "",
        member: str = "",
        layout: bool = False,
        format: Literal["text", "json"] = "text",
    ) -> Annotated[CallToolResult, ResultadoFicha]:
        """
        Extract text from a PDF document at a direct URL.

        Useful for PDFs linked from other tools' results, e.g. get_regulacion_info's
        Registro Oficial file, or a dataset resource that turned out to be a PDF
        bulletin instead of a tabular file. No OCR: a scanned PDF with no embedded
        text layer will come back empty. Max download size: 50 MB (larger files
        return an explicit error instead of a partial read -- PDFs can't be
        parsed from a truncated download); max 20 pages extracted per call
        (call again with a different `pages` range for the rest). In a long
        document, find the page with `query` first, then read it with `pages`.

        Tables: plain extraction drops empty cells, so the later values of a
        row look like they belong to an earlier column. If a row has fewer
        values than the header, read the page again with layout=true: spaces
        then keep each value under its column, at the cost of longer text.

        Args:
            url: Direct URL to the PDF file
            pages: Page range, 1-indexed (e.g. "3", "1-5", "1,4,9"). Empty means
                   the whole document, still capped at 20 pages per call. A
                   range past the last page is an error that gives the page count.
            query: Word or exact phrase to find (case, accents and line breaks
                   ignored). Returns page numbers with a short excerpt instead of
                   the text, searching all pages or those in `pages`. A search
                   stops at 30 pages with matches or 45 seconds; `next_pages` is
                   then the range left to search.
            member: PDF to read inside the .zip at `url`, as named by list_zip_contents
            layout: Keep each value under its column with spaces (tables with blank cells)
            format: text | json
        """
        with tool_errors(
            "Error al procesar el PDF",
            labels={
                ValueError: "Error",
                httpx.HTTPError: "Error al descargar el archivo: download_failed",
            },
        ):
            result = await extract_pdf_text(
                url, pages=pages, query=query, member=member, layout=layout
            )

        if "hits" in result:
            if result["pages_searched"] == result["pages_without_text"]:
                result = {"error": "sin_texto_extraible", **result}
            return render_structured(
                {"url": url, "query": query, **result}, format, text_builder=_search_text
            )

        if result["total_pages"] == 0 or not any(p["text"] for p in result["pages"]):
            # Legitimate result (the PDF has no extractable text, likely a
            # scanned image) rather than an execution failure -- same
            # precedent as get_informe_igepn.py's sin_texto_extraible case.
            return render_structured(
                {
                    "error": "sin_texto_extraible",
                    "url": url,
                    "total_pages": result["total_pages"],
                    "pages_read": [p["page"] for p in result["pages"]],
                },
                format,
                text_builder=lambda d: (
                    f"El PDF tiene {d['total_pages']} página(s); se leyeron "
                    f"{len(d['pages_read'])} y no se pudo extraer texto de ninguna de esas "
                    "(probablemente es un escaneo de "
                    "imágenes sin capa de texto; este tool no hace OCR)."
                    if d["total_pages"]
                    else "El PDF no tiene páginas."
                ),
            )

        payload = {
            "url": url,
            "total_pages": result["total_pages"],
            "pages": result["pages"],
            "pages_capped": result["pages_capped"],
        }

        def to_text(data: dict) -> str:
            parts = [
                f"PDF: {data['url']}",
                f"Total de páginas: {data['total_pages']}",
                f"Páginas extraídas: {len(data['pages'])}",
            ]
            if data.get("pages_capped"):
                parts.append(
                    f"⚠ Se pidieron más de {MAX_PAGES_PER_CALL} páginas; solo se "
                    f"extrajeron las primeras {MAX_PAGES_PER_CALL}. Llama de nuevo "
                    'con `pages` apuntando al resto (ej. "21-40").'
                )
            parts.append("")
            for p in data["pages"]:
                parts.append(f"--- Página {p['page']} ---")
                parts.append(p["text"] or "(sin texto extraíble en esta página)")
                parts.append("")
            return "\n".join(parts)

        return render_structured(payload, format, text_builder=to_text)
