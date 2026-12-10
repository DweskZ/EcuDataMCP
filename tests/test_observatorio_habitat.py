import asyncio
import io
import json
import zipfile

import pytest
from mcp.server.mcpserver import MCPServer

from helpers.sources import observatorio_habitat_client as client
from tools import register_tools

# Rows as the zip's CSVs had them on 2026-12-10 (SB_02 and CT_01 trimmed).
_SB_02 = (
    "anio,categoria_cod,categoria,nacional,se_nacional,cv_nacional,quito,se_quito,cv_quito\n"
    "2019,adecuado,Alcantarillado o pozo séptico (titular),90.8,0.555,0.61,99.2,0.207,0.21\n"
    "2019,alcantarillado,Alcantarillado,65.2,1.071,1.64,96.9,0.4,0.5\n"
    "2025,alcantarillado,Alcantarillado,70.1,1.0,1.4,97.5,,\n"
)
_CT_01 = "anio,nacional,quito\n2019,4677005,809740\n2021,4720373,802150\n"


def _zip() -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("README.txt", "Observatorio")
        archive.writestr("csv/SB_02.csv", "﻿" + _SB_02)
        archive.writestr("csv/CT_01.csv", _CT_01)
    return buffer.getvalue()


@pytest.fixture(autouse=True)
def _zip_download(monkeypatch):
    monkeypatch.setenv("ECUADOR_MCP_DISK_CACHE", "0")
    client._cache.clear()
    calls = []

    async def fake_download(url, *args, **kwargs):
        calls.append(url)
        return _zip(), False

    monkeypatch.setattr(client, "download_bytes", fake_download)
    return calls


def test_parse_zip_reads_numbers_and_keeps_empty_cells_as_none():
    parsed = client.parse_zip(_zip())

    assert set(parsed) == {"SB_02", "CT_01"}
    last = parsed["SB_02"]["filas"][-1]
    assert last["anio"] == 2025 and last["quito"] == 97.5
    assert last["se_quito"] is None and last["cv_quito"] is None
    assert parsed["CT_01"]["filas"][0]["quito"] == 809740


def test_list_indicadores_names_each_code_and_its_years():
    result = asyncio.run(client.list_indicadores())

    sb_02 = next(i for i in result["indicadores"] if i["codigo"] == "SB_02")
    assert result["total"] == 2
    assert sb_02["nombre"].startswith("Hogares con eliminación adecuada")
    assert sb_02["anios"] == [2019, 2025]
    assert sb_02["ficha_url"].endswith("/fichas/SB_02.pdf")


def test_get_indicador_filters_by_year_and_category_without_accents():
    result = asyncio.run(client.get_indicador("sb_02", anio_desde=2020, categoria="ALCANTARILLADO"))

    assert result["total"] == 1
    assert result["filas"][0]["anio"] == 2025
    assert any("null" in nota for nota in result["notas"])


def test_get_indicador_unknown_code_lists_the_available_ones():
    with pytest.raises(ValueError, match="CT_01, SB_02"):
        asyncio.run(client.get_indicador("XX_99"))


def test_the_zip_is_downloaded_once_per_cache_window(_zip_download):
    asyncio.run(client.get_indicador("CT_01"))
    asyncio.run(client.get_indicador("SB_02"))

    assert len(_zip_download) == 1


def test_the_tool_lists_and_returns_a_series():
    server = MCPServer("test")
    register_tools(server)

    async def call(**args):
        result = await server.call_tool("get_observatorio_habitat", args)
        return result

    listed = asyncio.run(call(format="json"))
    series = asyncio.run(call(indicador="CT_01", format="json"))

    assert json.loads(listed.content[0].text)["total"] == 2
    assert json.loads(series.content[0].text)["filas"][0]["anio"] == 2019
