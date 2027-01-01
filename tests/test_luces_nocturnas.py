"""Night lights by canton: only Ecuador's block of a CSV sorted by country is read."""

import json

import httpx
import pytest
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from helpers.sources import luces_nocturnas
from tools.get_ficha_canton import register_get_ficha_canton_tool

_COLUMNAS = (
    "ISO_A3,NAM_1,NAM_2,year,ntl_quality_prop_0_good,ntl_sum,ntl_mean,"
    "ntl_nogf_5km_sum,ntl_nogf_10km_sum"
)


def _csv() -> bytes:
    def relleno(iso: str) -> list[str]:
        return [f"{iso},P,{'x' * 100},2024,1,1,1,1,1"] * 3000

    ecuador = [
        "ECU,Pichincha,Quito,2023,0.5,100,2,100,100",
        "ECU,Pichincha,Quito,2024,0.5,120,2,120,120",
        "ECU,Sucumbios,Shushufindi,2023,1,90,3,9,NA",
        "ECU,Sucumbios,Shushufindi,2024,1,150,3,15,5",
    ]
    lineas = [_COLUMNAS, *relleno("DZA"), *ecuador, *relleno("EGY")]
    return ("\n".join(lineas) + "\n").encode()


@pytest.fixture
def descargado(httpx_mock):
    """The file served by Range; returns the bytes asked for in each request."""
    luces_nocturnas._cache.clear()
    archivo, pedidos = _csv(), []

    def servir(request: httpx.Request) -> httpx.Response:
        inicio, fin = map(int, request.headers["range"].removeprefix("bytes=").split("-"))
        trozo = archivo[inicio : fin + 1]
        pedidos.append(len(trozo))
        rango = f"bytes {inicio}-{inicio + len(trozo) - 1}/{len(archivo)}"
        return httpx.Response(206, content=trozo, headers={"content-range": rango})

    httpx_mock.add_callback(servir, url=luces_nocturnas.CSV_URL, is_reusable=True)
    return pedidos


async def _llamar(**argumentos):
    server = MCPServer("test")
    register_get_ficha_canton_tool(server)
    result = await server.call_tool("get_ficha_canton", {**argumentos, "format": "json"})
    return json.loads(result.content[0].text)


async def test_ranks_the_cantons_of_the_latest_year(descargado):
    datos = await _llamar()

    assert datos["periodo"] == "2024"
    assert [(f["puesto"], f["codigo"]) for f in datos["ranking"]] == [(1, "2104"), (2, "1701")]
    assert datos["ranking"][0]["sin_quema_5km"] == 15
    assert datos["ranking"][1]["pct_pixeles_buenos"] == 50
    assert "CC BY 4.0" in datos["fuente"]
    # The binary search skips what comes before Ecuador.
    assert len(descargado) > 2 and sum(descargado[:-1]) < 100_000


async def test_a_canton_series_keeps_its_place_each_year(descargado):
    canton = {"codigo": "2104"}
    datos = await luces_nocturnas.luces_nocturnas(canton)

    assert [(f["anio"], f["puesto"]) for f in datos["por_anio"]] == [(2023, 2), (2024, 1)]
    assert datos["por_anio"][0]["sin_quema_10km"] is None


async def test_a_year_without_data_is_an_error(descargado):
    with pytest.raises(ToolError, match="de 2023 a 2024"):
        await _llamar(anio_ranking=2011)
