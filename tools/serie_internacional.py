"""International sources with Ecuador data behind one tool.

World Bank WDI (and its other databases), the World Bank's Poverty and Inequality
Platform, IRENA's electricity statistics, Ember's electricity data, XM Colombia's hourly
interconnection flows, UN Comtrade, the IMF, WHO, ILOSTAT and UNHCR each
answer "give me a series for Ecuador" but take different filters. One tool
with a `fuente` selector keeps tools/list small (the same pattern as
search_archivos); the per-source clients are separate.
"""

from typing import Annotated, Any, Literal

from mcp.server.mcpserver import MCPServer
from mcp.types import CallToolResult

from helpers.format_out import cap_rows, max_response_bytes, render_structured
from helpers.logging import log_tool
from helpers.result_types import ResultadoSerie
from helpers.sources import (
    comtrade_client,
    ember_client,
    ilo_client,
    imf_client,
    irena_client,
    pip_client,
    uis_client,
    unhcr_client,
    unicef_client,
    wdi_client,
    who_client,
    xm_client,
)
from helpers.tool_errors import tool_errors
from helpers.tool_meta import READ_ONLY

Fuente = Literal[
    "wdi", "pip", "irena", "ember", "xm", "comtrade", "imf", "who", "ilo", "unhcr", "unicef", "uis"
]


def _year(value: str, name: str) -> int | None:
    if not value:
        return None
    try:
        return int(value[:4])
    except ValueError as e:
        raise ValueError(f"`{name}` debe ser un año (AAAA) para esta fuente.") from e


async def _sdmx(client: Any, name: str, p: dict[str, Any]) -> dict[str, Any]:
    if not p["indicador"]:
        return {"fuente": name, **await client.search_flujos(p["query"], p["limit"])}
    return {
        "fuente": name,
        **await client.get_serie(
            p["indicador"],
            clave=p["clave"],
            pais=p["pais"],
            desde=p["desde"],
            hasta=p["hasta"],
            ultimos=p["ultimos"],
        ),
    }


async def _run(fuente: str, p: dict[str, Any]) -> dict[str, Any]:
    if fuente == "wdi":
        if p["base"].strip().lower() == "lista":
            return {"fuente": "wdi", **await wdi_client.list_bases(p["query"], 200)}
        # Only a named database is passed on; WDI is the client's default.
        base = {"base": p["base"]} if p["base"] else {}
        if not p["indicador"] and p["query"].strip().lower() == "principales":
            main = [{"indicador": k, "nombre": v} for k, v in wdi_client.PRINCIPALES.items()]
            return {
                "fuente": "wdi",
                "indicadores": main,
                "total": len(main),
                "total_catalogo": len(main),
                "url_fuente": "https://data.worldbank.org/indicator",
            }
        if p["indicador"]:
            return {
                "fuente": "wdi",
                **await wdi_client.get_indicador(
                    p["indicador"],
                    pais=p["pais"],
                    desde=_year(p["desde"], "desde"),
                    hasta=_year(p["hasta"], "hasta"),
                    **base,
                ),
            }
        return {
            "fuente": "wdi",
            **await wdi_client.search_indicadores(p["query"], p["limit"], **base),
        }
    if fuente == "pip":
        return {
            "fuente": "pip",
            **await pip_client.get_pobreza(
                pais=p["pais"],
                desde=_year(p["desde"], "desde"),
                hasta=_year(p["hasta"], "hasta"),
            ),
        }
    if fuente == "irena":
        return {
            "fuente": "irena",
            **await irena_client.get_electricidad(
                pais=p["pais"],
                tecnologia=p["tecnologia"],
                tipo=p["tipo"],
                conexion=p["conexion"],
                desde=_year(p["desde"], "desde"),
                hasta=_year(p["hasta"], "hasta"),
            ),
        }
    if fuente == "ember":
        if not p["indicador"]:
            return {
                "fuente": "ember",
                **await ember_client.search_indicadores(p["query"], p["limit"]),
            }
        return {
            "fuente": "ember",
            **await ember_client.get_serie(
                p["indicador"],
                pais=p["pais"],
                frecuencia=p["frecuencia"],
                desde=p["desde"],
                hasta=p["hasta"],
            ),
        }
    if fuente == "comtrade":
        if not p["periodo"] and p["hasta"] and p["hasta"] != p["desde"]:
            raise ValueError(
                "Comtrade entrega un solo período por llamada: usa `periodo` y haz una llamada "
                "por cada año o mes del rango."
            )
        return {
            "fuente": "comtrade",
            **await comtrade_client.get_comercio(
                pais=p["pais"],
                periodo=p["periodo"] or p["desde"],
                socio=p["socio"],
                cmd=p["cmd"],
                flujo=p["flujo"],
                frecuencia=p["frecuencia"],
            ),
        }
    if fuente == "imf":
        return await _sdmx(imf_client, "imf", p)
    if fuente == "ilo":
        return await _sdmx(ilo_client, "ilo", p)
    if fuente == "unicef":
        return await _sdmx(unicef_client, "unicef", p)
    if fuente == "uis":
        if p["indicador"]:
            return {
                "fuente": "uis",
                **await uis_client.get_indicador(
                    p["indicador"],
                    pais=p["pais"],
                    desde=_year(p["desde"], "desde"),
                    hasta=_year(p["hasta"], "hasta"),
                ),
            }
        return {"fuente": "uis", **await uis_client.search_indicadores(p["query"], p["limit"])}
    if fuente == "who":
        if p["indicador"]:
            return {
                "fuente": "who",
                **await who_client.get_indicador(
                    p["indicador"],
                    pais=p["pais"],
                    desde=_year(p["desde"], "desde"),
                    hasta=_year(p["hasta"], "hasta"),
                ),
            }
        return {"fuente": "who", **await who_client.search_indicadores(p["query"], p["limit"])}
    if fuente == "unhcr":
        return {
            "fuente": "unhcr",
            **await unhcr_client.get_poblacion(
                pais=p["pais"],
                origen=p["socio"],
                desde=_year(p["desde"], "desde"),
                hasta=_year(p["hasta"], "hasta"),
            ),
        }
    if not p["desde"] or not p["hasta"]:
        raise ValueError("xm requiere `desde` y `hasta` (AAAA-MM-DD, máximo 366 días).")
    return {
        "fuente": "xm",
        **await xm_client.get_intercambio(
            p["desde"], p["hasta"], sentido=p["sentido"], agregacion=p["agregacion"]
        ),
    }


_SDMX_NAME = {"imf": "FMI", "ilo": "OIT ILOSTAT", "unicef": "UNICEF"}


def _pct(value: float | None) -> str:
    return "s/d" if value is None else f"{value * 100:.2f} %"


def _v(value: Any) -> Any:
    return "s/d" if value is None else value


# Text output: rows per answer, and observations shared among the SDMX series shown.
_MAX_ROWS = 300
_MAX_SERIES = 60
_MAX_OBS = 600


def _sdmx_unit(serie: dict) -> str:
    """The unit as the source declares it. IMF flows carry it as a dimension
    (already in the label), so nothing is added when there is none there."""
    unit, mult = serie.get("unidad"), serie.get("multiplicador")
    text = f"unidad: {unit or 'no declarada por la fuente'}"
    if mult and mult["exponente"] != 0:
        power = f" (×10^{mult['exponente']})" if mult["exponente"] is not None else ""
        text += f"; valores expresados en {mult['nombre']}{power}"
        if "1000" in str(unit):
            # NUTRITION: unit "1000" and multiplier "Thousands" say the same thing.
            text += "; unidad y multiplicador pueden ser la misma escala, no los acumules"
    return text


def _sdmx_obs(obs: dict) -> str:
    extra = [obs[k] for k in ("estado", "nota") if obs.get(k)]
    if "unidad" in obs:
        extra.insert(0, _sdmx_unit(obs))
    return f"{obs['periodo']}: {_v(obs['valor'])}" + (f" ({'; '.join(extra)})" if extra else "")


def _socio(r: dict) -> str:
    """Comtrade partner; code 0 is the whole world, not a country."""
    return "Mundo (0)" if str(r["socio_codigo"]) == "0" else str(r["socio_codigo"])


def _to_text(data: dict) -> str:
    src = data["fuente"]
    # WDI is database 2; any other base is named by its id.
    wb = "WDI" if data.get("base", 2) == 2 else f"Banco Mundial (base {data['base']})"
    if src == "wdi" and "bases" in data:
        parts = [
            f"Bases de datos del Banco Mundial — {data['total']} de {data['total_bases']}",
            "",
        ]
        parts += [
            f"- base={b['base']} ({b['codigo']}): {b['nombre']}, actualizada {b['ultima_actualizacion']}"
            for b in data["bases"]
        ]
        parts.append("Pasa el id o el código como `base`, con `indicador` o `query`.")
    elif src == "wdi" and "indicadores" in data:
        parts = [
            (
                f"{wb} — {data['total']} indicador(es) de {data['total_catalogo']} "
                f"(mostrando {len(data['indicadores'])})"
            ),
            "",
        ]
        parts += [f"- {i['indicador']}: {i['nombre']}" for i in data["indicadores"]]
    elif src == "wdi":
        parts = [
            f"{wb} — {data.get('nombre') or data['indicador']} ({data['indicador']}), {data['pais']}",
            (
                f"{data['total_registros']} año(s) con dato, {data['anios_sin_dato']} sin dato"
                if "anios_sin_dato" in data
                else f"{data['total_registros']} dato(s); el año de cada país puede diferir. "
                f"Sin dato: {', '.join(data['sin_dato']) or 'ninguno'}"
            ),
            "",
        ]
        if data.get("aviso_proyecciones"):
            parts.insert(2, f"Aviso: {data['aviso_proyecciones']}")
        parts += [
            f"- {r['pais'] + ', ' if 'pais' in r else ''}{r['anio']}: {r['valor']}"
            + (" (proyección)" if r.get("proyeccion") else "")
            for r in data["serie"]
        ]
    elif src == "pip":
        parts = [
            f"PIP — pobreza y desigualdad, {data['pais']}: {data['total_registros']} año(s) con encuesta",
            "",
        ]
        parts += [
            f"- {r['anio']} ({r['cobertura']}, {r['encuesta']}, {r['bienestar']}): "
            f"pobreza {_pct(r['pobreza'])} con línea de {r['linea_pobreza']} USD/día, "
            f"Gini {_v(r['gini'])}, media {_v(r['media'])}, mediana {_v(r['mediana'])}"
            for r in data["serie"]
        ]
        parts += ["", f"Nota: {data['nota']}"]
    elif src == "irena":
        parts = [
            f"IRENA — {data['pais']}: {data['total_registros']} registro(s) ({data['tabla']})",
            "",
        ]
        parts += [
            f"- {r['tecnologia']} | {r['tipo']} | {r['anio']}: {_v(r['valor'])}"
            for r in data["registros"][:300]
        ]
        if data["total_registros"] > 300:
            parts.append(f"... y {data['total_registros'] - 300} más (usa format=json)")
    elif src == "ember" and "indicadores" in data:
        parts = [
            (
                f"Ember — {data['total']} indicador(es) de {data['total_catalogo']} "
                f"(mostrando {len(data['indicadores'])}; indicador = métrica/fuente)"
            ),
            "",
        ]
        parts += [f"- {i['indicador']}: {i['nombre']} ({i['unidad']})" for i in data["indicadores"]]
    elif src == "ember":
        parts = [
            (
                f"Ember — {data['nombre']} ({data['indicador']}), {data['pais']}, "
                f"{data['frecuencia']}, en {data['unidad']}: {data['total_registros']} periodo(s)"
            ),
            "",
        ]
        for r in data["registros"][-120:]:
            vals = ", ".join(f"{k}: {v}" for k, v in r["valores"].items() if v is not None)
            parts.append(f"- {r['periodo']}: {vals or 's/d'}")
        if data["total_registros"] > 120:
            parts.append(
                f"(últimos 120 de {data['total_registros']}; acota con desde/hasta o usa format=json)"
            )
        parts.append("Licencia: CC BY 4.0 (Ember, vía Our World in Data)")
        if data.get("nota"):
            parts.append(f"Nota: {data['nota']}")
    elif src == "comtrade":
        parts = [
            f"UN Comtrade — reportero {data['reportero']}, {data['total_registros']} registro(s)",
        ]
        if data["truncado_500"]:
            parts.append("Aviso: la vista previa pública topa en 500 filas; acota socio/cmd.")
        parts.append("")
        parts += [
            f"- {r['periodo']} | {r['flujo']} | socio {_socio(r)} | HS {r['producto_hs']}: "
            f"USD {_v(r['valor_usd'])}"
            for r in data["registros"][:_MAX_ROWS]
        ]
        if len(data["registros"]) > _MAX_ROWS:
            parts.append(f"... y {len(data['registros']) - _MAX_ROWS} más (usa format=json)")
        if data.get("nota"):
            parts.append(f"Nota: {data['nota']}")
    elif src in _SDMX_NAME and "flujos" in data:
        parts = [
            (
                f"{_SDMX_NAME[src]} — {data['total']} flujo(s) de {data['total_catalogo']} "
                f"(mostrando {len(data['flujos'])})"
            ),
            "",
        ]
        parts += [f"- {f['flujo']}: {f['nombre']}" for f in data["flujos"]]
        if not data["flujos"]:
            parts.append(
                "Ningún flujo coincide: los nombres están en inglés (p. ej. price, mortality); "
                "prueba otra palabra o sin query."
            )
    elif src in _SDMX_NAME:
        dims = ".".join(d["id"] for d in data["dimensiones"])
        parts = [
            (
                f"{_SDMX_NAME[src]} — {data['flujo']} ({data.get('titulo') or 'sin título'}), "
                f"clave {data['clave_consulta']}"
            ),
            f"{data['total_series']} serie(s); orden de dimensiones: {dims}",
            "",
        ]
        shown = data["series"][:_MAX_SERIES]
        per_series = max(6, _MAX_OBS // max(1, len(shown)))
        for serie in shown:
            label = " | ".join(d["nombre"] for d in serie["dimensiones"].values())
            if src != "imf" or serie.get("unidad") or serie.get("multiplicador"):
                label += f" [{_sdmx_unit(serie)}]"
            rows = serie["observaciones"]
            obs = ", ".join(_sdmx_obs(o) for o in rows[-per_series:]) or "sin observaciones"
            if len(rows) > per_series:
                obs += (
                    f"\n    (últimas {per_series} de {len(rows)} observaciones; "
                    "acota la clave o usa format=json)"
                )
            parts.append(f"- {serie['clave']} — {label}\n    {obs}")
        if data["total_series"] > _MAX_SERIES:
            parts.append(
                f"... y {data['total_series'] - _MAX_SERIES} serie(s) más (acota la clave)"
            )
    elif src == "who" and "indicadores" in data:
        parts = [
            (
                f"OMS GHO — {data['total']} indicador(es) de {data['total_catalogo']} "
                f"(mostrando {len(data['indicadores'])})"
            ),
            "",
        ]
        parts += [f"- {i['indicador']}: {i['nombre']}" for i in data["indicadores"]]
    elif src == "who":
        parts = [
            (
                f"OMS GHO — {data.get('nombre') or data['indicador']} ({data['indicador']}), "
                f"{data['pais']}"
            ),
            f"{data['total_registros']} registro(s)",
            "",
        ]
        if not data.get("nombre"):
            parts.insert(
                2,
                "Unidad: va en el nombre del indicador; búscalo con "
                f"query={data['indicador']} e indicador vacío.",
            )
        if data["total_registros"] > _MAX_ROWS:
            # Oldest first, so the cut must drop the oldest rows, not the latest years.
            parts.append(
                f"(los {_MAX_ROWS} registros más recientes de {data['total_registros']}; "
                "acota con desde/hasta o usa format=json)"
            )
        notes: dict[str, int] = {}
        for r in data["serie"][-_MAX_ROWS:]:
            mark = " (proyección)" if r.get("proyeccion") else ""
            if r.get("comentario"):
                mark += f" [nota {notes.setdefault(r['comentario'], len(notes) + 1)}]"
            parts.append(f"- {r['anio']} | {r['desglose'] or 'total'}: {_v(r['valor'])}{mark}")
        parts += [f"Nota {n}: {text}" for text, n in list(notes.items())[:30]]
        if len(notes) > 30:
            parts.append(f"... y {len(notes) - 30} nota(s) más (usa format=json)")
    elif src == "uis" and "indicadores" in data:
        parts = [
            (
                f"UNESCO UIS — {data['total']} indicador(es) de {data['total_catalogo']} "
                f"(mostrando {len(data['indicadores'])})"
            ),
            "",
        ]
        parts += [
            f"- {i['indicador']}: {i['nombre']} [{i['tema']}, {i['desde']}-{i['hasta']}]"
            for i in data["indicadores"]
        ]
    elif src == "uis":
        parts = [
            (
                f"UNESCO UIS — {data.get('nombre') or data['indicador']} ({data['indicador']}), "
                f"{data['pais']}"
            ),
            f"{data['total_registros']} año(s) con dato"
            + (f"; {data['ultima_actualizacion']}" if data.get("ultima_actualizacion") else ""),
            "",
        ]
        parts += [
            f"- {r['anio']}: {_v(r['valor'])}"
            + "".join(f" ({r[k]})" for k in ("magnitud", "calificador") if r[k])
            for r in data["serie"]
        ]
    elif src == "unhcr":
        parts = [
            (
                f"ACNUR — población en {data['pais']}: {data['total_registros']} registro(s) "
                f"({data['paginas_leidas']}/{data['paginas_totales']} páginas)"
            ),
        ]
        if data["truncado"]:
            parts.append(
                "Aviso: resultado truncado al tope de páginas; acota con desde/hasta o socio."
            )
        parts.append("")
        if len(data["registros"]) > _MAX_ROWS:
            # Oldest first, so the cut must drop the oldest rows, not the latest years.
            parts.append(
                f"(los {_MAX_ROWS} registros más recientes de {data['total_registros']}; "
                "acota con desde/hasta o usa format=json)"
            )
        parts += [
            f"- {r['anio']} | {r['origen']}: refugiados {_v(r['refugiados'])}, "
            f"solicitantes de asilo {_v(r['solicitantes_asilo'])}, "
            f"otras necesitadas de protección "
            f"{_v(r['otras_personas_necesitan_proteccion_internacional'])}"
            for r in data["registros"][-_MAX_ROWS:]
        ]
    else:
        parts = [
            f"XM — {data['sentido']}, {data['desde']} a {data['hasta']}: {_v(data['total_gwh'])} GWh",
            "",
        ]
        # At most 366 days, so there is nothing to cut.
        parts += [
            f"- {p}: s/d" if v is None else f"- {p}: {v} GWh"
            for p, v in data["total_por_periodo"].items()
        ]
        if data.get("nota"):
            parts += ["", f"Nota: {data['nota']}"]
    if data.get("ultimo_dato"):
        parts += ["", f"Último dato publicado: {data['ultimo_dato']}"]
    parts += ["", f"Fuente: {data.get('url_fuente')}"]
    return "\n".join(parts)


def register_serie_internacional_tools(mcp: MCPServer) -> None:
    @mcp.tool(
        title="Series internacionales con datos de Ecuador (WDI, PIP, IRENA, Ember, XM, Comtrade, FMI, OMS, OIT, ACNUR, UNICEF, UIS)",
        description=(
            "International series for Ecuador via `fuente`: wdi (World Bank; pais=LATAM compares; "
            "query=principales), pip (poverty, Gini), irena, ember (power), xm (Colombia flows), "
            "comtrade (trade), imf, who (health), ilo, unhcr (refugees), unicef, uis (education). "
            "Without indicador, wdi/who/imf/ilo/unicef/uis list their catalog (set query)."
        ),
        annotations=READ_ONLY,
    )
    @log_tool
    async def get_serie_internacional(
        fuente: Fuente,
        indicador: str = "",
        query: str = "",
        pais: str = "ECU",
        desde: str = "",
        hasta: str = "",
        tecnologia: str = "",
        tipo: Literal["ambos", "generacion", "capacidad"] = "ambos",
        conexion: Literal["All", "On-grid", "Off-grid"] = "All",
        sentido: Literal["exportaciones", "importaciones"] = "exportaciones",
        agregacion: Literal["dia", "mes"] = "dia",
        limit: int = 30,
        base: str = "",
        periodo: str = "",
        socio: str = "",
        cmd: str = "TOTAL",
        flujo: str = "ambos",
        frecuencia: Literal["A", "M"] = "A",
        clave: str = "",
        ultimos: int = 0,
        format: Literal["text", "json"] = "text",
    ) -> Annotated[CallToolResult, ResultadoSerie]:
        """
        Fetch a series from an international source, filtered to Ecuador.

        - wdi: World Bank World Development Indicators (1,400+ series, yearly).
          With `indicador` (e.g. EG.ELC.ACCS.ZS access to electricity,
          EG.ELC.LOSS.ZS grid losses, EG.USE.ELEC.KH.PC kWh per capita)
          returns the series; with only `query` (English) searches the
          catalog. Years without a value are dropped and counted. To compare
          countries set `pais` to "LATAM" (20 countries plus the Bank's own
          Latin America & Caribbean aggregate, LCN) or a list ("ECU,COL,PER"):
          each country's latest year, or every year with desde/hasta.
          query="principales" lists the main comparison indicators. `base`
          reads another World Bank database through the same route, by id or
          code: 3 or WGI (governance; ids look like GOV_WGI_CC.EST, checked
          for Ecuador); also listed, not checked: 14 gender, 16 health, 20
          quarterly public debt, 28 Findex. `base`="lista" lists the 71
          (filter with `query`). Search a base's catalog with `query` before
          asking for a series. International Debt Statistics (6) lists its
          catalog but answers no series on this route: use WDI for debt.
        - pip: World Bank Poverty and Inequality Platform, one row per survey
          year (Ecuador 1987-2025): poverty rate at the international poverty
          line, poverty gap and severity, Gini, mean and median welfare. Rates
          and Gini are fractions (0.0342 = 3.42%). The 1987, 1995 and 1998
          rows are urban only, and `tramo_comparable` marks spells that are
          not comparable. `desde`/`hasta` filter years; survey estimates, not
          interpolated.
        - irena: IRENASTAT electricity installed capacity (MW) and
          generation (GWh) by technology, 2000 to latest, on/off-grid.
        - ember: Ember's electricity data via Our World in Data (CC BY 4.0),
          yearly (`frecuencia` A, generation back to 1965) or monthly (M,
          2019 on): generation and share by source, per capita, demand, net
          imports, carbon intensity. `indicador` = metric/source, e.g.
          generation/hydro, share_of_generation/renewables,
          by_source/total (one column per source), carbon_intensity,
          net_imports. Empty indicador + `query` lists the 56 views.
        - xm: XM Colombia hourly energy on the Colombia-Ecuador
          interconnection, summed to days or months. Requires desde/hasta.
          Blank hours (no flow) count as zero; days XM has not published
          yet are null. Shows the Oct-2024 suspension.
        - comtrade: UN Comtrade merchandise trade (USD) of Ecuador with a
          partner, ONE period per call (`periodo`), public preview capped at
          500 rows and ~1 request/2 s (retried automatically). Codes only,
          no names. Partner `socio` 0 = World (default).
        - imf: IMF SDMX (190 flows: CPI, balance of payments, fiscal,
          monetary...). `indicador` = flow id (empty + `query` lists flows).
          `clave` = SDMX key; dimension order differs per flow and the
          response lists it (`dimensiones`). Empty clave = whole country
          (prefix ECU), last `ultimos` observations (default 5).
        - who: WHO Global Health Observatory (~2,000 indicators, yearly,
          by sex/age). `indicador` e.g. WHOSIS_000001 (life expectancy at
          birth); empty + `query` (English) searches the catalog. Values
          the WHO projects carry `proyeccion`.
        - ilo: ILOSTAT labour statistics, same pattern as imf. `indicador`
          is a flow id (DF_ prefix optional, e.g. UNE_DEAP_SEX_AGE_RT
          unemployment by sex and age). Short keys are padded with
          wildcards. Empty `indicador` + `query` lists flows.
        - unhcr: UNHCR refugees and asylum seekers hosted in Ecuador per
          year (Venezuelans are the largest group), from `desde`/`hasta`
          (one bound alone works).
          `socio` = origin ISO3 (VEN) or `todos` for a row per origin;
          empty = totals.
        - unicef: UNICEF Data Warehouse SDMX (46 flows: CME child mortality,
          NUTRITION, IMMUNISATION, WASH_HOUSEHOLDS, EDUCATION, PT child
          protection, CHLD_PVTY, GLOBAL_DATAFLOW cross-sector...).
          `indicador` = flow id (empty + `query` lists flows). Empty clave
          returns every indicator of the flow for the country (CME: 34
          indicators by sex); narrow with `clave`, e.g. ECU.CME_MRY0T4
          (under-five mortality). Last `ultimos` observations (default 3).
        - uis: UNESCO Institute for Statistics (5,300 indicators: education,
          science and technology, culture, demography), yearly. `indicador`
          e.g. CR.1 (primary completion rate), ROFST.1.CP (out-of-school
          rate, primary); empty + `query` (English) searches code, name and
          theme. `desde`/`hasta` filter years.

        Args:
            fuente: wdi, pip, irena, ember, xm, comtrade, imf, who, ilo, unhcr, unicef or uis.
            indicador: wdi/who/uis: indicator code. imf/ilo/unicef: dataflow id.
                ember: metric/source (generation/hydro, by_source/total...).
                Empty with `query` searches (wdi/who/uis) or lists flows (imf/ilo/unicef).
            query: wdi/who/imf/ilo/unicef/uis/ember: catalog search text, used when
                indicador is empty.
            pais: ISO3 code; wdi also takes "LATAM" or a list (ECU,PER) to compare.
                Applies to wdi/pip/irena/who/imf/ilo/unhcr/unicef/uis (irena also
                accepts the English name). comtrade: ISO3 or Comtrade's numeric reporter code.
                Ignored by xm. Default ECU.
            desde: Start: a year (AAAA) for wdi/pip/irena/who/unhcr/uis (ember: AAAA or AAAA-MM), a date
                (AAAA-MM-DD) for xm, a period (AAAA, AAAA-MM) for imf/ilo/unicef.
            hasta: End, same format as desde. xm allows at most 366 days.
            tecnologia: irena only: technology label substring (solar, hydro,
                Total Renewable...). Empty returns all technologies.
            tipo: irena only: generacion (GWh), capacidad (MW) or ambos.
            conexion: irena only: All, On-grid or Off-grid.
            sentido: xm only: exportaciones (Colombia to Ecuador) or
                importaciones (Ecuador to Colombia).
            agregacion: xm only: dia or mes.
            limit: catalog/flow listings only: maximum rows (1-200).
            base: wdi only: World Bank database id or code (default WDI, 2);
                "lista" lists the databases.
            periodo: comtrade only: one period, AAAA (frecuencia A) or
                AAAAMM (frecuencia M). Required.
            socio: comtrade: partner as ISO3 (USA, CHN, COL, PER, PAN, ESP,
                NLD, ITA...) or Comtrade's numeric code, which is not always the
                usual M49 one (USA 842, not 840); empty = 0 (World). unhcr: origin.
            cmd: comtrade only: TOTAL or an HS code of 2, 4 or 6 digits.
            flujo: comtrade only: X (exports), M (imports) or ambos.
            frecuencia: comtrade and ember: A (annual) or M (monthly).
            clave: imf/ilo/unicef only: SDMX key, dot-separated (ECU.CPI._T.IX.M).
                Empty = pais.
            ultimos: imf/ilo/unicef only: last N observations per series.
                Default 5 (imf) / 3 (ilo, unicef) when no desde/hasta.
            format: text | json
        """
        params = {
            "indicador": indicador,
            "query": query,
            "pais": pais,
            "desde": desde,
            "hasta": hasta,
            "tecnologia": tecnologia,
            "tipo": tipo,
            "conexion": conexion,
            "sentido": sentido,
            "agregacion": agregacion,
            "limit": limit,
            "base": base,
            "periodo": periodo,
            "socio": socio,
            "cmd": cmd,
            "flujo": flujo,
            "frecuencia": frecuencia,
            "clave": clave,
            "ultimos": ultimos,
        }
        with tool_errors(f"Error al consultar {fuente}"):
            result = await _run(fuente, params)
        if fuente == "wdi":
            # Rows are sorted by country: say how to get the ones a size cut drops.
            result = cap_rows(
                result,
                "serie",
                max_response_bytes(),
                hint="acotar con desde/hasta o pedir menos países",
            )
        return render_structured(result, format, text_builder=_to_text)
