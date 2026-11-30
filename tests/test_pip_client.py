import re

import pytest

from helpers import intl_http
from helpers.sources import pip_client
from tools import serie_internacional as tool

_URL = "https://api.worldbank.org/pip/v1/pip?country=ECU&year=all"

# Four of the 29 rows the API returned for Ecuador on 2026-11-29, trimmed to the
# fields the client reads.
_ROWS = [
    {
        "region_name": "Latin America & Caribbean",
        "country_name": "Ecuador",
        "country_code": "ECU",
        "reporting_year": 1987,
        "reporting_level": "urban",
        "survey_acronym": "EPED",
        "survey_year": 1987,
        "welfare_type": "income",
        "comparable_spell": "1987",
        "poverty_line": 3,
        "headcount": 0.2155,
        "poverty_gap": 0.0918,
        "poverty_severity": 0.0525,
        "gini": 0.5048,
        "mean": 9.9208,
        "median": 6.5671,
        "reporting_pop": 5178887,
    },
    {
        "region_name": "Latin America & Caribbean",
        "country_name": "Ecuador",
        "country_code": "ECU",
        "reporting_year": 1994,
        "reporting_level": "national",
        "survey_acronym": "ECV",
        "survey_year": 1994,
        "welfare_type": "income",
        "comparable_spell": "1994",
        "poverty_line": 3,
        "headcount": 0.2153,
        "poverty_gap": 0.094,
        "poverty_severity": 0.058,
        "gini": 0.5333,
        "mean": 9.8215,
        "median": 5.8883,
        "reporting_pop": 11372197,
    },
    {
        "region_name": "Latin America & Caribbean",
        "country_name": "Ecuador",
        "country_code": "ECU",
        "reporting_year": 2007,
        "reporting_level": "national",
        "survey_acronym": "ENEMDU",
        "survey_year": 2007,
        "welfare_type": "income",
        "comparable_spell": "2007 - 2025",
        "poverty_line": 3,
        "headcount": 0.1094,
        "poverty_gap": 0.0415,
        "poverty_severity": 0.0228,
        "gini": 0.5336,
        "mean": 15.5754,
        "median": 9.0301,
        "reporting_pop": 14328773,
    },
    {
        "region_name": "Latin America & Caribbean",
        "country_name": "Ecuador",
        "country_code": "ECU",
        "reporting_year": 2025,
        "reporting_level": "national",
        "survey_acronym": "ENEMDU",
        "survey_year": 2025,
        "welfare_type": "income",
        "comparable_spell": "2007 - 2025",
        "poverty_line": 3,
        "headcount": 0.0342,
        "poverty_gap": 0.0099,
        "poverty_severity": 0.0043,
        "gini": 0.4592,
        "mean": 18.9687,
        "median": 12.7009,
        "reporting_pop": 18289896,
    },
]


@pytest.fixture(autouse=True)
def isolate(monkeypatch):
    async def no_wait(seconds: float) -> None:
        pass

    monkeypatch.setattr(intl_http, "_sleep", no_wait)
    pip_client._data_cache.clear()
    yield
    pip_client._data_cache.clear()


async def test_survey_years_come_out_oldest_first_with_the_poverty_line(httpx_mock):
    # The API sends them in its own order; the client does not rely on it.
    httpx_mock.add_response(url=_URL, json=list(reversed(_ROWS)))

    result = await pip_client.get_pobreza()

    assert [r["anio"] for r in result["serie"]] == [1987, 1994, 2007, 2025]
    last = result["serie"][-1]
    assert (last["pobreza"], last["gini"], last["linea_pobreza"]) == (0.0342, 0.4592, 3)
    assert (last["cobertura"], last["encuesta"], last["bienestar"]) == (
        "national",
        "ENEMDU",
        "income",
    )
    assert last["tramo_comparable"] == "2007 - 2025"
    assert result["pais"] == "Ecuador"
    assert result["region"] == "Latin America & Caribbean"
    assert result["serie"][0]["cobertura"] == "urban"
    assert "no interpoladas" in result["nota"]


async def test_year_range_filters_the_rows_and_one_request_serves_both_calls(httpx_mock):
    httpx_mock.add_response(url=_URL, json=_ROWS)

    middle = await pip_client.get_pobreza(desde=1990, hasta=2010)
    everything = await pip_client.get_pobreza()

    assert [r["anio"] for r in middle["serie"]] == [1994, 2007]
    assert everything["total_registros"] == 4
    assert len(httpx_mock.get_requests()) == 1


async def test_country_is_uppercased_and_sent_to_the_api(httpx_mock):
    httpx_mock.add_response(
        url="https://api.worldbank.org/pip/v1/pip?country=PER&year=all",
        json=[{**_ROWS[3], "country_name": "Peru", "country_code": "PER"}],
    )

    result = await pip_client.get_pobreza(pais="per")

    assert result["pais"] == "Peru"
    assert result["url_fuente"].endswith("country=PER&year=all")


async def test_a_country_without_estimates_is_a_clear_error(httpx_mock):
    httpx_mock.add_response(url=re.compile(r".*pip\?country=XKX.*"), json=[])

    with pytest.raises(ValueError, match="no tiene estimaciones para XKX"):
        await pip_client.get_pobreza(pais="XKX")


async def test_an_error_object_is_not_taken_for_rows(httpx_mock):
    httpx_mock.add_response(url=_URL, json={"error": "invalid"})

    with pytest.raises(ValueError, match="respuesta inesperada"):
        await pip_client.get_pobreza()


async def test_http_error_names_the_source(httpx_mock):
    httpx_mock.add_response(url=_URL, status_code=404, text="not found")

    with pytest.raises(intl_http.SourceHTTPError, match="PIP respondió HTTP 404"):
        await pip_client.get_pobreza()


@pytest.mark.parametrize(
    ("kwargs", "match"),
    [
        ({"pais": "../x"}, "país inválido"),
        ({"pais": "all"}, "país inválido"),
        ({"desde": 2020, "hasta": 2010}, "mayor"),
    ],
)
async def test_input_validation(kwargs, match):
    with pytest.raises(ValueError, match=match):
        await pip_client.get_pobreza(**kwargs)


async def test_tool_routes_pip_and_renders_percentages(httpx_mock):
    httpx_mock.add_response(url=_URL, json=_ROWS)
    params = {
        "indicador": "",
        "query": "",
        "pais": "ECU",
        "desde": "2007",
        "hasta": "",
        "base": "",
        "limit": 30,
    }

    data = await tool._run("pip", params)
    text = tool._to_text(data)

    assert [r["anio"] for r in data["serie"]] == [2007, 2025]
    assert "- 2025 (national, ENEMDU, income): pobreza 3.42 % con línea de 3 USD/día" in text
    assert "Gini 0.4592, media 18.9687, mediana 12.7009" in text
    assert "Nota:" in text
