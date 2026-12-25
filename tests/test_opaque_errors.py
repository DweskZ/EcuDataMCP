"""Failures that reached the client as "Error executing tool X" with no cause.

The MCP library only forwards the text of a ToolError, so an exception type a
tool does not expect loses its message.
"""

import httpx
import pytest
from mcp.server.mcpserver import MCPServer

from helpers import tabular
from helpers.preview_dispatch import PREVIEW_DISPATCH, preview_by_kind
from helpers.sources import ckan_client
from tools.detect_series_pattern import register_detect_series_pattern_tool
from tools.get_download_script import register_get_download_script_tool
from tools.investigate_dataset import register_investigate_dataset_tool

_ERROR_PAGE = b"<html><body>Servicio no disponible</body></html>"


@pytest.fixture
def error_page_as_file(monkeypatch):
    async def fake_download(url, *args, **kwargs):
        return _ERROR_PAGE, False

    monkeypatch.setattr(tabular, "download_bytes", fake_download)


@pytest.mark.parametrize("kind", ["XLS", "XLSX", "XLSB", "ODS", "TARGZ"])
async def test_an_error_page_in_place_of_a_workbook_is_a_value_error(error_page_as_file, kind):
    assert kind in PREVIEW_DISPATCH
    with pytest.raises(ValueError, match=f"no se pudo leer como {kind}"):
        await preview_by_kind(kind, "https://example.com/x", 5)


async def test_tools_say_which_file_could_not_be_read(error_page_as_file, monkeypatch):
    resource = {
        "id": "r1",
        "name": "Ventas 2024",
        "format": "XLSX",
        "url": "https://example.com/ventas.xlsx",
    }

    async def fake_search(**kwargs):
        return {"count": 1, "results": [{"id": "d1"}]}

    async def fake_dataset(*args, **kwargs):
        return {"id": "d1", "name": "ventas", "title": "Ventas", "resources": [resource]}

    async def fake_resource(*args, **kwargs):
        return resource

    monkeypatch.setattr(ckan_client, "search_datasets", fake_search)
    monkeypatch.setattr(ckan_client, "get_dataset", fake_dataset)
    monkeypatch.setattr(ckan_client, "get_resource", fake_resource)
    server = MCPServer("test")
    register_investigate_dataset_tool(server)
    register_detect_series_pattern_tool(server)

    with pytest.raises(Exception, match="'Ventas 2024'.*no se pudo leer como XLSX"):
        await server.call_tool("investigate_dataset", {"query": "ventas"})
    with pytest.raises(Exception, match="recurso_nuevo_no_legible: no se pudo leer como XLSX"):
        await server.call_tool(
            "detect_series_pattern",
            {"dataset_id": "d1", "resource_id_new": "a", "resource_id_old": "b"},
        )


async def test_download_script_reports_a_portal_refusal(httpx_mock):
    httpx_mock.add_response(status_code=403)
    server = MCPServer("test")
    register_get_download_script_tool(server)

    with pytest.raises(Exception, match=r"metadata del recurso: .*\(403\)"):
        await server.call_tool("get_download_script", {"resource_id": "r1"})


async def test_an_empty_html_answer_from_ckan_is_named(httpx_mock):
    # data.iadb.org, 2026-12-25: HTTP 202, text/html, no body.
    httpx_mock.add_response(
        status_code=202, headers={"content-type": "text/html; charset=UTF-8"}, content=b""
    )
    with pytest.raises(RuntimeError, match="data.iadb.org respondió HTTP 202 sin JSON"):
        await ckan_client.list_organizations(source="iadb")
    assert httpx.URL(str(httpx_mock.get_requests()[0].url)).params["all_fields"] == "true"
