import re

import pytest

from helpers import intl_http
from helpers.sources import inamhi_tiempo_client as client
from tools import get_tiempo_inamhi as tool

_BASE = "https://servicios.inamhi.gob.ec/wp-json/inamhi/v1"
_REALTIME = re.compile(re.escape(_BASE) + r"/tiempo-real/-?[\d.]+/-?[\d.]+")
_FORECAST = f"{_BASE}/pronostico"
_WARNINGS = f"{_BASE}/advertencias"


def _station(codigo: str, km: float, age: float | None, mm15: float | None = 0) -> dict:
    return {
        "codigo": codigo,
        "nombre": f"ESTACION {codigo}",
        "id_estacion": 1,
        "distancia_km": km,
        "referencia": True,
        "precipitacion_mm": 1.5 if mm15 is not None else None,
        "lluvia_15min_mm": mm15,
        "mm_h": 0.4 if mm15 else 0,
        "observado_local": "2026-11-29 17:50",
        "antiguedad_minutos": age,
        "nota": "en la ciudad",
    }


# Shapes of live answers on 2026-11-29 (Quito, Taisha), trimmed.
_REALTIME_QUITO = {
    "status": "drizzle",
    "source": "5min",
    "near_km": 15,
    "max_age_minutes": 20,
    "stations": [
        _station("M0002", 15.6, 3.7),
        _station("M0024", 5.3, 3.7, mm15=0.2),
        _station("M0003", 17.0, 45.0),  # older than max_age_minutes
        _station("M5172", 9.0, None, mm15=None),  # no reading at all
        "not a station",
    ],
    "temp": {"now_c": 16.1, "stations": 5, "fuente": "ciudad", "aproximada": False, "km": None},
    "updated_at": "2026-11-29T22:54:00+00:00",
}
_REALTIME_EMPTY = {
    "status": "unknown",
    "source": "horario",
    "near_km": 15,
    "max_age_minutes": 190,
    "stations": [],
    "temp": {"now_c": 22.3, "stations": 1, "fuente": "cercana", "aproximada": True, "km": 86},
}
_FORECAST_BODY = {
    "count": 3,
    "items": [
        {
            "locality_name": "Quito",
            "province": "Pichincha",
            "date": "2026-11-29",
            "latitude": -0.2201641,
            "longitude": -78.5123274,
            "min_temperature": "10",
            "max_temperature": "21",
            "periods": [
                {"period_name": "Mañana", "condition_name": "Parcial nublado dia"},
                {"period_name": "Tarde", "condition_name": "Lluvia y chubasco dia"},
            ],
        },
        {
            "locality_name": "Macas",
            "province": "Morona Santiago",
            "date": "2026-11-29",
            "latitude": -2.3,
            "longitude": -78.12,
            "min_temperature": "19",
            "max_temperature": "25",
            "periods": [],
        },
        {"locality_name": "Sin coordenadas", "latitude": None, "longitude": None},
    ],
}
_WARNINGS_BODY = {
    "alerts": [],
    "checked_at": "2026-11-29T22:50:22+00:00",
    "sources": [
        {
            "source": "advertencia",
            "attempts": [{"url": "https://www.inamhi.gob.ec/pronostico/advertencia.pdf"}],
            "downloaded": True,
            "text_chars": 3,
            "result": "no se encontraron la vigencia o el fenómeno",
        },
        {"source": "corto_plazo", "result": "no se encontraron la vigencia o el fenómeno"},
    ],
}


@pytest.fixture(autouse=True)
def isolate(monkeypatch):
    async def fake_sleep(seconds: float) -> None:
        return None

    monkeypatch.setattr(intl_http, "_sleep", fake_sleep)
    caches = (client._realtime_cache, client._forecast_cache, client._warnings_cache)
    for c in caches:
        c.clear()
    yield
    for c in caches:
        c.clear()


def test_realtime_splits_current_and_stale_stations():
    result = client.parse_realtime(_REALTIME_QUITO)

    assert [s["codigo"] for s in result["estaciones"]] == ["M0024", "M0002"]
    assert [s["codigo"] for s in result["estaciones_sin_dato"]] == ["M5172", "M0003"]
    assert result["estaciones_lloviendo"] == 1
    assert result["estaciones"][0]["intensidad_mm_h"] == 0.4
    assert result["temperatura_c"] == 16.1
    assert result["temperatura_aproximada"] is False


def test_realtime_tolerates_garbage():
    result = client.parse_realtime(["unexpected"])

    assert result["estaciones"] == []
    assert result["antiguedad_maxima_minutos"] == 20


def test_nearest_forecast_picks_the_closest_locality():
    near_quito = client.nearest_forecast(_FORECAST_BODY, -0.10, -78.52)
    near_taisha = client.nearest_forecast(_FORECAST_BODY, -2.48, -77.39)

    assert near_quito["localidad"] == "Quito"
    assert near_quito["temp_max_c"] == 21.0
    assert near_quito["distancia_km"] < 15
    assert near_quito["periodos"][1] == {"periodo": "Tarde", "condicion": "Lluvia y chubasco dia"}
    assert near_taisha["localidad"] == "Macas"
    assert near_taisha["distancia_km"] > 50
    assert client.nearest_forecast({"items": []}, 0, 0) is None


async def test_get_tiempo_calls_only_the_three_read_routes(httpx_mock):
    httpx_mock.add_response(url=_REALTIME, json=_REALTIME_QUITO)
    httpx_mock.add_response(url=_FORECAST, json=_FORECAST_BODY)
    httpx_mock.add_response(url=_WARNINGS, json=_WARNINGS_BODY)

    result = await client.get_tiempo(-0.104, -78.5192)

    assert result["errores"] == {}
    assert result["pronostico"]["localidad"] == "Quito"
    assert result["advertencias"]["activas"] == []
    assert result["advertencias"]["lectura"][0]["fuente"] == "advertencia"
    paths = sorted(str(r.url.path) for r in httpx_mock.get_requests())
    assert paths == [
        "/wp-json/inamhi/v1/advertencias",
        "/wp-json/inamhi/v1/pronostico",
        "/wp-json/inamhi/v1/tiempo-real/-0.104/-78.519",
    ]
    # `refresh` would make INAMHI download its warning PDFs again.
    assert all("refresh" not in r.url.params for r in httpx_mock.get_requests())
    for forbidden in ("registro", "redes/actualizar", "inconsistencias"):
        assert all(forbidden not in p for p in paths)


async def test_one_failing_route_does_not_hide_the_others(httpx_mock):
    httpx_mock.add_response(url=_REALTIME, json=_REALTIME_EMPTY)
    httpx_mock.add_response(url=_FORECAST, json=_FORECAST_BODY)
    httpx_mock.add_response(url=_WARNINGS, status_code=404, text="Not found")

    result = await client.get_tiempo(-2.4757, -77.3914)

    assert result["advertencias"] is None
    assert "advertencias" in result["errores"]
    assert result["pronostico"]["localidad"] == "Macas"
    assert result["tiempo_real"]["estaciones"] == []


async def test_every_route_failing_is_an_error(httpx_mock):
    for url in (_REALTIME, _FORECAST, _WARNINGS):
        httpx_mock.add_response(url=url, status_code=404, text="Not found")

    with pytest.raises(ValueError, match="La API del INAMHI no respondió"):
        await client.get_tiempo(-0.2, -78.5)


async def test_point_outside_ecuador_is_refused():
    with pytest.raises(ValueError, match="fuera de Ecuador"):
        await client.get_tiempo(40.4, -3.7)


async def test_tool_text_marks_borrowed_temperature_and_empty_area(httpx_mock):
    httpx_mock.add_response(url=_REALTIME, json=_REALTIME_EMPTY)
    httpx_mock.add_response(url=_FORECAST, json=_FORECAST_BODY)
    httpx_mock.add_response(url=_WARNINGS, json=_WARNINGS_BODY)

    lat, lon, _place = tool._locate("", "", -2.4757, -77.3914)
    data = await client.get_tiempo(lat, lon)
    text = tool._text(data)

    assert "temperatura 22.3 °C (aproximada, de una estación a 86.0 km)" in text
    assert "Ninguna estación del INAMHI a esa distancia." in text
    assert "Pronóstico oficial 2026-11-29 para Macas (Morona Santiago)" in text
    # The server could not read either PDF, so "no warnings" would be a guess.
    assert "Sin advertencias" not in text
    assert "No se pudieron leer todas las advertencias" in text
    assert "https://www.inamhi.gob.ec/pronostico/advertencia.pdf" in text


def test_warnings_read_by_the_server_carry_no_alarm():
    result = client.parse_warnings(
        {"alerts": [], "sources": [{"source": "a", "text_chars": 900, "result": "sin vigencia"}]}
    )

    assert "aviso" not in result
    assert result["lectura"][0]["leida"] is True
    assert "aviso" in client.parse_warnings(None)


_FORECAST_GUAYAQUIL = {
    "items": [
        {
            "locality_name": "Guayaquil",
            "province": "Guayas",
            "date": "2026-12-24",
            "latitude": -2.1894128,
            "longitude": -79.8890662,
            "min_temperature": "25",
            "max_temperature": "34",
            "periods": [],
        }
    ]
}


async def test_canton_is_read_at_its_city_not_at_the_centroid(httpx_mock):
    # Guayaquil's centroid is 40 km from the city, with no station in range.
    httpx_mock.add_response(url=f"{_BASE}/tiempo-real/-2.189/-79.889", json=_REALTIME_QUITO)
    httpx_mock.add_response(url=_FORECAST, json=_FORECAST_GUAYAQUIL)
    httpx_mock.add_response(url=_WARNINGS, json=_WARNINGS_BODY)

    lat, lon, place = tool._locate("Guayaquil", "", None, None)
    data = await client.get_tiempo(lat, lon, canton=place["nombre"])

    assert data["punto"]["referencia"] == "localidad"
    assert data["pronostico"]["distancia_km"] == 0.0
    assert len(data["tiempo_real"]["estaciones"]) == 2
    text = tool._text({"canton": place, **data})
    assert "Guayaquil (Guayas), localidad del INAMHI -2.1894128, -79.8890662" in text


def test_locality_point_ignores_homonyms_and_unknown_names():
    assert client.locality_point(_FORECAST_GUAYAQUIL, "Guayaquil", 0.9, -78.0) is None
    assert client.locality_point(_FORECAST_GUAYAQUIL, "Daule", -2.2, -79.9) is None
    assert client.locality_point(None, "Guayaquil", -2.2, -79.9) is None


async def test_forecast_with_minimum_above_maximum_is_flagged(httpx_mock):
    # Ibarra, 2026-12-24: INAMHI published min 24 and max 23.
    item = _FORECAST_GUAYAQUIL["items"][0] | {"min_temperature": "24", "max_temperature": "23"}
    httpx_mock.add_response(url=_REALTIME, json=_REALTIME_EMPTY)
    httpx_mock.add_response(url=_FORECAST, json={"items": [item]})
    httpx_mock.add_response(url=_WARNINGS, json=_WARNINGS_BODY)

    assert "mínima mayor que la máxima" in tool._text(await client.get_tiempo(-2.19, -79.89))
