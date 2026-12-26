import pytest
from mcp.server.mcpserver import MCPServer

from helpers.sources import aviacion_client
from tools.get_aip_aerodromo import register_get_aip_aerodromo_tool

# Trimmed real shapes confirmed live on www.ais.aviacioncivil.gob.ec
# (2026-09-02), captured with curl (no auth, no session cookie resubmitted).

_METAR_SEQM_HTML = """
<html><body>
<div class="left">
    <div class="taf">
        <div class="taf_h1">
            METAR del 03-09-2026 a las 01:00 UTC
        </div>
        <div class="taf_h3 codificacion">
            SEQM 030100Z 30004KT 9999 FEW030 17/08 Q1026 NOSIG RMK A3032=      </div>
        <div class="taf_p">Viento:  direcci&oacute;n 300 grados, velocidad  4 nudos</div>
    </div>
    <div class="taf">
        <div class="taf_h1">
            METAR del 03-09-2026 a las 00:00 UTC
        </div>
        <div class="taf_h3 codificacion">
            SEQM 030000Z 07003KT 9999 SCT050 16/09 Q1025 NOSIG RMK A3029=      </div>
    </div>
</div>
</body></html>
"""

_METAR_NOT_FOUND_HTML = """
<html><body>
<div class="left">
    <div class="informacion">
        No existe registro de METAR para el  aer&oacute;dromo ZZZZ(ZZZZ)
    </div>
</div>
</body></html>
"""

_NOTAM_SEQM_HTML = """
<html><body>
<div class="notam-categorias">
    <a href="/notam?designador=SEQM"> NOTAMs (2)</a>
</div>
<table class="metar" summary="Descripci&oacute;n de Informe Notam para  aer&amp;oacute;dromo Mariscal Sucre Intl.(SEQM)">
    <caption>Descripci&oacute;n de Informe NOTAM para aer&oacute;dromo Mariscal Sucre Intl.(SEQM)</caption>
    <thead><tr><th id="notam">NOTAM</th><th id="indice">&Iacute;ndice</th><th id="valor">Valor</th></tr></thead>
    <tbody>
        <tr><td class="glosa"></td><td class="glosa"></td><td class="glosa"></td></tr>
        <tr class="notam_raw">
            <td rowspan="15" headers="notam" class="codificacion">
                C1333/26 NOTAMN<br />
Q)SEFG/QWULW/IV/BO/AW/000/004/0007S07829W001<br />
A)SEQM B)2608211400 C)2611192100 EST<br />
E)FLT UA SECT PARQUE BICENTENARIO<br />
F)GND G)400FT AGL          </td>
            <td></td>
            <td></td>
        </tr>
        <tr>
            <td scope="row" id="fecha155931" headers="indice">Fecha mensaje</td>
            <td headers="fecha155931 valor">2026-08-20 20:32:00</td>
        </tr>
        <tr>
            <td scope="row" id="tipo155931" headers="indice">Tipo</td>
            <td headers="tipo155931 valor">N</td>
        </tr>
        <tr>
            <td scope="row" id="identificador_de_lugar155931" headers="indice">FIR</td>
            <td headers="identificador_de_lugar155931 valor">SEFG</td>
        </tr>
        <tr>
            <td scope="row" id="codigo155931" headers="indice">C&oacute;digo</td>
            <td headers="codigo155931 valor">WU / Se realizar&aacute; </td>
        </tr>
        <tr>
            <td scope="row" id="comienzo_validez155931" headers="indice">Comienzo validez</td>
            <td headers="comienzo_validez155931 valor">21/08/26 14:00</td>
        </tr>
        <tr>
            <td scope="row" id="termino_validez155931" headers="indice">T&eacute;rmino validez</td>
            <td headers="termino_validez155931 valor">19/11/26 21:00</td>
        </tr>
        <tr><td class="glosa"></td><td class="glosa"></td><td class="glosa"></td></tr>
        <tr class="notam_raw">
            <td rowspan="14" headers="notam" class="codificacion">
                A1784/26 NOTAMR A1142/26<br />
Q)SEFG/QPDAU/I/NBO/A/000/999/0007S07821W005<br />
A)SEQM B)2607231649 C)2610221800 EST<br />
E)ID 1F - ARNOK 4, ANBAL 3 - RWY 36 NOT AVBL          </td>
            <td></td>
            <td></td>
        </tr>
        <tr>
            <td scope="row" id="fecha155552" headers="indice">Fecha mensaje</td>
            <td headers="fecha155552 valor">2026-07-23 17:16:00</td>
        </tr>
        <tr>
            <td scope="row" id="tipo155552" headers="indice">Tipo</td>
            <td headers="tipo155552 valor">R</td>
        </tr>
    </tbody>
</table>
</body></html>
"""

_NOTAM_EMPTY_HTML = """
<html><body>
<div class="notam-categorias">
    <a href="/notam?designador=ZZZZ"> NOTAMs (0)</a>
</div>
<table class="metar">
    <thead><tr><th id="notam">NOTAM</th><th id="indice">&Iacute;ndice</th><th id="valor">Valor</th></tr></thead>
    <tbody>
    </tbody>
</table>
</body></html>
"""

_SIGMET_ACTIVE_HTML = """
<html><body>
<h1>SIGMET</h1>
<table class="metar">
    <thead>
        <tr><th id="indice">&Iacute;ndice</th><th id="valor">Valor</th><th id="sigmet">SIGMET/Mapa</th></tr>
    </thead>
    <tbody>
        <tr><td class="glosa"></td><td class="glosa"></td><td class="glosa"></td></tr>
        <tr class="sigmet_raw">
            <td scope="row" id="fecha36790" headers="indice">Fecha mensaje</td>
            <td headers="fecha36790 valor">2026-09-02 19:58:00</td>
            <td rowspan="13" headers="sigmet" style="width:300px" class="codificacion">
                WVEQ31 SEQU 021958<br />
SEFG SIGMET 4 VALID 021958/030158 SEGU-<br />
SEFG GUAYAQUIL FIR VA ERUPTION MT REVENTADOR PSN S0004 W07739<br />
VA CLD OBS AT 1920Z WI N0004 W07745 - S0004 W07738 SFC/FL150 MOV NW 10KT=          </td>
        </tr>
        <tr>
            <td scope="row" id="tipo36790" headers="indice">Tipo</td>
            <td headers="tipo36790 valor">
                Ceniza Volc&aacute;nica en la FIR del Ecuador</td>
        </tr>
        <tr>
            <td scope="row" id="pais36790" headers="indice">Pa&iacute;s</td>
            <td headers="pais36790 valor">
                Ecuador</td>
        </tr>
        <tr>
            <td scope="row" id="start36790" headers="indice">Desde</td>
            <td headers="start36790 valor">2026-09-02 19:58:00</td>
        </tr>
        <tr>
            <td scope="row" id="end36790" headers="indice">Hasta</td>
            <td headers="end36790 valor">2026-09-03 01:58:00</td>
        </tr>
    </tbody>
</table>
</body></html>
"""

_SIGMET_EMPTY_HTML = """
<html><body>
<h1>SIGMET</h1>
<table class="metar">
    <thead>
        <tr><th id="indice">&Iacute;ndice</th><th id="valor">Valor</th><th id="sigmet">SIGMET/Mapa</th></tr>
    </thead>
    <tbody>
    </tbody>
</table>
</body></html>
"""


# Trimmed real shapes confirmed live on
# www.ais.aviacioncivil.gob.ec/ifis3 (2026-09-06), captured with curl
# (no auth needed).

_AIP_AD2_SEQM_HTML = """
<html><body>
<div class="node-content">
<h2>AD 2 SEQM - QUITO</h2>
<p>
<h1><span class="mw-headline" id="SEQM_AD_2.1">SEQM AD 2.1       INDICADOR DE LUGAR Y NOMBRE DEL AERÓDROMO</span></h1>
<div class="center">SEQM – QUITO / Mariscal Sucre Intl.</div>
<h1><span class="mw-headline" id="SEQM_AD_2.2">SEQM AD 2.2       DATOS GEOGRÁFICOS Y ADMINISTRATIVOS DEL AERÓDROMO</span></h1>
<div style="page-break-inside: avoid;">
<table border="1">
<tr>
<td align="center" width="75"><b><i>1</i></b></td>
<td><b><i>Coordenadas del ARP y emplazamiento en<br/>el AD</i></b></td>
<td>000727S 0782116W<br/>Centro de RWY 18/36
</td></tr>
<tr>
<td align="center"><b><i>3</i></b></td>
<td><b><i>Elevación / temperatura de referencia</i></b></td>
<td>2411 M / 25°C
</td></tr>
</table></div>
<h1><span class="mw-headline" id="SEQM_AD_2.3">SEQM AD 2.3       HORAS DE FUNCIONAMIENTO</span></h1>
<div style="page-break-inside: avoid;">
<table border="1">
<tr>
<td align="center" width="75"><b><i>1</i></b></td>
<td><b><i>Horas funcionamiento del AD</i></b></td>
<td>H24
</td></tr>
</table></div>
</p>
</div>
</body></html>
"""

_AIP_AD2_INDEX_HTML = """
<html><body>
<li id="node-list-317" nid="312" style="display:none;" >
    <a href="/ifis3/aip/AD%202%20SEGU%2028.4"
        style="padding-left:45px;" >
        AD 2 SEGU 28.4 RNAV SID 4 - RNAV BIVAN 1, USOGI 1 RWY 21
    </a>
</li>
<li id="node-list-318" nid="313" style="display:none;" >
    <a href="/ifis3/aip/AD%202%20SEQM"
        style="padding-left:45px;" >
        AD 2 SEQM - QUITO
    </a>
</li>
<li id="node-list-320" nid="315" style="display:none;" >
    <a href="/ifis3/aip/AD%202%20SECU"
        style="padding-left:45px;" >
        AD 2 SECU - CUENCA
    </a>
</li>
</body></html>
"""


@pytest.fixture(autouse=True)
def clear_cache():
    aviacion_client.clear_cache()
    yield
    aviacion_client.clear_cache()


# --- METAR -------------------------------------------------------------


@pytest.mark.asyncio
async def test_get_metar_parses_reports(httpx_mock):
    httpx_mock.add_response(
        url="https://www.ais.aviacioncivil.gob.ec/metar/SEQM", html=_METAR_SEQM_HTML
    )

    result = await aviacion_client.get_metar("SEQM")

    assert result["designador"] == "SEQM"
    assert result["total"] == 2
    first = result["reportes"][0]
    assert first["tipo"] == "METAR"
    assert first["fecha_utc"] == "2026-09-03 01:00:00"
    assert first["raw"] == "SEQM 030100Z 30004KT 9999 FEW030 17/08 Q1026 NOSIG RMK A3032="
    assert result["reportes"][1]["fecha_utc"] == "2026-09-03 00:00:00"


@pytest.mark.asyncio
async def test_get_metar_normalizes_lowercase_designador(httpx_mock):
    httpx_mock.add_response(
        url="https://www.ais.aviacioncivil.gob.ec/metar/SEQM", html=_METAR_SEQM_HTML
    )

    result = await aviacion_client.get_metar("seqm")

    assert result["designador"] == "SEQM"
    assert result["total"] == 2


@pytest.mark.asyncio
async def test_get_metar_unknown_designador_returns_empty_not_error(httpx_mock):
    httpx_mock.add_response(
        url="https://www.ais.aviacioncivil.gob.ec/metar/ZZZZ", html=_METAR_NOT_FOUND_HTML
    )

    result = await aviacion_client.get_metar("ZZZZ")

    assert result["total"] == 0
    assert result["reportes"] == []


@pytest.mark.asyncio
async def test_get_metar_rejects_blank_designador():
    with pytest.raises(ValueError):
        await aviacion_client.get_metar("   ")


@pytest.mark.asyncio
async def test_get_metar_is_cached_across_calls(httpx_mock):
    httpx_mock.add_response(
        url="https://www.ais.aviacioncivil.gob.ec/metar/SEQM", html=_METAR_SEQM_HTML
    )

    first = await aviacion_client.get_metar("SEQM")
    second = await aviacion_client.get_metar("SEQM")

    assert first == second
    # Only one real HTTP request should have been made for the second call
    # to succeed without a matching mock registered twice.
    assert len(httpx_mock.get_requests()) == 1


# --- NOTAM ---------------------------------------------------------------


@pytest.mark.asyncio
async def test_get_notam_parses_entries_and_metadata(httpx_mock):
    httpx_mock.add_response(
        url="https://www.ais.aviacioncivil.gob.ec/notam?designador=SEQM",
        html=_NOTAM_SEQM_HTML,
    )

    result = await aviacion_client.get_notam("SEQM")

    assert result["designador"] == "SEQM"
    assert result["aerodromo_nombre"] == "Mariscal Sucre Intl."
    assert result["aerodromo_icao"] == "SEQM"
    assert result["total"] == 2
    assert result["total_declarado"] == 2

    first = result["notams"][0]
    assert first["serie"] == "C1333/26"
    assert "Q)SEFG/QWULW/IV/BO/AW/000/004/0007S07829W001" in first["raw"]
    assert first["campos"]["Fecha mensaje"] == "2026-08-20 20:32:00"
    assert first["campos"]["Tipo"] == "N"
    assert first["campos"]["FIR"] == "SEFG"
    assert first["campos"]["Código"] == "WU / Se realizará"
    assert first["campos"]["Comienzo validez"] == "21/08/26 14:00"

    second = result["notams"][1]
    assert second["serie"] == "A1784/26"
    assert second["campos"]["Tipo"] == "R"


@pytest.mark.asyncio
async def test_get_notam_no_active_notams_returns_empty(httpx_mock):
    httpx_mock.add_response(
        url="https://www.ais.aviacioncivil.gob.ec/notam?designador=ZZZZ",
        html=_NOTAM_EMPTY_HTML,
    )

    result = await aviacion_client.get_notam("ZZZZ")

    assert result["total"] == 0
    assert result["notams"] == []
    assert result["total_declarado"] == 0


@pytest.mark.asyncio
async def test_get_notam_rejects_blank_designador():
    with pytest.raises(ValueError):
        await aviacion_client.get_notam("")


# --- SIGMET ----------------------------------------------------------------


@pytest.mark.asyncio
async def test_get_sigmet_parses_active_advisory(httpx_mock):
    httpx_mock.add_response(
        url="https://www.ais.aviacioncivil.gob.ec/sigmet", html=_SIGMET_ACTIVE_HTML
    )

    result = await aviacion_client.get_sigmet()

    assert result["total"] == 1
    sigmet = result["sigmets"][0]
    assert sigmet["raw"].startswith("WVEQ31 SEQU 021958")
    assert "VA ERUPTION MT REVENTADOR" in sigmet["raw"]
    assert sigmet["campos"]["Tipo"] == "Ceniza Volcánica en la FIR del Ecuador"
    assert sigmet["campos"]["País"] == "Ecuador"
    assert sigmet["campos"]["Desde"] == "2026-09-02 19:58:00"
    assert sigmet["campos"]["Hasta"] == "2026-09-03 01:58:00"


@pytest.mark.asyncio
async def test_get_sigmet_no_active_advisories(httpx_mock):
    httpx_mock.add_response(
        url="https://www.ais.aviacioncivil.gob.ec/sigmet", html=_SIGMET_EMPTY_HTML
    )

    result = await aviacion_client.get_sigmet()

    assert result["total"] == 0
    assert result["sigmets"] == []


@pytest.mark.asyncio
async def test_get_sigmet_is_cached_across_calls(httpx_mock):
    httpx_mock.add_response(
        url="https://www.ais.aviacioncivil.gob.ec/sigmet", html=_SIGMET_ACTIVE_HTML
    )

    first = await aviacion_client.get_sigmet()
    second = await aviacion_client.get_sigmet()

    assert first == second
    assert len(httpx_mock.get_requests()) == 1


# --- AIP -------------------------------------------------------------------


@pytest.mark.asyncio
async def test_get_aip_aerodromo_parses_sections_and_fields(httpx_mock):
    httpx_mock.add_response(
        url="https://www.ais.aviacioncivil.gob.ec/ifis3/aip/AD%202%20SEQM",
        html=_AIP_AD2_SEQM_HTML,
    )

    result = await aviacion_client.get_aip_aerodromo("SEQM")

    assert result["designador"] == "SEQM"
    assert result["nombre"] == "SEQM – QUITO / Mariscal Sucre Intl."
    assert result["total_secciones"] == 3

    geograficos = result["secciones"][1]
    assert "DATOS GEOGRÁFICOS" in geograficos["titulo"]
    assert geograficos["campos"][0]["etiqueta"] == ("Coordenadas del ARP y emplazamiento en el AD")
    assert geograficos["campos"][0]["valor"] == ("000727S 0782116W\nCentro de RWY 18/36")
    assert geograficos["campos"][1]["etiqueta"] == "Elevación / temperatura de referencia"
    assert geograficos["campos"][1]["valor"] == "2411 M / 25°C"

    horas = result["secciones"][2]
    assert "HORAS DE FUNCIONAMIENTO" in horas["titulo"]
    assert horas["campos"][0]["valor"] == "H24"


@pytest.mark.asyncio
async def test_get_aip_aerodromo_normalizes_lowercase_designador(httpx_mock):
    httpx_mock.add_response(
        url="https://www.ais.aviacioncivil.gob.ec/ifis3/aip/AD%202%20SEQM",
        html=_AIP_AD2_SEQM_HTML,
    )

    result = await aviacion_client.get_aip_aerodromo("seqm")

    assert result["designador"] == "SEQM"


@pytest.mark.asyncio
async def test_get_aip_aerodromo_unknown_designador_raises(httpx_mock):
    httpx_mock.add_response(
        url="https://www.ais.aviacioncivil.gob.ec/ifis3/aip/AD%202%20ZZZZ",
        status_code=404,
    )

    with pytest.raises(ValueError, match="ZZZZ"):
        await aviacion_client.get_aip_aerodromo("ZZZZ")


@pytest.mark.asyncio
async def test_get_aip_aerodromo_rejects_blank_designador():
    with pytest.raises(ValueError):
        await aviacion_client.get_aip_aerodromo("  ")


@pytest.mark.asyncio
async def test_get_aip_aerodromo_is_cached_across_calls(httpx_mock):
    httpx_mock.add_response(
        url="https://www.ais.aviacioncivil.gob.ec/ifis3/aip/AD%202%20SEQM",
        html=_AIP_AD2_SEQM_HTML,
    )

    first = await aviacion_client.get_aip_aerodromo("SEQM")
    second = await aviacion_client.get_aip_aerodromo("SEQM")

    assert first == second
    assert len(httpx_mock.get_requests()) == 1


@pytest.mark.asyncio
async def test_list_aip_aerodromos_excludes_subprocedure_pages(httpx_mock):
    httpx_mock.add_response(
        url="https://www.ais.aviacioncivil.gob.ec/ifis3/aip/AD%202",
        html=_AIP_AD2_INDEX_HTML,
    )

    result = await aviacion_client.list_aip_aerodromos()

    assert result["total"] == 2
    designadores = {a["designador"] for a in result["aerodromos"]}
    assert designadores == {"SEQM", "SECU"}
    assert {a["nombre"] for a in result["aerodromos"]} == {"QUITO", "CUENCA"}


@pytest.mark.asyncio
async def test_list_aip_aerodromos_is_cached_across_calls(httpx_mock):
    httpx_mock.add_response(
        url="https://www.ais.aviacioncivil.gob.ec/ifis3/aip/AD%202",
        html=_AIP_AD2_INDEX_HTML,
    )

    first = await aviacion_client.list_aip_aerodromos()
    second = await aviacion_client.list_aip_aerodromos()

    assert first == second
    assert len(httpx_mock.get_requests()) == 1


@pytest.mark.parametrize(
    "designador",
    ["../notam?designador=SEQM", "SEQM/..", "SEQ", "SEQMX", "SE QM", "seqm;rm"],
)
async def test_invalid_icao_designador_is_refused_before_any_request(httpx_mock, designador):
    # The designator lands in a URL path on the DGAC hosts, so anything
    # other than four letters/digits is rejected without building a URL.
    for fn in (
        aviacion_client.get_metar,
        aviacion_client.get_notam,
        aviacion_client.get_aip_aerodromo,
    ):
        with pytest.raises(ValueError, match="Designador OACI inválido"):
            await fn(designador)
    assert httpx_mock.get_requests() == []


@pytest.mark.asyncio
@pytest.mark.parametrize("fn", ["get_metar", "get_notam", "get_aip_aerodromo"])
@pytest.mark.parametrize("bad", ["SE QM", "SEQ", "SEQMX", "../x", "SE/M"])
async def test_designador_invalid_rejected_before_any_request(fn, bad):
    with pytest.raises(ValueError, match="inválido"):
        await getattr(aviacion_client, fn)(bad)


def test_lock_pool_is_bounded():
    store: dict = {}
    for i in range(500):
        aviacion_client._lock_for(store, f"K{i}")
    assert len(store) <= aviacion_client._LOCK_POOL_SIZE
    assert aviacion_client._lock_for(store, "SEQM") is aviacion_client._lock_for(store, "SEQM")


_OUTAGE_HTML = "<html><body><h1>Sitio en mantenimiento</h1></body></html>"


@pytest.mark.parametrize(
    "path,call,good_html",
    [
        ("sigmet", lambda: aviacion_client.get_sigmet(), _SIGMET_ACTIVE_HTML),
        ("notam?designador=SEQM", lambda: aviacion_client.get_notam("SEQM"), _NOTAM_SEQM_HTML),
        ("metar/SEQM", lambda: aviacion_client.get_metar("SEQM"), _METAR_SEQM_HTML),
    ],
)
async def test_an_outage_page_raises_and_is_not_cached(httpx_mock, path, call, good_html):
    url = f"https://www.ais.aviacioncivil.gob.ec/{path}"
    httpx_mock.add_response(url=url, html=_OUTAGE_HTML)
    httpx_mock.add_response(url=url, html=good_html)

    with pytest.raises(ValueError, match="no significa que no haya avisos"):
        await call()
    assert (await call())["total"] > 0


async def test_a_sigmet_the_parser_cannot_read_is_not_reported_as_none(httpx_mock):
    httpx_mock.add_response(
        url="https://www.ais.aviacioncivil.gob.ec/sigmet",
        html=_SIGMET_ACTIVE_HTML.replace("sigmet_raw", "sigmet_nuevo"),
    )

    with pytest.raises(ValueError, match="no significa que no haya avisos"):
        await aviacion_client.get_sigmet()


async def test_notams_declared_but_not_parsed(httpx_mock):
    url = "https://www.ais.aviacioncivil.gob.ec/notam?designador=SEQM"
    httpx_mock.add_response(url=url, html=_NOTAM_SEQM_HTML.replace("notam_raw", "otra"))
    httpx_mock.add_response(url=url, html=_NOTAM_SEQM_HTML.replace("NOTAMs (2)", "NOTAMs (3)"))

    with pytest.raises(ValueError, match="no significa que no haya avisos"):
        await aviacion_client.get_notam("SEQM")
    assert "declara 3 NOTAM" in (await aviacion_client.get_notam("SEQM"))["aviso"]


async def test_metar_empty_panel_is_a_valid_empty_answer(httpx_mock):
    # What the site served for an unknown code on 2026-12-25: its own tabs and
    # an empty panel, without the "No existe registro" message.
    httpx_mock.add_response(
        url="https://www.ais.aviacioncivil.gob.ec/metar/ZZZZ",
        html='<ul><li><a href="/metar/ZZZZ" title="Metar">METAR</a></li></ul><div class="left"> </div>',
    )

    assert (await aviacion_client.get_metar("ZZZZ"))["total"] == 0


@pytest.mark.parametrize(
    "path,call,good_html",
    [
        ("AD%202%20SEQM", lambda: aviacion_client.get_aip_aerodromo("SEQM"), _AIP_AD2_SEQM_HTML),
        ("AD%202", lambda: aviacion_client.list_aip_aerodromos(), _AIP_AD2_INDEX_HTML),
    ],
)
async def test_an_aip_outage_page_raises_and_is_not_cached(httpx_mock, path, call, good_html):
    url = f"https://www.ais.aviacioncivil.gob.ec/ifis3/aip/{path}"
    httpx_mock.add_response(url=url, html=_OUTAGE_HTML)
    httpx_mock.add_response(url=url, html=good_html)

    with pytest.raises(ValueError, match="AIP de la DGAC no tiene el formato esperado"):
        await call()
    result = await call()
    assert result.get("secciones") or result.get("aerodromos")


async def test_aip_sections_that_are_not_numbered_fields_are_flagged(httpx_mock):
    # Synthetic markup: the real column tables were not available to copy.
    extra = """
<h1><span class="mw-headline" id="x">SEQM AD 2.12 PISTAS</span></h1>
<table><tr><td>RWY</td><td>Dimensiones</td></tr><tr><td>18</td><td>4100 x 45</td></tr></table>
<h1><span class="mw-headline" id="y">SEQM AD 2.20 REGLAMENTOS</span></h1><p>Texto libre.</p>
</body>"""
    httpx_mock.add_response(html=_AIP_AD2_SEQM_HTML.replace("</body>", extra))

    server = MCPServer("test")
    register_get_aip_aerodromo_tool(server)
    text = (await server.call_tool("get_aip_aerodromo", {"designador": "SEQM"})).content[0].text
    result = await aviacion_client.get_aip_aerodromo("SEQM")

    assert ["aviso" in s for s in result["secciones"]] == [False, False, False, True, True]
    assert "2 de 5 secciones" in result["aviso"]
    assert "2 fila(s) de tabla de esta sección no se pudieron leer" in text
    assert "El texto de esta sección no se pudo leer" in text
