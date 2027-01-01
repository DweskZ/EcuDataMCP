from datetime import UTC, datetime

import pytest

from helpers.sources import wdi_client as client

_CATALOG = [
    {"page": 1, "pages": 1, "per_page": "5000", "total": 2},
    [
        {
            "id": "EG.ELC.ACCS.ZS",
            "name": "Access to electricity (% of population)",
            "sourceNote": "Access to electricity is the percentage of population.",
            "sourceOrganization": "World Bank",
        },
        {
            "id": "NY.GDP.MKTP.CD",
            "name": "GDP (current US$)",
            "sourceNote": "",
            "sourceOrganization": "",
        },
    ],
]

_NAME = "Access to electricity (% of population)"
_SERIES = [
    {"page": 1, "pages": 1, "per_page": 1000, "total": 3, "lastupdated": "2026-07-13"},
    [
        {
            "indicator": {"id": "EG.ELC.ACCS.ZS", "value": _NAME},
            "country": {"id": "EC", "value": "Ecuador"},
            "date": "2024",
            "value": 98.5,
        },
        {
            "indicator": {"id": "EG.ELC.ACCS.ZS", "value": _NAME},
            "country": {"id": "EC", "value": "Ecuador"},
            "date": "2023",
            "value": None,
        },
        {
            "indicator": {"id": "EG.ELC.ACCS.ZS", "value": _NAME},
            "country": {"id": "EC", "value": "Ecuador"},
            "date": "2022",
            "value": 100,
        },
    ],
]

_ERROR = [
    {"message": [{"id": "175", "key": "Invalid format", "value": "The indicator was not found."}]}
]

_SERIES_URL = "https://api.worldbank.org/v2/country/ECU/indicator/EG.ELC.ACCS.ZS"


@pytest.fixture(autouse=True)
def clear_cache():
    client._catalog_cache.clear()
    client._data_cache.clear()
    yield
    client._catalog_cache.clear()
    client._data_cache.clear()


async def test_search_matches_name_case_insensitively(httpx_mock):
    httpx_mock.add_response(
        url="https://api.worldbank.org/v2/indicator?source=2&format=json&per_page=5000",
        json=_CATALOG,
    )

    result = await client.search_indicadores(query="ELECTRICITY")

    assert result["total_catalogo"] == 2
    assert [i["indicador"] for i in result["indicadores"]] == ["EG.ELC.ACCS.ZS"]


async def test_get_indicador_sorts_ascending_and_drops_null_years(httpx_mock):
    httpx_mock.add_response(url=f"{_SERIES_URL}?format=json&per_page=1000", json=_SERIES)

    result = await client.get_indicador("EG.ELC.ACCS.ZS")

    assert result["serie"] == [{"anio": 2022, "valor": 100}, {"anio": 2024, "valor": 98.5}]
    assert result["anios_sin_dato"] == 1
    assert result["pais"] == "Ecuador"


async def test_get_indicador_passes_year_range(httpx_mock):
    httpx_mock.add_response(
        url=f"{_SERIES_URL}?format=json&per_page=1000&date=2020%3A2024", json=_SERIES
    )

    result = await client.get_indicador("EG.ELC.ACCS.ZS", desde=2020, hasta=2024)

    assert result["total_registros"] == 2


async def test_get_indicador_closes_open_range_with_current_year(httpx_mock):
    year = datetime.now(UTC).year
    httpx_mock.add_response(
        url=f"{_SERIES_URL}?format=json&per_page=1000&date=2020%3A{year}", json=_SERIES
    )

    result = await client.get_indicador("EG.ELC.ACCS.ZS", desde=2020)

    assert result["total_registros"] == 2


async def test_search_tolerates_null_text_fields(httpx_mock):
    catalog = [_CATALOG[0], [{"id": "X.Y", "name": None, "sourceNote": None}]]
    httpx_mock.add_response(
        url="https://api.worldbank.org/v2/indicator?source=2&format=json&per_page=5000",
        json=catalog,
    )

    result = await client.search_indicadores(query="x.y")

    assert result["indicadores"][0]["descripcion"] == ""


async def test_api_error_payload_raises(httpx_mock):
    httpx_mock.add_response(
        url="https://api.worldbank.org/v2/country/ECU/indicator/NOPE.X?format=json&per_page=1000",
        json=_ERROR,
    )

    with pytest.raises(ValueError, match="indicator was not found"):
        await client.get_indicador("NOPE.X")


@pytest.mark.parametrize(
    ("kwargs", "match"),
    [
        ({"indicador": "bad code!"}, "indicador inválido"),
        ({"indicador": "A.B", "pais": "../x"}, "país inválido"),
        ({"indicador": "A.B", "desde": 2024, "hasta": 2020}, "mayor"),
    ],
)
async def test_input_validation(kwargs, match):
    with pytest.raises(ValueError, match=match):
        await client.get_indicador(**kwargs)


async def test_get_indicador_reads_every_page(httpx_mock):
    page_one = [
        {**_SERIES[0], "pages": 2, "total": 4},
        [_SERIES[1][0], _SERIES[1][2]],
    ]
    page_two = [
        {**_SERIES[0], "page": 2, "pages": 2, "total": 4},
        [
            {**_SERIES[1][0], "date": "2021", "value": 97.0},
            {**_SERIES[1][0], "date": "2020", "value": 96.5},
        ],
    ]
    httpx_mock.add_response(url=f"{_SERIES_URL}?format=json&per_page=1000", json=page_one)
    httpx_mock.add_response(url=f"{_SERIES_URL}?format=json&per_page=1000&page=2", json=page_two)

    result = await client.get_indicador("EG.ELC.ACCS.ZS")

    assert [r["anio"] for r in result["serie"]] == [2020, 2021, 2022, 2024]
    assert result["total_registros"] == 4


async def test_get_indicador_refuses_absurd_page_count(httpx_mock):
    payload = [{**_SERIES[0], "pages": client._MAX_PAGES + 1, "total": 99999}, _SERIES[1]]
    httpx_mock.add_response(url=f"{_SERIES_URL}?format=json&per_page=1000", json=payload)

    with pytest.raises(ValueError, match="acota el rango"):
        await client.get_indicador("EG.ELC.ACCS.ZS")


async def test_transient_timeout_retries_and_returns_series(httpx_mock, monkeypatch):
    import httpx

    async def no_wait(_):
        pass

    monkeypatch.setattr(client.asyncio, "sleep", no_wait)
    url = f"{_SERIES_URL}?format=json&per_page=1000"
    httpx_mock.add_exception(httpx.ReadTimeout("slow"), url=url)
    httpx_mock.add_response(url=url, json=_SERIES)
    result = await client.get_indicador("EG.ELC.ACCS.ZS")
    assert result["total_registros"] == 2
    assert len(httpx_mock.get_requests()) == 2


async def test_persistent_timeout_is_not_hidden(httpx_mock, monkeypatch):
    import httpx

    async def no_wait(_):
        pass

    monkeypatch.setattr(client.asyncio, "sleep", no_wait)
    for _ in range(2):
        httpx_mock.add_exception(httpx.ReadTimeout("slow"))
    with pytest.raises(httpx.ReadTimeout):
        await client.get_indicador("EG.ELC.ACCS.ZS")
    assert len(httpx_mock.get_requests()) == 2


@pytest.mark.parametrize("status", [400, 404])
async def test_client_errors_are_not_retried(httpx_mock, status):
    import httpx

    httpx_mock.add_response(status_code=status)
    with pytest.raises(httpx.HTTPStatusError):
        await client.get_indicador("EG.ELC.ACCS.ZS")
    assert len(httpx_mock.get_requests()) == 1


async def test_transient_server_error_retries(httpx_mock, monkeypatch):
    async def no_wait(_):
        pass

    monkeypatch.setattr(client.asyncio, "sleep", no_wait)
    httpx_mock.add_response(status_code=503)
    httpx_mock.add_response(json=_SERIES)
    result = await client.get_indicador("EG.ELC.ACCS.ZS")
    assert result["total_registros"] == 2
    assert len(httpx_mock.get_requests()) == 2


# -- other World Bank databases (`base`) ---------------------------------------

# Rows of /v2/sources as returned on 2026-11-29, trimmed to four databases.
_SOURCES = [
    {"page": "1", "pages": "1", "per_page": "200", "total": "71"},
    [
        {
            "id": "2",
            "name": "World Development Indicators",
            "code": "WDI",
            "lastupdated": "2026-11-11",
        },
        {
            "id": "3",
            "name": "Worldwide Governance Indicators",
            "code": "WGI",
            "lastupdated": "2026-09-25",
        },
        {
            "id": "6",
            "name": "International Debt Statistics",
            "code": "IDS",
            "lastupdated": "2026-11-05",
        },
        {
            "id": "81",
            "name": " International Debt Statistics: DSSI",
            "code": "DSI",
            "lastupdated": "2026-11-05",
        },
    ],
]
_SOURCES_URL = "https://api.worldbank.org/v2/sources?format=json&per_page=200"

_WGI_NAME = "Control of Corruption - Governance estimate (approx. -2.5 to +2.5)"
_WGI_SERIES = [
    {
        "page": 1,
        "pages": 1,
        "per_page": 1000,
        "total": 3,
        "sourceid": "3",
        "lastupdated": "2026-09-25",
    },
    [
        {
            "indicator": {"id": "GOV_WGI_CC.EST", "value": _WGI_NAME},
            "country": {"id": "EC", "value": "Ecuador"},
            "countryiso3code": "ECU",
            "date": "2024",
            "value": -0.7738678,
        },
        {
            "indicator": {"id": "GOV_WGI_CC.EST", "value": _WGI_NAME},
            "country": {"id": "EC", "value": "Ecuador"},
            "countryiso3code": "ECU",
            "date": "2023",
            "value": -0.7051855,
        },
        {
            "indicator": {"id": "GOV_WGI_CC.EST", "value": _WGI_NAME},
            "country": {"id": "EC", "value": "Ecuador"},
            "countryiso3code": "ECU",
            "date": "2022",
            "value": -0.6549298,
        },
    ],
]
_WGI_URL = "https://api.worldbank.org/v2/country/ECU/indicator/GOV_WGI_CC.EST"


@pytest.fixture(autouse=True)
def clear_bases_cache():
    client._bases_cache.clear()
    yield
    client._bases_cache.clear()


async def test_list_bases_trims_names_and_filters(httpx_mock):
    httpx_mock.add_response(url=_SOURCES_URL, json=_SOURCES)

    everything = await client.list_bases()
    debt = await client.list_bases(query="debt")

    assert everything["total_bases"] == 4
    assert [b["base"] for b in debt["bases"]] == [6, 81]
    assert debt["bases"][1]["nombre"] == "International Debt Statistics: DSSI"
    assert len(httpx_mock.get_requests()) == 1


async def test_series_from_another_base_names_it_by_id_or_code(httpx_mock):
    httpx_mock.add_response(url=_SOURCES_URL, json=_SOURCES)
    httpx_mock.add_response(url=f"{_WGI_URL}?format=json&per_page=1000&source=3", json=_WGI_SERIES)

    by_id = await client.get_indicador("GOV_WGI_CC.EST", base="3")
    by_code = await client.get_indicador("GOV_WGI_CC.EST", base="wgi")

    assert by_id["serie"] == [
        {"anio": 2022, "valor": -0.6549298},
        {"anio": 2023, "valor": -0.7051855},
        {"anio": 2024, "valor": -0.7738678},
    ]
    assert by_id["base"] == 3
    assert by_id["source"] == "Worldwide Governance Indicators — Banco Mundial"
    assert by_id["url_fuente"].endswith("GOV_WGI_CC.EST?source=3&format=json")
    assert by_code == by_id
    # One sources list, one series call: the second read came from the cache.
    assert len(httpx_mock.get_requests()) == 2


async def test_default_route_sends_no_source_and_reports_base_2(httpx_mock):
    httpx_mock.add_response(url=f"{_SERIES_URL}?format=json&per_page=1000", json=_SERIES)

    result = await client.get_indicador("EG.ELC.ACCS.ZS")
    explicit = await client.get_indicador("EG.ELC.ACCS.ZS", base="2")

    assert result["base"] == 2
    assert result["source"] == "World Development Indicators — Banco Mundial"
    assert explicit == result
    assert len(httpx_mock.get_requests()) == 1


async def test_an_unknown_base_points_to_the_list(httpx_mock):
    httpx_mock.add_response(url=_SOURCES_URL, json=_SOURCES)

    with pytest.raises(ValueError, match="base='lista'"):
        await client.get_indicador("GOV_WGI_CC.EST", base="999")


async def test_catalog_of_another_base_is_separate_from_wdi(httpx_mock):
    wgi_catalog = [
        {"page": 1, "pages": 1, "per_page": "5000", "total": 1},
        [
            {
                "id": "GOV_WGI_CC.EST",
                "name": _WGI_NAME,
                "source": {"id": "3", "value": "Worldwide Governance Indicators"},
                "sourceNote": "",
                "sourceOrganization": "",
            }
        ],
    ]
    httpx_mock.add_response(url=_SOURCES_URL, json=_SOURCES)
    httpx_mock.add_response(
        url="https://api.worldbank.org/v2/indicator?source=3&format=json&per_page=5000",
        json=wgi_catalog,
    )
    httpx_mock.add_response(
        url="https://api.worldbank.org/v2/indicator?source=2&format=json&per_page=5000",
        json=_CATALOG,
    )

    governance = await client.search_indicadores(query="corruption", base="WGI")
    wdi = await client.search_indicadores(query="corruption")

    assert [i["indicador"] for i in governance["indicadores"]] == ["GOV_WGI_CC.EST"]
    assert governance["base"] == 3
    assert wdi["indicadores"] == []
    assert wdi["base"] == 2


async def test_a_catalog_longer_than_one_page_is_read_to_the_end(httpx_mock):
    first = [{"page": 1, "pages": 2, "per_page": "5000", "total": 2}, [_CATALOG[1][0]]]
    second = [{"page": 2, "pages": 2, "per_page": "5000", "total": 2}, [_CATALOG[1][1]]]
    base_url = "https://api.worldbank.org/v2/indicator?source=2&format=json&per_page=5000"
    httpx_mock.add_response(url=base_url, json=first)
    httpx_mock.add_response(url=f"{base_url}&page=2", json=second)

    result = await client.search_indicadores(query="")

    assert result["total_catalogo"] == 2


async def test_future_years_of_a_projections_base_are_flagged(httpx_mock, monkeypatch):
    from tools import serie_internacional as tool

    async def resolved(base):
        return 40, "Population estimates and projections"

    monkeypatch.setattr(client, "_resolve_base", resolved)
    row = {
        "indicator": {"id": "SP.POP.TOTL", "value": "Population, total"},
        "country": {"id": "EC", "value": "Ecuador"},
    }
    httpx_mock.add_response(
        json=[
            {"page": 1, "pages": 1},
            [
                {**row, "date": "2999", "value": 21337237},
                {**row, "date": "2020", "value": 17546065},
            ],
        ]
    )

    result = await client.get_indicador("SP.POP.TOTL", base="40")
    text = tool._to_text({"fuente": "wdi", **result})

    assert result["serie"] == [
        {"anio": 2020, "valor": 17546065},
        {"anio": 2999, "valor": 21337237, "proyeccion": True},
    ]
    assert "mezcla estimaciones y proyecciones" in text
    assert "- 2999: 21337237 (proyección)" in text
    assert "- 2020: 17546065\n" in text


async def test_every_country_keyword_is_not_one_country():
    # The API takes "all" as every economy, and its rows would read as one series.
    for pais in ("ALL", "all"):
        with pytest.raises(ValueError, match="Código de país inválido"):
            await client.get_indicador("NY.GDP.PCAP.CD", pais=pais)


def _row(iso3, pais, anio, valor):
    return {
        "indicator": {"id": "SL.UEM.TOTL.ZS", "value": "Unemployment"},
        "country": {"id": iso3[:2], "value": pais},
        "countryiso3code": iso3,
        "date": anio,
        "value": valor,
    }


_COMPARISON = [
    {"page": 1, "pages": 1},
    [
        _row("ECU", "Ecuador", "2025", 3.3),
        _row("ECU", "Ecuador", "2024", 3.4),
        _row("PER", "Peru", "2025", None),
        _row("PER", "Peru", "2024", 5.0),
        _row("LCN", "Latin America & Caribbean", "2025", 5.5),
    ],
]


async def test_comparison_keeps_each_countrys_latest_year(httpx_mock):
    from tools import serie_internacional as tool

    httpx_mock.add_response(json=_COMPARISON)

    result = await client.get_indicador("SL.UEM.TOTL.ZS", pais="latam")
    text = tool._to_text({"fuente": "wdi", **result})

    path = httpx_mock.get_requests()[0].url.path
    assert "/country/ARG;BOL;" in path
    assert ";VEN;LCN/" in path
    assert [(r["pais"], r["anio"]) for r in result["serie"]] == [
        ("Ecuador", 2025),
        ("Latin America & Caribbean", 2025),
        ("Peru", 2024),
    ]
    assert "ARG" in result["sin_dato"]
    assert "- Peru, 2024: 5.0" in text


async def test_comparison_with_a_range_keeps_every_year(httpx_mock):
    httpx_mock.add_response(json=_COMPARISON)

    result = await client.get_indicador("SL.UEM.TOTL.ZS", pais="ECU,PER", desde=2024, hasta=2025)

    assert "/country/ECU;PER/" in httpx_mock.get_requests()[0].url.path
    assert result["total_registros"] == 4


async def test_principales_lists_the_curated_indicators_without_a_request():
    from tools import serie_internacional as tool

    result = await tool._run("wdi", {"base": "", "indicador": "", "query": "principales"})

    assert result["total"] == len(client.PRINCIPALES)
    assert "NY.GDP.MKTP.KD.ZG" in tool._to_text(result)
