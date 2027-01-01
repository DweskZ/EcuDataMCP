import json

from mcp.server.mcpserver import MCPServer

from helpers.geo_data import POBLACION_NOTA, list_cantones, list_parroquias, list_provincias
from helpers.geo_proxy import hidden_tools
from helpers.logging import TOOL_DOCS

_INSTITUCIONES_CLAVE = [
    {"id": "8", "nombre": "SRI", "uso": "impuestos, RUC, facturación"},
    {"id": "163", "nombre": "IESS", "uso": "seguro social, pensiones"},
    {"id": "23", "nombre": "Registro Civil", "uso": "cédula, pasaporte, partidas"},
    {"id": "48", "nombre": "ANT", "uso": "licencias, matriculación"},
    {"id": "6", "nombre": "Cancillería", "uso": "apostilla, visas, pasaporte desde el exterior"},
]

_CKAN_TOOLS = [
    "search_datasets",
    "get_dataset_info",
    "list_dataset_resources",
    "get_resource_info",
    "preview_resource_data",
    "download_resource",
    "query_resource_data",
    "detect_series_pattern",
    "read_pdf",
    "search_organizations",
    "get_organization_info",
    "list_categories",
    "get_category_info",
]


def _fuentes_payload() -> dict:
    payload = _all_fuentes()
    hidden = set(hidden_tools())
    # TOOL_DOCS is filled by @log_tool as tools register, so once anything is
    # registered it is the profile-correct set: the maintenance tools
    # (audit_bce_catalog, compare_bce_sources) only appear there under the
    # maintenance profile. Empty means nothing registered yet (a unit test
    # importing this module on its own): list everything.
    registered = set(TOOL_DOCS)
    if not hidden and not registered:
        return payload

    # Drop tools this deployment doesn't register, and sources left empty.
    fuentes = []
    for fuente in payload["fuentes"]:
        tools = [
            tool
            for tool in fuente["tools"]
            if tool not in hidden and (not registered or tool in registered)
        ]
        if tools:
            fuentes.append({**fuente, "tools": tools})
    return {**payload, "fuentes": fuentes}


def _all_fuentes() -> dict:
    return {
        "fuentes": [
            {
                "id": "ckan",
                "nombre": "Datos Abiertos CKAN",
                "base": "https://www.datosabiertos.gob.ec/",
                "tools": _CKAN_TOOLS,
            },
            {
                "id": "cuenca",
                "nombre": "Cuenca en Datos (portal municipal CKAN, independiente del nacional)",
                "base": "https://cuencaendatos.cuenca.gob.ec/",
                "tools": _CKAN_TOOLS,
            },
            {
                "id": "latacunga",
                "nombre": "Data Mashca (portal municipal CKAN de Latacunga, independiente del nacional)",
                "base": "https://datosabiertos.latacunga.gob.ec/",
                "tools": _CKAN_TOOLS,
            },
            {
                "id": "sri",
                "nombre": ("SRI: datasets fuera de CKAN, RUC y estadísticas de recaudación"),
                "base": "https://www.sri.gob.ec/datasets",
                "tools": [
                    "search_archivos",
                    "get_sri_ruc_info",
                    "get_ficha_ruc",
                    "search_sri_ruc",
                ],
            },
            {
                "id": "arcsa",
                "nombre": "ARCSA Base de Registros Emitidos (registro sanitario vigente)",
                "base": "https://www.controlsanitario.gob.ec/base-de-datos/",
                "tools": ["list_archivo_secciones", "get_archivo_seccion"],
            },
            {
                "id": "gobec",
                "nombre": "gob.ec trámites / instituciones / regulaciones",
                "base": "https://www.gob.ec/api/v1/",
                "tools": [
                    "search_tramites",
                    "get_tramite_info",
                    "get_tramite_estadisticas",
                    "search_regulaciones",
                    "get_regulacion_info",
                    "list_instituciones",
                    "get_institucion_info",
                ],
            },
            {
                "id": "sercop",
                "nombre": "SERCOP Contrataciones Abiertas OCDS",
                "base": "https://datosabiertos.compraspublicas.gob.ec/PLATAFORMA/",
                "tools": ["search_contratos", "get_contrato_info", "get_resumen_compras"],
            },
            {
                "id": "sgr",
                "nombre": "SGR Gestión de Riesgos (COE + SAT)",
                "base": "https://sgrportal.gestionderiesgos.gob.ec/server/rest/services",
                "tools": ["search_eventos_riesgo", "list_sat_tsunami"],
            },
            {
                "id": "sgr-publicaciones",
                "nombre": "SGR Gestión de Riesgos (SITREP de eventos adversos y Biblioteca)",
                "base": "https://www.gestionderiesgos.gob.ec/",
                "tools": [
                    "search_sgr_sitreps",
                    "get_sgr_sitrep_archivos",
                    "list_archivo_secciones",
                    "get_archivo_seccion",
                ],
            },
            {
                "id": "inamhi",
                "nombre": "INAMHI (geoportal hidrometeorológico, capas WMS/WFS)",
                "base": "https://geoservicios.inamhi.gob.ec/geoserver",
                "tools": ["search_capas_geo", "get_capa_geo_datos"],
            },
            {
                "id": "igm",
                "nombre": "IGM (cartografía oficial: 737 capas WFS a 1:1M, 1:50.000 y 1:25.000)",
                "base": "https://www.geoportaligm.gob.ec",
                "tools": ["search_capas_geo", "get_capa_geo_datos"],
            },
            {
                "id": "turismo",
                "nombre": "Turismo (Boletín de Cifras del Sector Turismo, Ministerio de Producción)",
                "base": "https://www.produccion.gob.ec/boletin-de-cifras-sector-turismo/",
                "tools": ["search_archivos"],
            },
            {
                "id": "sni_evaluaciones",
                "nombre": "SNI (Banco de evaluaciones de intervenciones públicas: 108 informes 2011-2026)",
                "base": "https://www.sni.gob.ec/informacion-para-la-planificacion/informacion-estadistica/banco-de-evaluaciones/",
                "tools": ["search_archivos"],
            },
            {
                "id": "sni_pnd",
                "nombre": "SNI (visor de indicadores del Plan Nacional de Desarrollo 2024-2025)",
                "base": "https://www.sni.gob.ec/visor-de-indicadores-del-plan-nacional-de-desarrollo/",
                "tools": ["query_sut_indicador", "get_sut_indicador_schema", "list_catalogo"],
            },
            {
                "id": "ods_ecuador",
                "nombre": "ODS Ecuador (informes, revisiones locales y alineación PND-ODS)",
                "base": "https://www.odsecuador.ec/",
                "tools": ["search_archivos", "query_sut_indicador"],
            },
            {
                "id": "arca",
                "nombre": "ARCA (boletines estadísticos de agua potable y saneamiento)",
                "base": "https://www.regulacionagua.gob.ec/",
                "tools": ["search_archivos"],
            },
            {
                "id": "aviacion",
                "nombre": "DGAC / AIS Ecuador (AIP de aeródromos, METAR, NOTAM, SIGMET)",
                "base": "https://www.ais.aviacioncivil.gob.ec/",
                "tools": [
                    "list_aip_aerodromos",
                    "get_aip_aerodromo",
                    "get_aviso_aeronautico",
                ],
            },
            {
                "id": "igepn",
                "nombre": "Instituto Geofísico EPN (catálogo sísmico + informes sísmicos/volcánicos)",
                "base": "https://www.igepn.edu.ec/portal/eventos/www/",
                "tools": [
                    "search_sismos",
                    "search_informes_igepn",
                    "get_informe_igepn",
                ],
            },
            {
                "id": "usgs",
                "nombre": "USGS (catálogo sísmico histórico, desde 1900)",
                "base": "https://earthquake.usgs.gov/fdsnws/event/1/",
                "tools": ["search_sismos"],
            },
            {
                "id": "geo",
                "nombre": "DPA provincias, cantones y parroquias (referencia offline INEC)",
                "tools": ["lookup_ubicacion", "get_ficha_canton"],
            },
            {
                "id": "anda",
                "nombre": "ANDA / INEC (encuestas, censos y microdatos)",
                "base": "https://anda.inec.gob.ec/anda5/",
                "tools": [
                    "search_anda",
                    "get_anda_survey_info",
                    "get_anda_materiales",
                    "download_anda_microdata",
                    "get_estadistica_electrica",
                ],
            },
            {
                "id": "inec-estadisticas",
                "nombre": "Ecuador en Cifras / INEC (estadísticas publicadas)",
                "base": "https://www.ecuadorencifras.gob.ec/",
                "tools": [
                    "search_inec_estadisticas",
                    "get_inec_estadistica_files",
                    "search_inec_publicaciones",
                    "get_inec_publicacion_archivos",
                    "ipc_ponderaciones",
                    "ipc_indice_personal",
                    "ipc_valores_reales",
                ],
            },
            {
                "id": "ant-siniestros",
                "nombre": "Siniestros de tránsito (registros de la ANT, vía INEC y CKAN)",
                "base": "https://www.ecuadorencifras.gob.ec/",
                "tools": ["search_siniestros_ant"],
            },
            {
                "id": "inec-biinec",
                "nombre": "BIINEC / INEC (lista curada de registros)",
                "base": "https://aplicaciones3.ecuadorencifras.gob.ec/BIINEC-war/",
                "tools": ["search_biinec_extras"],
            },
            {
                "id": "inec-censo",
                "nombre": "Censo Ecuador 2022 / INEC (microdatos completos y tabulados de resultados)",
                "base": "https://www.censoecuador.gob.ec/",
                "tools": ["search_archivos"],
            },
            {
                "id": "bce",
                "nombre": (
                    "Banco Central del Ecuador (BCEData, Información "
                    "Estadística Mensual, indicadores diarios en línea y "
                    "remesas de trabajadores)"
                ),
                "base": "https://contenido.bce.fin.ec/",
                "tools": [
                    "search_indicadores_bce",
                    "get_indicador_bce",
                    "get_salario_basico",
                    "audit_bce_catalog",
                    "compare_bce_sources",
                    "search_bce_iem",
                    "get_bce_iem_table",
                    "search_bce_paginas",
                    "get_bce_pagina_archivos",
                    "list_catalogo",
                    "get_bce_indicador_diario",
                    "search_bce_calendario",
                ],
            },
            {
                "id": "sipa",
                "nombre": "SIPA / Ministerio de Agricultura (estadísticas agropecuarias)",
                "base": "https://sipa.agricultura.gob.ec/",
                "tools": [
                    "list_archivo_secciones",
                    "get_archivo_seccion",
                    "get_sipa_resumen_indicadores",
                    "search_capas_geo",
                    "get_capa_geo_datos",
                ],
            },
            {
                "id": "petroecuador",
                "nombre": "EP Petroecuador (Cifras Institucionales y precios de combustibles en terminal desde 2018)",
                "base": "https://www.eppetroecuador.ec/",
                "tools": [
                    "get_precios_combustibles",
                    "list_archivo_secciones",
                    "get_archivo_seccion",
                    "read_pdf",
                ],
            },
            {
                "id": "energia",
                "nombre": (
                    "Ministerio de Ambiente y Energía (estadística de "
                    "hidrocarburos, minería y Balance Energético Nacional)"
                ),
                "base": "https://www.ambienteyenergia.gob.ec/",
                "tools": [
                    "list_archivo_secciones",
                    "get_archivo_seccion",
                    "read_pdf",
                ],
            },
            {
                "id": "bvg",
                "nombre": "Bolsa de Valores de Guayaquil (estadísticas históricas)",
                "base": "https://www.bolsadevaloresguayaquil.com/",
                "tools": ["list_archivo_secciones", "get_archivo_seccion"],
            },
            {
                "id": "bvq",
                "nombre": "Bolsa de Valores de Quito (estadísticas)",
                "base": "https://www.bolsadequito.com/index.php/estadisticas",
                "tools": ["list_archivo_secciones", "get_archivo_seccion"],
            },
            {
                "id": "contraloria",
                "nombre": "Contraloría General del Estado (informes de auditoría)",
                "base": "https://www.contraloria.gob.ec/Portal/24287",
                "tools": [
                    "list_catalogo",
                    "get_contraloria_informe",
                ],
            },
            {
                "id": "supercias",
                "nombre": (
                    "Superintendencia de Compañías (directorio de compañías, auditores externos)"
                ),
                "base": "https://mercadodevalores.supercias.gob.ec/reportes/",
                "tools": [
                    "search_companias",
                    "get_compania_info",
                    "search_auditores",
                    "get_auditor_info",
                ],
            },
            {
                "id": "supercias-financials",
                "nombre": "Superintendencia de Compañías (ranking financiero, 2008 en adelante)",
                "base": "https://appscvsmovil.supercias.gob.ec/ranking/",
                "tools": ["search_ranking", "get_financials"],
            },
            {
                "id": "superbancos",
                "nombre": (
                    "Superintendencia de Bancos (boletines financieros y de series, "
                    "indicadores de solidez, volumen de crédito, CAPCOL, seguridad "
                    "social, estudios)"
                ),
                "base": "https://www.superbancos.gob.ec/estadisticas/portalestudios",
                "tools": [
                    "list_archivo_secciones",
                    "get_archivo_seccion",
                ],
            },
            {
                "id": "cenace",
                "nombre": (
                    "CENACE (snapshot en vivo de generación y demanda eléctrica, "
                    "boletín mensual de transacciones y Biblioteca)"
                ),
                "base": "https://www.cenace.gob.ec/",
                "tools": [
                    "get_cenace_tablero",
                    "get_cenace_boletin",
                    "list_archivo_secciones",
                    "get_archivo_seccion",
                ],
            },
            {
                "id": "arconel",
                "nombre": (
                    "ARCONEL (reportes estadísticos, capas ArcGIS de balance y "
                    "facturación, estadística anual, tarifas y regulaciones)"
                ),
                "base": "https://arconel.gob.ec/",
                "tools": [
                    "list_catalogo",
                    "get_arconel_reporte",
                    "search_capas_geo",
                    "get_capa_geo_datos",
                    "list_archivo_secciones",
                    "get_archivo_seccion",
                ],
            },
            {
                "id": "celec",
                "nombre": "CELEC EP (centrales de generación y red de transmisión, ArcGIS)",
                "base": "https://portalarcgis.celec.gob.ec/server/rest/services/Hosted",
                "tools": ["search_capas_geo", "get_capa_geo_datos"],
            },
            {
                "id": "eeq",
                "nombre": "Empresa Eléctrica Quito (cronogramas de cortes de luz en PDF)",
                "base": "https://www.eeq.com.ec/",
                "tools": ["search_cortes", "get_cortes_horarios"],
            },
            {
                "id": "centrosur",
                "nombre": (
                    "Centrosur (cronogramas de cortes de luz en Azuay, Cañar y Morona Santiago)"
                ),
                "base": "https://www.centrosur.gob.ec/",
                "tools": ["search_cortes", "get_cortes_horarios"],
            },
            {
                "id": "emelnorte",
                "nombre": (
                    "Emelnorte (avisos de cortes por mantenimiento en Imbabura, "
                    "Carchi y norte de Pichincha)"
                ),
                "base": "https://www.emelnorte.com/",
                "tools": ["search_cortes", "get_cortes_horarios"],
            },
            {
                "id": "elecgalapagos",
                "nombre": "ElecGalápagos (avisos de mantenimientos programados por isla)",
                "base": "https://www.elecgalapagos.com.ec/",
                "tools": ["search_cortes", "get_cortes_horarios"],
            },
            {
                "id": "eeasa",
                "nombre": "EEASA (cortes en Tungurahua y Pastaza, vigentes y de la crisis de 2024, y estadística anual 2008-2024)",
                "base": "https://www.eeasa.com.ec/",
                "tools": [
                    "search_cortes",
                    "get_cortes_horarios",
                    "list_archivo_secciones",
                    "get_archivo_seccion",
                ],
            },
            {
                "id": "sut",
                "nombre": (
                    "Ministerio del Trabajo / SUT (tableros Power BI en vivo: "
                    "contratos, brechas de empleo, políticas de género)"
                ),
                "base": "https://sut.trabajo.gob.ec/",
                "tools": [
                    "list_catalogo",
                    "get_sut_indicador_schema",
                    "query_sut_indicador",
                ],
            },
            {
                "id": "cfn",
                "nombre": "CFN (Corporación Financiera Nacional: crédito por provincia, estados financieros y garantías del FNG, Power BI en vivo)",
                "base": "https://www.cfn.fin.ec/estadisticas/",
                "tools": [
                    "list_catalogo",
                    "get_sut_indicador_schema",
                    "query_sut_indicador",
                ],
            },
            {
                "id": "gremios",
                "nombre": "Gremios privados: FEDEXPOR (Expordata, comercio exterior mensual) y AEADE (ventas de vehículos, anuarios)",
                "base": "https://www.fedexpor.com/inteligencia-comercial/reporte-expordata/",
                "tools": ["search_archivos"],
            },
            {
                "id": "judicatura",
                "nombre": (
                    "Consejo de la Judicatura (Portal de Estadística Judicial: "
                    "tableros Power BI en vivo de audiencias, mediación, "
                    "notarial, productividad de jueces, SUPA)"
                ),
                "base": "https://fsweb.funcionjudicial.gob.ec/estadisticas/",
                "tools": [
                    "list_catalogo",
                    "get_sut_indicador_schema",
                    "query_sut_indicador",
                ],
            },
            {
                "id": "arcotel",
                "nombre": (
                    "ARCOTEL (estadísticas del sector de telecomunicaciones: "
                    "reportes mensuales, boletines anuales/temáticos y 25 series XLSX "
                    "con historia completa)"
                ),
                "base": "https://www.arcotel.gob.ec/",
                "tools": ["search_archivos"],
            },
            {
                "id": "trabajo",
                "nombre": (
                    "Ministerio del Trabajo (salarios sectoriales y boletín estadístico anual)"
                ),
                "base": "https://www.trabajo.gob.ec/",
                "tools": [
                    "search_archivos",
                ],
            },
            {
                "id": "iess",
                "nombre": (
                    "IESS (afiliados activos por mes en Power BI en vivo, boletines y "
                    "documentos estadísticos, certificado de cumplimiento patronal)"
                ),
                "base": "https://www.iess.gob.ec/",
                "tools": [
                    "list_catalogo",
                    "get_iess_archivos",
                    "get_sut_indicador_schema",
                    "query_sut_indicador",
                    "get_certificado_cumplimiento_patronal",
                ],
            },
            {
                "id": "seps",
                "nombre": "SEPS (estadísticas de la economía popular y solidaria)",
                "base": "https://estadisticas.seps.gob.ec/",
                "tools": ["list_archivo_secciones", "get_archivo_seccion"],
            },
            {
                "id": "mef",
                "nombre": "MEF / SENAE (operaciones fiscales, tributos recaudados, boletín de deuda pública y proforma del Presupuesto General del Estado)",
                "base": "https://www.economicoproductivo.gob.ec/",
                "tools": ["search_archivos", "get_proforma_pge"],
            },
            {
                "id": "senescyt",
                "nombre": "SENESCYT / Educación Superior (estadísticas SIAU y Biblioteca)",
                "base": "https://siau.senescyt.gob.ec/",
                "tools": [
                    "search_archivos",
                    "list_archivo_secciones",
                    "get_archivo_seccion",
                ],
            },
            {
                "id": "minedec",
                "nombre": "MINEDEC (matrícula escolar histórica, registros AMIE por año lectivo en XLSX/CSV, archivos temáticos)",
                "base": "https://educacion.gob.ec/datos-abiertos-minedec/",
                "tools": ["search_archivos"],
            },
            {
                "id": "ineval",
                "nombre": "INEVAL (resultados de evaluaciones educativas)",
                "base": "https://evaluaciones.evaluacion.gob.ec/BI",
                "tools": ["list_archivo_secciones", "get_archivo_seccion"],
            },
            {
                "id": "cne",
                "nombre": "CNE (resultados y registro electoral por proceso, 2002-2025)",
                "base": "https://www.cne.gob.ec/estadisticas/bases-de-datos/",
                "tools": ["list_archivo_secciones", "get_archivo_seccion"],
            },
            {
                "id": "infomies",
                "nombre": "infoMIES (bases mensuales y boletines zonales del MIES)",
                "base": "https://info.desarrollohumano.gob.ec/",
                "tools": [
                    "search_infomies_bases_mensuales",
                    "search_infomies_boletines_zonales",
                ],
            },
            {
                "id": "msp",
                "nombre": (
                    "MSP (gacetas epidemiológicas, datos abiertos de servicios y vacunas, precios techo de medicamentos, capas ArcGIS: "
                    "establecimientos de la red pública, indicadores de salud sexual y "
                    "reproductiva, atenciones y egresos)"
                ),
                "base": "https://www.salud.gob.ec/",
                "tools": ["search_archivos", "search_capas_geo", "get_capa_geo_datos"],
            },
            {
                "id": "mit",
                "nombre": "MIT (ex MTOP: informe diario de la Red Vial Estatal)",
                "base": "https://www.mit.gob.ec/",
                "tools": ["search_archivos"],
            },
            {
                "id": "cnig",
                "nombre": "CNIG (estadísticas de violencia de género y femicidios)",
                "base": "https://www.igualdadgenero.gob.ec/violencia/",
                "tools": ["search_archivos"],
            },
            {
                "id": "snai",
                "nombre": "SNAI (población penitenciaria)",
                "base": "https://www.atencionintegral.gob.ec/estadisticas/",
                "tools": ["search_archivos"],
            },
            {
                "id": "luces_nocturnas",
                "nombre": "Banco Mundial Space2Stats (luces nocturnas por cantón, NASA Black Marble)",
                "base": "https://datacatalog.worldbank.org/search/dataset/0066940",
                "tools": ["get_ficha_canton"],
            },
            {
                "id": "cepalstat",
                "nombre": "CEPALSTAT (indicadores de CEPAL filtrados a Ecuador)",
                "base": "https://api-cepalstat.cepal.org/cepalstat/api/v1",
                "tools": ["search_cepalstat_indicadores", "get_cepalstat_indicador"],
            },
            {
                "id": "series_internacionales",
                "nombre": "Series internacionales con Ecuador: Banco Mundial (WDI, otras bases y PIP de pobreza y desigualdad), IRENA, Ember, XM Colombia, UN Comtrade, FMI, OMS, OIT, ACNUR, UNICEF, UNESCO UIS",
                "base": "https://api.worldbank.org/v2",
                "tools": ["get_serie_internacional"],
            },
            {
                "id": "guayaquil",
                "nombre": "Municipio de Guayaquil (ArcGIS Online: uso de suelo, amenazas, equipamientos)",
                "base": "https://services7.arcgis.com/NWWHhu45fOJtCgG3/arcgis/rest/services",
                "tools": ["search_capas_geo", "get_capa_geo_datos"],
            },
            {
                "id": "quito",
                "nombre": "Municipio de Quito (ArcGIS: 16 capas)",
                "base": "https://geoquito.quito.gob.ec/server/rest/services",
                "tools": ["search_capas_geo", "get_capa_geo_datos"],
            },
            {
                "id": "ambato",
                "nombre": "Municipio de Ambato (ArcGIS Online: 8 capas)",
                "base": "https://services9.arcgis.com/KATPZHwySt7LDkzQ/arcgis/rest/services",
                "tools": ["search_capas_geo", "get_capa_geo_datos"],
            },
            {
                "id": "riobamba",
                "nombre": "Municipio de Riobamba (ArcGIS Online: 11 capas)",
                "base": "https://services9.arcgis.com/WR0heBS35BiLFAuA/arcgis/rest/services",
                "tools": ["search_capas_geo", "get_capa_geo_datos"],
            },
            {
                "id": "iic_quito",
                "nombre": "Municipio de Quito — Instituto de Investigaciones de la Ciudad (estudios y boletines: mercado laboral, pobreza, vivienda, ENIGHUR del DMQ)",
                "base": "https://investigaciones.quito.gob.ec/",
                "tools": ["search_archivos"],
            },
            {
                "id": "quito_como_vamos",
                "nombre": "Quito Cómo Vamos (sociedad civil: base por persona de la encuesta de percepción 2020-2024, informes de calidad de vida desde 2020 y fichas por tema)",
                "base": "https://quitocomovamos.org/",
                "tools": ["search_archivos"],
            },
            {
                "id": "epmmop",
                "nombre": "EPMMOP — Empresa Metropolitana de Movilidad y Obras Públicas de Quito (transparencia mensual desde 2011: presupuesto, contratación, metas, planes, convenios, auditorías y crédito; no responde desde algunas redes fuera de Ecuador)",
                "base": "https://epmmop.quito.gob.ec/",
                "tools": ["search_archivos"],
            },
            {
                "id": "eeq",
                "nombre": "EEQ — Empresa Eléctrica Quito (rendición de cuentas 2013-2025; transparencia mensual 2015-2023: presupuesto, contratación, metas, planes, auditorías y crédito)",
                "base": "https://www.eeq.com.ec/",
                "tools": ["search_archivos"],
            },
            {
                "id": "observatorio_habitat",
                "nombre": "Observatorio del Hábitat de Quito (vivienda, servicios, ingreso y expansión urbana del DMQ vs Ecuador, con error estándar)",
                "base": "https://geoquito.quito.gob.ec/observatorio_habitat/",
                "tools": ["get_observatorio_habitat"],
            },
            {
                "id": "asamblea_proyectos_ley",
                "nombre": "Asamblea Nacional (proyectos de ley presentados desde 2009: fase y documentos)",
                "base": "https://leyes.asambleanacional.gob.ec/",
                "tools": ["search_proyectos_ley", "get_proyecto_ley_documentos"],
            },
            {
                "id": "fcd_observatorio_legislativo",
                "nombre": "Observatorio Legislativo de la Fundación Ciudadanía y Desarrollo (sociedad civil: votaciones del Pleno de la Asamblea y asambleístas, 2025-2029)",
                "base": "https://observatoriolegislativo.ec/",
                "tools": ["search_votaciones_asamblea", "list_asambleistas"],
            },
            {
                "id": "fcd_ojo_al_concejo",
                "nombre": "Ojo al Concejo de la Fundación Ciudadanía y Desarrollo (sociedad civil: proyectos de ordenanza y resolución de los concejos de Quito, Guayaquil y Cuenca, hasta 2025)",
                "base": "https://ojoalconcejo.org/",
                "tools": ["search_proyectos_concejo"],
            },
            {
                "id": "fcd_banderas_rojas",
                "nombre": "Banderas rojas en contratación pública de la Fundación Ciudadanía y Desarrollo (sociedad civil: puntajes por procedimiento sobre el OCDS de SERCOP, 2015 a marzo de 2024)",
                "base": "https://www.contratostransparentes.ec/banderas-rojas",
                "tools": ["get_banderas_rojas"],
            },
            {
                "id": "fcd_radiografia_politica",
                "nombre": "Radiografía Política de la Fundación Ciudadanía y Desarrollo (sociedad civil: declaraciones patrimoniales, impuestos pagados y estudios de funcionarios, candidatos, jueces y fiscales)",
                "base": "https://www.radiografiapolitica.org/datos-abiertos",
                "tools": ["search_funcionarios_patrimonio"],
            },
            {
                "id": "fcd_observatorio_judicial",
                "nombre": "Observatorio Judicial de la Fundación Ciudadanía y Desarrollo (sociedad civil: causas de la Corte Nacional, destituciones judiciales, consultorios jurídicos, accesibilidad y servidores; histórico 2009-2019, CC0)",
                "base": "https://observatoriojudicial.ec/datos-abiertos-observatorio-judicial",
                "tools": ["get_observatorio_judicial"],
            },
            {
                "id": "nasa_power",
                "nombre": "NASA POWER (clima diario y mensual de satélite y modelo, por cantón o coordenada)",
                "base": "https://power.larc.nasa.gov/api/temporal",
                "tools": ["get_clima_nasa_power"],
            },
            {
                "id": "inamhi_tiempo",
                "nombre": "INAMHI — tiempo actual (lluvia en estaciones automáticas, pronóstico oficial y advertencias, por cantón o coordenada)",
                "base": "https://servicios.inamhi.gob.ec/wp-json/inamhi/v1",
                "tools": ["get_tiempo_inamhi"],
            },
            {
                "id": "utilidades",
                "nombre": "Utilidades transversales (búsqueda global, archivos, orientación)",
                "tools": [
                    "search_ecuador",
                    "investigate_dataset",
                    "list_zip_contents",
                    "read_zip_member",
                    "aggregate_csv",
                    "get_download_script",
                    "check_answer",
                ],
            },
        ]
    }


def register_catalog_resources(mcp: MCPServer) -> None:
    @mcp.resource(
        "ecuador://fuentes",
        name="fuentes_ecuador",
        title="Fuentes del MCP Ecuador",
        description="Catálogo de fuentes gubernamentales integradas en este servidor.",
        mime_type="application/json",
    )
    def fuentes() -> str:
        return json.dumps(_fuentes_payload(), ensure_ascii=False, indent=2)

    @mcp.resource(
        "ecuador://herramientas/{nombre}",
        name="referencia_herramienta",
        title="Referencia completa de una herramienta",
        description=(
            "Documentación completa de un tool (alcance, parámetros, límites de "
            "la fuente); tools/list solo lleva un resumen."
        ),
        mime_type="text/plain",
    )
    def herramienta(nombre: str) -> str:
        if nombre not in TOOL_DOCS:
            raise ValueError(f"Tool '{nombre}' no existe. Ver tools/list o ecuador://fuentes.")
        return TOOL_DOCS[nombre]

    @mcp.resource(
        "ecuador://provincias",
        name="provincias_ecuador",
        title="Provincias del Ecuador",
        description="24 provincias con código INEC, capital y región natural.",
        mime_type="application/json",
    )
    def provincias() -> str:
        return json.dumps(list_provincias(), ensure_ascii=False, indent=2)

    @mcp.resource(
        "ecuador://cantones",
        name="cantones_ecuador",
        title="Cantones del Ecuador",
        description=f"Cantones con código INEC, provincia, región y población. {POBLACION_NOTA}",
        mime_type="application/json",
    )
    def cantones() -> str:
        return json.dumps(list_cantones(), ensure_ascii=False, indent=2)

    @mcp.resource(
        "ecuador://parroquias",
        name="parroquias_ecuador",
        title="Parroquias del Ecuador",
        description="Parroquias con código INEC, cantón y provincia (~1040).",
        mime_type="application/json",
    )
    def parroquias() -> str:
        return json.dumps(list_parroquias(), ensure_ascii=False, indent=2)

    @mcp.resource(
        "ecuador://instituciones-clave",
        name="instituciones_clave",
        title="Instituciones clave gob.ec",
        description="IDs frecuentes para search_tramites(institution_id=...).",
        mime_type="application/json",
    )
    def instituciones_clave() -> str:
        return json.dumps(_INSTITUCIONES_CLAVE, ensure_ascii=False, indent=2)
