import re

import pytest

from helpers import intl_http
from helpers.sources import unicef_client
from tools import serie_internacional as tool

_DATA_URL = "https://sdmx.data.unicef.org/ws/public/sdmxapi/rest/data/UNICEF,CME"
_FLOWS_URL = (
    "https://sdmx.data.unicef.org/ws/public/sdmxapi/rest/dataflow/UNICEF"
    "?detail=allstubs&format=sdmx-json"
)

# Trimmed from a live answer (2026-11-29) to
# /data/UNICEF,CME,1.0/ECU.CME_MRY0T4.?format=sdmx-json&lastNObservations=3:
# SDMX-JSON 1.0 wrapped in a `data` object, observations as
# [value, REF_PERIOD, LOWER_BOUND, ...].
_CME = {
    "meta": {"id": "IREF921344"},
    "data": {
        "dataSets": [
            {
                "series": {
                    "0:0:0:0": {
                        "attributes": [0, None, 0],
                        "observations": {
                            "0": ["11.4771139716962", None, 0, 0, 0],
                            "1": ["11.3456663472182", None, 1, 1, 0],
                        },
                    },
                    "0:0:1:0": {
                        "attributes": [0, None, 0],
                        "observations": {
                            "0": ["14.8299478585181", None, 3, 3, 0],
                            "1": ["14.6495023603624", None, 4, 4, 0],
                        },
                    },
                }
            }
        ],
        "structure": {
            "name": "Child Mortality",
            "dimensions": {
                "dataset": [],
                "series": [
                    {
                        "id": "REF_AREA",
                        "name": "Geographic area",
                        "keyPosition": 0,
                        "values": [{"id": "ECU", "name": "Ecuador"}],
                    },
                    {
                        "id": "INDICATOR",
                        "name": "Indicator",
                        "keyPosition": 1,
                        "values": [{"id": "CME_MRY0T4", "name": "Under-five mortality rate"}],
                    },
                    {
                        "id": "SEX",
                        "name": "Sex",
                        "keyPosition": 2,
                        "values": [{"id": "F", "name": "Female"}, {"id": "M", "name": "Male"}],
                    },
                    {
                        "id": "WEALTH_QUINTILE",
                        "name": "Wealth Quintile",
                        "keyPosition": 3,
                        "values": [{"id": "_T", "name": "Total"}],
                    },
                ],
                "observation": [
                    {
                        "id": "TIME_PERIOD",
                        "keyPosition": 4,
                        "role": "time",
                        "values": [{"id": "2023", "name": "2023"}, {"id": "2024", "name": "2024"}],
                    }
                ],
            },
        },
    },
}


@pytest.fixture(autouse=True)
def isolate(monkeypatch):
    async def fake_sleep(seconds: float) -> None:
        return None

    monkeypatch.setattr(intl_http, "_sleep", fake_sleep)
    for c in (unicef_client._flows_cache, unicef_client._data_cache):
        c.clear()
    yield
    for c in (unicef_client._flows_cache, unicef_client._data_cache):
        c.clear()


async def test_series_parsed_from_wrapped_sdmx_json(httpx_mock):
    httpx_mock.add_response(url=re.compile(re.escape(_DATA_URL) + r"/ECU\?.*"), json=_CME)

    result = await unicef_client.get_serie("cme")

    assert result["flujo"] == "CME"
    assert result["titulo"] == "Child Mortality"
    assert result["total_series"] == 2
    female = result["series"][0]
    assert female["clave"] == "ECU.CME_MRY0T4.F._T"
    assert female["dimensiones"]["INDICATOR"]["nombre"] == "Under-five mortality rate"
    assert female["observaciones"] == [
        {"periodo": "2023", "valor": 11.4771139716962},
        {"periodo": "2024", "valor": 11.3456663472182},
    ]
    assert [d["id"] for d in result["dimensiones"]] == [
        "REF_AREA",
        "INDICATOR",
        "SEX",
        "WEALTH_QUINTILE",
    ]
    request = httpx_mock.get_requests()[0]
    assert request.url.params["format"] == "sdmx-json"
    assert request.url.params["lastNObservations"] == "3"


async def test_period_range_replaces_last_n_and_key_is_passed(httpx_mock):
    httpx_mock.add_response(
        url=re.compile(re.escape(_DATA_URL) + r"/ECU\.CME_MRY0T4\?.*"), json=_CME
    )

    await unicef_client.get_serie("CME", clave="ECU.CME_MRY0T4", desde="2015", hasta="2024")

    params = httpx_mock.get_requests()[0].url.params
    assert params["startPeriod"] == "2015"
    assert params["endPeriod"] == "2024"
    assert "lastNObservations" not in params


async def test_404_is_a_clear_error(httpx_mock):
    httpx_mock.add_response(
        url=re.compile(re.escape(_DATA_URL) + r"/.*"),
        status_code=404,
        json={"errors": [{"code": 404, "message": "No data for data query"}]},
    )

    with pytest.raises(ValueError, match="UNICEF no tiene datos para CME/XYZ"):
        await unicef_client.get_serie("CME", pais="XYZ")


async def test_rejects_bad_flow_key_and_period():
    with pytest.raises(ValueError, match="flujo"):
        await unicef_client.get_serie("CME/../x")
    with pytest.raises(ValueError, match="Clave"):
        await unicef_client.get_serie("CME", clave="ECU?x=1")
    with pytest.raises(ValueError, match="AAAA"):
        await unicef_client.get_serie("CME", desde="2020Q1")


async def test_flow_search_is_cached(httpx_mock):
    httpx_mock.add_response(
        url=_FLOWS_URL,
        json={
            "data": {
                "dataflows": [
                    {"id": "CME", "name": "Child Mortality"},
                    {"id": "NUTRITION", "name": "Nutrition"},
                    {"id": "WASH_HOUSEHOLDS", "name": "WASH Households"},
                ]
            }
        },
    )

    first = await unicef_client.search_flujos("mortality")
    second = await unicef_client.search_flujos("wash")

    assert [f["flujo"] for f in first["flujos"]] == ["CME"]
    assert first["total_catalogo"] == 3
    assert [f["flujo"] for f in second["flujos"]] == ["WASH_HOUSEHOLDS"]
    assert len(httpx_mock.get_requests()) == 1


async def test_tool_dispatch_and_text(httpx_mock):
    httpx_mock.add_response(url=re.compile(re.escape(_DATA_URL) + r"/ECU\?.*"), json=_CME)
    params = {
        "indicador": "CME",
        "query": "",
        "pais": "ECU",
        "desde": "",
        "hasta": "",
        "limit": 30,
        "clave": "",
        "ultimos": 0,
    }

    data = await tool._run("unicef", params)
    text = tool._to_text(data)

    assert data["fuente"] == "unicef"
    assert text.startswith("UNICEF — CME (Child Mortality), clave ECU")
    assert "ECU.CME_MRY0T4.F._T" in text
    assert "2024: 11.3456663472182" in text


async def test_population_in_thousands_says_so(httpx_mock):
    # Trimmed from a live answer (2026-12-25) to DM/ECU.DM_POP_TOT.
    payload = {
        "data": {
            "dataSets": [
                {
                    "series": {
                        "0": {
                            "attributes": [0, 0],
                            "observations": {"0": ["17980.083", 0, None], "1": ["18135.5", 0, 0]},
                        }
                    }
                }
            ],
            "structure": {
                "name": "Demography",
                "dimensions": {
                    "series": [
                        {
                            "id": "INDICATOR",
                            "keyPosition": 0,
                            "values": [{"id": "DM_POP_TOT", "name": "Total population"}],
                        }
                    ],
                    "observation": [{"values": [{"id": "2023"}, {"id": "2024"}]}],
                },
                "attributes": {
                    "series": [
                        {"id": "UNIT_MEASURE", "values": [{"id": "PS", "name": "Persons"}]},
                        {"id": "UNIT_MULTIPLIER", "values": [{"id": "3", "name": "Thousands"}]},
                    ],
                    "observation": [
                        {"id": "OBS_STATUS", "values": [{"id": "PRED", "name": "Predicted"}]},
                        {"id": "OBS_FOOTNOTE", "values": [{"id": "x", "name": "2030 target"}]},
                    ],
                },
            },
        }
    }
    httpx_mock.add_response(url=re.compile(r".*/data/UNICEF,DM/.*"), json=payload)

    result = await unicef_client.get_serie("DM", clave="ECU.DM_POP_TOT")
    text = tool._to_text({"fuente": "unicef", **result})

    serie = result["series"][0]
    assert serie["unidad"] == "Persons"
    assert serie["multiplicador"] == {"exponente": 3, "nombre": "Thousands"}
    assert serie["observaciones"][0]["valor"] == 17980.083  # never rescaled
    assert "[unidad: Persons; valores expresados en Thousands (×10^3)]" in text
    assert "2023: 17980.083 (Predicted), 2024: 18135.5 (Predicted; 2030 target)" in text
