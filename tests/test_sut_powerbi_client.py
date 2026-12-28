import json

import httpx
import pytest

from helpers.sources import sut_powerbi_client as sut

_RESOURCE_KEY = "19718e1d-8f2d-4aa5-9528-80af28eaacfa"

# A trimmed but structurally real modelsAndExploration response: one
# section, one visual with a Column + a Measure + a HierarchyLevel field
# (the three shapes _spec_from_select_item must handle), plus a visual
# with no config (text box) and one whose HierarchyLevel is missing
# PropertyVariationSource (the real shape that crashed an earlier,
# throwaway version of this scraper on indiEstrategiasEmpleabilidad) --
# both must be skipped without raising.
_EXPLORATION_RESPONSE = {
    "models": [{"id": 1734940, "dbName": "57bf8b8e-ec0f-4a41-ad85-b5d6a69c9d2c"}],
    "exploration": {
        "reportId": 1720799,
        "sections": [
            {
                "displayName": "Evolución contratos",
                "visualContainers": [
                    {"config": None},
                    {
                        "config": (
                            '{"singleVisual":{"prototypeQuery":{'
                            '"From":[{"Name":"m","Entity":"Medidas","Type":0},'
                            '{"Name":"c","Entity":"Calendario_","Type":0},'
                            '{"Name":"p","Entity":"public contratos","Type":0}],'
                            '"Select":['
                            '{"Measure":{"Expression":{"SourceRef":{"Source":"m"}},'
                            '"Property":"Cantidad de Contratos"}},'
                            '{"Column":{"Expression":{"SourceRef":{"Source":"c"}},'
                            '"Property":"Mes"}},'
                            '{"HierarchyLevel":{"Expression":{"Hierarchy":{"Expression":'
                            '{"PropertyVariationSource":{"Expression":{"SourceRef":'
                            '{"Source":"p"}},"Name":"Variación","Property":"fecha_inicio_new"}},'
                            '"Hierarchy":"Jerarquía de fechas"}},"Level":"Año"}}'
                            "]}}}"
                        )
                    },
                    {
                        "config": (
                            '{"singleVisual":{"prototypeQuery":{'
                            '"From":[{"Name":"x","Entity":"Some Table","Type":0}],'
                            '"Select":[{"HierarchyLevel":{"Expression":{"Hierarchy":'
                            '{"Expression":{"SourceRef":{"Source":"x"}}}},"Level":"Año"}}]'
                            "}}}"
                        )
                    },
                ],
            }
        ],
    },
}


@pytest.fixture(autouse=True)
def clear_cache():
    sut._schema_cache.clear()
    yield
    sut._schema_cache.clear()


def test_list_indicadores_returns_eight_fixed_dashboards():
    indicadores = sut.list_indicadores()

    assert len(indicadores) == 8
    keys = {i["indicador"] for i in indicadores}
    assert "contratos" in keys
    indicadores[0]["indicador"] = "mutated"
    assert sut.list_indicadores()[0]["indicador"] != "mutated"


@pytest.mark.asyncio
async def test_get_indicador_schema_parses_column_measure_and_hierarchy(httpx_mock):
    httpx_mock.add_response(
        url=f"{sut._BASE}/public/reports/{_RESOURCE_KEY}/modelsAndExploration",
        json=_EXPLORATION_RESPONSE,
    )

    result = await sut.get_indicador_schema("contratos")

    assert result["indicador"] == "contratos"
    campos = set(result["campos"])
    assert "Medidas.Cantidad de Contratos [medida]" in campos
    assert "Calendario_.Mes" in campos
    assert "public contratos.fecha_inicio_new [Año]" in campos
    # The malformed hierarchy visual (no PropertyVariationSource) and the
    # config-less visual must not crash the fetch or appear as fields.
    assert not any("Some Table" in c for c in campos)


@pytest.mark.asyncio
async def test_get_indicador_schema_rejects_unknown_indicador():
    with pytest.raises(ValueError, match="no reconocido"):
        await sut.get_indicador_schema("no-existe")


@pytest.mark.asyncio
async def test_get_indicador_schema_caches_bootstrap(httpx_mock):
    httpx_mock.add_response(
        url=f"{sut._BASE}/public/reports/{_RESOURCE_KEY}/modelsAndExploration",
        json=_EXPLORATION_RESPONSE,
    )

    first = await sut.get_indicador_schema("contratos")
    second = await sut.get_indicador_schema("contratos")

    assert first == second
    assert len(httpx_mock.get_requests()) == 1


def test_decode_dsr_matches_ground_truth_read_off_the_live_dashboard():
    # Real (trimmed) response shape for the "Evolución mensual" query,
    # decoded values cross-checked 2026-08-30 against numbers read
    # directly off the live Power BI dashboard's own "Show as a table"
    # export (enero 2015 = 92,306; febrero 2015 = 55,571).
    data = {
        "descriptor": {
            "Select": [
                {"Value": "M0", "Name": "Medidas.Cantidad de Contratos"},
                {"Value": "G0", "Name": "Calendario_.Mes"},
                {
                    "Value": "G1",
                    "Name": "public contratos.fecha_inicio_new.Variación.Jerarquía de fechas.Año",
                },
            ]
        },
        "dsr": {
            "DS": [
                {
                    "PH": [
                        {
                            "DM0": [
                                {
                                    "S": [
                                        {"N": "G0", "T": 1, "DN": "D0"},
                                        {"N": "G1", "T": 4},
                                        {"N": "M0", "T": 4},
                                    ],
                                    "C": [0, 2015, 92306],
                                },
                                {"C": [1, 55571], "R": 2},
                                # Row 3: month resets (new schema-order value
                                # for G0) but year repeats -- R=2 keeps year,
                                # C supplies month index + count.
                                {"C": [2, 56583], "R": 2},
                            ]
                        }
                    ],
                    "ValueDicts": {"D0": ["ene", "feb", "mar"]},
                }
            ]
        },
    }

    rows = sut._decode_dsr(data)

    assert rows == [
        {
            "Calendario_.Mes": "ene",
            "public contratos.fecha_inicio_new.Variación.Jerarquía de fechas.Año": 2015,
            "Medidas.Cantidad de Contratos": 92306,
        },
        {
            "Calendario_.Mes": "feb",
            "public contratos.fecha_inicio_new.Variación.Jerarquía de fechas.Año": 2015,
            "Medidas.Cantidad de Contratos": 55571,
        },
        {
            "Calendario_.Mes": "mar",
            "public contratos.fecha_inicio_new.Variación.Jerarquía de fechas.Año": 2015,
            "Medidas.Cantidad de Contratos": 56583,
        },
    ]


def test_decode_dsr_null_mask_sets_value_to_none():
    data = {
        "descriptor": {
            "Select": [{"Value": "G0", "Name": "campo.a"}, {"Value": "M0", "Name": "campo.b"}]
        },
        "dsr": {
            "DS": [
                {
                    "PH": [
                        {
                            "DM0": [
                                {"S": [{"N": "G0", "T": 1}, {"N": "M0", "T": 4}], "C": [1, 10]},
                                # Ø=1 -> bit 0 (G0) is null this row; only
                                # M0's new value (20) appears in C.
                                {"C": [20], "Ø": 1},
                            ]
                        }
                    ],
                    "ValueDicts": {},
                }
            ]
        },
    }

    rows = sut._decode_dsr(data)

    assert rows[1] == {"campo.a": None, "campo.b": 20}


@pytest.mark.asyncio
async def test_query_indicador_rejects_unknown_campo(httpx_mock):
    httpx_mock.add_response(
        url=f"{sut._BASE}/public/reports/{_RESOURCE_KEY}/modelsAndExploration",
        json=_EXPLORATION_RESPONSE,
    )

    with pytest.raises(ValueError, match="no existe en 'contratos'"):
        await sut.query_indicador("contratos", campos=["no.existe"])


@pytest.mark.asyncio
async def test_query_indicador_rejects_measure_as_filter(httpx_mock):
    httpx_mock.add_response(
        url=f"{sut._BASE}/public/reports/{_RESOURCE_KEY}/modelsAndExploration",
        json=_EXPLORATION_RESPONSE,
    )

    with pytest.raises(ValueError, match="columna, no una medida"):
        await sut.query_indicador(
            "contratos",
            campos=["Calendario_.Mes"],
            filtros={"Medidas.Cantidad de Contratos [medida]": "5"},
        )


@pytest.mark.asyncio
async def test_query_indicador_sends_resource_key_header_and_decodes_response(httpx_mock):
    httpx_mock.add_response(
        url=f"{sut._BASE}/public/reports/{_RESOURCE_KEY}/modelsAndExploration",
        json=_EXPLORATION_RESPONSE,
    )
    query_response = {
        "results": [
            {
                "result": {
                    "data": {
                        "descriptor": {"Select": [{"Value": "G0", "Name": "Calendario_.Mes"}]},
                        "dsr": {
                            "DS": [
                                {
                                    "PH": [
                                        {
                                            "DM0": [
                                                {"S": [{"N": "G0", "T": 1, "DN": "D0"}], "C": [0]}
                                            ]
                                        }
                                    ],
                                    "ValueDicts": {"D0": ["ene"]},
                                }
                            ]
                        },
                    }
                }
            }
        ]
    }
    httpx_mock.add_response(
        method="POST",
        url=f"{sut._BASE}/public/reports/querydata?synchronous=true",
        json=query_response,
    )

    result = await sut.query_indicador("contratos", campos=["Calendario_.Mes"])

    assert result["filas"] == [{"Calendario_.Mes": "ene"}]
    requests = httpx_mock.get_requests(url=f"{sut._BASE}/public/reports/querydata?synchronous=true")
    assert len(requests) == 1
    assert requests[0].headers["x-powerbi-resourcekey"] == _RESOURCE_KEY


@pytest.mark.asyncio
async def test_query_indicador_returns_empty_rows_when_response_has_no_data(httpx_mock):
    httpx_mock.add_response(
        url=f"{sut._BASE}/public/reports/{_RESOURCE_KEY}/modelsAndExploration",
        json=_EXPLORATION_RESPONSE,
    )
    httpx_mock.add_response(
        method="POST",
        url=f"{sut._BASE}/public/reports/querydata?synchronous=true",
        json={"results": [{"result": {}}]},
    )

    result = await sut.query_indicador("contratos", campos=["Calendario_.Mes"])

    assert result["filas"] == []


# denuncias_publico/encuentra_empleo ship a report layout where
# visualContainers carry no "config" at all (id/x/y/z/width/height/
# objectName only) -- confirmed live 2026-08-31. _MANUAL_CAMPOS is the
# recovery path: fields captured by driving the real dashboard in a
# browser, merged on top of whatever _collect_fields finds (nothing, for
# these two). An exploration response shaped that way is the realistic
# fixture here, not the config-bearing one used above.
_EMPTY_VISUALCONTAINER_EXPLORATION = {
    "models": [{"id": 718086, "dbName": "5fff07ab-7193-4a8e-8d6d-70e1cd993ea3"}],
    "exploration": {
        "reportId": 619692,
        "sections": [
            {
                "displayName": "Denuncias",
                "visualContainers": [
                    {
                        "id": 1,
                        "x": 0.0,
                        "y": 0.0,
                        "z": 0.0,
                        "width": 0.0,
                        "height": 0.0,
                        "objectName": "abc",
                    }
                ],
            }
        ],
    },
}


@pytest.mark.asyncio
async def test_get_indicador_schema_falls_back_to_manual_campos_when_layout_has_no_config(
    httpx_mock,
):
    httpx_mock.add_response(
        url=f"{sut._BASE}/public/reports/{sut._INDICADORES_BY_KEY['denuncias_publico']['resource_key']}/modelsAndExploration",
        json=_EMPTY_VISUALCONTAINER_EXPLORATION,
    )

    result = await sut.get_indicador_schema("denuncias_publico")

    assert "REGISTROS.Cantidad denuncias [medida]" in result["campos"]
    assert "REGISTROS.5.-Motivo de la Denuncia" in result["campos"]


def test_build_select_item_for_aggregated_sum_kind():
    spec = sut._MANUAL_CAMPOS["encuentra_empleo"]["CONSOLIDADO.Número de Personas [medida]"]

    item = sut._build_select_item(spec, "c")

    assert item["Aggregation"]["Function"] == 0
    assert item["Aggregation"]["Expression"]["Column"]["Property"] == "Número de Personas"
    assert item["Name"] == "Sum(CONSOLIDADO.Número de Personas)"


@pytest.mark.asyncio
async def test_query_indicador_encuentra_empleo_uses_aggregation_and_decodes_rows(httpx_mock):
    resource_key = sut._INDICADORES_BY_KEY["encuentra_empleo"]["resource_key"]
    empty_exploration = {
        "models": [{"id": 1729056, "dbName": "671ccb31-bf9d-4651-ac16-8e553c0428fe"}],
        "exploration": {"reportId": 1715110, "sections": []},
    }
    httpx_mock.add_response(
        url=f"{sut._BASE}/public/reports/{resource_key}/modelsAndExploration",
        json=empty_exploration,
    )
    query_response = {
        "results": [
            {
                "result": {
                    "data": {
                        "descriptor": {
                            "Select": [
                                {"Value": "G0", "Name": "CONSOLIDADO.Encuentra Empleo"},
                                {"Value": "M0", "Name": "Sum(CONSOLIDADO.Número de Personas)"},
                            ]
                        },
                        "dsr": {
                            "DS": [
                                {
                                    "PH": [
                                        {
                                            "DM0": [
                                                {
                                                    "S": [
                                                        {"N": "G0", "T": 1, "DN": "D0"},
                                                        {"N": "M0", "T": 4},
                                                    ],
                                                    "C": [0, 26033],
                                                }
                                            ]
                                        }
                                    ],
                                    "ValueDicts": {"D0": ["REGISTRADOS"]},
                                }
                            ]
                        },
                    }
                }
            }
        ]
    }
    httpx_mock.add_response(
        method="POST",
        url=f"{sut._BASE}/public/reports/querydata?synchronous=true",
        json=query_response,
    )

    result = await sut.query_indicador(
        "encuentra_empleo",
        campos=["CONSOLIDADO.Encuentra Empleo", "CONSOLIDADO.Número de Personas [medida]"],
    )

    assert result["filas"] == [
        {
            "CONSOLIDADO.Encuentra Empleo": "REGISTRADOS",
            "CONSOLIDADO.Número de Personas [medida]": 26033,
        }
    ]
    request = httpx_mock.get_requests(url=f"{sut._BASE}/public/reports/querydata?synchronous=true")[
        0
    ]
    sent = request.content.decode("utf-8")
    assert '"Function": 0' in sent or '"Function":0' in sent


# --- Consejo de la Judicatura (second cluster, newer report layouts) -------

_JUD_KEY = "789ae560-e736-437e-9aef-85564a353257"
_JUD_BASE = sut._JUDICATURA_BASE
_PBIR_DOC = (
    '{"pages":{"pages":[{"content":{"visuals":[{"query":{"queryState":{"Rows":'
    '{"projections":['
    '{"field":{"Column":{"Expression":{"SourceRef":{"Entity":"CUB EST_PROD"}},"Property":"Juez"}}},'
    '{"field":{"Measure":{"Expression":{"SourceRef":{"Entity":"CUB EST_PROD"}},"Property":"Promedio"}}},'
    '{"field":{"Aggregation":{"Expression":{"Column":{"Expression":{"SourceRef":'
    '{"Entity":"CUB EST_PROD"}},"Property":"Tramite"}},"Function":0}}},'
    '{"field":{"Aggregation":{"Expression":{"Column":{"Expression":{"SourceRef":'
    '{"Entity":"CUB EST_PROD"}},"Property":"Corte"}},"Function":3}}},'
    '{"field":{"Column":{"Expression":{"SourceRef":{"Entity":"LocalDateTable_x"}},"Property":"Año"}}}'
    "]}}}}]}}]}}"
)
_JUD_EXPLORATION = {
    "models": [{"id": 4541304, "dbName": "f8d9cd7d-d1fb-4af6-8219-7ecd87a5d32c"}],
    "exploration": {
        "reportId": "4577594",
        "sections": [{"visualContainers": [{"id": 1, "objectName": "abc"}]}],
        "explorationContent": {"explorationDocument": _PBIR_DOC},
    },
}


def test_list_indicadores_defaults_to_sut_and_filters_by_fuente():
    assert len(sut.list_indicadores()) == 8
    assert all(i["fuente"] == "sut" for i in sut.list_indicadores())
    jud = sut.list_indicadores("judicatura")
    assert len(jud) == 10
    assert {"audiencias", "productividad_jueces", "supa"} <= {i["indicador"] for i in jud}
    assert all(i["base"] == _JUD_BASE for i in jud)
    with pytest.raises(ValueError, match="Fuente 'x'"):
        sut.list_indicadores("x")


@pytest.mark.asyncio
async def test_judicatura_schema_uses_its_own_cluster_and_falls_back_to_entity_walk(httpx_mock):
    httpx_mock.add_response(
        url=f"{_JUD_BASE}/public/reports/{_JUD_KEY}/modelsAndExploration",
        json=_JUD_EXPLORATION,
    )

    result = await sut.get_indicador_schema("productividad_jueces", "judicatura")

    assert result["fuente"] == "judicatura"
    # An aggregated column also stays queryable as a plain column (filters);
    # unsupported aggregation codes (Corte, Function 3) and hidden
    # LocalDateTable_ entities add nothing beyond that plain column.
    assert result["campos"] == [
        "CUB EST_PROD.Corte",
        "CUB EST_PROD.Juez",
        "CUB EST_PROD.Promedio [medida]",
        "CUB EST_PROD.Tramite",
        "CUB EST_PROD.Tramite [suma]",
    ]


@pytest.mark.asyncio
async def test_indicador_is_scoped_to_its_fuente():
    with pytest.raises(ValueError, match="no reconocido en la fuente 'sut'"):
        await sut.get_indicador_schema("audiencias")
    with pytest.raises(ValueError, match="no reconocido en la fuente 'judicatura'"):
        await sut.get_indicador_schema("contratos", "judicatura")


@pytest.mark.asyncio
async def test_judicatura_query_posts_to_its_cluster_with_aggregation_and_filter(httpx_mock):
    httpx_mock.add_response(
        url=f"{_JUD_BASE}/public/reports/{_JUD_KEY}/modelsAndExploration",
        json=_JUD_EXPLORATION,
    )
    httpx_mock.add_response(
        method="POST",
        url=f"{_JUD_BASE}/public/reports/querydata?synchronous=true",
        json={
            "results": [
                {
                    "result": {
                        "data": {
                            "descriptor": {
                                "Select": [
                                    {"Value": "G0", "Name": "CUB EST_PROD.Juez"},
                                    {"Value": "M0", "Name": "suma(CUB EST_PROD.Tramite)"},
                                ]
                            },
                            "dsr": {
                                "DS": [
                                    {
                                        "PH": [
                                            {
                                                "DM0": [
                                                    {
                                                        "S": [
                                                            {"N": "G0", "T": 1},
                                                            {"N": "M0", "T": 4},
                                                        ],
                                                        "C": ["ANA", 12],
                                                    }
                                                ]
                                            }
                                        ]
                                    }
                                ]
                            },
                        }
                    }
                }
            ]
        },
    )

    result = await sut.query_indicador(
        "productividad_jueces",
        ["CUB EST_PROD.Juez", "CUB EST_PROD.Tramite [suma]"],
        filtros={"CUB EST_PROD.Juez": "ANA"},
        fuente="judicatura",
    )

    assert result["filas"] == [{"CUB EST_PROD.Juez": "ANA", "CUB EST_PROD.Tramite [suma]": 12}]
    request = httpx_mock.get_requests(url=f"{_JUD_BASE}/public/reports/querydata?synchronous=true")[
        0
    ]
    assert request.headers["x-powerbi-resourcekey"] == _JUD_KEY
    select = json.loads(request.content)["queries"][0]["Query"]["Commands"][0][
        "SemanticQueryDataShapeCommand"
    ]["Query"]["Select"]
    assert select[1]["Aggregation"]["Function"] == 0


def test_decode_dsr_single_column_group_entries():
    data = {
        "descriptor": {"Select": [{"Value": "G0", "Name": "t.Canton"}]},
        "dsr": {
            "DS": [
                {
                    "PH": [
                        {
                            "DM0": [
                                {"S": [{"N": "G0", "T": 1}], "G0": "A"},
                                {"G0": "B"},
                            ]
                        }
                    ]
                }
            ]
        },
    }

    assert sut._decode_dsr(data) == [{"t.Canton": "A"}, {"t.Canton": "B"}]


def test_select_item_aggregation_becomes_suma_field():
    spec = sut._spec_from_select_item(
        {
            "Aggregation": {
                "Expression": {
                    "Column": {"Expression": {"SourceRef": {"Source": "a"}}, "Property": "Contador"}
                },
                "Function": 0,
            }
        },
        {"a": "CUB EST_CUB_AUDIENCIAS"},
    )

    assert spec["kind"] == "aggregation"
    assert sut._field_label(
        spec["entity"], spec["property"], spec["kind"], None, spec["function"]
    ) == ("CUB EST_CUB_AUDIENCIAS.Contador [suma]")


def test_literal_value_escapes_single_quotes_and_defaults_to_string():
    assert sut._literal_value({"kind": "column"}, "O'Brien") == "'O''Brien'"
    assert sut._literal_value({"kind": "column"}, "2024") == "'2024'"


def test_literal_value_emits_typed_literals_from_data_type():
    assert sut._literal_value({"data_type": "int"}, "2024") == "2024L"
    assert sut._literal_value({"data_type": "decimal"}, "1.5") == "1.5D"
    assert sut._literal_value({"data_type": "bool"}, "True") == "true"
    # unparsable value for a numeric column falls back to a safe string
    assert sut._literal_value({"data_type": "int"}, "abc'") == "'abc" + "''" + "'"


def test_spec_from_select_item_reads_named_data_type_when_present():
    col = {"Expression": {"SourceRef": {"Source": "a"}}, "Property": "Anio"}
    typed = {"Column": {**col, "DataType": "Int64"}}
    assert sut._spec_from_select_item(typed, {"a": "E"})["data_type"] == "int"
    assert "data_type" not in sut._spec_from_select_item({"Column": col}, {"a": "E"})


def _where_literal(httpx_mock):
    sent = json.loads(httpx_mock.get_requests()[-1].content)
    query = sent["queries"][0]["Query"]["Commands"][0]["SemanticQueryDataShapeCommand"]["Query"]
    return query["Where"][0]["Condition"]["In"]["Values"][0][0]["Literal"]["Value"]


def _setup_empty_query(httpx_mock):
    httpx_mock.add_response(
        url=f"{sut._BASE}/public/reports/{_RESOURCE_KEY}/modelsAndExploration",
        json=_EXPLORATION_RESPONSE,
    )
    httpx_mock.add_response(
        method="POST",
        url=f"{sut._BASE}/public/reports/querydata?synchronous=true",
        json={"results": [{"result": {}}]},
    )


@pytest.mark.asyncio
async def test_query_indicador_escapes_filter_quote_and_clamps_limite(httpx_mock):
    _setup_empty_query(httpx_mock)

    result = await sut.query_indicador(
        "contratos",
        campos=["Calendario_.Mes"],
        filtros={"Calendario_.Mes": "O'Higgins"},
        limite=10_000_000,
    )

    request = httpx_mock.get_requests(url=f"{sut._BASE}/public/reports/querydata?synchronous=true")[
        0
    ]
    body = json.loads(request.content)
    command = body["queries"][0]["Query"]["Commands"][0]["SemanticQueryDataShapeCommand"]
    literal = command["Query"]["Where"][0]["Condition"]["In"]["Values"][0][0]["Literal"]["Value"]
    assert literal == "'O''Higgins'"
    assert command["Binding"]["DataReduction"]["Primary"]["Window"]["Count"] == sut._MAX_ROW_LIMIT
    assert result["limite"] == sut._MAX_ROW_LIMIT
    assert result["truncado"] is False


@pytest.mark.asyncio
async def test_query_indicador_raises_on_power_bi_error_body(httpx_mock):
    # Power BI rejects a query with HTTP 200 and an error object where the
    # rows would be; that must not be reported as "0 rows".
    httpx_mock.add_response(
        url=f"{sut._BASE}/public/reports/{_RESOURCE_KEY}/modelsAndExploration",
        json=_EXPLORATION_RESPONSE,
    )
    httpx_mock.add_response(
        method="POST",
        url=f"{sut._BASE}/public/reports/querydata?synchronous=true",
        json={"error": {"code": "InvalidQuery", "message": "Column not found"}},
    )

    with pytest.raises(ValueError, match="Power BI rechazó la consulta: Column not found"):
        await sut.query_indicador("contratos", campos=["Calendario_.Mes"])


@pytest.mark.asyncio
async def test_query_indicador_flags_truncation_when_window_fills(httpx_mock):
    httpx_mock.add_response(
        url=f"{sut._BASE}/public/reports/{_RESOURCE_KEY}/modelsAndExploration",
        json=_EXPLORATION_RESPONSE,
    )
    query_response = {
        "results": [
            {
                "result": {
                    "data": {
                        "descriptor": {"Select": [{"Value": "G0", "Name": "Calendario_.Mes"}]},
                        "dsr": {
                            "DS": [
                                {
                                    "PH": [
                                        {
                                            "DM0": [
                                                {"S": [{"N": "G0", "T": 1, "DN": "D0"}], "C": [0]},
                                                {"C": [1]},
                                            ]
                                        }
                                    ],
                                    "ValueDicts": {"D0": ["ene", "feb"]},
                                }
                            ]
                        },
                    }
                }
            }
        ]
    }
    httpx_mock.add_response(
        method="POST",
        url=f"{sut._BASE}/public/reports/querydata?synchronous=true",
        json=query_response,
    )

    result = await sut.query_indicador("contratos", campos=["Calendario_.Mes"], limite=2)

    assert [row["Calendario_.Mes"] for row in result["filas"]] == ["ene", "feb"]
    assert result["truncado"] is True


@pytest.mark.asyncio
async def test_untyped_numeric_filter_with_no_rows_adds_hint(httpx_mock):
    _setup_empty_query(httpx_mock)

    result = await sut.query_indicador(
        "contratos", campos=["Calendario_.Mes"], filtros={"Calendario_.Mes": "2024"}
    )

    assert result["filas"] == []
    assert "numérica" in result["aviso"]
    assert _where_literal(httpx_mock) == "'2024'"


@pytest.mark.asyncio
async def test_typed_filter_emits_typed_literal_and_no_hint(httpx_mock):
    _setup_empty_query(httpx_mock)
    boot = await sut._get_bootstrap(_RESOURCE_KEY, "contratos")
    boot["campos"]["Calendario_.Mes"]["data_type"] = "int"

    result = await sut.query_indicador(
        "contratos", campos=["Calendario_.Mes"], filtros={"Calendario_.Mes": "2024"}
    )

    assert "aviso" not in result
    assert _where_literal(httpx_mock) == "2024L"


async def test_query_tool_names_a_timeout_instead_of_an_empty_error(monkeypatch):
    import httpx
    from mcp.server.mcpserver import MCPServer
    from mcp.server.mcpserver.exceptions import ToolError

    from tools.query_sut_indicador import register_query_sut_indicador_tool

    async def timeout(*args, **kwargs):
        raise httpx.ReadTimeout("")

    monkeypatch.setattr(sut, "query_indicador", timeout)
    server = MCPServer("test")
    register_query_sut_indicador_tool(server)

    with pytest.raises(ToolError, match="ReadTimeout"):
        await server.call_tool("query_sut_indicador", {"indicador": "x", "campos": ["a"]})


@pytest.mark.asyncio
async def test_querydata_retries_read_timeout_then_succeeds(httpx_mock):
    url = f"{sut._BASE}/public/reports/querydata?synchronous=true"
    httpx_mock.add_exception(httpx.ReadTimeout("slow source"), url=url, method="POST")
    httpx_mock.add_response(url=url, method="POST", json={"results": []})

    async with httpx.AsyncClient() as session:
        result = await sut._post_querydata_with_retry(session, url, {"queries": []})

    assert result == {"results": []}
    assert len(httpx_mock.get_requests(method="POST")) == 2


@pytest.mark.asyncio
async def test_querydata_does_not_retry_invalid_query(httpx_mock):
    url = f"{sut._BASE}/public/reports/querydata?synchronous=true"
    httpx_mock.add_response(url=url, method="POST", status_code=400)

    async with httpx.AsyncClient() as session:
        with pytest.raises(httpx.HTTPStatusError):
            await sut._post_querydata_with_retry(session, url, {"queries": []})

    assert len(httpx_mock.get_requests(method="POST")) == 1


@pytest.mark.asyncio
async def test_querydata_retries_only_one_time(httpx_mock):
    url = f"{sut._BASE}/public/reports/querydata?synchronous=true"
    for _ in range(2):
        httpx_mock.add_exception(httpx.ReadTimeout("still slow"), url=url, method="POST")

    async with httpx.AsyncClient() as session:
        with pytest.raises(httpx.ReadTimeout):
            await sut._post_querydata_with_retry(session, url, {"queries": []})

    assert len(httpx_mock.get_requests(method="POST")) == 2


# -- IESS (visores de afiliados activos) ---------------------------------------


def test_iess_dashboards_carry_the_month_warning():
    iess = sut.list_indicadores("iess")

    assert [i["indicador"] for i in iess] == ["afiliados_activos", "afiliados_activos_cantonal"]
    assert all(i["base"] == _JUD_BASE for i in iess)
    assert all("suma todos los meses" in i["nota"] for i in iess)


@pytest.mark.asyncio
async def test_iess_schema_and_query_return_the_nota(httpx_mock):
    [entry, _] = sut.list_indicadores("iess")
    httpx_mock.add_response(
        url=f"{_JUD_BASE}/public/reports/{entry['resource_key']}/modelsAndExploration",
        json=_JUD_EXPLORATION,
    )
    httpx_mock.add_response(
        url=f"{_JUD_BASE}/public/reports/querydata?synchronous=true",
        json={"results": [{"result": {}}]},
    )

    schema = await sut.get_indicador_schema("afiliados_activos", "iess")
    query = await sut.query_indicador("afiliados_activos", ["CUB EST_PROD.Juez"], fuente="iess")

    assert schema["nota"] == query["nota"] == entry["nota"]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("indicador", "campos", "filtros", "falta"),
    [
        # FiltroFecha looks like the month, but this measure ignores it.
        (
            "afiliados_activos",
            ["FiltroFecha.Mes", "Medidas.Número Afiliados [medida]"],
            None,
            "'CALENDARIO.Fecha'",
        ),
        (
            "afiliados_activos_cantonal",
            ["CALENDARIO.Fecha [Año]", "Medidas.Número Afiiados [medida]"],
            None,
            "'CALENDARIO.Mes'",
        ),
        (
            "afiliados_activos_cantonal",
            ["Medidas.TOTAL_AFILIADOS [medida]"],
            {"CALENDARIO.Mes": "NOVIEMBRE"},
            "'CALENDARIO.Fecha [Año]'",
        ),
    ],
)
async def test_iess_count_without_its_date_is_rejected(indicador, campos, filtros, falta):
    with pytest.raises(ValueError, match="suma todos los meses") as info:
        await sut.query_indicador(indicador, campos, filtros=filtros, fuente="iess")

    assert f"agrega {falta} a 'campos'" in str(info.value)


def test_iess_count_with_its_date_is_accepted():
    sut._require_campos(
        "iess", "afiliados_activos", ["CALENDARIO.Fecha", "Medidas.Número Afiliados [medida]"], {}
    )
    sut._require_campos(
        "iess",
        "afiliados_activos_cantonal",
        ["CALENDARIO.Fecha [Año]", "Medidas.Número Afiiados [medida]"],
        {"CALENDARIO.Mes": "NOVIEMBRE"},
    )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("fuente", "indicador", "campos", "falta"),
    [
        # Ignores FiltroFecha: every month since 2018 came back as 3,535,152.
        (
            "iess",
            "afiliados_activos",
            ["FiltroFecha.Fecha [Año]", "FiltroFecha.Mes", "Medidas.TOTAL_AFILIADOS [medida]"],
            ["CALENDARIO.Fecha"],
        ),
        # By period alone, unemployment in 2018 came back as 0.949, not 0.039.
        (
            "sut",
            "plan_nacional_desarrollo",
            ["Hoja1.indicador", "Hoja1.Periodo", "Hoja1.Porcentaje [medida]"],
            ["Hoja1.Desagregación"],
        ),
        # 3,121 million, the sum of 33 month-end balances of at most 141.
        (
            "cfn",
            "estadisticas",
            ["Estados Financieros BI.Activo Total (USD) [medida]"],
            ["Estados Financieros BI.Periodo"],
        ),
        (
            "cfn",
            "estadisticas",
            ["Medidas EF.Liquidez [medida]"],
            ["Estados Financieros BI.Periodo"],
        ),
        (
            "cfn",
            "estadisticas",
            ["Inversiones.CAPITAL INICIAL Y RENOV. [suma]"],
            ["Inversiones.Mes-Año"],
        ),
    ],
)
async def test_measure_without_its_required_fields_is_rejected(fuente, indicador, campos, falta):
    with pytest.raises(ValueError, match="agrega") as info:
        await sut.query_indicador(indicador, campos, fuente=fuente)

    assert all(f"'{f}'" in str(info.value) for f in falta)
    # The same query is accepted once those fields are named.
    sut._require_campos(fuente, indicador, campos + falta, {})
    sut._require_campos(fuente, indicador, campos, dict.fromkeys(falta, "x"))


def _mes_x_contratos(httpx_mock, valores):
    """Rows of Calendario_.Mes x Medidas.Cantidad de Contratos."""
    schema = [{"N": "G0", "T": 1}, {"N": "M0", "T": 3}]
    rows = [{"C": [f"mes {i}", v]} for i, v in enumerate(valores)]
    rows[0]["S"] = schema
    httpx_mock.add_response(
        url=f"{sut._BASE}/public/reports/{_RESOURCE_KEY}/modelsAndExploration",
        json=_EXPLORATION_RESPONSE,
    )
    data = {
        "descriptor": {
            "Select": [
                {"Value": "G0", "Name": "Calendario_.Mes"},
                {"Value": "M0", "Name": "Medidas.Cantidad de Contratos"},
            ]
        },
        "dsr": {"DS": [{"PH": [{"DM0": rows}]}]},
    }
    httpx_mock.add_response(
        method="POST",
        url=f"{sut._BASE}/public/reports/querydata?synchronous=true",
        json={"results": [{"result": {"data": data}}]},
    )


_MES_X_CONTRATOS = ["Calendario_.Mes", "Medidas.Cantidad de Contratos [medida]"]


@pytest.mark.asyncio
async def test_total_repeated_on_every_row_is_flagged_in_text_too(httpx_mock):
    from mcp.server.mcpserver import MCPServer

    from tools.query_sut_indicador import register_query_sut_indicador_tool

    _mes_x_contratos(httpx_mock, [12927653, 12927653])
    server = MCPServer("test")
    register_query_sut_indicador_tool(server)

    result = await server.call_tool(
        "query_sut_indicador", {"indicador": "contratos", "campos": _MES_X_CONTRATOS}
    )

    aviso = result.structured_content["aviso"]
    assert "'Cantidad de Contratos'" in aviso and "total general repetido" in aviso
    assert aviso in result.content[0].text


@pytest.mark.asyncio
@pytest.mark.parametrize("valores", [[10, 20], [0, 0], [12927653]])
async def test_ordinary_rows_carry_no_repeated_total_warning(httpx_mock, valores):
    _mes_x_contratos(httpx_mock, valores)

    assert "aviso" not in await sut.query_indicador("contratos", _MES_X_CONTRATOS)


@pytest.mark.asyncio
async def test_error_inside_data_shapes_is_reported(httpx_mock):
    # Copied from the live answer to CALENDARIO.Fecha = "1761955200000".
    httpx_mock.add_response(
        url=f"{sut._BASE}/public/reports/{_RESOURCE_KEY}/modelsAndExploration",
        json=_EXPLORATION_RESPONSE,
    )
    error = {
        "code": "QueryUserError",
        "source": "User",
        "message": {"lang": "en-US", "value": "Failed to execute the DAX query."},
        "azure:values": [
            {"timestamp": "2026-12-25T02:58:11.7990116Z"},
            {
                "details": "Cannot convert value '1761955200000' of type Text to type Date while "
                "processing column - <oii>[StaticColumn] -> CALENDARIO[Fecha]</oii>."
            },
        ],
    }
    data = {
        "descriptor": {"Select": [{"Value": "M0", "Name": "x"}]},
        "dsr": {"DataShapes": [{"Id": "DS0", "odata.error": error}]},
    }
    httpx_mock.add_response(
        method="POST",
        url=f"{sut._BASE}/public/reports/querydata?synchronous=true",
        json={"results": [{"result": {"data": data}}]},
    )

    with pytest.raises(ValueError, match="rechazó la consulta.*Cannot convert") as info:
        await sut.query_indicador("contratos", campos=["Calendario_.Mes"])

    assert "<oii>" not in str(info.value)


def test_notas_state_the_date_filter_format_and_the_contratos_bucket():
    assert "'2025-11-01'" in sut.list_indicadores("iess")[0]["nota"]
    assert "2015-12-31" in sut.list_indicadores()[0]["nota"]


def test_equal_small_counts_are_not_a_repeated_total():
    spec = [{"kind": "measure", "query_name": "M", "property": "Casos"}]
    assert sut._repeated_totals(spec, [{"M": 1}] * 2) == []
    assert sut._repeated_totals(spec, [{"M": 12927653}] * 2) == ["Casos"]
    assert sut._repeated_totals(spec, [{"M": "0.39"}] * 3) == ["Casos"]


def test_text_shows_epoch_dates_as_days():
    from tools.query_sut_indicador import _celda

    # IESS, afiliados_activos: January 2025 arrives as 1735689600000.
    assert _celda("CALENDARIO.Fecha", 1735689600000) == "2025-01-01"
    assert _celda("Medidas.Número Afiliados", 1735689600000) == 1735689600000
    assert _celda("FiltroFecha.Fecha [Año]", 2025) == 2025


_ANIO_SEXO = [
    {"kind": "column", "query_name": "A", "property": "Año"},
    {"kind": "column", "query_name": "S", "property": "Sexo"},
    {"kind": "measure", "query_name": "M", "property": "Actas"},
]


def _filas_anio_sexo(*filas):
    return [{"A": a, "S": s, "M": m} for a, s, m in filas]


def test_a_total_repeated_within_each_year_is_flagged():
    filas = _filas_anio_sexo(
        (2024, "H", 900111), (2024, "M", 900111), (2025, "H", 912222), (2025, "M", 912222)
    )
    assert sut._repeated_totals(_ANIO_SEXO, filas) == []
    assert sut._repeated_within_groups(_ANIO_SEXO, filas) == [("Actas", "Sexo")]


@pytest.mark.parametrize(
    "filas",
    [
        # A real breakdown, even when one year happens to tie.
        [(2024, "H", 500), (2024, "M", 500), (2025, "H", 510), (2025, "M", 490)],
        # Small counts and ratios can match by chance.
        [(2024, "H", 3), (2024, "M", 3), (2025, "H", 4), (2025, "M", 4)],
        [(2024, "H", 0.5), (2024, "M", 0.5), (2025, "H", 0.25), (2025, "M", 0.25)],
        # Not every sex appears in every year: the model does relate them.
        [(2024, "H", 500), (2024, "M", 500), (2025, "H", 510)],
        # A field that depends on the other one has one row per group.
        [(2024, "H", 500), (2025, "M", 510)],
        [(2024, "H", None), (2024, "M", None), (2025, "H", 510), (2025, "M", 510)],
        [],
    ],
)
def test_ordinary_breakdowns_are_not_flagged_within_groups(filas):
    assert sut._repeated_within_groups(_ANIO_SEXO, _filas_anio_sexo(*filas)) == []


@pytest.mark.asyncio
async def test_the_warning_names_the_field_the_total_repeats_across(httpx_mock, monkeypatch):
    _mes_x_contratos(httpx_mock, [1])
    anio = "public contratos.fecha_inicio_new.Variación.Jerarquía de fechas.Año"
    label = "public contratos.fecha_inicio_new [Año]"
    filas = [
        {"Calendario_.Mes": mes, anio: valor, "Medidas.Cantidad de Contratos": total}
        for mes, total in (("Enero", 900111), ("Febrero", 912222))
        for valor in (2024, 2025)
    ]
    monkeypatch.setattr(sut, "_decode_dsr", lambda data: filas)

    result = await sut.query_indicador("contratos", [*_MES_X_CONTRATOS, label])

    assert "no cambia con 'fecha_inicio_new [Año]'" in result["aviso"]
    assert [row[label] for row in result["filas"]] == [2024, 2025, 2024, 2025]


def test_rows_use_the_campos_asked_for_and_figures_are_numbers():
    campos = ["T.Periodo [Año]", "T.Codigo", "T.Valor [suma]"]
    specs = [
        {"query_name": "T.Periodo.Variación.Jerarquía.Año", "kind": "hierarchy"},
        {"query_name": "T.Codigo", "kind": "column"},
        {"query_name": "suma(T.Valor)", "kind": "aggregation"},
    ]
    filas = [
        {
            "T.Periodo.Variación.Jerarquía.Año": 2017,
            "T.Codigo": "0801",
            "suma(T.Valor)": 2130835.94,
        },
        {
            "T.Periodo.Variación.Jerarquía.Año": 2018,
            "T.Codigo": "0801",
            "suma(T.Valor)": "2558409.98",
        },
        {"T.Periodo.Variación.Jerarquía.Año": 2019, "T.Codigo": "0802", "suma(T.Valor)": "-12"},
        {"T.Periodo.Variación.Jerarquía.Año": 2020, "T.Codigo": "0802", "suma(T.Valor)": None},
    ]
    rows = sut._rows_by_campo(campos, specs, filas)

    assert [list(row) for row in rows] == [campos] * 4
    assert [row["T.Valor [suma]"] for row in rows] == [2130835.94, 2558409.98, -12, None]
    assert rows[0]["T.Codigo"] == "0801"
