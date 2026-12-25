import pytest

from helpers.sources import eeasa_estadisticas_client as client

# Trimmed from the live page (2026-12-25), with 2022 to 2010 removed.
_HTML = """
<table><thead><tr><th>ARCHIVO</th><th>TAMAÑO</th><th>ENLACE</th></tr></thead><tbody>
<tr><td class="has-text-align-center" data-align="center">Estadística Anual 2024</td>
<td data-align="center">2.094 KB</td><td data-align="center">
<a href="https://www.eeasa.com.ec/content/uploads/2025/06/Inf-Anual-2024.pdf" target="_blank">Descargar</a></td></tr>
<tr><td data-align="center">Estadística Anual 2023</td><td>2.055 KB</td>
<td><a href="https://www.eeasa.com.ec/content/uploads/2024/03/Inf-Anual-2023_1.pdf">Descargar</a></td></tr>
<tr><td>Estadística Anual 2009</td><td>736.0 KB</td>
<td><a href="https://www.eeasa.com.ec/content/uploads/2020/07/Estadística-Anual-2009.xls">Descargar</a></td></tr>
</tbody></table>
<a href="https://www.eeasa.com.ec/content/uploads/2024/08/4_FORMULARIO-DE-DERECHOS-ARCO.pdf">Formulario</a>
"""


@pytest.fixture(autouse=True)
def clear_cache():
    client._cache.clear()
    yield
    client._cache.clear()


async def test_lists_yearly_files_and_states_last_year_and_gaps(httpx_mock):
    httpx_mock.add_response(url=client._URL, html=_HTML)
    result = await client.get_seccion_archivos("estadistica_anual")
    assert [(a["anio"], a["formato"]) for a in result["archivos"]] == [
        (2024, "PDF"),
        (2023, "PDF"),
        (2009, "XLS"),
    ]
    assert result["archivos"][0]["tamano"] == "2.094 KB"
    assert "Último año publicado: 2024." in result["descripcion"]
    assert "Años sin archivo: 2010, 2011" in result["descripcion"]


async def test_page_without_the_table_is_an_error_and_is_not_cached(httpx_mock):
    httpx_mock.add_response(url=client._URL, html="<h1>Mantenimiento</h1>")
    httpx_mock.add_response(url=client._URL, html=_HTML)
    with pytest.raises(ValueError, match="no trae la tabla"):
        await client.get_seccion_archivos("estadistica_anual")
    assert len((await client.get_seccion_archivos("estadistica_anual"))["archivos"]) == 3


async def test_unknown_section():
    with pytest.raises(ValueError, match="estadistica_anual"):
        await client.get_seccion_archivos("otra")
