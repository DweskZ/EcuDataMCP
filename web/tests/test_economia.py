"""Tests for the economy part of datos.html: economia.py and scripts/snapshot_economia.py.

Run from web/: ``uv run --with pytest pytest tests``. Nothing here touches the
network or imports the MCP server.
"""

from __future__ import annotations

import asyncio
import copy
import json
import re
import sys
from pathlib import Path

import pytest

WEB = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(WEB), str(WEB / "scripts")]

import build
import economia
import snapshot_economia as se

SNAPSHOT = json.loads((build.DATA / "datos.json").read_text(encoding="utf-8"))
ES, EN = economia.Words("es"), economia.Words("en")


@pytest.fixture
def cards() -> dict:
    return copy.deepcopy(SNAPSHOT["cards"])


def page(cards: dict, lang: str = "es") -> dict:
    found = economia.build(cards, SNAPSHOT["generado"], lang)
    return {s.id: s for s in found["sections"]} | {"next": found["next"]}


def text(section: economia.Section) -> str:
    return " ".join([section.finding, *section.notes]).replace("\u00a0", " ")


# %% Arithmetic


def test_the_change_over_a_year_chains_four_quarters():
    changes = {"2025-T4": 1.0, "2026-T1": 2.0, "2026-T2": -1.0, "2026-T3": 0.5}
    expected = (1.01 * 1.02 * 0.99 * 1.005 - 1) * 100
    assert economia.chained(changes) == {"2026-T3": pytest.approx(expected)}
    # A quarter without a figure gives no change, not a wrong one.
    del changes["2026-T1"]
    assert economia.chained(changes) == {}


def test_a_change_over_a_year_compares_the_same_month():
    data = {"2025-09": 100.0, "2025-11": 50.0, "2026-09": 110.0, "2026-10": 200.0}
    assert economia.change_over_year(data) == {"2026-09": pytest.approx(10)}


def test_twelve_months_are_summed_only_when_all_are_there():
    months = {economia.month_before("2026-10", n): 1.0 for n in range(12)}
    assert economia.last_12(months) == {"2026-10": 12.0}
    del months["2026-02"]
    assert economia.last_12(months) == {}


# %% Words


def test_words_follow_the_rounded_value():
    assert ES.moved(1.84, "subió", "bajó") == "subió 1,8\u00a0%"
    assert EN.moved(-1.84, "rose", "fell") == "fell 1.8%"
    assert ES.moved(-0.04, "subió", "bajó") == "no cambió"
    assert ES.signed(-0.04) == "0,0\u00a0%"
    assert ES.millions(-26.4) == "−US$\u00a026 millones"
    assert EN.the("2026-T3") == "the third quarter of 2026"
    assert ES.the("2026-10") == "octubre de 2026"


def test_a_fall_reads_as_a_fall(cards):
    gdp = cards["monitor"]["pib"]
    gdp["puntos"] = [[p, -1.0] for p, _ in gdp["puntos"]]
    assert text(page(cards)["actividad"]).startswith("La economía se contrajo 3,9 %")
    assert "The economy shrank 3.9%" in text(page(cards, "en")["actividad"])


# %% The page


@pytest.mark.parametrize("lang", ["es", "en"])
def test_every_section_has_its_figures_with_period_and_source(cards, lang):
    sections = page(cards, lang)
    sections.pop("next")
    for s in sections.values():
        assert s.finding and s.charts and s.tiles, s.id
        assert all(tile.period for tile in s.tiles), s.id
        assert s.sources and all(x["url"].startswith("https://") for x in s.sources), s.id
        assert not s.late, s.id
    assert sum(len(s.tiles) for s in sections.values()) == 12


@pytest.mark.parametrize("name", ["pib", "inflacion", "empleo", "crudo", "deuda_externa"])
def test_a_missing_item_empties_only_its_section(cards, name):
    whole = page(cards)
    del cards["monitor"][name]
    found = page(cards)
    empty = {k for k, s in found.items() if k != "next" and not s.finding}
    assert len(empty) == 1
    same = set(whole) - empty - {"next"}
    assert all(found[k].finding == whole[k].finding for k in same)


def test_a_source_that_stopped_answering_is_said(cards):
    cards["monitor"]["empleo"]["consultado"] = "2026-12-20T11:00:00+00:00"
    found = page(cards)
    assert "20 de diciembre de 2026" in found["empleo"].late
    assert not found["precios"].late


def test_the_chart_table_has_every_figure_and_breaks_at_a_gap():
    values = {"2026-01": 1.0, "2026-02": 2.0, "2026-04": 3.0, "2026-05": 4.0}
    drawn = economia.chart("x", [economia.Line("a", values)], ES, ES.percent)
    assert drawn.count("<polyline") == 2
    assert drawn.count('<th scope="row">') == 5
    assert "<td>sin dato</td>" in drawn


def test_the_axis_keeps_the_decimal_of_a_half_step_that_starts_below_zero():
    w = economia.Words("es")
    line = economia.Line("x", {"2026-01": -0.4, "2026-02": 1.9})

    html = economia.chart("t", [line], w, w.signed, columns=True)

    assert re.findall(r">([^<]*)</p>", html) == [
        f"{economia.MINUS}0,5",
        "0,0",
        "0,5",
        "1,0",
        "1,5",
        "2,0",
    ]


def test_calendar_leaves_out_what_is_past_and_what_the_page_does_not_show():
    def release(day: str, name: str) -> dict:
        return {
            "fecha": day,
            "nombre": name,
            "periodicidad": "Trimestral",
            "periodo_referencia": "",
        }

    item = {
        "hasta": "2027-03-31",
        "url": "https://x",
        "llamada": {"tool": "search_bce_calendario", "args": {}},
        "consultado": "2026-12-31T11:00:00+00:00",
        "publicaciones": [
            release("2027-03-31", "Reporte de las Remesas"),
            release("2026-12-30", "Reporte de las Remesas"),
            release("2027-01-15", "Something the page does not show"),
        ],
    }
    found = economia.upcoming(item, "2026-12-31", ES)
    assert [row["day"] for row in found["rows"]] == ["31 de marzo de 2027"]
    assert economia.upcoming(None, "2026-12-31", ES)["rows"] == []


@pytest.mark.parametrize("lang", ["es", "en"])
def test_the_page_builds_with_the_economy_and_without_it(lang, tmp_path, monkeypatch):
    data = tmp_path / "data"
    data.mkdir()
    for f in build.DATA.rglob("*"):
        if f.is_file():
            target = data / f.relative_to(build.DATA)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(f.read_bytes())
    monkeypatch.setattr(build, "DATA", data)
    monkeypatch.setattr(build, "SITE", tmp_path / "site")
    folder = tmp_path / "site" / ("" if lang == "es" else "en")

    build.render_lang(build.build_env(), lang)
    html = (folder / "datos.html").read_text(encoding="utf-8")
    ids = set(re.findall(r'id="([^"]+)"', html))
    links = re.findall(r'<a href="#([^"]+)"', html)
    assert links and set(links) <= ids
    assert len(re.findall(r'id="[^"]+"', html)) == len(ids)
    # Links from before the two pages were one still land somewhere.
    assert {"economia", "petroleo", "electricidad", "cortes", "sismos", "clima"} <= ids
    assert "{{" not in html

    # A new year starts before the BCE posts its calendar.
    snapshot = copy.deepcopy(SNAPSHOT)
    snapshot["generado"] = "2027-01-01T11:05:00+00:00"
    (data / "datos.json").write_text(json.dumps(snapshot), encoding="utf-8")
    build.render_lang(build.build_env(), lang)
    html = (folder / "datos.html").read_text(encoding="utf-8")
    assert ("no trae más fechas" if lang == "es" else "has no more dates") in html

    # The saved copy of the first run after a merge has no monitor yet.
    del snapshot["cards"]["monitor"]
    (data / "datos.json").write_text(json.dumps(snapshot), encoding="utf-8")
    build.render_lang(build.build_env(), lang)
    html = (folder / "datos.html").read_text(encoding="utf-8")
    assert "eco-tiles" not in html and 'id="sismos"' in html


# %% The fetches


def answering(**results):
    async def call(name: str, **args):
        return results[name]

    return call


def test_series_dates_become_periods():
    data = {
        "periodicidad": "T",
        "datos": [
            {"fecha": "2026-01-01", "valor": 1.5},
            {"fecha": "2026-06-30", "valor": "  2.5"},
        ],
    }
    call = answering(get_bce_indicador_diario=data)
    found = asyncio.run(se.fetch_series(call, "datos_bpa.json", "542", 24))
    assert found["puntos"] == [["2026-T1", 1.5], ["2026-T2", 2.5]]
    assert found["url"].endswith("datos_bpa.json")

    data["periodicidad"] = "M"
    found = asyncio.run(se.fetch_series(call, "datos.json", "805", 24))
    assert [p for p, _ in found["puntos"]] == ["2026-01", "2026-06"]


def test_two_values_for_one_date_are_refused():
    data = {"periodicidad": "M", "datos": [], "fechas_en_conflicto": ["2026-01-01"]}
    with pytest.raises(ValueError, match="two values"):
        asyncio.run(se.fetch_series(answering(get_bce_indicador_diario=data), "x.json", "1", 2))


def test_an_answer_without_figures_is_an_error():
    data = {"periodicidad": "M", "datos": []}
    with pytest.raises(RuntimeError, match="no points"):
        asyncio.run(se.fetch_series(answering(get_bce_indicador_diario=data), "x.json", "1", 2))


def test_gdp_keeps_the_industries_apart():
    data = {
        "series": [
            {"label": "Producto Interno Bruto (PIB)", "valores": {"2026-II": 0.4, "2026-III": 2.3}},
            {"label": "Exportaciones de bienes", "valores": {"2026-III": 9}},
            {"label": "Comercio", "valores": {"2026-II": None, "2026-III": 1}},
        ]
    }
    found = asyncio.run(se.fetch_gdp(answering(get_indicador_bce=data)))
    assert found["puntos"] == [["2026-T2", 0.4], ["2026-T3", 2.3]]
    assert found["industrias"] == {"Comercio": [["2026-T3", 1.0]]}


def test_activity_reads_the_months_and_skips_the_footnotes():
    call = answering(
        get_bce_pagina_archivos={
            "archivos": [
                {"formato": "PDF", "url": "https://x/a.pdf"},
                {"formato": "XLSX", "url": "https://x/a.xlsx"},
            ]
        },
        read_zip_member={
            "headers": ["Fecha", "Otra", "IMAEc"],
            "rows": [["2026.Sep", "9", "4.4"], ["2026.oct", "9", "1.8"], ["Fuente: BCE.", "", ""]],
        },
    )
    found = asyncio.run(se.fetch_activity(call))
    assert found["puntos"] == [["2026-09", 4.4], ["2026-10", 1.8]]
    assert found["url"] == "https://x/a.xlsx"


def test_foreign_debt_skips_the_totals_of_a_year():
    data = {
        "encabezados": [
            "Período",
            "SALDO FINAL — TOTAL — n",
            "DEUDA TOTAL Porcentajes del PIB — TOTAL",
        ],
        "filas": [["2025", "50000", "38.5"], ["2026 Octubre", "53056.1", "39.2"]],
        "tabla": {"url": "https://x/iem.xlsx"},
    }
    found = asyncio.run(se.fetch_foreign_debt(answering(get_bce_iem_table=data)))
    assert found["puntos"] == [["2026-10", 39.2]]
    assert found["millones"] == [["2026-10", 53056.1]]
