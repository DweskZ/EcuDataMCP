from typing import Annotated, Literal

from mcp.server.mcpserver import MCPServer
from mcp.types import CallToolResult

from helpers.format_out import render_structured
from helpers.logging import log_tool
from helpers.result_types import ResultadoBusqueda
from helpers.sources import observatorio_legislativo_client
from helpers.tool_errors import tool_errors
from helpers.tool_meta import READ_ONLY


def register_search_votaciones_asamblea_tool(mcp: MCPServer) -> None:
    @mcp.tool(
        title="Votaciones del Pleno de la Asamblea Nacional (Observatorio Legislativo, FCD)",
        description=(
            "Plenary votes of the Asamblea Nacional since May 2025, from FCD's Observatorio "
            "Legislativo (civil society): search by text, year, topic or outcome; with "
            "`votacion_id`, each legislator's vote and the count by party."
        ),
        annotations=READ_ONLY,
    )
    @log_tool
    async def search_votaciones_asamblea(
        query: str = "",
        anio: int | None = None,
        tema: str = "",
        estado: str = "",
        votacion_id: int | None = None,
        limit: int = 20,
        offset: int = 0,
        format: Literal["text", "json"] = "text",
    ) -> Annotated[CallToolResult, ResultadoBusqueda]:
        """
        Plenary votes of the Asamblea Nacional (period 2025-2029, 405 votes
        from 2025-05-14 to 2026-05-21 when checked on 2026-12-15), as
        recorded by the Observatorio Legislativo of the Fundación Ciudadanía
        y Desarrollo (observatoriolegislativo.ec). It is civil-society data:
        FCD transcribes the votes, and the Asamblea's voting system is the
        primary source. Say so when quoting it.

        Without `votacion_id` it searches the votes, newest first: id, date,
        session, number, short name, full motion text, type, topic, subtopic,
        categories, outcome and link. `estado` (Aprobado/Rechazado) is filled
        in for fewer than half the votes; null is missing, not rejected. The
        outcomes stop at 2025-10-01 (checked 2026-12-23): the notes give the
        last date with one and, when filtering by `estado`, how many votes
        were left out for not having it.

        With `votacion_id` (from a search) it returns that vote's 151 rows:
        legislator, party, vote (SI a favor, NO en contra, AB abstención, BL
        blanco, AU ausente) and whether the alternate voted, plus totals by
        vote and by party. To profile the legislators themselves (province,
        caucus, committees), use list_asambleistas.

        Args:
            query: Text in the motion, short name, session or topic labels, e.g. "presupuesto",
                "juicio político".
            anio: Year of the vote, e.g. 2025.
            tema: Type, topic, subtopic or category, e.g. "Proyecto de Ley", "Elección de autoridades".
            estado: "aprobado" or "rechazado" (only where FCD filled it in).
            votacion_id: Id of one vote; returns each legislator's vote.
            limit: Votes per page (max 100).
            offset: Votes to skip.
            format: text | json
        """
        with tool_errors(
            "Error al consultar el Observatorio Legislativo", labels={ValueError: "Error"}
        ):
            if votacion_id is not None:
                result = await observatorio_legislativo_client.get_votacion(votacion_id)
            else:
                result = await observatorio_legislativo_client.search_votaciones(
                    query, anio, tema, estado, limit, offset
                )

        def to_text(data: dict) -> str:
            if "votos" in data:
                lines = [
                    f"Votación {data['id']}: {data['titulo']}",
                    f"Fecha: {data['fecha']} · {data['sesion']} · votación n.º {data['numero']}",
                    (
                        f"Tema: {', '.join(data['tema'] + data['subtema']) or 's/d'} · "
                        f"Estado: {data['estado'] or 'no cargado'}"
                    ),
                    "",
                    "Totales: "
                    + ", ".join(f"{k} {v}" for k, v in data["resumen"]["por_voto"].items()),
                    "",
                    "Por organización política:",
                ]
                for p in data["resumen"]["por_partido"]:
                    conteo = ", ".join(
                        f"{k} {v}"
                        for k, v in p.items()
                        if k not in ("organizacion_politica", "total")
                    )
                    lines.append(f"- {p['organizacion_politica']} ({p['total']}): {conteo}")
                lines += ["", "Voto por asambleísta:"]
                for v in data["votos"]:
                    suplente = f" (votó el suplente {v['suplente']})" if v["voto_suplente"] else ""
                    lines.append(
                        f"- {v['asambleista']} [{v['organizacion_politica']}]: {v['voto']}{suplente}"
                    )
                lines += ["", f"Fuente: {data['url']}"]
                lines.extend(f"Nota: {n}" for n in data["notas"])
                return "\n".join(lines)
            cobertura = data.get("cobertura") or {}
            lines = [
                (
                    f"Observatorio Legislativo (FCD): {data['total']} votación(es) de "
                    f"{data['votaciones_en_el_archivo']} ({cobertura.get('desde')} a "
                    f"{cobertura.get('hasta')})"
                ),
                "",
            ]
            for v in data["votaciones"]:
                etiquetas = ", ".join(v["tema"] + v["subtema"])
                estado_txt = f" · {v['estado']}" if v["estado"] else ""
                lines.append(
                    f"- [{v['id']}] {v['fecha']} n.º {v['numero']}: {v['nombre_corto']}"
                    f" ({etiquetas}){estado_txt}"
                )
            lines.append("")
            lines.extend(f"Nota: {n}" for n in data["notas"])
            return "\n".join(lines)

        return render_structured(result, format, text_builder=to_text)
