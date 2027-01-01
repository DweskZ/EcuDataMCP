from typing import Annotated, Literal

from mcp.server.mcpserver import MCPServer
from mcp.types import CallToolResult

from helpers.format_out import cap_rows, max_response_bytes, render_structured
from helpers.logging import log_tool
from helpers.result_types import ResultadoSerie
from helpers.sources import cepalstat_client
from helpers.tool_errors import tool_errors
from helpers.tool_meta import READ_ONLY

_MAX_ROWS = 100
# A comparison holds one row per country and breakdown; cutting by year would drop
# countries, so a longer one is written one line per series, sharing these values.
_MAX_ROWS_COMPARACION = 300
_MAX_VALORES = 600
_OCULTAS = ("valor", "iso3", "source_id", "notas_ids", "proyeccion")


def _marcas(r: dict) -> str:
    marca = " (proyección)" if r.get("proyeccion") else ""
    if r.get("notas_ids"):
        marca += f" (nota {', '.join(map(str, r['notas_ids']))})"
    return marca


def _filas_visibles(registros: list[dict]) -> list[dict]:
    """The rows the text shows: all of them, or the latest ones by year. Years
    still to come (some series run to 2100) must not push out the current ones."""
    if len(registros) <= _MAX_ROWS:
        return registros
    por_anio = sorted(registros, key=lambda r: str(r.get("Años") or r.get("Years") or ""))
    por_anio.sort(key=lambda r: bool(r.get("proyeccion")))
    start = max(0, sum(not r.get("proyeccion") for r in por_anio) - _MAX_ROWS)
    return por_anio[start : start + _MAX_ROWS]


def _lineas_por_serie(registros: list[dict]) -> tuple[list[str], list[dict]]:
    """One line per (country, breakdown) with its latest years; years still to
    come only when there is room. Also returns the rows written."""
    series: dict[str, list[dict]] = {}
    for r in registros:
        etiqueta = ", ".join(
            f"{k}={v}" for k, v in r.items() if k not in (*_OCULTAS, "Años", "Years")
        )
        series.setdefault(etiqueta, []).append(r)
    cupo = max(1, _MAX_VALORES // len(series))
    lineas, usadas = [], []
    for etiqueta, filas in sorted(series.items()):
        filas.sort(key=lambda r: str(r.get("Años") or r.get("Years") or ""))
        observadas = [r for r in filas if not r.get("proyeccion")]
        futuras = [r for r in filas if r.get("proyeccion")]
        visibles = observadas[-cupo:]
        visibles += futuras[: cupo - len(visibles)]
        usadas += visibles
        valores = "; ".join(
            f"{r.get('Años') or r.get('Years')}: {r.get('valor')}{_marcas(r)}" for r in visibles
        )
        corte = f" ({len(visibles)} de {len(filas)} años)" if len(visibles) < len(filas) else ""
        lineas.append(f"- [{etiqueta}]{corte} {valores}")
    return lineas, usadas


def register_get_cepalstat_indicador_tool(mcp: MCPServer) -> None:
    @mcp.tool(
        title="Ver observaciones de un indicador CEPALSTAT",
        description='Observations of one CEPALSTAT indicator for Ecuador (default) or pais="LATAM" / several countries to compare (latest year; desde/hasta for history). Take indicator_id from search_cepalstat_indicadores (query="principales" for the main ones).',
        annotations=READ_ONLY,
    )
    @log_tool
    async def get_cepalstat_indicador(
        indicator_id: int,
        pais: str = "Ecuador",
        lang: Literal["es", "en"] = "es",
        format: Literal["text", "json"] = "text",
        desde: int = 0,
        hasta: int = 0,
    ) -> Annotated[CallToolResult, ResultadoSerie]:
        """
        Fetch one CEPALSTAT indicator's observations, filtered to one
        country (Ecuador by default) so the response stays small — CEPAL's
        raw API returns every country in the region (and often the world)
        per indicator otherwise, confirmed live at ~2.5 MB unfiltered vs.
        ~85 KB filtered to one country.

        Get indicator_id from search_cepalstat_indicadores. Each returned
        record decodes CEPALSTAT's raw dimension ids into readable labels
        (e.g. "Sexo": "Mujeres", "Años": "1975") using that same
        indicator's own dimension catalog — not every indicator has the
        same dimensions (some are just country × year, others add sex,
        age group, etc.). `notas_ids` on a record points to its footnotes in
        `notas` (e.g. "fewer than 30 observations"), and `proyeccion` marks
        years still to come.

        Args:
            indicator_id: An "indicator_id" from search_cepalstat_indicadores.
            pais: Country (e.g. "Ecuador"), "LATAM" or a list (Ecuador;Peru) to compare.
                A comparison returns the latest year of each series (every year
                of the range with desde/hasta), with CEPAL's own "América Latina"
                aggregates when published. Empty string fetches every country the
                indicator covers — can be a few MB for a rich indicator.
            lang: "es" (default) or "en"
            format: text | json
            desde: First year to keep (0 = no limit); 1900 with pais="LATAM" gives the full history.
            hasta: Last year to keep (0 = no limit).
        """
        with tool_errors(f"Error al obtener el indicador {indicator_id} de CEPALSTAT"):
            result = await cepalstat_client.get_indicador(
                indicator_id, pais=pais, lang=lang, desde=desde, hasta=hasta
            )
        if result.get("aviso_comparacion"):
            # The rows come newest first: a cut by size drops years, not countries.
            result = cap_rows(
                result, "registros", max_response_bytes(), hint="acotar con desde/hasta"
            )

        def to_text(data: dict) -> str:
            meta = data.get("metadata") or {}
            registros = data.get("registros") or []
            lineas: list[str] = []
            if data.get("aviso_comparacion") and len(registros) > _MAX_ROWS_COMPARACION:
                lineas, registros = _lineas_por_serie(registros)
            elif not data.get("aviso_comparacion"):
                registros = _filas_visibles(registros)
            parts = [
                (
                    f"CEPALSTAT — {meta.get('indicator_name', '(sin nombre)')} "
                    f"(indicator_id={data['indicator_id']})"
                ),
                (
                    f"Unidad: {meta.get('unit', '?')} | Tema: {meta.get('theme', '?')} | "
                    f"Área: {meta.get('area', '?')}"
                ),
            ]
            if data.get("pais_filtrado"):
                parts.append(f"Filtrado a: {data['pais_filtrado']}")
            if data.get("aviso_comparacion"):
                parts.append(data["aviso_comparacion"])
            if meta.get("data_features"):
                parts.append(f"Características: {meta['data_features']}")
            if data.get("aviso_proyecciones"):
                parts.append(f"! {data['aviso_proyecciones']}")
            parts.append(f"{data['total_registros']} registro(s):")
            if lineas:
                parts.append(
                    f"({len(lineas)} series, una por línea; se muestran {len(registros)} valores, "
                    "los más recientes de cada serie; acota con desde/hasta o usa format=json)"
                )
            elif len(registros) < data["total_registros"]:
                parts.append(
                    f"(se muestran {len(registros)} filas; los años futuros solo si hay espacio)"
                )
            parts.append("")
            if not registros:
                parts.append("Sin registros.")
            parts += lineas
            for r in [] if lineas else registros:
                etiqueta = ", ".join(f"{k}={v}" for k, v in r.items() if k not in _OCULTAS)
                parts.append(f"- {r.get('valor')} [{etiqueta}]{_marcas(r)}")
            if not lineas and len(registros) < data["total_registros"]:
                faltan = data["total_registros"] - len(registros)
                parts.append(f"... y {faltan} más (usa format=json para verlos todos)")
            for q in data.get("posible_quiebre_serie") or []:
                parts.append(
                    f"! posible_quiebre_serie: {q['serie']} pasa de {q['valor_desde']} "
                    f"({q['desde']}) a {q['valor_hasta']} ({q['hasta']}), "
                    f"{q['salto_pp']:+} pp; revisa las notas de la fuente antes de "
                    "leerlo como tendencia."
                )
            # Notes of the rows shown go first; the rest only if there is room.
            usadas = {n for r in registros for n in r.get("notas_ids") or []}
            notas = sorted(data.get("notas") or [], key=lambda n: n.get("id") not in usadas)
            if notas:
                parts += ["", "Notas de la fuente:"]
                parts += [f"- nota {n.get('id')}: {n.get('description', '')}" for n in notas[:30]]
                if len(notas) > 30:
                    parts.append(f"... y {len(notas) - 30} nota(s) más (usa format=json)")
            fuentes = data.get("fuentes") or []
            if fuentes:
                parts.append("")
                parts.append("Fuente(s): " + "; ".join(f.get("description", "") for f in fuentes))
            return "\n".join(parts)

        return render_structured(result, format, text_builder=to_text)
