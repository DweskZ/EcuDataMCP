import asyncio
import json

import pytest
from mcp.server.mcpserver import MCPServer

from helpers.sources import radiografia_politica_client as client
from tools import register_tools

_META = {"autor_datos_abiertos": "Fundación Ciudadanía y Desarrollo", "licencia": "CC-BY-SA-4.0"}
# Shapes as the API served them on 2026-12-15, trimmed.
_API = {
    "genero": {
        "datosGeneroPersona": [
            {
                "persona_id": 5,
                "nombres_persona": "Guillermo Alberto",
                "apellidos_persona": "Lasso Mendoza",
                "genero_persona": 1,
                "fecha_nacimiento": "1955-11-16",
                "cargo": "Presidente(a) de la República",
                "funcion": "Ejecutiva",
            },
            {
                "persona_id": 169,
                "nombres_persona": "Cristina Eugenia",
                "apellidos_persona": "Reyes Hidalgo",
                "genero_persona": 0,
                "cargo": "Asambleísta Nacional",
                "funcion": "Legislativa",
            },
        ]
    },
    "patrimonio": {
        "datosPatrimonioPersona": [
            {
                "persona_id": 169,
                "nombres_persona": "Cristina Eugenia",
                "apellidos_persona": "Reyes Hidalgo",
                "patrimonio": "375000.00",
                "activos": "382000.00",
                "pasivos": "7000.00",
                "numero_casas": 1,
                "numero_carros": 1,
                "numero_companias": None,
                "fecha_declaracion": "2024-09-30",
                "cargo": "Candidato (a) a Vicepresidente",
                "funcion": "Ejecutiva",
            },
            {
                "persona_id": 169,
                "nombres_persona": "Cristina Eugenia",
                "apellidos_persona": "Reyes Hidalgo",
                "patrimonio": "300000.00",
                "activos": "310000.00",
                "pasivos": "10000.00",
                "numero_casas": 1,
                "numero_carros": 0,
                "numero_companias": None,
                "fecha_declaracion": "2021-05-14",
                "cargo": "Asambleísta Nacional",
                "funcion": "Legislativa",
            },
        ]
    },
    "estudio": {
        "datosEstudiosPersona": [
            {
                "persona_id": 169,
                "nombres_persona": "Cristina Eugenia",
                "apellidos_persona": "Reyes Hidalgo",
                "estudio_area": "Ciencias sociales",
                "profesion_estudio": "Comunicadora",
                "titulos_pegrado": 1,
                "titulos_posgrado": 1,
                "titulos_phd": 0,
                "cargo": "Asambleísta Nacional",
                "funcion": "Legislativa",
            },
        ]
    },
    "sri": {
        "datosSRIPersona": [
            {
                "persona_id": 5,
                "nombres_persona": "Guillermo Alberto",
                "apellidos_persona": "Lasso Mendoza",
                "anio_declaracion": 2021,
                "tipo_impuesto_sri": 1,
                "valor_impuesto_sri": "1067.69",
                "cargo": "Presidente(a) de la República",
                "funcion": "Ejecutiva",
            },
            {
                "persona_id": 5,
                "nombres_persona": "Guillermo Alberto",
                "apellidos_persona": "Lasso Mendoza",
                "anio_declaracion": 2021,
                "tipo_impuesto_sri": 2,
                "valor_impuesto_sri": "0.00",
                "cargo": "Presidente(a) de la República",
                "funcion": "Ejecutiva",
            },
            {
                "persona_id": 5,
                "nombres_persona": "Guillermo Alberto",
                "apellidos_persona": "Lasso Mendoza",
                "anio_declaracion": 2021,
                "tipo_impuesto_sri": 1,
                "valor_impuesto_sri": "1067.69",
                "cargo": "Presidente(a) de la República",
                "funcion": "Ejecutiva",
            },
        ]
    },
}


@pytest.fixture(autouse=True)
def _fake_api(monkeypatch):
    monkeypatch.setenv("ECUADOR_MCP_DISK_CACHE", "0")
    client._cache.clear()
    calls: list[str] = []

    async def fake_download(url, *args, **kwargs):
        calls.append(url)
        endpoint = url.rsplit("/json-", 1)[1]
        return json.dumps({"metaDatos": _META, **_API[endpoint]}).encode(), False

    monkeypatch.setattr(client, "download_bytes", fake_download)
    return calls


def test_joins_endpoints_and_maps_tax_types():
    result = asyncio.run(client.search_funcionarios("lasso"))

    lasso = result["funcionarios"][0]
    assert lasso["genero"] == "Masculino"
    assert lasso["impuestos_sri"] == {
        "2021": {"impuesto_salida_divisas": 1067.69, "impuesto_renta": 0.0}
    }
    assert "fecha_nacimiento" not in lasso
    assert lasso["url"] == "https://www.radiografiapolitica.org/perfil/5"


def test_declarations_newest_first_and_latest_net_worth():
    reyes = asyncio.run(client.search_funcionarios("reyes"))["funcionarios"][0]

    assert [d["fecha_declaracion"] for d in reyes["declaraciones_patrimonio"]] == [
        "2024-09-30",
        "2021-05-14",
    ]
    assert reyes["patrimonio_ultimo"] == 375000.0
    assert reyes["estudios"]["profesion"] == "Comunicadora"
    assert set(reyes["funciones"]) == {"Legislativa", "Ejecutiva"}


def test_filters_and_order():
    assert asyncio.run(client.search_funcionarios(funcion="legislativa"))["total"] == 1
    assert asyncio.run(client.search_funcionarios(cargo="presidente"))["total"] == 2
    assert asyncio.run(client.search_funcionarios(con_patrimonio=True))["total"] == 1
    ordered = asyncio.run(client.search_funcionarios(orden="patrimonio"))["funcionarios"]
    assert ordered[0]["nombre"] == "Cristina Eugenia Reyes Hidalgo"


def test_judicial_scope_uses_its_own_site(_fake_api):
    result = asyncio.run(client.search_funcionarios(alcance="judicial"))

    assert all(u.startswith("https://judicial.radiografiapolitica.org/api/") for u in _fake_api)
    assert result["funcionarios"][0]["url"].startswith(
        "https://judicial.radiografiapolitica.org/perfil/"
    )


def test_tool_renders_text():
    mcp = MCPServer("test")
    register_tools(mcp)

    result = asyncio.run(mcp.call_tool("search_funcionarios_patrimonio", {"query": "reyes"}))
    text = result.content[0].text
    assert "USD 375,000.00" in text and "Licencia" in text


def test_contradictory_tax_rows_are_all_returned_and_flagged(monkeypatch):
    # Live on 2026-12-24, 38 person-year-tax combinations had two amounts.
    base = _API["sri"]["datosSRIPersona"][1]
    rows = [
        {**base, "anio_declaracion": 2022, "valor_impuesto_sri": "5103.56"},
        {**base, "anio_declaracion": 2022, "valor_impuesto_sri": "0.00"},
        {**base, "anio_declaracion": 2019, "valor_impuesto_sri": "31628.06"},
        {**base, "anio_declaracion": 2019, "valor_impuesto_sri": "6280.81"},
    ]
    monkeypatch.setitem(_API, "sri", {"datosSRIPersona": rows})

    lasso = asyncio.run(client.search_funcionarios("lasso"))["funcionarios"][0]
    assert lasso["impuestos_sri"]["2022"]["impuesto_renta"] == {
        "conflicto": True,
        "valores": [0.0, 5103.56],
    }

    mcp = MCPServer("test")
    register_tools(mcp)
    result = asyncio.run(mcp.call_tool("search_funcionarios_patrimonio", {"query": "lasso"}))
    text = result.content[0].text
    assert "renta EN CONFLICTO en la fuente (USD 0.00 o USD 5,103.56)" in text
    assert "otros años con valores en conflicto: 2019" in text


def test_a_count_the_declaration_lacks_is_not_printed_as_none():
    from tools.search_funcionarios_patrimonio import _n

    assert (_n(None), _n(0), _n(3)) == ("s/d", "0", "3")
