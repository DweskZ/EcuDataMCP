from mcp.server.mcpserver import MCPServer

from helpers.sources import ckan_client
from tools.search_datasets import register_search_datasets_tool


async def _text(monkeypatch, total: int, page: int) -> str:
    async def fake_search_datasets(**kwargs):
        return {"count": total, "results": []}

    monkeypatch.setattr(ckan_client, "search_datasets", fake_search_datasets)
    mcp = MCPServer("test")
    register_search_datasets_tool(mcp)
    fn = mcp._tool_manager.get_tool("search_datasets").fn
    return (await fn(query="salud", page=page)).content[0].text


async def test_a_page_past_the_end_states_the_total(monkeypatch):
    text = await _text(monkeypatch, total=50, page=4)

    assert text == "No hay datasets en la página 4 para: 'salud' (hay 50 en total)."


async def test_no_matches_is_still_an_empty_result(monkeypatch):
    text = await _text(monkeypatch, total=0, page=1)

    assert text == "No se encontraron datasets para: 'salud'"
