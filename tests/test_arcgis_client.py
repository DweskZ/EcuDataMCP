import re

import pytest
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from helpers.sources import arcgis_client as client
from helpers.zona_geo import parse_zona
from tools.geoportal import register_geoportal_tools

_BALANCE = client._entry("arconel", "balance_energia")["url"]
_META = {
    "type": "Table",
    "geometryType": None,
    "objectIdField": "IdResumenBalanceEnergia",
    "fields": [
        {"name": "IdResumenBalanceEnergia", "type": "esriFieldTypeOID"},
        {"name": "Empresa", "type": "esriFieldTypeString"},
        {"name": "Anio", "type": "esriFieldTypeInteger"},
        {"name": "FechaHoraDemandaMaxima", "type": "esriFieldTypeDate"},
    ],
}
_ROW = {
    "IdResumenBalanceEnergia": 22718,
    # As the cloud layer serves it: UTF-8 bytes read as latin-1.
    "Empresa": "CNEL-BolÃ\xadvar",
    "Anio": 2024,
    "FechaHoraDemandaMaxima": 1713225600000,
}


def _query(kind: str) -> re.Pattern:
    """Match the layer's count or rows query, whatever the parameter order."""
    marker = "returnCountOnly=true" if kind == "count" else "resultRecordCount="
    return re.compile(rf"^{re.escape(_BALANCE)}/query\?.*{marker}")


@pytest.fixture(autouse=True)
def clear_cache():
    client._meta_cache.clear()
    yield
    client._meta_cache.clear()


async def test_search_capas_filters_by_text():
    result = await client.search_capas("arconel", "perdidas")

    assert [c["capa"] for c in result["capas"]] == ["balance_energia"]
    assert result["total_en_catalogo"] == 12


async def test_celec_catalog_excludes_survey_layers():
    urls = [e["url"] for e in client._CATALOGO["celec"]]

    assert not any("survey123" in u.lower() or "encuesta" in u.lower() for u in urls)


async def test_get_layer_features_repairs_text_and_dates(httpx_mock):
    httpx_mock.add_response(url=f"{_BALANCE}?f=json", json=_META)
    httpx_mock.add_response(url=_query("count"), json={"count": 20})
    httpx_mock.add_response(
        url=_query("rows"),
        json={"features": [{"attributes": _ROW}], "exceededTransferLimit": True},
    )

    result = await client.get_layer_features(
        "arconel", "balance_energia", count=1, filtro="Anio = 2024"
    )

    props = result["features"][0]["propiedades"]
    assert props["Empresa"] == "CNEL-Bolívar"
    assert props["FechaHoraDemandaMaxima"] == "2024-04-16"
    assert result["features"][0]["id"] == 22718
    assert result["total_features_en_capa"] == 20
    assert result["hay_mas"] is True
    assert result["filtro"] == "Anio = 2024"
    assert "resultOffset=0" in result["url_consulta"]


async def test_get_layer_features_caps_count(httpx_mock):
    httpx_mock.add_response(url=f"{_BALANCE}?f=json", json=_META)
    httpx_mock.add_response(url=_query("count"), json={"count": 6078})
    httpx_mock.add_response(url=_query("rows"), json={"features": []})

    result = await client.get_layer_features("arconel", "balance_energia", count=9999)

    assert f"resultRecordCount={client.MAX_FEATURE_COUNT}" in result["url_consulta"]
    assert "where=1%3D1" in result["url_consulta"]


async def test_arcgis_error_payload_raises(httpx_mock):
    httpx_mock.add_response(url=f"{_BALANCE}?f=json", json=_META)
    httpx_mock.add_response(
        url=_query("count"),
        json={"error": {"code": 400, "message": "", "details": ["'where' parameter is invalid"]}},
    )

    with pytest.raises(ValueError, match="where' parameter is invalid"):
        await client.get_layer_features("arconel", "balance_energia", filtro="nope ==")


async def test_unknown_capa_lists_valid_ones():
    with pytest.raises(ValueError, match="balance_energia"):
        await client.get_layer_features("arconel", "no_existe")


async def test_tools_route_arcgis_and_reject_filters_on_geoserver(httpx_mock):
    httpx_mock.add_response(url=f"{_BALANCE}?f=json", json=_META)
    httpx_mock.add_response(url=_query("count"), json={"count": 3})
    httpx_mock.add_response(url=_query("rows"), json={"features": [{"attributes": _ROW}]})
    server = MCPServer("test")
    register_geoportal_tools(server)

    listed = await server.call_tool("search_capas_geo", {"fuente": "celec"})
    assert "[ArcGIS REST]" in listed.content[0].text

    got = await server.call_tool(
        "get_capa_geo_datos",
        {"fuente": "arconel", "capa": "balance_energia", "count": 1, "filtro": "Anio = 2024"},
    )
    text = got.content[0].text
    assert "Filtro: Anio = 2024" in text
    assert "Hay más filas: repite con offset=1." in text

    with pytest.raises(ToolError, match="solo aplican"):
        await server.call_tool(
            "get_capa_geo_datos", {"fuente": "inamhi", "capa": "x", "filtro": "a = 1"}
        )


_PRODUCCION = client._entry("arconel", "produccion_centrales")["url"]
_PRODUCCION_META = {
    "type": "Table",
    "geometryType": None,
    "objectIdField": "IdResumenEnergiaProducida",
    "fields": [
        {"name": "IdResumenEnergiaProducida", "type": "esriFieldTypeOID"},
        {"name": "NombreCentral", "type": "esriFieldTypeString"},
        {"name": "AnioProduccion", "type": "esriFieldTypeInteger"},
        {"name": "TipoCentral", "type": "esriFieldTypeString"},
        {"name": "EnergiaNeta", "type": "esriFieldTypeDouble"},
    ],
}


async def test_sumar_groups_server_side(httpx_mock):
    httpx_mock.add_response(url=f"{_PRODUCCION}?f=json", json=_PRODUCCION_META)
    httpx_mock.add_response(
        url=re.compile(rf"^{re.escape(_PRODUCCION)}/query\?.*outStatistics="),
        json={
            "features": [
                {"attributes": {"AnioProduccion": 2024, "suma_EnergiaNeta": 10.5, "filas": 3}},
                {"attributes": {"AnioProduccion": 2025, "suma_EnergiaNeta": 37.8, "filas": 12}},
            ]
        },
    )

    result = await client.get_layer_features(
        "arconel",
        "produccion_centrales",
        count=1,
        sumar="energianeta",
        agrupar="AnioProduccion",
    )

    assert result["sumar"] == ["EnergiaNeta"]
    assert result["total_grupos"] == 2
    assert result["grupos"] == [{"AnioProduccion": 2024, "suma_EnergiaNeta": 10.5, "filas": 3}]
    assert result["hay_mas"] is True
    assert "groupByFieldsForStatistics=AnioProduccion" in result["url_consulta"]


async def test_sumar_rejects_unknown_and_text_fields(httpx_mock):
    httpx_mock.add_response(url=f"{_PRODUCCION}?f=json", json=_PRODUCCION_META)

    with pytest.raises(ValueError, match="no existe"):
        await client.get_layer_features("arconel", "produccion_centrales", sumar="1=1; drop")
    with pytest.raises(ValueError, match="no numéricos"):
        await client.get_layer_features("arconel", "produccion_centrales", sumar="TipoCentral")


async def test_unreachable_server_names_the_host(httpx_mock):
    import httpx

    httpx_mock.add_exception(httpx.ConnectTimeout(""), url=f"{_PRODUCCION}?f=json")

    with pytest.raises(
        ValueError, match=r"geoportal\.arconel\.gob\.ec:6443 no respondió \(ConnectTimeout\)"
    ):
        await client.get_layer_features("arconel", "produccion_centrales")


def _groups(first: int, n: int) -> list[dict]:
    return [
        {"attributes": {"AnioProduccion": first + i, "suma_EnergiaNeta": 1.0, "filas": 1}}
        for i in range(n)
    ]


_STATS = re.compile(rf"^{re.escape(_PRODUCCION)}/query\?.*outStatistics=(?!.*resultOffset)")
_STATS_PAGE = re.compile(rf"^{re.escape(_PRODUCCION)}/query\?.*outStatistics=.*resultOffset=2000")


async def test_groups_cut_by_the_server_are_declared_and_paged(httpx_mock):
    meta = {
        **_PRODUCCION_META,
        "advancedQueryCapabilities": {"supportsPaginationOnAggregatedQueries": True},
    }
    httpx_mock.add_response(url=f"{_PRODUCCION}?f=json", json=meta)
    httpx_mock.add_response(
        url=_STATS,
        json={"features": _groups(0, 2000), "exceededTransferLimit": True},
        is_reusable=True,
    )
    httpx_mock.add_response(url=_STATS_PAGE, json={"features": _groups(2000, 3)})
    args = {"fuente": "arconel", "capa": "produccion_centrales", "count": 500}
    args |= {"sumar": "EnergiaNeta", "agrupar": "AnioProduccion"}

    last_of_first = await client.get_layer_features(**args, offset=1500)
    beyond = await client.get_layer_features(**args, offset=2000)

    assert last_of_first["total_grupos"] is None
    assert last_of_first["hay_mas"] is True
    assert "2000 grupos por consulta y hay más" in last_of_first["aviso"]
    assert [g["AnioProduccion"] for g in beyond["grupos"]] == [2000, 2001, 2002]
    assert beyond["hay_mas"] is False

    server = MCPServer("test")
    register_geoportal_tools(server)
    text = (await server.call_tool("get_capa_geo_datos", args)).content[0].text
    assert "500 de un total desconocido de grupos" in text
    assert "hay más: el total de grupos no se conoce" in text


async def test_groups_past_the_limit_of_a_server_without_paging_raise(httpx_mock):
    httpx_mock.add_response(url=f"{_PRODUCCION}?f=json", json=_PRODUCCION_META)
    httpx_mock.add_response(
        url=_STATS, json={"features": _groups(0, 2000), "exceededTransferLimit": True}
    )

    with pytest.raises(ValueError, match="más de 2000 grupos"):
        await client.get_layer_features(
            "arconel",
            "produccion_centrales",
            offset=2000,
            sumar="EnergiaNeta",
            agrupar="AnioProduccion",
        )


@pytest.mark.parametrize(
    "raw,expected",
    [(-411609600000, "1956-12-16"), (1713225600000, "2024-04-16"), (None, None)],
)
def test_dates_before_1970_are_converted(raw, expected):
    assert client._fix_date(raw) == expected


async def test_grouping_alone_counts_rows_on_the_object_id(monkeypatch):
    seen = []

    async def fake(url):
        if "/query?" not in url:
            return {
                "geometryType": "esriGeometryPoint",
                "fields": [
                    {"name": "FID", "type": "esriFieldTypeOID"},
                    {"name": "TipoCentral", "type": "esriFieldTypeString"},
                ],
            }
        seen.append(url)
        return {"features": [{"attributes": {"TipoCentral": None, "filas": 3}}]}

    monkeypatch.setattr(client, "_get_json", fake)
    monkeypatch.setattr(client, "_layer_meta", lambda url: fake(url))
    data = await client.get_layer_features("arconel", "produccion_centrales", agrupar="tipocentral")

    assert data["grupos"] == [{"TipoCentral": None, "filas": 3}]
    assert "FID" in seen[0] and "sum" not in seen[0]


@pytest.mark.parametrize(
    "filtro,esperado",
    [
        ("Empresa = 'CNEL-Bolívar'", "Empresa  IN ('CNEL-Bolívar', 'CNEL-BolÃ\xadvar')"),
        ("Empresa <> 'Bolívar'", "Empresa  NOT IN ('Bolívar', 'BolÃ\xadvar')"),
        ("Empresa IN ('Bolívar','Sur')", "Empresa IN ('Bolívar', 'Sur', 'BolÃ\xadvar')"),
        ("Empresa NOT IN ('Bolívar')", "Empresa NOT IN ('Bolívar', 'BolÃ\xadvar')"),
        ("E LIKE '%lív%' AND A = 1", "(E LIKE '%lív%' OR E LIKE '%lÃ\xadv%') AND A = 1"),
        ("E NOT LIKE 'í%'", "(E NOT LIKE 'í%' AND E NOT LIKE 'Ã\xad%')"),
        ("E = 'D''í'", "E  IN ('D''í', 'D''Ã\xad')"),
        ("Anio >= 2024 AND Empresa LIKE 'CNEL%'", "Anio >= 2024 AND Empresa LIKE 'CNEL%'"),
        ("E = 'a = í'", "E  IN ('a = í', 'a = Ã\xad')"),
    ],
)
def test_an_accented_filter_also_matches_the_double_encoded_text(filtro, esperado):
    assert client._expand_filter(filtro) == (esperado, False)


@pytest.mark.parametrize(
    "filtro",
    ["E >= 'í'", "UPPER(E) NOT LIKE '%Í%'", "E LIKE 'í!%' ESCAPE '!'", "E BETWEEN 'a' AND 'í'"],
)
def test_a_filter_that_cannot_be_expanded_is_left_alone_and_flagged(filtro):
    assert client._expand_filter(filtro) == (filtro, True)


async def test_filtering_by_a_name_as_shown_finds_the_damaged_rows(httpx_mock):
    httpx_mock.add_response(url=f"{_BALANCE}?f=json", json=_META)
    httpx_mock.add_response(url=_query("count"), json={"count": 1})
    httpx_mock.add_response(url=_query("rows"), json={"features": [{"attributes": _ROW}]})

    result = await client.get_layer_features(
        "arconel", "balance_energia", filtro="Empresa = 'CNEL-Bolívar'"
    )

    wheres = [r.url.params.get("where") for r in httpx_mock.get_requests()[1:]]
    assert len(wheres) == 2 and all("'CNEL-BolÃ\xadvar'" in w for w in wheres)
    assert result["filtro"] == "Empresa = 'CNEL-Bolívar'"
    assert "aviso" not in result


async def test_clean_layers_keep_the_filter_as_written(httpx_mock):
    httpx_mock.add_response(url=f"{_PRODUCCION}?f=json", json=_PRODUCCION_META)
    httpx_mock.add_response(url=_STATS, json={"features": _groups(2024, 1)})

    await client.get_layer_features(
        "arconel",
        "produccion_centrales",
        filtro="TipoCentral = 'Hidráulica'",
        agrupar="AnioProduccion",
    )

    assert httpx_mock.get_requests()[-1].url.params["where"] == "TipoCentral = 'Hidráulica'"


@pytest.mark.parametrize(
    "fuente,query,capa",
    [
        ("guayaquil", "uso de suelo urbano", "uso_suelo_urbano"),
        ("arconel", "perdidas distribuidora", "balance_energia"),
        ("celec", "lineas transmision", "snt_linea_transmision"),
        ("quito", "poblacion parroquia", "indicadores_censales_parroquia"),
    ],
)
async def test_search_capas_takes_words_not_an_exact_phrase(fuente, query, capa):
    result = await client.search_capas(fuente, query)

    assert capa in [c["capa"] for c in result["capas"]]
    assert result["total"] < result["total_en_catalogo"]


_AREAS = client._entry("arconel", "areas_servicio")["url"]
_AREAS_META = {
    "geometryType": "esriGeometryPolygon",
    "objectIdField": "FID",
    "supportedQueryFormats": "JSON, geoJSON, PBF",
    "fields": [
        {"name": "FID", "type": "esriFieldTypeOID"},
        {"name": "Empresa", "type": "esriFieldTypeString"},
    ],
}


def _polygon(fid: int, vertices: int = 4) -> dict:
    return {
        "type": "Feature",
        "id": fid,
        "geometry": {"type": "Polygon", "coordinates": [[[-79.123456, -2.123456]] * vertices]},
        "properties": {"FID": fid, "Empresa": "CNEL-BolÃ\xadvar"},
    }


async def _areas(httpx_mock, features: list[dict], total: int, **args):
    httpx_mock.add_response(url=f"{_AREAS}?f=json", json=_AREAS_META)
    httpx_mock.add_response(url=re.compile(r".*returnCountOnly=true"), json={"count": total})
    httpx_mock.add_response(
        url=re.compile(r".*f=geojson"), json={"type": "FeatureCollection", "features": features}
    )
    server = MCPServer("test")
    register_geoportal_tools(server)
    return await server.call_tool(
        "get_capa_geo_datos",
        {"fuente": "arconel", "capa": "areas_servicio", "geometria": True, **args},
    )


async def test_geometria_returns_a_wgs84_feature_collection(httpx_mock):
    result = await _areas(httpx_mock, [_polygon(1)], 1, simplificar_m=100)

    data = result.structured_content
    assert data["type"] == "FeatureCollection"
    assert data["features"] == [
        {**_polygon(1), "properties": {"FID": 1, "Empresa": "CNEL-Bolívar"}}
    ]
    assert "tolerancia de unos 100 m" in data["nota_geometria"]
    text = result.content[0].text
    assert data["nota_geometria"] in text
    assert '"type":"Polygon"' in text
    query = httpx_mock.get_requests()[-1].url.params
    assert query["outSR"] == "4326"
    # 100 m in degrees, the unit of outSR.
    assert float(query["maxAllowableOffset"]) == pytest.approx(0.000898, abs=1e-6)
    assert "returnGeometry" not in query


async def test_shapes_over_the_cap_are_cut_with_the_next_offset(httpx_mock):
    features = [_polygon(i, vertices=1500) for i in range(5)]

    result = await _areas(httpx_mock, features, 5, count=5)

    data = result.structured_content
    n = len(data["features"])
    assert 0 < n < 5
    assert data["features_devueltas"] == n and data["hay_mas"] is True
    assert data["metadatos"]["paginacion"]["siguiente"] == {"offset": n}
    assert "recortada por tamaño" in result.content[0].text


async def test_a_single_shape_over_the_cap_asks_for_simplification(httpx_mock):
    with pytest.raises(ToolError, match="tope por respuesta.*simplificar_m"):
        await _areas(httpx_mock, [_polygon(1, vertices=9000)], 1)


async def test_a_zone_page_is_also_asked_for_as_geojson(httpx_mock):
    httpx_mock.add_response(url=f"{_AREAS}?f=json", json=_AREAS_META)
    httpx_mock.add_response(
        url=re.compile(r".*returnIdsOnly=true"),
        json={"objectIdFieldName": "FID", "objectIds": [3]},
    )
    httpx_mock.add_response(
        url=re.compile(r".*objectIds=3&.*f=geojson"), json={"features": [_polygon(3)]}
    )

    result = await client.get_layer_features(
        "arconel", "areas_servicio", zona=parse_zona("-79.2,-2.2,-79.1,-2.1"), geometria=True
    )

    assert [f["id"] for f in result["features"]] == [3]
    assert "sin recortar a la zona" in result["nota_geometria"]


@pytest.mark.parametrize(
    ("meta", "args", "mensaje"),
    [
        (_AREAS_META | {"geometryType": None}, {"geometria": True}, "tabla sin geometría"),
        (
            _AREAS_META | {"supportedQueryFormats": "JSON"},
            {"geometria": True},
            "no entrega GeoJSON",
        ),
        (None, {"geometria": True, "agrupar": "Empresa"}, "no se combina"),
        (None, {"simplificar_m": 100}, "junto con geometria"),
        (None, {"fuente": "mag", "geometria": True}, "solo aplican a las fuentes ArcGIS"),
    ],
)
async def test_geometria_is_refused_where_it_cannot_work(meta, args, mensaje, httpx_mock):
    if meta:
        httpx_mock.add_response(url=f"{_AREAS}?f=json", json=meta)
    server = MCPServer("test")
    register_geoportal_tools(server)
    with pytest.raises(ToolError, match=mensaje):
        await server.call_tool(
            "get_capa_geo_datos", {"fuente": "arconel", "capa": "areas_servicio", **args}
        )
