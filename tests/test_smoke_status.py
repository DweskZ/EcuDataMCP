import pytest

from helpers.smoke_status import (
    GEOBLOCKED_SOURCES,
    assess_response,
    degraded_source,
    is_transient_network_error,
)


def test_classifies_ckan_regional_block_as_degraded():
    text = (
        '{"error": "El portal de Datos Abiertos (datosabiertos.gob.ec) rechazó la conexión (403)."}'
    )

    assessment = assess_response(text, ['"results"'])

    assert assessment.status == "degraded"
    assert assessment.source == "datos_abiertos_ckan"


def test_classifies_supercias_directory_cold_start_as_degraded():
    text = (
        "Error al consultar el directorio de Supercías: El directorio de "
        "Supercías (~37 MB) se está descargando en segundo plano. Reintenta."
    )

    assert degraded_source(text) == "supercias_directory_cold_start"


def test_classifies_cenace_certificate_problem_as_degraded():
    text = (
        "Error executing tool get_cenace_tablero: "
        "https://www.cenace.gob.ec: [SSL: CERTIFICATE_VERIFY_FAILED]"
    )

    assert degraded_source(text) == "cenace_tls"
    assert assess_response(text, ["PRODUCCIÓN"]).status == "degraded"


def test_classifies_sercop_regional_block_as_degraded():
    text = (
        '{"error": "No se pudo conectar al portal de Datos Abiertos de '
        "Compras Públicas (compraspublicas.gob.ec). Esto suele pasar "
        'cuando el servidor se conecta desde fuera de Latinoamérica."}'
    )

    assessment = assess_response(text, ["ocid", "results", "rate_limited", "error"])

    assert assessment.status == "degraded"
    assert assessment.source == "sercop_compras_publicas"


def test_classifies_iess_certificate_timeout_as_degraded():
    text = (
        "Error executing tool get_certificado_cumplimiento_patronal: Error al "
        "consultar el certificado de cumplimiento patronal del IESS: "
        "ReadTimeout (la fuente no respondió a tiempo; reintenta en unos minutos)"
    )

    assessment = assess_response(text, [], is_error=True)

    assert assessment.status == "degraded"
    assert assessment.source == "iess_certificado_timeout"


def test_keeps_unknown_errors_as_failures():
    assessment = assess_response("Error: unexpected source response", [])

    assert assessment.status == "failed"


def test_classifies_known_host_upstream_5xx_as_degraded():
    # Confirmed live 2026-09-18: anda.inec.gob.ec 503'd on the scheduled
    # run. The host is already named by a known-degradation entry, so its
    # 5xx is that flaky source failing, not a regression here.
    text = (
        "Error al buscar en ANDA: Server error '503 Service Unavailable' "
        "for url 'https://anda.inec.gob.ec/anda5/index.php/api/catalog"
        "?ps=50&sk=empleo'"
    )

    assessment = assess_response(text, [], is_error=True)

    assert assessment.status == "degraded"
    assert assessment.source == "upstream_5xx:anda.inec.gob.ec"


def test_upstream_5xx_regex_ignores_client_errors():
    # A 4xx is not automatically a live-source outage -- it can reflect a
    # real bug in this repo's request (bad params, a changed endpoint), so
    # only 5xx gets the generic pass.
    text = "Client error '404 Not Found' for url 'https://example.gob.ec/x'"

    assert degraded_source(text) is None


def test_classifies_anda_inec_regional_block_as_degraded():
    # Confirmed live 2026-09-18: anda.inec.gob.ec 403'd from a second
    # network right after its first 503 -- a consistent geo/bot block, the
    # same INEC-property pattern as censoecuador.gob.ec, not a one-off.
    text = (
        "Error al buscar en ANDA: Client error '403 Forbidden' for url "
        "'https://anda.inec.gob.ec/anda5/index.php/api/catalog"
        "?ps=50&sk=empleo'"
    )

    assessment = assess_response(text, [], is_error=True)

    assert assessment.status == "degraded"
    assert assessment.source == "anda_inec_geoblock"


def test_classifies_gobec_empty_body_as_degraded():
    # Confirmed live 2026-09-19: gob.ec answered a blocked request with
    # HTTP 200 and an empty body rather than a 4xx, so resp.json() raised a
    # bare JSONDecodeError instead of raise_for_status() firing.
    text = (
        "Error al listar instituciones: El portal gob.ec devolvió una "
        "respuesta vacía o no válida. Esto suele pasar cuando el servidor "
        "se conecta desde fuera de Latinoamérica."
    )

    assessment = assess_response(text, [], is_error=True)

    assert assessment.status == "degraded"
    assert assessment.source == "gobec_geoblock"


def test_classifies_censo_ecuador_expired_certificate_as_degraded():
    # Confirmed live 2026-09-19: www.censoecuador.gob.ec's TLS cert expired
    # 2026-09-18 -- a genuine upstream outage, distinct from the missing-
    # intermediate case helpers/tls.py already retries around.
    text = (
        "Error al buscar recursos del Censo Ecuador: "
        "[SSL: CERTIFICATE_VERIFY_FAILED] certificate verify failed: "
        "certificate has expired (_ssl.c:1000)"
    )

    assessment = assess_response(text, [], is_error=True)

    assert assessment.status == "degraded"
    assert assessment.source == "censo_ecuador_tls_expired"


def test_accepts_matching_normal_response():
    assert assess_response('{"results": []}', ['"results"']).status == "ok"


def test_is_error_flag_degrades_plain_text_tool_error():
    # ToolError messages post-render_structured don't all start with
    # "Error:" (e.g. "Error al buscar datasets: ..."), so a known-degraded
    # source must still classify as degraded via the MCP isError flag alone,
    # not by guessing from the message's literal prefix.
    text = (
        "Error al buscar datasets: El portal de Datos Abiertos "
        "(datosabiertos.gob.ec) rechazó la conexión (403)."
    )

    assessment = assess_response(text, [], is_error=True)

    assert assessment.status == "degraded"
    assert assessment.source == "datos_abiertos_ckan"


def test_is_error_flag_fails_unknown_plain_text_tool_error():
    assessment = assess_response("Error al listar recursos: algo se rompió", [], is_error=True)

    assert assessment.status == "failed"


def test_upstream_5xx_from_unknown_host_stays_a_failure():
    # A 500 from a host no known-degradation entry names can be a changed
    # endpoint or a request this repo builds wrongly; it must not be masked.
    text = (
        "Error al consultar: Server error '500 Internal Server Error' "
        "for url 'https://api.otra-fuente.gob.ec/v1/datos'"
    )

    assert degraded_source(text) is None
    assert assess_response(text, [], is_error=True).status == "failed"


def test_upstream_5xx_matches_subdomains_of_known_hosts():
    text = (
        "Server error '502 Bad Gateway' for url "
        "'https://www.datosabiertos.gob.ec/api/3/action/package_search'"
    )

    assert degraded_source(text) == "upstream_5xx:www.datosabiertos.gob.ec"


def test_classifies_supercias_financials_cold_start_as_degraded():
    text = (
        "Error: La base de datos financiera de Supercías no existe todavía "
        "(descarga ~356 MB, 15-20 minutos la primera vez). Se está "
        "construyendo automáticamente en segundo plano -- vuelve a intentar "
        "en unos minutos."
    )

    assert degraded_source(text) == "supercias_financials_cold_start"


def test_supercias_schema_mismatch_is_not_a_cold_start():
    # Same "segundo plano" suffix, but a DB built with an old schema version
    # is a regression signal (the build didn't refresh it), not a first run.
    text = (
        "Error: La base de datos financiera de Supercías fue construida con "
        "una versión anterior del esquema (1, se requiere 2). Se está "
        "construyendo automáticamente en segundo plano -- vuelve a intentar "
        "en unos minutos."
    )

    assert degraded_source(text) is None
    assert assess_response(text, [], is_error=True).status == "failed"


def test_classifies_epmmop_connect_failure_as_geoblocked():
    text = (
        "Error executing tool search_archivos: Error al buscar archivos de epmmop: "
        "No se pudo conectar a epmmop.quito.gob.ec (ConnectTimeout). Configura ECUADOR_MCP_GEO_PROXY."
    )

    assessment = assess_response(text, [], is_error=True)

    assert assessment.status == "degraded"
    assert assessment.source == "epmmop_geoblock"


def test_classifies_minedec_connect_failure_as_geoblocked():
    text = (
        "Error executing tool search_archivos: Error al buscar archivos de minedec_bases: "
        "No se pudo conectar a educacion.gob.ec (ConnectTimeout). Configura ECUADOR_MCP_GEO_PROXY."
    )

    assessment = assess_response(text, [], is_error=True)

    assert assessment.status == "degraded"
    assert assessment.source == "minedec_geoblock"


def test_classifies_iess_certificate_connect_timeout_as_degraded():
    text = (
        "Error executing tool get_certificado_cumplimiento_patronal: Error al "
        "consultar el certificado de cumplimiento patronal del IESS: "
        "ConnectTimeout (la fuente no respondió a tiempo; reintenta en unos minutos)"
    )

    assessment = assess_response(text, [], is_error=True)

    assert assessment.source == "iess_certificado_timeout"


def test_classifies_emelnorte_bot_block_as_degraded():
    text = (
        "Error executing tool search_cortes: Error al consultar el archivo de "
        "cortes de emelnorte: El sitio de emelnorte devolvió una respuesta "
        "vacía o no válida en lugar de la lista de avisos"
    )

    assessment = assess_response(text, [], is_error=True)

    assert assessment.status == "degraded"
    assert assessment.source == "emelnorte_bot_block"


def test_classifies_sgr_arcgis_site_not_initialized_as_degraded():
    text = (
        "Error executing tool list_sat_tsunami: Error al listar estaciones SAT: "
        "SGR (ArcGIS) devolvió un error: {'code': 500, "
        "'message': '9017$SITE_NOT_INITIALIZED', 'details': []}"
    )

    assessment = assess_response(text, [], is_error=True)

    assert assessment.status == "degraded"
    assert assessment.source == "sgr_arcgis_down"


def test_sgr_connect_error_stays_a_failure():
    text = (
        "Error executing tool search_eventos_riesgo: Error al consultar eventos SGR: ConnectError"
    )

    assert degraded_source(text) is None
    assert assess_response(text, [], is_error=True).status == "failed"


def test_classifies_wdi_read_timeout_as_degraded():
    text = (
        "Error executing tool get_serie_internacional: Error al consultar wdi: "
        "ReadTimeout (la fuente no respondió a tiempo; reintenta en unos minutos)"
    )

    assessment = assess_response(text, [], is_error=True)

    assert assessment.status == "degraded"
    assert assessment.source == "wdi_data_timeout"


@pytest.mark.parametrize(
    ("text", "source"),
    [
        (
            "Error al consultar el catálogo de capas de inamhi: ReadTimeout",
            "inamhi_geoserver_unreachable",
        ),
        (
            "Error al consultar los precios de combustibles: ConnectTimeout",
            "petroecuador_connect_timeout",
        ),
    ],
)
def test_classifies_the_december_2026_timeouts_as_degraded(text, source):
    text += " (la fuente no respondió a tiempo; reintenta en unos minutos)"

    assessment = assess_response(text, [], is_error=True)

    assert (assessment.status, assessment.source) == ("degraded", source)
    assert source not in GEOBLOCKED_SOURCES


@pytest.mark.parametrize(
    "text",
    [
        "Error al consultar el catálogo de capas de mag: ReadTimeout",
        "Error al consultar los precios de combustibles: ReadTimeout",
        "Error: La página de precios de combustibles no trae la tabla",
    ],
)
def test_other_errors_next_to_the_december_2026_timeouts_still_fail(text):
    assert assess_response(text, [], is_error=True).status == "failed"


def test_other_source_read_timeout_is_not_classified_as_wdi():
    text = (
        "Error executing tool query_sut_indicador: Error al consultar el "
        "indicador en Power BI: ReadTimeout (reintenta en unos minutos)"
    )

    assert degraded_source(text) is None


@pytest.mark.parametrize("error", ["ConnectError", "ReadError"])
def test_classifies_intermittent_sri_datasets_network_errors_as_degraded(error):
    # Seen from the runner (ConnectError, 2026-11-18) and the Oracle VM
    # (ReadError, 2026-11-20 and 11-21); the same call loaded 130 files later.
    text = (
        f"Error executing tool search_archivos: Error al buscar archivos de sri_datasets: {error}"
    )

    assessment = assess_response(text, [], is_error=True)

    assert assessment.status == "degraded"
    assert assessment.source == "sri_datasets_intermittent"


def test_sri_datasets_that_loads_but_fails_to_parse_stays_a_failure():
    text = (
        "Error executing tool search_archivos: "
        "Error al buscar archivos de sri_datasets: no se encontraron enlaces"
    )

    assert degraded_source(text) is None
    assert assess_response(text, [], is_error=True).status == "failed"


def test_another_sources_connect_error_is_not_classified_as_sri_datasets():
    text = (
        "Error executing tool search_archivos: "
        "Error al buscar archivos de censo_ecuador: ConnectError"
    )

    assert degraded_source(text) is None


def test_classifies_elecgalapagos_503_as_degraded():
    text = (
        "Error executing tool search_cortes: Error al consultar el archivo de "
        "cortes de elecgalapagos: Server error '503 Service Unavailable' for url "
        "'https://www.elecgalapagos.com.ec/wp-json/wp/v2/posts?categories=77'"
    )

    assert assess_response(text, [], is_error=True).status == "degraded"


def test_igm_connect_timeouts_stay_failures():
    assert (
        degraded_source(
            "Error al consultar el catálogo de capas de igm: ConnectTimeout (la fuente "
            "no respondió a tiempo; reintenta en unos minutos)"
        )
        is None
    )


# -- transient network errors -----------------------------------------
# smoke_e2e retries a call only when the error is one of these blips.

CENTROSUR_TIMEOUT = (
    "Error al consultar el archivo de cortes de centrosur: ConnectTimeout "
    "(la fuente no respondió a tiempo; reintenta en unos minutos)"
)


@pytest.mark.parametrize(
    "text",
    [
        CENTROSUR_TIMEOUT,
        "Error al buscar indicadores en CEPALSTAT: ReadTimeout",
        "Error al buscar archivos de sri_datasets: ConnectError",
        "Error al consultar wdi: RemoteProtocolError: server disconnected",
        "Server error '503 Service Unavailable' for url 'https://arconel.example/x'",
        "Server error '504 Gateway Timeout' for url 'https://arconel.example/x'",
    ],
)
def test_a_timeout_a_dropped_connection_or_a_gateway_error_is_transient(text):
    assert is_transient_network_error(text)


@pytest.mark.parametrize(
    "text",
    [
        "Error: no hay datos para ese RUC",
        "Server error '500 Internal Server Error' for url 'https://sri.example/x'",
        "Client error '404 Not Found' for url 'https://sri.example/x'",
        "SGR (ArcGIS) devolvió un error: {'code': 500, 'message': '9017$SITE_NOT_INITIALIZED'}",
    ],
)
def test_a_missing_page_or_a_server_bug_is_not_transient(text):
    assert not is_transient_network_error(text)


# Supercías and infoMIES hosts drop datacenter connections; the classifier
# had no entry for the resulting ConnectTimeout wording (smoke run 2026-10-17).


@pytest.mark.parametrize(
    "text",
    [
        (
            "Error al consultar el directorio de Supercías: No se pudo conectar a "
            "mercadodevalores.supercias.gob.ec (ConnectTimeout). Si el servidor corre "
            "fuera de Ecuador (por ejemplo en Render), el sitio suele descartar esas conexiones."
        ),
        (
            "La base de datos financiera de Supercías no existe todavía (descarga ~356 MB, "
            "15-20 minutos la primera vez). El último intento de construcción falló "
            "(2026-10-17T12:57:49+00:00): RuntimeError: No se pudo conectar a "
            "appscvsmovil.supercias.gob.ec (ConnectTimeout). Se reintentará automáticamente más tarde."
        ),
    ],
)
def test_supercias_connect_timeout_is_a_known_geoblock(text):
    assert degraded_source(text) == "supercias_geoblock"
    assert "supercias_geoblock" in GEOBLOCKED_SOURCES
    assert assess_response(text, [], is_error=True).status == "degraded"


def test_infomies_connect_timeout_is_a_known_geoblock():
    text = (
        "Error al consultar infoMIES: No se pudo conectar a "
        "info.desarrollohumano.gob.ec (ConnectTimeout). Si el servidor corre fuera "
        "de Ecuador (por ejemplo en Render), el sitio suele descartar esas conexiones."
    )
    assert degraded_source(text) == "infomies_geoblock"
    assert "infomies_geoblock" in GEOBLOCKED_SOURCES
    assert assess_response(text, [], is_error=True).status == "degraded"


@pytest.mark.parametrize("section", ["indicadores_solidez", "boletines_financieros"])
def test_superbancos_connect_timeout_is_degraded_not_skipped(section):
    text = (
        "Error executing tool get_archivo_seccion: Error al obtener la sección "
        f"{section} de superbancos: ConnectTimeout "
        "(la fuente no respondió a tiempo; reintenta en unos minutos)"
    )
    assessment = assess_response(text, ["Año 20"], is_error=True)
    assert assessment.status == "degraded"
    assert assessment.source == "superbancos_connect_timeout"
    assert assessment.source not in GEOBLOCKED_SOURCES


@pytest.mark.parametrize(
    "text",
    [
        "Error al consultar el catálogo de capas de inamhi: All connection attempts failed",
        "Error al consultar la capa 'geonode:provincias' de inamhi: All connection attempts failed",
    ],
)
def test_inamhi_geoserver_connect_failure_is_degraded_not_skipped(text):
    assessment = assess_response(text, [], is_error=True)
    assert assessment.status == "degraded"
    assert assessment.source == "inamhi_geoserver_unreachable"
    assert assessment.source not in GEOBLOCKED_SOURCES
    assert is_transient_network_error(text)


@pytest.mark.parametrize(
    "text",
    [
        (
            "Error executing tool search_eventos_riesgo: Error al consultar eventos SGR: "
            "Client error '404 Not Found' for url "
            "'https://sgrportal.gestionderiesgos.gob.ec/server/rest/services/COE2/MapServer'"
        ),
        (
            "Error executing tool list_sat_tsunami: Error al listar estaciones SAT: "
            "Client error '404 Not Found' for url "
            "'https://sgrportal.gestionderiesgos.gob.ec/server/rest/services/SAT/MapServer/0'"
        ),
    ],
)
def test_sgr_arcgis_404_is_degraded_not_skipped(text):
    assessment = assess_response(text, [], is_error=True)
    assert assessment.status == "degraded"
    assert assessment.source == "sgr_arcgis_unavailable"
    assert assessment.source not in GEOBLOCKED_SOURCES


@pytest.mark.parametrize(
    "text",
    [
        (
            "Error executing tool search_eventos_riesgo: Error al consultar eventos SGR: "
            "ConnectTimeout (la fuente no respondió a tiempo; reintenta en unos minutos)"
        ),
        (
            "Error executing tool list_sat_tsunami: Error al listar estaciones SAT: "
            "ConnectTimeout (la fuente no respondió a tiempo; reintenta en unos minutos)"
        ),
    ],
)
def test_sgr_arcgis_connect_timeout_is_degraded(text):
    assessment = assess_response(text, [], is_error=True)
    assert assessment.status == "degraded"
    assert assessment.source == "sgr_arcgis_unavailable"


def test_other_sgr_errors_still_fail():
    # The SITREP page is the SGR's main site, not the ArcGIS server.
    text = (
        "Error executing tool search_eventos_riesgo: Error al consultar eventos SGR: "
        "KeyError: 'features'"
    )
    assert assess_response(text, [], is_error=True).status == "failed"
    sitrep = (
        "Error al consultar el archivo SITREP de SGR: ReadTimeout "
        "(la fuente no respondió a tiempo; reintenta en unos minutos)"
    )
    assert assess_response(sitrep, [], is_error=True).status == "failed"


@pytest.mark.parametrize(
    "text",
    [
        "Error al consultar el catálogo de capas de inamhi: mismatched tag",
        "Error al consultar el catálogo de capas de inamhi: 404 Not Found",
        "Error al consultar el catálogo de capas de mag: All connection attempts failed",
        "Error al obtener la sección indicadores_solidez de superbancos: invalid JSON",
        "Error al obtener la sección indicadores_solidez de superbancos: ReadTimeout",
        "Error al obtener la sección estudios de seps: ConnectTimeout",
        "Error al buscar informes IG-EPN: unable to get local issuer certificate",
    ],
)
def test_new_degradations_do_not_cover_other_errors(text):
    # The IG-EPN TLS fix must be verified live: do not treat a failed
    # verified retry as success or silently downgrade its certificate.
    assert assess_response(text, [], is_error=True).status == "failed"
