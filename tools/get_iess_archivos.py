from typing import Annotated, Literal

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import CallToolResult

from helpers.format_out import render_structured
from helpers.logging import log_tool
from helpers.result_types import ResultadoArchivos
from helpers.sources import iess_client
from helpers.tool_errors import tool_errors
from helpers.tool_meta import READ_ONLY

_COLECCIONES = ("boletines", "estudios_actuariales", "informes_auditoria")

# The statistical documents lag by years; the monthly figure is only in the
# IESS Power BI dashboards, which query_sut_indicador reads.
_NOTA_VISORES = (
    "Para afiliados activos más recientes que estos documentos (serie mensual hasta el mes "
    "anterior): query_sut_indicador(fuente='iess', indicador='afiliados_activos'); los "
    "tableros están en list_catalogo(fuente='iess')."
)


def register_get_iess_archivos_tool(mcp: MCPServer) -> None:
    @mcp.tool(
        title="Ver documentos de una colección del IESS",
        description=(
            "Documents in one IESS collection with direct links. anio is required "
            "for informes_auditoria. Bulletins and actuarial studies stop at 2024: for "
            "current affiliates use query_sut_indicador(fuente='iess')."
        ),
        annotations=READ_ONLY,
    )
    @log_tool
    async def get_iess_archivos(
        coleccion: Literal["boletines", "estudios_actuariales", "informes_auditoria"],
        anio: int | None = None,
        query: str = "",
        format: Literal["text", "json"] = "text",
    ) -> Annotated[CallToolResult, ResultadoArchivos]:
        """
        List one IESS (Instituto Ecuatoriano de Seguridad Social) document
        collection's actual documents, each resolved to a direct download
        URL, título, and formato. Call list_catalogo(fuente='iess') first to see
        what years/counts each collection has.

        Args:
            coleccion: "boletines" (Boletines Estadísticos, annual, 1978-
                2024 confirmed), "estudios_actuariales" (actuarial
                valuation studies per fund, sets for 2010, 2013, 2018, 2020,
                2022 and 2024 confirmed), or "informes_auditoria" (audit reports,
                2007-2026 confirmed, folders by year).
            anio: Filter to one year. REQUIRED for "informes_auditoria" (a
                year can hold up to ~42 documents, each needing its own
                detail-page fetch to resolve — there's no cheap "all years"
                call). Optional for the other two collections, which are
                small enough to always resolve in full.
            query: Free text matched (accent-insensitive) against título
                (and descripción/grupo where the collection has one).
            format: text | json
        """
        if coleccion not in _COLECCIONES:
            raise ToolError(
                f"Error: coleccion '{coleccion}' no reconocida. Válidas: {_COLECCIONES}"
            )

        with tool_errors("Error al consultar los archivos del IESS", labels={ValueError: "Error"}):
            if coleccion == "boletines":
                result = await iess_client.list_boletines(anio=anio, query=query)
                items_key = "boletines"
            elif coleccion == "estudios_actuariales":
                result = await iess_client.list_estudios_actuariales(anio=anio, query=query)
                items_key = "documentos"
            else:
                if anio is None:
                    raise ToolError(
                        "Error: coleccion='informes_auditoria' requiere anio. "
                        "Use list_catalogo(fuente='iess') para ver los años disponibles "
                        "(2007-2026 confirmado) y su conteo de documentos."
                    )
                result = await iess_client.get_auditoria_documentos(anio=anio, query=query)
                items_key = "documentos"

        if coleccion != "informes_auditoria":
            result = {**result, "nota": _NOTA_VISORES}

        def to_text(data: dict) -> str:
            items = data.get(items_key) or []
            parts = [
                f"IESS — {coleccion} ({data.get('total', len(items))} documento(s)):",
                "",
            ]
            if data.get("aviso"):
                parts += [f"Aviso: {data['aviso']}", ""]
            if not items:
                parts.append("No se encontraron documentos con esos filtros.")
                if data.get("nota"):
                    parts += ["", f"Nota: {data['nota']}"]
                return "\n".join(parts)
            for item in items:
                etiqueta_partes = [p for p in (item.get("grupo"), item.get("titulo")) if p]
                etiqueta = " / ".join(etiqueta_partes)
                anios = item.get("anios") or ([item["anio"]] if "anio" in item else [])
                anios_str = f" ({', '.join(str(a) for a in anios)})" if anios else ""
                parts.append(f"- {etiqueta}{anios_str} [{item.get('formato', 'DESCONOCIDO')}]")
                if item.get("descripcion"):
                    parts.append(f"   {item['descripcion']}")
                parts.append(f"   {item.get('url') or '(sin URL resuelta)'}")
            parts.append("")
            parts.append(f"Fuente: {data.get('url_fuente')}")
            if data.get("nota"):
                parts.append(f"Nota: {data['nota']}")
            return "\n".join(parts)

        return render_structured(result, format, text_builder=to_text)
