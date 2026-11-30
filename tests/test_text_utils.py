import pytest

from helpers.text_utils import month_number, strip_accents


def test_strip_accents_default_lowercases():
    assert strip_accents("Inscripción") == "inscripcion"
    assert strip_accents("Cédula") == "cedula"


def test_strip_accents_preserve_case():
    assert strip_accents("Inscripción", lower=False) == "Inscripcion"


def test_strip_accents_none_input():
    assert strip_accents(None) == ""


def test_strip_accents_empty_string():
    assert strip_accents("") == ""


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Enero", 1),
        ("ENE.", 1),
        (" febrero ", 2),
        ("sept", 9),
        ("set", 9),
        ("Setiembre", 9),
        ("septiembre", 9),
        ("dic", 12),
        ("diciembre", 12),
        ("", None),
        (None, None),
        ("enerito", None),
    ],
)
def test_month_number(text, expected):
    assert month_number(text) == expected
