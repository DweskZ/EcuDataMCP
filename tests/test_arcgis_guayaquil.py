import re

import pytest
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from helpers.sources import arcgis_client as client
from tools.geoportal import register_geoportal_tools

_ORG = "https://services7.arcgis.com/NWWHhu45fOJtCgG3/arcgis/rest/services/"

# Services of the Municipality's organisation that hold personal or sensitive
# data (checked 2026-11-29). None may be reachable through the tools.
_EXCLUDED = [
    "PROPIETARIOS_PREDIOS_URBANOS",
    "Deudas_Predios_gdb",
    "PARQUES_VIDEO_VIGILANCIA",
    "PUNTOS_WIFI",
    "survey123_formulario_results",
]

_BOMBEROS = client._entry("guayaquil", "cuarteles_bomberos")["url"]
_META = {
    "type": "Feature Layer",
    "geometryType": "esriGeometryPoint",
    "objectIdField": "FID",
    "fields": [
        {"name": "FID", "type": "esriFieldTypeOID"},
        {"name": "DIRECCIÓN", "type": "esriFieldTypeString"},
        {"name": "CAPACIDAD", "type": "esriFieldTypeInteger"},
        {"name": "CARROS_COM", "type": "esriFieldTypeInteger"},
    ],
}


@pytest.fixture(autouse=True)
def clear_cache():
    client._meta_cache.clear()
    yield
    client._meta_cache.clear()


def test_catalog_is_curated_to_the_municipal_org():
    catalog = client._CATALOGO["guayaquil"]

    assert len(catalog) == 15
    assert all(e["url"].startswith(_ORG) for e in catalog)
    assert len({e["capa"] for e in catalog}) == 15


def test_excluded_services_are_not_in_the_catalog():
    urls = " ".join(e["url"].lower() for e in client._CATALOGO["guayaquil"])
    keys = {e["capa"].lower() for e in client._CATALOGO["guayaquil"]}

    for name in _EXCLUDED:
        assert name.lower() not in urls
        assert name.lower() not in keys
    assert "survey" not in urls
    assert "camara" not in urls and "video" not in urls


@pytest.mark.parametrize(
    "capa", _EXCLUDED + [f"{_ORG}PROPIETARIOS_PREDIOS_URBANOS/FeatureServer/0"]
)
async def test_excluded_layer_is_refused_without_any_request(capa, httpx_mock):
    # No response is registered: any HTTP request would fail the test.
    with pytest.raises(ValueError, match="no reconocida en guayaquil"):
        await client.get_layer_features("guayaquil", capa)

    server = MCPServer("test")
    register_geoportal_tools(server)
    with pytest.raises(ToolError, match="no reconocida"):
        await server.call_tool("get_capa_geo_datos", {"fuente": "guayaquil", "capa": capa})
    assert httpx_mock.get_requests() == []


async def test_search_lists_only_curated_layers():
    result = await client.search_capas("guayaquil", "inundacion")

    assert [c["capa"] for c in result["capas"]] == [
        "eventos_inundacion",
        "puntos_inundacion_basura",
    ]
    assert result["source"].startswith("Municipio de Guayaquil")


async def test_tool_queries_a_curated_layer(httpx_mock):
    httpx_mock.add_response(url=f"{_BOMBEROS}?f=json", json=_META)
    httpx_mock.add_response(
        url=re.compile(rf"^{re.escape(_BOMBEROS)}/query\?.*returnCountOnly=true"),
        json={"count": 46},
    )
    httpx_mock.add_response(
        url=re.compile(rf"^{re.escape(_BOMBEROS)}/query\?.*resultRecordCount="),
        json={
            "features": [
                {
                    "attributes": {
                        "FID": 1,
                        "DIRECCIÓN": "Av. de las Américas",
                        "CAPACIDAD": 22,
                        "CARROS_COM": 2,
                    },
                    "geometry": {"x": 623245.5, "y": 9758807.5},
                }
            ]
        },
    )
    server = MCPServer("test")
    register_geoportal_tools(server)

    got = await server.call_tool(
        "get_capa_geo_datos",
        {"fuente": "guayaquil", "capa": "cuarteles_bomberos", "count": 1},
    )
    text = got.content[0].text

    assert "Av. de las Américas" in text
    assert "623245" not in text  # geometry dropped
