import html
import json
import re
from datetime import date

import httpx
import pytest

from helpers.sources import epmmop_client as epm
from tools import search_archivos as sa

_UP = "https://epmmop.quito.gob.ec/wp-content/uploads"


def _row(group: str, formato: str, topic: str, title: str, name: str) -> str:
    return (
        f'<tr data-group="{group}" data-format="{formato}" data-search="{topic} {title}">'
        f'<td><a class="doc-title" href="{_UP}/{name}">{title}</a></td></tr>'
    )


# Titles as the 2023 and 2024 pages carried them on 2026-12-23.
_TABLE = "".join(
    [
        _row("Agosto", "PDF", "Artículo 7", "Literal g) Presupuesto de la Institución", "g.pdf"),
        _row("Agosto", "PDF", "Artículo 7", "Literal c) Remuneración mensual", "c.pdf"),
        _row("Diciembre", "CSV", "6. Presupuesto de la institución", "Conjunto de datos", "6d.csv"),
        _row(
            "Diciembre",
            "CSV",
            "6. Presupuesto de la institución",
            "Dirccionario de datos",
            "6x.csv",
        ),
        _row("Diciembre", "CSV", "8. Procesos de contratación pública", "Medadatos", "8m.csv"),
        _row("Diciembre", "CSV", "3. Remuneraciones", "Conjunto de datos", "3.csv"),
        '<tr data-group="Diciembre" data-format="CSV" data-search="6. Presupuesto"><td></td></tr>',
    ]
)
_REQUEST = {"pagination": {"current": 1, "limit": 3}, "search": "", "selectedFolder": ["abc=="]}
_TOPIC_PAGE = (
    f'<div class="njt-fbdl" data-json="{html.escape(json.dumps({"request": _REQUEST}))}"></div>'
)


def _index(*links: str) -> str:
    return "".join(f'<a href="https://epmmop.quito.gob.ec/{link}/">x</a>' for link in links)


def _library(*titles: str) -> dict:
    return {"files": [{"title": t, "type": "csv", "url": f"{_UP}/{t}.csv"} for t in titles]}


@pytest.fixture(autouse=True)
def _fresh(monkeypatch):
    epm._cache.clear()
    monkeypatch.setattr(epm, "_today", lambda: date(2026, 12, 23))


def test_table_keeps_only_the_listed_topics():
    items = epm.parse_table(_TABLE, 2023)

    assert [(a["categoria"], a["tipo"], a["periodo"]) for a in items] == [
        ("presupuesto", "documento", "2023-08"),
        ("presupuesto", "datos", "2023-12"),
        ("presupuesto", "diccionario", "2023-12"),
        ("contratacion", "metadatos", "2023-12"),
    ]


async def test_year_before_2025_reads_one_table(httpx_mock):
    httpx_mock.add_response(url=f"{epm._SITE}/transparencia-2023/", text=_TABLE)

    result = await sa._search("epmmop", "presupuesto 2023 datos", limit=10, offset=0)

    assert [a["url"] for a in result["archivos"]] == [f"{_UP}/6d.csv"]


async def test_month_linked_without_its_year_is_found(httpx_mock):
    # The 2025 index links July as /lotaip-julio/.
    httpx_mock.add_response(
        url=f"{epm._SITE}/transparencia-2025/", text=_index("lotaip-julio", "lotaip-junio-2025")
    )
    httpx_mock.add_response(
        url=f"{epm._SITE}/6-presupuesto-de-la-institucion-julio-2025/", text=_TOPIC_PAGE
    )
    httpx_mock.add_response(
        url=epm._LIBRARY_URL,
        method="POST",
        json=_library("metadatos_6_31julio2025", "conjunto de datos_6_31julio2025"),
    )

    result = await epm.search_archivos("presupuesto julio 2025")

    assert [(a["tipo"], a["periodo"]) for a in result["archivos"]] == [
        ("datos", "2025-07"),
        ("metadatos", "2025-07"),
    ]
    # The page's own request goes back with only its page size changed.
    sent = json.loads(httpx_mock.get_requests(method="POST")[0].content)
    assert sent == {**_REQUEST, "pagination": {"current": 1, "limit": 100}}


async def test_no_year_reads_the_newest_pages_and_says_what_it_left_out(httpx_mock):
    httpx_mock.add_response(
        url=f"{epm._SITE}/transparencia-2026/",
        text=_index("lotaip-septiembre-2026", "lotaip-octubre-2026", "lotaip-noviembre-2026"),
    )
    httpx_mock.add_response(
        url=re.compile(r".*-(octubre|noviembre)-2026/"), text=_TOPIC_PAGE, is_reusable=True
    )
    httpx_mock.add_response(
        url=epm._LIBRARY_URL, method="POST", json=_library("conjunto de datos"), is_reusable=True
    )

    result = await epm.search_archivos()

    assert {a["periodo"] for a in result["archivos"]} == {"2026-10", "2026-11"}
    assert "se busca solo en 2026" in result["nota"]
    assert "quedaron 7 sin leer" in result["nota"]


async def test_january_falls_back_to_the_previous_year(httpx_mock, monkeypatch):
    monkeypatch.setattr(epm, "_today", lambda: date(2024, 1, 5))
    httpx_mock.add_response(url=f"{epm._SITE}/transparencia-2024/", status_code=404)
    httpx_mock.add_response(url=f"{epm._SITE}/transparencia-2023/", text=_TABLE)

    result = await epm.search_archivos("contratacion")

    assert [a["anio"] for a in result["archivos"]] == [2023]


async def test_one_failed_page_is_reported_and_all_failed_raises(httpx_mock):
    httpx_mock.add_response(url=f"{epm._SITE}/transparencia-2023/", text=_TABLE)
    httpx_mock.add_exception(
        httpx.ConnectError("down"), url=f"{epm._SITE}/transparencia-2022/", is_reusable=True
    )

    result = await epm.search_archivos("presupuesto 2022 2023")

    assert result["archivos"]
    assert "la lista está incompleta" in result["nota"]
    with pytest.raises(httpx.ConnectError, match="fuera de Ecuador"):
        await epm.search_archivos("presupuesto 2022")


_MAINTENANCE = "<html><body>Sitio en mantenimiento.</body></html>"


@pytest.mark.parametrize("query", ["presupuesto 2023", "presupuesto 2025", "presupuesto 2026", ""])
async def test_a_maintenance_page_is_an_error_not_an_empty_list(httpx_mock, query):
    httpx_mock.add_response(text=_MAINTENANCE, is_reusable=True)

    with pytest.raises(ValueError, match="no trae la lista de archivos"):
        await epm.search_archivos(query)


async def test_a_topic_page_without_its_library_is_reported(httpx_mock):
    httpx_mock.add_response(
        url=f"{epm._SITE}/transparencia-2026/", text=_index("lotaip-noviembre-2026")
    )
    httpx_mock.add_response(url=re.compile(r".*/6-presupuesto.*"), text=_MAINTENANCE)
    httpx_mock.add_response(url=re.compile(r".*/8-procesos.*"), text=_TOPIC_PAGE)
    httpx_mock.add_response(url=epm._LIBRARY_URL, method="POST", json=_library("conjunto de datos"))

    result = await epm.search_archivos("presupuesto contratacion noviembre 2026")

    assert [a["categoria"] for a in result["archivos"]] == ["contratacion"]
    assert "la lista está incompleta" in result["nota"]


async def test_a_new_year_page_without_months_falls_back(httpx_mock, monkeypatch):
    monkeypatch.setattr(epm, "_today", lambda: date(2024, 1, 5))
    httpx_mock.add_response(
        url=f"{epm._SITE}/transparencia-2024/", text="<h1>Transparencia 2024</h1>"
    )
    httpx_mock.add_response(url=f"{epm._SITE}/transparencia-2023/", text=_TABLE)

    result = await epm.search_archivos("contratacion")

    assert [a["anio"] for a in result["archivos"]] == [2023]
