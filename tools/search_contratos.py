from typing import Annotated, Literal

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import CallToolResult

from helpers.ecuador_time import today_ecuador
from helpers.format_out import render_structured
from helpers.logging import log_tool
from helpers.result_types import ResultadoBusqueda
from helpers.sources import sercop_client
from helpers.sources.sercop_client import SercopRateLimitError
from helpers.tool_errors import tool_errors
from helpers.tool_meta import READ_ONLY


def register_search_contratos_tool(mcp: MCPServer) -> None:
    @mcp.tool(
        title="Buscar procesos de contratación pública (SERCOP)",
        description=(
            "Search SERCOP public procurement (OCDS) by keyword (min 3 characters), "
            "year, buyer or supplier."
        ),
        annotations=READ_ONLY,
    )
    @log_tool
    async def search_contratos(
        query: str,
        year: int = 0,
        page: int = 1,
        buyer: str = "",
        supplier: str = "",
        format: Literal["text", "json"] = "text",
    ) -> Annotated[CallToolResult, ResultadoBusqueda]:
        """
        Search Ecuador public procurement procedures (SERCOP / OCDS open data).

        Useful for journalists, researchers and citizens looking for contracts,
        tenders, buyers or suppliers. Requires a keyword of at least 3 characters.
        Year defaults to the current calendar year and falls back to prior years
        when year=0; `year` in the result is the one that matched, and later
        pages stay in it. SERCOP has no stable order: the same page returns
        different rows on each call, so paging repeats some processes and
        misses others; use get_resumen_compras to total a buyer. Results
        are cached ~30 minutes; on 429 the client cools down.

        Args:
            query: Keyword (min 3 chars), e.g. "medicinas", "vialidad", "software"
            year: Contract year (2015–current). 0 = current year + fallback
            page: Results page (1-based)
            buyer: Optional buyer/institution keyword (min 3 chars)
            supplier: Optional supplier keyword (min 3 chars)
            format: text | json
        """
        query = (query or "").strip()
        if len(query) < 3:
            raise ToolError(
                "Error: query debe tener al menos 3 caracteres (requisito de la API SERCOP)."
            )

        page = max(page, 1)
        pinned_year = year > 0
        year_arg = year if pinned_year else today_ecuador().year
        fallback = 0 if pinned_year else 2

        with tool_errors(
            "Error al buscar contratos en SERCOP",
            labels={SercopRateLimitError: "SERCOP ocupado"},
            suffix=".",
        ):
            result = await sercop_client.search_contracts(
                search=query,
                year=year_arg,
                page=page,
                buyer=buyer,
                supplier=supplier,
                fallback_years=fallback,
            )

        data = result.get("data") or []
        resolved_year = result.get("_resolved_year", year_arg)
        payload = {
            "query": query,
            "year": resolved_year,
            "total": result.get("total", len(data)),
            "page": result.get("page", page),
            "pages": result.get("pages"),
            "results": data,
            "nota": (
                "SERCOP no ordena los resultados de forma estable: la misma página trae filas "
                "distintas en cada consulta, así que recorrer las páginas repite procesos y omite "
                "otros. No sumes ni cuentes páginas; para totales por comprador usa "
                "get_resumen_compras."
            ),
        }

        def to_text(p: dict) -> str:
            rows = p.get("results") or []
            if not rows:
                # Only page 1 tries every year; later pages stay in the matched one.
                periodo = (
                    p["year"] if pinned_year or page > 1 else f"{year_arg - fallback}-{year_arg}"
                )
                return (
                    f"No se encontraron contratos para '{p['query']}' en {periodo} "
                    f"(página {page}). "
                    "Prueba otro año, buyer o supplier."
                )
            parts = [
                f"Contratos públicos (SERCOP/OCDS) — '{p['query']}' — año {p['year']}",
                f"Total: {p['total']} | Página {p.get('page')}/{p.get('pages')}",
                f"Mostrando {min(len(rows), 20)} resultados\n",
            ]
            for i, item in enumerate(rows[:20], 1):
                title = item.get("title") or item.get("ocid") or "Sin título"
                parts.append(f"{i}. {title}")
                if item.get("ocid"):
                    parts.append(f"   OCID: {item['ocid']}")
                if item.get("description"):
                    desc = str(item["description"]).replace("\n", " ").strip()
                    parts.append(f"   Descripción: {desc[:220]}")
                if comprador := sercop_client.row_buyer(item):
                    parts.append(f"   Comprador: {comprador}")
                if proveedor := sercop_client.row_supplier(item):
                    parts.append(f"   Proveedor: {proveedor}")
                if (monto := sercop_client.row_amount(item)) is not None:
                    parts.append(f"   Monto (adjudicado o estimado): USD {monto:,.2f}")
                if item.get("internal_type"):
                    parts.append(f"   Tipo: {item['internal_type']}")
                if item.get("date"):
                    parts.append(f"   Fecha: {item['date']}")
                parts.append("")
            parts.append(f"Nota: {p['nota']}")
            parts.append("Tip: Usa get_contrato_info(ocid='...') para el expediente OCDS completo.")
            return "\n".join(parts)

        return render_structured(payload, format, text_builder=to_text)
