from helpers.sources.biinec_extras import list_extras, search_extras


def test_list_extras_has_entries():
    items = list_extras()
    assert len(items) >= 3
    for item in items:
        assert item["nombre"]
        assert item["descripcion"]
        assert item["verificado"]


def test_search_extras_empty_query_returns_all():
    assert search_extras() == list_extras()


def test_search_extras_matches_name_accent_insensitive():
    matches = search_extras("desechos peligrosos")
    assert len(matches) == 1
    assert "Desechos Peligrosos" in matches[0]["nombre"]


def test_search_extras_matches_description():
    matches = search_extras("enemdu")
    assert any("ENEMDU" in m["nombre"] for m in matches)


def test_search_extras_matches_words_in_any_order():
    assert "ENEMDU" in search_extras("ENEMDU ambiental")[0]["nombre"]


def test_entries_say_where_each_year_is_published():
    """These modules were described as BIINEC-only, but each year has an INEC post."""
    for item in list_extras():
        published = {p["anio"] for p in item["publicaciones_ecuador_en_cifras"]}
        assert published
        assert published | set(item["anios_solo_biinec"]) >= set(item["anios_vistos"])
        assert not published & set(item["anios_solo_biinec"])


async def test_tool_text_gives_post_ids_and_does_not_deny_downloads():
    from mcp.server.mcpserver import MCPServer

    from tools.search_biinec_extras import register_search_biinec_extras_tool

    mcp = MCPServer("test")
    register_search_biinec_extras_tool(mcp)
    fn = mcp._tool_manager.get_tool("search_biinec_extras").fn

    text = (await fn(query="desechos")).content[0].text

    assert "2020: 6104" in text and "get_inec_publicacion_archivos" in text
    assert "No hay descarga directa" not in text and "exclusivo" not in text


def test_search_extras_no_match():
    assert search_extras("empleo formal sector privado") == []
