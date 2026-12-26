import httpx
import pytest
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

import tools.preview_resource_data as preview_resource_data_module
from helpers.preview_dispatch import PREVIEW_DISPATCH
from helpers.safe_download import UnsafeUrlError
from helpers.sources import ckan_client
from tools.preview_resource_data import (
    classify_from_content_type,
    classify_resource_format,
    register_preview_resource_data_tool,
)


def _make_tool():
    mcp = MCPServer("test")
    register_preview_resource_data_tool(mcp)
    return mcp._tool_manager.get_tool("preview_resource_data").fn


# -- classify_resource_format ------------------------------------------------


def test_classify_by_extension_wins_over_conflicting_declared_format():
    # Real case found during e2e verification: SRI declares CSV in CKAN but
    # actually serves the resource as .tar.gz.
    assert classify_resource_format("CSV", "https://x/sri_activos_2025.tar.gz") == "TARGZ"
    # Real case found during e2e verification: MPCEIP declares CSV in CKAN
    # but the resource is actually .xlsx.
    assert classify_resource_format("CSV", "https://x/precios_cacao.xlsx") == "XLSX"


def test_classify_rar_by_extension_even_if_declared_csv():
    assert classify_resource_format("CSV", "https://x/archivo.rar") == "RAR"


def test_classify_falls_back_to_declared_format_without_recognizable_extension():
    assert classify_resource_format("RAR", "https://x/download?id=123") == "RAR"
    assert classify_resource_format("ZIP", "https://x/download?id=123") == "ZIP"
    assert classify_resource_format("XLS", "https://x/download?id=123") == "XLS"
    assert classify_resource_format("JSON", "https://x/download?id=123") == "JSON"
    assert classify_resource_format("CSV", "https://x/download?id=123") == "CSV"
    # No format declared and no recognizable extension: same "assume CSV"
    # default the tool has always used (empty format is treated as CSV).
    assert classify_resource_format("", "https://x/download?id=123") == "CSV"
    assert classify_resource_format("7Z", "https://x/download?id=123") == "UNKNOWN"


def test_classify_zip_by_extension_even_if_declared_csv():
    assert classify_resource_format("CSV", "https://x/archivo.zip") == "ZIP"


def test_classify_ignores_query_string_and_fragment():
    # Only the path carries the extension; `.zip?token=x` used to miss.
    assert classify_resource_format("CSV", "https://x/archivo.zip?token=x") == "ZIP"
    assert classify_resource_format("", "https://x/datos.xlsx?download=1#hoja") == "XLSX"
    assert classify_resource_format("CSV", "https://x/d?file=archivo.zip") == "CSV"


def test_classify_plain_csv():
    assert classify_resource_format("CSV", "https://x/datos.csv") == "CSV"
    assert classify_resource_format("", "https://x/datos.csv") == "CSV"


def test_classify_legacy_xls_distinct_from_xlsx():
    assert classify_resource_format("", "https://x/reporte.xls") == "XLS"
    assert classify_resource_format("", "https://x/reporte.xlsx") == "XLSX"


def test_classify_xlsb_by_extension_even_if_declared_csv():
    # Real case: Registro Civil's "Defunciones Generales" is declared
    # nothing useful by the page it's linked from, but the URL and the
    # server's own Content-Type both agree it's .xlsb.
    assert classify_resource_format("CSV", "https://x/defunciones.xlsb") == "XLSB"
    assert classify_resource_format("XLSB", "https://x/download?id=123") == "XLSB"


def test_classify_ods_by_extension_even_if_declared_csv():
    assert classify_resource_format("CSV", "https://x/reporte.ods") == "ODS"
    assert classify_resource_format("ODS", "https://x/download?id=123") == "ODS"


def test_classify_json_and_geojson():
    assert classify_resource_format("", "https://x/datos.json") == "JSON"
    assert classify_resource_format("", "https://x/mapa.geojson") == "JSON"


# -- classify_from_content_type ----------------------------------------------


def test_classify_from_content_type_strips_charset_param():
    assert classify_from_content_type("text/csv; charset=utf-8") == "CSV"


def test_classify_from_content_type_maps_common_mimes():
    assert classify_from_content_type("application/json") == "JSON"
    assert classify_from_content_type("application/zip") == "ZIP"
    assert classify_from_content_type("application/gzip") == "TARGZ"
    assert (
        classify_from_content_type(
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        )
        == "XLSX"
    )
    assert classify_from_content_type("application/vnd.ms-excel") == "XLS"
    # Real header confirmed live against Registro Civil's defunciones.xlsb.
    assert (
        classify_from_content_type("application/vnd.ms-excel.sheet.binary.macroEnabled.12")
        == "XLSB"
    )
    assert classify_from_content_type("application/vnd.oasis.opendocument.spreadsheet") == "ODS"


def test_classify_from_content_type_unknown_or_missing():
    assert classify_from_content_type("application/octet-stream") == "UNKNOWN"
    assert classify_from_content_type(None) == "UNKNOWN"
    assert classify_from_content_type("") == "UNKNOWN"


# -- dispatch through the tool ------------------------------------------------


async def test_sri_tar_gz_declared_csv_is_routed_to_targz_parser(monkeypatch):
    async def fake_get_resource(resource_id, source="nacional", session=None):
        return {
            "url": "https://sri.example/sri_activos_2025.tar.gz",
            "format": "CSV",
            "name": "SRI activos",
        }

    calls = []

    async def fake_preview_targz(url, max_rows=20, session=None):
        calls.append(url)
        return {
            "headers": ["ruc", "total"],
            "rows": [["1234567890001", "100"]],
            "total_rows_in_preview": 1,
            "format": "tar_gz",
            "member_name": "sri_activos_2025.csv",
        }

    async def fail_preview_csv(*args, **kwargs):
        raise AssertionError("preview_csv should not be called for a .tar.gz resource")

    monkeypatch.setattr(ckan_client, "get_resource", fake_get_resource)
    monkeypatch.setitem(PREVIEW_DISPATCH, "TARGZ", fake_preview_targz)
    monkeypatch.setitem(PREVIEW_DISPATCH, "CSV", fail_preview_csv)

    tool = _make_tool()
    result = await tool(resource_id="abc123", format="json")
    payload = result.structured_content
    assert payload["headers"] == ["ruc", "total"]
    assert payload["member_name"] == "sri_activos_2025.csv"
    assert calls == ["https://sri.example/sri_activos_2025.tar.gz"]


async def test_zip_declared_csv_is_routed_to_zip_parser(monkeypatch):
    async def fake_get_resource(resource_id, source="nacional", session=None):
        return {
            "url": "https://x/precios_cacao.zip",
            "format": "CSV",
            "name": "Precios cacao",
        }

    calls = []

    async def fake_preview_zip(url, max_rows=20, session=None):
        calls.append(url)
        return {
            "headers": ["producto", "precio"],
            "rows": [["cacao", "174.77"]],
            "total_rows_in_preview": 1,
            "format": "zip",
            "member_name": "precios_cacao.csv",
        }

    async def fail_preview_csv(*args, **kwargs):
        raise AssertionError("preview_csv should not be called for a .zip resource")

    monkeypatch.setattr(ckan_client, "get_resource", fake_get_resource)
    monkeypatch.setitem(PREVIEW_DISPATCH, "ZIP", fake_preview_zip)
    monkeypatch.setitem(PREVIEW_DISPATCH, "CSV", fail_preview_csv)

    tool = _make_tool()
    result = await tool(resource_id="abc123", format="json")
    payload = result.structured_content
    assert payload["headers"] == ["producto", "precio"]
    assert payload["member_name"] == "precios_cacao.csv"
    assert calls == ["https://x/precios_cacao.zip"]


async def test_mpceip_xlsx_declared_csv_is_routed_to_xlsx_parser(monkeypatch):
    async def fake_get_resource(resource_id, source="nacional", session=None):
        return {
            "url": "https://mpceip.example/precios_cacao.xlsx",
            "format": "CSV",
            "name": "Precios cacao",
        }

    calls = []

    async def fake_preview_xlsx(url, max_rows=20, session=None):
        calls.append(url)
        return {
            "headers": ["producto", "precio"],
            "rows": [["cacao", "174.77"]],
            "total_rows_in_preview": 1,
        }

    async def fail_preview_csv(*args, **kwargs):
        raise AssertionError("preview_csv should not be called for a .xlsx resource")

    monkeypatch.setattr(ckan_client, "get_resource", fake_get_resource)
    monkeypatch.setitem(PREVIEW_DISPATCH, "XLSX", fake_preview_xlsx)
    monkeypatch.setitem(PREVIEW_DISPATCH, "CSV", fail_preview_csv)

    tool = _make_tool()
    result = await tool(resource_id="abc123", format="json")
    payload = result.structured_content
    assert payload["headers"] == ["producto", "precio"]
    assert calls == ["https://mpceip.example/precios_cacao.xlsx"]


async def test_rar_message_does_not_overclaim_unrar_requirement(monkeypatch):
    async def fake_get_resource(resource_id, source="nacional", session=None):
        return {"url": "https://x/archivo.rar", "format": "RAR", "name": "Archivo"}

    monkeypatch.setattr(ckan_client, "get_resource", fake_get_resource)

    tool = _make_tool()
    result = await tool(resource_id="abc123", format="text")
    text = result.content[0].text
    assert "unrar" not in text
    assert "download_resource('abc123', format=\"json\")" in text


async def test_xls_is_routed_to_xls_parser(monkeypatch):
    async def fake_get_resource(resource_id, source="nacional", session=None):
        return {"url": "https://x/reporte.xls", "format": "XLS", "name": "Reporte"}

    calls = []

    async def fake_preview_xls(url, max_rows=20, session=None):
        calls.append(url)
        return {
            "headers": ["producto", "precio"],
            "rows": [["cacao", "174.77"]],
            "total_rows_in_preview": 1,
            "format": "xls",
        }

    async def fail_preview_csv(*args, **kwargs):
        raise AssertionError("preview_csv should not be called for a .xls resource")

    monkeypatch.setattr(ckan_client, "get_resource", fake_get_resource)
    monkeypatch.setitem(PREVIEW_DISPATCH, "XLS", fake_preview_xls)
    monkeypatch.setitem(PREVIEW_DISPATCH, "CSV", fail_preview_csv)

    tool = _make_tool()
    result = await tool(resource_id="abc123", format="json")
    payload = result.structured_content
    assert payload["headers"] == ["producto", "precio"]
    assert calls == ["https://x/reporte.xls"]


async def test_xlsb_is_routed_to_xlsb_parser(monkeypatch):
    async def fake_get_resource(resource_id, source="nacional", session=None):
        return {
            "url": "https://x/defunciones.xlsb",
            "format": "",
            "name": "Defunciones Generales",
        }

    calls = []

    async def fake_preview_xlsb(url, max_rows=20, session=None):
        calls.append(url)
        return {
            "headers": ["provincia", "canton"],
            "rows": [["GUAYAS", "PEDRO CARBO"]],
            "total_rows_in_preview": 1,
            "format": "xlsb",
        }

    async def fail_preview_csv(*args, **kwargs):
        raise AssertionError("preview_csv should not be called for a .xlsb resource")

    monkeypatch.setattr(ckan_client, "get_resource", fake_get_resource)
    monkeypatch.setitem(PREVIEW_DISPATCH, "XLSB", fake_preview_xlsb)
    monkeypatch.setitem(PREVIEW_DISPATCH, "CSV", fail_preview_csv)

    tool = _make_tool()
    result = await tool(resource_id="abc123", format="json")
    payload = result.structured_content
    assert payload["headers"] == ["provincia", "canton"]
    assert calls == ["https://x/defunciones.xlsb"]


async def test_ods_is_routed_to_ods_parser(monkeypatch):
    async def fake_get_resource(resource_id, source="nacional", session=None):
        return {"url": "https://x/reporte.ods", "format": "ODS", "name": "Reporte"}

    calls = []

    async def fake_preview_ods(url, max_rows=20, session=None):
        calls.append(url)
        return {
            "headers": ["producto", "precio"],
            "rows": [["cacao", "174.77"]],
            "total_rows_in_preview": 1,
            "format": "ods",
        }

    async def fail_preview_csv(*args, **kwargs):
        raise AssertionError("preview_csv should not be called for a .ods resource")

    monkeypatch.setattr(ckan_client, "get_resource", fake_get_resource)
    monkeypatch.setitem(PREVIEW_DISPATCH, "ODS", fake_preview_ods)
    monkeypatch.setitem(PREVIEW_DISPATCH, "CSV", fail_preview_csv)

    tool = _make_tool()
    result = await tool(resource_id="abc123", format="json")
    payload = result.structured_content
    assert payload["headers"] == ["producto", "precio"]
    assert calls == ["https://x/reporte.ods"]


async def test_resource_not_found_returns_error(monkeypatch):
    async def fake_get_resource(resource_id, source="nacional", session=None):
        request = httpx.Request("GET", "https://x/resource_show")
        response = httpx.Response(404, request=request)
        raise httpx.HTTPStatusError("not found", request=request, response=response)

    monkeypatch.setattr(ckan_client, "get_resource", fake_get_resource)

    tool = _make_tool()
    with pytest.raises(ToolError, match="no encontrado"):
        await tool(resource_id="missing", format="json")


async def test_resource_without_url_returns_error(monkeypatch):
    async def fake_get_resource(resource_id, source="nacional", session=None):
        return {"format": "CSV", "name": "Sin URL"}

    monkeypatch.setattr(ckan_client, "get_resource", fake_get_resource)

    tool = _make_tool()
    with pytest.raises(ToolError, match="no tiene URL de descarga"):
        await tool(resource_id="abc123", format="json")


# -- extensionless resource: content-type sniffing fallback ------------------


async def test_extensionless_resource_is_routed_via_sniffed_content_type(monkeypatch):
    async def fake_get_resource(resource_id, source="nacional", session=None):
        return {
            "url": "https://x/download?id=123",
            "format": "PDF",
            "name": "Sin extension",
        }

    async def fake_sniff_content_type(url, session=None):
        return "text/csv; charset=utf-8"

    calls = []

    async def fake_preview_csv(url, max_rows=20, session=None):
        calls.append(url)
        return {
            "headers": ["a", "b"],
            "rows": [["1", "2"]],
            "total_rows_in_preview": 1,
            "format": "csv",
        }

    monkeypatch.setattr(ckan_client, "get_resource", fake_get_resource)
    monkeypatch.setattr(preview_resource_data_module, "sniff_content_type", fake_sniff_content_type)
    monkeypatch.setitem(PREVIEW_DISPATCH, "CSV", fake_preview_csv)

    tool = _make_tool()
    result = await tool(resource_id="abc123", format="json")
    payload = result.structured_content
    assert payload["headers"] == ["a", "b"]
    assert payload["sniffed_content_type"] is True
    assert calls == ["https://x/download?id=123"]


async def test_extensionless_resource_falls_back_when_sniff_is_inconclusive(monkeypatch):
    async def fake_get_resource(resource_id, source="nacional", session=None):
        return {
            "url": "https://x/download?id=123",
            "format": "PDF",
            "name": "Sin extension",
        }

    async def fake_sniff_content_type(url, session=None):
        return "application/octet-stream"

    monkeypatch.setattr(ckan_client, "get_resource", fake_get_resource)
    monkeypatch.setattr(preview_resource_data_module, "sniff_content_type", fake_sniff_content_type)

    tool = _make_tool()
    result = await tool(resource_id="abc123", format="json")
    payload = result.structured_content
    assert payload["error"] == "formato_no_soportado"


async def test_unsafe_url_error_hides_resolved_ip_from_client(monkeypatch):
    # The SSRF guard's own message names the private IP the host resolved
    # to; that belongs in the server log, not in the tool error.
    async def fake_get_resource(resource_id, source="nacional", session=None):
        return {"url": "https://interno.example/datos.csv", "format": "CSV", "name": "x"}

    async def fake_preview_csv(url, max_rows=20, session=None):
        raise UnsafeUrlError(
            "El host 'interno.example' resuelve a una IP no pública (10.0.0.7); descarga rechazada"
        )

    monkeypatch.setattr(ckan_client, "get_resource", fake_get_resource)
    monkeypatch.setitem(PREVIEW_DISPATCH, "CSV", fake_preview_csv)

    tool = _make_tool()
    with pytest.raises(ToolError) as excinfo:
        await tool(resource_id="abc123", format="json")

    assert str(excinfo.value) == "URL rechazada por seguridad: el destino no es público"
    assert "10.0.0.7" not in str(excinfo.value)


async def test_other_sheets_and_files_are_disclosed_in_the_text(monkeypatch):
    async def fake_get_resource(resource_id, source="nacional", session=None):
        return {"url": "https://x/libro.xlsx", "format": "XLSX", "name": "Libro"}

    async def fake_preview(url, max_rows=20, session=None):
        return {
            "headers": ["a"],
            "rows": [["1"]],
            "total_rows_in_preview": 1,
            "sheet": "2023",
            "sheets": ["2023", "2024"],
            "other_members": ["otro.csv"],
        }

    monkeypatch.setattr(ckan_client, "get_resource", fake_get_resource)
    monkeypatch.setitem(PREVIEW_DISPATCH, "XLSX", fake_preview)

    result = await _make_tool()(resource_id="abc123")
    text = result.content[0].text

    assert result.structured_content["sheets"] == ["2023", "2024"]
    assert "El libro tiene 2 hojas y esta es solo una: 2023; 2024" in text
    assert "1 archivo(s) de datos más, que no se muestran: otro.csv" in text


async def test_the_text_names_the_json_list_shown_and_the_cut_cells(monkeypatch, httpx_mock):
    async def fake_get_resource(resource_id, source="nacional", session=None):
        return {"url": "https://www.datosabiertos.gob.ec/api.json", "format": "JSON", "name": "API"}

    monkeypatch.setattr(ckan_client, "get_resource", fake_get_resource)
    httpx_mock.add_response(json={"total": 900, "data": [{"id": 1, "texto": "a" * 300}] * 2})

    result = await _make_tool()(resource_id="abc123")
    text = result.content[0].text

    assert "Lista mostrada: 'data' (otras claves del JSON: total=900)" in text
    assert "Registros totales (en archivo): 2" in text
    assert "celdas recortadas" in text
    assert result.structured_content["cut_columns"] == ["texto"]
