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


# Deflating is arithmetic on a published index, but the index may not fit the amount.
_ALCANCE_REAL = (
    "El IPC mide precios de consumo de los hogares. Sirve para salarios e ingresos; para ventas, "
    "recaudación o presupuesto es una aproximación, porque sus precios pueden variar distinto."
)


def _es(valor: float, decimales: int = 2) -> str:
    return f"{valor:.{decimales}f}".replace(".", ",")


def _usd(valor: float) -> str:
    """1234.5 -> '1.234,50'."""
    return f"{valor:,.2f}".translate(str.maketrans(",.", ".,"))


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

    @mcp.tool(
        title="Convertir montos a dólares constantes",
        description=(
            "Real values: dollar amounts of Ecuador (wages, sales, tax revenue) from several "
            "periods in constant dollars of one, with INEC's CPI, and the change before and "
            "after inflation. Get the amounts from their own tool first."
        ),
        annotations=READ_ONLY,
    )
    @log_tool
    async def ipc_valores_reales(
        montos: dict[str, float],
        precios_de: str = "",
        ciudad: Ciudad = "nacional",
        format: Literal["text", "json"] = "text",
    ) -> Annotated[CallToolResult, ResultadoSerie]:
        """
        Dollar amounts of different periods at the prices of one period.

        real amount = nominal amount * CPI of `precios_de` / CPI of its own
        period. The CPI of a year or quarter is the average of its months, and
        all of them must be published: for the current year give months or
        quarters. Periods before July 2026 use INEC's spliced series, so a
        comparison may cross the change of base. The national index starts in
        January 2000, with the dollar: earlier amounts were in sucres and are
        refused. Cities and regions start in 2005, Santo Domingo in 2015.

        The amounts are the caller's: this tool does not check them. Any unit
        works (USD, millions of USD) if it is the same for all.

        Args:
            montos: Nominal amount by period, e.g. {"2015": 354, "2025": 470}. Periods are
                AAAA, AAAA-MM or a quarter AAAA-T1.
            precios_de: Period whose prices to use, or "ultimo" for the last month published;
                default the last period of montos.
            ciudad: Whose prices to use; one of 9 cities, a region or nacional (default).
            format: text | json
        """
        with tool_errors("Error al convertir a dólares constantes", raw=(ValueError,)):
            periodos, base = ipc_client.leer_montos(montos, precios_de)
            desde = min(
                ipc_client.meses_del_periodo(p)[0]
                for p in (*periodos, *([base] if base != "ULTIMO" else []))
            )
            serie = await ipc_client.get_total(ciudad, desde)
            calculo = ipc_client.valores_reales(serie["indices"], periodos, base)

        notas = [_ALCANCE_REAL]
        if len({len(ipc_client.meses_del_periodo(p)) for p in periodos}) > 1:
            notas.append(
                "Los periodos duran distinto: si los montos son totales, como ventas o recaudación, "
                "no compares un mes con un año."
            )
        if desde[:4] == "2000":
            notas.append(
                "En 2000 los precios casi se duplicaron durante la dolarización: un promedio de "
                "ese año es poco preciso."
            )
        empalme = desde < ipc_client.BASE_NUEVA
        if empalme:
            notas.append(
                "Hasta junio de 2026 el índice sale de la serie empalmada que el INEC publica "
                "para unir las bases anteriores con la actual."
            )
        result = {
            "source": ipc_client.FUENTE,
            "url_fuente": ipc_client.PAGINA_URL,
            "archivos_fuente": serie["urls"],
            "indice": f"IPC general, {_nombre(ciudad)}",
            "ciudad": ciudad,
            **calculo,
            "formula": (
                f"monto real = monto nominal × IPC de {calculo['precios_de']} "
                f"({_es(calculo['indice_base'])}) / IPC del periodo del monto; el IPC de un año o "
                "trimestre es el promedio de sus meses"
            ),
            "cita": (
                f"Cálculo de EcuDataMCP en dólares constantes de {calculo['precios_de']}, con el "
                f"IPC general ({_nombre(ciudad)}) del INEC, base julio 2025 - junio 2026 = 100"
                f"{', serie empalmada' if empalme else ''}."
            ),
            "notas": notas,
        }

        def to_text(data: dict) -> str:
            parts = [f"Montos en dólares constantes de {data['precios_de']}", ""]
            parts += [
                f"- {f['periodo']}: {_usd(f['monto_nominal'])} nominal = "
                f"{_usd(f['monto_real'])} real (IPC {_es(f['indice'])}, factor "
                f"{_es(f['factor'], 4)})"
                for f in data["filas"]
            ]
            cambio = data["cambio"]
            if cambio:
                parts += ["", f"De {cambio['desde']} a {cambio['hasta']}:"]
                if cambio["real_pct"] is not None:
                    parts += [
                        f"- Cambio nominal: {_es(cambio['nominal_pct'])} %",
                        f"- Cambio real, sin la inflación: {_es(cambio['real_pct'])} %",
                    ]
                parts.append(f"- Precios: {_es(cambio['precios_pct'])} %")
            parts += ["", f"Fórmula: {data['formula']}.", *data["notas"]]
            parts += [data["cita"], f"Fuente: {data['source']}. {data['url_fuente']}"]
            return "\n".join(parts)

        return render_structured(result, format, text_builder=to_text)
