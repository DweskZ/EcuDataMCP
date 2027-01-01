from typing import Annotated, Literal

from mcp.server.mcpserver import MCPServer
from mcp.types import CallToolResult

from helpers.format_out import render_structured
from helpers.logging import log_tool
from helpers.result_types import ResultadoSerie, ResultadoTabla
from helpers.sources import ipc_client
from helpers.sources.ipc_client import Ciudad
from helpers.tool_errors import tool_errors
from helpers.tool_meta import READ_ONLY

_AVISO = (
    "Cálculo informativo de EcuDataMCP, un proyecto independiente: no es una estadística oficial. "
    "Cita junto a él la inflación oficial del INEC."
)
_ALCANCE = (
    "La canasta se mantiene fija y los precios son los promedios que el INEC mide en la ciudad "
    "elegida, no los de tus compras. El IPC solo cubre consumo: deja fuera ahorro, impuestos "
    "sobre la renta y pagos de deudas, como la cuota de una hipoteca."
)


def _es(valor: float, decimales: int = 2) -> str:
    return f"{valor:.{decimales}f}".replace(".", ",")


def _nombre(ciudad: str) -> str:
    if ciudad in ("costa", "sierra"):
        return f"región {ciudad.capitalize()}"
    return ciudad.replace("_", " ").title() if ciudad != "nacional" else "nacional"


def register_ipc_tools(mcp: MCPServer) -> None:
    @mcp.tool(
        title="Ver las ponderaciones e índices del IPC",
        description=(
            "Ecuador's CPI (IPC, INEC) basket by CCIF division or group: official weight, latest "
            "index and 12-month change, national or for 9 cities. Its codes are what "
            "ipc_indice_personal takes."
        ),
        annotations=READ_ONLY,
    )
    @log_tool
    async def ipc_ponderaciones(
        ciudad: Ciudad = "nacional",
        nivel: Literal["division", "grupo"] = "division",
        format: Literal["text", "json"] = "text",
    ) -> Annotated[CallToolResult, ResultadoTabla]:
        """
        Weights and price indices of the CPI basket (base July 2025 - June 2026 = 100).

        Weights come from the ENIGHUR 2024-2025 household budget survey and are
        given as percentages of the chosen domain's basket. They are at the
        prices of the base year, not today's. The 12-month change uses INEC's
        spliced series before July 2026.

        Args:
            ciudad: Domain; one of 9 cities, a region or nacional (default).
            nivel: division (13) or grupo (43, e.g. 041 rent).
            format: text | json
        """
        with tool_errors("Error al consultar el IPC del INEC"):
            ipc = await ipc_client.get_ipc(ciudad)

        mes = ipc["meses"][-1]
        antes = ipc_client.un_anio_antes(mes)
        filas = [
            {
                "codigo": codigo,
                "nombre": r["nombre"],
                "ponderacion_pct": round(r["peso"], 4),
                "indice": round(r["indices"][mes], 4),
                "variacion_anual_pct": round(
                    (r["indices"][mes] / r["indices"][antes] - 1) * 100, 4
                ),
            }
            for codigo, r in ipc["rubros"].items()
            if r["nivel"] in ("total", nivel)
        ]
        result = {
            "source": ipc_client.FUENTE,
            "url_fuente": ipc_client.PAGINA_URL,
            "archivos_fuente": ipc["urls"],
            "ciudad": ciudad,
            "periodo": mes,
            "filas": filas,
            "notas": [
                "Las ponderaciones salen de la ENIGHUR 2024-2025 y están a precios del año base."
            ],
        }

        def to_text(data: dict) -> str:
            parts = [f"Canasta del IPC, {_nombre(ciudad)}, {mes}", ""]
            parts += [
                f"- {f['codigo']} {f['nombre']}: {_es(f['ponderacion_pct'])} % de la canasta, "
                f"índice {_es(f['indice'])}, {_es(f['variacion_anual_pct'])} % en 12 meses"
                for f in data["filas"]
            ]
            parts += ["", *data["notas"], f"Fuente: {data['source']}. {data['url_fuente']}"]
            return "\n".join(parts)

        return render_structured(result, format, text_builder=to_text)

    @mcp.tool(
        title="Calcular la inflación personal",
        description=(
            "Personal inflation in Ecuador: price change of a person's own spending by CPI "
            "category, beside INEC's official rate, with what each category adds. An estimate, "
            "not an official statistic. Codes from ipc_ponderaciones; the official CPI alone is "
            "in search_inec_publicaciones."
        ),
        annotations=READ_ONLY,
    )
    @log_tool
    async def ipc_indice_personal(
        gasto: dict[str, float] | None = None,
        ciudad: Ciudad = "nacional",
        periodo: str = "",
        desde: str = "",
        format: Literal["text", "json"] = "text",
    ) -> Annotated[CallToolResult, ResultadoSerie]:
        """
        Inflation of one person's or household's basket, compared with the official CPI.

        The spending is turned into quantities at the prices of `periodo` and
        that fixed basket is priced in both months. Categories left out count
        as zero. With no `gasto` the basket is INEC's own, which gives back the
        published index from July 2026 on; do not pass INEC's weights as
        `gasto`, since they are at base-year prices. When the comparison
        starts before July 2026 it uses INEC's spliced series and does not add
        up exactly: `verificacion` gives the gap for the official basket.

        The divisions are 01 food, 02 alcohol and tobacco, 03 clothing,
        04 housing, water, electricity and gas, 05 furniture and household
        goods, 06 health, 07 transport, 08 information and communication,
        09 recreation, 10 education, 11 restaurants and hotels, 12 insurance
        and financial services, 13 personal care and other. Groups
        have three digits: 041 is rent. Leave out savings and loan payments.

        Args:
            gasto: Spending by CCIF code at today's prices, all monthly or all in %, e.g.
                {"01": 250, "041": 300, "07": 80}. Division or group, not both of the same.
            ciudad: Whose prices to use; one of 9 cities, a region or nacional (default).
            periodo: Last month, AAAA-MM; default the latest published.
            desde: First month, AAAA-MM, from 2025-07; default 12 months before periodo.
            format: text | json
        """
        with tool_errors("Error al calcular la inflación personal", raw=(ValueError,)):
            ipc = await ipc_client.get_ipc(ciudad)
            calculo = ipc_client.indice_personal(ipc, gasto, periodo, desde)

        notas = [_AVISO, _ALCANCE]
        control = calculo["verificacion"]
        if calculo["desde"] < ipc_client.BASE_NUEVA:
            notas.append(
                "Antes de julio de 2026 el INEC medía los precios con la canasta de 2014, y las "
                "series empalmadas ya no suman exacto. Con las ponderaciones oficiales este método "
                f"da {_es(control['con_ponderaciones_oficiales_pct'])} % frente al "
                f"{_es(control['publicado_pct'])} % del índice del INEC; con otro gasto la "
                "imprecisión puede ser mayor."
            )
            if ciudad != "nacional":
                notas.append(
                    "La variación oficial de la ciudad o región sale de los índices del INEC, que "
                    "publicará esas variaciones anuales desde julio de 2027."
                )
        result = {
            "source": ipc_client.FUENTE,
            "url_fuente": ipc_client.PAGINA_URL,
            "archivos_fuente": ipc["urls"],
            "ciudad": ciudad,
            "canasta": "gasto indicado" if gasto is not None else "canasta oficial del INEC",
            **calculo,
            "formula": (
                "cantidad = gasto / índice del rubro en el mes final; inflación = costo de esas "
                "cantidades en el mes final / su costo en el mes inicial - 1"
            ),
            "notas": notas,
        }

        def to_text(data: dict) -> str:
            parts = [
                (
                    f"Inflación personal ({data['canasta']}, precios: {_nombre(ciudad)}), de "
                    f"{data['desde']} a {data['hasta']}: {_es(data['inflacion_personal_pct'])} %"
                ),
                f"Inflación oficial: {_es(data['inflacion_oficial_pct'])} %",
                f"Diferencia: {_es(data['diferencia_pp'])} puntos",
                "",
                "Aporte de cada rubro, en puntos:",
            ]
            parts += [
                f"- {r['codigo']} {r['nombre']}: {_es(r['aporte_pp'])} (sus precios variaron "
                f"{_es(r['variacion_pct'])} %; pesa {_es(r['peso_pct'], 1)} % de esta canasta y "
                f"{_es(r['peso_ipc_pct'], 1)} % de la oficial)"
                for r in data["rubros"]
            ]
            parts += ["", *data["notas"], f"Fuente: {data['source']}. {data['url_fuente']}"]
            return "\n".join(parts)

        return render_structured(result, format, text_builder=to_text)
