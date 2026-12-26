"""Institutional document archives behind one list/get pair.

ARCSA, Superbancos, SEPS, INEVAL, the SGR, SENESCYT and CENACE libraries,
SIPA, EP Petroecuador, the Energy Ministry, ARCONEL, EEASA, the CNE and the
Guayaquil and Quito stock exchanges (BVG, BVQ) each publish a fixed set of sections (categories,
families, modules) whose pages list downloadable files. They used to be 14
tools, one list/get pair per institution, with the same two-step flow and the
same file-listing shape; `fuente` now picks the institution instead (the same pattern as
`source=` on the CKAN tools). The per-source clients are unchanged.
"""

import re
from typing import Annotated, Any, Literal

from mcp.server.mcpserver import MCPServer
from mcp.types import CallToolResult

from helpers.format_out import render_structured
from helpers.logging import log_tool
from helpers.result_types import ResultadoArchivos, ResultadoListado
from helpers.sources import (
    arconel_publicaciones_client,
    arcsa_client,
    bvg_client,
    bvq_client,
    cenace_biblioteca_client,
    cne_client,
    eeasa_estadisticas_client,
    ineval_client,
    ministerio_energia_client,
    petroecuador_client,
    senescyt_biblioteca_client,
    seps_client,
    sgr_publicaciones_client,
    sipa_client,
    superbancos_client,
)
from helpers.tool_errors import tool_errors
from helpers.tool_meta import READ_ONLY

Fuente = Literal[
    "arcsa",
    "superbancos",
    "seps",
    "ineval",
    "sgr",
    "senescyt",
    "sipa",
    "petroecuador",
    "energia",
    "cne",
    "bvg",
    "bvq",
    "cenace",
    "arconel",
    "eeasa",
]

_NOMBRES = {
    "arcsa": "ARCSA — Base de Registros Emitidos",
    "superbancos": "Superintendencia de Bancos — estadísticas",
    "seps": "SEPS — estadísticas SFPS/EPS",
    "ineval": "INEVAL — bases de datos de evaluaciones",
    "sgr": "SGR — Biblioteca",
    "senescyt": "Educación Superior — Biblioteca",
    "sipa": "SIPA (MAG) — estadísticas agropecuarias",
    "petroecuador": "EP Petroecuador — Cifras Institucionales",
    "energia": "Ministerio de Ambiente y Energía — hidrocarburos, minería y BEN",
    "cne": "CNE — bases de datos de procesos electorales",
    "bvg": "Bolsa de Valores de Guayaquil — estadísticas históricas",
    "bvq": "Bolsa de Valores de Quito — estadísticas",
    "cenace": "CENACE — Biblioteca",
    "arconel": "ARCONEL — estadística, balances, tarifas y regulaciones",
    "eeasa": "EEASA (Empresa Eléctrica Ambato) — estadística anual",
}

# Sources whose list call scrapes a page and returns {"categorias": [...]}.
_CATEGORIA_LISTS = {
    "arcsa": arcsa_client.list_categorias,
    "sgr": sgr_publicaciones_client.list_biblioteca_categorias,
    "senescyt": senescyt_biblioteca_client.list_biblioteca_categorias,
    "petroecuador": petroecuador_client.list_categorias,
    "energia": ministerio_energia_client.list_secciones,
    "cne": cne_client.list_procesos,
    "cenace": cenace_biblioteca_client.list_biblioteca_categorias,
}
# Sources with a fixed, in-code section list keyed by `id_key`.
_STATIC_LISTS = {
    "superbancos": (superbancos_client.list_secciones, "seccion"),
    "seps": (seps_client.list_secciones, "seccion"),
    "ineval": (ineval_client.list_familias, "familia"),
    "sipa": (sipa_client.list_modulos, "modulo"),
    "bvg": (bvg_client.list_secciones, "seccion"),
    "bvq": (bvq_client.list_secciones, "seccion"),
    "arconel": (arconel_publicaciones_client.list_secciones, "seccion"),
    "eeasa": (eeasa_estadisticas_client.list_secciones, "seccion"),
}
_GETTERS = {
    "arcsa": arcsa_client.get_categoria_archivos,
    "superbancos": superbancos_client.get_seccion_archivos,
    "seps": seps_client.get_seccion_archivos,
    "ineval": ineval_client.get_familia_archivos,
    "sgr": sgr_publicaciones_client.get_biblioteca_categoria_archivos,
    "senescyt": senescyt_biblioteca_client.get_biblioteca_categoria_archivos,
    "energia": ministerio_energia_client.get_seccion_archivos,
    "sipa": sipa_client.get_modulo_archivos,
    "petroecuador": petroecuador_client.get_categoria_archivos,
    "cne": cne_client.get_proceso_archivos,
    "bvg": bvg_client.get_seccion_archivos,
    "bvq": bvq_client.get_seccion_archivos,
    "cenace": cenace_biblioteca_client.get_biblioteca_categoria_archivos,
    "arconel": arconel_publicaciones_client.get_seccion_archivos,
    "eeasa": eeasa_estadisticas_client.get_seccion_archivos,
}


async def _list_secciones(fuente: str) -> dict[str, Any]:
    if fuente in _CATEGORIA_LISTS:
        result = await _CATEGORIA_LISTS[fuente]()
        # total_archivos is optional: CNE would need one crawl per process.
        secciones = [
            {"id": c["id"], "nombre": c["nombre"]}
            | ({"total_archivos": c["total_archivos"]} if "total_archivos" in c else {})
            for c in result["categorias"]
        ]
        url_fuente = result.get("url_fuente")
    else:
        lister, id_key = _STATIC_LISTS[fuente]
        secciones = [{"id": s[id_key], "nombre": s["nombre"], "url": s["url"]} for s in lister()]
        url_fuente = None
    return {
        "fuente": fuente,
        "nombre_fuente": _NOMBRES[fuente],
        "url_fuente": url_fuente,
        "total": len(secciones),
        "secciones": secciones,
    }


async def _get_seccion(fuente: str, seccion: str) -> dict[str, Any]:
    result = await _GETTERS[fuente](seccion)
    archivos = result.get("archivos") or []
    seccion_id = next(
        (result[k] for k in ("id", "seccion", "familia", "modulo") if result.get(k)),
        seccion,
    )
    return {
        "fuente": fuente,
        "nombre_fuente": _NOMBRES[fuente],
        "id": seccion_id,
        "nombre": result.get("nombre"),
        "url": result.get("url") or result.get("url_fuente"),
        "descripcion": result.get("descripcion") or None,
        **({"aviso": result["aviso"]} if result.get("aviso") else {}),
        "total": len(archivos),
        "archivos": archivos,
    }


def register_archivo_secciones_tools(mcp: MCPServer) -> None:
    @mcp.tool(
        title="Listar secciones de un archivo institucional",
        description=(
            "List the sections of one institution's document archive (ARCSA, "
            "Superbancos, SEPS, INEVAL, SGR, Educación Superior, SIPA, "
            "Petroecuador, Energy Ministry, CNE, BVG, BVQ, CENACE, ARCONEL, EEASA). "
            "Next: get_archivo_seccion(fuente, seccion)."
        ),
        annotations=READ_ONLY,
    )
    @log_tool
    async def list_archivo_secciones(
        fuente: Fuente, format: Literal["text", "json"] = "text"
    ) -> Annotated[CallToolResult, ResultadoListado]:
        """
        List the sections of one institution's document archive.

        Sources (`fuente`):
        - arcsa: ARCSA "Base de Registros Emitidos"
          (controlsanitario.gob.ec/base-de-datos/), the live sanitary
          registry (food, medicines, cosmetics, medical devices...), 27
          categories. Different from the ARCSA CKAN datasets, which only
          cover suspended/cancelled records.
        - superbancos: Superintendencia de Bancos statistics (12 sections):
          boletines_financieros (banks), boletines_otras_entidades (public
          institutions, sociedades financieras, groups, exchange houses...),
          boletines_series (yearly cumulative series by entity type),
          indicadores_solidez (CAMEL, morosidad, liquidez, solvencia and IMF
          FSI tables, monthly since 2003, one XLSX a year), volumen_credito
          (monthly, also by gender), cartera_depositos (CAPCOL),
          servicios_financieros (cards, ATMs, offices, resolutions),
          seguridad_social (IESS/ISSFA/ISSPOL/SCPN, closed pension funds,
          BIESS), finanzas_verdes, estudios (~580 PDFs: inclusion bulletins,
          stability reports, Dupont, stress tests...),
          informacion_historica, calendario_estadistico. No CKAN
          organization exists. Most series files are ZIP/XLSX above the
          5 MB download cap: hand the user the link.
        - seps: SEPS statistics (estadisticas.seps.gob.ec), 22 SFPS
          sections (cooperatives: financial statements, deposits, credit,
          rates, risk ratings) plus 4 EPS sections. seps.gob.ec itself
          blocks automated access.
        - ineval: INEVAL evaluation datasets, 9 families (ser_bachiller,
          ser_estudiante and variants, ser_maestro, ser_profesional,
          llece). Only these keys have real download pages.
        - sgr: SGR Biblioteca (gestionderiesgos.gob.ec/biblioteca/),
          ~1,660 documents in 19 categories (resolutions, contingency
          plans, threat maps). Not event reports: see search_sgr_sitreps.
        - senescyt: Educación Superior Biblioteca
          (educacion.gob.ec/edusuperior/biblioteca/), ~1,259 documents in
          17 categories (PAC, LOES/SNNA normativa, acuerdos, auditorías).
        - sipa: SIPA, Ministerio de Agricultura (4 modules: economico,
          productivo, social, censos). Distinct from MPCEIP.
        - petroecuador: EP Petroecuador "Cifras Institucionales"
          (eppetroecuador.ec/?p=3721), 8 sections: estados financieros,
          informes estadísticos mensuales y anuales (2006 onward, PDF),
          exploración y producción (daily field production, well
          nomenclature), comercialización (prices, subsidy value,
          dispatches), refinación, comercialización internacional (WTI),
          gestión de riesgos.
        - energia: Ministerio de Ambiente y Energía (ambienteyenergia.gob.ec,
          which absorbed Energía y Minas, MERNNR and Hidrocarburos), 4
          sections read from its WordPress media library: hydrocarbon
          statistics (crudo/derivados yearbooks 2002-2024), mining exports
          and tax revenue, 2020-21 weekly mining reports, and the Balance
          Energético Nacional. The old ARCERNNR and recursosyenergia hosts
          are dead; electricity regulation is in get_arconel_reporte.
        - cne: CNE (Consejo Nacional Electoral) "Bases de datos",
          cne.gob.ec/estadisticas/bases-de-datos/: one section per election
          process, 2002-2025 (19: Elecciones Generales, Seccionales,
          Referéndum y Consulta Popular, special parish/canton elections).
          Each holds dictionaries, political organizations, candidates, the
          electoral roll by parish and the results by parish.
        - bvg: Bolsa de Valores de Guayaquil (4 sections: historicos,
          dividendos, valoracion, ofertas_publicas). Trade-by-trade
          history since 2019 (acciones, obligaciones, papel comercial,
          titularizaciones, bonos del Estado, notas de crédito, cetes),
          dividends since 2002, repo-eligible securities, public offers.
        - bvq: Bolsa de Valores de Quito (10 sections: cotizaciones
          históricas, emisiones, renta variable, sector público, boletines
          al cierre/semanales/por valor, valoración, emisores). Public
          files only; the Infolab bulletins need a login.
        - cenace: CENACE Biblioteca (cenace.gob.ec/biblioteca/), ~2,480
          documents in 11 categories. Mostly administrative (viáticos,
          contracting); the data-bearing ones are Informes de Gestión
          (monthly executive report 2016 onward, with a 13-month table of
          production, imports, consumption and exports in GWh), Información
          del Sector Eléctrico (annual and operating reports, CO₂ emission
          factors, transmission unavailability) and Planes y programas.
          Monthly transaction bulletins: get_cenace_boletin.
        - arconel: ARCONEL's published files on arconel.gob.ec (5 sections):
          estadistica (annual and multi-year statistics 1990-2025 and the
          Atlas, PDF), mapas (electricity-sector maps, PDF), balances (the
          current Balance Nacional de Energía Eléctrica, newer than CKAN's,
          the 2015-2024 multi-year balance, coverage and per-capita
          consumption, XLS/XLSX), tarifas (tariff schedules, cost and subsidy
          reports, 2023-2026, PDF) and regulaciones (the 51 regulations and
          resolutions in force by topic, PDF; search_regulaciones carries
          only 6). Statistical series are in get_arconel_reporte and
          search_capas_geo(fuente="arconel").
        - eeasa: EEASA, the distributor of Tungurahua, Pastaza, Napo and part
          of Morona Santiago: one yearly statistics report per file since
          2008 (XLS to 2013, PDF after). Not on CKAN. Its power cuts are in
          search_cortes.

        Returns each section's `id` (pass it to get_archivo_seccion),
        `nombre`, and either its page `url` or `total_archivos`.

        Args:
            fuente: One of arcsa, superbancos, seps, ineval, sgr, senescyt,
                sipa, petroecuador, energia, cne, bvg, bvq, cenace, arconel, eeasa.
            format: text | json
        """
        with tool_errors(f"Error al listar las secciones de {fuente}"):
            result = await _list_secciones(fuente)

        def to_text(data: dict) -> str:
            parts = [f"{data['nombre_fuente']} — {data['total']} sección(es):", ""]
            for s in data["secciones"]:
                extra = f" ({s['total_archivos']} archivo(s))" if "total_archivos" in s else ""
                parts.append(f"- {s['id']}: {s['nombre']}{extra}")
                if s.get("url"):
                    parts.append(f"  {s['url']}")
            if data.get("url_fuente"):
                parts.extend(["", f"Fuente: {data['url_fuente']}"])
            return "\n".join(parts)

        return render_structured(result, format, text_builder=to_text)

    @mcp.tool(
        title="Ver archivos de una sección de un archivo institucional",
        description=(
            "List the downloadable files (title, URL, format) in one section "
            "from list_archivo_secciones. Returns links, not file contents; "
            "download large files directly (preview/download tools cap at 5 MB)."
        ),
        annotations=READ_ONLY,
    )
    @log_tool
    async def get_archivo_seccion(
        fuente: Fuente, seccion: str, format: Literal["text", "json"] = "text"
    ) -> Annotated[CallToolResult, ResultadoArchivos]:
        """
        List the files published in one section of an institutional archive.

        Each file has `titulo`, `url` and `formato`, plus source-specific
        context when the page provides it: `grupo`/`periodo` (Superbancos,
        SEPS, INEVAL tables and accordions), `subgrupo` (nested categories
        in ARCSA and the SGR/SENESCYT libraries), `descripcion` and
        `numero` (SIPA). Returns links, not contents.

        Per-source caveats:
        - arcsa, sgr, senescyt, cenace: `seccion` may be the category id or its
          nombre (accent/case-insensitive). Links carry no extension, so
          formato is DESCONOCIDO. A real share of SGR links 404; treat the
          SGR listing as a catalog, not a guarantee. CENACE files are PDFs
          (read them with read_pdf); `subgrupo` is usually the year.
        - arconel: `grupo` is the year or theme (estadistica, mapas), the
          page (balances, tarifas) or the topic (regulaciones, which also
          carry `tipo`); tarifas add `periodo`, the year. estadistica and
          mapas links go through download.php (PDF). The balances are
          presentation workbooks with merged cells: download them rather
          than previewing.
        - eeasa: `descripcion` names the last year published; each file has
          `anio`. The PDFs have text (read them with read_pdf); 2020 onward
          are "Informe anual" reports, not workbooks.
        - superbancos: coverage is whatever the portal uploaded (static
          tables plus OneDrive folders), not a guaranteed monthly series.
        - seps: some links go through a download-monitor redirect
          (formato DESCONOCIDO) that resolves to the same static files.
        - ineval: some ids 308-redirect to a static file; both work.
        - sipa: XLSX/XLS files, some over 40 MB.
        - petroecuador: `seccion` is the id or nombre. Mostly PDFs; links
          through download.php redirect to the current PDF (formato
          DESCONOCIDO). The "Producción de Campo BPPD" title embeds the
          day's figure and effective date as the page publishes it.
          Reports are PDFs, not tables: read them with read_pdf.
        - cne: `seccion` is a process id or name ("Elecciones Generales 2025",
          a unique fragment works). Each file has `grupo` (Diccionarios,
          Organizaciones Políticas, Registro Electoral, Resultados),
          `descargas` and `tamano`. The files checked are SPSS .sav
          (formato DESCONOCIDO: the listing does not say); primera vuelta
          results run 10-77 MB, so download the URL directly.
        - bvg, bvq: XLSX/XLS (a few PDFs on bvq). Each file adds `modificado`
          (HTTP Last-Modified, ISO UTC) and `tamano_bytes`: the exchanges
          overwrite the same URL, so check `modificado` for freshness (bvg
          trading files and bvq cotizaciones are rebuilt each trading day;
          dividends, bulletins and some emisiones files are older). bvq
          titles come from file names (the page's buttons have no text).
          bvg workbooks fail in read_zip_member (invalid stylesheet
          for openpyxl): download the URL instead.

        Files are often several MB: use read_pdf, aggregate_csv,
        read_zip_member (member='' for a single spreadsheet) or
        get_download_script with the URL, or download it directly.

        Args:
            fuente: One of arcsa, superbancos, seps, ineval, sgr, senescyt,
                sipa, petroecuador, energia, cne, bvg, bvq, cenace, arconel, eeasa.
            seccion: A section `id` from list_archivo_secciones.
            format: text | json
        """
        with tool_errors(
            f"Error al obtener la sección {seccion} de {fuente}", labels={ValueError: "Error"}
        ):
            result = await _get_seccion(fuente, seccion)

        def to_text(data: dict) -> str:
            parts = [f"{data['nombre_fuente']} — {data['nombre']} ({data['id']})"]
            if data.get("url"):
                parts.append(f"URL: {data['url']}")
            if data.get("descripcion"):
                parts.append(data["descripcion"])
            if data.get("aviso"):
                parts.append(f"⚠ {data['aviso']}")
            parts.append("")
            archivos = data["archivos"]
            if not archivos:
                parts.append("No se encontraron archivos descargables en esta sección.")
                return "\n".join(parts)
            parts.append(f"{len(archivos)} archivo(s):")
            for a in archivos:
                etiqueta = " / ".join(
                    str(p)
                    for p in (
                        a.get("subgrupo"),
                        a.get("grupo"),
                        a.get("periodo"),
                        a.get("titulo"),
                    )
                    if p
                )
                detalle = [str(a.get("formato"))]
                if a.get("tamano"):
                    detalle.append(str(a["tamano"]))
                if a.get("tamano_bytes"):
                    detalle.append(f"{a['tamano_bytes'] / 1_048_576:.1f} MB")
                if a.get("modificado"):
                    # ISO timestamps to the day; Superbancos sends "21 septiembre, 2022".
                    modificado = str(a["modificado"])
                    if re.match(r"\d{4}-\d{2}-\d{2}", modificado):
                        modificado = modificado[:10]
                    detalle.append(f"modificado {modificado}")
                parts.append(f"- {etiqueta} [{', '.join(detalle)}]")
                if a.get("descripcion"):
                    parts.append(f"   {a['descripcion']}")
                parts.append(f"   {a.get('url')}")
            return "\n".join(parts)

        return render_structured(result, format, text_builder=to_text)
