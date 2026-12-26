import asyncio
import io
import os
import sqlite3
import ssl
import time

import httpx
import openpyxl
import pytest
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from helpers.cache import TtlCache
from helpers.geo_proxy import proxy_for
from helpers.sources import supercias_client
from tools.get_compania_info import register_get_compania_info_tool
from tools.search_companias import register_search_companias_tool

_HEADER = (
    "No. FILA",
    "EXPEDIENTE",
    "RUC",
    "NOMBRE",
    "SITUACIÓN LEGAL",
    "FECHA_CONSTITUCION",
    "TIPO",
    "PAÍS",
    "REGIÓN",
    "PROVINCIA",
    "CANTÓN",
    "CIUDAD",
    "CALLE",
    "NÚMERO",
    "INTERSECCIÓN",
    "BARRIO",
    "TELÉFONO",
    "REPRESENTANTE",
    "CARGO",
    "CAPITAL SUSCRITO",
    "CIIU NIVEL 1",
    "CIIU NIVEL 6",
    "ÚLTIMO BALANCE",
    "PRESENTÓ BALANCE INICIAL",
    "FECHA PRESENTACIÓN BALANCE INICIAL",
)

_ROW_1 = (
    1,
    "1",
    "1790013731001",
    "ACEITES TROPICALES SOCIEDAD ANONIMA ATSA",
    "ACTIVA",
    "20/07/1951",
    "ANÓNIMA",
    "ECUADOR",
    "SIERRA",
    "PICHINCHA",
    "QUITO",
    "QUITO",
    "VIA QUININDE KM 37",
    "SN",
    "SN",
    "",
    "022762426",
    "ACOSTA LLERENA JUAN CARLOS",
    "GERENTE GENERAL",
    "48.200,00",
    "A",
    "A0126.01",
    "2025",
    "NO APLICA",
    "NO APLICA",
)
_ROW_2 = (
    2,
    "2",
    "1790004724001",
    "ACERIA DEL ECUADOR CA ADELCA.",
    "ACTIVA",
    "17/12/1963",
    "ANÓNIMA",
    "ECUADOR",
    "SIERRA",
    "GUAYAS",
    "GUAYAQUIL",
    "GUAYAQUIL",
    "PANAMERICANA NORTE",
    "S/N",
    "S/N",
    "",
    "023801321",
    "DIRECACERO DIRECCION DE EMPRESAS DEL ACERO S.A.",
    "PRESIDENTE EJECUTIVO",
    "125.500.000,00",
    "C",
    "C2410.25",
    "2025",
    "NO APLICA",
    "NO APLICA",
)


def _build_xlsx() -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(("SUPERINTENDENCIA DE COMPAÑÍAS, VALORES Y SEGUROS",))
    ws.append(("DIRECTORIO DE COMPAÑÍAS",))
    ws.append(("No. DE FILAS: 2",))
    ws.append(("FECHA DE ACTUALIZACION: 13/08/2026 00:53:11",))
    ws.append(_HEADER)
    ws.append(_ROW_1)
    ws.append(_ROW_2)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _build_xlsx_with_duplicate_ruc() -> bytes:
    dup_row = (
        3,
        "3",
        "1790013731001",
        "ACEITES TROPICALES (EXPEDIENTE DUPLICADO)",
        "ACTIVA",
        "20/07/1951",
        "ANÓNIMA",
        "ECUADOR",
        "SIERRA",
        "PICHINCHA",
        "QUITO",
        "QUITO",
        "VIA QUININDE KM 37",
        "SN",
        "SN",
        "",
        "022762426",
        "OTRO REPRESENTANTE",
        "GERENTE GENERAL",
        "48.200,00",
        "A",
        "A0126.01",
        "2025",
        "NO APLICA",
        "NO APLICA",
    )
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(("SUPERINTENDENCIA DE COMPAÑÍAS, VALORES Y SEGUROS",))
    ws.append(("DIRECTORIO DE COMPAÑÍAS",))
    ws.append(("No. DE FILAS: 3",))
    ws.append(("FECHA DE ACTUALIZACION: 13/08/2026 00:53:11",))
    ws.append(_HEADER)
    ws.append(_ROW_1)
    ws.append(_ROW_2)
    ws.append(dup_row)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


_AUDITORES_HEADER = (
    "RNAE",
    "IDENTIFICACIÓN",
    "NOMBRE",
    "NÚMERO DE RESOLUCIÓN",
    "FECHA DE RESOLUCIÓN",
    "NACIONALIDAD",
    "PROVINCIA",
    "CANTÓN",
    "DIRECCIÓN",
    "TELÉFONO",
    "CORREO ELECTRÓNICO",
)

_AUDITOR_ROW_1 = (
    "1379",
    "1792904471001",
    "'ACG' ATTESTING & CONSULTING GROUP C.L.",
    "35791",
    "25/10/2019",
    "ECUADOR",
    "PICHINCHA",
    "QUITO",
    "AV. SOLANDA S24-37",
    "025129335",
    "info@acg-ec.com",
)
_AUDITOR_ROW_2 = (
    "1424",
    "0993226475001",
    "'ADVANCED AUDIT ECUADOR' AAE CIA.LTDA.",
    "11854",
    "15/06/2026",
    "ECUADOR",
    "GUAYAS",
    "GUAYAQUIL",
    "AV. FRANCISCO DE ORELLANA",
    "042443199",
    "corellana@advanced.ec",
)


def _build_auditores_xlsx() -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(("SUPERINTENDENCIA DE COMPAÑÍAS, VALORES Y SEGUROS",))
    ws.append(("LISTADO DE AUDITORES EXTERNOS",))
    ws.append(("No. DE FILAS: 2",))
    ws.append(("FECHA DE ACTUALIZACION: 15/08/2026 00:05:14",))
    ws.append(_AUDITORES_HEADER)
    ws.append(_AUDITOR_ROW_1)
    ws.append(_AUDITOR_ROW_2)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


@pytest.fixture(autouse=True)
def _reset_cache(tmp_path, monkeypatch):
    monkeypatch.setenv("ECUADOR_MCP_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("ECUADOR_MCP_GEO_PROXY", raising=False)
    supercias_client._last_refresh_at = 0.0
    supercias_client._download_task = None
    supercias_client._directory_saved_at = None
    supercias_client._auditores_cache = TtlCache(ttl_seconds=60)
    supercias_client._identificacion_index_state = None
    yield


def _save_copy(age_seconds: float) -> bytes:
    """Save a directory downloaded `age_seconds` ago; returns the file's bytes."""
    supercias_client._save_directory(_build_xlsx())
    path = supercias_client._directory_path()
    conn = sqlite3.connect(path)
    conn.execute("UPDATE meta SET descargado = ?", (time.time() - age_seconds,))
    conn.commit()
    conn.close()
    return path.read_bytes()


def _tool(name):
    mcp = MCPServer("test")
    register_get_compania_info_tool(mcp)
    register_search_companias_tool(mcp)
    return mcp._tool_manager.get_tool(name).fn


def test_col_index():
    assert supercias_client._col_index("A1") == 0
    assert supercias_client._col_index("Z12") == 25
    assert supercias_client._col_index("AA1") == 26


def test_normalize_header():
    assert supercias_client._normalize_header("SITUACIÓN LEGAL") == "situacion_legal"
    assert supercias_client._normalize_header("No. FILA") == "no_fila"
    assert supercias_client._normalize_header("CIIU NIVEL 1") == "ciiu_nivel_1"


def test_parse_xlsx_skips_title_rows_and_detects_header():
    fields, rows = supercias_client._parse_xlsx(_build_xlsx())

    assert fields[2] == "ruc"
    assert fields[3] == "nombre"
    assert len(rows) == 2
    assert rows[0][fields.index("ruc")] == "1790013731001"
    assert rows[0][fields.index("nombre")] == "ACEITES TROPICALES SOCIEDAD ANONIMA ATSA"
    assert rows[1][fields.index("provincia")] == "GUAYAS"


def test_parse_xlsx_raises_without_header():
    only_titles = io.BytesIO()
    wb = openpyxl.Workbook()
    ws = wb.active
    for _ in range(25):
        ws.append(("no header here",))
    wb.save(only_titles)

    with pytest.raises(ValueError, match="encabezado"):
        supercias_client._parse_xlsx(only_titles.getvalue())


async def test_search_companias_by_name_and_ruc(httpx_mock):
    httpx_mock.add_response(url=supercias_client._EXCEL_URL, content=_build_xlsx())

    by_name = await supercias_client.search_companias(query="aceria")
    assert by_name["total"] == 1
    assert by_name["companias"][0]["ruc"] == "1790004724001"

    by_ruc = await supercias_client.search_companias(query="1790013731001")
    assert by_ruc["total"] == 1
    assert by_ruc["companias"][0]["nombre"].startswith("ACEITES TROPICALES")


async def test_search_companias_filters_by_provincia_and_situacion(httpx_mock):
    httpx_mock.add_response(url=supercias_client._EXCEL_URL, content=_build_xlsx())

    result = await supercias_client.search_companias(provincia="guayas", situacion_legal="activa")
    assert result["total"] == 1
    assert result["companias"][0]["provincia"] == "GUAYAS"


async def test_search_companias_uses_cache_across_calls(httpx_mock):
    httpx_mock.add_response(url=supercias_client._EXCEL_URL, content=_build_xlsx())

    await supercias_client.search_companias(query="aceria")
    # A second call must not trigger another network request (httpx_mock
    # would fail the test on an unexpected/unmatched extra request).
    await supercias_client.search_companias(query="aceites")


async def test_get_compania_by_ruc_found_and_not_found(httpx_mock):
    httpx_mock.add_response(url=supercias_client._EXCEL_URL, content=_build_xlsx())

    found = await supercias_client.get_compania_by_ruc("1790013731001")
    assert found is not None
    assert found["representante"] == "ACOSTA LLERENA JUAN CARLOS"

    missing = await supercias_client.get_compania_by_ruc("0000000000000")
    assert missing is None


async def test_get_compania_by_expediente_found_and_not_found(httpx_mock):
    httpx_mock.add_response(url=supercias_client._EXCEL_URL, content=_build_xlsx())

    found = await supercias_client.get_compania_by_expediente("1")
    assert found is not None
    assert found["nombre"] == "ACEITES TROPICALES SOCIEDAD ANONIMA ATSA"
    assert found["ruc"] == "1790013731001"

    missing = await supercias_client.get_compania_by_expediente("999999")
    assert missing is None


def test_parse_xlsx_raises_when_data_row_exceeds_header_width():
    # Simulate a header row whose last cell is blank (dropped from the row's
    # XML entirely) by writing the real header minus its last column, while
    # a data row still has a value in that trailing column.
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(("SUPERINTENDENCIA DE COMPAÑÍAS, VALORES Y SEGUROS",))
    ws.append(("DIRECTORIO DE COMPAÑÍAS",))
    ws.append(("No. DE FILAS: 1",))
    ws.append(("FECHA DE ACTUALIZACION: 13/08/2026 00:53:11",))
    ws.append(_HEADER[:-1])
    ws.append(_ROW_1)
    buf = io.BytesIO()
    wb.save(buf)

    with pytest.raises(ValueError, match="incompleto"):
        supercias_client._parse_xlsx(buf.getvalue())


async def test_ruc_shared_by_several_companies_is_an_error_listing_them(httpx_mock):
    httpx_mock.add_response(
        url=supercias_client._EXCEL_URL, content=_build_xlsx_with_duplicate_ruc()
    )

    with pytest.raises(ToolError) as exc_info:
        await _tool("get_compania_info")(ruc="1790013731001")

    message = str(exc_info.value)
    assert message.startswith("El RUC '1790013731001' corresponde a varias compañías")
    assert "expediente 1 (ACEITES TROPICALES SOCIEDAD ANONIMA ATSA, ACTIVA)" in message
    assert "expediente 3 (ACEITES TROPICALES (EXPEDIENTE DUPLICADO), ACTIVA)" in message

    # The way out the message names shows both records.
    both = await _tool("search_companias")(query="1790013731001")
    assert "Expediente: 1\n" in both.content[0].text
    assert "Expediente: 3\n" in both.content[0].text


async def test_download_full_retries_insecurely_on_cert_failure(monkeypatch):
    # CKAN_INSECURE_TLS defaults to off (post-cert-renewal); opt in explicitly
    # to exercise the retry path itself.
    monkeypatch.setenv("CKAN_INSECURE_TLS", "1")
    calls: list[bool] = []

    async def fake_download_once(url: str, verify: bool = True) -> bytes:
        calls.append(verify)
        if verify:
            exc = httpx.ConnectError("cert failure")
            exc.__context__ = ssl.SSLCertVerificationError("bad cert")
            raise exc
        return b"ok"

    monkeypatch.setattr(supercias_client, "_download_once", fake_download_once)

    result = await supercias_client._download_full(supercias_client._EXCEL_URL)

    assert result == b"ok"
    assert calls == [True, False]


async def test_download_once_follows_redirects_when_verifying(httpx_mock):
    url = supercias_client._EXCEL_URL
    target = "https://mercadodevalores.supercias.gob.ec/moved.xlsx"
    httpx_mock.add_response(url=url, status_code=302, headers={"location": target})
    httpx_mock.add_response(url=target, content=b"ok")

    assert await supercias_client._download_once(url) == b"ok"


async def test_download_once_does_not_follow_redirects_without_verification(httpx_mock):
    url = supercias_client._EXCEL_URL
    httpx_mock.add_response(
        url=url, status_code=302, headers={"location": "https://other.example/file.xlsx"}
    )

    with pytest.raises(httpx.HTTPStatusError):
        await supercias_client._download_once(url, verify=False)

    assert len(httpx_mock.get_requests()) == 1


async def test_download_full_does_not_retry_non_cert_connect_errors(monkeypatch):
    async def fake_download_once(url: str, verify: bool = True) -> bytes:
        raise httpx.ConnectError("connection refused")

    monkeypatch.setattr(supercias_client, "_download_once", fake_download_once)

    with pytest.raises(RuntimeError, match="ConnectError"):
        await supercias_client._download_full(supercias_client._EXCEL_URL)


async def test_download_full_names_host_on_bare_connect_timeout(monkeypatch):
    # A bare ConnectTimeout stringifies to "", which used to reach the tool
    # layer as an empty error message.
    async def fake_download_once(url: str, verify: bool = True) -> bytes:
        raise httpx.ConnectTimeout("")

    monkeypatch.setattr(supercias_client, "_download_once", fake_download_once)

    with pytest.raises(RuntimeError) as excinfo:
        await supercias_client._download_full(supercias_client._EXCEL_URL)

    assert "mercadodevalores.supercias.gob.ec" in str(excinfo.value)
    assert "ConnectTimeout" in str(excinfo.value)
    assert "ECUADOR_MCP_GEO_PROXY" in str(excinfo.value)


def test_directory_download_goes_through_geo_proxy(monkeypatch):
    monkeypatch.setenv("ECUADOR_MCP_GEO_PROXY", "socks5://127.0.0.1:1080")

    assert proxy_for(supercias_client._EXCEL_URL) == "socks5://127.0.0.1:1080"


async def test_download_is_saved_and_reused_after_restart(httpx_mock):
    httpx_mock.add_response(url=supercias_client._EXCEL_URL, content=_build_xlsx())

    await supercias_client.search_companias(query="aceria")
    # Only the finished directory is left behind.
    assert os.listdir(supercias_client._directory_path().parent) == ["supercias_directorio.sqlite3"]

    # A new process has no download task; the saved copy must be queried
    # without another download (pytest-httpx fails on extra calls).
    supercias_client._download_task = None
    result = await supercias_client.search_companias(query="aceria")

    assert result["total"] == 1


async def test_cold_call_returns_quickly_while_download_continues(monkeypatch):
    release = asyncio.Event()

    async def slow_download(url: str) -> bytes:
        await release.wait()
        return _build_xlsx()

    monkeypatch.setattr(supercias_client, "_download_full", slow_download)
    monkeypatch.setattr(supercias_client, "_INLINE_WAIT_SECONDS", 0.05)

    with pytest.raises(supercias_client.DirectorioEnDescarga):
        await supercias_client.search_companias(query="aceria")

    release.set()
    await supercias_client._download_task
    result = await supercias_client.search_companias(query="aceria")

    assert result["total"] == 1


async def test_stale_copy_is_served_while_refreshing(monkeypatch):
    saved = _save_copy(supercias_client._DISK_MAX_AGE_SECONDS + 60)
    downloads: list[str] = []

    async def failing_download(url: str) -> bytes:
        downloads.append(url)
        raise RuntimeError("No se pudo conectar")

    monkeypatch.setattr(supercias_client, "_download_full", failing_download)

    result = await supercias_client.search_companias(query="aceria")
    with pytest.raises(RuntimeError):
        await supercias_client._download_task

    assert result["total"] == 1
    # The failure is not retried on every query, and the copy is untouched.
    assert (await supercias_client.search_companias(query="aceria"))["total"] == 1
    assert downloads == [supercias_client._EXCEL_URL]
    assert supercias_client._directory_path().read_bytes() == saved


async def test_broken_refresh_keeps_the_old_copy_and_a_good_one_replaces_it(monkeypatch):
    saved = _save_copy(2 * 86400)
    export = b"<html>mantenimiento</html>"

    async def download(url: str) -> bytes:
        return export

    monkeypatch.setattr(supercias_client, "_download_full", download)
    path = supercias_client._directory_path()

    assert (await supercias_client.search_companias())["total"] == 2
    await asyncio.wait({supercias_client._download_task})
    assert path.read_bytes() == saved
    assert os.listdir(path.parent) == [path.name]

    export = _build_xlsx_with_duplicate_ruc()
    supercias_client._last_refresh_at = 0.0
    await supercias_client.search_companias()
    await supercias_client._download_task
    result = await supercias_client.search_companias()
    assert result["total"] == 3
    assert "aviso" not in result


async def test_xlsx_saved_by_an_earlier_version_is_converted_without_downloading():
    legacy = supercias_client._legacy_directory_path()
    legacy.parent.mkdir(parents=True, exist_ok=True)
    legacy.write_bytes(_build_xlsx())
    saved_at = time.time() - 3600
    os.utime(legacy, (saved_at, saved_at))

    result = await supercias_client.search_companias(query="aceria")

    assert result["total"] == 1
    assert supercias_client._directory_saved_at == pytest.approx(saved_at, abs=1)
    assert not legacy.exists()


async def test_pages_follow_the_export_order(httpx_mock):
    httpx_mock.add_response(
        url=supercias_client._EXCEL_URL, content=_build_xlsx_with_duplicate_ruc()
    )

    pages = [await supercias_client.search_companias(limit=1, offset=i) for i in range(4)]

    assert [[c["expediente"] for c in p["companias"]] for p in pages] == [["1"], ["2"], ["3"], []]
    assert {p["total"] for p in pages} == {3}


async def test_unreadable_saved_copy_is_replaced(httpx_mock):
    path = supercias_client._directory_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"not a zip")
    httpx_mock.add_response(url=supercias_client._EXCEL_URL, content=_build_xlsx())

    result = await supercias_client.search_companias(query="aceria")

    assert result["total"] == 1


def test_parse_xlsx_uses_identificacion_header_marker_for_auditores():
    fields, rows = supercias_client._parse_xlsx(
        _build_auditores_xlsx(), header_markers=("identificacion", "nombre")
    )

    assert "identificacion" in fields
    assert "nombre" in fields
    assert len(rows) == 2
    assert rows[0][fields.index("identificacion")] == "1792904471001"


async def test_search_auditores_by_name_and_identificacion(httpx_mock):
    httpx_mock.add_response(
        url=supercias_client._AUDITORES_EXCEL_URL, content=_build_auditores_xlsx()
    )

    by_name = await supercias_client.search_auditores(query="advanced")
    assert by_name["total"] == 1
    assert by_name["auditores"][0]["identificacion"] == "0993226475001"

    by_id = await supercias_client.search_auditores(query="1792904471001")
    assert by_id["total"] == 1
    assert "ACG" in by_id["auditores"][0]["nombre"]


async def test_search_auditores_filters_by_provincia(httpx_mock):
    httpx_mock.add_response(
        url=supercias_client._AUDITORES_EXCEL_URL, content=_build_auditores_xlsx()
    )

    result = await supercias_client.search_auditores(provincia="guayas")
    assert result["total"] == 1
    assert result["auditores"][0]["provincia"] == "GUAYAS"


async def test_get_auditor_info_found_and_not_found(httpx_mock):
    httpx_mock.add_response(
        url=supercias_client._AUDITORES_EXCEL_URL, content=_build_auditores_xlsx()
    )

    found = await supercias_client.get_auditor_info("1792904471001")
    assert found is not None
    assert found["rnae"] == "1379"

    missing = await supercias_client.get_auditor_info("0000000000000")
    assert missing is None


async def test_auditores_and_companias_caches_are_independent(httpx_mock):
    httpx_mock.add_response(url=supercias_client._EXCEL_URL, content=_build_xlsx())
    httpx_mock.add_response(
        url=supercias_client._AUDITORES_EXCEL_URL, content=_build_auditores_xlsx()
    )

    companias = await supercias_client.search_companias(query="aceria")
    auditores = await supercias_client.search_auditores(query="advanced")

    assert companias["total"] == 1
    assert auditores["total"] == 1


async def test_situacion_activa_does_not_match_inactiva(httpx_mock):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(_HEADER)
    estados = ("ACTIVA", "INACTIVA", "DISOLUCIÓN Y LIQUIDACIÓN OFICIO INSCRITA EN RM")
    for i, estado in enumerate(estados, 1):
        ws.append((i, str(i), f"179000000{i}001", f"EMPRESA {i}", estado, *_ROW_1[5:]))
    buf = io.BytesIO()
    wb.save(buf)
    httpx_mock.add_response(url=supercias_client._EXCEL_URL, content=buf.getvalue())

    async def matched(situacion):
        result = await supercias_client.search_companias(situacion_legal=situacion)
        return [c["situacion_legal"] for c in result["companias"]]

    assert await matched("ACTIVA") == ["ACTIVA"]
    assert await matched("inactiva") == ["INACTIVA"]
    assert await matched("liquidacion") == [estados[2]]
    assert await matched("DISOLUCIÓN") == [estados[2]]


async def test_old_saved_copy_is_declared_with_its_date(monkeypatch):
    old = time.time() - 30 * 86400
    _save_copy(30 * 86400)

    async def failing_download(url: str) -> bytes:
        raise RuntimeError("No se pudo conectar")

    monkeypatch.setattr(supercias_client, "_download_full", failing_download)

    result = await _tool("search_companias")(query="aceria")
    await asyncio.wait({supercias_client._download_task})
    ficha = await _tool("get_compania_info")(ruc="1790004724001")

    fecha = time.strftime("%Y-%m-%d", time.gmtime(old))
    for r in (result, ficha):
        assert r.structured_content["directorio_descargado_en"].startswith(fecha)
        assert f"Aviso: Copia guardada del directorio, descargada el {fecha}" in r.content[0].text
        assert "hace 30 días" in r.content[0].text
    assert "falló: No se pudo conectar" in ficha.content[0].text


async def test_fresh_directory_has_a_date_and_no_warning(httpx_mock):
    httpx_mock.add_response(url=supercias_client._EXCEL_URL, content=_build_xlsx())

    result = await _tool("search_companias")(query="aceria")

    assert "Directorio descargado: 20" in result.content[0].text
    assert "aviso" not in result.structured_content


@pytest.mark.parametrize(
    "query",
    [
        "aceria ecuador ca",  # without the connector
        "ADELCA acería",  # other order
        "aceria del ecuador c.a.",  # dotted where the registry has none
        " aceria,  adelca ",
        "1790004724001 ",
    ],
)
async def test_search_companias_matches_every_word_in_any_order(httpx_mock, query):
    httpx_mock.add_response(url=supercias_client._EXCEL_URL, content=_build_xlsx())

    result = await supercias_client.search_companias(query=query, provincia="Guayas ")

    assert [c["expediente"] for c in result["companias"]] == ["2"]
    assert (await supercias_client.search_companias(query="aceria tropicales"))["total"] == 0


async def test_search_companias_lists_the_typed_phrase_first(httpx_mock):
    # Both names carry "a" and "ad"; only the second has them as typed.
    httpx_mock.add_response(url=supercias_client._EXCEL_URL, content=_build_xlsx())

    result = await supercias_client.search_companias(query="ecuador ca", limit=1)
    assert result["companias"][0]["expediente"] == "2"
    both = await supercias_client.search_companias(query="a e")
    assert [c["expediente"] for c in both["companias"]] == ["1", "2"]
    both = await supercias_client.search_companias(query="a ad")
    assert both["total"] == 2
    assert both["companias"][0]["expediente"] == "2"


@pytest.mark.parametrize(
    "query", ["advanced ecuador cia ltda", "ecuador advanced", "0993226475001 "]
)
async def test_search_auditores_matches_every_word_in_any_order(httpx_mock, query):
    httpx_mock.add_response(
        url=supercias_client._AUDITORES_EXCEL_URL, content=_build_auditores_xlsx()
    )

    result = await supercias_client.search_auditores(query=query, provincia=" guayas")
    assert [a["identificacion"] for a in result["auditores"]] == ["0993226475001"]
