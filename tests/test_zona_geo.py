import re
from urllib.parse import parse_qs, urlsplit

import pytest
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from helpers.sources import arcgis_client, inamhi_client, sipa_geoportal_client
from helpers.zona_geo import parse_zona
from tools.geoportal import register_geoportal_tools

_METRO = arcgis_client._entry("quito", "estaciones_metro")["url"]
_MASA = arcgis_client._entry("quito", "susceptibilidad_movimientos_masa")["url"]
_BALANCE = arcgis_client._entry("arconel", "balance_energia")["url"]


@pytest.fixture(autouse=True)
def clear_cache():
    arcgis_client._meta_cache.clear()
    yield
    arcgis_client._meta_cache.clear()


def _params(request) -> dict[str, str]:
    return {k: v[0] for k, v in parse_qs(urlsplit(str(request.url)).query).items()}


async def _call(**args):
    server = MCPServer("test")
    register_geoportal_tools(server)
    return await server.call_tool("get_capa_geo_datos", args)


def test_empty_means_no_filter():
    assert parse_zona("  ") is None


def test_box_goes_longitude_first_to_arcgis_and_latitude_first_to_wfs():
    zona = parse_zona("-78.6, -0.35, -78.4, 0.0")

    assert zona.arcgis_params() == {
        "inSR": "4326",
        "spatialRel": "esriSpatialRelIntersects",
        "geometry": "-78.6,-0.35,-78.4,0.0",
        "geometryType": "esriGeometryEnvelope",
    }
    assert zona.wfs_params() == {"bbox": "-0.35,-78.6,0.0,-78.4,urn:ogc:def:crs:EPSG::4326"}


def test_radius_is_sent_in_metres():
    params = parse_zona("-78.5,-0.2,5").arcgis_params()

    assert params["geometry"] == "-78.5,-0.2"
    assert params["geometryType"] == "esriGeometryPoint"
    assert params["distance"] == "5000.0"
    assert params["units"] == "esriSRUnit_Meter"


def test_galapagos_is_ecuador():
    assert parse_zona("-90.4,-0.8,-90.2,-0.6").caja == (-90.4, -0.8, -90.2, -0.6)


@pytest.mark.parametrize(
    ("texto", "mensaje"),
    [
        ("-0.2,-78.5,5", "invertidas.*longitud va primero"),
        ("-0.35,-78.6,0.0,-78.4", "invertidas"),
        ("-78.4,-0.35,-78.6,0.0", "Caja invertida"),
        ("-78.6,0.0,-78.4,-0.35", "Caja invertida"),
        ("-78.6,-0.35,-78.6,0.0", "Caja invertida o vacía"),
        ("-77.0,-12.0,5", "fuera de Ecuador"),
        ("78.5,-0.2,5", "fuera de Ecuador"),
        ("-78.6,-0.35,-74.0,0.0", "fuera de Ecuador"),
        ("-78.5,-0.2,5000", "kilómetros"),
        ("-78.5,-0.2,0", "kilómetros"),
        ("-78.5,-0.2", "No se entiende"),
        ("-78.5,-0.2,nan", "No se entiende"),
        ("Quito", "No se entiende"),
    ],
)
async def test_bad_zones_are_refused_without_any_request(texto, mensaje, httpx_mock):
    with pytest.raises(ValueError, match=mensaje):
        parse_zona(texto)
    with pytest.raises(ToolError, match=mensaje):
        await _call(fuente="quito", capa="estaciones_metro", zona=texto)
    assert httpx_mock.get_requests() == []


async def test_arcgis_rows_and_count_are_both_filtered(httpx_mock):
    # MapServer layers of Quito publish no objectIdField.
    httpx_mock.add_response(
        url=f"{_METRO}?f=json",
        json={
            "geometryType": "esriGeometryPoint",
            "fields": [
                {"name": "OBJECTID", "type": "esriFieldTypeOID"},
                {"name": "nam", "type": "esriFieldTypeString"},
            ],
        },
    )
    # The server pages before it applies the radius, so ids are paged here.
    httpx_mock.add_response(
        url=re.compile(r".*returnIdsOnly=true"),
        json={"objectIdFieldName": "OBJECTID", "objectIds": [14, 13, 12, 11, 10, 9, 8, 7]},
    )
    httpx_mock.add_response(
        url=re.compile(r".*/query\?objectIds=7&.*orderByFields=OBJECTID"),
        json={"features": [{"attributes": {"OBJECTID": 7, "nam": "La Carolina"}}]},
    )

    args = {"fuente": "quito", "capa": "estaciones_metro", "count": 1, "zona": "-78.5,-0.2,5"}
    result = await _call(**args)

    data = result.structured_content
    assert data["total_features_en_capa"] == 8
    assert data["zona"] == "a 5 km de lon -78.5, lat -0.2"
    assert data["features"][0]["id"] == 7
    assert data["hay_mas"] is True
    text = result.content[0].text
    assert "1 feature(s) de 8 en la zona" in text
    assert "Zona: a 5 km de lon -78.5, lat -0.2" in text
    assert "offset=1" in text
    query = _params(httpx_mock.get_requests()[1])
    assert query["distance"] == "5000.0"
    assert query["geometry"] == "-78.5,-0.2" and query["inSR"] == "4326"


async def test_a_zone_page_past_the_end_asks_for_nothing(httpx_mock):
    """objectIds= with no ids means no filter: the whole layer."""
    httpx_mock.add_response(
        url=f"{_METRO}?f=json",
        json={"geometryType": "esriGeometryPoint", "fields": []},
        is_optional=True,
    )
    httpx_mock.add_response(url=re.compile(r".*returnIdsOnly=true"), json={"objectIds": None})

    result = await _call(fuente="quito", capa="estaciones_metro", zona="-91,-0.5,5")

    assert result.structured_content["features"] == []
    assert result.structured_content["hay_mas"] is False


async def test_sums_are_filtered_and_say_that_shapes_are_not_clipped(httpx_mock):
    httpx_mock.add_response(
        url=f"{_MASA}?f=json",
        json={
            "geometryType": "esriGeometryPolygon",
            "fields": [
                {"name": "nvl_dazmm", "type": "esriFieldTypeString"},
                {"name": "superf_ha", "type": "esriFieldTypeDouble"},
            ],
        },
    )
    httpx_mock.add_response(
        url=re.compile(rf"^{re.escape(_MASA)}/query\?.*outStatistics"),
        json={
            "features": [
                {"attributes": {"nvl_dazmm": "Alto", "suma_superf_ha": 7716.72, "filas": 3857}}
            ]
        },
    )

    result = await _call(
        fuente="quito",
        capa="susceptibilidad_movimientos_masa",
        sumar="superf_ha",
        agrupar="nvl_dazmm",
        zona="-78.6,-0.35,-78.4,0.0",
    )

    assert _params(httpx_mock.get_requests()[-1])["geometry"] == "-78.6,-0.35,-78.4,0.0"
    data = result.structured_content
    assert data["grupos"][0]["suma_superf_ha"] == 7716.72
    assert "sin recortarlo" in data["nota_zona"]
    text = result.content[0].text
    assert "suma_superf_ha: 7716.72" in text
    assert "Zona: caja lon -78.6 a -78.4, lat -0.35 a 0" in text
    assert "sin recortarlo" in text


async def test_table_without_geometry_refuses_a_zone(httpx_mock):
    # The server would ignore the geometry and return every row.
    httpx_mock.add_response(
        url=f"{_BALANCE}?f=json",
        json={"type": "Table", "fields": [{"name": "Anio", "type": "esriFieldTypeInteger"}]},
    )

    with pytest.raises(ToolError, match="tabla sin geometría"):
        await _call(fuente="arconel", capa="balance_energia", zona="-78.5,-0.2,5")
    assert len(httpx_mock.get_requests()) == 1


@pytest.fixture
def wfs_catalogs(monkeypatch):
    async def inamhi():
        return [{"name": "geonode:regiones_precip", "title": "Regiones", "wfs_disponible": True}]

    async def mag():
        capa = {
            "id": "cobertura/E5k/plantacion",
            "title": "Plantación forestal",
            "categoria": "cobertura",
            "store": "E5k",
            "wfs_typename": "E5k:plantacion",
            "wfs_disponible": True,
        }
        return [capa], []

    monkeypatch.setattr(inamhi_client, "_fetch_catalog", inamhi)
    monkeypatch.setattr(sipa_geoportal_client, "_fetch_catalog", mag)


async def test_wfs_box_is_latitude_first(wfs_catalogs, httpx_mock):
    httpx_mock.add_response(
        json={
            "numberMatched": 12,
            "totalFeatures": 12,
            "features": [
                {"id": "r.56", "geometry": {"type": "MultiPolygon"}, "properties": {"gridcode": 5}}
            ],
        }
    )

    result = await _call(
        fuente="inamhi", capa="geonode:regiones_precip", count=1, zona="-78.6,-0.35,-78.4,0.0"
    )

    sent = _params(httpx_mock.get_requests()[0])
    assert sent["bbox"] == "-0.35,-78.6,0.0,-78.4,urn:ogc:def:crs:EPSG::4326"
    assert result.structured_content["total_features_en_capa"] == 12
    text = result.content[0].text
    assert "1 feature(s) de 12 en la zona" in text
    assert "rectángulo envolvente" in text


async def test_wfs_zone_with_nothing_inside_reports_zero(wfs_catalogs, httpx_mock):
    # MAG's GeoServer sends totalFeatures only; 0 used to come out as None.
    httpx_mock.add_response(json={"totalFeatures": 0, "features": []})

    result = await _call(
        fuente="mag", capa="cobertura/E5k/plantacion", zona="-90.4,-0.8,-90.2,-0.6"
    )

    assert result.structured_content["total_features_en_capa"] == 0
    assert "0 feature(s) de 0 en la zona" in result.content[0].text


async def test_wfs_radius_is_refused_with_the_box_to_use(wfs_catalogs, httpx_mock):
    with pytest.raises(ToolError, match=r"zona='-78\.5449,-0\.2452,-78\.4551,-0\.1548'"):
        await _call(fuente="inamhi", capa="geonode:regiones_precip", zona="-78.5,-0.2,5")
    assert httpx_mock.get_requests() == []
