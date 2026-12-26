import asyncio

import pytest
from mcp.server.mcpserver import MCPServer

from helpers.sources import ojo_al_concejo_client as client
from tools import register_tools


def _fcd_csv(rows: list[list[str]]) -> bytes:
    """An export as FCD serves it: UTF-16LE cells joined by single-byte separators."""
    lines = []
    for row in rows:
        cells = []
        for cell in row:
            encoded = cell.encode("utf-16-le")
            cells.append(b'"' + encoded + b'"' if "," in cell or " " in cell else encoded)
        lines.append(b",".join(cells))
    return b"\n".join(lines) + b"\n"


_HEAD = [
    "Nombre del proyecto",
    "Proponente",
    "Fecha de presentación",
    "Comisión tratante",
    "Estado",
]
# Rows as the Quito export had them on 2026-12-15, trimmed.
_ORDENANZAS = _fcd_csv(
    [
        _HEAD,
        [
            "ORDENANZA PARA LA GESTIÓN DE DESECHOS SANITARIOS",
            "",
            "",
            "ORDENANZA PARA LA GESTIÓN DE DESECHOS SANITARIOS",
            "Sanción / observación (Alcalde)",
        ],
        [
            "Proyecto de Ordenanza de Infracciones de Tránsito",
            "Wilson Merino",
            "06/25/2024",
            "Proyecto de Ordenanza de Infracciones de Tránsito",
            "Iniciativa de proyecto de ordenanza",
        ],
        [
            "Ordenanza del Plan Parcial",
            "Andrés Campaña",
            "05/19/2023",
            "Ordenanza que contiene el Plan Parcial \x1cdel Centro Histórico",
            "Informe para primer debate",
        ],
    ]
)
_RESOLUCIONES = _fcd_csv(
    [
        ["Nombre del proyecto", "Proponente", "Fecha de presentación", "Estado"],
        [
            "Mención de Honor «Abdón Calderón»",
            "Analía Ledesma",
            "04/23/2025",
            "Notificación y publicación",
        ],
    ]
)


@pytest.fixture(autouse=True)
def _fake_site(monkeypatch):
    monkeypatch.setenv("ECUADOR_MCP_DISK_CACHE", "0")
    client._cache.clear()
    calls: list[str] = []

    async def fake_download(url, *args, **kwargs):
        calls.append(url)
        if "resoliciones" in url:
            return _RESOLUCIONES, False
        return _ORDENANZAS, False

    monkeypatch.setattr(client, "download_bytes", fake_download)
    return calls


def test_parse_dates_month_first_and_newest_first(_fake_site):
    result = asyncio.run(client.search_proyectos("quito", "ordenanza"))

    fechas = [p["fecha_presentacion"] for p in result["proyectos"]]
    assert fechas == ["2024-06-25", "2023-05-19", None]
    assert result["cobertura"] == {"desde": "2023-05-19", "hasta": "2024-06-25"}
    assert "city=9" in _fake_site[0]


def test_comision_column_is_kept_only_as_a_different_name():
    proyectos = asyncio.run(client.search_proyectos("quito"))["proyectos"]

    assert proyectos[0]["nombre_completo"] is None
    assert (
        proyectos[1]["nombre_completo"]
        == "Ordenanza que contiene el Plan Parcial del Centro Histórico"
    )


def test_filters_by_text_stage_sponsor_and_year():
    assert asyncio.run(client.search_proyectos(query="transito"))["total"] == 1
    assert asyncio.run(client.search_proyectos(estado="primer debate"))["total"] == 1
    assert asyncio.run(client.search_proyectos(proponente="merino"))["total"] == 1
    assert asyncio.run(client.search_proyectos(anio=2023))["total"] == 1


def test_resoluciones_and_city_ids(_fake_site):
    result = asyncio.run(client.search_proyectos("Guayaquil", "resolucion"))

    assert result["proyectos"][0]["proponente"] == "Analía Ledesma"
    assert "city=11" in _fake_site[0] and "oda_generate_csv_listado_resoliciones" in _fake_site[0]


def test_unknown_city_raises():
    with pytest.raises(ValueError, match="quito, guayaquil, cuenca"):
        asyncio.run(client.search_proyectos("loja"))


def test_tool_renders_text():
    mcp = MCPServer("test")
    register_tools(mcp)

    result = asyncio.run(mcp.call_tool("search_proyectos_concejo", {"query": "tránsito"}))
    text = result.content[0].text
    assert "Wilson Merino" in text and "Iniciativa de proyecto de ordenanza" in text


def test_maintenance_page_does_not_replace_the_good_copy(monkeypatch):
    now = 1_000_000.0
    monkeypatch.setattr("helpers.cache.time.time", lambda: now)
    assert asyncio.run(client.search_proyectos())["total"] == 3

    async def mantenimiento(url, *args, **kwargs):
        return b"<html>\n<body>maintenance</body>\n</html>", False

    monkeypatch.setattr(client, "download_bytes", mantenimiento)
    now += 21601
    assert asyncio.run(client.search_proyectos())["total"] == 3
    with pytest.raises(ValueError, match="CSV esperado"):
        asyncio.run(client.search_proyectos("cuenca"))


def test_export_with_only_the_header_is_an_empty_list(monkeypatch):
    async def solo_cabecera(url, *args, **kwargs):
        return _fcd_csv([_HEAD]), False

    monkeypatch.setattr(client, "download_bytes", solo_cabecera)

    result = asyncio.run(client.search_proyectos("guayaquil", "resolucion"))
    assert result["proyectos_en_el_archivo"] == 0
