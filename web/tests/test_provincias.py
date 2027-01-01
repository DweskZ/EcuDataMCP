"""Tests for the "Por provincia" section: its fetches, with the tools faked, and its panels."""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

import pytest

WEB = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(WEB), str(WEB / "scripts")]

import build
import provincias
import snapshot_provincias as sp
from economia import Words

ES, EN = Words("es"), Words("en")


def answering(**results):
    async def call(name: str, **args):
        found = results[name]
        return found(args) if callable(found) else found

    return call


# %% The fetches


def test_every_spelling_of_the_sources_is_the_same_province():
    names = {"BOLIVAR", "BOLÍVAR", "Bolívar ", "bolivar"}
    assert {sp.province(n) for n in names} == {"Bolívar"}
    assert sp.province("Santo Domingo") == sp.province("SANTO DOMINGO DE LOS TSACHILAS")
    assert sp.province("CAÑAR") == "Cañar"
    assert sp.province("EXTERIOR") is None and len(sp.PROVINCES) == 24


def production(rows: list[list[str]]) -> dict:
    years = ["2023", "2024 (p)"]
    return {
        "get_bce_pagina_archivos": {
            "archivos": [
                {"titulo": "Reporte", "url": "https://x/r.xlsx"},
                {"titulo": "VAB per cápita provincial y cantonal", "url": "https://x/new.xlsx"},
                {"titulo": "VAB per cápita provincial y cantonal", "url": "https://x/old.xlsx"},
            ]
        },
        "read_zip_member": {"headers": ["", "PROVINCIA", *years * 3, "2024 (p)"], "rows": rows},
    }


def test_production_splits_the_blocks_and_skips_what_is_not_a_province():
    figures = ["1000", "2000", "10", "20", "100", "100", "0"]
    rows = [["1", name.upper(), *figures] for name in sp.PROVINCES]
    rows += [["", "VALOR AGREGADO BRUTO", "24000", "48000", "240", "480", "100", "100", "0"]]
    rows += [
        ["", "OTROS ELEMENTOS DEL PIB(1)", "5", "5", "", "", "", "", ""],
        ["Notas:"] + [""] * 8,
    ]
    found = asyncio.run(sp.fetch_production(answering(**production(rows))))
    assert found["url"] == "https://x/new.xlsx"
    assert found["series"]["vab"]["Loja"] == [["2024", 2.0]]
    assert found["series"]["poblacion"]["Ecuador"][-1] == ["2024", 480.0]
    assert found["series"]["por_habitante"]["Loja"][-1] == ["2024", 100.0]
    assert found["puntos"] == [["2024", 48.0]]
    assert found["provisional"] is True

    with pytest.raises(ValueError, match="no figures for Azuay"):
        asyncio.run(sp.fetch_production(answering(**production(rows[1:]))))


def test_members_add_up_to_a_country_that_has_more_than_the_provinces():
    def rows(month: str, names) -> list[dict]:
        return [
            {
                "CALENDARIO.Fecha": f"{month}-01",
                "PROVINCIAS.Provincia": name.upper(),
                "Medidas.Número Afiliados [medida]": 10,
            }
            for name in names
        ]

    data = {"truncado": False, "filas": rows("2026-11", [*sp.PROVINCES, "Exterior"])}
    found = asyncio.run(sp.fetch_members(answering(query_sut_indicador=data)))
    assert found["puntos"] == [["2026-11", 250]]
    assert found["series"]["afiliados"]["Napo"] == [["2026-11", 10]]

    data["filas"] += rows("2026-12", sp.PROVINCES[1:])
    with pytest.raises(ValueError, match=r"2026-12 for Azuay"):
        asyncio.run(sp.fetch_members(answering(query_sut_indicador=data)))


def test_a_canton_with_the_name_of_a_province_is_not_one():
    rows = [
        ["BOLIVAR", "30"],
        ["GUARANDA", "30"],
        ["CARCHI", "50"],
        ["BOLIVAR", "20"],
        ["TULCAN", "30"],
        ["Total Recaudación", "80"],
        ["", ""],
    ]
    found = sp.provinces_of(rows)
    assert {name: row[1] for name, row in found.items()} == {"Bolívar": "30", "Carchi": "50"}


def test_taxes_stop_at_the_month_in_the_title():
    millions = ["1000000", "2000000", "", "3000000"]
    rows = [r for n in sp.PROVINCES for r in ([n.upper(), *millions], ["CANTON", *millions])]
    rows.append(["Total Recaudación", "24000000", "48000000", "", "72000000"])
    results = {
        "search_archivos": {
            "archivos": [{"titulo": "Recaudación provincia y cantón feb2027", "url": "https://x"}]
        },
        "read_zip_member": {
            "headers": ["Provincia / Cantón", "01_Enero", "02_Febrero", "03_Marzo", "Total"],
            "rows": rows,
        },
    }
    found = asyncio.run(sp.fetch_taxes(answering(**results)))
    assert found["series"]["impuestos"]["Loja"] == [["2027-01", 1.0], ["2027-02", 2.0]]
    assert found["puntos"][-1] == ["2027-02", 48.0]

    rows[0][-1] = rows[1][-1] = "9000000"
    with pytest.raises(ValueError, match="do not add up"):
        asyncio.run(sp.fetch_taxes(answering(**results)))


def test_the_survey_is_read_by_pages_in_both_ways_of_writing_a_percentage():
    heads = ["", "", "", "Total", "Quito", *sp.PROVINCES]
    width = len(heads) - 3

    def rows(year: str, cells: tuple[str, str, str]) -> list[list[str]]:
        return [
            [year, "Desempleo", kind, *[cell] * width]
            for kind, cell in zip(sp.ESTIMATE, cells, strict=True)
        ]

    pages = {
        0: rows("2024", ("0.0375", "0.0348", "0.0402")),
        3: [["2025", "Desempleo", "Error estándar", *["0.1%"] * width]]
        + rows("2025", ("3.6%", "3.3%", "3.8%")),
    }
    call = answering(
        get_inec_publicacion_archivos={
            "archivos": [
                {"label": "ENEMDU Tabulados anual 2025 CSV", "url": "https://x/c.zip"},
                {"label": "ENEMDU Tabulados anual 2025 EXCEL", "url": "https://x/e.zip"},
            ]
        },
        list_zip_contents={"members": [{"name": "00 Mercado_Laboral.xlsx"}]},
        read_zip_member=lambda args: {
            "headers": heads,
            "rows": pages[args["offset"]],
            "truncated": args["offset"] == 0,
        },
    )
    found = asyncio.run(sp.fetch_survey(call, "Mercado_Laboral", {"desempleo": "Desempleo"}))
    assert found["url"] == "https://x/e.zip"
    assert found["series"]["desempleo"]["Azuay"] == [["2025", 3.6, 3.3, 3.8]]
    assert [sp.percent(c) for c in ("0.0375", "3.6%", " 1 ")] == [3.75, 3.6, 100]
    assert "Quito" not in found["series"]["desempleo"]


# %% The panels


@pytest.fixture
def items() -> dict:
    """The provincial items of the snapshot in the repository."""
    data = json.loads((WEB / "data" / "datos.json").read_text(encoding="utf-8"))
    return data["cards"]["provincias"]


@pytest.mark.parametrize("lang", ["es", "en"])
def test_each_province_has_every_figure_beside_the_countrys(items, lang):
    view = provincias.build(items, lang)
    assert len(view["panels"]) == 24 and len(view["sources"]) == 5
    for panel in view["panels"]:
        assert panel.finding and len(panel.rows) == 8
        assert all(r.here and r.country and r.period for r in panel.rows)
    assert view["panels"][0].slug == "azuay"


def test_a_figure_that_inec_does_not_publish_is_said(items):
    panels = {p.name: p for p in provincias.build(items, "es")["panels"]}
    rows = {r.name: r for r in panels["Galápagos"].rows}
    assert rows["Pobreza por ingresos"].here == "sin dato"
    assert "INEC no lo publica" in rows["Pobreza por ingresos"].note


def test_an_older_year_is_never_shown_as_the_latest(items):
    places = items["empleo"]["series"]["desempleo"]
    places["Loja"] = [["2018", 2.0, 1.0, 3.0]]
    assert provincias.survey_row("Loja", "x", places, ES).here == "sin dato"


@pytest.mark.parametrize("gone", ["produccion", "empleo", "pobreza", "afiliados", "impuestos"])
def test_a_missing_source_only_loses_its_rows(items, gone):
    whole = len(provincias.build(items, "es")["panels"][0].rows)
    del items[gone]
    view = provincias.build(items, "es")
    assert len(view["panels"]) == 24 and 0 < len(view["panels"][0].rows) < whole
    assert provincias.build({}, "es") is None


def test_words_for_rank_and_months():
    assert [provincias.ordinal(n, "en") for n in (2, 3, 11, 21)] == ["2nd", "3rd", "11th", "21st"]
    points = [["2026-01", 1], ["2026-11", 1]]
    assert provincias.months_of(points, ES) == "enero a noviembre de 2026"
    assert provincias.months_of(points[:1], EN) == "January 2026"


@pytest.mark.parametrize("lang", ["es", "en"])
def test_the_page_shows_a_panel_for_each_option(lang, tmp_path, monkeypatch):
    monkeypatch.setattr(build, "SITE", tmp_path)
    build.render_lang(build.build_env(), lang)
    folder = tmp_path if lang == "es" else tmp_path / "en"
    html = (folder / "datos.html").read_text(encoding="utf-8")
    for name in sp.PROVINCES:
        anchor = f"provincia-{provincias.slug(name)}"
        assert f'<option value="{anchor}">{name}' in html and f'id="{anchor}"' in html
