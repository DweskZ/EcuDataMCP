"""Tests for web/scripts/snapshot_datos.py with the tool layer replaced by a fake.

Run from web/: ``uv run --with pytest pytest tests``. Nothing here touches the
network or imports the MCP server.
"""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

import pytest

WEB = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WEB / "scripts"))

import snapshot_datos as sd

# Canned tool results, shapes copied from real structured responses.

BCE = {
    "indicador": "Riesgo País",
    "unidad": "Puntos Básicos",
    "periodicidad": "D",
    "datos": [
        {"fecha": "2026-12-17", "valor": 565.63},
        {"fecha": "2026-12-18", "valor": "      549.26"},
    ],
}
CENACE = {
    "periodo": "Jueves, 17 de diciembre de 2026",
    "resumen": {
        "PRODUCCIÓN TOTAL": 106752,
        "EXPORTACIÓN": 62,
        "IMPORTACIÓN": 103,
        "HIDRÁULICA": 76805,
        "TÉRMICA": 29207,
        "R. NO CONVENCIONAL": 637,
    },
}
EEASA = {
    "url": "https://www.eeasa.com.ec/trabajos-programados/",
    "filas": [
        {
            "fecha_texto": "sábado, 19 - diciembre - 2026",
            "horario": ["09:00-13:00"],
            "sectores": "PARROQUIA IZAMBA DEL CANTÓN AMBATO",
        }
    ],
}
CORTES = {
    "archivos": [
        {
            "archivo": "1",
            "titulo": "Suspensión lunes 21",
            "fecha": "2026-12-18",
            "url": "https://x/1",
        },
    ]
}
SISMOS = {
    "total": 1,
    "feed_desde": "2026-11-17T01:00:00+00:00",
    "url_fuente": "https://www.igepn.edu.ec/portal/eventos/www/events.csv",
    "events": [
        {
            "id": "igepn2026a",
            "magnitud": 3.5,
            "profundidad_km": 12.8,
            "latitud": -1.83,
            "longitud": -79.1,
            "tiempo_local": "2026-12-16T03:57:37-05:00",
            "localizacion": "a 14 km de San Miguel, Bolivar",
        }
    ],
}
CLIMA = {
    "url_fuente": "https://www.inamhi.gob.ec/",
    "pronostico": {
        "localidad": "Guayaquil",
        "fecha": "2026-12-19",
        "temp_min_c": 25.5,
        "temp_max_c": 31.0,
        "periodos": [{"periodo": "Mañana", "condicion": "Parcial nublado dia"}],
    },
}
RESULTS = {
    "get_bce_indicador_diario": BCE,
    "get_cenace_tablero": CENACE,
    "get_cortes_horarios": EEASA,
    "search_cortes": CORTES,
    "search_sismos": SISMOS,
    "get_tiempo_inamhi": CLIMA,
}


def fake_caller(failing: set[str] = frozenset()):
    async def call(name: str, **args):
        if name in failing:
            raise RuntimeError(f"{name} timed out")
        return RESULTS[name]

    return call


@pytest.fixture(autouse=True)
def without_the_monitor(monkeypatch):
    """These items have their own tests, in test_economia.py and test_provincias.py."""
    monkeypatch.setattr(sd.snapshot_economia, "plan", lambda call: {})
    monkeypatch.setattr(sd.snapshot_provincias, "plan", lambda call: {})


def test_every_item_is_fetched_with_its_call_and_source():
    data, warnings, refreshed = asyncio.run(sd.snapshot(fake_caller(), {}))

    assert warnings == []
    assert refreshed == 12
    riesgo = data["cards"]["economia"]["riesgo_pais"]
    assert riesgo["puntos"] == [["2026-12-17", 565.63], ["2026-12-18", 549.26]]
    assert riesgo["llamada"] == {
        "tool": "get_bce_indicador_diario",
        "args": {"archivo": "datos_formulario.json", "codigo": "1", "ultimos_n": 90},
    }
    assert riesgo["url"].endswith("datos_formulario.json")
    assert data["cards"]["electricidad"]["ayer"]["hidraulica"] == 76805
    assert data["cards"]["cortes"]["eeasa"]["avisos"][0]["horario"] == "09:00-13:00"
    assert data["cards"]["clima"]["guayaquil"]["llamada"]["args"]["provincia"] == "Guayas"


def test_a_failed_item_keeps_its_previous_version():
    previous, _, _ = asyncio.run(sd.snapshot(fake_caller(), {}))
    old_quakes = previous["cards"]["sismos"]["ultimos_30_dias"]

    data, warnings, refreshed = asyncio.run(sd.snapshot(fake_caller({"search_sismos"}), previous))

    assert data["cards"]["sismos"]["ultimos_30_dias"] == old_quakes
    assert len(warnings) == 1 and warnings[0].startswith("sismos/ultimos_30_dias")
    assert refreshed == 11


def test_a_source_that_goes_back_keeps_the_newer_figures(monkeypatch):
    previous, _, _ = asyncio.run(sd.snapshot(fake_caller(), {}))
    old_file = {**BCE, "datos": BCE["datos"][:1]}
    monkeypatch.setitem(RESULTS, "get_bce_indicador_diario", old_file)

    data, warnings, _ = asyncio.run(sd.snapshot(fake_caller(), previous))

    assert data["cards"]["economia"] == previous["cards"]["economia"]
    assert any("ends before the saved one (2026-12-17)" in w for w in warnings)


def test_a_forecast_without_a_temperature_keeps_the_previous_one(monkeypatch):
    previous, _, _ = asyncio.run(sd.snapshot(fake_caller(), {}))
    incomplete = {**CLIMA, "pronostico": {**CLIMA["pronostico"], "temp_min_c": None}}
    monkeypatch.setitem(RESULTS, "get_tiempo_inamhi", incomplete)

    data, warnings, _ = asyncio.run(sd.snapshot(fake_caller(), previous))

    assert data["cards"]["clima"] == previous["cards"]["clima"]
    assert all(w.startswith("clima/") for w in warnings) and warnings


def test_quakes_keep_the_total_and_a_short_feed_start():
    cut = {**SISMOS, "total": 250, "aviso": "El feed solo trae sismos desde 2026-11-17"}

    async def call(name: str, **args):
        assert args["limit"] <= 100  # the tool clamps anything above
        return cut

    item = asyncio.run(sd.fetch_sismos(call))
    assert item["total"] == 250
    assert item["cobertura_desde"] == "2026-11-17"


def test_a_failed_item_without_previous_version_is_left_out():
    data, warnings, _ = asyncio.run(sd.snapshot(fake_caller({"get_cenace_tablero"}), {}))

    assert data["cards"]["electricidad"] == {}
    assert len(warnings) == 2


def test_main_writes_the_file_and_exits_3_when_nothing_refreshed(tmp_path):
    out = tmp_path / "datos.json"
    argv = ["--previous", str(tmp_path / "none.json"), "--out", str(out)]

    assert sd.main(argv, call=fake_caller()) == 0
    assert json.loads(out.read_text(encoding="utf-8"))["cards"]["economia"]

    assert sd.main(argv, call=fake_caller(set(RESULTS))) == 3


def test_an_item_the_live_copy_lacks_comes_from_the_committed_one():
    live = {"cards": {"sismos": {"ultimos_30_dias": {"total": 2}}}}
    saved = {"cards": {"sismos": {"ultimos_30_dias": {"total": 1}}, "clima": {"x": {"fecha": "a"}}}}
    found = sd.with_new_items(live, saved)["cards"]
    assert found["sismos"]["ultimos_30_dias"]["total"] == 2
    assert found["clima"] == {"x": {"fecha": "a"}}
    assert {"monitor", "provincias"} <= set(sd.committed()["cards"])
