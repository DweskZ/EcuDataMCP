"""check_answer: a cited figure is confirmed only when it is the published one.

The payloads in tests/fixtures/check_answer are what the hosted server answered
on 2026-12-31 (BCE, INEC, World Bank, WHO, IMF), cut to a few series and periods.
"""

import asyncio
import json
from pathlib import Path
from typing import Any

import pytest
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

import main
from helpers.tool_meta import READ_ONLY
from helpers.verificacion.cifras import escala, escribir, leer_celda, leer_cita
from helpers.verificacion.comparar import Cita, Veredicto, comparar
from helpers.verificacion.observaciones import leer_resultado
from helpers.verificacion.periodos import Periodo, con_frecuencia, leer
from scripts import smoke_e2e as smoke
from tools import check_answer as modulo
from tools.check_answer import register_check_answer_tool

FIXTURES = Path(__file__).parent / "fixtures" / "check_answer"


def _datos(nombre: str) -> dict[str, Any]:
    return json.loads((FIXTURES / f"{nombre}.json").read_text(encoding="utf-8"))


def _verificar(datos: str | dict[str, Any], valor: Any, **cita: str) -> Veredicto:
    payload = _datos(datos) if isinstance(datos, str) else datos
    return comparar(Cita.de(valor, **cita), leer_resultado(payload))


def _tipos(v: Veredicto) -> list[str]:
    return [p["tipo"] for p in v.problemas]


# -- Periods and numbers ---------------------------------------------------------


@pytest.mark.parametrize(
    ("texto", "esperado"),
    [
        (2025, "2025"),
        ("2025 (p)", "2025"),
        ("2026-11", "2026-11"),
        ("2026-M04", "2026-04"),
        ("noviembre 2026", "2026-11"),
        ("Noviembre de 2026", "2026-11"),
        ("dic-07", "2007-12"),
        ("2026-I", "2026-T1"),
        ("2026-Q3", "2026-T3"),
        ("III trimestre de 2026", "2026-T3"),
        ("3er trimestre 2026", "2026-T3"),
        ("2026-S2", "2026-S2"),
        ("2026-11-30", "2026-11-30"),
        ("30/11/2026", "2026-11-30"),
        ("30 de noviembre de 2026", "2026-11-30"),
    ],
)
def test_period_spellings(texto, esperado):
    assert str(leer(texto)) == esperado


@pytest.mark.parametrize("texto", ["PIB", "202611", "2026-13", 41.3, None, "canton 22", 15])
def test_not_a_period(texto):
    assert leer(texto) is None


def test_a_date_stands_for_the_period_its_frequency_says():
    abril = leer("2026-04-01")
    assert con_frecuencia(abril, "T") == Periodo(2026, "T", 2)
    assert con_frecuencia(leer("2026-11-27"), "Mensual") == Periodo(2026, "M", 11)
    assert con_frecuencia(abril, "D") == abril
    assert con_frecuencia(abril, "Semanal") == abril


@pytest.mark.parametrize(
    ("escrito", "lecturas"),
    [
        ("41,3", [41.3]),
        ("41.3", [41.3]),
        ("1.234,5", [1234.5]),
        ("1,234.5", [1234.5]),
        ("18.289.896", [18289896]),
        ("37.152", [37152, 37.152]),
        ("1,234", [1.234, 1234]),
        ("0,300", [0.3]),
        ("(1,2)", [-1.2]),
        ("\N{MINUS SIGN}1,1", [-1.1]),
        ("-$ 1.234,5", [-1234.5]),
        ("USD 482", [482]),
        ("41,3%", [41.3]),
    ],
)
def test_written_numbers(escrito, lecturas):
    assert [n.valor for n in leer_cita(escrito)[0]] == lecturas


def test_a_scale_word_next_to_the_number_goes_to_the_unit():
    numeros, unidad = leer_cita("37.152 millones", "USD")
    assert numeros[0].valor == 37152
    assert escala(unidad) == 1e6


@pytest.mark.parametrize(
    ("unidad", "factor"),
    [
        ("Miles de USD", 1e3),
        ("mil millones de dólares", 1e9),
        ("miles de millones", 1e9),
        ("billones", 1e12),
        ("Millions", 1e6),
        ("por cada mil habitantes", 1),
        ("USD", 1),
        (None, 1),
    ],
)
def test_scale_words(unidad, factor):
    assert escala(unidad) == factor


def test_source_cells():
    assert leer_celda("3509096.599478") == 3509096.599478
    assert leer_celda("7.760,2") == 7760.2
    assert leer_celda("41,3%") == 41.3
    assert leer_celda("0") == 0
    for no_numero in ("dic-07", "Total", "", None, True, float("nan"), 10**400, "1-2"):
        assert leer_celda(no_numero) is None


def test_numbers_are_written_as_in_ecuador():
    assert [escribir(x) for x in (37151991.8, 482, 2.26126, 0.0342, -1.1)] == [
        "37.151.991,8",
        "482",
        "2,26126",
        "0,0342",
        "-1,1",
    ]


# -- Published figures that are right -----------------------------------------------


@pytest.mark.parametrize(
    ("datos", "valor", "cita"),
    [
        ("bce_pib_trimestral", "2,3", {"unidad": "%", "periodo": "2026-T3", "serie": "PIB"}),
        ("bce_pib_trimestral", "-1,1", {"unidad": "%", "periodo": "2026-II", "serie": "PIB"}),
        ("bce_inflacion", "2,00", {"unidad": "%", "periodo": "2026-11", "serie": "Anual"}),
        ("bce_pib_interanual", "2,1", {"unidad": "%", "periodo": "2026-T2"}),
        (
            "iem_exportaciones",
            "37.152",
            {"unidad": "millones de USD", "periodo": "2025", "serie": "total exportaciones"},
        ),
        (
            "iem_exportaciones",
            "8,4",
            {"unidad": "mil millones de dólares", "periodo": "2025", "serie": "camarón"},
        ),
        ("wdi_poblacion", "18,3 millones", {"periodo": "2025"}),
        ("wdi_poblacion", 18289896, {"unidad": "personas", "periodo": "2025"}),
        ("who_esperanza", "77,6", {"periodo": "2023", "serie": "SEX_BTSX"}),
        ("imf_ipc", "100,79", {"periodo": "2026-07"}),
        ("salario_basico", "482", {"unidad": "USD", "periodo": "2026"}),
        ("inec_tabulado_empleo", "6,02 millones", {"periodo": "dic-07", "serie": "Empleo|Total"}),
        ("inec_tabulado_empleo", "3.971.040", {"periodo": "2007-12", "serie": "Empleo|Urbana"}),
        ("cuenca_censo", "596.101", {"unidad": "habitantes", "serie": "poblacion"}),
    ],
)
def test_right_figures_are_confirmed(datos, valor, cita):
    v = _verificar(datos, valor, **cita)
    assert v.coincide_con
    assert not v.problemas
    assert not v.motivo


def test_a_fraction_cited_as_a_percentage_is_right_and_says_so():
    v = _verificar("pip_pobreza", "3,42", unidad="%", periodo="2025", serie="pobreza")
    assert v.coincide_con
    assert "fracción" in v.avisos[0]


def test_newer_data_is_a_notice_not_a_problem():
    v = _verificar("wdi_poblacion", "18.135.478", periodo="2024")
    assert v.coincide_con
    assert "2025" in v.avisos[0]


def test_a_number_read_the_english_way_says_so():
    v = _verificar("wdi_poblacion", "18,289,896", periodo="2025")
    assert v.coincide_con
    assert not v.avisos
    v = _verificar("cuenca_censo", "596,101", serie="poblacion")
    assert v.coincide_con
    assert "596.101" in v.avisos[0]


@pytest.mark.parametrize(
    "nombre", sorted(p.stem for p in FIXTURES.glob("*.json") if p.stem != "inec_boletin_empleo")
)
def test_every_published_figure_is_confirmed_and_no_altered_one_is(nombre):
    resultado = leer_resultado(_datos(nombre))
    comunes = set.intersection(*(set(o.etiquetas) for o in resultado.observaciones))
    for o in resultado.observaciones:
        serie = "|".join(e for e in o.etiquetas if e not in comunes)

        def verificar(valor: float, o=o, serie=serie) -> Veredicto:
            cita = Cita.de(escribir(valor), o.unidad, str(o.periodo or ""), serie)
            return comparar(cita, resultado)

        assert verificar(o.valor).coincide_con, (serie, o)
        for alterado in (o.valor * 1.07 + 0.013, o.valor * 0.9 - 0.02, -o.valor - 1):
            assert not verificar(alterado).coincide_con, (serie, o, alterado)


# -- Wrong ones, each with where the number comes from ---------------------------------


def test_the_value_of_another_period():
    v = _verificar("bce_inflacion", "1,39", unidad="%", periodo="2026-11", serie="Anual")
    assert _tipos(v) == ["valor"]
    assert "2026-10" in v.problemas[0]["correccion"]


def test_the_value_of_another_series():
    v = _verificar("bce_inflacion", "2,15", unidad="%", periodo="2026-11", serie="Anual")
    assert _tipos(v) == ["valor"]
    assert "Acumulada" in v.problemas[0]["correccion"]


def test_a_misread_value_gives_the_published_one():
    v = _verificar("salario_basico", "492", unidad="USD", periodo="2026")
    assert _tipos(v) == ["valor"]
    assert "482" in v.problemas[0]["correccion"]


@pytest.mark.parametrize("unidad", ["miles de USD", "USD"])
def test_a_missed_scale(unidad):
    valor = "37.152" if "miles" in unidad else "37.151.992"
    v = _verificar(
        "iem_exportaciones", valor, unidad=unidad, periodo="2025", serie="total exportaciones"
    )
    assert _tipos(v) == ["escala"]
    assert not v.coincide_con


def test_dropping_the_unit_is_a_notice():
    v = _verificar("iem_exportaciones", "37.151.992", periodo="2025", serie="total exportaciones")
    assert v.coincide_con
    assert "Miles de USD" in v.avisos[0]


def test_a_percentage_cited_in_dollars():
    v = _verificar("bce_inflacion", "2", unidad="dólares", periodo="2026-11", serie="Anual")
    assert _tipos(v) == ["unidad"]


def test_a_period_or_series_the_result_lacks():
    v = _verificar("bce_pib_trimestral", "2,3", periodo="2026-T4", serie="PIB")
    assert _tipos(v) == ["periodo"]
    assert "2026-T3" in v.problemas[0]["correccion"]
    v = _verificar("bce_pib_trimestral", "2,3", periodo="2026-T3", serie="petróleo")
    assert _tipos(v) == ["serie"]


def test_saying_a_published_figure_is_not_published():
    v = _verificar("bce_inflacion", None, periodo="2026-11", serie="Anual")
    assert _tipos(v) == ["si_publicada"]
    v = _verificar("bce_inflacion", None, periodo="2026-12", serie="Anual")
    assert v.coincide_con
    assert not v.problemas


# -- Never confirmed when it cannot be tied to one number --------------------------------


def test_several_series_and_no_name():
    v = _verificar("bce_pib_trimestral", "2,3", periodo="2026-T3")
    assert not v.coincide_con
    assert "serie" in v.motivo


def test_several_periods_and_none_cited():
    v = _verificar("wdi_poblacion", "18.289.896")
    assert not v.coincide_con
    assert "periodo" in v.motivo


def test_two_values_under_the_same_name():
    filas = [{"anio": 2025, "canton": "Loja", "total": t} for t in (10, 12)]
    v = _verificar({"filas": filas}, "12", periodo="2025", serie="Loja|total")
    assert not v.coincide_con
    assert "Filtra" in v.motivo


def test_a_truncated_result_is_not_proof_of_an_error():
    v = _verificar("inec_tabulado_empleo", "9", periodo="2026-11", serie="Empleo|Total")
    assert not v.problemas
    assert "recortado" in v.motivo


def test_a_result_without_figures():
    enlaces = {"archivos": [{"titulo": "Boletín", "url": "https://x.gob.ec/a.pdf"}]}
    v = _verificar(enlaces, "41,3")
    assert not v.coincide_con
    assert "read_pdf" in v.motivo


def test_a_source_without_periods_says_so():
    v = _verificar("cuenca_censo", "596.101", periodo="2022", serie="poblacion")
    assert v.coincide_con
    assert "2022" in v.avisos[0]


# -- Changes and years made of months ------------------------------------------------------


def test_a_change_is_computed_again():
    cita = {"periodo": "2025", "base": "2024", "serie": "total exportaciones"}
    assert _verificar("iem_exportaciones", "7,9", unidad="%", **cita).coincide_con
    assert _verificar("iem_exportaciones", "2.731", unidad="millones de USD", **cita).coincide_con
    v = _verificar("iem_exportaciones", "9,7", unidad="%", **cita)
    assert _tipos(v) == ["valor"]
    assert "7,9" in v.problemas[0]["correccion"]


def test_a_difference_of_percentages_is_in_points():
    cita = {"periodo": "2026-11", "base": "2026-10", "serie": "Anual"}
    v = _verificar("bce_inflacion", "0,61", unidad="puntos porcentuales", **cita)
    assert v.coincide_con
    assert not v.avisos
    v = _verificar("bce_inflacion", "0,61", unidad="%", **cita)
    assert "puntos porcentuales" in v.avisos[0]


def test_a_fall_cited_without_its_sign():
    v = _verificar("bce_pib_trimestral", "2,04", periodo="2026-T2", base="2026-T1", serie="PIB")
    assert v.coincide_con
    assert "caída" in v.avisos[0]


def _meses(n: int) -> dict[str, Any]:
    filas = [{"periodo": f"2025-{m:02d}", "valor": 100 + m} for m in range(1, n + 1)]
    return {"unidad": "Millones de USD", "serie": filas}


def test_a_year_from_its_twelve_months():
    v = _verificar(_meses(12), "1.278", unidad="millones de USD", periodo="2025")
    assert "suma" in v.coincide_con
    assert v.avisos
    assert (
        "promedio"
        in _verificar(_meses(12), "106,5", periodo="2025", unidad="millones").coincide_con
    )
    assert _tipos(_verificar(_meses(11), "1.166", periodo="2025", unidad="millones")) == ["periodo"]


# -- Shapes ----------------------------------------------------------------------------


def test_year_and_month_in_two_columns():
    tabla = {
        "headers": ["ANIO", "MES", "PROVINCIA", "VENTAS"],
        "rows": [
            ["2025", "1", "PICHINCHA", "1.500,5"],
            ["2025", "2", "PICHINCHA", "1.700,5"],
        ],
    }
    assert _verificar(tabla, "1.700,5", periodo="2025-02").coincide_con
    assert _tipos(_verificar(tabla, "1.500,5", periodo="2025-02")) == ["valor"]


def test_periods_across_the_columns():
    tabla = {"encabezados": ["Producto", "2024", "2025"], "filas": [["Banano", "10", "12"]]}
    assert _verificar(tabla, "12", periodo="2025", serie="banano").coincide_con


def test_a_count_next_to_a_total_does_not_take_its_unit():
    grupos = {
        "unidad": "USD",
        "anio": 2025,
        "grupos": [{"grupo": "GUAYAS", "suma": 76977665913.93, "companias": 56761, "pct": 2.1}],
    }
    assert _verificar(grupos, "56.761", unidad="compañías", serie="companias").coincide_con
    assert _verificar(grupos, "2,1", unidad="%", serie="pct").coincide_con
    v = _verificar(grupos, "77", unidad="mil millones de USD", serie="GUAYAS|suma")
    assert v.coincide_con


@pytest.mark.parametrize(
    ("valor", "serie", "publicada"), [("2,22", "personal", "2,215"), ("2,00", "oficial", "2,001")]
)
def test_a_rate_is_not_taken_for_the_index_beside_it(valor, serie, publicada):
    """ipc_indice_personal gives a dated index and, apart, the undated rate people cite."""
    cita = {"unidad": "%", "periodo": "2026-11"}
    v = _verificar("ipc_personal", valor, serie=f"inflación {serie}", **cita)
    assert v.coincide_con.startswith(f"inflacion {serie}")
    assert not v.problemas
    v = _verificar("ipc_personal", "3,10", serie=f"inflación {serie}", **cita)
    assert _tipos(v) == ["valor"]
    assert publicada in v.problemas[0]["correccion"]


def test_a_value_the_result_gives_without_a_period_is_not_corrected():
    v = _verificar("ipc_personal", "2,22", unidad="%", periodo="2026-11")
    assert not v.coincide_con
    assert not v.problemas
    assert "inflacion personal" in v.motivo


def test_words_that_every_series_shares_do_not_choose_one():
    datos = {
        "titulo": "Precio del petróleo y del oro",
        "petroleo_wti": {"2026-10": 60.5, "2026-11": 61.5},
        "cacao": {"2026-10": 7.5, "2026-11": 8.5},
    }
    v = _verificar(datos, "61,5", periodo="2026-11", serie="precio petróleo")
    assert "wti" in v.coincide_con
    v = _verificar(datos, "8,5", periodo="2026-11", serie="precio petróleo")
    assert _tipos(v) == ["valor"]


PIB_ANCHO = {
    "unidad_tabla": "Millones de USD",
    "formato": "tabla_larga",
    "encabezados": ["Período", "PIB", "Variación interanual (%)"],
    "filas": [["2024", "121728.1", "-2.0"], ["2025", "130500.4", "3.7"]],
}
PIB_SERIES = {
    "unidad": "Millones de USD",
    "series": [
        {"label": "PIB", "valores": {"2024": 121728.1, "2025": 130500.4}},
        {"label": "Variación interanual (porcentaje)", "valores": {"2024": -2.0, "2025": 3.7}},
    ],
}
INDICE_Y_TASA = {
    "periodicidad": "M",
    "datos": [
        {"fecha": "2026-10-01", "indice": 101.84, "variacion_anual_pct": 1.39},
        {"fecha": "2026-11-01", "indice": 102.0, "variacion_anual_pct": 2.0},
    ],
}


@pytest.mark.parametrize(
    ("datos", "valor", "cita"),
    [
        (PIB_ANCHO, "3,7", {"unidad": "%", "periodo": "2025", "serie": "PIB"}),
        (PIB_ANCHO, "3,9", {"unidad": "%", "periodo": "2025", "serie": "PIB"}),
        (PIB_ANCHO, "130.500", {"unidad": "millones de USD", "periodo": "2025", "serie": "va"}),
        (PIB_SERIES, "3,7", {"unidad": "%", "periodo": "2025", "serie": "PIB"}),
        (INDICE_Y_TASA, "2,0", {"unidad": "%", "periodo": "2026-11", "serie": "indice"}),
        ("iem_exportaciones", "7,9", {"unidad": "%", "periodo": "2025", "serie": "total exp"}),
        ("imf_ipc", "1,8", {"unidad": "%", "periodo": "2026-07"}),
        ("wdi_poblacion", "0,9", {"unidad": "%", "periodo": "2025"}),
    ],
)
def test_a_rate_and_a_level_are_never_corrected_into_each_other(datos, valor, cita):
    """Right or wrong, a rate cited under the name of a level is left unchecked."""
    nombres = {"va": "variación interanual", "total exp": "total exportaciones"}
    serie = nombres.get(cita.get("serie", ""), cita.get("serie", ""))
    v = _verificar(datos, valor, **{**cita, "serie": serie})
    assert not v.coincide_con
    assert not v.problemas
    assert "otra clase de cifra" in v.motivo


def test_a_misread_rate_is_still_corrected_beside_a_level():
    for datos in (PIB_ANCHO, PIB_SERIES):
        v = _verificar(datos, "7,3", unidad="%", periodo="2025", serie="variación interanual")
        assert _tipos(v) == ["valor"]
        assert "3,7" in v.problemas[0]["correccion"]


def test_a_correction_says_when_the_source_declares_no_unit():
    datos = {"filas": [{"anio": 2026, "desempleo": 2.8, "ocupados": 8700000}]}
    v = _verificar(datos, "2,9", unidad="%", periodo="2026", serie="desempleo")
    assert _tipos(v) == ["valor"]
    assert "no declara la unidad" in v.problemas[0]["correccion"]


# -- Text of a PDF ------------------------------------------------------------------------


def test_a_figure_next_to_its_words_in_a_pdf():
    cita = {"unidad": "%", "periodo": "2026-11"}
    v = _verificar("inec_boletin_empleo", "41,3", serie="empleo adecuado", **cita)
    assert "41,3%" in v.coincide_con
    assert "p. 5" in v.coincide_con
    assert _verificar("inec_boletin_empleo", "2,8", serie="desempleo", **cita).coincide_con


def test_a_wrong_figure_in_a_pdf_quotes_the_right_passage():
    v = _verificar("inec_boletin_empleo", "2,9", unidad="%", serie="desempleo")
    assert _tipos(v) == ["valor"]
    assert "2,8%" in v.problemas[0]["correccion"]


@pytest.mark.parametrize(
    ("valor", "serie"), [("41,3", "subempleo"), ("41,3", ""), ("77", "informalidad")]
)
def test_what_a_pdf_cannot_settle_is_not_confirmed(valor, serie):
    v = _verificar("inec_boletin_empleo", valor, unidad="%", serie=serie)
    assert not v.coincide_con
    assert not v.problemas
    assert v.motivo


# -- The tool ------------------------------------------------------------------------------


def _servidor(**respuestas: Any) -> tuple[MCPServer, list[tuple[str, dict[str, Any]]]]:
    """check_answer with source tools that answer the dict given, or raise it."""
    servidor, llamadas = MCPServer("test"), []
    register_check_answer_tool(servidor)

    def registrar(nombre: str, respuesta: Any) -> None:
        async def fuente(desde: str = "", hasta: str = "", id_grupo: int = 0) -> dict[str, Any]:
            llamadas.append((nombre, {"desde": desde, "hasta": hasta, "id_grupo": id_grupo}))
            if isinstance(respuesta, Exception):
                raise respuesta
            return respuesta

        servidor.add_tool(fuente, name=nombre, annotations=READ_ONLY)

    for nombre, respuesta in respuestas.items():
        registrar(nombre, respuesta)
    return servidor, llamadas


async def _llamar(servidor: MCPServer, *cifras: dict[str, Any]) -> dict[str, Any]:
    resultado = await servidor.call_tool("check_answer", {"cifras": list(cifras)})
    return resultado.structured_content


PIB = {"herramienta": "get_indicador_bce", "argumentos": {"id_grupo": 95}, "serie": "PIB"}


async def test_each_figure_gets_one_outcome():
    servidor, llamadas = _servidor(get_indicador_bce=_datos("bce_pib_trimestral"))
    salida = await _llamar(
        servidor,
        {**PIB, "valor": "2,3", "unidad": "%", "periodo": "2026-T3"},
        {**PIB, "valor": "2,8", "unidad": "%", "periodo": "2026-T3"},
        {**PIB, "valor": "2,3", "unidad": "%", "periodo": "ayer"},
    )
    assert [c["cifra"] for c in salida["confirmadas"]] == [0]
    assert salida["confirmadas"][0]["fuente"].startswith("Banco Central")
    assert [p["cifra"] for p in salida["problemas"]] == [1]
    assert [n["cifra"] for n in salida["no_verificadas"]] == [2]
    assert len(llamadas) == 1  # the same call runs once


async def test_the_text_says_what_is_not_confirmed():
    servidor, _ = _servidor(get_indicador_bce=ToolError("la fuente no respondió"))
    resultado = await servidor.call_tool("check_answer", {"cifras": [{**PIB, "valor": "2,3"}]})
    texto = resultado.content[0].text
    assert "0 confirmada(s)" in texto
    assert "la fuente no respondió" in texto


async def test_an_end_date_is_dropped_to_see_newer_data():
    servidor, llamadas = _servidor(get_indicador_bce=_datos("bce_pib_trimestral"))
    argumentos = {"id_grupo": 95, "hasta": "2026-06"}
    cifra = {**PIB, "argumentos": argumentos, "valor": "-1,1", "periodo": "2026-T2"}
    salida = await _llamar(servidor, cifra)
    assert [a["hasta"] for _, a in llamadas] == [""]
    assert "2026-T3" in salida["avisos"][0]["aviso"]


async def test_the_call_as_cited_runs_when_the_open_one_is_cut():
    recortado = {**_datos("bce_pib_trimestral"), "truncado": True}
    servidor, llamadas = _servidor(get_indicador_bce=recortado)
    argumentos = {"id_grupo": 95, "hasta": "2026-06"}
    await _llamar(servidor, {**PIB, "argumentos": argumentos, "valor": "1", "periodo": "2026-T2"})
    assert [a["hasta"] for _, a in llamadas] == ["", "2026-06"]


async def test_only_registered_read_only_tools_run():
    servidor, _ = _servidor()

    @servidor.tool()
    async def escribe() -> dict[str, Any]:
        raise AssertionError("must not run")

    salida = await _llamar(
        servidor,
        {"valor": "1", "herramienta": "get_indicador"},
        {"valor": "1", "herramienta": "escribe"},
        {"valor": "1", "herramienta": "check_answer"},
    )
    assert len(salida["no_verificadas"]) == 3
    assert not salida["confirmadas"]


async def test_a_slow_source_does_not_hold_the_answer(monkeypatch):
    monkeypatch.setattr(modulo, "_SEGUNDOS_POR_LLAMADA", 0.01)
    servidor, _ = _servidor()

    @servidor.tool(annotations=READ_ONLY)
    async def get_indicador_bce(id_grupo: int) -> dict[str, Any]:
        await asyncio.sleep(5)
        return {}

    salida = await _llamar(servidor, {**PIB, "valor": "2,3", "periodo": "2026-T3"})
    assert "no respondió" in salida["no_verificadas"][0]["motivo"]


async def test_an_old_copy_is_declared():
    datos = _datos("bce_pib_trimestral")
    datos["metadatos"]["respuesta_obsoleta"] = {"datos_de": "2026-12-01T00:00:00+00:00"}
    servidor, _ = _servidor(get_indicador_bce=datos)
    salida = await _llamar(servidor, {**PIB, "valor": "2,3", "periodo": "2026-T3"})
    assert "2026-12-01" in salida["avisos"][-1]["aviso"]


async def test_limits():
    servidor, llamadas = _servidor(get_indicador_bce=_datos("bce_pib_trimestral"))
    with pytest.raises(ToolError, match="1 a 20"):
        await _llamar(servidor)
    cifras = [
        {**PIB, "argumentos": {"id_grupo": i}, "valor": "2,3", "periodo": "2026-T3"}
        for i in range(12)
    ]
    salida = await _llamar(servidor, *cifras)
    assert len(llamadas) == modulo.MAX_LLAMADAS
    assert len(salida["no_verificadas"]) == 2


async def test_a_misspelled_field_is_an_error():
    servidor, _ = _servidor()
    with pytest.raises(ToolError, match="periodos"):
        await _llamar(servidor, {**PIB, "valor": "2,3", "periodos": "2026"})


async def test_it_is_registered_on_the_public_server():
    herramientas = {t.name: t for t in await main.mcp.list_tools()}
    assert herramientas["check_answer"].annotations.read_only_hint


@pytest.mark.parametrize(
    ("cadena", "herramienta", "datos"),
    [
        (smoke.chain_verificar_bce, "get_bce_indicador_diario", "bce_inflacion"),
        (smoke.chain_verificar_wdi, "get_serie_internacional", "wdi_poblacion"),
        (smoke.chain_verificar_inec, "read_zip_member", "inec_tabulado_empleo"),
    ],
)
async def test_the_live_smoke_chains_work_on_saved_answers(monkeypatch, cadena, herramienta, datos):
    servidor, _ = _servidor(**{herramienta: _datos(datos)})

    async def en_proceso(_client: Any, nombre: str, args: dict[str, Any]) -> smoke.ToolReply:
        r = await servidor.call_tool(nombre, args)
        contenido = json.dumps(r.structured_content)
        return smoke.ToolReply(contenido, bool(r.is_error), r.structured_content)

    monkeypatch.setattr(smoke, "call_tool_reply", en_proceso)
    await cadena(None)


# -- Regressions ------------------------------------------------------------------------

TASA_SIN_UNIDAD = {"filas": [{"anio": 2025, "desempleo": 3.7}, {"anio": 2026, "desempleo": 2.8}]}


def test_millimetres_are_not_millions():
    assert escala("mm") == 1
    assert escala("mm/día") == 1
    assert escala("MM") == escala("USD mm") == 1e6
    datos = {"filas": [{"anio": 2025, "precipitacion": 120}]}
    assert _verificar(datos, "120", unidad="mm", periodo="2025").coincide_con


def test_a_change_of_an_undeclared_rate_is_not_turned_into_a_percent_change():
    cita = {"periodo": "2026", "base": "2025"}
    v = _verificar(TASA_SIN_UNIDAD, "0,9", unidad="puntos porcentuales", **cita)
    assert v.coincide_con
    assert not v.problemas
    v = _verificar(TASA_SIN_UNIDAD, "0,9", unidad="%", **cita)
    assert not v.coincide_con
    assert not v.problemas
    v = _verificar(
        "bce_inflacion",
        "61",
        unidad="puntos básicos",
        serie="Anual",
        periodo="2026-11",
        base="2026-10",
    )
    assert v.coincide_con


def test_a_minus_sign_on_a_rise_is_not_confirmed():
    v = _verificar(TASA_SIN_UNIDAD, "-32,1", unidad="%", periodo="2025", base="2026")
    assert _tipos(v) == ["valor"]


def test_repeated_names_are_neither_confirmed_nor_corrected():
    filas = [
        {"anio": a, "canton": "Loja", "total": t} for a, t in ((2024, 5), (2025, 10), (2025, 12))
    ]
    for valor, extra in (("100", {"unidad": "%", "base": "2024"}), ("11", {})):
        v = _verificar({"filas": filas}, valor, periodo="2025", serie="Loja|total", **extra)
        assert v.motivo
        assert not v.coincide_con
        assert not v.problemas


@pytest.mark.parametrize(
    "marca",
    [
        {"truncado": True},
        {"truncado_500": True},
        {"metadatos": {"paginacion": {"hay_mas": True}}},
        {"bloques": [{"truncada": True}]},
    ],
)
def test_what_a_cut_result_lacks_is_not_an_error(marca):
    datos = {**TASA_SIN_UNIDAD, **marca}
    for cita in ({"periodo": "2026", "serie": "subempleo"}, {"periodo": "2020"}):
        v = _verificar(datos, "5", **cita)
        assert v.motivo
        assert not v.problemas


def _pdf(texto: str, **extra: Any) -> dict[str, Any]:
    return {"pages": [{"page": 1, "text": texto}], **extra}


@pytest.mark.parametrize(
    ("texto", "valor", "unidad"),
    [
        ("La inversión fue de USD 41,3 millones.", "41,3", "%"),
        ("La inversión fue de USD 41,3 millones.", "41,3", "USD"),
        ("La inversión creció 2,8% en 2025.", "2,8", "dólares"),
        ("La inversión tuvo una caída de 1,2% anual.", "-1,2", "%"),
    ],
)
def test_a_pdf_figure_with_another_unit_or_sign_is_left_unchecked(texto, valor, unidad):
    v = _verificar(_pdf(texto), valor, unidad=unidad, serie="inversión")
    assert v.motivo
    assert not v.coincide_con
    assert not v.problemas


def test_a_partial_pdf_does_not_correct():
    datos = _pdf("El desempleo fue de 2,8% en noviembre.", pages_capped=True)
    assert not _verificar(datos, "3,1", unidad="%", serie="desempleo").problemas


def test_a_pdf_search_is_read_from_its_excerpts_not_its_counts():
    datos = {
        "total_pages": 13,
        "pages_searched": 13,
        "pages_without_text": 0,
        "hits": [{"page": 5, "matches": 1, "excerpt": "El desempleo fue de 2,8% en 2026."}],
    }
    assert not _verificar(datos, "13", serie="pages searched").coincide_con
    assert "p. 5" in _verificar(datos, "2,8", unidad="%", serie="desempleo").coincide_con


def test_a_long_period_is_rejected_quickly():
    assert leer("2026 1" + " -" * 100_000 + "x") is None


@pytest.mark.parametrize(
    ("herramienta", "argumentos", "abre"),
    [
        ("get_bce_indicador_diario", {"hasta": "2020-01-31"}, False),
        ("get_serie_internacional", {"fuente": "imf", "hasta": "2020"}, False),
        ("get_serie_internacional", {"desde": "2019", "hasta": "2020"}, True),
        ("get_indicador_bce", {"hasta": "2020-01"}, True),
    ],
)
def test_the_end_date_is_kept_when_dropping_it_moves_the_window(herramienta, argumentos, abre):
    assert (modulo._sin_hasta(herramienta, argumentos) is not None) is abre


@pytest.mark.parametrize("escrito", ["41-42", "2,3 a 2,5", "entre 2 y 3"])
def test_a_range_is_not_checked_by_its_first_number(escrito):
    with pytest.raises(ValueError, match="No se lee"):
        Cita.de(escrito)
