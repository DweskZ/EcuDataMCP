"""Night lights by canton: only Ecuador's block of a CSV sorted by country is read."""

import json

import httpx
import pytest
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from helpers.sources import luces_nocturnas
from tools.get_ficha_canton import register_get_ficha_canton_tool

_COLUMNAS = [
    "ISO_A3",
    "NAM_1",
    "NAM_2",
    "year",
    "n_gasflaring_locs",
    *(f"ntl_quality_prop_{c}" for c in ("na", "0_good", "1_poor", "2_gapfilled")),
    *(
        f"ntl_{grupo}{e}"
        for grupo in ("", "gf_5km_", "nogf_5km_", "gf_10km_", "nogf_10km_")
        for e in ("sum", "mean", "median", "max", "q05", "q95")
    ),
]
MENSUAL_URL = f"{luces_nocturnas._ARCHIVOS}/DR0095699/ntl_adm2_monthly_2025.csv"


def _linea(provincia: str, canton: str, periodo: str, buenos: str, suma: str, lejos: str) -> str:
    """A row: `lejos` is the sum 10 km away from flares."""
    fila = dict.fromkeys(_COLUMNAS, "1")
    fila |= {"ISO_A3": "ECU", "NAM_1": provincia, "NAM_2": canton, "year": periodo}
    fila |= {"n_gasflaring_locs": "776", "ntl_quality_prop_0_good": buenos, "ntl_sum": suma}
    fila |= {"ntl_nogf_5km_sum": str(int(suma) // 10), "ntl_nogf_10km_sum": lejos}
    fila |= {"ntl_gf_10km_sum": "0", "ntl_gf_10km_mean": "NA", "ntl_median": "0.5"}
    return ",".join(fila.values())


def _csv(columna: str, ecuador: list[str]) -> bytes:
    def relleno(iso: str) -> list[str]:
        return [",".join([iso, "P", "x" * 300, *["1"] * (len(_COLUMNAS) - 3)])] * 2000

    cabecera = ",".join(_COLUMNAS).replace("year", columna)
    return ("\n".join([cabecera, *relleno("DZA"), *ecuador, *relleno("EGY")]) + "\n").encode()


_ANUAL = _csv(
    "year",
    [
        _linea("Pichincha", "Quito", "2023", "0.5", "100", "100"),
        _linea("Pichincha", "Quito", "2024", "0.5", "120", "120"),
        _linea("Sucumbios", "Shushufindi", "2023", "1", "90", "NA"),
        _linea("Sucumbios", "Shushufindi", "2024", "1", "150", "5"),
    ],
)
_MENSUAL = _csv(
    "date",
    [_linea("Pichincha", "Quito", f"2025-{m:02d}-01", "1", "10", "10") for m in (2, 1)],
)


@pytest.fixture
def descargado(httpx_mock):
    """The files served by Range; returns the bytes asked for in each request."""
    luces_nocturnas._cache.clear()
    archivos = {luces_nocturnas.CSV_URL: _ANUAL, MENSUAL_URL: _MENSUAL}
    pedidos = []

    def servir(request: httpx.Request) -> httpx.Response:
        archivo = archivos[str(request.url)]
        inicio, fin = map(int, request.headers["range"].removeprefix("bytes=").split("-"))
        trozo = archivo[inicio : fin + 1]
        pedidos.append(len(trozo))
        rango = f"bytes {inicio}-{inicio + len(trozo) - 1}/{len(archivo)}"
        return httpx.Response(206, content=trozo, headers={"content-range": rango})

    httpx_mock.add_callback(servir, is_reusable=True)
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
    assert len(descargado) > 2 and sum(descargado[:-1]) < 200_000


async def test_a_canton_series_keeps_its_place_each_year(descargado):
    canton = {"codigo": "2104"}
    datos = await luces_nocturnas.luces_nocturnas(canton)

    assert [(f["anio"], f["puesto"]) for f in datos["por_anio"]] == [(2023, 2), (2024, 1)]
    primero = datos["por_anio"][0]
    assert primero["sin_quema_10km"] is None
    assert (primero["mediana_por_pixel"], primero["pct_pixeles_pobres"]) == (0.5, 100)
    assert primero["quema"]["cerca_10km"] == {
        "suma": 0,
        "media": None,
        "mediana": 1,
        "maximo": 1,
        "p05": 1,
        "p95": 1,
    }
    # The same in every canton, so it is not given as the canton's.
    assert datos["sitios_quema_pais"]["valor"] == 776
    assert "mensual" not in datos


async def test_a_year_of_months_comes_from_its_own_file(descargado):
    datos = await luces_nocturnas.luces_nocturnas({"codigo": "1701"}, anio_mensual=2025)

    assert [f["mes"] for f in datos["mensual"]["por_mes"]] == ["2025-01", "2025-02"]
    assert datos["mensual"]["url_archivo"] == MENSUAL_URL


async def test_months_need_a_published_year_and_filters_their_place():
    with pytest.raises(ValueError, match="de 2012 a 2025"):
        await luces_nocturnas.luces_nocturnas({"codigo": "1701"}, anio_mensual=2026)
    with pytest.raises(ToolError, match="necesita `anio_mensual`"):
        await _llamar(mes=2)
    with pytest.raises(ToolError, match="son del ranking"):
        await _llamar(canton="Quito", todas_columnas=True)


async def test_a_year_without_data_is_an_error(descargado):
    with pytest.raises(ToolError, match="de 2023 a 2024"):
        await _llamar(anio_ranking=2011)


async def test_all_columns_of_the_ranking_come_in_declared_pages(descargado, monkeypatch):
    monkeypatch.setattr(luces_nocturnas, "_PAGINA_COMPLETA", 1)
    datos = await _llamar(todas_columnas=True)

    assert (datos["total"], len(datos["ranking"])) == (2, 1)
    assert datos["metadatos"]["paginacion"]["siguiente"] == {"offset": 1}
    assert {"maximo_pixel", "p05_pixel", "p95_pixel", "quema"} <= datos["ranking"][0].keys()
    resto = await _llamar(todas_columnas=True, offset=1)
    assert [f["puesto"] for f in resto["ranking"]] == [2]
    assert resto["metadatos"]["paginacion"]["hay_mas"] is False


async def test_ranks_one_month_the_latest_by_default(descargado):
    datos = await _llamar(anio_mensual=2025)

    assert datos["periodo"] == "2025-02"
    assert datos["url_archivo"] == MENSUAL_URL
    assert [f["codigo"] for f in datos["ranking"]] == ["1701"]
    assert (await _llamar(anio_mensual=2025, mes=1))["periodo"] == "2025-01"
    with pytest.raises(ToolError, match="No hay datos de 2025-03"):
        await _llamar(anio_mensual=2025, mes=3)
