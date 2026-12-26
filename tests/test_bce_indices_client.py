import pytest

from helpers.sources import bce_indices_client

_SITEMAP_XML = """<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
<url><loc>https://contenido.bce.fin.ec/boletin-analitico-del-sector-petrolero-indice/</loc><lastmod>2026-07-30T08:29:22-05:00</lastmod></url>
<url><loc>https://contenido.bce.fin.ec/boletin-monetario-semanal-indices/</loc><lastmod>2026-07-21T09:02:48-05:00</lastmod></url>
<url><loc>https://contenido.bce.fin.ec/memoria-anual-indice/</loc><lastmod>2026-07-30T15:56:18-05:00</lastmod></url>
<url><loc>https://contenido.bce.fin.ec/estadisticas-de-coyuntura/</loc><lastmod>2026-07-20T10:00:00-05:00</lastmod></url>
</urlset>
"""

# Trimmed real shape confirmed live on
# contenido.bce.fin.ec/boletin-analitico-del-sector-petrolero-indice/
# (2026-09-01): note the "active" class only on the current year's panel,
# and the .bce-gi-cardtop inner layout.
_GI_PAGE_HTML = """
<html><body>
<div class="bce-gi-title"><span class="dashicons dashicons-calendar-alt"></span><div><h2>Boletín Analítico del Sector Petrolero</h2><p>desc</p></div></div>
<section class="bce-gi bce-gi-trimestral"><div class="bce-gi-tabs"></div><div class="bce-gi-content">
<div class="bce-gi-panel active" data-year="2026"><div class="bce-gi-panelhead"><span class="bce-gi-pill">2026</span></div><div class="bce-gi-cards">
<article class="bce-gi-card"><a href="/documentos/Estadisticas/Hidrocarburos/ASP202601.pdf" target="_self"><div class="bce-gi-cardtop"><strong>1er. Trimestre 2026</strong><span class="bce-gi-open">Abrir</span></div><div class="bce-gi-tags"><span>PDF</span></div></a></article>
<article class="bce-gi-card"><a href="/documentos/Estadisticas/Hidrocarburos/ASP202602.pdf" target="_self"><div class="bce-gi-cardtop"><strong>2do.Trimestre 2026</strong><span class="bce-gi-open">Abrir</span></div><div class="bce-gi-tags"><span>PDF</span></div></a></article>
</div></div>
<div class="bce-gi-panel" data-year="2016"><div class="bce-gi-panelhead"><span class="bce-gi-pill">2016</span></div><div class="bce-gi-cards">
<article class="bce-gi-card"><a href="/documentos/Estadisticas/Hidrocarburos/ASP201603.pdf" target="_self"><div class="bce-gi-cardtop"><strong>1er. Trimestre 2016</strong><span class="bce-gi-open">Abrir</span></div><div class="bce-gi-tags"><span>PDF</span></div></a></article>
</div></div>
</div></section>
</body></html>
"""

# Trimmed real shape confirmed live on
# contenido.bce.fin.ec/boletin-monetario-semanal-indices/ (2026-09-01): the
# active year's panel has a bare closing `>`, every other year's panel
# carries a trailing `hidden` attribute instead.
_GI_WEEKLY_PAGE_HTML = """
<html><body>
<section class="bce-gi-weekly" aria-label="Boletín Monetario Semanal"><h2 class="bce-gi-weekly-title">Boletín Monetario Semanal</h2>
<main class="bce-gi-weekly-content">
<section class="bce-gi-weekly-panel" data-year="2026" ><div class="bce-gi-weekly-panel-head"><div class="panel-year">2026</div></div><div class="bce-gi-weekly-months">
<div class="bce-gi-weekly-month"><button class="bce-gi-weekly-month-btn" type="button"><span class="month-name">Enero</span></button><div class="bce-gi-weekly-month-panel" hidden><a class="bce-gi-weekly-link" href="/documentos/Estadisticas/SectorMonFin/IMS_910_09012026.pdf" target="_self" data-search="910"><span class="week-nro">Nro. 910</span><span class="week-date">9 de enero de 2026</span></a></div></div>
</div></section>
<section class="bce-gi-weekly-panel" data-year="2019" hidden><div class="bce-gi-weekly-panel-head"><div class="panel-year">2019</div></div><div class="bce-gi-weekly-months">
<div class="bce-gi-weekly-month"><button class="bce-gi-weekly-month-btn" type="button"><span class="month-name">Diciembre</span></button><div class="bce-gi-weekly-month-panel" hidden><a class="bce-gi-weekly-link" href="/documentos/Estadisticas/SectorMonFin/IMS_595_27122019.pdf" target="_self" data-search="595"><span class="week-nro">Nro. 595</span><span class="week-date">27 de diciembre de 2019</span></a></div></div>
</div></section>
</main></section>
</body></html>
"""

# Trimmed real shape confirmed live on contenido.bce.fin.ec/estadisticas-de-cemento-indice/
# (2026-09-01): a "month-card" inner layout, different from cardtop above.
_GI_MONTH_CARD_HTML = """
<html><body>
<div class="bce-gi-title"><div><h2>Estadísticas de Cemento</h2></div></div>
<section class="bce-gi bce-gi-mensual"><div class="bce-gi-content">
<div class="bce-gi-panel active" data-year="2026"><div class="bce-gi-cards">
<article class="bce-gi-card bce-gi-month-card"><a href="/documentos/Estadisticas/SectorReal/Previsiones/IndCoyuntura/Cemento/ec202601.html" target="_self"><div class="bce-gi-month-body"><div class="bce-gi-month-heading"><span class="dashicons dashicons-calendar-alt"></span><strong>Enero</strong></div><p class="bce-gi-month-desc">Estadísticas de Cemento Enero 2026</p></div><div class="bce-gi-month-footer"><div class="bce-gi-tags"><span>HTML</span></div></div></a></article>
</div></div>
</div></section>
</body></html>
"""

_NO_WIDGET_HTML = "<html><body><p>Página sin contenido publicado todavía.</p></body></html>"


@pytest.fixture(autouse=True)
def clear_cache():
    bce_indices_client.clear_cache()
    yield
    bce_indices_client.clear_cache()


def test_parse_gi_cards_extracts_years_and_periods():
    titulo, cadencia, items = bce_indices_client._parse_gi_cards(_GI_PAGE_HTML)

    assert titulo == "Boletín Analítico del Sector Petrolero"
    assert cadencia == "trimestral"
    assert len(items) == 3
    assert items[0] == {
        "anio": 2026,
        "periodo": "1er. Trimestre 2026",
        "descripcion": None,
        "fecha": None,
        "fecha_texto": None,
        "url": "https://contenido.bce.fin.ec/documentos/Estadisticas/Hidrocarburos/ASP202601.pdf",
        "formato": "PDF",
    }
    assert items[-1]["anio"] == 2016


def test_parse_gi_cards_handles_month_card_layout():
    titulo, cadencia, items = bce_indices_client._parse_gi_cards(_GI_MONTH_CARD_HTML)

    assert titulo == "Estadísticas de Cemento"
    assert cadencia == "mensual"
    assert len(items) == 1
    assert items[0]["periodo"] == "Enero"
    assert items[0]["descripcion"] == "Estadísticas de Cemento Enero 2026"
    assert items[0]["formato"] == "HTML"


def test_parse_gi_weekly_reads_hidden_and_active_year_panels():
    titulo, items = bce_indices_client._parse_gi_weekly(_GI_WEEKLY_PAGE_HTML)

    assert titulo == "Boletín Monetario Semanal"
    assert len(items) == 2
    assert items[0] == {
        "anio": 2026,
        "periodo": "Nro. 910",
        "descripcion": None,
        "fecha": "2026-01-09",
        "fecha_texto": "9 de enero de 2026",
        "url": "https://contenido.bce.fin.ec/documentos/Estadisticas/SectorMonFin/IMS_910_09012026.pdf",
        "formato": "PDF",
    }
    assert items[1]["anio"] == 2019
    assert items[1]["fecha"] == "2019-12-27"


def test_parse_pagina_returns_none_without_a_recognized_widget():
    assert bce_indices_client._parse_pagina("https://x/", _NO_WIDGET_HTML) is None


def test_parse_pagina_reads_the_annual_list_widget():
    # Shape seen on contenido.bce.fin.ec/inclusion-financiera-informacion-anual-indice/
    # (2026-12-26); the tag says "WEB" for a RAR, so the format comes from the URL.
    html = """
    <section class="bce-gi-annual-compact" aria-label="Información Anual"><div class="bce-gi-annual-top">
    <div class="bce-gi-annual-title"><span></span><div><h2>Información Anual</h2></div></div></div>
    <article class="bce-gi-annual-card"><div class="bce-gi-annual-card-year"><span></span><h3>2025</h3></div>
    <p>Boletín No. 11 &#8211; Año 2025</p><span class="bce-gi-annual-file">ZIP</span>
    <a class="bce-gi-annual-open" href="/home1/economia/tasas/IV2025.zip">Abrir</a></article>
    <article class="bce-gi-annual-card"><div class="bce-gi-annual-card-year"><span></span><h3>2015</h3></div>
    <p>Boletín No. 1 - Año 2015</p><span class="bce-gi-annual-file">WEB</span>
    <a class="bce-gi-annual-open" href="/home1/economia/tasas/IncFin2015.rar">Abrir</a></article>
    </section>"""

    page = bce_indices_client._parse_pagina("https://contenido.bce.fin.ec/anual-indice/", html)

    assert (page["titulo"], page["cadencia"], page["rango_anios"]) == (
        "Información Anual",
        "anual",
        [2015, 2025],
    )
    assert [(a["periodo"], a["formato"]) for a in page["archivos"]] == [
        ("Boletín No. 11 – Año 2025", "ZIP"),
        ("Boletín No. 1 - Año 2015", "RAR"),
    ]


@pytest.mark.asyncio
async def test_fetch_catalog_discovers_from_sitemap_and_skips_pages_without_widget(
    httpx_mock,
):
    httpx_mock.add_response(url=bce_indices_client._SITEMAP_URL, html=_SITEMAP_XML)
    httpx_mock.add_response(
        url="https://contenido.bce.fin.ec/boletin-analitico-del-sector-petrolero-indice/",
        html=_GI_PAGE_HTML,
    )
    httpx_mock.add_response(
        url="https://contenido.bce.fin.ec/boletin-monetario-semanal-indices/",
        html=_GI_WEEKLY_PAGE_HTML,
    )
    httpx_mock.add_response(
        url="https://contenido.bce.fin.ec/memoria-anual-indice/", html=_NO_WIDGET_HTML
    )

    catalog, paginas_fallidas = await bce_indices_client._fetch_catalog()

    assert paginas_fallidas == []
    # estadisticas-de-coyuntura/ doesn't match the -indice(s) slug filter, so
    # it's never fetched; memoria-anual-indice/ is fetched but has no widget.
    ids = {e["pagina_id"] for e in catalog}
    assert ids == {
        "boletin-analitico-del-sector-petrolero-indice",
        "boletin-monetario-semanal-indices",
    }
    petroleo = next(
        e for e in catalog if e["pagina_id"] == "boletin-analitico-del-sector-petrolero-indice"
    )
    assert petroleo["cadencia"] == "trimestral"
    assert petroleo["total_archivos"] == 3
    assert petroleo["rango_anios"] == [2016, 2026]
    assert petroleo["actualizado_sitemap"] == "2026-07-30T08:29:22-05:00"


@pytest.mark.asyncio
async def test_search_indices_filters_and_omits_archivos(httpx_mock):
    httpx_mock.add_response(url=bce_indices_client._SITEMAP_URL, html=_SITEMAP_XML)
    httpx_mock.add_response(
        url="https://contenido.bce.fin.ec/boletin-analitico-del-sector-petrolero-indice/",
        html=_GI_PAGE_HTML,
    )
    httpx_mock.add_response(
        url="https://contenido.bce.fin.ec/boletin-monetario-semanal-indices/",
        html=_GI_WEEKLY_PAGE_HTML,
    )
    httpx_mock.add_response(
        url="https://contenido.bce.fin.ec/memoria-anual-indice/", html=_NO_WIDGET_HTML
    )

    result = await bce_indices_client.search_indices(query="petrolero")

    assert result["total"] == 1
    assert result["total_paginas"] == 2
    entry = result["paginas"][0]
    assert entry["pagina_id"] == "boletin-analitico-del-sector-petrolero-indice"
    assert "archivos" not in entry


@pytest.mark.asyncio
async def test_get_archivo_filters_by_year_and_caps_results(httpx_mock):
    httpx_mock.add_response(url=bce_indices_client._SITEMAP_URL, html=_SITEMAP_XML)
    httpx_mock.add_response(
        url="https://contenido.bce.fin.ec/boletin-analitico-del-sector-petrolero-indice/",
        html=_GI_PAGE_HTML,
    )
    httpx_mock.add_response(
        url="https://contenido.bce.fin.ec/boletin-monetario-semanal-indices/",
        html=_GI_WEEKLY_PAGE_HTML,
    )
    httpx_mock.add_response(
        url="https://contenido.bce.fin.ec/memoria-anual-indice/", html=_NO_WIDGET_HTML
    )

    all_years = await bce_indices_client.get_archivo(
        "boletin-analitico-del-sector-petrolero-indice"
    )
    assert all_years["total_archivos"] == 3
    assert all_years["archivos_mostrados"] == 3
    assert all_years["truncado"] is False

    only_2016 = await bce_indices_client.get_archivo(
        "boletin-analitico-del-sector-petrolero-indice", anio=2016
    )
    assert only_2016["total_archivos"] == 1
    assert only_2016["archivos"][0]["periodo"] == "1er. Trimestre 2016"

    capped = await bce_indices_client.get_archivo(
        "boletin-analitico-del-sector-petrolero-indice", max_archivos=1
    )
    assert capped["archivos_mostrados"] == 1
    assert capped["truncado"] is True


@pytest.mark.asyncio
async def test_get_archivo_raises_for_unknown_pagina_id(httpx_mock):
    httpx_mock.add_response(url=bce_indices_client._SITEMAP_URL, html=_SITEMAP_XML)
    httpx_mock.add_response(
        url="https://contenido.bce.fin.ec/boletin-analitico-del-sector-petrolero-indice/",
        html=_GI_PAGE_HTML,
    )
    httpx_mock.add_response(
        url="https://contenido.bce.fin.ec/boletin-monetario-semanal-indices/",
        html=_GI_WEEKLY_PAGE_HTML,
    )
    httpx_mock.add_response(
        url="https://contenido.bce.fin.ec/memoria-anual-indice/", html=_NO_WIDGET_HTML
    )

    with pytest.raises(ValueError, match="no encontrada"):
        await bce_indices_client.get_archivo("no-existe")


@pytest.mark.asyncio
async def test_empty_catalog_is_not_cached(httpx_mock):
    httpx_mock.add_response(url=bce_indices_client._SITEMAP_URL, html=_SITEMAP_XML)
    httpx_mock.add_response(
        url="https://contenido.bce.fin.ec/boletin-analitico-del-sector-petrolero-indice/",
        html=_NO_WIDGET_HTML,
    )
    httpx_mock.add_response(
        url="https://contenido.bce.fin.ec/boletin-monetario-semanal-indices/",
        html=_NO_WIDGET_HTML,
    )
    httpx_mock.add_response(
        url="https://contenido.bce.fin.ec/memoria-anual-indice/", html=_NO_WIDGET_HTML
    )
    httpx_mock.add_response(url=bce_indices_client._SITEMAP_URL, html=_SITEMAP_XML)
    httpx_mock.add_response(
        url="https://contenido.bce.fin.ec/boletin-analitico-del-sector-petrolero-indice/",
        html=_GI_PAGE_HTML,
    )
    httpx_mock.add_response(
        url="https://contenido.bce.fin.ec/boletin-monetario-semanal-indices/",
        html=_GI_WEEKLY_PAGE_HTML,
    )
    httpx_mock.add_response(
        url="https://contenido.bce.fin.ec/memoria-anual-indice/", html=_NO_WIDGET_HTML
    )

    first = await bce_indices_client.search_indices()
    assert first["total_paginas"] == 0

    second = await bce_indices_client.search_indices()
    assert second["total_paginas"] == 2


@pytest.mark.asyncio
async def test_discover_paginas_includes_hand_verified_extra_slugs(monkeypatch, httpx_mock):
    # These pages render the same widget but their slug doesn't end in
    # "-indice(s)" -- confirmed live 2026-09-09 (see _EXTRA_SLUGS docstring).
    monkeypatch.setattr(bce_indices_client, "_EXTRA_SLUGS", ("cifras-economicas-del-ecuador",))
    sitemap_with_extra = _SITEMAP_XML.replace(
        "</urlset>",
        "<url><loc>https://contenido.bce.fin.ec/cifras-economicas-del-ecuador/</loc>"
        "<lastmod>2026-08-01T00:00:00-05:00</lastmod></url>\n</urlset>",
    )
    httpx_mock.add_response(url=bce_indices_client._SITEMAP_URL, html=sitemap_with_extra)

    candidatos = await bce_indices_client._discover_paginas()

    urls = {c["url"] for c in candidatos}
    assert "https://contenido.bce.fin.ec/cifras-economicas-del-ecuador/" in urls


@pytest.mark.asyncio
async def test_discover_paginas_skips_extra_slug_absent_from_sitemap(monkeypatch, httpx_mock):
    monkeypatch.setattr(bce_indices_client, "_EXTRA_SLUGS", ("no-existe-todavia",))
    httpx_mock.add_response(url=bce_indices_client._SITEMAP_URL, html=_SITEMAP_XML)

    candidatos = await bce_indices_client._discover_paginas()

    assert not any("no-existe-todavia" in c["url"] for c in candidatos)


@pytest.mark.asyncio
async def test_failed_page_is_reported_and_partial_catalog_is_not_cached(httpx_mock):
    weekly_url = "https://contenido.bce.fin.ec/boletin-monetario-semanal-indices/"
    petroleo_url = "https://contenido.bce.fin.ec/boletin-analitico-del-sector-petrolero-indice/"
    memoria_url = "https://contenido.bce.fin.ec/memoria-anual-indice/"
    httpx_mock.add_response(url=bce_indices_client._SITEMAP_URL, html=_SITEMAP_XML)
    httpx_mock.add_exception(url=petroleo_url, exception=Exception("boom"))
    httpx_mock.add_response(url=weekly_url, html=_GI_WEEKLY_PAGE_HTML)
    httpx_mock.add_response(url=memoria_url, html=_NO_WIDGET_HTML)
    httpx_mock.add_response(url=bce_indices_client._SITEMAP_URL, html=_SITEMAP_XML)
    httpx_mock.add_response(url=petroleo_url, html=_GI_PAGE_HTML)
    httpx_mock.add_response(url=weekly_url, html=_GI_WEEKLY_PAGE_HTML)
    httpx_mock.add_response(url=memoria_url, html=_NO_WIDGET_HTML)

    first = await bce_indices_client.search_indices()
    assert first["total_paginas"] == 1
    assert first["paginas_fallidas"] == [petroleo_url]

    # The partial catalog was not cached, so the second call re-fetches and
    # now finds the page that failed before.
    second = await bce_indices_client.search_indices()
    assert second["total_paginas"] == 2
    assert second["paginas_fallidas"] == []


@pytest.mark.asyncio
async def test_get_archivo_not_found_mentions_incomplete_catalog(httpx_mock):
    httpx_mock.add_response(url=bce_indices_client._SITEMAP_URL, html=_SITEMAP_XML)
    httpx_mock.add_exception(
        url="https://contenido.bce.fin.ec/boletin-analitico-del-sector-petrolero-indice/",
        exception=Exception("boom"),
    )
    httpx_mock.add_response(
        url="https://contenido.bce.fin.ec/boletin-monetario-semanal-indices/",
        html=_GI_WEEKLY_PAGE_HTML,
    )
    httpx_mock.add_response(
        url="https://contenido.bce.fin.ec/memoria-anual-indice/", html=_NO_WIDGET_HTML
    )

    with pytest.raises(ValueError, match="catálogo quedó incompleto"):
        await bce_indices_client.get_archivo("boletin-analitico-del-sector-petrolero-indice")


async def test_get_archivo_returns_latest_period_first(monkeypatch):
    """The live pages list 2026 first, but its quarters from the 1st on."""
    archivos = [
        {"anio": anio, "periodo": f"{q} Trimestre", "url": f"https://x/{anio}-{q}"}
        for anio, quarters in ((2026, ("1er.", "2do.", "3er.")), (2025, ("1er.", "2do.")))
        for q in quarters
    ]
    entry = {"pagina_id": "p", "archivos": archivos}

    async def fake_catalog():
        return [entry], []

    monkeypatch.setattr(bce_indices_client, "_fetch_catalog", fake_catalog)
    monkeypatch.setattr(bce_indices_client, "_resumen", lambda e: {"pagina_id": e["pagina_id"]})

    result = await bce_indices_client.get_archivo("p", max_archivos=4)

    assert [(a["anio"], a["periodo"][:3]) for a in result["archivos"]] == [
        (2026, "3er"),
        (2026, "2do"),
        (2026, "1er"),
        (2025, "2do"),
    ]
    assert archivos[0]["periodo"] == "1er. Trimestre"  # cached list untouched


@pytest.mark.asyncio
async def test_rejected_sitemap_is_an_error(httpx_mock):
    httpx_mock.add_response(
        url=bce_indices_client._SITEMAP_URL,
        html="<html><body>Por políticas de seguridad del BCE el requerimiento de despliegue "
        "del url fue rechazado.</body></html>",
    )

    with pytest.raises(ValueError, match="política de seguridad"):
        await bce_indices_client.search_indices()


@pytest.mark.asyncio
async def test_catalog_with_no_recognized_page_is_reported(monkeypatch, httpx_mock):
    url = "https://contenido.bce.fin.ec/memoria-anual-indice/"

    async def one_page():
        return [{"url": url, "lastmod": ""}]

    monkeypatch.setattr(bce_indices_client, "_discover_paginas", one_page)
    httpx_mock.add_response(url=url, html=_NO_WIDGET_HTML)
    httpx_mock.add_exception(url=url, exception=Exception("boom"))

    unknown = await bce_indices_client.search_indices()
    assert unknown["paginas_fallidas"] == [bce_indices_client._SITEMAP_URL]

    with pytest.raises(ValueError, match="No se pudo leer ninguna página"):
        await bce_indices_client.search_indices()
