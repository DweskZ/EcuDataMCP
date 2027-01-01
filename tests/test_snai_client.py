import pytest

from helpers.sources import snai_client as snai
from tools import search_archivos as sa

# Trimmed from the live page on 2027-01-01.
_UP = "https://www.atencionintegral.gob.ec/wp-content/uploads"
_PAGE = f"""
<ul class="uk-subnav uk-subnav-pill uk-flex-center" data-uk-switcher="{{connect:'#wk-77b'}}">
        <li><a href="">2026</a></li>
        <li><a href="">2017</a></li>
</ul>
<ul id="wk-77b" class="uk-switcher">
    <li><div class="uk-panel">
    <h3 class="uk-accordion-title">Noviembre</h3>
    <p><a class="uk-button" href="{_UP}/2026/12/Reporte-mensual-PPL-NOVIEMBRE-2026-11.xlsx">Descargar Documento</a></p>
    <h3 class="uk-accordion-title">Octubre</h3>
    <p><a class="uk-button" href="{_UP}/2026/11/Reporte-mensual-PPL-OCTUBRE-2026-10-2.xlsx">Descargar Documento</a></p>
    </div></li>
    <li><div class="uk-panel">
    <p><a class="uk-button" href="{_UP}/2022/02/Resumen-PPL-2017-27dic2017.xlsx">Enero - Diciembre</a></p>
    </div></li>
</ul>
<h2>Indicadores</h2>
<ul class="uk-subnav uk-subnav-pill" data-uk-switcher="{{connect:'#wk-bb0'}}">
        <li><a href="">Indicador ODS 16.3.2</a></li>
</ul>
<ul id="wk-bb0" class="uk-switcher"><li><div class="uk-panel">
    <p><a href="{_UP}/2026/02/Indicador-ODS-16.3.2.xlsx">Descargar Documento</a></p>
</div></li></ul>
"""


def setup_function():
    snai._cache.clear()


def test_year_comes_from_the_tab_and_indicators_are_left_out():
    items = snai.parse_reportes(_PAGE)

    assert [(i["anio"], i["periodo"]) for i in items] == [
        (2026, "Noviembre"),
        (2026, "Octubre"),
        (2017, "Enero - Diciembre"),
    ]
    assert items[-1]["url"] == f"{_UP}/2022/02/Resumen-PPL-2017-27dic2017.xlsx"


async def test_search_archivos_filters_by_month_and_year(httpx_mock):
    httpx_mock.add_response(url=snai._URL, text=_PAGE)

    result = await sa._search("snai", "octubre 2026", limit=10, offset=0)

    assert [a["titulo"] for a in result["archivos"]] == [
        "Personas privadas de libertad (PPL), Octubre 2026"
    ]
    assert result["url_fuente"] == snai._URL


async def test_a_changed_page_is_an_error_not_an_empty_catalog(httpx_mock):
    httpx_mock.add_response(url=snai._URL, text="<html>mantenimiento</html>")

    with pytest.raises(ValueError):
        await snai.search_archivos()
