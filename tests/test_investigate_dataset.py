import asyncio

from mcp.server.mcpserver import MCPServer

from helpers.preview_dispatch import PREVIEW_DISPATCH
from helpers.sources import ckan_client
from helpers.user_agent import USER_AGENT
from tools import investigate_dataset as investigate_dataset_module
from tools.investigate_dataset import register_investigate_dataset_tool


def _make_tool():
    mcp = MCPServer("test")
    register_investigate_dataset_tool(mcp)
    return mcp._tool_manager.get_tool("investigate_dataset").fn


_DATASET_WITH_PERIODIC_CSVS = {
    "id": "ds1",
    "name": "precios-cacao",
    "title": "Precios de cacao",
    "resources": [
        {
            "id": "res1",
            "name": "precios_2024_enero.csv",
            "format": "CSV",
            "url": "https://x/precios_2024_enero.csv",
        },
        {
            "id": "res2",
            "name": "precios_2024_febrero.csv",
            "format": "CSV",
            "url": "https://x/precios_2024_febrero.csv",
        },
        {
            "id": "res3",
            "name": "precios_2024_marzo.csv",
            "format": "CSV",
            "url": "https://x/precios_2024_marzo.csv",
        },
    ],
}


async def test_investigate_dataset_previews_first_csv_resource(monkeypatch):
    async def fake_search_datasets(query, rows=1, source="nacional", session=None):
        return {"count": 1, "results": [{"id": "ds1", "name": "precios-cacao"}]}

    async def fake_get_dataset(dataset_id, source="nacional", session=None):
        assert dataset_id == "ds1"
        return _DATASET_WITH_PERIODIC_CSVS

    async def fake_preview_csv(url, max_rows=20, session=None):
        assert url == "https://x/precios_2024_enero.csv"
        return {
            "headers": ["producto", "precio"],
            "rows": [["cacao", "120.5"]],
            "total_rows_in_preview": 1,
            "format": "csv",
        }

    monkeypatch.setattr(ckan_client, "search_datasets", fake_search_datasets)
    monkeypatch.setattr(ckan_client, "get_dataset", fake_get_dataset)
    monkeypatch.setitem(PREVIEW_DISPATCH, "CSV", fake_preview_csv)

    fn = _make_tool()
    result = await fn(query="cacao", format="json")
    data = result.structured_content

    assert data["dataset"]["title"] == "Precios de cacao"
    assert data["resource"]["id"] == "res1"
    assert data["headers"] == ["producto", "precio"]
    assert data["rows"] == [["cacao", "120.5"]]
    # 3 resources sharing a "precios_2024_#.csv" name template -> periodic
    assert data["posible_serie_periodica"] is True


async def test_investigate_dataset_no_search_results(monkeypatch):
    async def fake_search_datasets(query, rows=1, source="nacional", session=None):
        return {"count": 0, "results": []}

    monkeypatch.setattr(ckan_client, "search_datasets", fake_search_datasets)

    fn = _make_tool()
    result = await fn(query="zzz", format="json")
    data = result.structured_content

    assert data["error"] == "sin_resultados"


async def test_investigate_dataset_skips_unpreviewable_resource(monkeypatch):
    async def fake_search_datasets(query, rows=1, source="nacional", session=None):
        return {"count": 1, "results": [{"id": "ds2", "name": "solo-rar"}]}

    async def fake_get_dataset(dataset_id, source="nacional", session=None):
        return {
            "id": "ds2",
            "name": "solo-rar",
            "title": "Solo RAR",
            "resources": [
                {
                    "id": "res1",
                    "name": "archivo.rar",
                    "format": "RAR",
                    "url": "https://x/archivo.rar",
                }
            ],
        }

    monkeypatch.setattr(ckan_client, "search_datasets", fake_search_datasets)
    monkeypatch.setattr(ckan_client, "get_dataset", fake_get_dataset)

    fn = _make_tool()
    result = await fn(query="archivo", format="json")
    data = result.structured_content

    assert data["error"] == "sin_recurso_previsualizable"
    assert data["recursos"][0]["id"] == "res1"


async def test_investigate_dataset_lets_download_own_its_session(monkeypatch):
    # The bare shared httpx.AsyncClient used to bypass the User-Agent and
    # geo proxy that download_bytes applies when it owns the session.
    async def fake_search_datasets(query, rows=1, source="nacional", session=None):
        return {"count": 1, "results": [{"id": "ds1", "name": "precios-cacao"}]}

    async def fake_get_dataset(dataset_id, source="nacional", session=None):
        assert session is not None
        assert session.headers["user-agent"] == USER_AGENT
        return _DATASET_WITH_PERIODIC_CSVS

    seen: dict[str, object] = {}

    async def fake_preview_csv(url, max_rows=20, session=None):
        seen["session"] = session
        return {"headers": ["a"], "rows": [["1"]], "total_rows_in_preview": 1, "format": "csv"}

    monkeypatch.setattr(ckan_client, "search_datasets", fake_search_datasets)
    monkeypatch.setattr(ckan_client, "get_dataset", fake_get_dataset)
    monkeypatch.setitem(PREVIEW_DISPATCH, "CSV", fake_preview_csv)

    fn = _make_tool()
    await fn(query="cacao", format="json")

    assert seen["session"] is None


async def test_investigate_dataset_bounds_content_type_sniffs(monkeypatch):
    from helpers.sources import ckan_client

    resources = [
        # "HTML" with no extension is UNKNOWN to classify_resource_format (an
        # empty format defaults to CSV), so each one needs a Content-Type sniff.
        {"id": f"r{i}", "name": f"archivo {i}", "url": f"https://x/blob/{i}", "format": "HTML"}
        for i in range(60)
    ]
    dataset = {
        "id": "ds1",
        "name": "muchos-blobs",
        "title": "Muchos blobs",
        "resources": resources,
    }

    async def fake_search_datasets(query, rows=1, source="nacional", session=None):
        return {"count": 1, "results": [{"id": "ds1", "name": "muchos-blobs"}]}

    async def fake_get_dataset(dataset_id, source="nacional", session=None):
        return dataset

    sniffed: list[str] = []
    in_flight = 0
    max_in_flight = 0

    async def fake_sniff(url, session=None):
        nonlocal in_flight, max_in_flight
        in_flight += 1
        max_in_flight = max(max_in_flight, in_flight)
        await asyncio.sleep(0.01)
        in_flight -= 1
        sniffed.append(url)
        return "application/octet-stream"

    monkeypatch.setattr(ckan_client, "search_datasets", fake_search_datasets)
    monkeypatch.setattr(ckan_client, "get_dataset", fake_get_dataset)
    monkeypatch.setattr(investigate_dataset_module, "sniff_content_type", fake_sniff)

    mcp = MCPServer("test")
    investigate_dataset_module.register_investigate_dataset_tool(mcp)
    fn = mcp._tool_manager.get_tool("investigate_dataset").fn
    result = await fn(query="blobs", format="json")

    assert result.structured_content["error"] == "sin_recurso_previsualizable"
    assert len(sniffed) == investigate_dataset_module._MAX_SNIFFED_RESOURCES
    assert max_in_flight <= investigate_dataset_module._SNIFF_CONCURRENCY


async def test_investigate_dataset_says_which_sheet_and_files_are_not_shown(monkeypatch):
    # One sheet of a workbook, or one file of a .zip, used to pass for the whole resource.
    async def fake_search_datasets(query, rows=1, source="nacional", session=None):
        return {"count": 1, "results": [{"id": "ds1"}]}

    async def fake_get_dataset(dataset_id, source="nacional", session=None):
        res = {"id": "r1", "name": "Datos", "format": "ZIP", "url": "https://x/datos.zip"}
        return {"id": "ds1", "name": "ds1", "title": "Datos", "resources": [res]}

    async def fake_preview_zip(url, max_rows=20, session=None):
        return {
            "headers": ["anio"],
            "rows": [["2015"]],
            "total_rows_in_preview": 1,
            "format": "zip",
            "sheet": "2015",
            "sheets": ["2015", "2025"],
            "member_name": "2015.csv",
            "other_members": ["2025.csv"],
        }

    monkeypatch.setattr(ckan_client, "search_datasets", fake_search_datasets)
    monkeypatch.setattr(ckan_client, "get_dataset", fake_get_dataset)
    monkeypatch.setitem(PREVIEW_DISPATCH, "ZIP", fake_preview_zip)

    fn = _make_tool()
    data = (await fn(query="datos", format="json")).structured_content
    text = (await fn(query="datos")).content[0].text

    assert data["sheets"] == ["2015", "2025"]
    assert data["member_name"] == "2015.csv"
    assert data["other_members"] == ["2025.csv"]
    assert "El libro tiene 2 hojas y esta es solo una: 2015; 2025" in text
    assert "Archivo interno: 2015.csv" in text
    assert "1 archivo(s) de datos más, que no se muestran: 2025.csv" in text
