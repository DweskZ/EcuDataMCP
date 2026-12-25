import pytest

from helpers.text_match import file_words, matches_all_words


@pytest.mark.parametrize(
    ("query", "fields", "expected"),
    [
        # The contiguous test found none of these.
        ("junio 2026", ("Junio", "2026", "6.-Junio-2026.pdf"), True),
        ("junio 2026", ("Boletin Turismo Junio_2026",), True),
        ("junio de 2026", ("Junio", "2026"), True),
        ("reporte indicadores año 2021", ("Reporte de Indicadores Año 2021",), True),
        ("junio 2026", ("Junio", "2025"), False),
        ("", ("x",), True),
        ("género", ("Violencia de GENERO",), True),
        # Whole numbers, and dates in order.
        ("1", ("2021",), False),
        ("1.1", ("11.1", "2.1.1"), False),
        ("1.1", ("1.1.1",), True),
        ("1.1.1", ("1.1.1 Líneas activas",), True),
        ("2026-10-30", ("30 10 2026",), False),
        ("2026-10-30", ("corte 2026-10-30",), True),
        ("x", (None,), False),
    ],
)
def test_matches_all_words(query, fields, expected):
    assert matches_all_words(query, *fields) is expected


def test_file_words_leaves_the_upload_folder_out():
    url = "https://x.gob.ec/wp-content/uploads/2026/04/Reporte%20diciembre-2025.pdf"
    assert file_words(url) == "Reporte diciembre-2025.pdf"
    assert not matches_all_words("diciembre 2026", file_words(url))
