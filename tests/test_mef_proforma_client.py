import re

import pytest
from pytest_httpx import HTTPXMock

from helpers.sources import mef_proforma_client as client

_SITE = "https://www.economicoproductivo.gob.ec"
_DOWNLOAD = "wp-content/plugins/download-monitor/download.php"

_INDEX = """
<table><tr><td><a href="https://www.economicoproductivo.gob.ec/proforma-b/">Proforma 2031
(30 de octubre de 2030)</a></td>
<td><a href="https://www.finanzas.gob.ec/ano-2030/">2030&nbsp;(15 de enero 2030)</a><br>
<a href="http://www.finanzas.gob.ec/proforma-a/">2030 (22 de agosto 2030)</a></td></tr></table>
"""

# Shortened from the live layout: a letter left out of a link, a link the page
# itself broke, and rows that alternate between sections.
_PROFORMA = f"""
<p><a href="{_SITE}/{_DOWNLOAD}?id=1">Oficio de recepción</a></p>
<table class="t"><tbody><tr><td colspan="3">PROFORMA</td></tr>
<tr><td><p><strong>INGRESOS</strong></p></td><td><strong>GASTOS</strong></td>
<td><p>PROFORMA</p><p>(CUENTA AHORRO)</p></td></tr>
<tr><td valign="top"><ul><li><a data-id="x" href="http://www.finanzas.gob.ec/{_DOWNLOAD}?id=2">Por
Entidad</a></li></ul></td><td><a href="{_SITE}/{_DOWNLOAD}?id=3">Por Entidad</a></td><td></td></tr>
<tr><td><a href="{_SITE}/{_DOWNLOAD}?id=4">Por Consejo Sectoria</a>l</td>
<td><a href="http://15  CN_Por Grupo.pdf">Por Grupo</a><a href="{_SITE}/{_DOWNLOAD}?id=9"></a></td>
<td><a href="{_SITE}/{_DOWNLOAD}?id=5">Consolidado</a></td></tr></tbody></table>
"""
_PRORROGADO = '<ul><li><a href="x.pdf">Informe del Presupuesto Prorrogado 2030</a></li></ul>'


@pytest.fixture(autouse=True)
def _clear_cache():
    client._cache.clear()


def _mock_posts(httpx_mock: HTTPXMock, **contents: str) -> None:
    httpx_mock.add_response(
        url=re.compile(re.escape(client._POSTS_URL)),
        json=[
            {"slug": slug.replace("_", "-"), "content": {"rendered": content}}
            for slug, content in contents.items()
        ],
    )


def test_parse_documentos_takes_the_section_from_the_column():
    base = f"{_SITE}/{_DOWNLOAD}?id="
    documentos = client.parse_documentos(_PROFORMA)
    assert [(d["seccion"], d["titulo"], d["url"]) for d in documentos] == [
        (None, "Oficio de recepción", base + "1"),
        ("INGRESOS", "Por Entidad", base + "2"),
        ("INGRESOS", "Por Consejo Sectorial", base + "4"),
        ("GASTOS", "Por Entidad", base + "3"),
        ("GASTOS", "Por Grupo", None),
        ("PROFORMA (CUENTA AHORRO)", "Consolidado", base + "5"),
    ]


async def test_year_with_extended_budget_lists_only_the_proforma(httpx_mock: HTTPXMock):
    _mock_posts(httpx_mock, proforma_enviada=_INDEX)
    _mock_posts(httpx_mock, proforma_a=_PROFORMA, ano_2030=_PRORROGADO)

    result = await client.get_proforma(2030, "gastos por entidad")

    assert [(a["seccion"], a["envio"]) for a in result["archivos"]] == [
        ("GASTOS", "2030 (22 de agosto 2030)")
    ]
    assert result["envios"][0]["documentos"] == 6
    assert result["presupuesto_prorrogado"] == [
        {"envio": "2030 (15 de enero 2030)", "url": f"{_SITE}/ano-2030/"}
    ]


async def test_default_is_newest_year_and_a_page_without_table_fails(httpx_mock: HTTPXMock):
    _mock_posts(httpx_mock, proforma_enviada=_INDEX)
    _mock_posts(httpx_mock, proforma_b="<p>En mantenimiento</p>")

    with pytest.raises(ValueError, match="proforma-b/ no tiene la tabla"):
        await client.get_proforma()
    with pytest.raises(ValueError, match="Años disponibles: 2030, 2031"):
        await client.get_proforma(2005)


async def test_missing_post_fails(httpx_mock: HTTPXMock):
    _mock_posts(httpx_mock)
    with pytest.raises(ValueError, match="no devolvió la página proforma-enviada"):
        await client.get_proforma()
