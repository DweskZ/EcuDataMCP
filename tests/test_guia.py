import ast

import pytest
from mcp.server.mcpserver.exceptions import ToolError

import main
from helpers.guia import _GUIA, sugerir


async def test_every_call_in_the_guide_is_one_the_server_accepts():
    tools = {t.name: t.input_schema["properties"] for t in await main.mcp.list_tools()}
    for _topic, _keys, call, _note in _GUIA:
        node = ast.parse(call, mode="eval").body
        params = tools[node.func.id]
        for kw in node.keywords:
            value = ast.literal_eval(kw.value)
            assert kw.arg in params, call
            assert value is ... or value in params[kw.arg].get("enum", [value]), call


@pytest.mark.parametrize(
    ("question", "tool"),
    [
        ("¿Cuáles fueron los cinco proveedores con mayor monto adjudicado por el IESS?", "get_resumen_compras"),
        ("tasa de desempleo nacional", "search_inec_publicaciones"),
        ("población del cantón Cuenca según el censo 2022", "lookup_ubicacion"),
        ("remesas por país de origen", "search_archivos"),
        ("afiliados activos del IESS", "get_sut_indicador_schema"),
        ("costo de renovar la licencia de conducir", "search_tramites"),
        ("nivel de actividad del volcán Sangay", "search_informes_igepn"),
        ("utilidad neta de una compañía en 2025", "get_financials"),
        ("precio de la gasolina extra", "get_precios_combustibles"),
        ("total nacional de compras públicas adjudicado en 2025", "read_pdf"),
        ("monto máximo de ínfima cuantía", "read_pdf"),
        ("producción de gasolina por refinería Esmeraldas", "list_archivo_secciones"),
        ("cuántas personas murieron en siniestros de tránsito", "search_siniestros_ant"),
    ],
)  # fmt: skip
def test_a_question_reaches_the_tool_that_holds_the_figure(question, tool):
    assert tool in [s["llamada"].split("(")[0] for s in sugerir(question)]


def test_the_first_suggestion_for_the_open_benchmark_questions():
    assert 'fuente="usgs"' in sugerir("sismo de mayor magnitud en Ecuador en 2026")[0]["llamada"]
    assert "10.000" in sugerir("monto máximo de ínfima cuantía")[0]["nota"]
    assert "7.318,7" in sugerir("total nacional de compras públicas adjudicado en 2025")[0]["nota"]
    assert "petroecuador" in sugerir("inventario combustibles terminales despachos")[0]["llamada"]
    assert "afiliados_activos_cantonal" in sugerir("afiliados activos IESS cantón")[0]["nota"]


def test_deposits_and_loans_by_canton_reach_banks_and_cooperatives():
    calls = [s["llamada"] for s in sugerir("depósitos y créditos por cantón")]
    assert 'get_archivo_seccion(fuente="superbancos", seccion="cartera_depositos")' in calls
    assert 'get_archivo_seccion(fuente="seps", seccion="sfps_datos_captaciones_mensuales")' in calls


def test_no_match_suggests_nothing():
    assert sugerir("xyz") == []


async def test_a_misspelled_parameter_is_an_error():
    # The SDK drops unknown arguments, so this returned every earthquake.
    with pytest.raises(ToolError, match="¿Quisiste decir magnitud_minima"):
        await main.mcp.call_tool("search_sismos", {"magnitud_min": 5})


def test_suggestions_for_contracts_sales_and_establishments():
    assert 'indicador="contratos"' in sugerir("contratos laborales por cantón")[0]["llamada"]
    assert 'indicador="notarial"' in sugerir("compraventa de inmuebles por cantón")[0]["llamada"]
    assert 'idno="512"' in sugerir("directorio de establecimientos 2012")[0]["nota"]
