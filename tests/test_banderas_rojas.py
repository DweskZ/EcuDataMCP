import asyncio

import pytest
from mcp.server.mcpserver import MCPServer

from helpers.sources import banderas_rojas_client as client
from tools import register_tools

_COLS = (
    "ocid,date,procurement_method,procurement_method_details,start_date,title,description,"
    "amount,supplier_ids,buyer_ids,buyer_names,awards_suppliers_name,awards_items_description,"
    "awards_items_classification_id,comp,traz,trans,temp,"
    + ",".join(client.INDICADORES)
    + ",rcd___id"
)


def _row(ocid: str, buyer: str, supplier: str, comp: str, trans: str, single: str) -> str:
    indicadores = ["1"] * len(client.INDICADORES)
    indicadores[0] = single  # tender_single_bidder_only
    return ",".join(
        [
            ocid,
            "1707973200",
            "direct",
            "Catálogo electrónico",
            "NA",
            "Medicamentos",
            "Orden de compra",
            "77562",
            "EC-RUC-1791240502001-14583",
            "EC-RUC-1660003510001-2711",
            buyer,
            supplier,
            "Suero",
            "3525015266",
            comp,
            "1",
            trans,
            "1",
            *indicadores,
            "hr3gihhg",
        ]
    )


# Shape of the 2024 file as served on 2026-12-15, three rows.
_CSV_2024 = (
    "\n".join(
        [
            _COLS,
            _row("ocds-a-1", "HOSPITAL GENERAL PUYO", "CEDIMED CIA. LTDA.", "1", "1", "1"),
            _row("ocds-a-2", "HOSPITAL GENERAL PUYO", "FRESENIUS KABI S.A", "0.8333", "0.5", "0"),
            _row("ocds-a-3", "Hospital Eugenio Espejo", "HOSPIMEDIKKA", "0.6667", "1", "0"),
        ]
    )
    + "\n"
)


@pytest.fixture(autouse=True)
def _fake_s3(monkeypatch):
    monkeypatch.setenv("ECUADOR_MCP_DISK_CACHE", "0")
    client._cache.clear()
    calls: list[tuple[str, int]] = []

    async def fake_download(url, *args, max_bytes=0, **kwargs):
        calls.append((url, max_bytes))
        if url.endswith("2024.csv"):
            return _CSV_2024.encode(), False
        # A big year: the download stops mid-row.
        return (_CSV_2024 + "ocds-cut,17079").encode(), True

    monkeypatch.setattr(client, "download_bytes", fake_download)
    return calls


def test_catalog_lists_every_year_and_marks_2024_as_queryable():
    result = asyncio.run(client.get_banderas())

    assert result["total"] == 10
    queryable = [a["anio"] for a in result["archivos"] if a["consultable_aqui"]]
    assert queryable == [2024]
    assert result["archivos"][0]["url"].endswith("/fcd/banderas-rojas/2015.csv")


def test_2024_sorted_worst_first_with_flags():
    result = asyncio.run(client.get_banderas(2024))

    assert [p["ocid"] for p in result["procedimientos"]] == ["ocds-a-2", "ocds-a-3", "ocds-a-1"]
    worst = result["procedimientos"][0]
    assert worst["puntaje_minimo"] == 0.5 and worst["fecha"] == "2024-02-15"
    assert worst["banderas"] == {"tender_single_bidder_only": 0.0}
    assert result["banderas_por_indicador"] == {"tender_single_bidder_only": 2}


def test_2024_filters():
    assert asyncio.run(client.get_banderas(2024, entidad="eugenio espejo"))["total"] == 1
    assert asyncio.run(client.get_banderas(2024, proveedor="fresenius"))["total"] == 1
    assert asyncio.run(client.get_banderas(2024, bandera="tender_single_bidder_only"))["total"] == 2
    assert asyncio.run(client.get_banderas(2024, puntaje_max=0.6))["total"] == 1
    assert asyncio.run(client.get_banderas(2024, ocid="ocds-a-3"))["total"] == 1


def test_big_year_returns_a_sample_and_drops_the_cut_row(_fake_s3):
    result = asyncio.run(client.get_banderas(2023, limit=10))

    assert result["muestra"] is True and result["total"] == 3
    assert _fake_s3[-1][1] == client._SAMPLE_BYTES


def test_big_year_refuses_filters_and_points_to_the_script():
    with pytest.raises(ValueError, match="get_download_script"):
        asyncio.run(client.get_banderas(2023, entidad="hospital"))


def test_unknown_indicator_and_year_raise():
    with pytest.raises(ValueError, match="tender_single_bidder_only"):
        asyncio.run(client.get_banderas(2024, bandera="nada"))
    with pytest.raises(ValueError, match="2015-2024"):
        asyncio.run(client.get_banderas(2014))


def test_tool_renders_text():
    mcp = MCPServer("test")
    register_tools(mcp)

    result = asyncio.run(mcp.call_tool("get_banderas_rojas", {"anio": 2024, "puntaje_max": 0.6}))
    text = result.content[0].text
    assert "ocds-a-2" in text and "banderas: tender_single_bidder_only" in text


def test_na_supplier_is_missing_data_not_a_company(monkeypatch):
    csv_text = "\n".join([_COLS, _row("ocds-a-9", "HOSPITAL X", "NA", "1", "1", "1")]) + "\n"

    async def fake_download(url, *args, **kwargs):
        return csv_text.encode(), False

    monkeypatch.setattr(client, "download_bytes", fake_download)
    mcp = MCPServer("test")
    register_tools(mcp)

    result = asyncio.run(mcp.call_tool("get_banderas_rojas", {"anio": 2024}))

    assert result.structured_content["procedimientos"][0]["proveedor"] is None
    assert "HOSPITAL X -> proveedor s/d" in result.content[0].text
