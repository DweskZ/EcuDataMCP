from typing import Annotated, Literal

from mcp.server.mcpserver import MCPServer
from mcp.types import CallToolResult

from helpers.format_out import render_structured
from helpers.logging import log_tool
from helpers.result_types import ResultadoListado
from helpers.sources import gobec_client
from helpers.tool_errors import tool_errors
from helpers.tool_meta import READ_ONLY

_PAGE_SIZE = 30


def register_list_instituciones_tool(mcp: MCPServer) -> None:
    @mcp.tool(
        title="Listar instituciones públicas de gob.ec",
        description=("List or search public institutions registered on gob.ec, with their IDs."),
        annotations=READ_ONLY,
    )
    @log_tool
    async def list_instituciones(
        query: str = "", page: int = 1, format: Literal["text", "json"] = "text"
    ) -> Annotated[CallToolResult, ResultadoListado]:
        """
        List or search public institutions registered on Ecuador's gob.ec portal.

        If a query is provided, searches by name, acronym or description.
        Returns 30 institutions per page, with or without a query.

        Common institutions: SRI (ID: 8), Registro Civil (ID: 23), ANT (ID: 48),
        Cancillería (ID: 6), IESS (ID: 163), Ministerio de Salud, INEC, BCE.

        Args:
            query: Optional search term (e.g. "SRI", "salud", "rentas")
            page: Page number (1-based, 30 results per page)
            format: text | json
        """
        page = max(page, 1)
        start = (page - 1) * _PAGE_SIZE
        busqueda_incompleta = False
        total: int | None = None
        with tool_errors("Error al listar instituciones"):
            if query:
                busqueda = await gobec_client.find_institucion(query)
                total = len(busqueda["resultados"])
                rows = busqueda["resultados"][start : start + _PAGE_SIZE]
                hay_mas = total > start + _PAGE_SIZE
                busqueda_incompleta = busqueda["hay_mas"]
            else:
                rows, hay_mas = await gobec_client.fetch_window(
                    lambda p: gobec_client.list_instituciones(page=p),
                    gobec_client.INSTITUCIONES_POR_PAGINA,
                    start,
                    _PAGE_SIZE,
                )

        payload = {
            "query": query or None,
            "page": page,
            # Null without a query: gob.ec does not say how many there are.
            "total": total,
            "showing": len(rows),
            "hay_mas": hay_mas,
            "busqueda_incompleta": busqueda_incompleta,
            "results": [
                {
                    "institucion_id": inst.get("institucion_id"),
                    "nombre": inst.get("institucion", inst.get("nombre", "Sin nombre")),
                    "siglas": inst.get("siglas") or None,
                    "sector": inst.get("sector"),
                    "website": inst.get("website"),
                    "url": inst.get("url"),
                }
                for inst in rows
            ],
        }

        if not rows:
            return render_structured(
                payload,
                format,
                text_builder=lambda d: (
                    "No se encontraron instituciones"
                    + (f" para: '{d['query']}'" if d.get("query") else "")
                    + (f" en la página {d['page']}" if d["page"] > 1 else "")
                    + (f" (hay {d['total']} en total)" if d["total"] else "")
                    + (
                        " en las primeras páginas del listado (puede haber más; "
                        "prueba con las siglas o un término más específico)"
                        if d.get("busqueda_incompleta")
                        else ""
                    )
                ),
            )

        def to_text(data: dict) -> str:
            parts = []
            if data.get("query"):
                parts.append(f"Instituciones que coinciden con '{data['query']}':")
            else:
                parts.append(f"Instituciones públicas del Ecuador (página {data['page']}):")
            de_total = f" de {data['total']}" if data["total"] is not None else ""
            parts.append(f"Mostrando {data['showing']}{de_total} resultados\n")
            if data.get("busqueda_incompleta"):
                parts.append(
                    "Nota: solo se revisaron las primeras páginas del listado; "
                    "puede haber más coincidencias.\n"
                )
            for i, inst in enumerate(data["results"], start + 1):
                nombre = inst["nombre"]
                siglas = inst.get("siglas")
                label = f"{nombre} ({siglas})" if siglas else nombre
                parts.append(f"{i}. {label}")
                parts.append(f"   ID: {inst.get('institucion_id', '?')}")
                if inst.get("sector"):
                    parts.append(f"   Sector: {inst['sector']}")
                if inst.get("website"):
                    parts.append(f"   Web: {inst['website']}")
                if inst.get("url"):
                    parts.append(f"   Portal: {inst['url']}")
                parts.append("")
            if data["hay_mas"]:
                parts.append(f"Hay más instituciones: pide page={data['page'] + 1}.")
            parts.append(
                "Tip: Usa search_tramites(institution_id='ID') para ver los trámites "
                "de una institución."
            )
            return "\n".join(parts)

        return render_structured(payload, format, text_builder=to_text)
