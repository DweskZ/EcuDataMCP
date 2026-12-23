"""Dispatch and text rendering of the tools that merged several old ones
behind a `fuente`/`tipo` selector: list_catalogo, get_aviso_aeronautico,
get_serie_internacional, plus search_archivos' `formato` filter."""

import pytest
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

import tools.list_catalogo as list_catalogo_module
import tools.search_archivos as sa
from helpers.sources import aviacion_client, irena_client, sut_powerbi_client, wdi_client, xm_client
from tools.aviso_aeronautico import register_aviso_aeronautico_tool
from tools.get_sut_indicador_schema import register_get_sut_indicador_schema_tool
from tools.list_catalogo import register_list_catalogo_tool
from tools.query_sut_indicador import register_query_sut_indicador_tool
from tools.serie_internacional import register_serie_internacional_tools


def _tool(register, name):
    mcp = MCPServer("test")
    register(mcp)
    return mcp._tool_manager.get_tool(name).fn


def _text(result):
    return result.content[0].text


# -- list_catalogo -----------------------------------------------------------


def test_every_catalog_has_a_text_builder():
    assert set(list_catalogo_module._SOURCES) == set(list_catalogo_module._TEXT)


async def test_list_catalogo_routes_to_the_source_and_tags_fuente(monkeypatch):
    async def fake_contraloria():
        return {"total": 1, "informes": [{"id": "7", "label": "2026 T1", "url": "https://c/7"}]}

    monkeypatch.setitem(list_catalogo_module._SOURCES, "contraloria", fake_contraloria)
    tool = _tool(register_list_catalogo_tool, "list_catalogo")

    result = await tool(fuente="contraloria")

    assert result.structured_content["fuente"] == "contraloria"
    assert "id=7: 2026 T1" in _text(result)


async def test_list_catalogo_wraps_source_errors(monkeypatch):
    async def broken():
        raise RuntimeError("portal caído")

    monkeypatch.setitem(list_catalogo_module._SOURCES, "arconel", broken)
    tool = _tool(register_list_catalogo_tool, "list_catalogo")

    with pytest.raises(ToolError, match="catálogo de arconel: portal caído"):
        await tool(fuente="arconel")


async def test_list_catalogo_judicatura_lists_ten_dashboards_on_their_own_cluster():
    tool = _tool(register_list_catalogo_tool, "list_catalogo")

    result = await tool(fuente="judicatura")

    rows = result.structured_content["indicadores"]
    assert result.structured_content["total"] == 10
    assert {"audiencias", "supa"} <= {r["indicador"] for r in rows}
    assert "fuente='judicatura'" in _text(result)


async def test_list_catalogo_iess_lists_documents_and_monthly_dashboards(monkeypatch):
    async def fake_boletines():
        return {"total": 1, "boletines": [{"anios": [2024]}], "url_fuente": "https://b"}

    async def fake_actuariales():
        return {"total": 1, "anios_disponibles": [2024], "url_fuente": "https://e"}

    async def fake_auditoria():
        return {"total_documentos": 0, "anios": [], "url_fuente": "https://a"}

    client = list_catalogo_module.iess_client
    monkeypatch.setattr(client, "list_boletines", fake_boletines)
    monkeypatch.setattr(client, "list_estudios_actuariales", fake_actuariales)
    monkeypatch.setattr(client, "list_auditoria_anios", fake_auditoria)
    tool = _tool(register_list_catalogo_tool, "list_catalogo")

    result = await tool(fuente="iess")

    assert len(result.structured_content["colecciones"]) == 3
    assert len(result.structured_content["visores"]) == 2
    assert "afiliados_activos_cantonal" in _text(result)
    assert "fuente='iess'" in _text(result)


async def test_sut_tools_pass_fuente_through_and_default_to_sut(monkeypatch):
    seen = []

    async def fake_schema(indicador, fuente="sut"):
        seen.append(("schema", indicador, fuente))
        return {"indicador": indicador, "fuente": fuente, "nombre": "N", "campos": ["a.b"]}

    async def fake_query(indicador, campos, filtros=None, limite=0, fuente="sut"):
        seen.append(("query", indicador, fuente))
        return {
            "indicador": indicador,
            "fuente": fuente,
            "nombre": "N",
            "campos": campos,
            "filas": [{"a.b": 1}],
        }

    monkeypatch.setattr(sut_powerbi_client, "get_indicador_schema", fake_schema)
    monkeypatch.setattr(sut_powerbi_client, "query_indicador", fake_query)
    schema_tool = _tool(register_get_sut_indicador_schema_tool, "get_sut_indicador_schema")
    query_tool = _tool(register_query_sut_indicador_tool, "query_sut_indicador")

    await schema_tool(indicador="contratos")
    schema = await schema_tool(indicador="audiencias", fuente="judicatura")
    query = await query_tool(indicador="audiencias", campos=["a.b"], fuente="judicatura")

    assert seen == [
        ("schema", "contratos", "sut"),
        ("schema", "audiencias", "judicatura"),
        ("query", "audiencias", "judicatura"),
    ]
    assert "Indicador judicatura" in _text(schema)
    assert "a.b=1" in _text(query)


async def test_sut_tool_unknown_fuente_becomes_tool_error():
    tool = _tool(register_get_sut_indicador_schema_tool, "get_sut_indicador_schema")

    with pytest.raises(ToolError, match="no reconocido en la fuente 'judicatura'"):
        await tool(indicador="contratos", fuente="judicatura")


# -- get_aviso_aeronautico ---------------------------------------------------


async def test_aviso_requires_designador_except_for_sigmet(monkeypatch):
    async def fake_sigmet():
        return {"total": 0, "sigmets": [], "url_fuente": "https://ais"}

    monkeypatch.setattr(aviacion_client, "get_sigmet", fake_sigmet)
    tool = _tool(register_aviso_aeronautico_tool, "get_aviso_aeronautico")

    with pytest.raises(ToolError, match="obligatorio para metar"):
        await tool(tipo="metar")
    result = await tool(tipo="sigmet")
    assert "Sin SIGMET activos." in _text(result)
    assert result.structured_content["tipo"] == "sigmet"


async def test_aviso_metar_uppercases_designador(monkeypatch):
    seen = []

    async def fake_metar(icao):
        seen.append(icao)
        return {"designador": icao, "total": 0, "reportes": []}

    monkeypatch.setattr(aviacion_client, "get_metar", fake_metar)
    tool = _tool(register_aviso_aeronautico_tool, "get_aviso_aeronautico")

    await tool(tipo="metar", designador=" seqm ")

    assert seen == ["SEQM"]


# -- get_serie_internacional -------------------------------------------------


async def test_serie_wdi_without_indicador_searches_the_catalog(monkeypatch):
    async def fake_search(query, limit):
        return {
            "total": 1,
            "total_catalogo": 9,
            "indicadores": [{"indicador": "A.B", "nombre": query}],
        }

    monkeypatch.setattr(wdi_client, "search_indicadores", fake_search)
    tool = _tool(register_serie_internacional_tools, "get_serie_internacional")

    result = await tool(fuente="wdi", query="electricity")

    assert result.structured_content["fuente"] == "wdi"
    assert "- A.B: electricity" in _text(result)


async def test_serie_passes_years_to_wdi_and_irena(monkeypatch):
    calls = {}

    async def fake_wdi(indicador, pais, desde, hasta):
        calls["wdi"] = (desde, hasta)
        return {
            "indicador": indicador,
            "nombre": "X",
            "pais": pais,
            "total_registros": 0,
            "anios_sin_dato": 0,
            "serie": [],
        }

    async def fake_irena(**kwargs):
        calls["irena"] = (kwargs["desde"], kwargs["hasta"])
        return {"pais": "Ecuador", "total_registros": 0, "registros": [], "tabla": "t"}

    monkeypatch.setattr(wdi_client, "get_indicador", fake_wdi)
    monkeypatch.setattr(irena_client, "get_electricidad", fake_irena)
    tool = _tool(register_serie_internacional_tools, "get_serie_internacional")

    await tool(fuente="wdi", indicador="A.B", desde="2015")
    await tool(fuente="irena", desde="2010", hasta="2020")

    assert calls == {"wdi": (2015, None), "irena": (2010, 2020)}


async def test_serie_xm_requires_both_dates_and_renders_zero_days(monkeypatch):
    async def fake_xm(desde, hasta, sentido, agregacion):
        return {
            "sentido": "Colombia → Ecuador",
            "desde": desde,
            "hasta": hasta,
            "total_gwh": 0.0,
            "total_por_periodo": {desde: 0.0},
            "registros": [],
        }

    monkeypatch.setattr(xm_client, "get_intercambio", fake_xm)
    tool = _tool(register_serie_internacional_tools, "get_serie_internacional")

    with pytest.raises(ToolError, match="xm requiere"):
        await tool(fuente="xm", desde="2024-10-01")
    result = await tool(fuente="xm", desde="2024-10-01", hasta="2024-10-01")
    assert "- 2024-10-01: 0.0 GWh" in _text(result)


async def test_serie_rejects_non_year_for_wdi():
    tool = _tool(register_serie_internacional_tools, "get_serie_internacional")

    with pytest.raises(ToolError, match="debe ser un año"):
        await tool(fuente="wdi", indicador="A.B", desde="ayer")


async def test_serie_wdi_passes_a_named_base_and_labels_it(monkeypatch):
    seen = {}

    async def fake_wdi(indicador, pais, desde, hasta, base):
        seen["base"] = base
        return {
            "indicador": indicador,
            "nombre": "Control of Corruption",
            "pais": "Ecuador",
            "base": 3,
            "total_registros": 1,
            "anios_sin_dato": 0,
            "serie": [{"anio": 2024, "valor": -0.77}],
        }

    monkeypatch.setattr(wdi_client, "get_indicador", fake_wdi)
    tool = _tool(register_serie_internacional_tools, "get_serie_internacional")

    result = await tool(fuente="wdi", indicador="GOV_WGI_CC.EST", base="WGI")

    assert seen == {"base": "WGI"}
    assert "Banco Mundial (base 3) — Control of Corruption" in _text(result)
    assert "- 2024: -0.77" in _text(result)


async def test_serie_wdi_base_lista_lists_the_databases(monkeypatch):
    async def fake_bases(query, limit):
        return {
            "total": 1,
            "total_bases": 71,
            "bases": [
                {
                    "base": 3,
                    "codigo": "WGI",
                    "nombre": "Worldwide Governance Indicators",
                    "ultima_actualizacion": "2026-09-25",
                }
            ],
        }

    monkeypatch.setattr(wdi_client, "list_bases", fake_bases)
    tool = _tool(register_serie_internacional_tools, "get_serie_internacional")

    result = await tool(fuente="wdi", base="lista", query="governance")

    assert result.structured_content["fuente"] == "wdi"
    assert "- base=3 (WGI): Worldwide Governance Indicators" in _text(result)


# -- search_archivos formato -------------------------------------------------


async def test_search_archivos_formato_filters_before_paginating(monkeypatch):
    async def fake(query=""):
        files = [
            {"titulo": f"p{i}", "url": f"https://b/{i}", "formato": fmt}
            for i, fmt in enumerate(["PDF", "XLSX", "PDF", "XLSX", "XLSX"])
        ]
        return {"publicaciones": files}

    monkeypatch.setitem(sa._UNPAGINATED, "bce_publicaciones", fake)

    result = await sa._search("bce_publicaciones", "", limit=2, offset=0, formato="xlsx")

    assert result["total"] == 3
    assert [a["titulo"] for a in result["archivos"]] == ["p1", "p3"]


async def test_search_archivos_formato_rejected_for_paginated_sources():
    with pytest.raises(ValueError, match="no está disponible para censo"):
        await sa._search("censo", "", limit=5, offset=0, formato="CSV")
