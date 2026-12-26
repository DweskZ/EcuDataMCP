from typing import Annotated, Literal

from mcp.server.mcpserver import MCPServer
from mcp.types import CallToolResult

from helpers.format_out import render_structured
from helpers.logging import log_tool
from helpers.result_types import ResultadoArchivos, ResultadoBusqueda
from helpers.sources import asamblea_proyectos_client
from helpers.tool_errors import tool_errors
from helpers.tool_meta import READ_ONLY


def _linea(p: dict) -> str:
    retirado = " · retirado" if p["retirado"] else ""
    return (
        f"[{p['id_proyecto']}] {p['fecha_presentacion']} · trámite {p['tramite']}: {p['nombre']}\n"
        f"   Fase: {p['fase']}{retirado} · Proponente: {p['proponente'] or 's/d'} · "
        f"Comisión: {p['comision']}"
    )


def register_proyectos_ley_tools(mcp: MCPServer) -> None:
    @mcp.tool(
        title="Buscar proyectos de ley de la Asamblea Nacional",
        description=(
            "Bills filed in the Asamblea Nacional since 2009 (official): name, proposer, filing "
            "date, committee and phase, by text, dates, phase or procedure number. For the "
            "files use get_proyecto_ley_documentos."
        ),
        annotations=READ_ONLY,
    )
    @log_tool
    async def search_proyectos_ley(
        query: str = "",
        desde: str = "",
        hasta: str = "",
        fase: str = "",
        tramite: str = "",
        limit: int = 20,
        format: Literal["text", "json"] = "text",
    ) -> Annotated[CallToolResult, ResultadoBusqueda]:
        """
        Bills in the Asamblea Nacional's public search
        (leyes.asambleanacional.gob.ec), newest filing first. All the words
        given must appear, in any order; accents and case are ignored.

        Args:
            query: Words in the bill's name or its proposer, e.g. "alivio financiero".
            desde: First filing date, YYYY-MM-DD.
            hasta: Last filing date, YYYY-MM-DD.
            fase: Words in the last recorded phase, e.g. "primer debate", "segundo
                debate", "publicado", "archivado", "retirado".
            tramite: Procedure number, e.g. "489211". Several bills can share one.
            limit: Bills to return (max 100); `total` counts all the matches.
            format: text | json
        """
        with tool_errors("Error al consultar los proyectos de ley", labels={ValueError: "Error"}):
            result = await asamblea_proyectos_client.search_proyectos(
                query, desde, hasta, fase, tramite, limit
            )

        def to_text(data: dict) -> str:
            cobertura = data["cobertura"]
            return "\n".join(
                [
                    (
                        f"Asamblea Nacional, proyectos de ley: {data['total']} coincidencia(s), se "
                        f"muestran {len(data['proyectos'])}. Archivo: "
                        f"{data['proyectos_en_el_archivo']} proyectos presentados del "
                        f"{cobertura['desde']} al {cobertura['hasta']}."
                    ),
                    "",
                    *(f"- {_linea(p)}" for p in data["proyectos"]),
                    "",
                    f"Fuente: {data['url_fuente']}",
                    *(f"Nota: {n}" for n in data["notas"]),
                ]
            )

        return render_structured(result, format, text_builder=to_text)

    @mcp.tool(
        title="Documentos de un proyecto de ley de la Asamblea Nacional",
        description=(
            "Files of one bill of the Asamblea Nacional with direct links: text filed, committee "
            "reports, votes, approved text, Registro Oficial. id_proyecto comes from "
            "search_proyectos_ley."
        ),
        annotations=READ_ONLY,
    )
    @log_tool
    async def get_proyecto_ley_documentos(
        id_proyecto: str,
        format: Literal["text", "json"] = "text",
    ) -> Annotated[CallToolResult, ResultadoArchivos]:
        """
        Every file the Asamblea Nacional lists for one bill, by phase. Read the
        PDFs with read_pdf (some are scans with no text layer) and open the
        .zip files (minutes, votes, motions) with list_zip_contents.

        Bills in the older system (ppless1) give the phase and file name only,
        with no document type or date.

        Args:
            id_proyecto: Id from search_proyectos_ley, e.g. "ppless2-1155". The
                bare number works only when a single bill has it.
            format: text | json
        """
        with tool_errors(
            "Error al consultar los documentos del proyecto de ley", labels={ValueError: "Error"}
        ):
            result = await asamblea_proyectos_client.get_documentos(id_proyecto)

        def to_text(data: dict) -> str:
            lines = [_linea(data["proyecto"]), "", f"Documentos: {data['total']}"]
            if not data["archivos"]:
                lines.append("La Asamblea no lista ningún archivo para este proyecto.")
            for a in data["archivos"]:
                detalle = " · ".join(v for v in (a["fase"], a["tipo"], a["fecha"]) if v)
                lines += [f"- {detalle}: {a['nombre']}", f"   {a['url']}"]
            lines += ["", f"Fuente: {data['url_fuente']}"]
            lines.extend(f"Nota: {n}" for n in data["notas"])
            return "\n".join(lines)

        return render_structured(result, format, text_builder=to_text)
