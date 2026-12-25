from typing import Annotated, Literal

from mcp.server.mcpserver import MCPServer
from mcp.types import CallToolResult

from helpers.format_out import render_structured
from helpers.logging import log_tool
from helpers.result_types import ResultadoBusqueda
from helpers.sources.biinec_extras import BIINEC_URL, search_extras
from helpers.tool_errors import tool_errors
from helpers.tool_meta import READ_ONLY


def register_search_biinec_extras_tool(mcp: MCPServer) -> None:
    @mcp.tool(
        title="Buscar módulos ambientales del INEC (lista BIINEC)",
        description=(
            "Small curated list of INEC environmental modules missing from ANDA (health "
            "facility waste, household practices), with the Ecuador en Cifras post of "
            "each year. Not a live BIINEC search. Next: get_inec_publicacion_archivos."
        ),
        annotations=READ_ONLY,
    )
    @log_tool
    async def search_biinec_extras(
        query: str = "", format: Literal["text", "json"] = "text"
    ) -> Annotated[CallToolResult, ResultadoBusqueda]:
        """
        Check INEC's BIINEC ("Banco de Datos Abiertos") for data not found in
        search_anda or search_inec_estadisticas.

        For INEC queries those two did not answer: BIINEC (aplicaciones3.ecuadorencifras.gob.ec)
        mostly duplicates ANDA and Ecuador en Cifras, so this does NOT scrape or
        search BIINEC live — it's a small, manually-verified list of the handful
        of modules missing from ANDA and the topic menu (hazardous waste in
        health facilities, ENEMDU/ECV environmental modules). INEC also
        publishes most years as posts with databases on Ecuador en Cifras:
        "publicaciones_ecuador_en_cifras" gives the post id per year for
        get_inec_publicacion_archivos, and "anios_solo_biinec" the years for
        which no post was found. If your query matches nothing here, that does
        NOT mean BIINEC has nothing — it means it wasn't worth automating; search
        the site's own search box directly instead.

        Args:
            query: Free text; every word must be in the registry's
                name/description (accent-insensitive). Empty returns the full curated list.
            format: text | json
        """
        with tool_errors("Error al consultar la lista curada de BIINEC"):
            matches = search_extras(query)

        payload = {
            "query": query or None,
            "total": len(matches),
            "resultados": matches,
            "biinec_url": BIINEC_URL,
        }

        def to_text(data: dict) -> str:
            resultados = data.get("resultados") or []
            if not resultados:
                return (
                    f"No hay nada en la lista curada de BIINEC para '{data['query']}'. "
                    "Esto NO significa que BIINEC no tenga el dato — solo que no está en "
                    "este conjunto pequeño y verificado a mano. Búscalo directamente en "
                    f"{data['biinec_url']} (cuadro de búsqueda arriba, o navega por rama: "
                    "Sociodemográficas y Sociales / Económicas / Ambiente y Otras "
                    "Estadísticas)."
                )
            parts = [f"{len(resultados)} registro(s) de la lista curada de BIINEC:", ""]
            for i, r in enumerate(resultados, 1):
                parts.append(f"{i}. {r['nombre']}")
                parts.append(f"   Rama: {r['rama']} > {r['categoria']}")
                parts.append(f"   {r['descripcion']}")
                if r.get("anios_vistos"):
                    parts.append(f"   Años vistos: {', '.join(r['anios_vistos'])}")
                if r.get("formatos_confirmados"):
                    parts.append(f"   Formatos confirmados: {', '.join(r['formatos_confirmados'])}")
                pubs = r.get("publicaciones_ecuador_en_cifras") or []
                if pubs:
                    ids = ", ".join(f"{p['anio']}: {p['post']}" for p in pubs)
                    parts.append(f"   Archivos por año (id de publicación): {ids}")
                if r.get("anios_solo_biinec"):
                    parts.append(
                        "   Sin publicación encontrada (solo BIINEC): "
                        f"{', '.join(r['anios_solo_biinec'])}"
                    )
                parts.append(f"   Verificado: {r.get('verificado')}")
                parts.append("")
            parts.append(
                "Descarga: get_inec_publicacion_archivos(post=id) lista los archivos de cada año. "
                f"Para los años que solo están en BIINEC, entra a {data['biinec_url']}, selecciona la rama y "
                "categoría de arriba, busca el nombre exacto en la tabla de operaciones, "
                "elige año y período, y usa el botón Descargar junto al archivo que necesites."
            )
            return "\n".join(parts)

        return render_structured(payload, format, text_builder=to_text)
