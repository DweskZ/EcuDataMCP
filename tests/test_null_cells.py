"""A null in the source is an empty cell, not the word "None"."""

import json

import pytest
from mcp.server.mcpserver import MCPServer

from helpers import tabular
from helpers.cache import TtlCache
from helpers.sources import ckan_client, sgr_client
from tools.query_resource_data import register_query_resource_data_tool


@pytest.mark.parametrize(
    ("payload", "rows"),
    [
        ([{"canton": "Loja", "valor": None}, {"valor": 0}], [["Loja", ""], ["", "0"]]),
        ({"total": 3, "siguiente": None}, [["total", "3"], ["siguiente", ""]]),
        (
            {"features": [{"id": None, "geometry": None, "properties": {}}]},
            [["", "", "{}"]],
        ),
    ],
)
async def test_json_preview(monkeypatch, payload, rows):
    async def fake_download(url, *args, **kwargs):
        return json.dumps(payload).encode(), False

    monkeypatch.setattr(tabular, "download_bytes", fake_download)

    assert (await tabular.preview_json("https://example.com/x.json"))["rows"] == rows


async def test_datastore_table(monkeypatch):
    async def fake_search(**kwargs):
        return {
            "records": [{"_id": 1, "canton": "Loja", "valor": None, "casos": 0}],
            "fields": [{"id": "canton"}, {"id": "valor"}, {"id": "casos"}],
            "total": 1,
        }

    monkeypatch.setattr(ckan_client, "datastore_search", fake_search)
    server = MCPServer("test")
    register_query_resource_data_tool(server)

    result = await server.call_tool("query_resource_data", {"resource_id": "r"})

    assert result.structured_content["records"] == [{"canton": "Loja", "valor": None, "casos": 0}]
    row = next(line for line in result.content[0].text.splitlines() if "Loja" in line)
    assert "None" not in row and "0" in row


async def test_sgr_events_without_a_date_go_last(monkeypatch):
    def event(object_id, fecha):
        return {
            "attributes": {
                "OBJECTID": object_id,
                "Evento": "Inundación",
                "Causa": None,
                "EstadoDelEvento": "Cierre",
                "FechaDelEvento": fecha,
            }
        }

    async def fake_layer_url():
        return "https://example.test/COE2/MapServer/0"

    async def fake_get_json(url, params=None):
        return {"features": [event(1, 1767225600000), event(2, None), event(3, 1769904000000)]}

    monkeypatch.setattr(sgr_client, "_coe2_layer_url", fake_layer_url)
    monkeypatch.setattr(sgr_client, "_get_json", fake_get_json)
    monkeypatch.setattr(sgr_client, "_events_cache", TtlCache(ttl_seconds=60))

    result = await sgr_client.list_risk_events()

    assert [e["OBJECTID"] for e in result["events"]] == [3, 1, 2]
    assert (await sgr_client.list_risk_events(query="none"))["total"] == 0
