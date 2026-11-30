import re

import pytest

from helpers import intl_http
from helpers.sources import uis_client
from tools import serie_internacional as tool

_DATA_URL = re.compile(r"https://api\.uis\.unesco\.org/api/public/data/indicators\?.*")
_CATALOG_URL = "https://api.uis.unesco.org/api/public/definitions/indicators"


def _record(year: int, value: float, qualifier: str | None = None) -> dict:
    return {
        "indicatorId": "CR.1",
        "geoUnit": "ECU",
        "year": year,
        "value": value,
        "magnitude": None,
        "qualifier": qualifier,
    }


# Shape of a live answer (2026-11-29) to
# /data/indicators?indicator=CR.1&geoUnit=ECU&indicatorMetadata=true.
_DATA = {
    "hints": [],
    "records": [_record(2020, 98.4000015258789), _record(2019, 98.19999694824219, "UIS_EST")],
    "indicatorMetadata": [
        {
            "indicatorCode": "CR.1",
            "name": "Completion rate, primary education, both sexes (%)",
            "theme": "EDUCATION",
            "lastDataUpdateDescription": "November 2026 Data Release",
        }
    ],
}

_CATALOG = [
    {
        "indicatorCode": "CR.1",
        "name": "Completion rate, primary education, both sexes (%)",
        "theme": "EDUCATION",
        "dataAvailability": {"timeLine": {"min": 1990, "max": 2026}},
    },
    {
        "indicatorCode": "ROFST.1.CP",
        "name": "Out-of-school rate for children of primary school age, both sexes (%)",
        "theme": "EDUCATION",
        "dataAvailability": {"timeLine": {"min": 1970, "max": 2026}},
    },
    {
        "indicatorCode": "GERD.GDP",
        "name": "GERD as a percentage of GDP",
        "theme": "SCIENCE_TECHNOLOGY_INNOVATION",
        "dataAvailability": {"timeLine": {"min": 1996, "max": 2024}},
    },
]


@pytest.fixture(autouse=True)
def isolate(monkeypatch):
    async def fake_sleep(seconds: float) -> None:
        return None

    monkeypatch.setattr(intl_http, "_sleep", fake_sleep)
    for c in (uis_client._catalog_cache, uis_client._data_cache):
        c.clear()
    yield
    for c in (uis_client._catalog_cache, uis_client._data_cache):
        c.clear()


async def test_series_sorted_named_and_trimmed(httpx_mock):
    httpx_mock.add_response(url=_DATA_URL, json=_DATA)

    result = await uis_client.get_indicador("CR.1", desde=2019, hasta=2020)

    assert result["nombre"] == "Completion rate, primary education, both sexes (%)"
    assert result["ultima_actualizacion"] == "November 2026 Data Release"
    assert [(r["anio"], r["valor"]) for r in result["serie"]] == [(2019, 98.2), (2020, 98.4)]
    assert result["serie"][0]["calificador"] == "UIS_EST"
    params = httpx_mock.get_requests()[0].url.params
    assert params["indicator"] == "CR.1"
    assert params["geoUnit"] == "ECU"
    assert params["start"] == "2019"
    assert params["end"] == "2020"


async def test_unknown_indicator_reports_the_hint(httpx_mock):
    httpx_mock.add_response(
        url=_DATA_URL,
        json={
            "hints": [
                {"code": "UIS::HINT::001", "message": "The indicator could not be found, NOPE.X"}
            ],
            "records": [],
            "indicatorMetadata": [],
        },
    )

    with pytest.raises(ValueError, match="The indicator could not be found"):
        await uis_client.get_indicador("NOPE.X")


async def test_rejects_bad_codes_before_calling():
    with pytest.raises(ValueError, match="indicador"):
        await uis_client.get_indicador("CR.1&geoUnit=ALL")
    with pytest.raises(ValueError, match="país"):
        await uis_client.get_indicador("CR.1", pais="EC")
    with pytest.raises(ValueError, match="desde"):
        await uis_client.get_indicador("CR.1", desde=2022, hasta=2020)


async def test_catalog_search_matches_name_and_theme_and_is_cached(httpx_mock):
    httpx_mock.add_response(url=_CATALOG_URL, json=_CATALOG)

    by_name = await uis_client.search_indicadores("out-of-school")
    by_theme = await uis_client.search_indicadores("science")

    assert [i["indicador"] for i in by_name["indicadores"]] == ["ROFST.1.CP"]
    assert by_name["indicadores"][0]["desde"] == 1970
    assert by_name["total_catalogo"] == 3
    assert [i["indicador"] for i in by_theme["indicadores"]] == ["GERD.GDP"]
    assert len(httpx_mock.get_requests()) == 1


async def test_tool_dispatch_and_text(httpx_mock):
    httpx_mock.add_response(url=_DATA_URL, json=_DATA)
    params = {
        "indicador": "CR.1",
        "query": "",
        "pais": "ECU",
        "desde": "2019",
        "hasta": "2020",
        "limit": 30,
    }

    data = await tool._run("uis", params)
    text = tool._to_text(data)

    assert data["fuente"] == "uis"
    assert "UNESCO UIS — Completion rate, primary education" in text
    assert "- 2019: 98.2 (UIS_EST)" in text
