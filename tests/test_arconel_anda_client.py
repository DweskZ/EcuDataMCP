import asyncio
import io
import zipfile

import pytest
from openpyxl import Workbook

from helpers.sources import arconel_anda_client as client

_LISTING = [
    {"filename": "13_ TRA-060 Pérdidas.zip", "url": "https://anda.test/download/26562"},
    {"filename": "1_INF_020_Cobertura.zip", "url": "https://anda.test/download/26554"},
]
_COBERTURA = [
    ["Año", "Mes", "empresa", "provincia", "canton", "parroquia", "Tipo de Área", "Clientes"],
    [
        2024.0,
        "Ene",
        "E.E. Quito",
        "PICHINCHA",
        "DISTRITO METROPOLITANO DE QUITO",
        "IÑAQUITO",
        "Urbana",
        100.0,
    ],
    [2024.0, "Ene", "E.E. Quito", "PICHINCHA", "MEJÍA", "MACHACHI", "Urbana", 50.0],
    [
        2024.0,
        "Feb",
        "E.E. Quito",
        "PICHINCHA",
        "DISTRITO METROPOLITANO DE QUITO",
        "IÑAQUITO",
        "Urbana",
        "",
    ],
    [2024.0, "Ene", "CNEL-Bolívar", "BOLÍVAR", "CALUMA", "CALUMA", "Urbana", 5446.0],
]
_PERDIDAS = [
    [" Año", "Mes", "Empresa", "Suma de Pérdidas Sistema"],
    [2024.0, "Enero", "E.E. Quito", 1.5],
]


class _Sheet:
    def __init__(self, rows):
        self._rows = rows
        self.nrows = len(rows)

    def row_values(self, index):
        return self._rows[index]


class _Book:
    def __init__(self, rows):
        self._sheet = _Sheet(rows)

    def sheet_by_index(self, index):
        return self._sheet


def _zip_with_xls() -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("archivo.xls", b"not read: xlrd is faked")
    return buffer.getvalue()


@pytest.fixture(autouse=True)
def _fake_anda(monkeypatch):
    client._cache.clear()
    sheets = {"26554": _COBERTURA, "26562": _PERDIDAS}
    downloads = []

    async def fake_list(survey_id):
        assert survey_id == "1269"
        return _LISTING

    async def fake_download(url, *args, **kwargs):
        downloads.append(url)
        monkeypatch.setattr(
            client.xlrd,
            "open_workbook",
            lambda file_contents: _Book(sheets[url.rsplit("/", 1)[-1]]),
        )
        return _zip_with_xls(), False

    monkeypatch.setattr(client.anda_client, "list_microdata_files", fake_list)
    monkeypatch.setattr(client, "download_bytes", fake_download)
    return downloads


def test_parse_xls_makes_years_integers_and_empty_cells_none(monkeypatch):
    monkeypatch.setattr(client.xlrd, "open_workbook", lambda file_contents: _Book(_COBERTURA))

    parsed = client.parse_xls(b"")

    assert parsed["columnas"][0] == "Año"
    assert parsed["filas"][0][0] == 2024 and isinstance(parsed["filas"][0][0], int)
    assert parsed["filas"][2][-1] is None
    assert parsed["filas_hoja"] == 4


def test_the_file_is_found_by_its_number_not_its_id():
    result = asyncio.run(client.query_archivo("cobertura"))

    assert result["url_descarga"].endswith("/26554")
    assert result["total"] == 4


def test_filters_ignore_case_and_accents_and_match_contains():
    result = asyncio.run(
        client.query_archivo("cobertura", empresa="quito", canton="distrito metropolitano")
    )

    assert result["total"] == 2
    assert {fila[5] for fila in result["filas"]} == {"IÑAQUITO"}


def test_month_matches_on_its_first_three_letters():
    january = asyncio.run(client.query_archivo("cobertura", mes="enero"))
    losses = asyncio.run(client.query_archivo("perdidas", mes="ene"))

    assert january["total"] == 3
    assert losses["total"] == 1


def test_a_filter_on_a_missing_column_is_an_error_not_ignored():
    with pytest.raises(ValueError, match="no tiene columna de parroquia"):
        asyncio.run(client.query_archivo("perdidas", parroquia="iñaquito"))


def test_a_sheet_at_the_xls_row_limit_is_flagged_as_cut_off(monkeypatch):
    rows = [["Año", "Mes", "Empresa"]] + [[2024.0, "Ene", "E.E. Quito"]] * 65536

    async def fake_download(url, *args, **kwargs):
        monkeypatch.setattr(client.xlrd, "open_workbook", lambda file_contents: _Book(rows))
        return _zip_with_xls(), False

    monkeypatch.setattr(client, "download_bytes", fake_download)
    result = asyncio.run(client.query_archivo("cobertura", limit=1))

    assert any("65.536" in nota for nota in result["notas"])


def test_the_download_is_cached_between_calls(_fake_anda):
    asyncio.run(client.query_archivo("cobertura"))
    asyncio.run(client.query_archivo("cobertura", empresa="quito"))

    assert len(_fake_anda) == 1


def test_an_unlisted_file_number_raises():
    with pytest.raises(ValueError, match="no lista INF-050"):
        asyncio.run(client.query_archivo("luminarias"))


def test_list_archivos_covers_the_14_files():
    result = client.list_archivos()

    assert result["total"] == 14
    assert {a["formulario"] for a in result["archivos"]} >= {"INF-020", "TRA-060", "TRA-040"}


@pytest.mark.parametrize(
    "mes", ["1", "01", "ene", "ENE.", "Enero", "2024-01", "2024-1", "enero 2024", "enero de 2024"]
)
def test_every_accepted_form_of_january_gives_the_same_rows(mes):
    assert asyncio.run(client.query_archivo("cobertura", mes=mes))["total"] == 3


@pytest.mark.parametrize("mes", ["january", "13", "0", "2023-01", "enero 2023", "1er mes"])
def test_an_unrecognised_month_is_an_error_not_zero_rows(mes):
    with pytest.raises(ValueError, match="no reconocido"):
        asyncio.run(client.query_archivo("cobertura", mes=mes))


def test_a_month_without_rows_stays_an_empty_result():
    assert asyncio.run(client.query_archivo("cobertura", mes="dic"))["total"] == 0


def _serve(monkeypatch, catalogo, codigo, rows, member=None):
    """One catalog with one zip: an .xls faked from `rows`, or a real `member`."""

    async def fake_list(survey_id):
        assert survey_id == catalogo
        return [{"filename": f"{codigo}_x.zip", "url": "https://anda.test/download/1"}]

    async def fake_download(url, *args, **kwargs):
        if member is None:
            monkeypatch.setattr(client.xlrd, "open_workbook", lambda file_contents: _Book(rows))
            return _zip_with_xls(), False
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as archive:
            archive.writestr(*member)
        return buffer.getvalue(), False

    monkeypatch.setattr(client.anda_client, "list_microdata_files", fake_list)
    monkeypatch.setattr(client, "download_bytes", fake_download)


def test_total_rows_come_apart_from_the_detail_rows(monkeypatch):
    rows = [
        ["Año", "Mes", "Empresa"],
        [2015.0, "Dic", "E.E. Quito"],
        [2015.0, "Total Dic", None],
        ["Total 2015", None, None],
    ]
    _serve(monkeypatch, "795", "TRA-060", rows)

    result = asyncio.run(client.query_archivo("perdidas", anio=2015, mes="2015-12"))

    assert (result["total"], result["anio"]) == (1, 2015)
    assert result["filas"] == [[2015, "Dic", "E.E. Quito"]]
    assert result["filas_totales"] == [[2015, "Total Dic", None]]
    everything = asyncio.run(client.query_archivo("perdidas", anio=2015))
    assert everything["filas_totales"] == [[2015, "Total Dic", None], ["Total 2015", None, None]]
    assert any("solo trae el mes 'Dic'" in nota for nota in result["notas"])


@pytest.mark.parametrize(("anio", "catalogo"), [(2013, "535"), (2014, "793")])
def test_the_repeated_years_are_served_as_2012_with_a_warning(monkeypatch, anio, catalogo):
    rows = [["Año", "Mes", "Empresa"], [2012.0, "Ene", "E.E. Quito"]]
    _serve(monkeypatch, catalogo, "TRA-060", rows)

    result = asyncio.run(client.query_archivo("perdidas", anio=anio))

    assert (result["anio"], result["total"]) == (2012, 1)
    assert f"NO son de {anio}" in result["notas"][0]
    assert "get_arconel_reporte" in result["notas"][0]
    with pytest.raises(ValueError, match="no reconocido"):
        asyncio.run(client.query_archivo("perdidas", anio=anio, mes=f"{anio}-01"))


def test_a_year_left_out_is_an_error():
    with pytest.raises(ValueError, match="Años disponibles: 2012 a 2024"):
        asyncio.run(client.query_archivo("perdidas", anio=2011))


def test_another_year_in_the_file_is_kept_and_selectable(monkeypatch):
    rows = [
        ["Año", "Mes", "Empresa"],
        [2015.0, "Ene", "E.E. Quito"],
        [2016.0, "Ene", "E.E. Quito"],
        ["", "", ""],
    ]
    _serve(monkeypatch, "795", "TRA-040", rows)

    both = asyncio.run(client.query_archivo("balance_energia", anio=2015))
    one = asyncio.run(client.query_archivo("balance_energia", anio=2015, mes="2016-01"))

    assert (both["total"], one["total"]) == (2, 1)
    assert any("filas de 2015, 2016" in nota for nota in both["notas"])


def test_damaged_values_are_served_as_published_with_a_warning(monkeypatch):
    rows = [["Año", "Mes", "Empresa", "Longitud"], [2012.0, "Ene", "E.E. Quito", 2107819750.0]]
    _serve(monkeypatch, "460", "INF_060", rows)

    result = asyncio.run(client.query_archivo("redes_secundarias", anio=2012))

    assert result["filas"][0][-1] == 2107819750.0
    assert result["notas"][0].startswith("ADVERTENCIA:")


def test_a_header_below_the_first_row_and_company_subtotals(monkeypatch):
    rows = [
        ["", "", "", ""],
        ["Año", "Mes", "Empresa", "Energía"],
        [2012.0, "Ene", "Agip", 1.0],
        [2012.0, "Ene", "Total Agip", 1.0],
        ["Total general", "", "", 1.0],
    ]
    _serve(monkeypatch, "460", "TRA-190", rows)

    result = asyncio.run(client.query_archivo("balance_produccion", anio=2012))

    assert result["columnas"] == rows[1]
    assert result["filas"] == [[2012, "Ene", "Agip", 1.0]]
    assert [fila[0] for fila in result["filas_totales"]] == [2012, "Total general"]


def test_a_2016_pivot_xlsx_gets_its_blank_labels_back(monkeypatch):
    book = Workbook()
    sheet = book.active
    for row in [
        [None, None, None, "Valores"],
        ["Empresa", "Año", "Mes", "Suma de Potencia"],
        ["E.E. Ambato", 2016, "Ene", 1.5],
        [None, None, "Feb", None],
        ["Total general", None, None, 1.5],
    ]:
        sheet.append(row)
    buffer = io.BytesIO()
    book.save(buffer)
    _serve(monkeypatch, "796", "INF-080", None, member=("a.xlsx", buffer.getvalue()))

    result = asyncio.run(client.query_archivo("medidores", anio=2016))

    assert result["filas"] == [
        ["E.E. Ambato", 2016, "Ene", 1.5],
        ["E.E. Ambato", 2016, "Feb", None],
    ]
    assert result["filas_totales"] == [["Total general", None, None, 1.5]]


def test_the_extra_sheets_are_only_listed_for_2016():
    assert client.list_archivos(2016)["total"] == 19
    with pytest.raises(ValueError, match="no existe en 2017"):
        asyncio.run(client.query_archivo("hoja5", anio=2017))


def test_a_sheet_without_header_comes_back_as_cells(monkeypatch):
    book = Workbook()
    book.active.title = "Hoja4"
    for row in [[None, None], ["Año", "Total general"], [2000, 1.5]]:
        book.active.append(row)
    buffer = io.BytesIO()
    book.save(buffer)
    _serve(monkeypatch, "796", "TRA-080", None, member=("a.xlsx", buffer.getvalue()))

    result = asyncio.run(client.query_archivo("hoja4", anio=2016))

    assert result["columnas"] == ["A", "B"]
    assert result["filas"] == [["Año", "Total general"], [2000, 1.5]]


def test_values_past_the_last_header_are_kept(monkeypatch):
    rows = [["Año", "Mes", "Empresa"], [2012.0, "Ene", "E.E. Quito", 7.0]]
    _serve(monkeypatch, "460", "TRA-060", rows)

    result = asyncio.run(client.query_archivo("perdidas", anio=2012))

    assert result["columnas"][-1] == "(sin cabecera)"
    assert result["filas"] == [[2012, "Ene", "E.E. Quito", 7.0]]
