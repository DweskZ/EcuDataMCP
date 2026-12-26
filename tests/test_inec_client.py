import asyncio

import pytest

from helpers.cache import TtlCache
from helpers.sources import inec_client
from helpers.user_agent import USER_AGENT

_SEED_URLS = inec_client._SEED_PAGE_URLS
_IPC_SEED, _ENEMDU_SEED = _SEED_URLS

_MENU_HTML = """
<html><body>
<ul>
<li><a class="mega-menu-link" href="https://www.ecuadorencifras.gob.ec/indice-de-precios-al-consumidor/">Índice de Precios al Consumidor</a></li>
<li><a class="mega-menu-link" href="https://www.ecuadorencifras.gob.ec/pobreza2/">Pobreza</a></li>
<li><a class="mega-menu-link" href="https://www.ecuadorencifras.gob.ec/indice-de-precios-al-consumidor/">Índice de Precios al Consumidor</a></li>
</ul>
</body></html>
"""

# Mirrors the real page shape: a top-level mega-menu-link plus dropdown
# children that use a different <li class="menu-item ..."> + plain <a> shape
# -- the pattern that hid enemdu-anual/enemdu-trimestral from the original
# single-regex scraper (see RESEARCH.md § Novena pasada).
_ENEMDU_MENU_HTML = """
<html><body>
<ul>
<li><a class="mega-menu-link" href="https://www.ecuadorencifras.gob.ec/estadisticas-laborales-enemdu/">Empleo</a></li>
<li id="menu-item-1" class="menu-item menu-item-type-post_type"><a href="https://www.ecuadorencifras.gob.ec/enemdu-anual/">ENEMDU Anual <img src="x.gif"/></a></li>
<li id="menu-item-2" class="menu-item menu-item-type-custom"><a title="https://old" href="https://www.ecuadorencifras.gob.ec/enemdu-trimestral/">ENEMDU Trimestral <img src="x.gif"/></a></li>
</ul>
</body></html>
"""

_TOPIC_HTML = """
<html><head><title>Índice de Precios al Consumidor &#8211; IPC | </title></head>
<body>
<a href="https://www.ecuadorencifras.gob.ec/documentos/web-inec/Boletin_Tecnico_2026.pdf" target="_blank"><img/></a>
<a href="https://www.ecuadorencifras.gob.ec/documentos/web-inec/Tabulados_y_series_historicas_CSV.zip"><img/></a>
<a href="https://www.gobiernoelectronico.gob.ec/wp-content/uploads/2019/Acuerdo-012-2019.pdf">Acuerdo</a>
</body></html>
"""

_API_BASE = inec_client._API_BASE


@pytest.fixture(autouse=True)
def clear_caches():
    inec_client._topics_cache.clear()
    inec_client._topic_files_cache.clear()
    inec_client._categories_cache.clear()
    inec_client._publicacion_files_cache.clear()
    yield
    inec_client._topics_cache.clear()
    inec_client._topic_files_cache.clear()
    inec_client._categories_cache.clear()
    inec_client._publicacion_files_cache.clear()


# -- topic-page layer (search_topics / get_topic_files) ----------------------


@pytest.mark.asyncio
async def test_search_topics(httpx_mock):
    httpx_mock.add_response(url=_IPC_SEED, html=_MENU_HTML)
    httpx_mock.add_response(url=_ENEMDU_SEED, html=_ENEMDU_MENU_HTML)

    result = await inec_client.search_topics(query="precios")

    assert result["total"] == 1
    assert result["temas"][0]["nombre"] == "Índice de Precios al Consumidor"
    assert result["temas"][0]["url"] == (
        "https://www.ecuadorencifras.gob.ec/indice-de-precios-al-consumidor/"
    )


@pytest.mark.asyncio
async def test_search_topics_includes_curated_extra_topics(httpx_mock):
    httpx_mock.add_response(url=_IPC_SEED, html=_MENU_HTML)
    httpx_mock.add_response(url=_ENEMDU_SEED, html=_ENEMDU_MENU_HTML)

    result = await inec_client.search_topics(query="clasificador")

    assert len(result["temas"]) == 1
    assert result["temas"][0]["url"] == inec_client._EXTRA_TOPICS[0]["url"]


@pytest.mark.asyncio
async def test_search_topics_merges_both_seed_pages(httpx_mock):
    httpx_mock.add_response(url=_IPC_SEED, html=_MENU_HTML)
    httpx_mock.add_response(url=_ENEMDU_SEED, html=_ENEMDU_MENU_HTML)

    result = await inec_client.search_topics()

    urls = {t["url"] for t in result["temas"]}
    # From the IPC seed's top-level menu.
    assert "https://www.ecuadorencifras.gob.ec/pobreza2/" in urls
    # From the ENEMDU seed's dropdown children -- missed by the old
    # single-seed, single-regex scraper.
    assert "https://www.ecuadorencifras.gob.ec/enemdu-anual/" in urls
    assert "https://www.ecuadorencifras.gob.ec/enemdu-trimestral/" in urls


@pytest.mark.asyncio
async def test_search_topics_dedupes_repeated_menu_entries(httpx_mock):
    httpx_mock.add_response(url=_IPC_SEED, html=_MENU_HTML)
    httpx_mock.add_response(url=_ENEMDU_SEED, html=_ENEMDU_MENU_HTML)

    topics = await inec_client._fetch_topics()

    urls = [t["url"] for t in topics]
    assert len(urls) == len(set(urls))


@pytest.mark.asyncio
async def test_search_topics_tolerates_one_seed_failing_and_says_so(httpx_mock):
    from mcp.server.mcpserver import MCPServer

    from tools.search_inec_estadisticas import register_search_inec_estadisticas_tool

    for _ in range(2):
        httpx_mock.add_response(url=_IPC_SEED, html=_MENU_HTML)
        httpx_mock.add_response(url=_ENEMDU_SEED, status_code=500, content=b"boom")
    server = MCPServer("test")
    register_search_inec_estadisticas_tool(server)

    # The working seed's topics still come through.
    result = await inec_client.search_topics("pobreza")
    assert result["total"] == 1
    assert "no se pudo cargar" in result["aviso"]

    vacio = await server.call_tool("search_inec_estadisticas", {"query": "enemdu trimestral"})
    assert "Aviso: Una parte del menú" in vacio.content[0].text
    assert "de la parte cargada" in vacio.structured_content["sugerencia"]


@pytest.mark.asyncio
@pytest.mark.parametrize("falla", [{"status_code": 503}, {"html": "<html>mantenimiento</html>"}])
async def test_a_failed_seed_uses_the_last_complete_menu(httpx_mock, monkeypatch, falla):
    guardado = TtlCache(ttl_seconds=0.0, max_entries=1)
    guardado.set("topics", [{"nombre": "ENEMDU Trimestral", "url": _BASE + "enemdu-trimestral/"}])
    monkeypatch.setattr(inec_client, "_topics_cache", guardado)
    httpx_mock.add_response(url=_IPC_SEED, html=_MENU_HTML)
    httpx_mock.add_response(url=_ENEMDU_SEED, **falla)

    result = await inec_client.search_topics("enemdu trimestral")

    assert result["total"] == 1
    assert "aviso" not in result


@pytest.mark.asyncio
async def test_fetch_topics_does_not_cache_partial_scrape(httpx_mock):
    httpx_mock.add_response(url=_IPC_SEED, html=_MENU_HTML)
    httpx_mock.add_response(url=_ENEMDU_SEED, status_code=500, content=b"boom")
    await inec_client.search_topics()

    httpx_mock.add_response(url=_IPC_SEED, html=_MENU_HTML)
    httpx_mock.add_response(url=_ENEMDU_SEED, html=_ENEMDU_MENU_HTML)
    topics = await inec_client._fetch_topics()

    assert any(t["url"].endswith("enemdu-anual/") for t in topics)


@pytest.mark.asyncio
async def test_fetch_topics_reraises_cancelled_error(monkeypatch):
    async def fake_get_page(url):
        if url == _ENEMDU_SEED:
            raise asyncio.CancelledError()
        return _MENU_HTML

    monkeypatch.setattr(inec_client, "_get_page", fake_get_page)

    with pytest.raises(asyncio.CancelledError):
        await inec_client._fetch_topics()
    assert inec_client._topics_cache.get("topics") is None


@pytest.mark.asyncio
async def test_fetch_topics_raises_when_every_seed_fails(httpx_mock):
    httpx_mock.add_response(url=_IPC_SEED, status_code=500, content=b"boom")
    httpx_mock.add_response(url=_ENEMDU_SEED, status_code=500, content=b"boom")

    with pytest.raises(ValueError, match="No se pudo cargar"):
        await inec_client._fetch_topics()


@pytest.mark.asyncio
async def test_get_topic_files(httpx_mock):
    topic_url = "https://www.ecuadorencifras.gob.ec/indice-de-precios-al-consumidor/"
    httpx_mock.add_response(url=topic_url, html=_TOPIC_HTML)

    result = await inec_client.get_topic_files(topic_url)

    assert result["titulo"] == "Índice de Precios al Consumidor – IPC"
    urls = [f["url"] for f in result["archivos"]]
    assert "https://www.ecuadorencifras.gob.ec/documentos/web-inec/Boletin_Tecnico_2026.pdf" in urls
    assert (
        "https://www.ecuadorencifras.gob.ec/documentos/web-inec/"
        "Tabulados_y_series_historicas_CSV.zip" in urls
    )
    # Files hosted off ecuadorencifras.gob.ec/documentos/ are not picked up.
    assert not any("gobiernoelectronico" in u for u in urls)

    formats = {f["url"]: f["format"] for f in result["archivos"]}
    assert (
        formats["https://www.ecuadorencifras.gob.ec/documentos/web-inec/Boletin_Tecnico_2026.pdf"]
        == "PDF"
    )


@pytest.mark.asyncio
async def test_get_topic_files_tolerates_doubled_slash_in_file_links(httpx_mock):
    # Confirmed live on the Geografia_Estadistica micrositio: real links
    # look like "ecuadorencifras.gob.ec//documentos/..." (doubled slash) --
    # a literal single "/" in the regex missed these entirely (19 files
    # found instead of the real 115 on that page).
    topic_url = "https://www.ecuadorencifras.gob.ec/geoportal/"
    html = (
        '<html><body><a href="https://www.ecuadorencifras.gob.ec//documentos/'
        'web-inec/Cartografia/Clasificador_Geografico/2001/SHP.zip">2001</a>'
        "</body></html>"
    )
    httpx_mock.add_response(url=topic_url, html=html)

    result = await inec_client.get_topic_files(topic_url)

    assert len(result["archivos"]) == 1
    assert result["archivos"][0]["url"].endswith("2001/SHP.zip")


@pytest.mark.asyncio
async def test_get_topic_files_follows_related_landing_pages(httpx_mock):
    # Issue #55: the ENDI topic page lists no files itself; its image buttons
    # link to per-round landing pages (one with underscores in the slug) that
    # hold the downloads. Menu links to other surveys must not be followed.
    base = "https://www.ecuadorencifras.gob.ec/"
    topic_url = base + "encuesta-nacional-sobre-desnutricion-infantil/"
    round_url = base + "encuesta_nacional_desnutricion_infantil/"
    topic_html = (
        "<html><body>"
        '<li class="menu-item"><a href="' + base + 'trabajo-infantil/">Trabajo</a></li>'
        '<a href="' + base + 'encuesta-nacional-multiproposito-de-hogares/">ENEMDU</a>'
        '<a href="' + base + 'wp-content/uploads/2024/09/Banner_ENDI_1.jpg"></a>'
        '<a href="' + round_url + '"></a>'
        "</body></html>"
    )
    round_html = (
        '<html><body><a href="' + base + "documentos/web-inec/ENDI/R2/"
        'BDD_ENDI_R2_dta.zip">Base DTA</a></body></html>'
    )
    httpx_mock.add_response(url=topic_url, html=topic_html)
    httpx_mock.add_response(url=round_url, html=round_html)

    result = await inec_client.get_topic_files(topic_url)

    assert [f["url"].rsplit("/", 1)[-1] for f in result["archivos"]] == ["BDD_ENDI_R2_dta.zip"]
    assert result["paginas_relacionadas"] == [round_url]


_BASE = "https://www.ecuadorencifras.gob.ec/"
_HUB_URL = _BASE + "encuesta-nacional-sobre-desnutricion-infantil/"


def _file_page(name: str) -> str:
    return f'<html><body><a href="{_BASE}documentos/web-inec/ENDI/{name}">x</a></body></html>'


def _hub_page(*slugs: str) -> str:
    links = "".join(f'<a href="{_BASE}{s}/"></a>' for s in slugs)
    return f"<html><body>{links}</body></html>"


@pytest.mark.asyncio
async def test_get_topic_files_related_pages_year_filter(httpx_mock):
    r1 = _BASE + "endi_desnutricion_infantil_2023/"
    r2 = _BASE + "endi_desnutricion_infantil_2024/"
    httpx_mock.add_response(url=_HUB_URL, html=_hub_page(r1.split("/")[-2], r2.split("/")[-2]))
    httpx_mock.add_response(url=r1, html=_file_page("BDD_2023.zip"))
    httpx_mock.add_response(url=r2, html=_file_page("BDD_2024.zip"))

    result = await inec_client.get_topic_files(_HUB_URL, year=2024)

    assert [f["url"].rsplit("/", 1)[-1] for f in result["archivos"]] == ["BDD_2024.zip"]


@pytest.mark.asyncio
async def test_get_topic_files_related_page_failure_is_skipped(httpx_mock):
    ok = _BASE + "endi_desnutricion_ok/"
    bad = _BASE + "endi_desnutricion_bad/"
    httpx_mock.add_response(
        url=_HUB_URL, html=_hub_page("endi_desnutricion_ok", "endi_desnutricion_bad")
    )
    httpx_mock.add_response(url=ok, html=_file_page("OK.zip"))
    httpx_mock.add_response(url=bad, status_code=500, content=b"boom")

    result = await inec_client.get_topic_files(_HUB_URL)

    assert [f["url"].rsplit("/", 1)[-1] for f in result["archivos"]] == ["OK.zip"]
    assert result["paginas_relacionadas"] == [ok]
    assert "Lista incompleta" in result["aviso"] and bad in result["aviso"]


@pytest.mark.asyncio
async def test_get_topic_files_related_pages_are_capped(httpx_mock):
    slugs = [f"endi_desnutricion_r{i}" for i in range(5)]
    httpx_mock.add_response(url=_HUB_URL, html=_hub_page(*slugs))
    for s in slugs[:3]:
        httpx_mock.add_response(url=_BASE + s + "/", html=_file_page(f"{s}.zip"))

    result = await inec_client.get_topic_files(_HUB_URL)

    assert len(result["archivos"]) == 3


@pytest.mark.asyncio
async def test_get_topic_files_with_own_files_skips_related_pages(httpx_mock):
    html = _file_page("OWN.zip").replace(
        "</body>", f'<a href="{_BASE}endi_desnutricion_r1/"></a></body>'
    )
    httpx_mock.add_response(url=_HUB_URL, html=html)

    result = await inec_client.get_topic_files(_HUB_URL)

    assert "paginas_relacionadas" not in result
    assert len(result["archivos"]) == 1


@pytest.mark.asyncio
async def test_get_topic_files_rejects_foreign_url():
    with pytest.raises(ValueError, match="fuera de ecuadorencifras"):
        await inec_client.get_topic_files("https://example.com/foo/")


# -- WordPress REST API layer (search_publicaciones / get_publicacion_files) -

_CATEGORIES_PAGE_1 = [{"id": i, "name": f"Categoría {i}"} for i in range(1, 101)]
_CATEGORIES_PAGE_2 = [{"id": 200, "name": "Economía Laboral"}]


def _mock_categories(httpx_mock):
    httpx_mock.add_response(
        url=f"{_API_BASE}/categories?per_page=100&page=1",
        json=_CATEGORIES_PAGE_1,
    )
    httpx_mock.add_response(
        url=f"{_API_BASE}/categories?per_page=100&page=2",
        json=_CATEGORIES_PAGE_2,
    )


@pytest.mark.asyncio
async def test_fetch_categories_paginates_until_a_short_page(httpx_mock):
    _mock_categories(httpx_mock)

    categories = await inec_client._fetch_categories()

    assert len(categories) == 101
    assert categories[200] == "Economía Laboral"


def _wp_post(pid, title, date, excerpt="", categories=()):
    return {
        "id": pid,
        "link": f"https://www.ecuadorencifras.gob.ec/p{pid}/",
        "date": f"{date}T10:00:00",
        "modified": f"{date}T10:00:00",
        "title": {"rendered": title},
        "excerpt": {"rendered": f"<p>{excerpt}</p>"},
        "categories": list(categories),
    }


def _mock_token_search(httpx_mock, token, posts):
    httpx_mock.add_response(
        url=(
            f"{_API_BASE}/posts?per_page=100&orderby=date&order=desc"
            f"&_fields=id%2Clink%2Cdate%2Cmodified%2Ctitle%2Cexcerpt%2Ccategories"
            f"&search={token}&page=1"
        ),
        json=posts,
        headers={"X-WP-TotalPages": "1"},
    )


@pytest.fixture(autouse=True)
def _clear_pub_token_cache():
    inec_client._pub_token_cache.clear()
    inec_client._reess_cache.clear()
    yield
    inec_client._pub_token_cache.clear()
    inec_client._reess_cache.clear()


@pytest.mark.asyncio
async def test_search_publicaciones_empty_query_keeps_newest_first_listing(httpx_mock):
    _mock_categories(httpx_mock)
    httpx_mock.add_response(
        url=(
            f"{_API_BASE}/posts?per_page=5&offset=0&orderby=date&order=desc"
            "&_fields=id%2Clink%2Cdate%2Cmodified%2Ctitle%2Ccategories"
        ),
        json=[
            {
                "id": 39131,
                "link": "https://www.ecuadorencifras.gob.ec/empleo-mayo-2026/",
                "date": "2026-06-22T10:00:00",
                "modified": "2026-06-22T10:00:00",
                "title": {"rendered": "Empleo Mayo 2026"},
                "categories": [200],
            }
        ],
        headers={"X-WP-Total": "17"},
    )

    result = await inec_client.search_publicaciones(query="", limit=5)

    assert result["total"] == 17
    assert result["offset"] == 0
    post = result["publicaciones"][0]
    assert post["id"] == 39131
    assert post["titulo"] == "Empleo Mayo 2026"
    assert post["fecha_publicacion"] == "2026-06-22"
    assert post["categorias"] == ["Economía Laboral"]


@pytest.mark.asyncio
async def test_search_publicaciones_short_token_matches_whole_words_only(httpx_mock):
    _mock_categories(httpx_mock)
    # WordPress's substring search returns everything containing "tic".
    _mock_token_search(
        httpx_mock,
        "tic",
        [
            _wp_post(1, "Siniestros de Tránsito 2025", "2026-03-01", "Estadísticas de tránsito"),
            _wp_post(2, "Encuesta Nacional de Desnutrición", "2026-02-01", "práctica clínica"),
            _wp_post(3, "Tecnologías de la Información y Comunicación-TIC 2024", "2025-10-28"),
            _wp_post(4, "Acceso a internet", "2025-05-01", "Indicadores TIC del hogar"),
        ],
    )

    result = await inec_client.search_publicaciones(query="TIC")

    assert result["total"] == 2
    assert [p["id"] for p in result["publicaciones"]] == [3, 4]
    # The other two only had "tic" inside a longer word: declared, not listed.
    assert result["descartadas"] == 2


@pytest.mark.asyncio
async def test_search_publicaciones_long_token_matches_word_prefix_ignoring_accents(httpx_mock):
    _mock_categories(httpx_mock)
    _mock_token_search(
        httpx_mock,
        "tecnolog",
        [
            _wp_post(1, "Tecnologías de la Información", "2025-10-28"),
            _wp_post(2, "Metrotecnologia", "2025-10-01"),  # substring only
        ],
    )

    result = await inec_client.search_publicaciones(query="TECNOLOG")

    assert [p["id"] for p in result["publicaciones"]] == [1]


@pytest.mark.asyncio
async def test_search_publicaciones_ranks_by_tokens_matched_then_recency(httpx_mock):
    _mock_categories(httpx_mock)
    _mock_token_search(
        httpx_mock,
        "enemdu",
        [
            _wp_post(10, "ENEMDU IV Trimestre", "2026-04-27"),
            _wp_post(11, "ENEMDU TIC 2024", "2025-10-28"),
            _wp_post(12, "ENEMDU TIC anual", "2025-12-01"),
        ],
    )
    _mock_token_search(
        httpx_mock,
        "tic",
        [
            _wp_post(11, "ENEMDU TIC 2024", "2025-10-28"),
            _wp_post(12, "ENEMDU TIC anual", "2025-12-01"),
            _wp_post(13, "Indicadores TIC", "2026-01-01"),
        ],
    )

    result = await inec_client.search_publicaciones(query="ENEMDU TIC")

    # Both tokens first (newer of them first), then single-token matches by recency.
    assert [p["id"] for p in result["publicaciones"]] == [12, 11, 10, 13]
    assert result["total"] == 4


@pytest.mark.asyncio
async def test_search_publicaciones_paginates_matched_set_and_offsets(httpx_mock):
    _mock_categories(httpx_mock)
    _mock_token_search(
        httpx_mock,
        "censo",
        [_wp_post(i, f"Censo {i}", f"2025-01-{i:02d}") for i in range(1, 6)],
    )

    result = await inec_client.search_publicaciones(query="censo", limit=2, offset=1)

    assert result["total"] == 5
    assert [p["id"] for p in result["publicaciones"]] == [4, 3]


@pytest.mark.asyncio
async def test_search_publicaciones_clamps_limit_and_offset(httpx_mock):
    _mock_categories(httpx_mock)
    httpx_mock.add_response(
        url=(
            f"{_API_BASE}/posts?per_page=100&offset=0&orderby=date&order=desc"
            "&_fields=id%2Clink%2Cdate%2Cmodified%2Ctitle%2Ccategories"
        ),
        json=[],
        headers={"X-WP-Total": "0"},
    )

    result = await inec_client.search_publicaciones(limit=500, offset=-5)

    assert result["offset"] == 0
    assert result["publicaciones"] == []


@pytest.mark.asyncio
async def test_get_publicacion_files_by_id(httpx_mock):
    _mock_categories(httpx_mock)
    httpx_mock.add_response(
        url=f"{_API_BASE}/posts?include=39131",
        json=[
            {
                "id": 39131,
                "link": "https://www.ecuadorencifras.gob.ec/empleo-mayo-2026/",
                "date": "2026-06-22T10:00:00",
                "modified": "2026-06-22T10:00:00",
                "title": {"rendered": "Empleo Mayo 2026"},
                "categories": [200],
                "content": {
                    "rendered": (
                        '<a href="https://www.ecuadorencifras.gob.ec/documentos/web-inec/'
                        'EMPLEO/2026/Mayo_2026/202605_MercadoLaboral.pdf">boletín</a>'
                    )
                },
            }
        ],
    )

    result = await inec_client.get_publicacion_files(39131)

    assert result["titulo"] == "Empleo Mayo 2026"
    assert len(result["archivos"]) == 1
    assert result["archivos"][0]["format"] == "PDF"


@pytest.mark.asyncio
async def test_get_publicacion_files_by_url_resolves_via_slug(httpx_mock):
    _mock_categories(httpx_mock)
    httpx_mock.add_response(
        url=f"{_API_BASE}/posts?slug=enemdu-anual",
        json=[
            {
                "id": 42,
                "link": "https://www.ecuadorencifras.gob.ec/enemdu-anual/",
                "date": "2026-02-26T00:00:00",
                "modified": "2026-02-26T00:00:00",
                "title": {"rendered": "ENEMDU Anual"},
                "categories": [],
                "content": {"rendered": ""},
            }
        ],
    )

    result = await inec_client.get_publicacion_files(
        "https://www.ecuadorencifras.gob.ec/enemdu-anual/"
    )

    assert result["id"] == 42
    assert result["archivos"] == []


@pytest.mark.asyncio
async def test_get_publicacion_files_rejects_foreign_url():
    with pytest.raises(ValueError, match="fuera de ecuadorencifras"):
        await inec_client.get_publicacion_files("https://example.com/post/")


@pytest.mark.asyncio
async def test_get_publicacion_files_raises_when_not_found(httpx_mock):
    httpx_mock.add_response(url=f"{_API_BASE}/posts?include=99999999", json=[])

    with pytest.raises(ValueError, match="No se encontró"):
        await inec_client.get_publicacion_files(99999999)


@pytest.mark.asyncio
async def test_get_api_json_raises_on_http_error(httpx_mock):
    httpx_mock.add_response(
        url=f"{_API_BASE}/posts?include=1",
        status_code=400,
        json={"message": "Parámetro inválido"},
    )

    with pytest.raises(ValueError, match="Parámetro inválido"):
        await inec_client.get_publicacion_files(1)


@pytest.mark.asyncio
async def test_get_topic_files_tags_year_and_filters(httpx_mock):
    topic_url = "https://www.ecuadorencifras.gob.ec/defunciones-generales-y-fetales-bases-de-datos/"
    base = "https://www.ecuadorencifras.gob.ec/documentos/datos/Poblacion_y_Demografia/"
    httpx_mock.add_response(
        url=topic_url,
        html=(
            "<title>Defunciones</title>"
            f'<a href="{base}def_generales/spss/dbd_defunciones_generales_1990_spss.zip">a</a>'
            f'<a href="{base}def_generales/spss/dbd_defunciones_generales_2015_spss.zip">b</a>'
        ),
    )
    allf = await inec_client.get_topic_files(topic_url)
    assert [f["year"] for f in allf["archivos"]] == [1990, 2015]
    only = await inec_client.get_topic_files(topic_url, year=2015)
    assert len(only["archivos"]) == 1
    assert only["archivos"][0]["year"] == 2015


def test_year_from_url_falls_back_to_folder():
    url = "https://x.ec/documentos/web-inec/Nacimientos_Defunciones/2018/BDD_spss.zip"
    assert inec_client._period_from_url(url) == (2018, 2018, "carpeta")


@pytest.mark.asyncio
async def test_get_topic_files_does_not_cache_failed_related_pages(httpx_mock):
    bad = _BASE + "endi_desnutricion_bad/"
    httpx_mock.add_response(url=_HUB_URL, html=_hub_page("endi_desnutricion_bad"))
    httpx_mock.add_response(url=bad, status_code=500, content=b"boom")

    with pytest.raises(ValueError, match="endi_desnutricion_bad"):
        await inec_client.get_topic_files(_HUB_URL)

    assert inec_client._topic_files_cache.get(_HUB_URL) is None


@pytest.mark.asyncio
async def test_fetch_categories_sends_project_user_agent(httpx_mock):
    httpx_mock.add_response(
        url=f"{_API_BASE}/categories?per_page=100&page=1",
        json=_CATEGORIES_PAGE_2,
        match_headers={"User-Agent": USER_AGENT},
    )

    categories = await inec_client._fetch_categories()

    assert categories == {200: "Economía Laboral"}


# -- order, body matches and request cap of search_publicaciones -------------


@pytest.mark.asyncio
async def test_search_publicaciones_puts_the_newest_release_first(httpx_mock):
    """ "último IPC" used to return a June 2017 post, whose title had the words."""
    httpx_mock.add_response(
        url=f"{_API_BASE}/categories?per_page=100&page=1", json=[{"id": 5, "name": "Noticias"}]
    )
    reused = _wp_post(4206, "Canasta Familiar Básica – CFBC", "2013-10-08", "IPC y canasta")
    reused["modified"] = "2026-12-14T12:00:00"
    old_news = _wp_post(2690, "En mayo la inflación (IPC) fue de -0,22%", "2013-06-06", "", (5,))
    old_news["modified"] = "2026-12-20T10:00:00"
    _mock_token_search(
        httpx_mock,
        "ipc",
        [
            _wp_post(39902, "INEC publica la inflación de noviembre 2026", "2026-12-13", "El IPC"),
            _wp_post(16200, "Último IPC de junio 2017", "2017-07-06"),
            reused,
            old_news,
        ],
    )

    result = await inec_client.search_publicaciones(query="último IPC")

    # The reused post counts from its last edit; the touched-up news item does not.
    assert [p["id"] for p in result["publicaciones"]] == [4206, 39902, 16200, 2690]
    assert all(p["coincidencia"] == "completa" for p in result["publicaciones"])


@pytest.mark.asyncio
async def test_search_publicaciones_keeps_body_only_matches_in_a_lower_tier(httpx_mock):
    _mock_categories(httpx_mock)
    _mock_token_search(
        httpx_mock,
        "exportaciones",
        [
            _wp_post(2, "Registro Estadístico de Empresas – REEM 2024", "2026-12-01"),
            _wp_post(1, "Productividad y exportaciones", "2018-02-20"),
        ],
    )

    result = await inec_client.search_publicaciones(query="exportaciones")

    assert [(p["id"], p["coincidencia"]) for p in result["publicaciones"]] == [
        (1, "completa"),
        (2, "en_texto"),
    ]
    assert (result["total"], result["total_completas"], result["descartadas"]) == (2, 1, 0)


@pytest.mark.asyncio
async def test_search_publicaciones_bounds_words_and_concurrency(monkeypatch):
    calls = running = peak = 0

    async def fake(path, params, session=None):
        nonlocal calls, running, peak
        if path != "posts":
            return [], {}
        calls += 1
        running += 1
        peak = max(peak, running)
        await asyncio.sleep(0)
        running -= 1
        return [], {"X-WP-TotalPages": "18"}

    monkeypatch.setattr(inec_client, "_get_api_json", fake)
    result = await inec_client.search_publicaciones(
        query=" ".join(f"palabra{n}" for n in range(40))
    )

    assert calls == inec_client._PUB_MAX_TOKENS * 18
    assert peak <= inec_client._PUB_CONCURRENCY
    assert len(result["palabras_ignoradas"]) == 40 - inec_client._PUB_MAX_TOKENS


@pytest.mark.asyncio
async def test_search_inec_publicaciones_text_shows_dates_and_match_kind(httpx_mock):
    from mcp.server.mcpserver import MCPServer

    from tools.search_inec_publicaciones import register_search_inec_publicaciones_tool

    _mock_categories(httpx_mock)
    post = _wp_post(2, "REEM 2024", "2026-12-01")
    post["modified"] = "2026-12-02T10:00:00"
    _mock_token_search(httpx_mock, "exportaciones", [post])
    mcp = MCPServer("test")
    register_search_inec_publicaciones_tool(mcp)
    fn = mcp._tool_manager.get_tool("search_inec_publicaciones").fn

    text = (await fn(query="exportaciones")).content[0].text

    assert "Publicado: 2026-12-01 · Modificado: 2026-12-02" in text
    assert "solo en el texto" in text


# -- periods, links and topic matching ----------------------------------------


@pytest.mark.parametrize(
    ("path", "period"),
    [
        ("espac/2025/Series_historicas_2014-2025_15-5-26.xlsx", (2014, 2025, "nombre")),
        ("2026/abril/200901_202412_REESS_MENSUAL_BDD_DEFINITIVAS.zip", (2009, 2024, "nombre")),
        ("Tabulados_directos/122017_Tabulados de Educacion.xlsx", (2017, 2017, "nombre")),
        ("Evolucion_variables_1950_2010_24_04_2014.pdf", (1950, 2010, "nombre")),
        ("EMPLEO/2026/Plan_de_trabajo.pdf", (2026, 2026, "carpeta")),
        ("Plan_de_trabajo.pdf", (None, None, None)),
    ],
)
def test_period_from_url(path, period):
    url = "https://www.ecuadorencifras.gob.ec/documentos/web-inec/" + path
    assert inec_client._period_from_url(url) == period


def test_upload_folder_is_not_the_period():
    url = "https://www.ecuadorencifras.gob.ec/wp-content/uploads/2013/10/Manual.zip"
    assert inec_client._period_from_url(url) == (None, None, None)


@pytest.mark.asyncio
async def test_year_filter_keeps_ranges_and_declares_what_it_left_out(httpx_mock):
    from mcp.server.mcpserver import MCPServer

    from tools.get_inec_estadistica_files import register_get_inec_estadistica_files_tool

    base = _BASE + "documentos/web-inec/"
    topic_url = _BASE + "registro-empleo-seguridad-social/"
    httpx_mock.add_response(
        url=topic_url,
        html=(
            f'<a href="{base}2026/abril/200901_202412_REESS_BDD.zip">a</a>'
            f'<a href="{base}2026/abril/Guia.pdf">b</a><a href="{base}Plan.pdf">c</a>'
        ),
    )
    mcp = MCPServer("test")
    register_get_inec_estadistica_files_tool(mcp)
    fn = mcp._tool_manager.get_tool("get_inec_estadistica_files").fn

    result = await inec_client.get_topic_files(topic_url, year=2020)
    assert [f["label"] for f in result["archivos"]] == ["200901 202412 REESS BDD"]
    assert result["filtro_anio"] == {
        "anio": 2020,
        "total_pagina": 3,
        "excluidos_sin_anio": 1,
        "excluidos_por_carpeta": 1,
    }
    text = (await fn(url=topic_url, year=2020)).content[0].text
    assert "[ZIP] 2009-2024" in text and "Quedaron fuera 2" in text
    empty = (await fn(url=topic_url, year=2001)).content[0].text
    assert "0 de 3 archivos" in empty and "No se encontraron archivos" not in empty


@pytest.mark.asyncio
async def test_topic_files_include_uploads_and_rar_and_flag_old_pages(httpx_mock):
    topic_url = _BASE + "indice-de-precios-de-la-construccion/"
    httpx_mock.add_response(
        url=topic_url,
        html=(
            f'<a href="{_BASE}wp-content/uploads/2013/10/Índices_Noviembre-2019.zip">a</a>'
            f'<a href="{_BASE}documentos/web-inec/202009_Diccionario.rar">b</a>'
            '<a href="https://www.gobiernoelectronico.gob.ec/wp-content/uploads/A.pdf">c</a>'
        ),
    )

    result = await inec_client.get_topic_files(topic_url)

    assert [(f["format"], f["year"]) for f in result["archivos"]] == [("ZIP", 2019), ("RAR", 2020)]
    assert "2020" in result["aviso"]


@pytest.mark.asyncio
async def test_search_topics_matches_words_aliases_and_flags_frozen_pages(monkeypatch):
    topics = [
        {"nombre": "Empleo, Desempleo y Subempleo", "url": _BASE + "empleo-marzo-2018/"},
        {"nombre": "ENEMDU Mensual", "url": _BASE + "estadisticas-laborales-enemdu/"},
        {
            "nombre": "Comercio internacional y balanza de pagos",
            "url": _BASE + "comercio-internacional-y-balanza-de-pagos/",
        },
        {"nombre": "Cuentas económicas", "url": _BASE + "cuentas-economicas/"},
        {
            "nombre": "Índice de Precios al Consumidor",
            "url": _BASE + "indice-de-precios-al-consumidor/",
        },
    ]

    async def fake():
        return topics

    monkeypatch.setattr(inec_client, "_fetch_topics", fake)

    async def names(query):
        return [t["nombre"] for t in (await inec_client.search_topics(query))["temas"]]

    assert await names("comercio exterior") == ["Comercio internacional y balanza de pagos"]
    assert await names("cuentas nacionales") == ["Cuentas económicas"]
    assert await names("inflación") == ["Índice de Precios al Consumidor"]
    # The live page goes before the one stopped in 2023.
    assert await names("empleo desempleo") == ["ENEMDU Mensual", "Empleo, Desempleo y Subempleo"]
    frozen = (await inec_client.search_topics("subempleo"))["temas"][-1]
    assert "abril de 2023" in frozen["aviso"]
    assert "aviso" not in topics[0]
    assert (
        "search_inec_publicaciones" in (await inec_client.search_topics("volcanes"))["sugerencia"]
    )


@pytest.mark.parametrize(
    ("name", "years"),
    [
        ("Proyecciones_1950-2050.xlsx", (1950, 2050)),
        ("Proyeccion_cantonal_2022-2050.xlsx", (2022, 2050)),
        ("formulario_2050.xlsx", (None, None)),
        ("Series_2014-2025.xlsx", (2014, 2025)),
    ],
)
def test_a_projection_covers_the_years_after_2039(name, years):
    url = f"https://www.ecuadorencifras.gob.ec/documentos/{name}"
    assert inec_client._period_from_url(url)[:2] == years


@pytest.mark.asyncio
async def test_a_topic_page_without_files_or_failures_stays_empty(httpx_mock):
    httpx_mock.add_response(url=_HUB_URL, html="<html><title>Tema</title></html>")

    result = await inec_client.get_topic_files(_HUB_URL)

    assert result["archivos"] == [] and "aviso" not in result


@pytest.mark.asyncio
async def test_a_menu_entry_that_is_a_pdf_is_its_own_file(httpx_mock):
    # No HTTP response is registered: the file is not downloaded.
    url = _BASE + "documentos/web-inec/EMPLEO/202106_Nota_tecnica_ENEMDU.pdf"

    result = await inec_client.get_topic_files(url)

    assert [(f["url"], f["format"], f["year"]) for f in result["archivos"]] == [(url, "PDF", 2021)]


@pytest.mark.asyncio
async def test_search_topics_births_and_short_words(monkeypatch):
    topics = [
        {"nombre": "Justicia y crimen", "url": _BASE + "justicia-y-crimen/"},
        {"nombre": "Estadísticas sectoriales", "url": _BASE + "estadisticas-sectoriales/"},
        {
            "nombre": "Sociedad de la información - TIC",
            "url": _BASE + "sociedad-de-la-informacion/",
        },
        {
            "nombre": "Nacidos Vivos y Defunciones Fetales",
            "url": _BASE + "nacidos-vivos-y-defunciones-fetales/",
        },
        *inec_client._EXTRA_TOPICS,
    ]

    async def fake():
        return topics

    monkeypatch.setattr(inec_client, "_fetch_topics", fake)

    async def names(query):
        return [t["nombre"] for t in (await inec_client.search_topics(query))["temas"]]

    assert await names("TIC") == ["Sociedad de la información - TIC"]
    # The current topic goes before the hand-added 2017 and 2018 pages.
    assert await names("nacimientos") == [
        "Nacidos Vivos y Defunciones Fetales",
        "Nacimientos y defunciones 2017",
        "Nacimientos y defunciones 2018",
    ]
    assert await names("natalidad") == ["Nacidos Vivos y Defunciones Fetales"]
    assert len(await names("")) == len(topics)


# -- REESS: yearly index page and months without a publication ----------------


def _reess_post(pid, slug, title, content=""):
    return {
        **_wp_post(pid, title, "2026-07-29"),
        "link": _BASE + slug + "/",
        "content": {"rendered": content},
    }


def _mock_reess_month(httpx_mock, year, month, status=200):
    for url in inec_client._reess_urls(year, month):
        httpx_mock.add_response(
            method="HEAD",
            url=url,
            status_code=status,
            headers={"Last-Modified": "Mon, 13 Jul 2026 14:03:39 GMT", "Content-Length": "2000"},
        )


def _mock_reess_yearly_page(httpx_mock):
    april = inec_client._REESS_DIR + "2026/abril/04_2026_Boletin_REESS.pdf"
    httpx_mock.add_response(
        url=f"{_API_BASE}/posts?slug=reess-2026",
        json=[
            _reess_post(
                1,
                "reess-2026",
                "Registro de Empleo en la Seguridad Social 2026",
                f'<a href="{_BASE}reess-abril-2026/">Abril</a>',
            )
        ],
    )
    httpx_mock.add_response(
        url=f"{_API_BASE}/posts?slug=reess-abril-2026&per_page=100",
        json=[
            _reess_post(
                2, "reess-abril-2026", "REESS &#8211; abril 2026", f'<a href="{april}">b</a>'
            )
        ],
    )
    _mock_categories(httpx_mock)
    _mock_token_search(httpx_mock, "reess", [_wp_post(2, "REESS &#8211; abril 2026", "2026-07-29")])
    return april


def test_reess_urls_follow_the_inec_names():
    names = [u.rsplit("/", 1)[-1] for u in inec_client._reess_urls(2026, 4)]
    assert names == [
        "04_2026_Boletin_REESS.pdf",
        "04_2026_REESS_Tabulados_Excel.zip",
        "202506_202604_REESS_MENSUAL_BDD_PROVISIONALES.zip",
    ]
    january = [u.rsplit("/", 1)[-1] for u in inec_client._reess_urls(2026, 1)]
    assert {"01_2026_Boletin_REESS.pdf", "1_2026_Boletin_REESS.pdf"} <= set(january)
    assert january[-1] == "202503_202601_REESS_MENSUAL_BDD_PROVISIONALES.zip"


@pytest.mark.asyncio
async def test_yearly_page_lists_linked_files_and_unpublished_months(httpx_mock):
    april = _mock_reess_yearly_page(httpx_mock)
    _mock_reess_month(httpx_mock, 2026, 5)
    _mock_reess_month(httpx_mock, 2026, 6, status=404)

    # The second call must come from the caches: every mock answers only once.
    for _ in range(2):
        result = await inec_client.get_publicacion_files(_BASE + "reess-2026/")

    assert [(f["url"], f["publicacion"]) for f in result["archivos"]] == [
        (april, "REESS – abril 2026")
    ]
    unpublished = result["sin_publicacion"]
    assert [m["periodo"] for m in unpublished["meses"]] == ["mayo de 2026"]
    assert unpublished["meses"][0]["archivos"][0]["ultima_modificacion"] == "2026-07-13"
    assert "aviso" not in unpublished


@pytest.mark.asyncio
async def test_reess_failed_check_is_a_warning_not_a_missing_month(httpx_mock):
    _mock_reess_yearly_page(httpx_mock)
    _mock_reess_month(httpx_mock, 2026, 5)
    _mock_reess_month(httpx_mock, 2026, 6, status=503)

    result = await inec_client.get_publicacion_files(_BASE + "reess-2026/")

    unpublished = result["sin_publicacion"]
    assert [m["mes"] for m in unpublished["meses"]] == [5]
    assert "junio de 2026" in unpublished["aviso"]
    assert "HTTP 503" in unpublished["aviso"]
    assert inec_client._reess_cache.get((2026, 4)) is None


@pytest.mark.asyncio
async def test_search_reess_returns_only_the_unpublished_month_asked_for(httpx_mock):
    published = [_wp_post(2, "REESS – abril 2026", "2026-07-29")]
    _mock_categories(httpx_mock)
    _mock_token_search(httpx_mock, "reess", published)
    _mock_token_search(httpx_mock, "junio", [])
    _mock_reess_month(httpx_mock, 2026, 5)
    _mock_reess_month(httpx_mock, 2026, 6)
    _mock_reess_month(httpx_mock, 2026, 7, status=404)

    result = await inec_client.search_publicaciones(query="REESS junio")

    assert [m["periodo"] for m in result["sin_publicacion"]["meses"]] == ["junio de 2026"]
