import re
import time

import httpx
import pytest

from helpers.sources import iic_quito_client
from tools import search_archivos as sa

_UPLOADS = "https://investigaciones.quito.gob.ec/wp-content/uploads"


def _media(date: str, title: str, path: str) -> dict:
    return {"date": date, "title": {"rendered": title}, "source_url": f"{_UPLOADS}/{path}"}


# Titles, file names and dates as the media API returned them on 2026-11-30.
_PAGE = [
    _media(
        "2026-07-06T10:00:00",
        "Resultados de la ENIGHUR 2024&#8211;2025 para el DMQ",
        "2026/07/Resultados-de-la-ENIGHUR-2024–2025-para-el-DMQ.pdf",
    ),
    _media(
        "2026-06-24T10:00:00",
        "correo de finalización CPCCS",
        "2026/06/correo-de-finalizacion-CPCCS.pdf",
    ),
    _media(
        "2026-06-22T10:00:00",
        "IIC-2026-0223-O entrega a Consejo de Planificación",
        "2026/06/IIC-2026-0223-O-entrega-a-Consejo-de-Planificacion.pdf",
    ),
    _media(
        "2026-06-22T10:00:00",
        "Plan_de_trabajo_RDC2025_IIC-signed-signed",
        "2026/06/Plan_de_trabajo_RDC2025_IIC-signed-signed.pdf",
    ),
    _media(
        "2026-05-14T10:00:00",
        "BOLETIN_Empleo_Vivienda_Migrantes_DMQ_vf (2) (1)",
        "2026/05/BOLETIN_Empleo_Vivienda_Migrantes_DMQ_vf-2-1.pdf",
    ),
    _media("2026-04-24T10:00:00", "Acta Comisión Mixta 2", "2026/04/Acta-Comision-Mixta-2.pdf"),
    _media(
        "2026-04-02T10:00:00",
        "Mercado Laboral Anual 2025",
        "2026/04/Mercado-Laboral-Anual-2025.pdf",
    ),
    _media("2025-10-13T10:00:00", "PORTADA 10 AGOSTO", "2025/04/PORTADA-10-AGOSTO.pdf"),
    _media(
        "2025-08-22T10:00:00",
        "Anexo 3_Listado de parroquias DMQ",
        "2025/08/Anexo-3_Listado-de-parroquias-DMQ.pdf",
    ),
    _media(
        "2025-08-20T10:00:00",
        "BOLETIN_Empleo_Vivienda_Migrantes_DMQ_vf",
        "2025/08/BOLETIN_Empleo_Vivienda_Migrantes_DMQ_vf.pdf",
    ),
    _media(
        "2025-07-08T10:00:00",
        "Presupuesto institucional 2024",
        "2025/07/Presupuesto-institucional-2024.pdf",
    ),
    _media(
        "2025-03-13T10:00:00",
        "Boletín Tendencias del Mercado Laboral 13032025-signed-signed (2)",
        "2025/03/Boletin-Tendencias-del-Mercado-Laboral-13032025-signed-signed-2.pdf",
    ),
    _media("2024-06-05T10:00:00", "PAC 2024", "2024/06/PAC-2024.pdf"),
]


def setup_function():
    iic_quito_client._cache.clear()


def test_parse_media_drops_accountability_paperwork():
    titles = [a["titulo"] for a in iic_quito_client.parse_media(_PAGE)]

    assert titles == [
        "Resultados de la ENIGHUR 2024–2025 para el DMQ",
        "BOLETIN Empleo Vivienda Migrantes DMQ",
        "Mercado Laboral Anual 2025",
        "Anexo 3 Listado de parroquias DMQ",
        "Boletín Tendencias del Mercado Laboral 13032025",
    ]


def test_parse_media_lists_a_reupload_once_and_keeps_the_newest():
    [empleo] = [a for a in iic_quito_client.parse_media(_PAGE) if "Empleo" in a["titulo"]]

    assert empleo["fecha"] == "2026-05-14"
    assert empleo["url"].endswith("vf-2-1.pdf")


def test_parse_media_sets_tipo_and_encodes_the_link():
    by_title = {a["titulo"]: a for a in iic_quito_client.parse_media(_PAGE)}

    assert by_title["Boletín Tendencias del Mercado Laboral 13032025"]["tipo"] == "boletin"
    assert by_title["Mercado Laboral Anual 2025"]["tipo"] == "estudio"
    assert by_title["Anexo 3 Listado de parroquias DMQ"]["tipo"] == "anexo"
    enighur = by_title["Resultados de la ENIGHUR 2024–2025 para el DMQ"]
    assert enighur["url"].endswith("ENIGHUR-2024%E2%80%932025-para-el-DMQ.pdf")
    assert enighur["formato"] == "PDF"


async def test_search_pages_the_api_and_filters_by_text(httpx_mock):
    httpx_mock.add_response(
        url=re.compile(r".*/wp-json/wp/v2/media\?.*mime_type=application%2Fpdf.*page=1.*"),
        json=_PAGE,
    )

    result = await iic_quito_client.search_publicaciones("mercado laboral")

    assert [a["titulo"] for a in result["archivos"]] == [
        "Mercado Laboral Anual 2025",
        "Boletín Tendencias del Mercado Laboral 13032025",
    ]
    assert "KB/s" in result["nota"]


async def test_search_serves_the_last_good_copy_when_the_source_fails(httpx_mock):
    httpx_mock.add_response(url=re.compile(r".*/wp-json/wp/v2/media.*"), json=_PAGE)
    fresh = await iic_quito_client.search_publicaciones()
    _, archivos = iic_quito_client._cache._store["archivos"]
    iic_quito_client._cache._store["archivos"] = (time.time() - 1, archivos)
    httpx_mock.add_exception(httpx.ConnectError("down"), url=re.compile(r".*/wp-json/.*"))

    stale = await iic_quito_client.search_publicaciones()

    assert stale["archivos"] == fresh["archivos"]


async def test_search_archivos_routes_iic_quito(httpx_mock):
    httpx_mock.add_response(url=re.compile(r".*/wp-json/wp/v2/media.*"), json=_PAGE)

    result = await sa._search("iic_quito", "enighur", limit=10, offset=0)

    assert result["fuente"] == "iic_quito"
    assert result["total"] == 1
    assert result["archivos"][0]["tipo"] == "estudio"


@pytest.mark.parametrize("status", [200, 400])
async def test_an_api_error_on_the_first_page_is_not_an_empty_catalog(httpx_mock, status):
    httpx_mock.add_response(status_code=status, json={"code": "rest_invalid_param"})

    with pytest.raises((httpx.HTTPStatusError, ValueError)):
        await iic_quito_client.search_publicaciones()
