import ast

import httpx
import pytest
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

import tools.get_download_script as module
from helpers.sources import ckan_client
from tools.get_download_script import (
    build_python_script,
    build_r_script,
    register_get_download_script_tool,
)

ZIP_URL = "https://appscvsmovil.supercias.gob.ec/portal/balances_2014_2.zip"


def _make_tool():
    mcp = MCPServer("test")
    register_get_download_script_tool(mcp)
    return mcp._tool_manager.get_tool("get_download_script").fn


def _mock_zip(monkeypatch, names, total=40_000_000):
    calls = []

    async def fake_list(url, session=None):
        calls.append(url)
        return {
            "url": url,
            "total_size_bytes": total,
            "total_entries": len(names),
            "members": [
                {
                    "name": n,
                    "uncompressed_size": 82_000_000,
                    "compressed_size": 1,
                    "compression": "deflate",
                    "is_dir": n.endswith("/"),
                }
                for n in names
            ],
        }

    monkeypatch.setattr(module, "list_zip_contents", fake_list)
    return calls


def _mock_headers(monkeypatch, headers):
    async def fake_probe(url):
        return httpx.Headers(headers) if headers is not None else None

    monkeypatch.setattr(module, "probe_headers", fake_probe)


async def test_zip_picks_csv_over_readme_and_builds_r_script(monkeypatch):
    _mock_zip(monkeypatch, ["LEEME.txt", "balances_2014_2.csv"])
    tool = _make_tool()

    result = await tool(url=ZIP_URL, format="json")
    data = result.structured_content

    assert data["member"] == "balances_2014_2.csv"
    assert data["size_bytes"] == 40_000_000
    assert data["total_members"] == 2
    script = data["script"]
    assert 'download.file(file_url, file_path, mode = "wb")' in script
    assert "unzip(file_path, files = member, exdir = extract_dir)" in script
    assert "file.remove(file_path)" in script
    assert "balances_2014_2 <- read_delim(" in script
    assert "delim = file_delim," in script
    assert "options(timeout = 3600)" in script


async def test_python_script_is_valid_python(monkeypatch):
    _mock_zip(monkeypatch, ["balances_2014_2.csv"])
    tool = _make_tool()

    result = await tool(url=ZIP_URL, language="python", format="json")
    script = result.structured_content["script"]

    ast.parse(script)
    assert "archive.extract(member, extract_dir)" in script
    assert "pl.read_csv(" in script
    assert "file_path.unlink()" in script


async def test_member_not_in_zip_is_refused(monkeypatch):
    _mock_zip(monkeypatch, ["a.csv"])
    tool = _make_tool()

    with pytest.raises(ToolError, match="no está en el .zip"):
        await tool(url=ZIP_URL, member="b.csv")


async def test_zip_listing_failure_still_returns_a_script(monkeypatch):
    async def failing_list(url, session=None):
        raise ValueError("El servidor no admite HTTP Range")

    monkeypatch.setattr(module, "list_zip_contents", failing_list)
    _mock_headers(monkeypatch, {"content-length": "123456"})
    tool = _make_tool()

    result = await tool(url=ZIP_URL, format="json")
    data = result.structured_content

    assert data["listing_error"] == "El servidor no admite HTTP Range"
    assert data["size_bytes"] == 123456
    assert "unzip(file_path, exdir = extract_dir)" in data["script"]


async def test_resource_id_uses_ckan_url_and_direct_csv(monkeypatch):
    async def fake_get_resource(resource_id, source="nacional", session=None):
        return {"url": "https://datos.gob.ec/files/ventas.csv", "format": "CSV"}

    monkeypatch.setattr(ckan_client, "get_resource", fake_get_resource)
    _mock_headers(monkeypatch, {"content-length": "9000000"})
    tool = _make_tool()

    result = await tool(resource_id="abc", format="json")
    data = result.structured_content

    assert data["is_zip"] is False
    assert data["size_bytes"] == 9_000_000
    assert "unzip" not in data["script"]
    assert "ventas <- read_delim(" in data["script"]


async def test_extensionless_url_uses_content_type(monkeypatch):
    calls = _mock_zip(monkeypatch, ["datos.csv"])
    _mock_headers(monkeypatch, {"content-type": "application/zip"})
    tool = _make_tool()

    result = await tool(url="https://x.gob.ec/descargar?id=7", format="json")
    data = result.structured_content

    assert calls == ["https://x.gob.ec/descargar?id=7"]
    assert data["file_name"] == "descargar.zip"
    assert data["member"] == "datos.csv"


async def test_needs_exactly_one_of_url_or_resource_id():
    tool = _make_tool()
    with pytest.raises(ToolError):
        await tool()
    with pytest.raises(ToolError):
        await tool(url=ZIP_URL, resource_id="abc")


async def test_text_output_carries_the_script(monkeypatch):
    _mock_zip(monkeypatch, ["balances_2014_2.csv"])
    tool = _make_tool()

    result = await tool(url=ZIP_URL)
    text = result.content[0].text

    assert "```r" in text
    assert "<- se lee" in text


def test_names_with_quotes_are_escaped():
    script = build_python_script('https://x/a"b.zip', 'a"b.zip', ".zip", 'año "1".csv', None)
    ast.parse(script)
    assert "año" in script


def test_spreadsheet_and_other_files():
    r_sheet = build_r_script("https://x/r.xlsx", "r.xlsx", ".xlsx", None, 10)
    assert "library(readxl)" in r_sheet
    assert "r <- read_excel(file_path)" in r_sheet

    r_pdf = build_r_script("https://x/informe.pdf", "informe.pdf", ".pdf", None, 10)
    assert "read_" not in r_pdf
    assert "download.file" in r_pdf

    py_digit = build_python_script("https://x/2014.csv", "2014.csv", ".csv", None, 10)
    ast.parse(py_digit)
    assert "datos_2014 = pl.read_csv(" in py_digit
