"""search_archivos normalizes eleven file-link clients behind `fuente`."""

import typing

from tools import search_archivos as sa


def test_every_fuente_has_a_client():
    fuentes = set(typing.get_args(sa.Fuente))
    assert fuentes == set(sa._PAGINATED) | set(sa._UNPAGINATED) | {"salarios"}


def test_normalize_file_maps_aliases_and_keeps_extras():
    item = {"label": "Boletín", "url": "https://f", "format": "PDF", "anio": 2024}
    assert sa._normalize_file(item) == {
        "titulo": "Boletín",
        "url": "https://f",
        "formato": "PDF",
        "anio": 2024,
    }


def test_normalize_file_keeps_both_links_when_a_source_has_two():
    item = {"titulo": "Tabla 2025", "url_ver": "https://ver", "url_descarga": "https://dl"}
    normalized = sa._normalize_file(item)
    assert normalized["url"] == "https://dl"
    assert normalized["url_ver"] == "https://ver"


async def test_unpaginated_sources_are_sliced_here(monkeypatch):
    async def fake(query=""):
        return {
            "source": "CNIG",
            "url_fuente": "https://cnig",
            "archivos": [
                {"label": f"t{i}", "url": f"https://f/{i}", "format": "PDF"} for i in range(5)
            ],
        }

    monkeypatch.setitem(sa._UNPAGINATED, "cnig", fake)
    result = await sa._search("cnig", "", limit=2, offset=1)
    assert result["total"] == 5
    assert [a["titulo"] for a in result["archivos"]] == ["t1", "t2"]
    assert result["url_fuente"] == "https://cnig"


async def test_salarios_query_filters_titles_and_years(monkeypatch):
    async def fake(anio=None):
        return {
            "source": "Trabajo",
            "tablas": [
                {"titulo": "Salarios sectoriales", "anio": 2024, "url_descarga": "https://a"},
                {"titulo": "Salarios sectoriales", "anio": 2025, "url_descarga": "https://b"},
            ],
            "nota": "No hay tabla 2026.",
        }

    monkeypatch.setattr(sa.salarios_sectoriales_client, "search_tablas_sectoriales", fake)
    result = await sa._search("salarios", "2025", limit=50, offset=0)
    assert [a["url"] for a in result["archivos"]] == ["https://b"]
    assert result["nota"] == "No hay tabla 2026."


async def test_sri_csv_files_point_to_aggregate_csv(monkeypatch):
    async def fake(query="", limit=50, offset=0):
        return {
            "source": "SRI",
            "archivos": [
                {"title": "Diccionario", "url": "https://sri/d.xlsx", "format": "XLSX"},
                {
                    "title": "SRI_Ventas_2025",
                    "url": "https://sri/sri_ventas_2025.csv",
                    "format": "CSV",
                },
            ],
        }

    monkeypatch.setitem(sa._PAGINATED, "sri_datasets", fake)
    result = await sa._search("sri_datasets", "ventas", limit=50, offset=0)
    assert "aggregate_csv" in result["nota"]


async def test_sri_listing_without_csv_has_no_note(monkeypatch):
    async def fake(query="", limit=50, offset=0):
        return {"source": "SRI", "archivos": [{"title": "RUC Azuay", "url": "https://sri/a.zip"}]}

    monkeypatch.setitem(sa._PAGINATED, "sri_datasets", fake)
    result = await sa._search("sri_datasets", "ruc", limit=50, offset=0)
    assert "nota" not in result


async def test_a_source_note_wins_over_the_sri_hint(monkeypatch):
    async def fake(query="", limit=50, offset=0):
        return {
            "source": "SRI",
            "archivos": [{"title": "v", "url": "https://sri/v.csv"}],
            "nota": "Nota propia.",
        }

    monkeypatch.setitem(sa._PAGINATED, "sri_datasets", fake)
    result = await sa._search("sri_datasets", "", limit=50, offset=0)
    assert result["nota"] == "Nota propia."


async def test_empty_text_says_the_query_filters_titles(monkeypatch):
    from mcp.server.mcpserver import MCPServer

    async def fake_search(*args):
        return {"fuente": "msp_precios", "total": 0, "offset": 0, "archivos": []}

    monkeypatch.setattr(sa, "_search", fake_search)
    mcp = MCPServer("test")
    sa.register_search_archivos_tool(mcp)
    fn = mcp._tool_manager.get_tool("search_archivos").fn

    assert (
        "no su contenido" in (await fn(fuente="msp_precios", query="paracetamol")).content[0].text
    )
    assert "no su contenido" not in (await fn(fuente="msp_precios")).content[0].text


async def test_failed_pages_are_reported_not_shown_as_no_files(monkeypatch):
    from mcp.server.mcpserver import MCPServer

    async def fake(query=""):
        return {"source": "BCE", "archivos": [], "paginas_fallidas": ["https://bce/importacion"]}

    monkeypatch.setitem(sa._UNPAGINATED, "bce_precios_comex", fake)
    mcp = MCPServer("test")
    sa.register_search_archivos_tool(mcp)

    result = await mcp.call_tool(
        "search_archivos", {"fuente": "bce_precios_comex", "query": "importacion"}
    )

    text = result.content[0].text
    assert result.structured_content["paginas_fallidas"] == ["https://bce/importacion"]
    assert "no se pudieron leer 1 página(s)" in text
    assert "https://bce/importacion" in text
    assert "prueba con otra palabra" not in text


async def test_failed_pages_are_read_from_either_client_key(monkeypatch):
    async def fake(query=""):
        return {"source": "MSP", "archivos": [], "paginas_con_error": ["https://msp/2"]}

    monkeypatch.setitem(sa._UNPAGINATED, "msp", fake)
    result = await sa._search("msp", "", limit=10, offset=0)
    assert result["paginas_fallidas"] == ["https://msp/2"]
