import pytest

from helpers.sources import arcgis_client as client
from helpers.sources.arcgis_municipios import CATALOGO, SOURCES

_HOSTS = {
    "quito": "https://geoquito.quito.gob.ec/server/rest/services/",
    "ambato": "https://services9.arcgis.com/KATPZHwySt7LDkzQ/arcgis/rest/services/",
    "riobamba": "https://services9.arcgis.com/WR0heBS35BiLFAuA/arcgis/rest/services/",
}

# Open services that hold personal or sensitive data (checked 2026-12-25).
_EXCLUDED = {
    "quito": ["catastro_dmc_view", "Cartografia_predial", "Cajas_CCTV_shp", "patrimonio"],
    "ambato": [
        "Edificaciones_Patrimoniales",
        "CentrosAbasto",
        "DonacionesService",
        "AMBATO_SOLIDARIO",
        "Puntos_de_pgo_SIMERT",
        "Tabla_Resumen_Ambato_OP",
    ],
    "riobamba": [
        "ACCIDENTES_TRANSITO_RIOBAMBA",
        "veh_retenidos",
        "catastro1",
        "gis_catastro_a_publicacion_vista",
        "survey123",
    ],
}


@pytest.mark.parametrize(("fuente", "total"), [("quito", 16), ("ambato", 8), ("riobamba", 11)])
async def test_catalog_is_curated_to_the_municipal_server(fuente, total):
    result = await client.search_capas(fuente)

    assert result["total"] == total
    assert result["source"] == SOURCES[fuente]
    assert len({c["capa"] for c in result["capas"]}) == total
    assert all(c["url"].startswith(_HOSTS[fuente]) for c in result["capas"])


@pytest.mark.parametrize("fuente", list(_EXCLUDED))
async def test_personal_data_services_are_unreachable(fuente, httpx_mock):
    urls = " ".join(e["url"].lower() for e in CATALOGO[fuente])
    for name in _EXCLUDED[fuente]:
        assert name.lower() not in urls
        for capa in (name, f"{_HOSTS[fuente]}{name}/FeatureServer/0"):
            with pytest.raises(ValueError, match=f"no reconocida en {fuente}"):
                await client.get_layer_features(fuente, capa)
    assert httpx_mock.get_requests() == []


def test_riobamba_health_posts_stay_out():
    # Layer 7 of the ENOS service lists mobile numbers.
    urls = [e["url"] for e in CATALOGO["riobamba"]]
    assert not any(u.endswith("Zonas_Expuestas_Plan_ENOS_2026_WFL1/FeatureServer/7") for u in urls)
