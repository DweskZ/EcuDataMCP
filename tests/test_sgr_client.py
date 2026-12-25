import pytest

from helpers.cache import TtlCache
from helpers.sources import sgr_client


@pytest.mark.asyncio
async def test_list_risk_events_filters(monkeypatch):
    sample = [
        {
            "attributes": {
                "OBJECTID": 1,
                "Provincia": "PICHINCHA",
                "Canton": "QUITO",
                "Parroquia": "CENTRO",
                "Evento": "Deslizamiento",
                "EstadoDelEvento": "Seguimiento",
                "FechaDelEvento": "2025-01-02",
                "DescripcionGeneralDeEvento": "Deslizamiento por lluvias",
            }
        },
        {
            "attributes": {
                "OBJECTID": 2,
                "Provincia": "GUAYAS",
                "Canton": "GUAYAQUIL",
                "Parroquia": "X",
                "Evento": "Inundación",
                "EstadoDelEvento": "Cierre",
                "FechaDelEvento": "2025-01-01",
                "DescripcionGeneralDeEvento": "Inundación urbana",
            }
        },
    ]

    async def fake_layer_url() -> str:
        return "https://example.test/COE2/MapServer/0"

    async def fake_get_json(url: str, params=None):
        assert url.endswith("/query")
        return {"features": sample}

    monkeypatch.setattr(sgr_client, "_coe2_layer_url", fake_layer_url)
    monkeypatch.setattr(sgr_client, "_get_json", fake_get_json)
    monkeypatch.setattr(sgr_client, "_events_cache", TtlCache(ttl_seconds=60))

    result = await sgr_client.list_risk_events(provincia="Pichincha", estado="Seguimiento")
    assert result["total"] == 1
    assert result["events"][0]["Canton"] == "QUITO"


@pytest.mark.asyncio
async def test_sgr_arcgis_error_body_raises(httpx_mock):

    httpx_mock.add_response(
        url="https://example.test/q", json={"error": {"code": 400, "message": "bad"}}
    )

    with pytest.raises(RuntimeError, match="SGR"):
        await sgr_client._get_json("https://example.test/q")


def test_sgr_object_id_sorts_numerically():

    assert sgr_client._object_id({"OBJECTID": "10"}) > sgr_client._object_id({"OBJECTID": "9"})
    assert sgr_client._object_id({}) == 0


def _event(object_id: int) -> dict:
    return {
        "attributes": {
            "OBJECTID": object_id,
            "Provincia": "GUAYAS",
            "Evento": "Inundación",
            "EstadoDelEvento": "Cierre",
        }
    }


@pytest.fixture
def coe2(monkeypatch):
    """Serve COE2 pages by resultOffset; an unknown offset is an ArcGIS error."""
    pages: dict[int, dict] = {}

    async def fake_layer_url() -> str:
        return "https://example.test/COE2/MapServer/0"

    async def fake_get_json(url: str, params=None):
        offset = params.get("resultOffset", 0)
        if offset not in pages:
            raise RuntimeError("Pagination is not supported")
        return pages[offset]

    monkeypatch.setattr(sgr_client, "_coe2_layer_url", fake_layer_url)
    monkeypatch.setattr(sgr_client, "_get_json", fake_get_json)
    monkeypatch.setattr(sgr_client, "_events_cache", TtlCache(ttl_seconds=60))
    return pages


async def test_events_past_the_transfer_limit_are_paged(coe2):
    coe2[0] = {"features": [_event(1), _event(2)], "exceededTransferLimit": True}
    coe2[2] = {"features": [_event(3)]}

    result = await sgr_client.list_risk_events()

    assert result["total"] == 3
    assert result["events"][0]["OBJECTID"] == 3
    assert "aviso" not in result


@pytest.mark.parametrize("second", [None, {"features": [_event(1), _event(2)]}])
async def test_a_cut_list_that_cannot_be_paged_is_declared(coe2, second):
    from mcp.server.mcpserver import MCPServer

    from tools.search_eventos_riesgo import register_search_eventos_riesgo_tool

    coe2[0] = {"features": [_event(1), _event(2)], "exceededTransferLimit": True}
    if second:
        coe2[2] = second
    server = MCPServer("test")
    register_search_eventos_riesgo_tool(server)

    for args in ({}, {"provincia": "Loja"}):
        text = (await server.call_tool("search_eventos_riesgo", args)).content[0].text
        assert "Lista incompleta: el servidor del SGR entregó 2 eventos" in text


async def test_epoch_dates_are_read_as_dates_and_sorted(monkeypatch):
    # ArcGIS serves date fields as epoch milliseconds; printed raw they read
    # as an id, not a date.
    def event(object_id: int, fecha) -> dict:
        return {
            "attributes": {
                "OBJECTID": object_id,
                "Provincia": "GUAYAS",
                "Evento": "Inundación",
                "EstadoDelEvento": "Cierre",
                "FechaDelEvento": fecha,
            }
        }

    async def fake_layer_url() -> str:
        return "https://example.test/COE2/MapServer/0"

    async def fake_get_json(url: str, params=None):
        return {"features": [event(1, 1767225600000), event(2, 1769904000000), event(3, None)]}

    monkeypatch.setattr(sgr_client, "_coe2_layer_url", fake_layer_url)
    monkeypatch.setattr(sgr_client, "_get_json", fake_get_json)
    monkeypatch.setattr(sgr_client, "_events_cache", TtlCache(ttl_seconds=60))

    result = await sgr_client.list_risk_events()

    fechas = {e["OBJECTID"]: e["FechaDelEvento"] for e in result["events"]}
    assert fechas == {1: "2026-01-01", 2: "2026-02-01", 3: None}
    dated = [e["OBJECTID"] for e in result["events"] if e["FechaDelEvento"]]
    assert dated == [2, 1]
