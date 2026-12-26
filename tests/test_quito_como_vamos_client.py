import re

from helpers.sources import quito_como_vamos_client as qcv
from tools import search_archivos as sa

# Trimmed from the live pages on 2026-12-23.
_VISOR = """
<a href="https://drive.google.com/drive/folders/1d-PS0JQ2?usp=sharing">Bases de datos</a>
<a href="Informes/QCV_encuesta_percepcion_ciudadana_2024.pdf">Descargar PDF</a>
<a href="Informes/QCV_encuesta_percepcion_ciudadana_2023.pdf">Descargar PDF</a>
"""
_DRIVE = """
<div class="flip-entry"><a href="https://drive.google.com/file/d/1xLHZ/view?usp=drive_web">
<div class="flip-entry-title">01_BDD_EPC_QCV_2020.zip</div></a></div>
<div class="flip-entry"><a href="https://drive.google.com/file/d/18eWZ/view?usp=drive_web">
<div class="flip-entry-title">05_BDD_EPC_QCV_2024.zip</div></a></div>
"""
_UP = "https://quitocomovamos.org/wp-content/uploads"
_INFORMES = f"""
<a href="{_UP}/2026/11/Informe-Quito-Como-Vamos-2026.pdf"><i></i></a>
<a href="{_UP}/2026/11/Informe-Quito-Como-Vamos-2026.pdf">DESCARGAR INFORME</a>
<a href="{_UP}/2021/06/INFORME-DE-CALIDAD-DE-VIDA-QUITO-COMO-VAMOS-pliego2.pdf">2020</a>
"""
_FICHAS = f"""
<a href="{_UP}/2025/02/10Factsheet_Economia2025.pdf"></a>
<a href="{_UP}/2026/06/09_Fact_EntornoEconomico.pdf">Entorno económico</a>
"""


def setup_function():
    qcv._cache.clear()


def _mock_site(httpx_mock):
    httpx_mock.add_response(url=qcv._VISOR_URL, text=_VISOR, is_reusable=True)
    httpx_mock.add_response(url=re.compile(r".*embeddedfolderview\?id=1d-PS0JQ2.*"), text=_DRIVE)
    httpx_mock.add_response(url=qcv._INFORMES_URL, text=_INFORMES)
    httpx_mock.add_response(url=qcv._FICHAS_URL, text=_FICHAS)


def test_databases_get_a_direct_download_link():
    first = qcv.parse_bases(_DRIVE)[0]

    assert first["url"] == "https://drive.usercontent.google.com/download?id=1xLHZ&export=download"
    assert (first["anio"], first["formato"], first["tipo"]) == (2020, "ZIP", "base_encuesta")


def test_report_linked_twice_is_listed_once_and_takes_the_year_from_its_caption():
    items = qcv.parse_informes_calidad(_INFORMES)

    # The 2020 report was uploaded in 2021 and has no year in its file name.
    assert [i["anio"] for i in items] == [2026, 2020]


def test_fact_sheet_titles_keep_the_year_of_the_file_name():
    assert [(i["titulo"], i["anio"]) for i in qcv.parse_fichas(_FICHAS)] == [
        ("Datos al Paso: Economia 2025", 2025),
        ("Datos al Paso: Entorno Economico", None),
    ]


async def test_fact_sheets_are_found_by_year(httpx_mock):
    _mock_site(httpx_mock)

    result = await sa._search("quito_como_vamos", "economia 2025", limit=10, offset=0)

    assert [a["titulo"] for a in result["archivos"]] == ["Datos al Paso: Economia 2025"]


async def test_search_archivos_filters_by_kind_and_year(httpx_mock):
    _mock_site(httpx_mock)

    result = await sa._search("quito_como_vamos", "base 2024", limit=10, offset=0)

    assert [a["anio"] for a in result["archivos"]] == [2024]
    assert "percepción" in result["nota"]
