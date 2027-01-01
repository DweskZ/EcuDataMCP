import pytest

from helpers.sources import snai_client as snai
from tools import search_archivos as sa

# Trimmed from the live page on 2027-01-01.
_UP = "https://www.atencionintegral.gob.ec/wp-content/uploads"
_DEAD = "https://formularios.atencionintegral.gob.ec/wp-content/uploads"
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
<ul class="uk-subnav uk-subnav-pill" data-uk-switcher="{{connect:'#wk-0ec'}}">
        <li><a href="">Indicadores PND 2025 - 2029</a></li>
        <li><a href="">Indicadores PND 2023 - 2025</a></li>
        <li><a href="">Indicadores PND 2021 - 2025</a></li>
        <li><a href="">Indicador ODS 16.3.2</a></li>
</ul>
<ul id="wk-0ec" class="uk-switcher">
    <li><div class="uk-panel">
    <h3 class="uk-accordion-title">Datos 2025</h3>
    <ul><li><a href="{_UP}/2026/04/anual.xls">Anual</a></li></ul>
    </div></li>
    <li><div class="uk-panel">
    <h3 class="uk-accordion-title">Datos 2025</h3>
    <ul><li><a href="{_UP}/2026/04/anual.xls">Anual</a></li></ul>
    <h3 class="uk-accordion-title">Datos 2024</h3>
    <ul><li><a href="{_DEAD}/2025/01/Anual-2024.rar">Anual</a></li></ul>
    </div></li>
    <li><div class="uk-panel">
    <h3 class="uk-accordion-title">Datos 2023</h3>
    <ul><li><a href="{_DEAD}/2025/01/Anual-2.rar">Anual</a></li></ul>
    <h3 class="uk-accordion-title">Fichas de Metas firmadas</h3>
    <p><a class="uk-button" href="{_UP}/2022/08/Fichas-de-Metas-firmadas.zip">Descargar Documento</a></p>
    </div></li>
    <li><div class="uk-panel">
    <p><a href="{_UP}/2026/02/Indicador-ODS-16.3.2.xlsx">Descargar Documento</a></p>
    </div></li>
</ul>
"""


def setup_function():
    snai._cache.clear()


def test_year_comes_from_the_tab():
    items = snai.parse_reportes(_PAGE)

    assert [(i["anio"], i["periodo"]) for i in items] == [
        (2026, "Noviembre"),
        (2026, "Octubre"),
        (2017, "Enero - Diciembre"),
    ]
    assert items[-1]["url"] == f"{_UP}/2022/02/Resumen-PPL-2017-27dic2017.xlsx"


def test_indicator_files_skip_repeats_and_replace_dead_rar_links():
    items = snai.parse_indicadores(_PAGE)

    assert [(i["titulo"], i["formato"], i["tipo"]) for i in items] == [
        ("Indicadores PND 2025 - 2029, Datos 2025, Anual", "XLS", "indicador"),
        ("Indicadores PND 2023 - 2025, Datos 2024, Anual", "ZIP", "indicador"),
        ("Indicadores PND 2021 - 2025, Datos 2023, Anual", "ZIP", "indicador"),
        (
            "Indicadores PND 2021 - 2025, Fichas de Metas firmadas",
            "ZIP",
            "ficha_indicador",
        ),
        ("Indicador ODS 16.3.2", "XLSX", "indicador"),
    ]
    assert items[1]["url"] == f"{_UP}/2025/01/Anual-2024.zip"
    assert items[2]["url"] == f"{_UP}/2024/04/Anual.zip"
    assert "no resuelve" in items[1]["nota"]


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
