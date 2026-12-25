from typing import Annotated, Literal

import httpx
from mcp.server.mcpserver import MCPServer
from mcp.types import CallToolResult

from helpers.format_out import render_structured
from helpers.logging import log_tool
from helpers.pdf_reader import MAX_PAGES_PER_CALL
from helpers.pdf_reader import read_pdf as extract_pdf_text
from helpers.result_types import ResultadoFicha
from helpers.tool_errors import tool_errors
from helpers.tool_meta import READ_ONLY


def register_read_pdf_tool(mcp: MCPServer) -> None:
    @mcp.tool(
        title="Extraer texto de un PDF",
        description=(
            "Extract text from a PDF at a direct URL (max 5 MB, 20 pages per call; "
            "pages selects a range). No OCR: scanned PDFs come back empty."
        ),
        annotations=READ_ONLY,
    )
    @log_tool
    async def read_pdf(
        url: str,
        pages: str = "",
        format: Literal["text", "json"] = "text",
    ) -> Annotated[CallToolResult, ResultadoFicha]:
        """
        Extract text from a PDF document at a direct URL.

        Useful for PDFs linked from other tools' results, e.g. get_regulacion_info's
        Registro Oficial file, or a dataset resource that turned out to be a PDF
        bulletin instead of a tabular file. No OCR: a scanned PDF with no embedded
        text layer will come back empty. Max download size: 5 MB (larger files
        return an explicit error instead of a partial read -- PDFs can't be
        parsed from a truncated download); max 20 pages extracted per call
        (call again with a different `pages` range for the rest).

        Args:
            url: Direct URL to the PDF file
            pages: Page range, 1-indexed (e.g. "3", "1-5", "1,4,9"). Empty means
                   the whole document, still capped at 20 pages per call. A
                   range past the last page is an error that gives the page count.
            format: text | json
        """
        with tool_errors(
            "Error al procesar el PDF",
            labels={
                ValueError: "Error",
                httpx.HTTPError: "Error al descargar el archivo: download_failed",
            },
        ):
            result = await extract_pdf_text(url, pages=pages)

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
