from mcp.server.mcpserver import MCPServer

from helpers.sources import ckan_client
from tools.query_resource_data import register_query_resource_data_tool


async def test_a_page_cut_by_size_says_so_and_gives_the_next_offset(monkeypatch):
    async def fake_search(**kwargs):
        records = [{"_id": i, "id": i, "t": "x" * 50} for i in range(kwargs["limit"])]
        return {"records": records, "fields": [{"id": "id"}, {"id": "t"}], "total": 900}

    monkeypatch.setattr(ckan_client, "datastore_search", fake_search)
    monkeypatch.setenv("ECUADOR_MCP_MAX_RESPONSE_BYTES", "3000")
    server = MCPServer("test")
    register_query_resource_data_tool(server)

    result = await server.call_tool(
        "query_resource_data", {"resource_id": "r", "rows": 100, "offset": 200}
    )
    data, text = result.structured_content, result.content[0].text

    kept = len(data["records"])
    assert 1 < kept < 100
    assert data["rows"] == kept
    assert data["metadatos"]["paginacion"]["siguiente"] == {"offset": 200 + kept}
    assert f"Mostrando: {kept} (offset=200)" in text
    assert f"seguir con offset={200 + kept}" in text
