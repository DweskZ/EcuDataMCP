"""Night lights by parish: the pixel recipe and the series the tool returns."""

import json
import math
import struct
from array import array

import httpx
import pytest
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from helpers.sources import luces_parroquias
from helpers.sources import luces_parroquias_build as build
from tools.get_ficha_canton import register_get_ficha_canton_tool


def _anillo(col0: float, col1: float, fila0: float, fila1: float) -> list[list[float]]:
    """A box given in pixel edges of the world grid, as a lon/lat ring."""
    x0, x1 = (build.X0 + c * build.PASO for c in (col0, col1))
    y0, y1 = (build.Y0 - f * build.PASO for f in (fila0, fila1))
    return [[x0, y0], [x1, y0], [x1, y1], [x0, y1], [x0, y0]]


def test_a_polygon_owns_the_pixels_whose_centre_it_holds():
    # Columns 10.4 to 13.4: centres 10.5, 11.5 and 12.5; a hole takes 11.5 out.
    anillos = [_anillo(10.4, 13.4, 300, 301), _anillo(11.1, 11.9, 300.2, 300.8)]

    assert build.filas_de_pixeles(anillos) == [(300, 10, 11), (300, 12, 13)]


def test_pixels_are_stored_tile_by_tile_and_handed_to_their_parish():
    teselas, duenos = build.repartir(
        {"b": [_anillo(256, 258, 0, 1)], "a": [_anillo(0, 1, 1, 2)]}, columnas=512
    )

    assert teselas == {0: [256], 1: [0, 1]}
    assert duenos == {"a": [0], "b": [1, 2]}


def test_a_year_is_the_median_of_the_cloud_free_months_without_background():
    nan = float("nan")
    meses = [
        (array("f", [10, 0.2, 9]), array("H", [3, 1, 0])),
        (array("f", [90, 0.3, 9]), array("H", [1, 1, 0])),
        (array("f", [12, 0.4, 9]), array("H", [2, 1, 0])),
        (array("f", [nan, 7.0, 9]), array("H", [0, 0, 0])),
    ]

    valores, observados = build.anual(meses)

    assert valores[:2] == [12, 0.0] and math.isnan(valores[2])
    assert observados == [3, 3, 0]


def test_only_the_wanted_tiles_are_read_from_the_raster(monkeypatch):
    # A BigTIFF of two tiles; the "compression" is undone by the patched decoder.
    entradas = [(259, 3, 1, 5), (322, 3, 1, 256), (323, 3, 1, 256)]
    ifd = struct.pack("<Q", 5)
    for etiqueta, tipo, cuantos, valor in [*entradas, (324, 16, 2, 200), (325, 16, 2, 216)]:
        ifd += struct.pack("<HHQQ", etiqueta, tipo, cuantos, valor)
    cabecera = (b"II+\x00\x08\x00\x00\x00" + struct.pack("<Q", 16) + ifd).ljust(200, b"\0")
    indice = struct.pack("<QQQQ", 2000, 2004, 4, 4)
    archivo = (cabecera + indice).ljust(2000, b"\0") + b"aaaabbbb"
    pedidos = []

    def servir(request: httpx.Request) -> httpx.Response:
        desde, hasta = map(int, request.headers["range"].removeprefix("bytes=").split("-"))
        pedidos.append((desde, hasta))
        return httpx.Response(206, content=archivo[desde : hasta + 1])

    monkeypatch.setattr(build.LZWDecode, "decode", staticmethod(bytes))
    with httpx.Client(transport=httpx.MockTransport(servir)) as cliente:
        teselas = build.leer_teselas(cliente, "https://x/a.tif", [1])

    assert teselas == {1: b"bbbb"}
    assert pedidos[-1] == (2004, 2007)


async def _llamar(**argumentos):
    server = MCPServer("test")
    register_get_ficha_canton_tool(server)
    result = await server.call_tool("get_ficha_canton", {**argumentos, "format": "json"})
    return json.loads(result.content[0].text)


@pytest.fixture
def tabla(tmp_path, monkeypatch):
    def serie(suma):
        return {"pixeles": 10, "serie": [[suma, 8, 100.0, 11.0], [suma * 2, 9, 100.0, 12.0]]}

    datos = {
        "generado": "2027-01-01",
        "anios": [2022, 2023],
        "meses_con_compuesto": {"2022": 12, "2023": 6},
        # Tumbaco, another Quito parish and one of another canton.
        "parroquias": {"170184": serie(25.0), "170180": serie(75.0), "090150": serie(500.0)},
    }
    archivo = tmp_path / "luces.json"
    archivo.write_text(json.dumps(datos), encoding="utf-8")
    meses = {
        "meses": ["2023-01", "2023-03"],
        "sin_dato": {"2023-02": "sin compuesto en la fuente"},
        "parroquias": {"170184": {"suma": [40, None], "cobertura": [90, 0]}},
    }
    mensual = tmp_path / "mensual.json"
    mensual.write_text(json.dumps(meses), encoding="utf-8")
    monkeypatch.setattr(luces_parroquias, "_ARCHIVO", archivo)
    monkeypatch.setattr(luces_parroquias, "_ARCHIVO_MENSUAL", mensual)
    luces_parroquias._tabla.cache_clear()
    luces_parroquias._mensual.cache_clear()
    yield
    luces_parroquias._tabla.cache_clear()
    luces_parroquias._mensual.cache_clear()


async def test_a_parish_gets_its_series_rank_and_share_of_its_canton(tabla):
    datos = await _llamar(canton="Quito", parroquia="tumbaco")

    assert datos["parroquia"]["codigo"] == "170184" and datos["parroquias_comparadas"] == 3
    antes, despues = datos["por_anio"]
    assert (antes["suma"], antes["puesto"], antes["pct_del_canton"]) == (25, 3, 25.0)
    assert "aviso" not in antes and "no compares" in despues["aviso"]
    assert "parcial" not in antes and "solo 6 meses" in despues["parcial"]
    assert "mensual" not in datos


async def test_the_months_of_a_year_say_why_some_are_empty(tabla):
    datos = await _llamar(parroquia="170184", anio_mensual=2023)
    enero, febrero, marzo = datos["mensual"]["por_mes"]

    assert (enero["suma"], enero["cobertura_pct"]) == (40, 90)
    assert febrero["suma"] is None and "sin compuesto" in febrero["motivo"]
    assert marzo["suma"] is None and "sin nubes" in marzo["motivo"]
    with pytest.raises(ToolError, match="no de 2030"):
        await _llamar(parroquia="170184", anio_mensual=2030)


def test_a_month_sums_the_observed_pixels_above_the_floor():
    mes = (array("f", [5, 0.2, 7]), array("H", [2, 1, 0]))

    assert build.mensual(mes, [0, 1, 2]) == (5, 67)
    assert build.mensual(mes, [2]) == (None, 0)


async def test_a_parish_missing_from_the_boundaries_has_no_figure(tabla):
    datos = await _llamar(parroquia="010150")

    assert datos["estado"] == "sin_dato" and "por_anio" not in datos


def test_the_bundled_file_covers_the_parishes():
    luces_parroquias._tabla.cache_clear()
    datos = luces_parroquias._tabla()

    assert len(datos["parroquias"]) == 1040 and datos["anios"][0] == 2012
    assert all(len(p["serie"]) == len(datos["anios"]) for p in datos["parroquias"].values())
    luces_parroquias._mensual.cache_clear()
    meses = luces_parroquias._mensual()
    assert meses["parroquias"].keys() == datos["parroquias"].keys()
    assert meses["meses"][-1] == "2025-06" and "2017-10" in meses["sin_dato"]


@pytest.mark.parametrize(
    "argumentos",
    [{"parroquia": "Tumbaco"}, {"parroquia": "999999"}, {"parroquia": "170184", "mes": 1}],
)
async def test_an_unclear_parish_request_is_an_error(argumentos):
    with pytest.raises(ToolError, match="parroquia"):
        await _llamar(**argumentos)
