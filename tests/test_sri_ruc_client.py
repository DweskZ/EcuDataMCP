import contextlib
import logging

import httpx
import pytest
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from helpers.sources import sri_ruc_client
from tools.get_sri_ruc_info import register_get_sri_ruc_info_tool
from tools.search_sri_ruc import register_search_sri_ruc_tool

_INFO_HTML = """
<html><body>
<table>
<tr><th>Fecha :</th><td>31-08-2026</td></tr>
<tr><th>Razón Social:</th><td>PERSONA DE PRUEBA</td></tr>
<tr><th>RUC:</th><td>1700000000001</td></tr>
<tr><th>Nombre Comercial:</th><td></td></tr>
<tr><th>Estado del Contribuyente en el RUC</th><td>Activo</td></tr>
<tr><th>Tipo de Contribuyente</th><td>Persona Natural</td></tr>
<tr><th>Obligado a llevar Contabilidad</th><td>NO</td></tr>
<tr><th>Actividad Económica Principal</th><td>ACTIVIDADES DE SERVICIOS DIVERSOS.</td></tr>
<tr><th>Fecha de inicio de actividades</th><td>21-09-2020</td></tr>
<tr><th>Fecha actualización</th><td>15-09-2023</td></tr>
<tr><th>Categoria Mi PYMES</th><td>No declarado</td></tr>
</table>
</body></html>
"""

_ESTABLISHMENTS_HTML = """
<html><body>
<table>
<tr><th>No. de Establecimiento</th><th>Nombre Comercial</th>
<th>Ubicación del Establecimiento</th><th>Estado del Establecimiento</th></tr>
<tr><td>001</td><td>NEGOCIO DE PRUEBA</td>
<td>PICHINCHA / QUITO / CALLE DE PRUEBA</td><td>Abierto</td></tr>
</table>
</body></html>
"""


@pytest.mark.asyncio
async def test_get_ruc_info_parses_registry_and_establishments(httpx_mock):
    httpx_mock.add_response(
        url=f"{sri_ruc_client.SRI_RUC_INFO_URL}?ruc=1700000000001",
        html=_INFO_HTML,
    )
    httpx_mock.add_response(
        url=f"{sri_ruc_client.SRI_RUC_ESTABLECIMIENTOS_URL}?ruc=1700000000001",
        html=_ESTABLISHMENTS_HTML,
    )

    result = await sri_ruc_client.get_ruc_info("1700000000001")

    assert result["razon_social"] == "PERSONA DE PRUEBA"
    assert result["estado"] == "Activo"
    assert result["incluye_declaraciones_individuales"] is False
    assert result["establecimientos"] == [
        {
            "numero": "001",
            "nombre_comercial": "NEGOCIO DE PRUEBA",
            "ubicacion": "PICHINCHA / QUITO / CALLE DE PRUEBA",
            "estado": "Abierto",
        }
    ]


@pytest.mark.asyncio
async def test_get_ruc_info_can_skip_establishments(httpx_mock):
    httpx_mock.add_response(
        url=f"{sri_ruc_client.SRI_RUC_INFO_URL}?ruc=1700000000001",
        html=_INFO_HTML,
    )

    result = await sri_ruc_client.get_ruc_info("1700000000001", include_establecimientos=False)

    assert "establecimientos" not in result
    assert len(httpx_mock.get_requests()) == 1


@pytest.mark.asyncio
async def test_get_ruc_info_keeps_record_when_establishments_page_fails(httpx_mock):
    httpx_mock.add_response(
        url=f"{sri_ruc_client.SRI_RUC_INFO_URL}?ruc=1700000000001",
        html=_INFO_HTML,
    )
    httpx_mock.add_response(
        url=f"{sri_ruc_client.SRI_RUC_ESTABLECIMIENTOS_URL}?ruc=1700000000001",
        status_code=500,
    )

    result = await sri_ruc_client.get_ruc_info("1700000000001")

    assert result["razon_social"] == "PERSONA DE PRUEBA"
    assert "establecimientos" not in result
    assert "HTTPStatusError" in result["establecimientos_no_disponibles"]
    assert result["url_establecimientos"] == sri_ruc_client.SRI_RUC_ESTABLECIMIENTOS_URL


@pytest.mark.asyncio
async def test_get_ruc_info_still_raises_on_a_client_error_from_establishments(
    httpx_mock,
):
    # A 4xx means this client builds the request wrongly, not that the SRI is down.
    httpx_mock.add_response(
        url=f"{sri_ruc_client.SRI_RUC_INFO_URL}?ruc=1700000000001",
        html=_INFO_HTML,
    )
    httpx_mock.add_response(
        url=f"{sri_ruc_client.SRI_RUC_ESTABLECIMIENTOS_URL}?ruc=1700000000001",
        status_code=404,
    )

    with pytest.raises(httpx.HTTPStatusError, match=r"'404 Not Found' for url '[^?]+jspa'"):
        await sri_ruc_client.get_ruc_info("1700000000001")


@pytest.mark.asyncio
async def test_get_ruc_info_returns_none_when_registry_has_no_taxpayer(httpx_mock):
    httpx_mock.add_response(
        url=f"{sri_ruc_client.SRI_RUC_INFO_URL}?ruc=1700000000001",
        html="<html><body>No se encontró información</body></html>",
    )

    assert await sri_ruc_client.get_ruc_info("1700000000001") is None


@pytest.mark.asyncio
async def test_get_ruc_info_rejects_non_13_digit_ruc():
    with pytest.raises(ValueError, match="13 dígitos"):
        await sri_ruc_client.get_ruc_info("123")


_RAZON_SOCIAL_CONTRIBUYENTES = [
    {
        "numeroRuc": "1790016919001",
        "razonSocial": "CORPORACION FAVORITA C.A.",
        "estadoContribuyenteRuc": "ACTIVO",
        "actividadEconomicaPrincipal": "VENTA AL POR MAYOR DE OTROS PRODUCTOS DIVERSOS.",
        "tipoContribuyente": "SOCIEDAD",
        "regimen": "GENERAL",
        "categoria": None,
        "obligadoLlevarContabilidad": "SI",
        "agenteRetencion": "SI",
        "contribuyenteEspecial": "SI",
        "informacionFechasContribuyente": {
            "fechaInicioActividades": "1957-11-30 00:00:00.0",
            "fechaCese": "",
            "fechaReinicioActividades": "",
            "fechaActualizacion": "2026-08-18 08:20:03.0",
        },
        "representantesLegales": [
            {"identificacion": "1700000001", "nombre": "REPRESENTANTE DE PRUEBA UNO"}
        ],
        "motivoCancelacionSuspension": None,
        "contribuyenteFantasma": "NO",
        "transaccionesInexistente": "NO",
    },
    {
        "numeroRuc": "0791842165001",
        "razonSocial": "CORPORACION FAVORITA REMATES QUITO S.A.S.",
        "estadoContribuyenteRuc": "ACTIVO",
        "actividadEconomicaPrincipal": "VENTA AL POR MAYOR DE ARTICULOS DE FERRETERIA.",
        "tipoContribuyente": "SOCIEDAD",
        "regimen": "GENERAL",
        "categoria": None,
        "obligadoLlevarContabilidad": "SI",
        "agenteRetencion": "NO",
        "contribuyenteEspecial": "NO",
        "informacionFechasContribuyente": {
            "fechaInicioActividades": "2023-03-09 00:00:00.0",
            "fechaCese": "",
            "fechaReinicioActividades": "",
            "fechaActualizacion": "",
        },
        "representantesLegales": [
            {"identificacion": "0700000002", "nombre": "REPRESENTANTE DE PRUEBA DOS"}
        ],
        "motivoCancelacionSuspension": None,
        "contribuyenteFantasma": "NO",
        "transaccionesInexistente": "NO",
    },
]


def _mock_razon_social_search(httpx_mock, texto: str, rucs: list[str], contribuyentes: list[dict]):
    base = sri_ruc_client.SRI_CATASTRO_BASE
    httpx_mock.add_response(
        url=f"{base}/cantidadObtenidaPorRazonSocial?razonSocial={texto}",
        json=len(rucs),
    )
    httpx_mock.add_response(
        url=f"{base}/numerosRucPorRazonSocialToken?razonSocial={texto}",
        json=rucs,
    )
    ruc_qs = "&".join(f"ruc={r}" for r in rucs)
    httpx_mock.add_response(
        url=f"{base}/obtenerPorNumerosRuc?{ruc_qs}",
        json=contribuyentes,
    )


@pytest.mark.asyncio
async def test_search_by_razon_social_returns_mapped_results(httpx_mock):
    _mock_razon_social_search(
        httpx_mock,
        "CORPORACION%20FAVORITA",
        ["1790016919001", "0791842165001"],
        _RAZON_SOCIAL_CONTRIBUYENTES,
    )

    result = await sri_ruc_client.search_by_razon_social("CORPORACION FAVORITA")

    assert result["total_reportado"] == 2
    assert result["nota"] is None
    assert len(result["resultados"]) == 2
    first = result["resultados"][0]
    assert first["ruc"] == "1790016919001"
    assert first["razon_social"] == "CORPORACION FAVORITA C.A."
    assert first["regimen"] == "GENERAL"
    assert first["fecha_inicio_actividades"] == "1957-11-30"
    assert first["representantes_legales"] == [
        {"identificacion": "1700000001", "nombre": "REPRESENTANTE DE PRUEBA UNO"}
    ]


@pytest.mark.asyncio
async def test_search_by_razon_social_rejects_short_text():
    with pytest.raises(ValueError, match="al menos 4 caracteres"):
        await sri_ruc_client.search_by_razon_social("ab")


@pytest.mark.asyncio
async def test_search_by_razon_social_notes_the_100_cap(httpx_mock):
    rucs = [f"179000000{i:04d}001" for i in range(100)]
    # cantidadObtenidaPorRazonSocial reports the server's own 100-cap even
    # though we only fetch full detail for max_resultados of them.
    httpx_mock.add_response(
        url=f"{sri_ruc_client.SRI_CATASTRO_BASE}/cantidadObtenidaPorRazonSocial?razonSocial=BANCO",
        json=100,
    )
    httpx_mock.add_response(
        url=f"{sri_ruc_client.SRI_CATASTRO_BASE}/numerosRucPorRazonSocialToken?razonSocial=BANCO",
        json=rucs,
    )
    ruc_qs = "&".join(f"ruc={r}" for r in rucs[:3])
    httpx_mock.add_response(
        url=f"{sri_ruc_client.SRI_CATASTRO_BASE}/obtenerPorNumerosRuc?{ruc_qs}",
        json=_RAZON_SOCIAL_CONTRIBUYENTES[:1] * 3,
    )

    result = await sri_ruc_client.search_by_razon_social("BANCO", max_resultados=3)

    assert result["total_reportado"] == 100
    assert len(result["resultados"]) == 3
    assert "100 coincidencias" in result["nota"]


@pytest.mark.asyncio
async def test_search_by_razon_social_handles_204_empty_body_on_zero_matches(httpx_mock):
    # Confirmed live: numerosRucPorRazonSocialToken returns 204 with an
    # empty body (not "[]") when razonSocial has zero matches -- this used
    # to raise json.JSONDecodeError("Expecting value: line 1 column 1").
    base = sri_ruc_client.SRI_CATASTRO_BASE
    httpx_mock.add_response(
        url=f"{base}/cantidadObtenidaPorRazonSocial?razonSocial=ACQUADOR",
        text="0",
    )
    httpx_mock.add_response(
        url=f"{base}/numerosRucPorRazonSocialToken?razonSocial=ACQUADOR",
        status_code=204,
        content=b"",
    )

    result = await sri_ruc_client.search_by_razon_social("ACQUADOR")

    assert result["total_reportado"] == 0
    assert result["resultados"] == []


@pytest.mark.asyncio
async def test_search_by_razon_social_handles_empty_count_body(httpx_mock):
    # An empty body on the count endpoint must become 0, not [] -- `[] >= 100`
    # raises TypeError.
    base = sri_ruc_client.SRI_CATASTRO_BASE
    httpx_mock.add_response(
        url=f"{base}/cantidadObtenidaPorRazonSocial?razonSocial=ACQUADOR",
        status_code=204,
        content=b"",
    )
    httpx_mock.add_response(
        url=f"{base}/numerosRucPorRazonSocialToken?razonSocial=ACQUADOR",
        status_code=204,
        content=b"",
    )

    result = await sri_ruc_client.search_by_razon_social("ACQUADOR")

    assert result["total_reportado"] == 0
    assert result["resultados"] == []
    assert result["nota"] is None


@pytest.mark.asyncio
async def test_search_tool_text_shows_the_sri_warning_flags(httpx_mock):
    flagged = {**_RAZON_SOCIAL_CONTRIBUYENTES[1], "contribuyenteFantasma": "SI"}
    _mock_razon_social_search(
        httpx_mock,
        "CORPORACION%20FAVORITA",
        ["1790016919001", "0791842165001"],
        [_RAZON_SOCIAL_CONTRIBUYENTES[0], flagged],
    )
    mcp = MCPServer("test")
    register_search_sri_ruc_tool(mcp)

    result = await mcp.call_tool("search_sri_ruc", {"razon_social": "CORPORACION FAVORITA"})

    lines = result.content[0].text.splitlines()
    assert any("0791842165001" in x and "fantasma: SI" in x for x in lines)
    assert any("1790016919001" in x and "transacciones inexistentes: NO" in x for x in lines)


_MAINTENANCE = "<html><body><p>Sitio en mantenimiento. La página no existe.</p></body></html>"


@pytest.mark.asyncio
async def test_an_unrecognised_registry_page_is_not_reported_as_no_taxpayer(httpx_mock):
    httpx_mock.add_response(html=_MAINTENANCE)

    with pytest.raises(ValueError, match="no indica si el RUC existe"):
        await sri_ruc_client.get_ruc_info("1700000000001")


@pytest.mark.asyncio
async def test_the_empty_form_of_the_record_means_no_taxpayer(httpx_mock):
    httpx_mock.add_response(html=_INFO_HTML.replace("PERSONA DE PRUEBA", ""))

    assert await sri_ruc_client.get_ruc_info("1700000000001") is None


@pytest.mark.asyncio
async def test_an_unrecognised_establishments_page_is_not_reported_as_none(httpx_mock):
    httpx_mock.add_response(html=_INFO_HTML)
    httpx_mock.add_response(html=_MAINTENANCE)

    result = await sri_ruc_client.get_ruc_info("1700000000001")

    assert "establecimientos" not in result
    assert "no se reconoce" in result["establecimientos_no_disponibles"]


def _logged(caplog) -> str:
    # With tracebacks, as the server's handler writes them.
    formatter = logging.Formatter()
    return "\n".join(formatter.format(r) for r in caplog.records)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "responses",
    [
        [{"html": _INFO_HTML}, {"status_code": 500}],  # establishments page down
        [{"status_code": 503}],  # registry page down
        [{"html": "No se encontró información"}],  # no such taxpayer
    ],
)
async def test_the_ruc_never_reaches_the_log(httpx_mock, caplog, responses):
    for response in responses:
        httpx_mock.add_response(**response)
    mcp = MCPServer("test")
    register_get_sri_ruc_info_tool(mcp)

    with caplog.at_level(logging.INFO, logger="ecuador_mcp"), contextlib.suppress(ToolError):
        await mcp.call_tool("get_sri_ruc_info", {"ruc": "1700000000001"})

    assert _logged(caplog)
    assert "1700000000001" not in _logged(caplog)


@pytest.mark.asyncio
async def test_a_searched_name_never_reaches_the_log(httpx_mock, caplog):
    httpx_mock.add_response(status_code=500)
    mcp = MCPServer("test")
    register_search_sri_ruc_tool(mcp)

    with caplog.at_level(logging.INFO, logger="ecuador_mcp"), pytest.raises(ToolError):
        await mcp.call_tool("search_sri_ruc", {"razon_social": "NOMBREINVENTADO"})

    assert "NOMBREINVENTADO" not in _logged(caplog)
