import logging

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from helpers import routing
from helpers.geo_proxy import (
    GEOBLOCKED_TOOLS,
    explicit_hidden_tools,
    hidden_tools,
    hide_geoblocked,
)
from helpers.logging import MAIN_LOGGER_NAME
from tools.aggregate_csv import register_aggregate_csv_tool
from tools.archivo_secciones import register_archivo_secciones_tools
from tools.arconel_reportes import (
    register_get_arconel_reporte_tool,
)
from tools.audit_bce_catalog import register_audit_bce_catalog_tool
from tools.aviso_aeronautico import register_aviso_aeronautico_tool
from tools.bce_paginas import register_bce_paginas_tools
from tools.check_answer import register_check_answer_tool
from tools.compare_bce_sources import register_compare_bce_sources_tool
from tools.cortes import register_cortes_tools
from tools.detect_series_pattern import register_detect_series_pattern_tool
from tools.download_anda_microdata import register_download_anda_microdata_tool
from tools.download_resource import register_download_resource_tool
from tools.geoportal import register_geoportal_tools
from tools.get_aip_aerodromo import register_get_aip_aerodromo_tool
from tools.get_anda_materiales import register_get_anda_materiales_tool
from tools.get_anda_survey_info import register_get_anda_survey_info_tool
from tools.get_auditor_info import register_get_auditor_info_tool
from tools.get_banderas_rojas import register_get_banderas_rojas_tool
from tools.get_bce_iem_table import register_get_bce_iem_table_tool
from tools.get_bce_indicador_diario import register_get_bce_indicador_diario_tool
from tools.get_category_info import register_get_category_info_tool
from tools.get_cenace_boletin import register_get_cenace_boletin_tool
from tools.get_cenace_tablero import register_get_cenace_tablero_tool
from tools.get_cepalstat_indicador import register_get_cepalstat_indicador_tool
from tools.get_certificado_cumplimiento_patronal import (
    register_get_certificado_cumplimiento_patronal_tool,
)
from tools.get_clima_nasa_power import register_get_clima_nasa_power_tool
from tools.get_compania_info import register_get_compania_info_tool
from tools.get_contraloria_informe import register_get_contraloria_informe_tool
from tools.get_contrato_info import register_get_contrato_info_tool
from tools.get_dataset_info import register_get_dataset_info_tool
from tools.get_download_script import register_get_download_script_tool
from tools.get_estadistica_electrica import register_get_estadistica_electrica_tool
from tools.get_ficha_canton import register_get_ficha_canton_tool
from tools.get_ficha_ruc import register_get_ficha_ruc_tool
from tools.get_financials import register_get_financials_tool
from tools.get_iess_archivos import register_get_iess_archivos_tool
from tools.get_indicador_bce import register_get_indicador_bce_tool
from tools.get_inec_estadistica_files import register_get_inec_estadistica_files_tool
from tools.get_inec_publicacion_archivos import (
    register_get_inec_publicacion_archivos_tool,
)
from tools.get_informe_igepn import register_get_informe_igepn_tool
from tools.get_institucion_info import register_get_institucion_info_tool
from tools.get_observatorio_habitat import register_get_observatorio_habitat_tool
from tools.get_observatorio_judicial import register_get_observatorio_judicial_tool
from tools.get_organization_info import register_get_organization_info_tool
from tools.get_precios_combustibles import register_get_precios_combustibles_tool
from tools.get_proforma_pge import register_get_proforma_pge_tool
from tools.get_regulacion_info import register_get_regulacion_info_tool
from tools.get_resource_info import register_get_resource_info_tool
from tools.get_resumen_compras import register_get_resumen_compras_tool
from tools.get_salario_basico import register_get_salario_basico_tool
from tools.get_sgr_sitrep_archivos import register_get_sgr_sitrep_archivos_tool
from tools.get_sipa_resumen_indicadores import (
    register_get_sipa_resumen_indicadores_tool,
)
from tools.get_sri_ruc_info import register_get_sri_ruc_info_tool
from tools.get_sut_indicador_schema import register_get_sut_indicador_schema_tool
from tools.get_tiempo_inamhi import register_get_tiempo_inamhi_tool
from tools.get_tramite_estadisticas import register_get_tramite_estadisticas_tool
from tools.get_tramite_info import register_get_tramite_info_tool
from tools.investigate_dataset import register_investigate_dataset_tool
from tools.ipc import register_ipc_tools
from tools.list_aip_aerodromos import register_list_aip_aerodromos_tool
from tools.list_asambleistas import register_list_asambleistas_tool
from tools.list_catalogo import register_list_catalogo_tool
from tools.list_categories import register_list_categories_tool
from tools.list_dataset_resources import register_list_dataset_resources_tool
from tools.list_instituciones import register_list_instituciones_tool
from tools.list_sat_tsunami import register_list_sat_tsunami_tool
from tools.list_zip_contents import register_list_zip_contents_tool
from tools.lookup_ubicacion import register_lookup_ubicacion_tool
from tools.preview_resource_data import register_preview_resource_data_tool
from tools.proyectos_ley import register_proyectos_ley_tools
from tools.query_resource_data import register_query_resource_data_tool
from tools.query_sut_indicador import register_query_sut_indicador_tool
from tools.read_pdf import register_read_pdf_tool
from tools.read_zip_member import register_read_zip_member_tool
from tools.search_anda import register_search_anda_tool
from tools.search_archivos import register_search_archivos_tool
from tools.search_auditores import register_search_auditores_tool
from tools.search_bce_calendario import register_search_bce_calendario_tool
from tools.search_bce_iem import register_search_bce_iem_tool
from tools.search_biinec_extras import register_search_biinec_extras_tool
from tools.search_cepalstat_indicadores import (
    register_search_cepalstat_indicadores_tool,
)
from tools.search_companias import register_search_companias_tool
from tools.search_contratos import register_search_contratos_tool
from tools.search_datasets import register_search_datasets_tool
from tools.search_ecuador import register_search_ecuador_tool
from tools.search_eventos_riesgo import register_search_eventos_riesgo_tool
from tools.search_funcionarios_patrimonio import (
    register_search_funcionarios_patrimonio_tool,
)
from tools.search_indicadores_bce import register_search_indicadores_bce_tool
from tools.search_inec_estadisticas import register_search_inec_estadisticas_tool
from tools.search_inec_publicaciones import register_search_inec_publicaciones_tool
from tools.search_infomies_bases_mensuales import (
    register_search_infomies_bases_mensuales_tool,
)
from tools.search_infomies_boletines_zonales import (
    register_search_infomies_boletines_zonales_tool,
)
from tools.search_informes_igepn import register_search_informes_igepn_tool
from tools.search_organizations import register_search_organizations_tool
from tools.search_proyectos_concejo import register_search_proyectos_concejo_tool
from tools.search_ranking import register_search_ranking_tool
from tools.search_regulaciones import register_search_regulaciones_tool
from tools.search_sgr_sitreps import register_search_sgr_sitreps_tool
from tools.search_siniestros_ant import register_search_siniestros_ant_tool
from tools.search_sismos import register_search_sismos_tool
from tools.search_sri_ruc import register_search_sri_ruc_tool
from tools.search_tramites import register_search_tramites_tool
from tools.search_votaciones_asamblea import register_search_votaciones_asamblea_tool
from tools.serie_internacional import register_serie_internacional_tools

logger = logging.getLogger(MAIN_LOGGER_NAME)


def _remove_hidden_tools(mcp: MCPServer) -> None:
    """Drop the tools named in ECUADOR_MCP_HIDE_TOOLS and those no origin reaches.

    A name that matches no registered tool is almost always a typo, which
    would leave a broken tool visible without a word; say so in the log.
    Some geoblocked tools are skipped at registration and the rest (SERCOP's)
    are registered and removed here, so a geoblocked name that is not found is
    not unknown.
    """
    skipped = GEOBLOCKED_TOOLS if hide_geoblocked() else frozenset()
    explicit = explicit_hidden_tools()
    unknown = []
    for name in sorted(hidden_tools()):
        try:
            mcp.remove_tool(name)
        except ToolError:
            if name in explicit and name not in skipped:
                unknown.append(name)
    if unknown:
        logger.warning("ECUADOR_MCP_HIDE_TOOLS names no registered tool: %s", ", ".join(unknown))


def register_tools(mcp: MCPServer) -> None:
    """Register all MCP tools with the provided MCPServer instance."""
    register_search_ecuador_tool(mcp)
    register_lookup_ubicacion_tool(mcp)
    register_search_eventos_riesgo_tool(mcp)
    register_search_sgr_sitreps_tool(mcp)
    register_get_sgr_sitrep_archivos_tool(mcp)
    register_list_sat_tsunami_tool(mcp)
    register_search_sismos_tool(mcp)
    register_search_informes_igepn_tool(mcp)
    register_get_informe_igepn_tool(mcp)
    register_aviso_aeronautico_tool(mcp)
    register_list_aip_aerodromos_tool(mcp)
    register_get_aip_aerodromo_tool(mcp)

    register_search_datasets_tool(mcp)
    register_get_dataset_info_tool(mcp)
    register_list_dataset_resources_tool(mcp)
    register_get_resource_info_tool(mcp)
    register_preview_resource_data_tool(mcp)
    register_detect_series_pattern_tool(mcp)
    register_download_resource_tool(mcp)
    register_get_download_script_tool(mcp)
    register_query_resource_data_tool(mcp)
    register_search_organizations_tool(mcp)
    register_get_organization_info_tool(mcp)
    register_list_categories_tool(mcp)
    register_get_category_info_tool(mcp)
    register_get_sri_ruc_info_tool(mcp)
    register_search_sri_ruc_tool(mcp)
    register_get_ficha_canton_tool(mcp)
    register_get_ficha_ruc_tool(mcp)
    register_read_pdf_tool(mcp)
    register_list_zip_contents_tool(mcp)
    register_read_zip_member_tool(mcp)
    register_aggregate_csv_tool(mcp)
    register_investigate_dataset_tool(mcp)

    register_search_tramites_tool(mcp)
    register_get_tramite_info_tool(mcp)
    register_get_tramite_estadisticas_tool(mcp)
    register_list_instituciones_tool(mcp)
    register_get_institucion_info_tool(mcp)

    # Skipped on hosts outside the region that set ECUADOR_MCP_HIDE_GEOBLOCKED
    # (helpers/geo_proxy.GEOBLOCKED_TOOLS), so clients aren't offered tools
    # that can only fail there.
    if not hide_geoblocked():
        register_search_anda_tool(mcp)
        register_get_anda_survey_info_tool(mcp)
        register_get_anda_materiales_tool(mcp)
        register_download_anda_microdata_tool(mcp)
        register_get_estadistica_electrica_tool(mcp)

    register_search_inec_estadisticas_tool(mcp)
    register_get_inec_estadistica_files_tool(mcp)
    register_search_inec_publicaciones_tool(mcp)
    register_get_inec_publicacion_archivos_tool(mcp)
    register_ipc_tools(mcp)
    register_search_biinec_extras_tool(mcp)
    register_search_siniestros_ant_tool(mcp)
    if not hide_geoblocked():
        register_search_infomies_bases_mensuales_tool(mcp)
        register_search_infomies_boletines_zonales_tool(mcp)

    register_search_regulaciones_tool(mcp)
    register_get_regulacion_info_tool(mcp)

    register_get_sipa_resumen_indicadores_tool(mcp)

    register_list_catalogo_tool(mcp)
    register_get_sut_indicador_schema_tool(mcp)
    register_query_sut_indicador_tool(mcp)

    register_get_contraloria_informe_tool(mcp)

    register_get_iess_archivos_tool(mcp)
    register_get_proforma_pge_tool(mcp)
    register_get_certificado_cumplimiento_patronal_tool(mcp)

    register_search_contratos_tool(mcp)
    register_get_contrato_info_tool(mcp)
    register_get_resumen_compras_tool(mcp)

    register_search_indicadores_bce_tool(mcp)
    register_get_indicador_bce_tool(mcp)
    register_get_salario_basico_tool(mcp)
    register_get_precios_combustibles_tool(mcp)
    register_search_bce_iem_tool(mcp)
    register_get_bce_iem_table_tool(mcp)
    register_bce_paginas_tools(mcp)
    register_search_bce_calendario_tool(mcp)
    register_get_bce_indicador_diario_tool(mcp)
    register_get_cenace_tablero_tool(mcp)
    register_get_cenace_boletin_tool(mcp)
    register_get_arconel_reporte_tool(mcp)
    register_cortes_tools(mcp)
    register_archivo_secciones_tools(mcp)
    register_geoportal_tools(mcp)
    register_search_archivos_tool(mcp)
    register_get_observatorio_habitat_tool(mcp)
    register_search_votaciones_asamblea_tool(mcp)
    register_proyectos_ley_tools(mcp)
    register_list_asambleistas_tool(mcp)
    register_search_proyectos_concejo_tool(mcp)
    register_get_banderas_rojas_tool(mcp)
    register_search_funcionarios_patrimonio_tool(mcp)
    register_get_observatorio_judicial_tool(mcp)

    if not hide_geoblocked():
        register_search_companias_tool(mcp)
        register_get_compania_info_tool(mcp)
        register_search_ranking_tool(mcp)
        register_get_financials_tool(mcp)
        register_search_auditores_tool(mcp)
        register_get_auditor_info_tool(mcp)

    register_search_cepalstat_indicadores_tool(mcp)
    register_get_cepalstat_indicador_tool(mcp)
    register_serie_internacional_tools(mcp)
    register_get_clima_nasa_power_tool(mcp)
    register_get_tiempo_inamhi_tool(mcp)
    register_check_answer_tool(mcp)

    _remove_hidden_tools(mcp)

    # After the removal, so a tool hidden on purpose is not brought back.
    forwarded = routing.install_forwarders(mcp)
    if forwarded:
        logger.info(
            "Routing as %s: %d tools run on a peer (%s)",
            routing.get_origin(),
            len(forwarded),
            ", ".join(sorted(routing.get_peers())),
        )


def register_maintenance_tools(mcp: MCPServer) -> None:
    """
    Register operator-only tools with the provided MCPServer instance.

    Kept separate from register_tools() (docs/MCP_ARCHITECTURE.md's public/
    maintenance profile split) because both write local artifacts (BCE
    catalog snapshots, comparison reports) rather than answering a read-only
    lookup — an end user searching for a dataset shouldn't see them.
    """
    register_audit_bce_catalog_tool(mcp)
    register_compare_bce_sources_tool(mcp)
