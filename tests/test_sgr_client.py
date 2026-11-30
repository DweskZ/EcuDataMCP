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
