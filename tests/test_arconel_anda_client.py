import asyncio
import io
import zipfile

import pytest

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
    rows = [["Año", "Empresa"]] + [[2024.0, "E.E. Quito"]] * 65536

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
    with pytest.raises(ValueError, match="no lista el archivo 3"):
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
