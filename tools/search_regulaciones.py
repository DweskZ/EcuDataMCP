from typing import Annotated, Literal

from mcp.server.mcpserver import MCPServer
from mcp.types import CallToolResult

from helpers.format_out import render_structured
from helpers.logging import log_tool
from helpers.result_types import ResultadoBusqueda
from helpers.sources import gobec_client
from helpers.sources.gobec_client import _clean_html
from helpers.tool_errors import tool_errors
from helpers.tool_meta import READ_ONLY

_PAGE_SIZE = 20


def register_search_regulaciones_tool(mcp: MCPServer) -> None:
    @mcp.tool(
        title="Buscar regulaciones publicadas en gob.ec",
        description=(
            "Search or list regulations published on gob.ec, with Registro Oficial "
            "references when available."
        ),
        annotations=READ_ONLY,
    )
    @log_tool
    async def search_regulaciones(
        query: str = "", page: int = 1, format: Literal["text", "json"] = "text"
    ) -> Annotated[CallToolResult, ResultadoBusqueda]:
        """
        Search or list regulations published on Ecuador's gob.ec portal.

        Includes agreements, regulations and related norms with Registro Oficial
        references when available. Returns 20 per page. With a query, scans the
        first pages of the listing client-side (the API has no native search);
        `busqueda_incompleta` is true when unread pages may hold more matches.

        Args:
            query: Keywords (e.g. "datos personales", "tránsito", "LOTAIP")
            page: Page number (1-based, 20 results per page)
            format: text | json
        """
        page = max(page, 1)
        start = (page - 1) * _PAGE_SIZE
        busqueda_incompleta = False
        paginas_leidas = 0
        total: int | None = None
        with tool_errors("Error al buscar regulaciones"):
            if query.strip():
                busqueda = await gobec_client.find_regulaciones(query.strip(), max_pages=6)
                total = len(busqueda["resultados"])
                regs = busqueda["resultados"][start : start + _PAGE_SIZE]
                hay_mas = total > start + _PAGE_SIZE
                busqueda_incompleta = busqueda["hay_mas"]
                paginas_leidas = busqueda["paginas_leidas"]
            else:
                regs, hay_mas = await gobec_client.fetch_window(
                    lambda p: gobec_client.list_regulaciones(page=p),
                    gobec_client.REGULACIONES_POR_PAGINA,
                    start,
                    _PAGE_SIZE,
                )

        payload = {
            "query": query,
            "page": page,
            # Null without a query: gob.ec does not say how many there are.
            "total": total,
            "paginas_leidas": paginas_leidas,
            "hay_mas": hay_mas,
            "busqueda_incompleta": busqueda_incompleta,
            "results": [
                {
                    "regulacion_id": reg.get("regulacion_id"),
                    "regulacion": _clean_html(reg.get("regulacion", "")).strip('"'),
                    "tipo": reg.get("tipo"),
                    "registro_oficial_numero": reg.get("registro_oficial_numero"),
                    "registro_oficial_fecha": reg.get("registro_oficial_fecha"),
                    "url": reg.get("url"),
                    "descripcion": _clean_html(reg.get("descripcion", ""))[:300],
                }
                for reg in regs
            ],
        }

        def to_text(data: dict) -> str:
            rows = data.get("results") or []
            if not rows:
                msg = "No se encontraron regulaciones"
                if data.get("query"):
                    msg += f" para '{data['query']}'"
                if data["page"] > 1:
                    msg += f" en la página {data['page']}"
                    if data["total"]:
                        msg += f" (hay {data['total']} en total)"
                if data.get("busqueda_incompleta"):
                    msg += (
                        f" en las primeras {data['paginas_leidas']} páginas del listado "
                        "(puede haber más en páginas no revisadas)"
                    )
                return msg + "."

            parts: list[str] = []
            if data.get("query"):
                parts.append(f"Regulaciones que coinciden con '{data['query']}':")
                parts.append(
                    f"Encontradas: {data['total']} en {data['paginas_leidas']} página(s) "
                    "revisada(s)"
                    + (
                        "; el listado continúa y puede haber más coincidencias"
                        if data.get("busqueda_incompleta")
                        else ""
                    )
                    + "\n"
                )
            else:
                parts.append(f"Regulaciones en gob.ec (página {data['page']}):")
                parts.append(f"Mostrando {len(rows)} resultados\n")

            for i, reg in enumerate(rows, start + 1):
                parts.append(f"{i}. {reg.get('regulacion') or 'Sin título'}")
                parts.append(f"   ID: {reg.get('regulacion_id', '?')}")
                if reg.get("tipo"):
                    parts.append(f"   Tipo: {reg['tipo']}")
                if reg.get("registro_oficial_numero"):
                    ro = reg["registro_oficial_numero"]
                    if reg.get("registro_oficial_fecha"):
                        ro += f" ({reg['registro_oficial_fecha']})"
                    parts.append(f"   Registro Oficial: {ro}")
                if reg.get("descripcion"):
                    parts.append(f"   Descripción: {reg['descripcion']}")
                if reg.get("url"):
                    parts.append(f"   URL: {reg['url']}")
                parts.append("")
            if data["hay_mas"]:
                parts.append(f"Hay más resultados: pide page={data['page'] + 1}.")
            parts.append(
                "Tip: Usa get_regulacion_info(regulacion_id='...') para el detalle y el PDF."
            )
            return "\n".join(parts)

        return render_structured(payload, format, text_builder=to_text)
