import json
from datetime import date

import pytest
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from helpers.cache import TtlCache
from helpers.sources import igepn_client, usgs_client
from tools import search_sismos
from tools.search_sismos import register_search_sismos_tool

_HEADER = "time,latitude,longitude,depth,mag,magType,id,place,status\n"
_CSV = _HEADER + (
    '2026-10-16T02:30:00.000Z,1.28,-85.27,10,5.2,mww,us2,"off the coast of Ecuador",reviewed\n'
    '2026-05-01T12:00:00.000Z,-4.0,-77.8,,5.9,mb,us1,"9 km E of Yantzaza, Ecuador",reviewed\n'
    '2026-03-01T12:00:00.000Z,-5.0,-78.0,30,6.1,mww,us0,"3 km N of Jaén, Peru",reviewed\n'
    '1906-02-01T12:00:00.000Z,-5.0,-78.0,30,,,us9,"sin magnitud, Ecuador",reviewed\n'
)


@pytest.fixture
def mcp(monkeypatch):
    monkeypatch.setattr(usgs_client, "_cache", TtlCache(ttl_seconds=60))
    server = MCPServer("test")
    register_search_sismos_tool(server)
    return server


async def _json(mcp, **arguments) -> dict:
    result = await mcp.call_tool("search_sismos", {"fuente": "usgs", "format": "json", **arguments})
    return json.loads(result.content[0].text)


async def test_sends_local_days_as_utc_and_the_area(mcp, httpx_mock):
    httpx_mock.add_response(text=_CSV)
    await _json(mcp, desde="2026-01-01", hasta="2026-12-31", magnitud_minima=4)

    params = httpx_mock.get_request().url.params
    assert params["starttime"] == "2026-01-01T05:00:00"
    assert params["endtime"] == "2027-01-01T04:59:59"
    assert params["minmagnitude"] == "4.0"
    assert params["eventtype"] == "earthquake"
    assert {key: params[key] for key in usgs_client.BOX} == usgs_client.BOX


async def test_starts_in_1900_or_where_dias_says(mcp, httpx_mock, monkeypatch):
    monkeypatch.setattr(search_sismos, "today_ecuador", lambda: date(2026, 12, 24))
    httpx_mock.add_response(text=_CSV, is_reusable=True)
    await _json(mcp)
    await _json(mcp, dias=30)
    await _json(mcp, dias=30, desde="2020-01-01")

    starts = [r.url.params["starttime"][:10] for r in httpx_mock.get_requests()]
    assert starts == ["1900-01-01", "2026-11-24"]  # the third is the second, cached

    with pytest.raises(ToolError, match="posterior"):
        await _json(mcp, dias=30, hasta="2020-01-01")


async def test_text_warns_that_a_place_is_not_a_country(mcp, httpx_mock):
    httpx_mock.add_response(text=_CSV)
    text = (await mcp.call_tool("search_sismos", {"fuente": "usgs"})).content[0].text

    assert "Catálogo del USGS, no del Instituto" in text
    assert "no el país del epicentro" in text
    assert "Profundidad: sin dato" in text


async def test_orders_by_magnitude_and_filters_by_place(mcp, httpx_mock):
    httpx_mock.add_response(text=_CSV)
    payload = await _json(mcp, orden="magnitud", query="ecuador")

    assert [e["id"] for e in payload["events"]] == ["us1", "us2"]
    assert payload["events"][0]["profundidad_km"] is None
    # 02:30 UTC is still the previous day in Ecuador.
    assert payload["events"][1]["tiempo_local"] == "2026-10-15T21:30:00-05:00"
    assert "USGS" in payload["source"] and "pueden diferir" in payload["nota"]


async def test_no_events_is_an_empty_result(mcp, httpx_mock):
    httpx_mock.add_response(status_code=204)
    payload = await _json(mcp)
    assert payload["total"] == 0


@pytest.mark.parametrize(
    "arguments", [{"desde": "2026-13-01"}, {"hasta": "ayer"}, {"desde": "2026-02", "hasta": ""}]
)
async def test_rejects_a_bad_date(mcp, arguments):
    with pytest.raises(ToolError, match="AAAA-MM-DD"):
        await _json(mcp, **arguments)


async def test_rejects_a_reversed_range(mcp):
    with pytest.raises(ToolError, match="posterior"):
        await _json(mcp, desde="2026-02-01", hasta="2026-01-01")


async def test_igepn_says_when_the_dates_start_before_its_feed(mcp, monkeypatch):
    async def fake_get_text(url: str) -> str:
        return (
            "latitude,longitude,mag,depth,time,status,id,place\n"
            "-2.1,-77.6,4.30,12.9,2026/11/15 05:53:00,confirmed,a,Tena\n"
            "-2.1,-77.6,3.10,12.9,2026/11/20 05:53:00,confirmed,b,Quito\n"
        )

    monkeypatch.setattr(igepn_client, "_get_text", fake_get_text)
    monkeypatch.setattr(igepn_client, "_events_cache", TtlCache(ttl_seconds=60))

    payload = await _json(mcp, fuente="igepn", desde="2026-01-01", orden="magnitud")
    assert [e["id"] for e in payload["events"]] == ["a", "b"]
    assert "2026-11-15" in payload["aviso"]

    payload = await _json(mcp, fuente="igepn", desde="2026-11-18", hasta="2026-11-20")
    assert [e["id"] for e in payload["events"]] == ["b"]
    assert "aviso" not in payload

    # Only `hasta`, before the feed: an empty list with its warning.
    payload = await _json(mcp, fuente="igepn", hasta="2020-01-01")
    assert payload["total"] == 0 and "usgs" in payload["aviso"]

    # `dias` reaches further back, but `desde` is what limits the search.
    payload = await _json(mcp, fuente="igepn", desde="2026-11-15", dias=4000)
    assert payload["total"] == 2 and "aviso" not in payload


async def test_rejects_dates_before_the_catalog(mcp):
    with pytest.raises(ToolError, match="1900"):
        await _json(mcp, desde="1868-08-01", hasta="1868-08-31")
