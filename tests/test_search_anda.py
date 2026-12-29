import pytest
from mcp.server.mcpserver import MCPServer

from helpers.sources import anda_client
from tools.search_anda import register_search_anda_tool


def _row(i, title, idno):
    return {"id": str(i), "title": title, "idno": idno, "authoring_entity": "INEC"}


@pytest.fixture
def search(monkeypatch):
    rows = [
        _row(1, "Índice de Precios de la Construcción", "ECU-IPCO-2023"),
        _row(2, "Encuesta Nacional de Empleo, Desempleo y Subempleo - 2019", "ECU-ENEMDU-2019"),
        _row(3, "Encuesta Nacional de Empleo, Desempleo y Subempleo - 2023", "ECU-ENEMDU-2023"),
        _row(4, "Censo de Población", "ECU-CPV-2010"),
    ]

    async def fake_search(query):
        return rows

    monkeypatch.setattr(anda_client, "search_catalog_all", fake_search)
    mcp = MCPServer("test")
    register_search_anda_tool(mcp)

    async def call(query):
        arguments = {"query": query, "verificar_acceso": False, "format": "json"}
        return (await mcp.call_tool("search_anda", arguments)).structured_content

    return call


async def test_a_word_no_study_has_does_not_hide_the_rest(search):
    payload = await search("ENEMDU anual de 2023")
    assert [r["id"] for r in payload["results"]] == ["3", "1", "2"]
    assert payload["total"] == 3 and "algunas" in payload["aviso"]


async def test_full_matches_come_alone_and_without_a_warning(search):
    payload = await search("ENEMDU 2023")
    assert [r["id"] for r in payload["results"]] == ["3"]
    assert "aviso" not in payload


async def test_nothing_in_common_is_still_empty(search):
    payload = await search("volcanes")
    assert payload["results"] == [] and "aviso" not in payload
