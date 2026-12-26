from itertools import groupby
from typing import Annotated, Literal

from mcp.server.mcpserver import MCPServer
from mcp.types import CallToolResult

from helpers.format_out import render_structured
from helpers.logging import log_tool
from helpers.result_types import ResultadoTabla
from helpers.sources import combustibles_client
from helpers.tool_errors import tool_errors
from helpers.tool_meta import READ_ONLY


def register_get_precios_combustibles_tool(mcp: MCPServer) -> None:
    @mcp.tool(
        title="Ver precios de combustibles",
        description=(
            "Fuel prices at EP Petroecuador terminals by product and sector (gasoline, "
            "diesel, jet fuel, LPG...), with unit, IVA and validity dates. In force by "
            "default; anio/mes for the history since 2018. Not the pump price."
        ),
        annotations=READ_ONLY,
    )
    @log_tool
    async def get_precios_combustibles(
        anio: int | None = None,
        mes: int | None = None,
        query: str = "",
        format: Literal["text", "json"] = "text",
    ) -> Annotated[CallToolResult, ResultadoTabla]:
        """
        Prices EP Petroecuador charges the fuel distributors at its terminals,
        read from the PDFs it publishes. They are not the pump price.

        Each row has product, sector (as the PDF groups it; null when it does
        not), price, unit (most products per gallon; LPG and asphalt per kg,
        natural gas per million BTU, marine gasoil per tonne), the IVA rate
        included, the validity dates and the document it comes from.

        Without anio it returns the prices in force: automotive and fishing,
        aviation (weekly) and the latest monthly document with every sector.
        The history has one document per month since January 2018. A month
        revised midway has several ("Mayo 2025" and "Mayo (3) 2025") that can
        state different prices for the same dates: compare `documento`. Jet
        fuel left the monthly documents in 2025, so its later history is not
        available here.

        Args:
            anio: Year of the history, 2018 on; needs mes or query. With
                query alone it returns that product for the whole year.
            mes: Month (1-12) the price takes effect; requires anio. Since
                2020 a price runs from around the 12th to the 11th of the
                next month.
            query: Words that must appear in the product or sector, e.g.
                "extra automotriz", "diesel", "jet".
            format: text | json
        """
        with tool_errors(
            "Error al consultar los precios de combustibles", labels={ValueError: "Error"}
        ):
            result = await combustibles_client.get_precios(anio=anio, mes=mes, query=query)

        def to_text(data: dict) -> str:
            parts = [f"Precios de combustibles de EP Petroecuador ({data['total']} fila(s))"]
            if data.get("aviso"):
                parts += ["", f"Aviso: {data['aviso']}"]
            if not data["precios"]:
                parts += ["", "Ningún producto o sector coincide con la búsqueda."]
            for (documento, vigencia), filas in groupby(
                data["precios"], key=lambda p: (p["documento"], p["vigencia"])
            ):
                parts += ["", f"{documento} — vigencia: {vigencia or 'no indicada'}"]
                for p in filas:
                    iva = p["iva_incluido_pct"]
                    detalle = [
                        f"sector {p['sector']}" if p["sector"] else None,
                        f"incluye IVA {iva}%" if iva is not None else "IVA no indicado",
                        f"precio {p['tipo_precio']}" if p["tipo_precio"] else None,
                    ]
                    parts.append(
                        f"- {p['producto']}: {p['precio']:.6f} {p['unidad']} "
                        f"({', '.join(d for d in detalle if d)})"
                    )
            parts += ["", f"Nota: {data['nota']}", f"Fuente: {data['url_fuente']}"]
            parts += [f"- {d['documento']}: {d['url']}" for d in data["documentos"]]
            return "\n".join(parts)

        return render_structured(result, format, text_builder=to_text)
