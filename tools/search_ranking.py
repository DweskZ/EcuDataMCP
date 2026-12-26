import logging
from typing import Annotated, Literal

from mcp.server.mcpserver import MCPServer
from mcp.types import CallToolResult

from helpers.format_out import render_structured
from helpers.logging import MAIN_LOGGER_NAME, log_tool
from helpers.result_types import ResultadoBusqueda
from helpers.sources import (
    supercias_financials,
    supercias_financials_calidad,
    supercias_financials_resumen,
)
from helpers.tool_errors import tool_errors
from helpers.tool_meta import READ_ONLY

logger = logging.getLogger(MAIN_LOGGER_NAME)


# Sector quartiles shown in the text view; the JSON has every ratio.
_QUARTILE_FIELDS = (
    ("liquidez_corriente", "Liquidez corriente"),
    ("end_activo", "Endeudamiento del activo"),
    ("margen_bruto", "Margen bruto"),
    ("roe_con_signo", "ROE con signo"),
    ("roa_con_signo", "ROA con signo"),
)


# Columns every entry of the text view already prints.
_SHOWN_COLUMNS = {
    "anio",
    "expediente",
    "posicion_general",
    "ciiu_n1",
    "ciiu_n6",
    "ingresos_ventas",
    "activos",
    "roe",
}


def _quartile_lines(data: dict) -> list[str]:
    cuartiles = data.get("cuartiles_sector") or {}
    lines = []
    for key, label in _QUARTILE_FIELDS:
        q = cuartiles.get(key)
        if q:
            lines.append(
                f"Sector — {label}: p25 {q['p25']:.2f} · mediana {q['mediana']:.2f}"
                f" · p75 {q['p75']:.2f} (n={q['n']})"
            )
    return lines


def register_search_ranking_tool(mcp: MCPServer) -> None:
    @mcp.tool(
        title="Rankear compañías por indicadores financieros",
        description=(
            "Rank Supercías companies by financial indicators for one fiscal year "
            "(2008 to the latest year); descending=true for top-N by a column. With "
            "agrupar, totals and medians of a metric by year, CIIU, province or size "
            "instead of a company list."
        ),
        annotations=READ_ONLY,
    )
    @log_tool
    async def search_ranking(
        anio: int | None = None,
        ciiu_n1: str = "",
        order_by: str = "posicion_general",
        descending: bool = False,
        limit: int = 20,
        offset: int = 0,
        agrupar: Literal["", "anio", "ciiu_seccion", "ciiu_division", "provincia", "tamano"] = "",
        provincia: str = "",
        tamano: str = "",
        format: Literal["text", "json"] = "text",
    ) -> Annotated[CallToolResult, ResultadoBusqueda]:
        """
        Rank/filter Supercías companies by financial indicators for a fiscal year.

        Filter by year and/or CIIU level-1 economic activity (single letter,
        e.g. "C" for manufacturing), sorted by any indicator column (defaults
        to the dataset's own precomputed posicion_general). Each result
        includes the company's nombre/ruc alongside its financials. Covers
        every fiscal year Supercías publishes, 2008 to the latest
        (`metadatos.base_local.anios_disponibles` lists them). Older years
        carry fewer columns: financial ratios (roe, roa, liquidez_corriente,
        ...) start in 2018 (profitability, margin and turnover ones in 2019) and
        CIIU in 2009, so ordering by a ratio or
        filtering by ciiu_n1 in a year without them returns an error that
        says so. Years 2008-2018 also include unranked companies (no
        financial statement that year), listed after the ranked ones and with
        null amounts.
        With ciiu_n1, the result also carries `cuartiles_sector`: p25,
        median and p75 of every ratio across that sector's filings that
        year. Ratios Supercías could not calculate are null (sorted last).
        A 0 in a year/field Supercías never loaded (amounts of 2010 and 2011,
        profits and total income of 2014) is null and sorted last, listed in
        `valores_desconocidos`; impossible or wrong-signed values are kept and
        explained in `valores_dudosos`.
        roe, roa, rent_neta_ventas and rent_neta_activo are published without
        sign: ordering by one of them (and its median with agrupar) uses the
        signed value, given in `roe_con_signo` and the like.
        With agrupar the result is one row per group instead of companies:
        sum and median of the metric in order_by (ingresos_ventas if left at
        its default), with how many companies are listed, have the value, lack
        it (not counted as 0) or report 0. agrupar="anio" gives the whole
        history, or a single overall figure if anio is set; the others cover
        one year. All groups are returned: limit, offset and descending do not
        apply. Ratios only get a median. Sums and medians are null in years
        whose column the source never loaded (2010 and 2011 amounts, 2014
        profits), and impossible values are left out and counted.
        The data is a bulk copy of an export Supercías regenerates daily, not
        a real-time lookup.
        Use get_financials for one company's full detail, or
        get_compania_info for legal/registry data (address, legal
        representative, etc.).

        Args:
            anio: Fiscal year, 2008 to the latest; defaults to the latest
                available year (which may still be incomplete while filings
                arrive). A year not in the local build returns an error
                listing the available years.
            ciiu_n1: Optional CIIU level-1 filter, e.g. "C", "G", "I". A
                code that isn't one of the year's letters returns an error
                listing them. With agrupar, a division such as "C10" works too.
            order_by: Column to sort by (e.g. "posicion_general", "activos",
                "roe"); with agrupar, the metric to summarise. Raises an error
                listing valid columns if unknown.
            descending: Set true for "top N" style queries (e.g. highest
                ingresos_ventas/roe first). posicion_general is already
                rank-ordered ascending (1 = best), so leave this false when
                sorting by it.
            limit: Max results (default 20, max 100).
            offset: Pagination offset.
            agrupar: Summarise by this group instead of listing companies.
            provincia: Province in the company's current registry record.
            tamano: Company size that year: micro, pequeña, mediana, grande.
            format: text | json
        """
        limit = min(max(limit, 1), 100)
        offset = max(offset, 0)

        with tool_errors(
            "Error al consultar el ranking de Supercías",
            raw=(supercias_financials.FinancialsDbUnavailable, ValueError),
            logger=logger,
            log=("search_ranking failed (anio=%r, ciiu_n1=%r)", anio, ciiu_n1),
        ):
            if agrupar:
                summary = await supercias_financials_resumen.summarize_ranking(
                    agrupar,
                    supercias_financials_resumen.DEFAULT_METRIC
                    if order_by == "posicion_general"
                    else order_by,
                    anio,
                    ciiu_n1,
                    provincia,
                    tamano,
                )
                return render_structured(
                    supercias_financials.with_financials_metadata(summary),
                    format,
                    text_builder=supercias_financials_resumen.summary_text,
                )
            result = await supercias_financials.search_ranking(
                anio=anio,
                ciiu_n1=ciiu_n1,
                order_by=order_by,
                descending=descending,
                limit=limit,
                offset=offset,
                provincia=provincia,
                tamano=tamano,
            )

        result = supercias_financials.with_financials_metadata(result)

        def to_text(data: dict) -> str:
            companias = data.get("companias") or []
            parts = [
                (
                    f"Ranking Supercías {data.get('anio')} — {data['total']} "
                    f"resultado(s) (mostrando {len(companias)}, "
                    f"offset={data['offset']})"
                ),
                (
                    f"Orden: {data['order_by']} "
                    + ("(mayor a menor)" if data["descending"] else "(menor a mayor)")
                ),
                *(f"Filtro: {k}={v}" for k, v in (data.get("filtros") or {}).items()),
                *supercias_financials.bulk_copy_lines(data),
                *supercias_financials.stale_warning_lines(data),
                *(f"Nota: {nota}" for nota in data.get("notas") or []),
                *_quartile_lines(data),
                "",
            ]
            if not companias:
                parts.append("Sin resultados.")
                return "\n".join(parts)
            for i, c in enumerate(companias, data["offset"] + 1):
                nombre = c.get("nombre") or f"Expediente {c.get('expediente')}"
                posicion = c.get("posicion_general")
                parts.append(
                    f"{i}. {nombre} — año {c.get('anio')} — "
                    + (f"posición {posicion}" if posicion is not None else "sin posición")
                )
                if c.get("ruc"):
                    parts.append(f"   RUC: {c['ruc']}  ·  Expediente: {c.get('expediente')}")
                else:
                    parts.append(f"   Expediente: {c.get('expediente')}")
                parts.append(f"   CIIU: {c.get('ciiu_n1')} / {c.get('ciiu_n6')}")
                if c.get("id_estado_financiero") is None:
                    parts.append("   Sin estado financiero presentado ese año.")
                # The column the list is sorted by, unless already shown.
                if data["order_by"] not in _SHOWN_COLUMNS:
                    valor = c.get(data["order_by"])
                    parts.append(
                        f"   {data['order_by']}: {valor if valor is not None else 'sin dato'}"
                    )
                if c.get("ingresos_ventas") is not None:
                    parts.append(f"   Ingresos por ventas: {c['ingresos_ventas']}")
                if c.get("activos") is not None:
                    parts.append(f"   Activos: {c['activos']}")
                if c.get("roe") is not None:
                    parts.append(f"   ROE: {c['roe']}")
                # Published without sign, so the signed value goes next to it.
                for key in dict.fromkeys(("roe_con_signo", f"{data['order_by']}_con_signo")):
                    if c.get(key) is not None:
                        parts.append(f"   {key}: {c[key]}")
                parts.extend(supercias_financials_calidad.row_lines(c, "   "))
                parts.append("")
            parts.append(
                "Tip: usa get_financials(expediente_or_ruc=...) para el detalle "
                "completo de una compañía."
            )
            return "\n".join(parts)

        return render_structured(result, format, text_builder=to_text)
