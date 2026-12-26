from typing import Annotated, Literal

from mcp.server.mcpserver import MCPServer
from mcp.types import CallToolResult

from helpers.format_out import render_structured
from helpers.logging import log_tool
from helpers.result_types import ResultadoFicha
from helpers.sources import aviacion_client
from helpers.tool_errors import tool_errors
from helpers.tool_meta import READ_ONLY


def register_get_aip_aerodromo_tool(mcp: MCPServer) -> None:
    @mcp.tool(
        title="Ver la ficha AIP de un aeródromo",
        description=(
            "Full published AIP AD 2 data sheet for one aerodrome (ICAO code): "
            "coordinates, runways, hours, services, frequencies, procedures."
        ),
        annotations=READ_ONLY,
    )
    @log_tool
    async def get_aip_aerodromo(
        designador: str, format: Literal["text", "json"] = "text"
    ) -> Annotated[CallToolResult, ResultadoFicha]:
        """
        Fetch the published AIP AD 2.x data sheet for an Ecuadorian
        aerodrome or helipad, from DGAC's public eAIP
        (ais.aviacioncivil.gob.ec/ifis3) — no login required.

        Returns every numbered field the AIP publishes for that aerodrome,
        grouped by ICAO Annex 15 subsection: AD 2.1 location indicator/name,
        AD 2.2 geographic/administrative data (ARP coordinates, elevation,
        magnetic variation, operator contacts), AD 2.3 operating hours, and
        onward through handling/passenger/rescue-and-firefighting services,
        obstacle removal, apron/taxiway data, surface movement guidance,
        obstacles, meteorological info supplied, runway physical
        characteristics, declared distances, lighting, radio navigation
        aids, local traffic regulations, noise abatement, flight
        procedures, and supplementary information. Only numbered fields are
        read: a section with column tables (one row per runway or frequency)
        or free text carries an `aviso`, and its content is in the source
        page. Use list_aip_aerodromos to see which designators are published.

        Args:
            designador: ICAO code of the aerodrome/helipad, e.g. SEQM
                (Quito — Mariscal Sucre), SEGU (Guayaquil — José Joaquín de
                Olmedo), SECU (Cuenca — Mariscal Lamar).
            format: text | json
        """
        icao = designador.strip().upper()
        with tool_errors(f"Error al consultar AIP de {icao}"):
            result = await aviacion_client.get_aip_aerodromo(icao)

        def to_text(data: dict) -> str:
            nombre = f" — {data['nombre']}" if data.get("nombre") else ""
            parts = [f"AIP AD 2 — {data['designador']}{nombre}"]
            if data.get("aviso"):
                parts.append(f"⚠ {data['aviso']}")
            parts.append("")
            for s in data.get("secciones") or []:
                parts.append(s["titulo"])
                for c in s.get("campos") or []:
                    if c["valor"]:
                        parts.append(f"   {c['etiqueta']}: {c['valor']}")
                if s.get("aviso"):
                    parts.append(f"   ⚠ {s['aviso']}")
                parts.append("")
            parts.append(f"Fuente: {data.get('url_fuente')}")
            return "\n".join(parts)

        return render_structured(result, format, text_builder=to_text)
