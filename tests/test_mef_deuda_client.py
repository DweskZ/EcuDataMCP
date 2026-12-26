import re
import time

import httpx
import pytest

from helpers.sources import mef_deuda_client
from tools import search_archivos as sa

_UPLOADS = "https://www.economicoproductivo.gob.ec/wp-content/uploads"

# File names and dates as the media API returned them on 2026-11-29.
_DEUDA_SEARCH = [
    {
        "date": "2026-07-01T09:33:35",
        "source_url": f"{_UPLOADS}/2026/07/Boletin-Deuda-Publica-ABRIL-2026.pptx",
    },
    {
        "date": "2026-06-18T16:25:22",
        "source_url": f"{_UPLOADS}/2026/06/Boletin-de-deuda-MARZO-2026-17.06.2026.xlsx",
    },
    {
        "date": "2026-05-29T18:37:18",
        "source_url": f"{_UPLOADS}/2026/05/Boletin-de-deuda-MARZO-2026.xlsx",
    },
    {
        "date": "2026-03-30T11:33:35",
        "source_url": f"{_UPLOADS}/2026/01/CAPACIDAD-DE-PAGO-Y-LIMITES-DE-ENDEUDAMIENTO.jpeg",
    },
    {
        "date": "2026-03-30T11:43:19",
        "source_url": f"{_UPLOADS}/2026/03/TDR_DEUDA_PUBLICA-18122025-EP.docx.pdf",
    },
    {
        "date": "2026-03-03T14:23:52",
        "source_url": f"{_UPLOADS}/2026/03/02.03.2026-Boletin-Deuda-Publica-NOV-2025.pptx",
    },
    {
        "date": "2020-01-28T10:17:18",
        "source_url": f"{_UPLOADS}/2020/01/Base-de-Datos-Boletín-de-Deuda-ENE-DIC-2019.xlsx",
    },
    {
        "date": "2019-11-15T17:54:46",
        "source_url": f"{_UPLOADS}/2019/11/Presentacion-Boletin-de-Deuda-Publica-octubre-2019.pdf",
    },
]
# `search=boletin` brings the 2026 workbooks that do not say "deuda" in their name,
# the same April deck again, and bulletins of other kinds.
_BOLETIN_SEARCH = [
    {
        "date": "2026-07-01T10:00:10",
        "source_url": f"{_UPLOADS}/2026/07/BOLETIN-ABRIL-2026_final.xlsx",
    },
    {
        "date": "2026-07-01T09:33:35",
        "source_url": f"{_UPLOADS}/2026/07/Boletin-Deuda-Publica-ABRIL-2026.pptx",
    },
    {
        "date": "2026-04-29T19:51:00",
        "source_url": f"{_UPLOADS}/2026/04/BOLETIN-FEBRERO-2026_PUBLICACION.xlsx",
    },
    {
        "date": "2026-06-09T10:00:00",
        "source_url": f"{_UPLOADS}/2026/06/2026_05_-Boletin-PGE-May.pdf",
    },
    {
        "date": "2026-01-14T10:00:00",
        "source_url": f"{_UPLOADS}/2026/01/BOLETIN-ESTADISTICO-SEMESTRAL-II-2025-DNREP.xlsx",
    },
]


@pytest.fixture(autouse=True)
def fresh_cache():
    mef_deuda_client._cache.clear()
    yield
    mef_deuda_client._cache.clear()


def test_period_comes_from_the_month_before_the_year():
    assert mef_deuda_client.period_from_name("Boletin-Deuda-Publica-ABRIL-2026.pptx") == (2026, 4)
    assert mef_deuda_client.period_from_name("Boletin-Deuda-Publica-DIC-2025-vf.pptx") == (2025, 12)
    # A cumulative range reads as its last month.
    assert mef_deuda_client.period_from_name(
        "Base-de-Datos-Boletin-de-Deuda-ENE-OCT-2019.xlsx"
    ) == (
        2019,
        10,
    )
    assert mef_deuda_client.period_from_name("Presentacion-septiembre-2019.pdf") == (2019, 9)
    # A leading publication date does not pass for the period.
    assert mef_deuda_client.period_from_name("02.03.2026-Boletin-Deuda-Publica-NOV-2025.pptx") == (
        2025,
        11,
    )
    assert mef_deuda_client.period_from_name("Anexo-10.-Plan-de-reduccion-de-la-deuda.pdf") == (
        None,
        None,
    )


def test_parse_media_keeps_only_xlsx_and_pptx_debt_bulletins():
    files = mef_deuda_client.parse_media(_DEUDA_SEARCH + _BOLETIN_SEARCH)

    names = [f["url"].rsplit("/", 1)[-1] for f in files]
    assert not any(n.endswith((".jpeg", ".pdf")) for n in names)
    # The workbooks without "deuda" in the name are kept, the PGE and
    # semester bulletins are not.
    assert "BOLETIN-ABRIL-2026_final.xlsx" in names
    assert "BOLETIN-FEBRERO-2026_PUBLICACION.xlsx" in names
    assert "BOLETIN-ESTADISTICO-SEMESTRAL-II-2025-DNREP.xlsx" not in names
    # The April deck came from both searches and is listed once.
    assert names.count("Boletin-Deuda-Publica-ABRIL-2026.pptx") == 1
    assert {f["formato"] for f in files} == {"XLSX", "PPTX"}


def test_parse_media_orders_by_period_and_tells_workbooks_from_decks():
    files = mef_deuda_client.parse_media(_DEUDA_SEARCH + _BOLETIN_SEARCH)

    assert [f["periodo"] for f in files] == [
        "2026-04",
        "2026-04",
        "2026-03",
        "2026-03",
        "2026-02",
        "2025-11",
        "2019-12",
    ]
    by_name = {f["url"].rsplit("/", 1)[-1]: f for f in files}
    assert by_name["BOLETIN-ABRIL-2026_final.xlsx"]["tipo"] == "base_datos"
    assert by_name["Boletin-Deuda-Publica-ABRIL-2026.pptx"]["tipo"] == "presentacion"
    assert by_name["BOLETIN-ABRIL-2026_final.xlsx"]["fecha"] == "2026-07-01"
    # The original and the revised March workbook differ by upload date.
    marzo = [f for f in files if f["periodo"] == "2026-03" and f["tipo"] == "base_datos"]
    assert [f["fecha"] for f in marzo] == ["2026-06-18", "2026-05-29"]


def test_parse_media_encodes_accents_in_the_link():
    [file] = [
        f
        for f in mef_deuda_client.parse_media(_DEUDA_SEARCH)
        if f["periodo"] == "2019-12" and f["tipo"] == "base_datos"
    ]

    assert file["url"].endswith("Base-de-Datos-Bolet%C3%ADn-de-Deuda-ENE-DIC-2019.xlsx")
    assert file["titulo"] == "Base de Datos Boletín de Deuda ENE DIC 2019"


async def test_search_merges_both_searches_and_filters_by_text(httpx_mock):
    httpx_mock.add_response(
        url=re.compile(r".*/wp-json/wp/v2/media\?.*search=deuda.*"), json=_DEUDA_SEARCH
    )
    httpx_mock.add_response(
        url=re.compile(r".*/wp-json/wp/v2/media\?.*search=boletin.*"), json=_BOLETIN_SEARCH
    )

    result = await mef_deuda_client.search_boletines("abril 2026")

    assert result["url_fuente"].endswith("/deuda-publica/")
    assert [(a["tipo"], a["periodo"]) for a in result["archivos"]] == [
        ("base_datos", "2026-04"),
        ("presentacion", "2026-04"),
    ]
    assert "read_zip_member" in result["nota"]


async def test_search_serves_the_last_good_copy_when_the_source_fails(httpx_mock):
    httpx_mock.add_response(
        url=re.compile(r".*/wp-json/wp/v2/media\?.*search=deuda.*"), json=_DEUDA_SEARCH
    )
    httpx_mock.add_response(
        url=re.compile(r".*/wp-json/wp/v2/media\?.*search=boletin.*"), json=_BOLETIN_SEARCH
    )
    fresh = await mef_deuda_client.search_boletines()
    # Expire the cached copy (tests/test_cache.py sets entries the same way), then
    # make the host refuse the next fetch.
    _, archivos = mef_deuda_client._cache._store["archivos"]
    mef_deuda_client._cache._store["archivos"] = (time.time() - 1, archivos)
    httpx_mock.add_exception(httpx.ConnectError("down"), url=re.compile(r".*/wp-json/.*"))

    stale = await mef_deuda_client.search_boletines()

    assert stale["archivos"] == fresh["archivos"]


async def test_search_archivos_lists_the_source_and_filters_by_format(monkeypatch):
    async def fake(query=""):
        return {
            "source": "MEF — Boletín mensual de Deuda Pública",
            "url_fuente": "https://www.economicoproductivo.gob.ec/deuda-publica/",
            "archivos": mef_deuda_client.parse_media(_DEUDA_SEARCH + _BOLETIN_SEARCH),
        }

    monkeypatch.setitem(sa._UNPAGINATED, "mef_deuda", fake)

    result = await sa._search("mef_deuda", "", limit=50, offset=0, formato="xlsx")

    assert result["fuente"] == "mef_deuda"
    assert {a["formato"] for a in result["archivos"]} == {"XLSX"}
    assert result["archivos"][0]["titulo"] == "BOLETIN ABRIL 2026 final"


@pytest.mark.parametrize("status", [200, 400])
async def test_an_api_error_on_the_first_page_is_not_an_empty_catalog(httpx_mock, status):
    httpx_mock.add_response(status_code=status, json={"code": "rest_invalid_param"})

    with pytest.raises((httpx.HTTPStatusError, ValueError)):
        await mef_deuda_client.search_boletines()
