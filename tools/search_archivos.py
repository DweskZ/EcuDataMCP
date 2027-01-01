"""Single-step file-link catalogs behind one search tool.

Eleven tools each scraped one institution's page (or API) into a list of
direct file links and filtered it by free text: SRI datasets and tax
collection, MEF/SENAE fiscal workbooks, the Census 2022 microsite, MINEDEC
enrollment, SENESCYT statistics, MSP gazettes, CNIG gender-violence tables,
the Ministerio del Trabajo's annual bulletin and sectoral wage tables, and
ARCOTEL's two series. Same call, same result shape, so `fuente` now picks
the catalog. The clients are unchanged; this module normalizes each file to
titulo/url/formato (the convention list/get_archivo_seccion already uses)
and keeps any source-specific fields beside them.
"""

from collections.abc import Awaitable, Callable
from typing import Annotated, Any, Literal

from mcp.server.mcpserver import MCPServer
from mcp.types import CallToolResult

from helpers.format_out import render_structured
from helpers.geo_proxy import ensure_source_available
from helpers.logging import log_tool
from helpers.result_types import ResultadoBusqueda
from helpers.sources import (
    arca_client,
    arcotel_client,
    bce_precios_comex_client,
    bce_publicaciones_client,
    bce_remesas_client,
    censo_client,
    cnig_client,
    eeq_client,
    epmmop_client,
    gremios_client,
    iic_quito_client,
    mef_deuda_client,
    mef_fiscal_client,
    minedec_client,
    mit_client,
    msp_datos_client,
    msp_gacetas_client,
    msp_precios_client,
    ods_client,
    quito_como_vamos_client,
    salarios_sectoriales_client,
    senescyt_client,
    snai_client,
    sni_client,
    sri_client,
    trabajo_boletin_anual_client,
    turismo_client,
)
from helpers.text_utils import strip_accents
from helpers.tool_errors import tool_errors
from helpers.tool_meta import READ_ONLY

Fuente = Literal[
    "sri_datasets",
    "sri_recaudacion",
    "mef",
    "senae",
    "censo",
    "minedec",
    "senescyt",
    "msp",
    "cnig",
    "trabajo_boletin",
    "salarios",
    "arcotel_boletines",
    "arcotel_mensuales",
    "bce_remesas",
    "bce_precios_comex",
    "bce_publicaciones",
    "turismo",
    "fedexpor",
    "aeade",
    "arcotel_series",
    "msp_precios",
    "mit_vias",
    "minedec_bases",
    "sni_evaluaciones",
    "mef_deuda",
    "iic_quito",
    "quito_como_vamos",
    "epmmop",
    "eeq",
    "msp_datos",
    "snai",
    "ods",
    "arca",
]

# Clients that paginate themselves; the rest return every match and are
# sliced here.
_PAGINATED: dict[str, Callable[..., Awaitable[dict[str, Any]]]] = {
    "sri_datasets": sri_client.search_files,
    "sri_recaudacion": sri_client.search_estadisticas_recaudacion,
    "censo": censo_client.search_censo_recursos,
}
_UNPAGINATED: dict[str, Callable[..., Awaitable[dict[str, Any]]]] = {
    "mef": mef_fiscal_client.search_operaciones_spnf,
    "senae": mef_fiscal_client.search_senae_tributos,
    "minedec": minedec_client.search_matricula,
    "senescyt": senescyt_client.search_estadisticas,
    "msp": msp_gacetas_client.search_gacetas,
    "cnig": cnig_client.search_femicidios,
    "trabajo_boletin": trabajo_boletin_anual_client.search_boletines,
    "arcotel_boletines": arcotel_client.search_boletines_estadisticos,
    "arcotel_mensuales": arcotel_client.search_reportes_mensuales,
    "bce_remesas": bce_remesas_client.search_archivos,
    "bce_precios_comex": bce_precios_comex_client.search_archivos,
    "bce_publicaciones": bce_publicaciones_client.search_publicaciones,
    "turismo": turismo_client.search_boletines,
    "fedexpor": gremios_client.search_expordata,
    "aeade": gremios_client.search_aeade,
    "arcotel_series": arcotel_client.search_series_estadisticas,
    "msp_precios": msp_precios_client.search_precios,
    "mit_vias": mit_client.search_estado_vias,
    "minedec_bases": minedec_client.search_bases,
    "sni_evaluaciones": sni_client.search_evaluaciones,
    "mef_deuda": mef_deuda_client.search_boletines,
    "iic_quito": iic_quito_client.search_publicaciones,
    "quito_como_vamos": quito_como_vamos_client.search_archivos,
    "epmmop": epmmop_client.search_archivos,
    "eeq": eeq_client.search_archivos,
    "msp_datos": msp_datos_client.search_archivos,
    "snai": snai_client.search_archivos,
    "ods": ods_client.search_archivos,
    "arca": arca_client.search_archivos,
}

# Keys the clients use for the same three things, first match wins.
_TITLE_KEYS = ("titulo", "label", "nombre")
_URL_KEYS = ("url", "url_descarga", "url_ver")
_FORMAT_KEYS = ("formato", "format")
_ALIASES = set(_TITLE_KEYS + _URL_KEYS + _FORMAT_KEYS)


def _first(item: dict[str, Any], keys: tuple[str, ...]) -> Any:
    return next((item[k] for k in keys if item.get(k)), None)


def _normalize_file(item: dict[str, Any]) -> dict[str, Any]:
    normalized = {
        "titulo": _first(item, _TITLE_KEYS),
        "url": _first(item, _URL_KEYS),
        "formato": _first(item, _FORMAT_KEYS),
    }
    normalized.update({k: v for k, v in item.items() if k not in _ALIASES})
    # Keep both links where a source has two (salarios: a viewer and a download).
    if item.get("url_ver") and item.get("url_descarga"):
        normalized["url_ver"] = item["url_ver"]
    return normalized


async def _search(
    fuente: str, query: str, limit: int, offset: int, formato: str = ""
) -> dict[str, Any]:
    ensure_source_available("archivos", fuente, "otro valor de `fuente`")
    fmt = formato.strip().upper()
    if fuente in _PAGINATED:
        # These clients slice before returning, so a filter here would see
        # one page only and report a wrong total.
        if fmt:
            raise ValueError(f"`formato` no está disponible para {fuente}; usa `query`.")
        result = await _PAGINATED[fuente](query=query, limit=limit, offset=offset)
        items = result.get("archivos") or result.get("recursos") or []
        total = result.get("total", len(items))
    else:
        if fuente == "salarios":
            # This client filters by year only; match `query` as text instead,
            # which also covers years since the titles carry them.
            result = await salarios_sectoriales_client.search_tablas_sectoriales(anio=None)
            items = result.get("tablas") or []
            if query:
                q = strip_accents(query)
                items = [
                    t
                    for t in items
                    if q in strip_accents(f"{t.get('titulo', '')} {t.get('anio', '')}")
                ]
        else:
            result = await _UNPAGINATED[fuente](query=query)
            items = next(
                (
                    result[k]
                    for k in ("archivos", "ediciones", "publicaciones")
                    if isinstance(result.get(k), list)
                ),
                [],
            )
        if fmt:
            items = [i for i in items if str(_first(i, _FORMAT_KEYS) or "").upper() == fmt]
        total = len(items)
        items = items[offset : offset + limit]

    archivos = [_normalize_file(item) for item in items]
    nota = result.get("nota") or result.get("nota_cobertura") or result.get("aviso")
    if (
        not nota
        and fuente == "sri_datasets"
        and any(str(a.get("url") or "").lower().endswith(".csv") for a in archivos)
    ):
        # The yearly sales CSVs are about 5.5 MB: read_zip_member and
        # preview_resource_data stop at 5 MB, so only a whole-file read answers
        # a question about totals.
        nota = (
            "Los CSV del SRI pesan unos 5 MB y read_zip_member solo lee los primeros "
            "5 MB: para totales por provincia, cantón o sector usa aggregate_csv con "
            "la URL del archivo."
        )
    # Pages the client could not read: without them the list is incomplete.
    fallidas = result.get("paginas_fallidas") or result.get("paginas_con_error")
    return {
        "fuente": fuente,
        "nombre_fuente": result.get("source"),
        "url_fuente": result.get("url_fuente")
        or result.get("url_indice")
        or result.get("source_url"),
        "total": total,
        "offset": offset,
        "archivos": archivos,
        **({"nota": nota} if nota else {}),
        **({"paginas_fallidas": fallidas} if fallidas else {}),
    }


def register_search_archivos_tool(mcp: MCPServer) -> None:
    @mcp.tool(
        title="Buscar archivos publicados por una institución",
        description=(
            "File links from one institution's catalog, filtered by text: SRI, MEF, "
            "SENAE, Census, MINEDEC, SENESCYT, MSP, CNIG, Trabajo, ARCOTEL and "
            "BCE, Turismo, FEDEXPOR, AEADE, ARCOTEL series, MSP prices and open data, MIT "
            "roads, SNI evaluations, SNAI prisons, SDGs, ARCA, MEF public debt, Quito (IIC, Quito Cómo Vamos, EPMMOP, EEQ). "
            "Links, not contents."
        ),
        annotations=READ_ONLY,
    )
    @log_tool
    async def search_archivos(
        fuente: Fuente,
        query: str = "",
        limit: int = 50,
        offset: int = 0,
        formato: str = "",
        format: Literal["text", "json"] = "text",
    ) -> Annotated[CallToolResult, ResultadoBusqueda]:
        """
        Search one institution's catalog of published files (direct links).

        Every file has `titulo`, `url` and `formato`, plus the source's own
        fields (e.g. `anio`, `categoria`, `semana`, `tipo`, `periodo`).
        Returns links, not contents. With a URL use read_pdf (PDF),
        aggregate_csv (CSV totals), read_zip_member (spreadsheet or CSV with
        member='', or a file inside a ZIP) or get_download_script.

        Sources (`fuente`):
        - sri_datasets: ~130 SRI files outside CKAN (sri.gob.ec/datasets):
          RUC catastro by province, recaudación, ventas/compras, vehículos,
          electronic receipts, variable dictionaries.
        - sri_recaudacion: SRI "Estadísticas de Recaudación": monthly XLSX by
          tax, province/canton and activity, historical indicators, bulletin.
        - mef: MEF/MDEP "Operaciones SPNF" (GFSM) workbooks, monthly, current.
          For tariff revenue read row "1214 Arancelarios" (sheet GC).
        - senae: SENAE customs collection by ADVALOREM/FODINFA/IVA/ICE/
          TOTALES, 2012-2021 only. Arancelarios/ADVALOREM are the tariff
          alone, smaller than the press "recaudación aduanera" (which adds
          IVA and ICE at the border).
        - censo: Census 2022 microsite (censoecuador.gob.ec), ~100 files, each
          with `tipo` (tabulado, microdatos, diccionario, documento): results
          tabulados by theme in XLSX or CSV-in-ZIP (población, vivienda, hogar;
          the household ICT one is "Uso de las Tecnologías de la Información
          y Comunicación": cellphone, internet, computer, tablet by province
          and cantón; try query "internet" or "tic"), microdata by sector,
          cantón and city block (CSV, SPSS, REDATAM), 2010/2001 recoded to
          2022 geography, dictionaries, methodology. Microdata can be hundreds
          of MB; tabulados are 0.5-2 MB (open XLSX with read_zip_member, member='').
        - minedec: MINEDEC basic-education enrollment registry 2009-present
          (start/end-of-year XLSX of 30-140 MB, metadata, dictionary).
        - senescyt: SENESCYT SIAU higher-education and CTI reports; "wpdm"
          links have no extension (formato DESCONOCIDO).
        - msp: MSP's weekly epidemiological gazettes, 18 series, ~3,500
          PDFs 2013 to date: inmunoprevenibles, vectoriales (dengue,
          malaria...), piel_reemergentes, indicadores, general, etas, irag,
          brotes, efectos_toxicos, respiratorias, zoonoticas, muerte_materna,
          muerte_neonatal, tuberculosis, desnutricion, vih, fiebre_amarilla,
          sive_alerta. Every file has `serie`, `anio` (the epidemiological
          year; null, with the reason in `anio_nota`, when the source does not
          settle it), `semana` (the last week of cumulative files, with
          `semana_desde`), `tipo` (disease companions such as tosferina or
          fiebre_amarilla) and `anio_subida`/`mes_subida` (upload date, not
          the period). Name
          the series in `query` ("vectoriales 2026") or the first call
          fetches all ~110 archive pages.
        - cnig: CNIG gender-violence PDFs incl. the femicide matrix (snapshot
          to April 2023, not a live feed).
        - trabajo_boletin: Ministerio del Trabajo annual labor-market
          bulletin; only the 2020-2022 editions are known.
        - salarios: sectoral minimum-wage tables 2020-2025 (no 2026 table
          published); entries may be titled by the year they were signed.
        - arcotel_boletines: ARCOTEL annual/topical telecom bulletins
          2015-2024 (PDF).
        - arcotel_mensuales: ARCOTEL monthly statistics reports 2017-2026
          (PDF).
        - bce_remesas: BCE worker-remittance files: historical series,
          methodology note and, since July 2025, microdata-based monthly
          databases. "histórica" and "BDD" files are different series.
        - bce_precios_comex: BCE foreign-trade price indices by import use
          category and export product (oil, shrimp, banana, cacao...); BCEData
          only has the three aggregates.
        - bce_publicaciones: BCE's ~30 most recent reports and bulletins
          (rolling window, newest first, with `fecha`); an editorial feed, not
          data series.
        - turismo: monthly tourism bulletins ("Boletín de Cifras del Sector
          Turismo"), November 2025 on, now published by the Ministerio de
          Producción: arrivals and departures by nationality, holiday
          occupancy, protected-area visits, establishment register. PDF only
          (read_pdf extracts the tables); files carry `anio`, `mes`, `periodo`.
        - fedexpor: FEDEXPOR's monthly "Reporte Estadístico Expordata" (foreign
          trade, the detail SENAE does not publish openly), January 2026 on.
          Hosted on Google Drive, ~30 MB each:
          `descarga_directa` is the direct-download link.
        - aeade: AEADE vehicle-sales press bulletins (monthly PDF, `tipo`
          boletin_ventas) and the sector yearbooks (`tipo` anuario).
        - arcotel_series: ARCOTEL's statistical XLSX series, the newest file
          per indicator code (1.1.1 active lines, 1.2 base stations, 1.3.1
          portability, 3.1.1 internet accounts, 4.1.1 pay TV, 8.1.x radio/TV
          concessions, 14.1 complaints...): each file holds the full
          history (lines from 2008, internet from 2010). Open with
          read_zip_member, member=''.
        - msp_precios: MSP medicine ceiling prices (Consejo Nacional de
          Fijación de Precios), every revision 2016 on (`tipo`
          precios_techo or segmentos_mercado, `fecha_corte`); without a
          query, the first of each `tipo` is the one in force.
        - mit_vias: today's MIT state-road status report (closed and
          restricted roads by province, PDF; earlier days are removed).
        - minedec_bases: MINEDEC per-school-year registers 2009-2010 to
          2024-2025 (Inicio/Fin, XLSX and CSV twins, dictionaries,
          metadata), thematic files and the 1993-2007 statistics.
        - sni_evaluaciones: the SNI "Banco de evaluaciones" (Secretaría
          Nacional de Planificación), 108 reports 2011-2026 evaluating public
          programs and projects (PDF, a few .rar/.zip). Each has `categoria`
          (sector), `entidad_ejecutora`, `entidad_evaluadora`, `tipo`
          (design, implementation, results...), `anio` and `objetivo`; the title is
          the intervention. Every word of `query` must appear in any of
          those fields. read_pdf reads the reports.
        - mef_deuda: the MEF's monthly public-debt bulletin, still published
          (the CKAN copy stopped in 2021): per month an XLSX workbook (`tipo`
          base_datos: balances, disbursements, amortizations, interest and
          arrears of external and internal debt, thousands of USD; read it
          sheet by sheet with read_zip_member, member='') and a PPTX deck
          (`tipo` presentacion). Each file has `periodo` (YYYY-MM, the month
          covered) and `fecha` (upload date); a revised month has two files of
          the same tipo, the later `fecha` is the revision. 2025 on, plus 2019.
        - iic_quito: the Quito municipality's Instituto de Investigaciones de
          la Ciudad, ~70 studies and bulletins on the DMQ 2023 on (`tipo`
          boletin, estudio or anexo; `fecha` is the upload date): labour
          market ("Tendencias del Mercado Laboral", "Mercado Laboral Anual"),
          NBI poverty, housing, ENIGHUR for the DMQ, census, urban expansion,
          "Quiteñas en cifras". The institute's analysis: figures come from
          the sources each PDF cites. The server sends files at 10-23 KB/s,
          so read_pdf may take minutes or time out.
        - quito_como_vamos: civil-society data on the DMQ (`tipo`):
          base_encuesta is the respondent-level perception survey 2020-2024
          (one ZIP per year with XLSX and mostly SPSS; about 1,000 interviews per
          round; open with list_zip_contents / read_zip_member), informe_encuesta its
          yearly report, informe_calidad_vida the quality-of-life report 2020
          on, ficha the "Datos al Paso" sheets. Perception, not records.
        - epmmop: monthly transparency files of Quito's mobility and public-
          works company, 2011 on (`categoria`: presupuesto, contratacion,
          metas, planes, convenios, auditorias, credito; `tipo`: datos,
          diccionario, metadatos, documento). CSV since September 2023, PDF
          before. Name topic and year in `query` ("presupuesto 2026",
          "contratacion noviembre 2026 datos"); with no year only the latest
          one is searched. The site does not
          answer some networks outside Ecuador.
        - eeq: Empresa Eléctrica Quito: accountability reports 2013-2025
          (`tipo` informe, formulario, presentacion) and monthly transparency
          files 2015-2023 (presupuesto, contratación, metas, planes,
          auditorías, crédito). Name topic, month and year in `query`
          ("presupuesto junio 2023"); with no year only 2023 is searched among
          the monthly files. Many links have no extension (DESCONOCIDO, nearly
          always PDF): filter with `query`, not `formato`.
        - msp_datos: Ministry of Health yearly tables of counts 2020-2024
          (regular vaccines, COVID-19 vaccines January to June 2021 only,
          laboratory and imaging, surgery, nutrition and emergencies 2020;
          `tipo` datos or diccionario). Open the sheets with read_zip_member
          (member=''). Patient-level files are left out.
        - snai: prison population (PPL) workbooks from the SNAI, 2017 on: one
          per month of the current year, one per earlier year (sentenced and
          remanded, men and women, installed capacity, overcrowding). XLSX:
          open with read_zip_member, member=''. Sheets change across years.
          Also its PND and ODS 16.3.2 indicator files (tipo indicador,
          ficha_indicador; xls, xlsx, zip): each item says how to open it.
        - ods: odsecuador.ec: SDG progress reports and voluntary reviews 2018
          on, local voluntary reviews (PDF) and the PND 2025-2029 to SDG
          alignment workbook. Indicator figures: query_sut_indicador(fuente="pnd",
          indicador="ods").
        - arca: water regulator's statistical bulletins (PDF): public
          providers benchmarked by canton (Quito included): water and sewer
          coverage, continuity, cost per m3, non-revenue water, quality.

        Args:
            fuente: Catalog to search; see the list above.
            query: Free text matched (accent-insensitive) against each file's
                title and source-specific fields; for the AEADE, ARCOTEL,
                CNIG, FEDEXPOR, IIC, MINEDEC, MSP, SENESCYT and Turismo
                catalogs every word must appear, in any order. Empty returns all files.
            limit: Max files returned (1-100, default 50).
            offset: Pagination offset over the matched files.
            formato: Optional exact file format (PDF, XLSX, CSV, ZIP...); not
                for sri_datasets, sri_recaudacion or censo.
            format: text | json
        """
        limit = min(max(limit, 1), 100)
        offset = max(offset, 0)
        with tool_errors(f"Error al buscar archivos de {fuente}", labels={ValueError: "Error"}):
            result = await _search(fuente, query, limit, offset, formato)

        def to_text(data: dict) -> str:
            shown = len(data["archivos"])
            parts = [
                f"{data.get('nombre_fuente') or data['fuente']} — {data['total']} archivo(s)"
                + (f", mostrando {shown} desde {data['offset']}" if shown < data["total"] else ""),
            ]
            if data.get("url_fuente"):
                parts.append(f"Fuente: {data['url_fuente']}")
            if data.get("nota"):
                parts.append(f"Nota: {data['nota']}")
            fallidas = data.get("paginas_fallidas") or []
            if fallidas:
                parts.append(
                    f"Aviso: lista incompleta, no se pudieron leer {len(fallidas)} página(s) de "
                    f"la fuente ({', '.join(str(p) for p in fallidas[:3])}"
                    f"{', …' if len(fallidas) > 3 else ''}). Reintenta en unos minutos."
                )
            parts.append("")
            if not data["archivos"]:
                parts.append(
                    "No se encontraron archivos en las páginas que respondieron; esto no indica "
                    "que no existan."
                    if fallidas
                    else "No se encontraron archivos."
                )
                if query.strip() and not fallidas:
                    parts.append(
                        "`query` filtra los títulos de los archivos, no su contenido: prueba "
                        "con otra palabra o sin query para ver todo el catálogo."
                    )
            for a in data["archivos"]:
                contexto = ", ".join(
                    f"semana {a[k]}" if k == "semana" else str(a[k])
                    for k in ("anio", "periodo", "categoria", "semana", "tipo", "fecha")
                    if a.get(k)
                )
                if a.get("anio_nota"):
                    contexto += f"; año sin confirmar: {a['anio_nota']}"
                    if a.get("anio_subida"):
                        contexto += f", subido en {a['anio_subida']}-{a['mes_subida']}"
                parts.append(
                    f"- {a['titulo']} [{a.get('formato') or '?'}]"
                    + (f" ({contexto})" if contexto else "")
                )
                parts.append(f"   {a['url']}")
                if a.get("publicado"):
                    parts.append(f"   Subido en {a['publicado']}")
                if a.get("contenido"):
                    parts.append(f"   {a['contenido']}")
                if a.get("objetivo"):
                    objetivo = a["objetivo"]
                    parts.append(
                        f"   Objetivo: {objetivo[:240]}{'…' if len(objetivo) > 240 else ''}"
                    )
                for t in a.get("tablas_coincidentes") or []:
                    niveles = f" [{', '.join(t['niveles'])}]" if t.get("niveles") else ""
                    parts.append(f"   · hoja {t.get('hoja')}: {t.get('titulo')}{niveles}")
                extra = a.get("tablas_coincidentes_total", 0) - len(
                    a.get("tablas_coincidentes") or []
                )
                if extra > 0:
                    parts.append(f"   · … y {extra} tabla(s) más en este archivo")
            return "\n".join(parts)

        return render_structured(result, format, text_builder=to_text)
