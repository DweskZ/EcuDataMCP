import asyncio
import json

import pytest
from mcp.server.mcpserver import MCPServer

from helpers.sources import observatorio_judicial_client as client
from tools import register_tools

_META = {
    "licencia_datos_abiertos": "Creative Commons CCZero (CC0)",
    "fecha_modificacion": "2019-10-23",
}
# Shapes as the API served them on 2026-12-15, trimmed.
_API = {
    "json-destituciones-jueces-servidores": {
        "datosDestitucionesJuecesServidores": [
            {
                "id": 1,
                "anio_destitucion_judicial": 2009,
                "cargo_destitucion_judicial": "Juez",
                "observacion_destitucion_judicial": None,
                "numero_destitucion_judicial": 3,
                "provincia_id": 2,
                "created_at": "2019-11-08",
                "provincia": "Bolivar",
            },
            {
                "id": 2,
                "anio_destitucion_judicial": 2012,
                "cargo_destitucion_judicial": "Juez",
                "observacion_destitucion_judicial": "Error inexcusable",
                "numero_destitucion_judicial": 5,
                "provincia_id": 17,
                "created_at": "2019-11-08",
                "provincia": "Pichincha",
            },
        ]
    },
    "json-consultorios-nivel-nacional": {
        "datosConsultoriosNacionales": [
            {
                "nombre_consultorio_juridico": "Consultorio de la Universidad del Azuay",
                "organizacion_id": 2,
                "organizacion": "Universidad del Azuay",
                "abogados_lideres_consultorio": 10,
                "direccion_consultorio_juridico": "Av. 24 de Mayo",
                "provincia": "Azuay",
                "canton": "Cuenca",
                "patrocinios": [{"total_patrocinios": 418, "anio": 2019}],
            },
        ]
    },
    "json-movimientos-causas-consolidado": {
        "datosMovimientoCausas": [
            {
                "anio_tasa_causa": 2012,
                "sala_contencioso_administraivo": 2553,
                "sala_penal": 3444,
                "tipo_tasa_causa": "Causas recibidas",
            },
        ]
    },
}


@pytest.fixture(autouse=True)
def _fake_api(monkeypatch):
    monkeypatch.setenv("ECUADOR_MCP_DISK_CACHE", "0")
    client._cache.clear()

    async def fake_download(url, *args, **kwargs):
        endpoint = url.rsplit("/api/", 1)[1]
        return json.dumps({"metaDatos": _META, **_API[endpoint]}).encode(), False

    monkeypatch.setattr(client, "download_bytes", fake_download)


def test_lists_the_five_datasets():
    result = asyncio.run(client.get_dataset())

    assert result["total"] == 5 and result["licencia"] == "CC0"
    assert {d["dataset"] for d in result["datasets"]} >= {"destituciones", "consultorios"}


def test_destituciones_filters_and_totals():
    result = asyncio.run(client.get_dataset("destituciones", provincia="pichincha"))

    assert result["total"] == 1 and result["total_destituciones"] == 5
    assert "id" not in result["filas"][0] and "provincia_id" not in result["filas"][0]
    assert asyncio.run(client.get_dataset("destituciones", anio=2009))["total_destituciones"] == 3


def test_consultorios_flatten_patrocinios_and_typo_is_fixed():
    fila = asyncio.run(client.get_dataset("consultorios"))["filas"][0]
    assert fila["patrocinios"] == {"2019": 418}

    causas = asyncio.run(client.get_dataset("movimiento_causas"))["filas"][0]
    assert causas["sala_contencioso_administrativo"] == 2553


def test_unknown_dataset_raises():
    with pytest.raises(ValueError, match="destituciones"):
        asyncio.run(client.get_dataset("jueces"))


def test_tool_renders_text():
    mcp = MCPServer("test")
    register_tools(mcp)

    result = asyncio.run(mcp.call_tool("get_observatorio_judicial", {"dataset": "destituciones"}))
    assert "Total de destituciones: 8" in result.content[0].text


@pytest.mark.parametrize(
    ("dataset", "filtro", "mensaje"),
    [
        ("movimiento_causas", {"provincia": "Pichincha"}, "no tiene provincia"),
        ("consultorios", {"anio": 2019}, "patrocinios"),
    ],
)
def test_filter_the_dataset_does_not_have_raises(dataset, filtro, mensaje):
    with pytest.raises(ValueError, match=mensaje):
        asyncio.run(client.get_dataset(dataset, **filtro))


def test_answer_without_the_dataset_is_not_zero_dismissals(monkeypatch):
    async def mantenimiento(url, *args, **kwargs):
        return b'{"error": "maintenance"}', False

    monkeypatch.setattr(client, "download_bytes", mantenimiento)

    with pytest.raises(ValueError, match="no respondió el dataset"):
        asyncio.run(client.get_dataset("destituciones"))
    assert client._cache.get("destituciones") is None
