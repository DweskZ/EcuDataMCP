from typing import Annotated, Literal

from mcp.server.mcpserver import MCPServer
from mcp.types import CallToolResult

from helpers.format_out import cap_rows, max_response_bytes, render_structured
from helpers.logging import log_tool
from helpers.result_types import ResultadoSerie
from helpers.sources import cepalstat_client
from helpers.tool_errors import tool_errors
from helpers.tool_meta import READ_ONLY

_PAGE_ROWS = 300
# Room for the metadata that render_structured adds after the rows are cut.
_MARGIN_BYTES = 2_000
_OCULTAS = ("valor", "iso3", "source_id", "notas_ids", "proyeccion")


def _marcas(r: dict) -> str:
    marca = " (proyección)" if r.get("proyeccion") else ""
    if r.get("notas_ids"):
        marca += f" (nota {', '.join(map(str, r['notas_ids']))})"
    return marca


def _pagina(result: dict, offset: int, limit: int) -> dict:
    """The rows from `offset`, as many as `limit` and the size ceiling allow,
    with the next offset; the other pages hold the rest."""
    total = result["total_registros"]

    def paginacion(devueltas: int) -> dict:
        siguiente = offset + devueltas
        return {
            "estilo": "offset",
            "actual": offset,
            "devueltas": devueltas,
            "total": total,
            "hay_mas": siguiente < total,
            "siguiente": {"offset": siguiente} if siguiente < total else None,
        }

    filas = result["registros"][offset : offset + limit]
    page = {**result, "registros": filas, "metadatos": {"paginacion": paginacion(len(filas))}}
    capped = cap_rows(page, "registros", max_response_bytes() - _MARGIN_BYTES)
    if capped is not page:
        n = len(capped["registros"])
        capped["metadatos"]["paginacion"] = paginacion(n)
        capped["metadatos"]["truncado"]["como_pedir_el_resto"] = f"seguir con offset={offset + n}"
    return capped


def register_get_cepalstat_indicador_tool(mcp: MCPServer) -> None:
    @mcp.tool(
        title="Ver observaciones de un indicador CEPALSTAT",
        description='Observations of one CEPALSTAT indicator for Ecuador (default) or pais="LATAM" / several countries to compare (latest year; desde/hasta for history). offset pages long results. Take indicator_id from search_cepalstat_indicadores (query="principales" for the main ones).',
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
        offset: int = 0,
        limit: int = _PAGE_ROWS,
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
            offset: Rows to skip; metadatos.paginacion gives the next one. Newest years come first.
            limit: Rows per page (default 300); a page is also cut to fit the size ceiling.
        """
        with tool_errors(f"Error al obtener el indicador {indicator_id} de CEPALSTAT"):
            result = await cepalstat_client.get_indicador(
                indicator_id, pais=pais, lang=lang, desde=desde, hasta=hasta
            )
        offset = max(0, offset)
        result = _pagina(result, offset, limit if limit > 0 else _PAGE_ROWS)

        def to_text(data: dict) -> str:
            meta = data.get("metadata") or {}
            registros = data.get("registros") or []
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
            siguiente = data["metadatos"]["paginacion"]["siguiente"]
            if registros and len(registros) < data["total_registros"]:
                aviso = f"(filas {offset + 1} a {offset + len(registros)}, años recientes primero"
                if siguiente:
                    aviso += f"; hay más: repite con offset={siguiente['offset']}"
                parts.append(aviso + ")")
            parts.append("")
            if not registros:
                parts.append("Sin registros.")
            for r in registros:
                etiqueta = ", ".join(f"{k}={v}" for k, v in r.items() if k not in _OCULTAS)
                parts.append(f"- {r.get('valor')} [{etiqueta}]{_marcas(r)}")
            for q in data.get("posible_quiebre_serie") or []:
                parts.append(
                    f"! posible_quiebre_serie: {q['serie']} pasa de {q['valor_desde']} "
                    f"({q['desde']}) a {q['valor_hasta']} ({q['hasta']}), "
                    f"{q['salto_pp']:+} pp; revisa las notas de la fuente antes de "
                    "leerlo como tendencia."
                )
            # Every note of the rows shown; others only if there is room.
            usadas = {n for r in registros for n in r.get("notas_ids") or []}
            todas = sorted(data.get("notas") or [], key=lambda n: n.get("id") not in usadas)
            notas = todas[: max(30, sum(n.get("id") in usadas for n in todas))]
            if notas:
                parts += ["", "Notas de la fuente:"]
                parts += [f"- nota {n.get('id')}: {n.get('description', '')}" for n in notas]
                if len(todas) > len(notas):
                    parts.append(f"... y {len(todas) - len(notas)} nota(s) más (usa format=json)")
            fuentes = data.get("fuentes") or []
            if fuentes:
                parts.append("")
                parts.append("Fuente(s): " + "; ".join(f.get("description", "") for f in fuentes))
            return "\n".join(parts)

        return render_structured(result, format, text_builder=to_text)
