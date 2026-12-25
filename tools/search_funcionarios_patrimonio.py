from typing import Annotated, Literal

from mcp.server.mcpserver import MCPServer
from mcp.types import CallToolResult

from helpers.format_out import render_structured
from helpers.logging import log_tool
from helpers.result_types import ResultadoBusqueda
from helpers.sources import radiografia_politica_client
from helpers.tool_errors import tool_errors
from helpers.tool_meta import READ_ONLY


def _usd(value: float | None) -> str:
    return "s/d" if value is None else f"USD {value:,.2f}"


def _n(value: int | None) -> str:
    return "s/d" if value is None else str(value)


def _impuesto(value: float | dict | None) -> str:
    """An amount, or every contradictory amount the source has for that year."""
    if isinstance(value, dict):
        return f"EN CONFLICTO en la fuente ({' o '.join(_usd(v) for v in value['valores'])})"
    return _usd(value)


def register_search_funcionarios_patrimonio_tool(mcp: MCPServer) -> None:
    @mcp.tool(
        title="Patrimonio e impuestos de funcionarios públicos (Radiografía Política, FCD)",
        description=(
            "Public officials' and candidates' sworn asset declarations (net worth, assets, "
            "liabilities, houses, cars, companies), SRI tax paid per year and education, from "
            "FCD's Radiografía Política; `alcance=judicial` for judges and prosecutors."
        ),
        annotations=READ_ONLY,
    )
    @log_tool
    async def search_funcionarios_patrimonio(
        query: str = "",
        cargo: str = "",
        funcion: str = "",
        alcance: radiografia_politica_client.Alcance = "politica",
        con_patrimonio: bool = False,
        orden: Literal["nombre", "patrimonio"] = "nombre",
        limit: int = 20,
        offset: int = 0,
        format: Literal["text", "json"] = "text",
    ) -> Annotated[CallToolResult, ResultadoBusqueda]:
        """
        Profiles from Radiografía Política, an open-data observatory of the
        Fundación Ciudadanía y Desarrollo (radiografiapolitica.org, licence
        CC-BY-SA, cite FCD). `alcance="politica"`: 850 current and past
        officials and candidates (Asamblea, Ejecutivo, Corte Nacional,
        Corte Constitucional, CPCCS, CNE, Procuraduría), 259 of them with an
        asset declaration. `alcance="judicial"`: 912 judges and prosecutors
        (judicial.radiografiapolitica.org), 870 with a declaration.

        Each person: posts held, branch (función), gender, every asset
        declaration (date, net worth, assets, liabilities, number of houses,
        cars and companies, post at the time), education (field, profession,
        undergraduate, graduate and PhD degrees) and, per year, the income
        tax (impuesto a la renta) and currency-outflow tax (ISD) paid.
        When FCD's API holds different amounts for the same person, year and
        tax, the value is `{"conflicto": true, "valores": [...]}`: quote none
        of them as the tax paid. Amounts in USD. FCD compiles them from the Contraloría's sworn
        declarations and the SRI: those are the primary sources.

        Args:
            query: Part of the person's name, e.g. "Lasso".
            cargo: Part of the post, e.g. "Asambleísta", "Corte Nacional", "Agente Fiscal de Pichincha".
            funcion: Branch: Legislativa, Ejecutiva, Judicial, Electoral, Transparencia y Control Social...
            alcance: politica (default) | judicial
            con_patrimonio: Only people with an asset declaration.
            orden: nombre (default) | patrimonio (latest net worth, highest first)
            limit: People per page (max 50).
            offset: People to skip.
            format: text | json
        """
        with tool_errors("Error al consultar Radiografía Política", labels={ValueError: "Error"}):
            result = await radiografia_politica_client.search_funcionarios(
                query, cargo, funcion, alcance, con_patrimonio, orden, limit, offset
            )

        def to_text(data: dict) -> str:
            lines = [
                (
                    f"Radiografía Política (FCD, {data['alcance']}): {data['total']} de "
                    f"{data['personas_en_la_base']} personas "
                    f"({data['con_declaracion_patrimonial']} con declaración patrimonial)"
                ),
                "",
            ]
            for p in data["funcionarios"]:
                lines.append(f"- {p['nombre']} ({'; '.join(p['cargos']) or 's/d'}) {p['url']}")
                for d in p["declaraciones_patrimonio"][:3]:
                    lines.append(
                        f"  declaración {d['fecha_declaracion'] or 's/f'}: patrimonio "
                        f"{_usd(d['patrimonio'])}, activos {_usd(d['activos'])}, pasivos "
                        f"{_usd(d['pasivos'])}, casas {_n(d['numero_casas'])}, carros "
                        f"{_n(d['numero_carros'])}, compañías {_n(d['numero_companias'])}"
                    )
                if p["impuestos_sri"]:
                    anio, imp = next(iter(p["impuestos_sri"].items()))
                    lines.append(
                        f"  SRI {anio}: renta {_impuesto(imp.get('impuesto_renta'))}, ISD "
                        f"{_impuesto(imp.get('impuesto_salida_divisas'))}"
                    )
                    otros = [
                        a
                        for a, i in p["impuestos_sri"].items()
                        if a != anio and any(isinstance(v, dict) for v in i.values())
                    ]
                    if otros:
                        lines.append(
                            f"  SRI: otros años con valores en conflicto: {', '.join(otros)} "
                            "(ver format=json)"
                        )
                if p["estudios"]:
                    e = p["estudios"]
                    lines.append(
                        f"  estudios: {e['profesion'] or 's/d'} ({e['area'] or 's/d'}), posgrados "
                        f"{e['titulos_posgrado']}, PhD {e['titulos_phd']}"
                    )
            lines += ["", f"Licencia: {data['licencia']}"]
            lines.extend(f"Nota: {n}" for n in data["notas"])
            return "\n".join(lines)

        return render_structured(result, format, text_builder=to_text)
