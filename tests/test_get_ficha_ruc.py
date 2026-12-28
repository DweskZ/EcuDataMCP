import asyncio
import json
from typing import Any

import pytest
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import CallToolResult, TextContent

import main
from tools import get_ficha_ruc
from tools.get_ficha_ruc import register_get_ficha_ruc_tool

RUC = "1790016919001"


def _server(sri=None, compania=None, financials=None) -> MCPServer:
    """A server whose source tools answer the dict given, or raise it."""
    server = MCPServer("test")
    register_get_ficha_ruc_tool(server)

    def answer(value):
        if isinstance(value, Exception):
            raise value
        return value

    if sri is not None:

        @server.tool()
        async def get_sri_ruc_info(
            ruc: str, include_establecimientos: bool, format: str
        ) -> dict[str, Any]:
            return answer(sri)

    if compania is not None:

        @server.tool()
        async def get_compania_info(ruc: str, format: str) -> dict[str, Any]:
            return answer(compania)

    if financials is not None:

        @server.tool()
        async def get_financials(expediente_or_ruc: str, format: str) -> dict[str, Any]:
            return answer(financials)

    return server


_SRI = {"ruc": RUC, "razon_social": "EMPRESA S.A.", "estado": "Activo"}
_COMPANIA = {"ruc": RUC, "nombre": "EMPRESA SA", "expediente": "384"}
_FINANCIALS = {
    "nombre": "EMPRESA SA",
    "years": [
        {"anio": year, "ingresos_ventas": year * 10.0, "id_estado_financiero": 1}
        for year in (2025, 2024, 2023, 2022)
    ],
}


async def _json(server: MCPServer, **arguments) -> dict:
    result = await server.call_tool("get_ficha_ruc", {"ruc": RUC, "format": "json", **arguments})
    return json.loads(result.content[0].text)


async def test_joins_the_three_sources():
    payload = await _json(_server(_SRI, _COMPANIA, _FINANCIALS))

    assert payload["nombre"] == "EMPRESA S.A."
    assert [s["estado"] for s in payload["secciones"].values()] == ["ok"] * 3
    assert payload["secciones"]["supercias"]["datos"]["expediente"] == "384"


@pytest.mark.parametrize(("anios", "expected"), [(1, 1), (3, 3), (0, 1), (50, 4)])
async def test_limits_the_fiscal_years(anios, expected):
    payload = await _json(_server(_SRI, _COMPANIA, _FINANCIALS), anios=anios)

    years = payload["secciones"]["financieros"]["datos"]["years"]
    assert [y["anio"] for y in years] == [2025, 2024, 2023, 2022][:expected]


async def test_tells_a_missing_record_from_a_source_that_failed():
    missing = ToolError(f"Error: no se encontró ninguna compañía con RUC '{RUC}'.")
    down = ToolError("La base local aún se está construyendo")
    sections = (await _json(_server(_SRI, missing, down)))["secciones"]

    assert sections["supercias"]["estado"] == "sin_registro"
    assert sections["financieros"]["estado"] == "error"
    assert sections["financieros"]["detalle"] == "La base local aún se está construyendo"


async def test_a_hidden_tool_is_reported_not_raised():
    sections = (await _json(_server(_SRI)))["secciones"]

    assert sections["supercias"]["estado"] == "error"
    assert "no llega a la fuente" in sections["supercias"]["detalle"]


async def test_a_slow_source_does_not_block_the_others(monkeypatch):
    monkeypatch.setattr(get_ficha_ruc, "_SECTION_TIMEOUT_SECONDS", 0.05)
    server = _server(None, _COMPANIA, _FINANCIALS)

    @server.tool()
    async def get_sri_ruc_info(
        ruc: str, include_establecimientos: bool, format: str
    ) -> dict[str, Any]:
        await asyncio.sleep(5)
        return {}

    payload = await _json(server)
    assert payload["secciones"]["sri"]["estado"] == "error"
    assert payload["nombre"] == "EMPRESA SA"


async def test_fails_when_no_source_has_the_ruc():
    missing = ToolError("no se encontró")
    with pytest.raises(ToolError, match="Ninguna fuente devolvió datos"):
        await _json(_server(missing, missing, missing))


@pytest.mark.parametrize("ruc", ["179001691900", "17900169190011", "ABCDEFGHIJKLM", ""])
async def test_rejects_a_malformed_ruc(ruc):
    with pytest.raises(ToolError, match="13 dígitos"):
        await _json(_server(_SRI), ruc=ruc)


async def test_text_shows_each_section_and_its_status():
    missing = ToolError("no se encontró ninguna compañía")
    result = await _server(_SRI, missing, _FINANCIALS).call_tool("get_ficha_ruc", {"ruc": RUC})
    text = result.content[0].text

    assert text.startswith(f"Ficha del RUC {RUC}: EMPRESA S.A.")
    assert "Sin registro: no se encontró" in text
    assert "Año fiscal 2025" in text and "Año fiscal 2022" not in text
    assert "search_contratos" in text


async def test_a_parser_failure_is_not_a_missing_record():
    broken = ToolError(
        "Error al consultar el directorio de Supercías: No se encontró la fila de encabezado"
    )
    sections = (await _json(_server(_SRI, broken, _FINANCIALS)))["secciones"]
    assert sections["supercias"]["estado"] == "error"


async def test_several_companies_with_one_ruc_is_its_own_status():
    several = ToolError(f"El RUC '{RUC}' corresponde a varias compañías en Supercías: 1; 2.")
    sections = (await _json(_server(_SRI, _COMPANIA, several)))["secciones"]
    assert sections["financieros"]["estado"] == "ambiguo"


async def test_an_error_forwarded_by_a_peer_is_read_like_a_local_one():
    server = _server(_SRI, None, _FINANCIALS)

    @server.tool()
    async def get_compania_info(ruc: str, format: str) -> CallToolResult:
        text = "Error executing tool get_compania_info: Error: no se encontró ninguna compañía"
        return CallToolResult(content=[TextContent(type="text", text=text)], is_error=True)

    section = (await _json(server))["secciones"]["supercias"]
    assert section["estado"] == "sin_registro"
    assert section["detalle"] == "no se encontró ninguna compañía"


async def test_text_of_a_year_without_statement_and_of_a_failed_source():
    financials = {
        "years": [{"anio": 2025, "ingresos_ventas": 0.0, "id_estado_financiero": None}],
    }
    server = _server(ToolError("caída"), _COMPANIA, financials)
    text = (await server.call_tool("get_ficha_ruc", {"ruc": RUC})).content[0].text

    assert "Expediente: 384" in text
    assert "No disponible: caída" in text
    assert "2025: sin estado financiero presentado" in text and "Ingresos" not in text


async def test_sections_call_the_real_tools_with_arguments_they_accept():
    schemas = {t.name: t.input_schema["properties"] for t in await main.mcp.list_tools()}
    for _, tool, arguments in get_ficha_ruc._SECTIONS.values():
        assert {*arguments(RUC), "format"} <= schemas[tool].keys()
