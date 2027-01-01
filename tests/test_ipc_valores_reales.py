"""Amounts in constant dollars, checked against the rates INEC published.

fixtures/ipc_total_1999_2026.json holds INEC's national total: the spliced
workbook of July 2026 (2005 on) and "SERIE HISTORICA IPC_06_2026.xls" (from 1999
here, 1969 in the file), read on 2026-12-31.
"""

import copy
import json
from pathlib import Path

import pytest
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from helpers.guia import sugerir
from helpers.sources import ipc_client
from helpers.verificacion.comparar import Cita, comparar
from helpers.verificacion.observaciones import leer_resultado
from tests.test_ipc import INEC, servir  # noqa: F401
from tools.ipc import register_ipc_tools

LARGA = json.loads(
    (Path(__file__).parent / "fixtures" / "ipc_total_1999_2026.json").read_text(encoding="utf-8")
)
HISTORICA = LARGA["historica"]


def _inec_desde_2005() -> dict:
    """The workbooks of test_ipc with the spliced sheet as wide as INEC's."""
    datos = copy.deepcopy(INEC)
    tabla = datos["Nacional"]["empalme"]
    extra = len(LARGA["empalmada"]["headers"]) - 12
    assert LARGA["empalmada"]["headers"][extra:] == tabla["headers"][3:]
    tabla["headers"][3:] = LARGA["empalmada"]["headers"]
    for fila in tabla["rows"]:
        # 50 would show in the personal index if the long history leaked into it.
        fila[3:3] = LARGA["empalmada"]["total"][:extra] if fila[0] == "General" else [50.0] * extra
    return datos


@pytest.fixture
def indices():
    empalmada = dict(
        zip(ipc_client.meses_entre("2005-01", "2026-06"), LARGA["empalmada"]["total"], strict=True)
    )
    mensual = INEC["Nacional"]["mensual"]
    nuevos = dict(
        zip(ipc_client.meses_entre("2026-07", "2026-11"), mensual["rows"][0][4:], strict=True)
    )
    return {
        **ipc_client.extender(ipc_client.leer_historica(HISTORICA), empalmada),
        **nuevos,
    }


@pytest.fixture
def ask(servir, monkeypatch):  # noqa: F811
    leidas = []
    listar, leer = ipc_client.list_zip_contents, ipc_client.read_zip_member

    async def _listar(url):
        if url != ipc_client._HISTORICA_URL:
            return await listar(url)
        return {"members": [{"name": "a.xlsx"}, {"name": "SERIE HISTORICA IPC_06_2026.xls"}]}

    async def _leer(url, nombre, **kwargs):
        if url != ipc_client._HISTORICA_URL:
            return await leer(url, nombre, **kwargs)
        assert (nombre, kwargs["sheet"]) == ("SERIE HISTORICA IPC_06_2026.xls", "1. ÍNDICE")
        leidas.append(url)
        return HISTORICA

    monkeypatch.setattr(ipc_client, "list_zip_contents", _listar)
    monkeypatch.setattr(ipc_client, "read_zip_member", _leer)

    async def _ask(tool="ipc_valores_reales", **kwargs):
        servir(_inec_desde_2005())
        mcp = MCPServer("test")
        register_ipc_tools(mcp)
        result = await mcp._tool_manager.get_tool(tool).fn(**kwargs)
        return result.content[0].text, result.structured_content

    _ask.leidas = leidas
    return _ask


def _reales(indices, montos, precios_de=""):
    return ipc_client.valores_reales(indices, *ipc_client.leer_montos(montos, precios_de))


# --- Against what INEC published ---


@pytest.mark.parametrize(
    ("desde", "hasta", "publicada"),
    [
        # Boletines Técnicos 06, 07 and 11 of 2026. The second pair and the last
        # two cross the change of base of July 2026.
        ("2026-05", "2026-06", 0.79),
        ("2026-06", "2026-07", -0.09),
        ("2025-06", "2026-06", 1.65),
        ("2025-07", "2026-07", 1.39),
        ("2025-11", "2026-11", 2.00),
    ],
)
def test_price_change_is_the_published_one(indices, desde, hasta, publicada):
    assert round((indices[hasta] / indices[desde] - 1) * 100, 2) == publicada


def test_december_rates_are_the_published_ones_since_2000(indices):
    # Sheet "3. VARIACIÓN ANUAL" of the historic file, December of 2000 to 2025.
    # fmt: off
    publicadas = [
        91.00, 22.44, 9.36, 6.07, 1.95, 3.13, 2.87, 3.32, 8.83, 4.31, 3.33, 5.41, 4.16,
        2.70, 3.67, 3.38, 1.12, -0.20, 0.27, -0.07, -0.93, 1.94, 3.74, 1.35, 0.53, 1.91,
    ]
    # fmt: on
    calculadas = [
        round((indices[f"{a}-12"] / indices[f"{a - 1}-12"] - 1) * 100, 2) for a in range(2000, 2026)
    ]
    assert calculadas == publicadas


def test_the_two_official_series_are_the_same_on_another_scale(indices):
    historica = ipc_client.leer_historica(HISTORICA)
    comunes = ipc_client.meses_entre("2005-01", "2026-06")
    factores = {round(indices[m] / historica[m], 12) for m in comunes}

    assert len(comunes) == 258
    assert len(factores) == 1
    # It is the change of base itself: July 2025 to June 2026 average 100.
    base = ipc_client.meses_entre("2025-07", "2026-06")
    assert sum(indices[m] for m in base) / 12 == pytest.approx(100, abs=1e-9)


def test_historic_series_that_disagrees_is_an_error():
    historica = ipc_client.leer_historica(HISTORICA)
    empalmada = {m: v * 0.87 for m, v in historica.items() if m >= "2005-01"}
    empalmada["2015-03"] *= 1.001

    with pytest.raises(ValueError, match="no coincide con la empalmada"):
        ipc_client.extender(historica, empalmada)
    with pytest.raises(ValueError, match="no coincide con la empalmada"):
        ipc_client.extender({}, empalmada)
    with pytest.raises(ValueError, match="columnas esperadas"):
        ipc_client.leer_historica({"headers": ["MESES", "Enero"], "rows": []})


# --- The calculation ---

# Invented: prices double from January to July of 2026, 10 points at a time at first.
SIMPLE = dict(
    zip(
        ipc_client.meses_entre("2025-01", "2026-07"),
        [*[100.0] * 12, 110, 120, 130, 140, 150, 160, 200],
        strict=True,
    )
)


def test_amounts_go_to_the_prices_of_the_last_period():
    r = _reales(SIMPLE, {"2026-07": 300, "2025": 100})

    assert r["precios_de"] == "2026-07"
    assert r["indice_base"] == 200
    assert [(f["periodo"], f["factor"], f["monto_real"]) for f in r["filas"]] == [
        ("2025", 2, 200),
        ("2026-07", 1, 300),
    ]
    assert r["cambio"] == {
        "desde": "2025",
        "hasta": "2026-07",
        "nominal_pct": 200,
        "precios_pct": 100,
        "real_pct": 50,
    }


def test_a_quarter_is_the_average_of_its_months():
    r = _reales(SIMPLE, {"2026-t1": 120, "2026-T2": 150}, "2025-12")

    assert [(f["periodo"], f["indice"], f["monto_real"]) for f in r["filas"]] == [
        ("2026-T1", 120, 100),
        ("2026-T2", 150, 100),
    ]
    assert r["cambio"]["real_pct"] == 0


def test_the_real_change_does_not_depend_on_the_base(indices):
    montos = {"2005": 150, "2015": 354, "2025": 470}
    cambios = [_reales(indices, montos, b)["cambio"] for b in ("", "2005", "2015-06", "ultimo")]

    assert all(c == cambios[0] for c in cambios)


def test_latest_month_as_the_base(indices):
    assert _reales(indices, {"2015": 354}, "ultimo")["precios_de"] == "2026-11"


def test_one_amount_has_no_change_and_a_deficit_no_percentage():
    assert _reales(SIMPLE, {"2025": 1}, "2026-07")["cambio"] is None
    r = _reales(SIMPLE, {"2025": -10, "2026-07": 5})
    assert r["filas"][0]["monto_real"] == -20
    assert (r["cambio"]["nominal_pct"], r["cambio"]["real_pct"]) == (None, None)
    assert r["cambio"]["precios_pct"] == 100


@pytest.mark.parametrize(
    ("montos", "precios_de", "mensaje"),
    [
        ({}, "", "al menos un periodo"),
        ({"2025": float("nan")}, "", "debe ser un número"),
        ({"2025-T1": 1, "2025-t1": 2}, "", "está dos veces"),
        ({"2025-13": 1}, "", "no es un periodo"),
        ({"marzo 2025": 1}, "", "usa AAAA, AAAA-MM o AAAA-T1"),
        ({"1999-12": 1}, "", "estaban en sucres"),
        ({"2025": 1}, "1995", "1995 es anterior a la dolarización"),
        ({"2026": 1}, "", "IPC completo de 2026: su último mes es 2026-07"),
        ({"2025": 1}, "2026-12", "IPC completo de 2026-12"),
        ({"2004": 1}, "2025", "empieza en 2025-01"),
    ],
)
def test_what_cannot_be_converted_is_refused(montos, precios_de, mensaje):
    with pytest.raises(ValueError, match=mensaje):
        _reales(SIMPLE, montos, precios_de)


# --- The tool ---


async def test_tool_across_the_change_of_base(ask):
    text, data = await ask(montos={"2015": 354, "2026-11": 482})

    # By hand: INEC's total of 2015 averages 89.7323 and that of November 2026 is 101.6356.
    assert data["filas"][0]["indice"] == pytest.approx(89.7323, abs=1e-4)
    assert data["filas"][0]["monto_real"] == pytest.approx(354 * 101.63559 / 89.7323, abs=0.001)
    assert "- 2015: 354,00 nominal = 400,96 real (IPC 89,73, factor 1,1327)" in text
    assert "Cambio nominal: 36,16 %" in text
    assert "Cambio real, sin la inflación: 20,21 %" in text
    assert "IPC de 2026-11 (101,64) / IPC del periodo" in data["formula"]
    assert "base julio 2025 - junio 2026 = 100, serie empalmada" in data["cita"]
    assert "duran distinto" in text
    assert len(data["archivos_fuente"]) == 2
    assert ask.leidas == []


async def test_tool_reads_the_historic_file_only_before_2005(ask):
    text, data = await ask(montos={"2000": 100, "2004": 100}, precios_de="ultimo")

    assert ask.leidas == [ipc_client._HISTORICA_URL] == data["archivos_fuente"][2:]
    assert data["cambio"]["precios_pct"] == pytest.approx(71.7, abs=0.1)
    assert "En 2000 los precios casi se duplicaron" in text


async def test_tool_without_the_splice_does_not_mention_it(ask):
    text, data = await ask(montos={"2026-07": 1234567.891, "2026-T3": 10})

    assert "empalmada" not in text
    assert "1.234.567,89 nominal" in text
    assert data["cita"].endswith("= 100.")


async def test_tool_explains_why_it_cannot(ask):
    with pytest.raises(ToolError, match="^1998 es anterior a la dolarización"):
        await ask(montos={"1998": 1})
    with pytest.raises(ToolError, match="^El IPC de este lugar empieza en 2025-07"):
        await ask(montos={"2003": 1}, ciudad="quito")


async def test_a_gap_in_the_series_is_an_error(ask, monkeypatch):
    con_hueco = [None if i == 30 else v for i, v in enumerate(LARGA["empalmada"]["total"])]
    monkeypatch.setitem(LARGA["empalmada"], "total", con_hueco)

    with pytest.raises(ToolError, match="le faltan meses"):
        await ask(montos={"2015": 1, "2016": 1})


async def test_personal_index_still_starts_in_july_2025(ask):
    _, data = await ask("ipc_ponderaciones")
    assert data["periodo"] == "2026-11"
    with pytest.raises(ToolError, match="entre 2025-07 y 2026-11"):
        await ask("ipc_indice_personal", periodo="2025-06")


async def test_check_answer_confirms_a_real_value_and_corrects_an_altered_one(ask):
    _, data = await ask(montos={"2015": 354, "2026-11": 482})

    def verificar(valor, serie, periodo="", unidad="USD"):
        cita = Cita.de(valor, serie=serie, periodo=periodo, unidad=unidad)
        return comparar(cita, leer_resultado(data))

    assert verificar("400,96", "monto real", "2015").coincide_con
    assert verificar("20,21", "cambio real", unidad="%").coincide_con
    alterado = verificar("410,96", "monto real", "2015")
    assert not alterado.coincide_con
    assert "400,959" in alterado.problemas[0]["correccion"]


def test_guide_offers_real_values():
    for pregunta in ("salario real ajustado por inflación", "recaudación en dólares constantes"):
        assert "ipc_valores_reales" in str(sugerir(pregunta)), pregunta
