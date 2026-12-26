import re

import pytest
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from helpers.sources import bce_client
from tools.get_salario_basico import register_get_salario_basico_tool

# Invented figures.
VALORES = {
    "Nov 2025": 100,
    "Dic 2025": 100,
    "Ene 2026": 110,
    "Feb 2026": 110,
    "Mar 2026": 115,
    "Abr 2026": None,
}


@pytest.fixture
def ask(httpx_mock):
    bce_client.clear_caches()

    async def _ask(valores=VALORES, label="Remuneraciones Unificadas", **kwargs):
        httpx_mock.add_response(
            url=re.compile(r".*/bcedata/v1/(?!grid).*"),
            json={
                "context": {"nom_grupo": "salario unificado"},
                "frecuencias": ["Mensual"],
                "unidades": {"Mensual": ["Indice", "USD"]},
                "range_by_freq": {"Mensual": {"minYm": "2025-11", "maxYm": "2026-04"}},
            },
        )
        httpx_mock.add_response(
            url=re.compile(r".*/bcedata/v1/grid.*unidad=USD.*"),
            json={
                "columns": list(valores),
                "rows": [
                    {"tipo": "Series", "label": "TOTAL", "values": {"Ene 2026": 999}},
                    {"tipo": "Series", "label": label, "values": valores},
                ],
            },
        )
        mcp = MCPServer("test")
        register_get_salario_basico_tool(mcp)
        result = await mcp._tool_manager.get_tool("get_salario_basico").fn(**kwargs)
        return result.content[0].text, result.structured_content

    yield _ask
    bce_client.clear_caches()


async def test_one_row_per_year_and_per_change_within_the_year(ask):
    _, data = await ask()

    assert [(f["vigente_desde"], f["valor_usd"]) for f in data["salarios"]] == [
        ("2025-11", 100),
        ("2026-01", 110),
        ("2026-03", 115),
    ]
    assert data["salarios"][1]["url"].endswith("&desde=2026-01&hasta=2026-01")


async def test_year_missing_from_the_series_is_said_and_kept_apart(ask):
    text, data = await ask(anio=2027)

    assert data["salarios"] == []
    assert "no trae 2027" in data["aviso"]
    assert data["anunciado"]["anio"] == 2027
    assert "Anunciado para 2027, fuera de la serie" in text


async def test_announcement_goes_away_once_the_series_has_the_year(ask):
    _, data = await ask(valores={**VALORES, "Ene 2027": 120}, anio=2027)

    assert [f["valor_usd"] for f in data["salarios"]] == [120]
    assert "anunciado" not in data
    assert "aviso" not in data


async def test_missing_series_is_an_error_not_an_empty_answer(ask):
    with pytest.raises(ToolError, match="no trae 'Remuneraciones Unificadas'"):
        await ask(label="Otra serie")
