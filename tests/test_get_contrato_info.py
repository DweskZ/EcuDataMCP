import pytest
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from helpers.sources import sercop_client
from tools.get_contrato_info import register_get_contrato_info_tool

_OCID = "ocds-5wno2w-SIE-GADPP-2025-79-2426"
_RELEASE = {
    "ocid": _OCID,
    "tag": ["tender"],
    "buyer": {"name": "GAD PICHINCHA", "id": "EC-RUC-1760003330001"},
    "tender": {"title": "Medicinas veterinarias"},
}


@pytest.fixture
def server(monkeypatch):
    mcp = MCPServer("test")
    register_get_contrato_info_tool(mcp)
    return mcp


async def test_reads_a_release_package_without_records(server, monkeypatch):
    async def fake_record(ocid, session=None):
        return {"releases": [_RELEASE]}

    monkeypatch.setattr(sercop_client, "get_contract_record", fake_record)

    result = await server.call_tool("get_contrato_info", {"ocid": _OCID, "format": "json"})

    assert "GAD PICHINCHA" in str(result)


async def test_names_the_response_keys_when_no_record(server, monkeypatch):
    async def fake_record(ocid, session=None):
        return {"uri": "x", "version": "1.1"}

    monkeypatch.setattr(sercop_client, "get_contract_record", fake_record)

    with pytest.raises(ToolError, match="claves: uri, version"):
        await server.call_tool("get_contrato_info", {"ocid": _OCID})


async def test_reads_a_release_package_straight_from_the_endpoint(server, httpx_mock):
    # The two layers together: a release package from the real client path,
    # not a mocked get_contract_record. This is what live SERCOP returns for
    # some ocids, and it failed with "estructura inesperada".
    ocid = "ocds-5wno2w-CDC-EPMAPA-PVM-2024-001-312352"
    httpx_mock.add_response(
        url=f"https://datosabiertos.compraspublicas.gob.ec/PLATAFORMA/api/record?ocid={ocid}",
        json={"version": "1.1", "releases": [{**_RELEASE, "ocid": ocid}]},
    )

    result = await server.call_tool("get_contrato_info", {"ocid": ocid, "format": "json"})

    assert "GAD PICHINCHA" in str(result)


async def test_cut_lists_declare_their_full_counts(server, monkeypatch):
    awards = [
        {"id": i, "value": {"amount": 10}, "suppliers": [{"name": f"P{j}"} for j in range(7)]}
        for i in range(25)
    ]
    contracts = [{"id": i, "value": {"amount": 10}} for i in range(12)]

    async def fake_record(ocid, session=None):
        return {"releases": [{**_RELEASE, "awards": awards, "contracts": contracts}]}

    monkeypatch.setattr(sercop_client, "get_contract_record", fake_record)

    result = await server.call_tool("get_contrato_info", {"ocid": _OCID})

    data, text = result.structured_content, result.content[0].text
    assert (data["total_adjudicaciones"], data["total_contratos"]) == (25, 12)
    assert data["awards"][0]["total_proveedores"] == 7
    assert "Adjudicaciones (mostrando 5 de 25):" in text
    assert "Contratos (mostrando 5 de 12):" in text
    assert "Proveedores: mostrando 3 de 7" in text


async def test_contract_amounts_carry_the_source_error_warning(server, monkeypatch):
    release = {
        **_RELEASE,
        "awards": [{"id": 1, "value": {"amount": 15000}}],
        "contracts": [{"id": 1, "value": {"amount": 180000000}}],
    }

    async def fake_record(ocid, session=None):
        return {"releases": [release]}

    monkeypatch.setattr(sercop_client, "get_contract_record", fake_record)

    result = await server.call_tool("get_contrato_info", {"ocid": _OCID})

    # The published value stays, with the warning next to it.
    assert result.structured_content["contracts"][0]["value"]["amount"] == 180000000
    assert "no es confiable" in result.structured_content["nota"]
    assert "no es confiable" in result.content[0].text


async def test_a_record_without_contracts_has_no_amount_warning(server, monkeypatch):
    async def fake_record(ocid, session=None):
        return {"releases": [{**_RELEASE, "contracts": [{"id": 1, "value": None}]}]}

    monkeypatch.setattr(sercop_client, "get_contract_record", fake_record)

    result = await server.call_tool("get_contrato_info", {"ocid": _OCID})

    assert "nota" not in result.structured_content
