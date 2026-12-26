import pytest
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from helpers.sources import bce_series_client
from tools.bce_paginas import register_bce_paginas_tools

_DEUDA_URL = "https://contenido.bce.fin.ec/serie-historica-deuda-externa/"
# Shape seen live 2026-12-26: the title sits outside the "Abrir" link.
_DEUDA_HTML = """<div class="bce-extra-title">Saldos de la Deuda Externa (1938 - 1961)</div>
<a class="bce-open" href="/documentos/SectorExterno/SaldosDeuda1938-1961.xlsx"> Abrir </a>
<a href="/otra-pagina/">Abrir</a>"""


@pytest.fixture(autouse=True)
def clear_cache():
    bce_series_client._archivos_cache.clear()
    yield
    bce_series_client._archivos_cache.clear()


def _tool(name: str):
    mcp = MCPServer("test")
    register_bce_paginas_tools(mcp)
    return mcp._tool_manager.get_tool(name).fn


@pytest.mark.asyncio
async def test_search_matches_words_and_shows_coverage():
    result = await _tool("search_bce_paginas")(catalogo="series", query="deuda historicos")

    assert [p["pagina_id"] for p in result.structured_content["paginas"]] == [
        "serie-historica-deuda-externa"
    ]
    assert "anual 1938-1961" in result.content[0].text


@pytest.mark.asyncio
async def test_archivos_named_after_the_file_when_the_link_says_abrir(httpx_mock):
    httpx_mock.add_response(url=_DEUDA_URL, html=_DEUDA_HTML)

    result = await _tool("get_bce_pagina_archivos")(
        catalogo="series", pagina_id="serie-historica-deuda-externa"
    )

    assert result.structured_content["archivos"] == [
        {
            "titulo": "SaldosDeuda1938-1961.xlsx",
            "formato": "XLSX",
            "url": "https://contenido.bce.fin.ec/documentos/SectorExterno/SaldosDeuda1938-1961.xlsx",
        }
    ]
    assert "Cobertura: anual 1938-1961" in result.content[0].text


@pytest.mark.asyncio
async def test_page_without_files_is_an_error(httpx_mock):
    httpx_mock.add_response(url=_DEUDA_URL, html="<html><body>En mantenimiento</body></html>")

    with pytest.raises(ToolError, match="sin enlaces a archivos"):
        await _tool("get_bce_pagina_archivos")(
            catalogo="series", pagina_id="serie-historica-deuda-externa"
        )
