import socket

import pytest
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from tools.read_pdf import register_read_pdf_tool


def _make_tool():
    mcp = MCPServer("test")
    register_read_pdf_tool(mcp)
    return mcp._tool_manager.get_tool("read_pdf").fn


def _fake_dns(monkeypatch):
    def _fake_getaddrinfo(host, port, *args, **kwargs):
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 0))]

    monkeypatch.setattr(socket, "getaddrinfo", _fake_getaddrinfo)


def _make_pdf(pages_text: list[str]) -> bytes:
    from fpdf import FPDF

    pdf = FPDF()
    for text in pages_text:
        pdf.add_page()
        pdf.set_font("Helvetica", size=14)
        pdf.cell(0, 10, text)
    return bytes(pdf.output())


async def test_read_pdf_returns_page_text_as_json(httpx_mock, monkeypatch):
    _fake_dns(monkeypatch)
    raw = _make_pdf(["Reglamento articulo 1", "Reglamento articulo 2"])
    url = "https://example.com/reglamento.pdf"
    httpx_mock.add_response(url=url, content=raw)

    tool = _make_tool()
    result = await tool(url=url, format="json")
    payload = result.structured_content

    assert payload["total_pages"] == 2
    assert payload["pages"][0]["text"] == "Reglamento articulo 1"
    assert payload["pages_capped"] is False


async def test_read_pdf_text_format_includes_page_markers(httpx_mock, monkeypatch):
    _fake_dns(monkeypatch)
    raw = _make_pdf(["Contenido de prueba"])
    url = "https://example.com/doc.pdf"
    httpx_mock.add_response(url=url, content=raw)

    tool = _make_tool()
    result = await tool(url=url, format="text")
    text = result.content[0].text

    assert "Página 1" in text
    assert "Contenido de prueba" in text


async def test_read_pdf_invalid_page_range_returns_actionable_error(httpx_mock, monkeypatch):
    _fake_dns(monkeypatch)
    raw = _make_pdf(["Una pagina"])
    url = "https://example.com/x.pdf"
    httpx_mock.add_response(url=url, content=raw)

    tool = _make_tool()
    with pytest.raises(ToolError, match="Rango de páginas inválido"):
        await tool(url=url, pages="abc", format="json")


async def test_read_pdf_corrupt_file_returns_actionable_error(httpx_mock, monkeypatch):
    _fake_dns(monkeypatch)
    url = "https://example.com/corrupto.pdf"
    httpx_mock.add_response(url=url, content=b"esto no es un pdf")

    tool = _make_tool()
    with pytest.raises(ToolError, match="no se pudo leer como PDF"):
        await tool(url=url, format="json")


async def test_read_pdf_no_extractable_text_gives_ocr_hint(httpx_mock, monkeypatch):
    _fake_dns(monkeypatch)
    import io

    from pypdf import PdfWriter

    writer = PdfWriter()
    writer.add_blank_page(width=200, height=200)
    buf = io.BytesIO()
    writer.write(buf)
    url = "https://example.com/escaneo.pdf"
    httpx_mock.add_response(url=url, content=buf.getvalue())

    tool = _make_tool()
    result = await tool(url=url, format="json")
    payload = result.structured_content

    assert payload["error"] == "sin_texto_extraible"


async def test_a_page_past_the_end_is_not_reported_as_a_scan(httpx_mock, monkeypatch):
    _fake_dns(monkeypatch)
    url = "https://example.com/tres.pdf"
    httpx_mock.add_response(url=url, content=_make_pdf(["uno", "dos", "tres"]))

    with pytest.raises(ToolError, match="tiene 3 página"):
        await _make_tool()(url=url, pages="50")


async def test_a_search_in_a_scan_is_not_reported_as_no_matches(httpx_mock, monkeypatch):
    _fake_dns(monkeypatch)
    url = "https://example.com/escaneo.pdf"
    httpx_mock.add_response(url=url, content=_make_pdf(["", ""]))

    result = await _make_tool()(url=url, query="pensión")

    assert result.structured_content["error"] == "sin_texto_extraible"
    assert "no tienen texto extraíble" in result.content[0].text
