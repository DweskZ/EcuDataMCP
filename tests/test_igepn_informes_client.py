import ssl
from datetime import UTC, datetime
from urllib.parse import parse_qs

import httpx
import pytest

from helpers import http_client
from helpers.ecuador_time import ECUADOR_TZ
from helpers.sources import igepn_informes_client as c

_INITIAL_HTML = (
    '<html><body><form id="form">'
    '<input type="hidden" name="javax.faces.ViewState" '
    'id="j_id1:javax.faces.ViewState:0" value="INITIAL-VS" autocomplete="off" />'
    "</form></body></html>"
)


def _row(idx: int, nombre: str, volcan: str, version: str, fecha: str) -> str:
    return (
        f'<li class="ui-dataview-row">'
        f"<label>Nombre:</label></td><td><label>{nombre}<"
        f"</label></td></tr><tr><td><label>Volcán:</label></td><td><label>{volcan}<"
        f"</label></td></tr><tr><td><label>Versión:</label></td><td><label>{version}<"
        f"</label></td></tr><tr><td><label>Fecha Publicación Informe:</label></td>"
        f"<td><label>{fecha}<"
        f'<button id="form:j_idt42:{idx}:j_idt64">Descargar Informe</button>'
        f"</li>"
    )


def _partial_response(rows_html: str, viewstate: str = "SEARCH-VS") -> str:
    return f"""<?xml version='1.0' encoding='UTF-8'?>
<partial-response><changes><update id="form"><![CDATA[
<ul class="ui-dataview-list-container">{rows_html}</ul>
<input type="hidden" name="javax.faces.ViewState" id="j_id1:javax.faces.ViewState:0" />
<script>PrimeFaces</script>
]]></update>
<update id="javax.faces.ViewState"><![CDATA[{viewstate}]]></update>
</changes></partial-response>"""


_TWO_ROWS_XML = _partial_response(
    _row(0, "Informe Diario 2022-071", "Cotopaxi", "1", "2022-12-31 12:22:44")
    + _row(1, "Informe Diario 2022-365", "El Reventador", "1", "2022-12-31 12:12:56")
    + _row(2, "Informe Diario 2022-365", "Sangay", "1", "2022-12-31 12:19:32")
)


async def test_search_informes_parses_rows_and_filters_client_side(httpx_mock):
    httpx_mock.add_response(method="GET", html=_INITIAL_HTML)
    httpx_mock.add_response(method="POST", text=_TWO_ROWS_XML)

    result = await c.search_informes(query="cotopaxi", grupo="volcanico", anio=2022)

    assert result["grupo"] == "volcanico"
    assert result["anio"] == 2022
    assert result["total_en_pagina"] == 3
    assert result["coincidencias"] == 1
    assert result["informes"][0]["nombre"] == "Informe Diario 2022-071"
    assert result["informes"][0]["volcan"] == "Cotopaxi"
    assert "_button_id" not in result["informes"][0]


async def test_search_informes_invalid_grupo():
    with pytest.raises(ValueError, match="grupo"):
        await c.search_informes(grupo="lunar")


async def test_download_informe_success(httpx_mock):
    httpx_mock.add_response(method="GET", html=_INITIAL_HTML)
    httpx_mock.add_response(method="POST", text=_TWO_ROWS_XML)
    httpx_mock.add_response(
        method="POST", content=b"%PDF-1.4 fake", headers={"content-type": "application/pdf"}
    )

    raw, nombre = await c.download_informe(
        "Informe Diario 2022-365", volcan="Sangay", grupo="volcanico", anio=2022
    )
    assert raw == b"%PDF-1.4 fake"
    assert nombre == "Informe Diario 2022-365"


async def test_download_informe_ambiguous_name_without_volcan(httpx_mock):
    httpx_mock.add_response(method="GET", html=_INITIAL_HTML)
    httpx_mock.add_response(method="POST", text=_TWO_ROWS_XML)

    with pytest.raises(ValueError, match="especifica 'volcan'"):
        await c.download_informe("Informe Diario 2022-365", grupo="volcanico", anio=2022)


async def test_download_informe_not_found(httpx_mock):
    httpx_mock.add_response(method="GET", html=_INITIAL_HTML)
    httpx_mock.add_response(method="POST", text=_TWO_ROWS_XML)

    with pytest.raises(ValueError, match="No se encontró"):
        await c.download_informe("Informe Que No Existe", grupo="volcanico", anio=2022)


async def test_download_informe_non_pdf_response(httpx_mock):
    httpx_mock.add_response(method="GET", html=_INITIAL_HTML)
    httpx_mock.add_response(method="POST", text=_TWO_ROWS_XML)
    httpx_mock.add_response(
        method="POST", text="<html>error</html>", headers={"content-type": "text/html"}
    )

    with pytest.raises(ValueError, match="no devolvió un PDF"):
        await c.download_informe("Informe Diario 2022-071", grupo="volcanico", anio=2022)


async def test_default_anio_uses_ecuador_time(httpx_mock, monkeypatch):
    # 03:00 UTC on 1 January is still 22:00 on 31 December in Ecuador
    # (UTC-5), so the default report year must be the previous one.
    frozen_utc = datetime(2026, 1, 1, 3, 0, tzinfo=UTC)
    monkeypatch.setattr(c, "today_ecuador", lambda: frozen_utc.astimezone(ECUADOR_TZ).date())
    httpx_mock.add_response(method="GET", html=_INITIAL_HTML)
    httpx_mock.add_response(method="POST", text=_TWO_ROWS_XML)

    result = await c.search_informes(grupo="volcanico")

    assert result["anio"] == 2025


def _certificate_error():
    exc = httpx.ConnectError("unable to get local issuer certificate")
    exc.__cause__ = ssl.SSLCertVerificationError("unable to get local issuer certificate")
    return exc


async def test_search_retries_missing_issuer_with_verified_context(httpx_mock, monkeypatch):
    verify_settings = []
    original = http_client.base_client

    def capture_verify(url, **kwargs):
        verify_settings.append(kwargs["verify"])
        return original(url, **kwargs)

    monkeypatch.setattr(http_client, "base_client", capture_verify)
    httpx_mock.add_exception(_certificate_error(), method="GET", url=c._URL)
    httpx_mock.add_response(
        method="GET", url=c._URL, html=_INITIAL_HTML, headers={"set-cookie": "JSESSIONID=new"}
    )
    httpx_mock.add_response(method="POST", url=c._URL, text=_TWO_ROWS_XML)

    result = await c.search_informes(grupo="volcanico", anio=2022)

    assert result["coincidencias"] == 3
    assert verify_settings[0] is True
    assert len(verify_settings) == 2
    context = verify_settings[1]
    assert isinstance(context, ssl.SSLContext)
    assert context.verify_mode == ssl.CERT_REQUIRED
    assert context.check_hostname
    request = httpx_mock.get_requests()[-1]
    assert request.headers["cookie"] == "JSESSIONID=new"
    assert parse_qs(request.content.decode())["javax.faces.ViewState"] == ["INITIAL-VS"]


async def test_download_tls_retry_restarts_jsf_session(httpx_mock):
    httpx_mock.add_response(
        method="GET", html=_INITIAL_HTML, headers={"set-cookie": "JSESSIONID=old"}
    )
    httpx_mock.add_response(method="POST", text=_TWO_ROWS_XML)
    # A separate TLS connection failed during PDF retrieval. The old
    # ViewState and cookie cannot be replayed in a fresh client.
    httpx_mock.add_exception(_certificate_error(), method="POST")
    httpx_mock.add_response(
        method="GET",
        html=_INITIAL_HTML.replace("INITIAL-VS", "NEW-INITIAL-VS"),
        headers={"set-cookie": "JSESSIONID=new"},
    )
    httpx_mock.add_response(method="POST", text=_TWO_ROWS_XML.replace("SEARCH-VS", "NEW-SEARCH-VS"))
    httpx_mock.add_response(
        method="POST", content=b"%PDF-1.4 fake", headers={"content-type": "application/pdf"}
    )

    raw, nombre = await c.download_informe(
        "Informe Diario 2022-365", volcan="Sangay", grupo="volcanico", anio=2022
    )

    assert raw == b"%PDF-1.4 fake"
    assert nombre == "Informe Diario 2022-365"
    requests = httpx_mock.get_requests()
    assert [req.method for req in requests] == ["GET", "POST", "POST", "GET", "POST", "POST"]
    assert "cookie" not in requests[3].headers
    for req, state in [(requests[4], "NEW-INITIAL-VS"), (requests[5], "NEW-SEARCH-VS")]:
        assert req.headers["cookie"] == "JSESSIONID=new"
        assert parse_qs(req.content.decode())["javax.faces.ViewState"] == [state]


async def test_igepn_does_not_retry_non_tls_connection_error(httpx_mock):
    httpx_mock.add_exception(httpx.ConnectError("All connection attempts failed"), method="GET")
    with pytest.raises(httpx.ConnectError, match="All connection attempts failed"):
        await c.search_informes(grupo="sismico", anio=2022)


async def test_igepn_still_fails_when_bundle_cannot_verify(httpx_mock, monkeypatch):
    monkeypatch.setenv("CKAN_INSECURE_TLS", "1")
    httpx_mock.add_exception(_certificate_error(), method="GET")
    httpx_mock.add_exception(_certificate_error(), method="GET")
    with pytest.raises(httpx.ConnectError, match="unable to get local issuer certificate"):
        await c.search_informes(grupo="sismico", anio=2022)


_JSF_ERROR = (
    "<?xml version='1.0' encoding='UTF-8'?><partial-response><error><error-name>"
    "class javax.faces.application.ViewExpiredException</error-name></error></partial-response>"
)


@pytest.mark.parametrize(
    "body",
    [
        _JSF_ERROR,
        "<html><body>Sitio en mantenimiento</body></html>",
        # Rows are there, but with labels the parser does not know.
        _TWO_ROWS_XML.replace("Nombre:", "Informe:"),
    ],
)
async def test_a_reply_that_is_not_a_result_list_is_a_failure(httpx_mock, body):
    httpx_mock.add_response(method="GET", html=_INITIAL_HTML, is_reusable=True)
    httpx_mock.add_response(method="POST", text=body, is_reusable=True)

    with pytest.raises(ValueError, match="no significa que no haya informes"):
        await c.search_informes(anio=2022)
    with pytest.raises(ValueError, match="no significa que no haya informes"):
        await c.download_informe("Informe Diario 2022-071", anio=2022)


async def test_an_empty_result_list_is_a_normal_empty_answer(httpx_mock):
    httpx_mock.add_response(method="GET", html=_INITIAL_HTML)
    httpx_mock.add_response(method="POST", text=_partial_response(""))

    assert (await c.search_informes(anio=2022))["total_en_pagina"] == 0
