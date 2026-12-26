import asyncio

import httpx
import pytest
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

import tools.search_ecuador as search_ecuador_module
from helpers.sources import ckan_client, gobec_client, sercop_client, sgr_client
from tools.search_ecuador import register_search_ecuador_tool


def _make_tool():
    mcp = MCPServer("test")
    register_search_ecuador_tool(mcp)
    return mcp._tool_manager.get_tool("search_ecuador").fn


@pytest.fixture
def quiet_sources(monkeypatch):
    """Every source answers empty and fast, so a test can slow one down."""

    async def empty_list(*args, **kwargs):
        return []

    async def no_contracts(*args, **kwargs):
        return {"data": [], "total": 0, "_resolved_year": 2026}

    async def no_events(*args, **kwargs):
        return {"events": [], "total": 0}

    async def no_datasets(*args, **kwargs):
        return {"results": [], "count": 0}

    async def no_regulaciones(*args, **kwargs):
        return {"resultados": [], "paginas_leidas": 1, "hay_mas": False}

    monkeypatch.setattr(ckan_client, "search_datasets", no_datasets)
    monkeypatch.setattr(ckan_client, "list_organizations", empty_list)
    monkeypatch.setattr(gobec_client, "search_tramites", empty_list)
    monkeypatch.setattr(gobec_client, "find_regulaciones", no_regulaciones)
    monkeypatch.setattr(sercop_client, "search_contracts", no_contracts)
    monkeypatch.setattr(sgr_client, "list_risk_events", no_events)


async def test_slow_source_times_out_into_its_own_error_section(monkeypatch, quiet_sources):
    # gob.ec can take minutes; one hanging source must not hold the whole
    # unified search, and its section reports the timeout like any error.
    async def hang(*args, **kwargs):
        await asyncio.sleep(5)
        return []

    monkeypatch.setattr(gobec_client, "search_tramites", hang)
    monkeypatch.setattr(search_ecuador_module, "_SOURCE_TIMEOUT_SECONDS", 0.05)

    tool = _make_tool()
    result = await asyncio.wait_for(tool(query="salud", format="json"), timeout=2)
    payload = result.structured_content

    assert payload["tramites"] == {"error": "la fuente no respondió en 0.05 s"}
    assert payload["datasets"] == {"count": 0, "results": []}
    assert payload["regulaciones"] == []


async def test_source_exceptions_still_render_as_section_errors(monkeypatch, quiet_sources):
    async def boom(*args, **kwargs):
        raise RuntimeError("SGR caído")

    monkeypatch.setattr(sgr_client, "list_risk_events", boom)

    tool = _make_tool()
    payload = (await tool(query="sismo", format="json")).structured_content

    assert payload["riesgos"] == {"error": "SGR caído"}
    assert payload["contratos"]["total"] == 0


async def test_contracts_section_names_the_year_buyer_and_amount(monkeypatch, quiet_sources):
    async def last_year(*args, **kwargs):
        row = {"ocid": "x", "title": "T", "buyer": "GAD QUITO", "suppliers": "ACME", "amount": "10"}
        return {"data": [row], "total": 1, "_resolved_year": 2025}

    monkeypatch.setattr(sercop_client, "search_contracts", last_year)

    text = (await _make_tool()(query="agua")).content[0].text

    assert "Encontrados: 1 en 2025" in text
    assert "Comprador: GAD QUITO" in text and "Proveedor: ACME" in text
    assert "USD 10.00" in text


async def test_tramites_match_word_starts_and_say_the_listing_was_partly_read(
    monkeypatch, quiet_sources
):
    # "RUC" used to match "construcción".
    async def page(*args, **kwargs):
        return [
            {
                "tramite_id": "1",
                "nombre": "Permiso de construcción",
                "descripcion": "instrucciones",
            },
            {"tramite_id": "2", "nombre": "Inscripción de RUC", "descripcion": ""},
        ]

    monkeypatch.setattr(gobec_client, "search_tramites", page)

    result = await _make_tool()(query="RUC", format="json")
    payload = result.structured_content

    assert [t["tramite_id"] for t in payload["tramites"]] == ["2"]
    assert payload["cobertura"]["tramites"] == {
        "coincidencias_en_lo_leido": 1,
        "paginas_leidas": 1,
        "hay_mas": True,
    }


async def test_no_match_in_the_pages_read_is_not_reported_as_no_results(monkeypatch, quiet_sources):
    async def page(*args, **kwargs):
        return [{"tramite_id": "1", "nombre": "Pasaporte"}]

    async def partial_search(*args, **kwargs):
        return {"resultados": [], "paginas_leidas": 2, "hay_mas": True}

    monkeypatch.setattr(gobec_client, "search_tramites", page)
    monkeypatch.setattr(gobec_client, "find_regulaciones", partial_search)

    text = (await _make_tool()(query="minería")).content[0].text
    tramites = text.split("=== Trámites (gob.ec) ===")[1].split("===")[0]
    regulaciones = text.split("=== Regulaciones (gob.ec) ===")[1].split("===")[0]

    for section, pages in ((tramites, 1), (regulaciones, 2)):
        assert "Sin resultados" not in section
        assert "Búsqueda parcial" in section and f"página {pages} " in section


def _fail_everything(monkeypatch):
    async def boom(*args, **kwargs):
        raise httpx.ReadTimeout("")

    for client, name in (
        (ckan_client, "search_datasets"),
        (ckan_client, "list_organizations"),
        (gobec_client, "search_tramites"),
        (gobec_client, "find_regulaciones"),
        (sercop_client, "search_contracts"),
        (sgr_client, "list_risk_events"),
    ):
        monkeypatch.setattr(client, name, boom)


@pytest.mark.parametrize("hidden", ["", "search_contratos"])
async def test_every_section_failing_is_a_tool_error(monkeypatch, hidden):
    # The skipped SERCOP section must not make a total failure look partial.
    monkeypatch.setenv("ECUADOR_MCP_HIDE_TOOLS", hidden)
    _fail_everything(monkeypatch)

    with pytest.raises(ToolError, match="Ninguna fuente respondió") as error:
        await _make_tool()(query="salud")
    assert "datasets: la fuente no respondió (ReadTimeout)" in str(error.value)


async def test_a_section_past_its_deadline_reads_as_no_answer_in_text(monkeypatch, quiet_sources):
    async def hang(*args, **kwargs):
        await asyncio.sleep(5)

    monkeypatch.setattr(sercop_client, "search_contracts", hang)
    monkeypatch.setattr(search_ecuador_module, "_SOURCE_TIMEOUT_SECONDS", 0.05)

    text = (await _make_tool()(query="salud")).content[0].text
    section = text.split("=== Contratos públicos")[1].split("=== Eventos")[0]

    assert "la fuente no respondió en 0.05 s" in section
    assert "Sin resultados" not in section


async def test_sercop_is_skipped_and_not_recommended_where_it_is_hidden(monkeypatch, quiet_sources):
    async def must_not_run(*args, **kwargs):
        raise AssertionError("SERCOP was queried")

    monkeypatch.setattr(sercop_client, "search_contracts", must_not_run)
    monkeypatch.setenv("ECUADOR_MCP_HIDE_TOOLS", "search_contratos,get_contrato_info")

    mcp = MCPServer("test")
    register_search_ecuador_tool(mcp)
    tool = mcp._tool_manager.get_tool("search_ecuador")
    result = await tool.fn(query="salud", format="json")
    text = (await tool.fn(query="salud")).content[0].text

    assert result.structured_content["contratos"] == {
        "omitido": "este servidor no tiene acceso a la API de SERCOP"
    }
    assert "No consultado: este servidor no tiene acceso" in text
    assert "search_contratos" not in text and "get_contrato_info" not in text
    assert "SERCOP" not in tool.description


async def test_names_the_tool_that_holds_the_figure(quiet_sources):
    # "inflación" found nothing here and named no tool that has the figure.
    result = await _make_tool()(query="inflación anual")

    [first, *_] = result.structured_content["herramientas_sugeridas"]
    assert first["llamada"] == 'search_inec_publicaciones(query="IPC")'
    assert first["llamada"] in result.content[0].text
