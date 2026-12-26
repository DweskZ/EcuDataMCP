import logging

import httpx
import pytest
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from helpers import http_client
from helpers.cache import TtlCache
from helpers.sources import sercop_client
from tools.search_contratos import register_search_contratos_tool


@pytest.fixture(autouse=True)
def _reset_sercop_state():
    http_client.reset_cooldowns()
    sercop_client.sercop_search_cache = TtlCache(ttl_seconds=60)
    sercop_client._negative_cache = TtlCache(ttl_seconds=60)
    yield
    http_client.reset_cooldowns()


@pytest.mark.asyncio
async def test_search_contracts_success(httpx_mock):
    httpx_mock.add_response(
        url="https://datosabiertos.compraspublicas.gob.ec/PLATAFORMA/api/search_ocds?year=2024&search=agua&page=1",
        json={
            "total": 1,
            "page": "1",
            "pages": 1,
            "data": [
                {
                    "ocid": "ocds-5wno2w-demo",
                    "title": "001-DEMO",
                    "buyerName": "GAD DEMO",
                    "description": "Obra de agua",
                }
            ],
        },
    )
    result = await sercop_client.search_contracts(search="agua", year=2024, page=1)
    assert result["total"] == 1
    assert result["data"][0]["ocid"] == "ocds-5wno2w-demo"


@pytest.mark.asyncio
async def test_search_contracts_rejects_short_query():
    with pytest.raises(ValueError):
        await sercop_client.search_contracts(search="ab", year=2024)


@pytest.mark.asyncio
async def test_search_contracts_rate_limit(httpx_mock, monkeypatch):
    monkeypatch.setattr(sercop_client, "_MAX_RETRIES", 2)

    async def _no_sleep(_: float) -> None:
        return None

    monkeypatch.setattr(http_client.asyncio, "sleep", _no_sleep)

    url = (
        "https://datosabiertos.compraspublicas.gob.ec/PLATAFORMA/api/search_ocds"
        "?year=2024&search=agua&page=1"
    )
    httpx_mock.add_response(url=url, status_code=429)
    httpx_mock.add_response(url=url, status_code=429)

    with pytest.raises(sercop_client.SercopRateLimitError):
        await sercop_client.search_contracts(search="agua", year=2024, page=1)


@pytest.mark.asyncio
async def test_search_contracts_names_regional_block_on_connect_error(httpx_mock, monkeypatch):
    monkeypatch.setattr(sercop_client, "_MAX_RETRIES", 1)

    async def _no_sleep(_: float) -> None:
        return None

    monkeypatch.setattr(http_client.asyncio, "sleep", _no_sleep)

    httpx_mock.add_exception(httpx.ConnectError("All connection attempts failed"))

    with pytest.raises(RuntimeError, match="compraspublicas.gob.ec"):
        await sercop_client.search_contracts(search="agua", year=2024, page=1)


@pytest.mark.asyncio
async def test_get_contract_record(httpx_mock):
    ocid = "ocds-5wno2w-demo"
    httpx_mock.add_response(
        url=f"https://datosabiertos.compraspublicas.gob.ec/PLATAFORMA/api/record?ocid={ocid}",
        json={
            "records": [
                {
                    "ocid": ocid,
                    "releases": [
                        {
                            "buyer": {"name": "GAD DEMO"},
                            "tender": {"title": "Demo", "status": "complete"},
                            "tag": ["tender", "award"],
                        }
                    ],
                }
            ]
        },
    )
    result = await sercop_client.get_contract_record(ocid)
    assert result["records"][0]["ocid"] == ocid


@pytest.mark.asyncio
async def test_search_contracts_fallback_year(httpx_mock):
    httpx_mock.add_response(
        url="https://datosabiertos.compraspublicas.gob.ec/PLATAFORMA/api/search_ocds?year=2026&search=agua&page=1",
        json={"total": 0, "page": "1", "pages": 0, "data": []},
    )
    httpx_mock.add_response(
        url="https://datosabiertos.compraspublicas.gob.ec/PLATAFORMA/api/search_ocds?year=2025&search=agua&page=1",
        json={
            "total": 1,
            "page": "1",
            "pages": 1,
            "data": [{"ocid": "ocds-2025", "title": "Agua 2025"}],
        },
    )
    result = await sercop_client.search_contracts(
        search="agua", year=2026, page=1, fallback_years=1
    )
    assert result["_resolved_year"] == 2025
    assert result["data"][0]["ocid"] == "ocds-2025"


@pytest.mark.asyncio
async def test_search_rejects_redirect_to_html_without_caching(httpx_mock):
    url = "https://datosabiertos.compraspublicas.gob.ec/PLATAFORMA/api/search_ocds?year=2024&search=agua&page=1"
    target = "https://datosabiertos.compraspublicas.gob.ec/ProcesoContratacion/app/webroot/compras/index.php"
    httpx_mock.add_response(url=url, status_code=302, headers={"Location": target})
    httpx_mock.add_response(url=target, html="<html>Portal de compras</html>")
    httpx_mock.add_response(url=url, json={"total": 0, "page": "1", "pages": 0, "data": []})

    with pytest.raises(sercop_client.SercopResponseError, match="redirección.*JSON"):
        await sercop_client.search_contracts("agua", 2024, fallback_years=1)
    result = await sercop_client.search_contracts("agua", 2024)
    assert result["data"] == []
    assert len(httpx_mock.get_requests()) == 3


@pytest.mark.asyncio
@pytest.mark.parametrize("payload", [[], {}, {"data": None}, {"data": ["invalid"]}])
async def test_search_rejects_unexpected_schema(httpx_mock, payload):
    httpx_mock.add_response(json=payload)
    with pytest.raises(sercop_client.SercopResponseError, match="estructura inesperada"):
        await sercop_client.search_contracts("agua", 2024, fallback_years=1)
    assert len(httpx_mock.get_requests()) == 1


@pytest.mark.asyncio
async def test_search_rejects_invalid_json(httpx_mock):
    httpx_mock.add_response(content=b"{broken", headers={"content-type": "application/json"})
    with pytest.raises(sercop_client.SercopResponseError, match="JSON inválido"):
        await sercop_client.search_contracts("agua", 2024)


@pytest.mark.asyncio
async def test_search_reports_http_error(httpx_mock):
    httpx_mock.add_response(status_code=404)
    with pytest.raises(sercop_client.SercopResponseError, match="HTTP 404"):
        await sercop_client.search_contracts("agua", 2024)


@pytest.mark.asyncio
async def test_record_rejects_unexpected_schema(httpx_mock):
    httpx_mock.add_response(json={"error": "unavailable"})
    with pytest.raises(sercop_client.SercopResponseError, match="estructura inesperada"):
        await sercop_client.get_contract_record("ocds-5wno2w-demo")


@pytest.mark.asyncio
async def test_record_accepts_a_release_package(httpx_mock):
    # Live SERCOP answers some ocids (e.g. CDC-...) with `releases` and no
    # `records`; the tool reads that shape, so the client must not reject it.
    ocid = "ocds-5wno2w-CDC-EPMAPA-PVM-2024-001-312352"
    package = {
        "version": "1.1",
        "releases": [{"id": "CDC-EPMAPA-PVM-2024-001-312352-compiled", "tag": ["tender", "award"]}],
    }
    httpx_mock.add_response(
        url=f"https://datosabiertos.compraspublicas.gob.ec/PLATAFORMA/api/record?ocid={ocid}",
        json=package,
    )

    assert await sercop_client.get_contract_record(ocid) == package


@pytest.mark.asyncio
async def test_record_rejects_a_package_whose_lists_are_not_lists(httpx_mock):
    httpx_mock.add_response(json={"records": "none", "releases": {"id": "x"}})
    with pytest.raises(sercop_client.SercopResponseError, match="estructura inesperada"):
        await sercop_client.get_contract_record("ocds-5wno2w-demo")


@pytest.mark.asyncio
async def test_search_gives_the_slow_portal_a_long_read_budget(httpx_mock, monkeypatch):
    seen = {}
    real_new_client = sercop_client.new_client

    def spy(url, **kwargs):
        seen.update(kwargs)
        return real_new_client(url, **kwargs)

    monkeypatch.setattr(sercop_client, "new_client", spy)
    httpx_mock.add_response(
        url="https://datosabiertos.compraspublicas.gob.ec/PLATAFORMA/api/search_ocds?year=2024&search=ambulancia&page=1",
        json={"total": 0, "page": "1", "pages": 0, "data": []},
    )
    await sercop_client.search_contracts(search="ambulancia", year=2024, page=1)
    assert seen["timeout"].read == 60.0


def _fake_search(monkeypatch, pages_by_year):
    calls = []

    async def fake_get_json(url, params=None, session=None):
        year, page = params["year"], params["page"]
        calls.append((year, page))
        pages = pages_by_year.get(year, [])
        rows = pages[page - 1] if page <= len(pages) else []
        return {"total": sum(map(len, pages)), "page": page, "pages": len(pages), "data": rows}

    monkeypatch.setattr(sercop_client, "_get_json", fake_get_json)
    return calls


async def test_later_pages_stay_in_the_year_page_one_resolved(monkeypatch):
    calls = _fake_search(monkeypatch, {2026: [[{"ocid": "a26"}]], 2025: [[{"ocid": "a25"}]] * 2})

    # 2026 has one page: page 2 is empty, not page 2 of 2025.
    result = await sercop_client.search_contracts("agua", 2026, page=2, fallback_years=2)
    assert (result["data"], result["_resolved_year"]) == ([], 2026)
    assert calls == [(2026, 1), (2026, 2)]


async def test_later_pages_follow_the_fallback_year(monkeypatch):
    _fake_search(monkeypatch, {2025: [[{"ocid": "p1"}], [{"ocid": "p2"}]]})

    result = await sercop_client.search_contracts("agua", 2026, page=2, fallback_years=2)

    assert (result["data"], result["_resolved_year"]) == ([{"ocid": "p2"}], 2025)


@pytest.mark.parametrize(
    "row",
    [
        {"buyer": "GAD QUITO", "suppliers": "ACME", "amount": "1500.500000"},
        {"buyerName": "GAD QUITO", "single_provider": "ACME", "amount": 1500.5},
    ],
)
async def test_search_tool_text_reads_both_field_names_and_the_amount(monkeypatch, row):
    _fake_search(monkeypatch, {2025: [[{"ocid": "x", "title": "T", **row}]]})
    mcp = MCPServer("test")
    register_search_contratos_tool(mcp)

    result = await mcp.call_tool("search_contratos", {"query": "quito", "year": 2025})

    text = result.content[0].text
    assert "Comprador: GAD QUITO" in text and "Proveedor: ACME" in text
    assert "USD 1,500.50" in text
    # Paging a source without a stable order must carry its warning.
    assert "filas distintas" in text and result.structured_content["nota"]


async def test_a_year_before_the_data_starts_is_an_error(httpx_mock):
    with pytest.raises(ValueError, match="desde 2015"):
        await sercop_client.search_contracts("hospital", 2014)
    assert httpx_mock.get_requests() == []


async def test_a_supplier_ruc_never_reaches_the_log(httpx_mock, caplog):
    httpx_mock.add_response(status_code=404)
    mcp = MCPServer("test")
    register_search_contratos_tool(mcp)

    with caplog.at_level("DEBUG", logger="ecuador_mcp"), pytest.raises(ToolError):
        await mcp.call_tool(
            "search_contratos",
            {"query": "hospital", "year": 2024, "supplier": "1700000000001"},
        )

    logged = "\n".join(logging.Formatter().format(r) for r in caplog.records)
    assert "SERCOP GET" in logged
    assert "1700000000001" not in logged
