import pytest

from helpers.sources import cepalstat_client as client

# Trimmed but structurally faithful excerpts of the real
# api-cepalstat.cepal.org responses (confirmed live 2026-09-10):
# thematic-tree is a nested theme/area/indicator tree; indicator/{id}/data
# returns opaque dim_<dimension_id> keys per row, decoded against that same
# response's own "dimensions" catalog.
_TREE_JSON = {
    "header": {},
    "body": {
        "name": "Clasificación temática general",
        "order": 0,
        "theme_id": 27,
        "children": [
            {
                "name": "Demográficos y sociales",
                "area_id": 1,
                "children": [
                    {
                        "name": "Población",
                        "area_id": 2,
                        "children": [
                            {"name": "Población total, según sexo", "indicator_id": 4788},
                            {"name": "Tasa de crecimiento de la población", "indicator_id": 36},
                        ],
                    }
                ],
            },
            {
                "name": "Económicos",
                "area_id": 3,
                "children": [
                    {"name": "Pobreza monetaria", "indicator_id": 99},
                ],
            },
        ],
    },
    "footer": {},
}

_DIMENSIONS_JSON = {
    "header": {},
    "body": {
        "dimensions": [
            {
                "id": 208,
                "name": "País__ESTANDAR",
                "members": [
                    {"name": "Ecuador", "id": 229},
                    {"name": "Perú", "id": 230},
                ],
            },
            {"id": 29117, "name": "Años__ESTANDAR", "members": [{"name": "1950", "id": 68109}]},
        ]
    },
    "footer": {},
}

_DATA_JSON = {
    "header": {},
    "body": {
        "metadata": {"indicator_id": 4788, "indicator_name": "Población total, según sexo"},
        "data": [
            {
                "value": "3516.8",
                "source_id": 6547,
                "notes_ids": "13637",
                "iso3": "ECU",
                "dim_208": 229,
                "dim_29117": 68109,
            },
        ],
        "dimensions": [
            {
                "id": 208,
                "name": "País__ESTANDAR",
                "members": [{"name": "Ecuador", "id": 229}, {"name": "Perú", "id": 230}],
            },
            {"id": 29117, "name": "Años__ESTANDAR", "members": [{"name": "1950", "id": 68109}]},
        ],
        "sources": [{"id": 6547, "description": "CELADE - CEPAL"}],
        "footnotes": [{"id": 13637, "description": "El total no siempre coincide."}],
    },
    "footer": {},
}


@pytest.fixture(autouse=True)
def clear_cache():
    client._tree_cache.clear()
    client._dimensions_cache.clear()
    client._data_cache.clear()
    yield
    client._tree_cache.clear()
    client._dimensions_cache.clear()
    client._data_cache.clear()


async def test_search_indicadores_flattens_tree_with_area_breadcrumb(httpx_mock):
    httpx_mock.add_response(url=client._build_url("/thematic-tree", lang="es"), json=_TREE_JSON)

    result = await client.search_indicadores(query="poblacion total")

    assert result["total_catalogo"] == 3
    assert result["total"] == 1
    ind = result["indicadores"][0]
    assert ind["indicator_id"] == 4788
    assert ind["area"] == ("Clasificación temática general > Demográficos y sociales > Población")


async def test_search_indicadores_matches_on_area_breadcrumb_too(httpx_mock):
    httpx_mock.add_response(url=client._build_url("/thematic-tree", lang="es"), json=_TREE_JSON)

    result = await client.search_indicadores(query="economicos")

    assert result["total"] == 1
    assert result["indicadores"][0]["indicator_id"] == 99


async def test_search_indicadores_empty_query_returns_everything(httpx_mock):
    httpx_mock.add_response(url=client._build_url("/thematic-tree", lang="es"), json=_TREE_JSON)

    result = await client.search_indicadores()

    assert result["total"] == result["total_catalogo"] == 3


async def test_get_indicador_filters_to_ecuador_and_decodes_dimensions(httpx_mock):
    httpx_mock.add_response(
        url=client._build_url("/indicator/4788/dimensions", lang="es"), json=_DIMENSIONS_JSON
    )
    httpx_mock.add_response(
        url=client._build_url("/indicator/4788/data", lang="es", format="json", members=229),
        json=_DATA_JSON,
    )

    result = await client.get_indicador(4788, pais="Ecuador")

    assert result["pais_filtrado"] == "Ecuador"
    assert result["total_registros"] == 1
    record = result["registros"][0]
    assert record["valor"] == "3516.8"
    # The "__ESTANDAR" classification-scheme suffix is stripped for
    # readability; the member id is decoded into its name.
    assert record["País"] == "Ecuador"
    assert record["Años"] == "1950"
    assert record["iso3"] == "ECU"
    assert "notes_ids" not in record
    assert result["fuentes"][0]["description"] == "CELADE - CEPAL"
    assert result["notas"][0]["description"] == "El total no siempre coincide."


async def test_get_indicador_accent_insensitive_country_match(httpx_mock):
    httpx_mock.add_response(
        url=client._build_url("/indicator/4788/dimensions", lang="es"), json=_DIMENSIONS_JSON
    )
    httpx_mock.add_response(
        url=client._build_url("/indicator/4788/data", lang="es", format="json", members=230),
        json=_DATA_JSON,
    )

    result = await client.get_indicador(4788, pais="peru")

    # Labelled with CEPALSTAT's own member name, not the user's spelling.
    assert result["pais_filtrado"] == "Perú"


async def test_get_indicador_ambiguous_partial_country_match_raises(httpx_mock):
    dimensions = {
        "header": {},
        "body": {
            "dimensions": [
                {
                    "id": 208,
                    "name": "País__ESTANDAR",
                    "members": [
                        {"name": "Guinea", "id": 1},
                        {"name": "Guinea Ecuatorial", "id": 2},
                        {"name": "Ecuador", "id": 229},
                    ],
                }
            ]
        },
        "footer": {},
    }
    httpx_mock.add_response(
        url=client._build_url("/indicator/4788/dimensions", lang="es"), json=dimensions
    )

    with pytest.raises(ValueError, match="Guinea; Guinea Ecuatorial"):
        await client.get_indicador(4788, pais="guin")


def test_find_pais_member_prefers_exact_match_over_partial_ones():
    dimensions = [
        {
            "name": "País",
            "members": [{"name": "Guinea", "id": 1}, {"name": "Guinea Ecuatorial", "id": 2}],
        }
    ]

    assert client._find_pais_member(dimensions, "Guinea")["id"] == 1
    assert client._find_pais_member(dimensions, "ecuatorial")["id"] == 2
    assert client._find_pais_member(dimensions, "Narnia") is None


async def test_get_indicador_unknown_country_raises(httpx_mock):
    httpx_mock.add_response(
        url=client._build_url("/indicator/4788/dimensions", lang="es"), json=_DIMENSIONS_JSON
    )

    with pytest.raises(ValueError, match="4788"):
        await client.get_indicador(4788, pais="Narnia")


async def test_get_indicador_empty_pais_skips_dimensions_lookup_and_filter(httpx_mock):
    unfiltered = {
        **_DATA_JSON,
        "body": {**_DATA_JSON["body"], "data": []},
    }
    httpx_mock.add_response(
        url=client._build_url("/indicator/4788/data", lang="es", format="json"),
        json=unfiltered,
    )

    result = await client.get_indicador(4788, pais="")

    assert result["pais_filtrado"] is None
    # No /dimensions call should have been made at all -- asserted
    # implicitly: httpx_mock would raise on an unmatched request if one
    # were attempted, since only the /data route above was registered.


async def test_thematic_tree_is_cached_across_calls(httpx_mock):
    httpx_mock.add_response(url=client._build_url("/thematic-tree", lang="es"), json=_TREE_JSON)

    first = await client.search_indicadores(query="poblacion")
    second = await client.search_indicadores(query="pobreza")

    assert first["total_catalogo"] == second["total_catalogo"] == 3


_BOLIVIA_DIMENSIONS = [
    {
        "name": "País__ESTANDAR",
        "members": [
            {"name": "Bolivia (Estado Plurinacional de)", "id": 221},
            {"name": "Mercado Común del Sur (MERCOSUR)", "id": 31809},
            {
                "name": "Mercado Común del Sur (MERCOSUR), Bolivia (Estado Plurinacional de) y Chile",
                "id": 46573,
            },
            {"name": "Perú", "id": 244},
            {"name": "Trinidad y Tabago", "id": 300},
            {"name": "Guinea", "id": 1},
            {"name": "Guinea Ecuatorial", "id": 2},
        ],
    }
]


@pytest.mark.parametrize("pais", ["Bolivia", "bolivia", "BOL", "Bolivia (Estado Plurinacional de)"])
def test_find_pais_member_bolivia_ignores_aggregates_that_mention_it(pais):
    assert client._find_pais_member(_BOLIVIA_DIMENSIONS, pais)["id"] == 221


@pytest.mark.parametrize("pais", ["Peru", "perú", "PER"])
def test_find_pais_member_peru_accent_and_iso3(pais):
    assert client._find_pais_member(_BOLIVIA_DIMENSIONS, pais)["id"] == 244


def test_find_pais_member_aggregate_only_when_named():
    assert client._find_pais_member(_BOLIVIA_DIMENSIONS, "MERCOSUR")["id"] == 31809
    assert client._find_pais_member(_BOLIVIA_DIMENSIONS, "Mercado Común del Sur")["id"] == 31809
    full = "Mercado Común del Sur (MERCOSUR), Bolivia (Estado Plurinacional de) y Chile"
    assert client._find_pais_member(_BOLIVIA_DIMENSIONS, full)["id"] == 46573


def test_find_pais_member_keeps_real_countries_with_y_in_the_name():
    assert client._find_pais_member(_BOLIVIA_DIMENSIONS, "tabago")["id"] == 300


def test_find_pais_member_genuine_ambiguity_lists_only_real_candidates():
    with pytest.raises(ValueError, match="Guinea; Guinea Ecuatorial") as exc:
        client._find_pais_member(_BOLIVIA_DIMENSIONS, "guin")
    assert "MERCOSUR" not in str(exc.value)


def test_find_pais_member_ambiguous_aggregates_when_only_they_match():
    dims = [
        {
            "name": "País",
            "members": [
                {"name": "Grupo Sur, Bolivia y Chile", "id": 1},
                {"name": "Grupo Sur, Perú y Chile", "id": 2},
            ],
        }
    ]
    with pytest.raises(ValueError, match="ambiguo"):
        client._find_pais_member(dims, "grupo sur")


async def test_get_indicador_flags_possible_series_break(httpx_mock):
    dims = {
        "header": {},
        "body": {"dimensions": _BOLIVIA_DIMENSIONS + [{"name": "Años", "members": []}]},
        "footer": {},
    }
    httpx_mock.add_response(
        url=client._build_url("/indicator/4891/dimensions", lang="es"), json=dims
    )
    data = {
        "header": {},
        "body": {
            "metadata": {"unit": "Porcentaje sobre el total de hogares"},
            "dimensions": [
                {"id": 208, "name": "País__ESTANDAR", "members": [{"id": 244, "name": "Perú"}]},
                {
                    "id": 29117,
                    "name": "Años__ESTANDAR",
                    "members": [{"id": 1, "name": "2022"}, {"id": 2, "name": "2023"}],
                },
            ],
            "data": [
                {"value": "55.2", "dim_208": 244, "dim_29117": 1},
                {"value": "89.6", "dim_208": 244, "dim_29117": 2},
            ],
        },
        "footer": {},
    }
    httpx_mock.add_response(
        url=client._build_url("/indicator/4891/data", lang="es", format="json", members=244),
        json=data,
    )

    result = await client.get_indicador(4891, pais="PER")

    (quiebre,) = result["posible_quiebre_serie"]
    assert (quiebre["desde"], quiebre["hasta"], quiebre["salto_pp"]) == (2022, 2023, 34.4)


def test_detectar_quiebres_ignores_small_moves_and_non_percentage_units():
    rows = [
        {"País": "Perú", "Años": "2022", "valor": "50"},
        {"País": "Perú", "Años": "2023", "valor": "60"},
    ]
    assert client._detectar_quiebres(rows, "Porcentaje") == []
    big = [{**rows[0], "valor": "10"}, {**rows[1], "valor": "90"}]
    assert client._detectar_quiebres(big, "Millones de dólares") == []
    assert len(client._detectar_quiebres(big, "Porcentaje")) == 1


# Shape of the live English answers (2026-12-25): dimension names are
# translated, member ids are not.
_DIMENSIONS_EN = [
    {
        "id": 208,
        "name": "Country__ESTANDAR",
        "members": [{"name": "Ecuador", "id": 229}, {"name": "Brazil", "id": 222}],
    },
    {
        "id": 29117,
        "name": "Years__ESTANDAR",
        "members": [{"name": "2022", "id": 1}, {"name": "2023", "id": 2}],
    },
]


def _body(**body) -> dict:
    return {"header": {}, "body": body, "footer": {}}


async def test_get_indicador_in_english_filters_and_detects_breaks(httpx_mock):
    httpx_mock.add_response(
        url=client._build_url("/indicator/7/dimensions", lang="en"),
        json=_body(dimensions=_DIMENSIONS_EN),
    )
    httpx_mock.add_response(
        url=client._build_url("/indicator/7/data", lang="en", format="json", members=229),
        json=_body(
            metadata={"unit": "Percentage"},
            dimensions=_DIMENSIONS_EN,
            data=[
                {"value": "10", "dim_208": 229, "dim_29117": 1},
                {"value": "60", "dim_208": 229, "dim_29117": 2},
            ],
        ),
    )

    result = await client.get_indicador(7, lang="en")

    assert result["pais_filtrado"] == "Ecuador"
    assert result["posible_quiebre_serie"][0]["salto_pp"] == 50.0


async def test_get_indicador_in_english_accepts_iso3(httpx_mock):
    httpx_mock.add_response(
        url=client._build_url("/indicator/7/dimensions", lang="en"),
        json=_body(dimensions=_DIMENSIONS_EN),
    )
    spanish = [{"id": 208, "name": "País__ESTANDAR", "members": [{"name": "Brasil", "id": 222}]}]
    httpx_mock.add_response(
        url=client._build_url("/indicator/7/dimensions", lang="es"), json=_body(dimensions=spanish)
    )

    assert (await client._resolve_pais(7, "BRA", "en"))["name"] == "Brazil"


async def test_get_indicador_without_country_dimension_says_so(httpx_mock):
    dims = [{"id": 1, "name": "Años__ESTANDAR"}, {"id": 2, "name": "Ciudades__ESTANDAR"}]
    httpx_mock.add_response(
        url=client._build_url("/indicator/4419/dimensions", lang="es"), json=_body(dimensions=dims)
    )

    with pytest.raises(ValueError, match=r"no se desagrega por país.*Años, Ciudades.*pais=\"\""):
        await client.get_indicador(4419)


def test_detectar_quiebres_keeps_series_split_by_years_of_schooling():
    # "Años de estudios" is a breakdown (indicator 5502), not the year.
    rows = [
        {"Años de estudios_SAE": tramo, "Años": year, "valor": valor}
        for tramo, year, valor in (("1 a 6", "2022", "10"), ("7 a 12", "2023", "90"))
    ]
    assert client._detectar_quiebres(rows, "Porcentaje") == []
    rows.append({"Años de estudios_SAE": "1 a 6", "Años": "2023", "valor": "80"})
    assert len(client._detectar_quiebres(rows, "Porcentaje")) == 1


async def test_reliability_notes_and_projections_reach_record_and_text(httpx_mock):
    from mcp.server.mcpserver import MCPServer

    from tools.get_cepalstat_indicador import register_get_cepalstat_indicador_tool

    years = {"id": 29117, "name": "Años__ESTANDAR"}
    years["members"] = [
        {"name": "2003", "id": 1},
        {"name": "2004", "id": 2},
        {"name": "2999", "id": 3},
    ]
    note = "Dato posiblemente no representativo. Se basa en menos de 30 observaciones"
    httpx_mock.add_response(
        url=client._build_url("/indicator/3343/data", lang="es", format="json"),
        json=_body(
            metadata={"unit": "Porcentaje", "data_features": "Estimaciones y proyecciones"},
            dimensions=[years],
            data=[
                {"value": "34", "notes_ids": "13639", "dim_29117": 1},
                {"value": "9.6", "notes_ids": "", "dim_29117": 2},
                {"value": "9.1", "notes_ids": "", "dim_29117": 3},
            ],
            footnotes=[{"id": 13639, "description": note}],
        ),
    )
    mcp = MCPServer("t")
    register_get_cepalstat_indicador_tool(mcp)
    fn = mcp._tool_manager.get_tool("get_cepalstat_indicador").fn

    result = await fn(3343, pais="")
    data, text = result.structured_content, result.content[0].text

    # Newest observed year first, then the projections.
    assert [r["Años"] for r in data["registros"]] == ["2004", "2003", "2999"]
    assert data["registros"][1]["notas_ids"] == [13639]
    assert "notas_ids" not in data["registros"][0]
    assert [r.get("proyeccion") for r in data["registros"]] == [None, None, True]
    assert "aviso_proyecciones" in data
    assert "- 34 [Años=2003] (nota 13639)" in text
    assert "- 9.1 [Años=2999] (proyección)" in text
    assert f"- nota 13639: {note}" in text
    assert "Características: Estimaciones y proyecciones" in text


def test_float32_noise_is_removed_and_real_decimals_are_kept():
    # Indicator 3328, Ecuador 2001: the API prints 63.7 as 63.70000076293945.
    assert client._unwiden(63.70000076293945) == 63.7
    assert client._unwiden("63.70000076293945") == "63.7"
    assert client._unwiden("48") == "48"
    assert client._unwiden("s/d") == "s/d"
    assert client._unwiden(48) == 48
    assert client._unwiden(18103660.123) == 18103660.123
    assert client._unwiden(None) is None


_LATAM = ["Ecuador", "República Dominicana", "Guayana Francesa", "República Checa"]


@pytest.mark.parametrize("pais", ["CAN", "FRA", "CHE", "che", "EST"])
async def test_iso3_code_without_a_member_is_never_another_country(httpx_mock, pais):
    # "CAN" is inside "Republica DominiCANa" and "EST" inside "Bolivia (ESTado ...)".
    nombres = [*_LATAM, "Bolivia (Estado Plurinacional de)"]
    dims = [{"name": "País", "members": [{"name": n, "id": i} for i, n in enumerate(nombres)]}]
    httpx_mock.add_response(
        url=f"{client._BASE}/indicator/7/dimensions?lang=es", json=_body(dimensions=dims)
    )

    with pytest.raises(ValueError, match="no está entre sus países"):
        await client.get_indicador(7, pais=pais)


async def test_latam_compares_latest_year_and_cepals_average(httpx_mock):
    members = [
        {"name": "Ecuador", "id": 229},
        {"name": "Perú", "id": 230},
        {"name": "América Latina", "id": 900},
        {"name": "España", "id": 300},
    ]
    country = {"id": 208, "name": "País__ESTANDAR", "members": members}
    years = {
        "id": 29117,
        "name": "Años__ESTANDAR",
        "members": [{"name": "2024", "id": 1}, {"name": "2025", "id": 2}],
    }
    httpx_mock.add_response(json={"body": {"dimensions": [country, years]}})
    rows = [(229, 1, "3"), (229, 2, "4"), (230, 1, "5"), (900, 2, "6")]
    httpx_mock.add_response(
        json={
            "body": {
                "dimensions": [country, years],
                "data": [{"dim_208": p, "dim_29117": y, "value": v} for p, y, v in rows],
            }
        }
    )

    result = await client.get_indicador(127, pais="LATAM")

    assert httpx_mock.get_requests()[1].url.params["members"] == "229,230,900"
    assert [(r["País"], r["Años"], r["valor"]) for r in result["registros"]] == [
        ("América Latina", "2025", "6"),
        ("Ecuador", "2025", "4"),
        ("Perú", "2024", "5"),
    ]
    assert "puede diferir" in result["aviso_comparacion"]


def test_country_lists_split_on_semicolons_or_iso_codes():
    assert client._lista_paises("Ecuador;Perú") == ["Ecuador", "Perú"]
    assert client._lista_paises("ECU, PER") == ["ECU", "PER"]
    assert client._lista_paises("Bonaire, San Eustaquio y Saba") == []
    assert client._lista_paises("Ecuador") == []


async def test_latam_with_a_range_keeps_the_history_and_every_country_in_text(httpx_mock):
    members = [{"name": "Ecuador", "id": 229}, {"name": "Perú", "id": 230}]
    country = {"id": 208, "name": "País__ESTANDAR", "members": members}
    years = {
        "id": 29117,
        "name": "Años__ESTANDAR",
        "members": [{"name": str(y), "id": y} for y in range(1600, 2001)],
    }
    httpx_mock.add_response(json={"body": {"dimensions": [country, years]}})
    rows = [
        {"dim_208": p, "dim_29117": y, "value": "1"} for p in (229, 230) for y in range(1600, 2001)
    ]
    httpx_mock.add_response(json={"body": {"dimensions": [country, years], "data": rows}})
    from mcp.server.mcpserver import MCPServer

    from tools.get_cepalstat_indicador import register_get_cepalstat_indicador_tool

    mcp = MCPServer("t")
    register_get_cepalstat_indicador_tool(mcp)
    fn = mcp._tool_manager.get_tool("get_cepalstat_indicador").fn

    first = await fn(127, pais="LATAM", desde=1601)
    assert first.structured_content["total_registros"] == 800
    assert first.structured_content["metadatos"]["paginacion"]["siguiente"] == {"offset": 300}
    assert "repite con offset=300)" in first.content[0].text
    assert "- 1 [País=Ecuador, Años=2000]" in first.content[0].text
    assert "- 1 [País=Perú, Años=2000]" in first.content[0].text


async def test_pages_return_every_row_once_even_when_cut_by_size(httpx_mock, monkeypatch):
    monkeypatch.setenv("ECUADOR_MCP_MAX_RESPONSE_BYTES", "8000")
    years = {"id": 29117, "name": "Años__ESTANDAR"}
    years["members"] = [{"name": str(y), "id": y} for y in range(1700, 2001)]
    rows = [{"dim_29117": y, "value": str(y)} for y in range(1700, 2001)]
    httpx_mock.add_response(json=_body(dimensions=[years], data=rows))  # one download
    from mcp.server.mcpserver import MCPServer

    from tools.get_cepalstat_indicador import register_get_cepalstat_indicador_tool

    mcp = MCPServer("t")
    register_get_cepalstat_indicador_tool(mcp)
    fn = mcp._tool_manager.get_tool("get_cepalstat_indicador").fn

    vistos: list[str] = []
    offset = 0
    while offset is not None:
        result = await fn(127, pais="", offset=offset)
        data, text = result.structured_content, result.content[0].text
        vistos += [r["Años"] for r in data["registros"]]
        siguiente = data["metadatos"]["paginacion"]["siguiente"]
        offset = siguiente["offset"] if siguiente else None
        if offset is not None:
            assert f"repite con offset={offset})" in text

    assert vistos == [str(y) for y in range(2000, 1699, -1)]
