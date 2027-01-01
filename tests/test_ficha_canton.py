"""get_ficha_canton: one canton joined across six sources, each with its own state."""

import asyncio
import json
from pathlib import Path
from typing import Any

import pytest
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from helpers.geo_data import list_cantones
from helpers.sources import ficha_canton, luces_nocturnas
from tools import get_ficha_canton
from tools.get_ficha_canton import register_get_ficha_canton_tool

# Name and total, in the SRI's order (January to November 2026, read 2026-12-31).
_SRI_FILAS = [
    linea.split("|")
    for linea in (Path(__file__).parent / "fixtures" / "sri_recaudacion_cantones_2026_11.txt")
    .read_text(encoding="utf-8")
    .splitlines()
]
_IESS = [ficha_canton._IESS_ANIO, ficha_canton._IESS_MES, ficha_canton._IESS_REGIMEN]


def _canton(codigo: str) -> dict[str, Any]:
    return next(c for c in list_cantones() if c["codigo"] == codigo)


def _tabla_sri(filas=_SRI_FILAS, filtro="(Todas)") -> dict[str, Any]:
    """The pivot as read_zip_member returns it, with the whole total in one month."""
    return {
        "headers": ["Provincia / Cantón", "01_Enero", "02_Febrero", "Total Recaudación"],
        "preamble": [
            "ENERO - FEBRERO 2026",
            f"Grupo_Impuesto | {filtro}",
            "Descripcion Impuesto | (Todas)",
            "Gran_Contribuyente | (Todas) | NOTA METODOLÓGICA",
        ],
        "rows": [
            *([nombre, total, "", total] for nombre, total in filas),
            ["", "", "", ""],
            ["Versión 1_Noviembre 2026 (actualizada 09/12/2026)", "", "", ""],
        ],
    }


def _tabla_inec() -> dict[str, Any]:
    meses = [f"{anio}-{mes:02d}-01 00:00:00" for anio in (2024, 2025) for mes in range(1, 13)]
    meses += ["2026-01-01 00:00:00", "2026-02-01 00:00:00"]
    return {
        "headers": ["Provincia de ocurrencia", "Código cantón_DPA", "Cantón de ocurrencia", *meses],
        "rows": [
            ["Azuay", "0101", "Cuenca", *["1"] * 26],
            ["Manabí", "1317", "Pedernales", *["4"] * 26],
            ["Total Nacional", "", "Total Nacional", *["5"] * 26],
            ["", "", "", *[""] * 26],
        ],
    }


@pytest.fixture(autouse=True)
def fuentes(monkeypatch):
    """Every source stubbed with its real shape; tests replace the one they need."""
    ficha_canton._tablas.clear()
    luces_nocturnas._cache.clear()
    lecturas: list[str] = []

    async def leer_luces(url):
        fila = {"periodo": 2024, "suma": 10.0, "sin_quema_5km": 10.0, "sitios_quema": 776}
        return {"1317": [fila]}

    async def query_indicador(indicador, campos, filtros=None, limite=500, fuente="sut"):
        lecturas.append("iess")
        assert (indicador, fuente) == ("afiliados_activos_cantonal", "iess")
        if filtros is None:
            filas = [
                {ficha_canton._IESS_PROVINCIA: p, ficha_canton._IESS_CANTON: c}
                for p, c in (
                    ("MANABÍ", "PEDERNALES"),
                    ("PICHINCHA", "DISTRITO METROPOLITANO DE QUITO"),
                    (None, "ZONA EN ESTUDIO: JUVAL (CAÑAR-CHIMBORAZO)"),
                )
            ]
        else:
            assert filtros == {
                ficha_canton._IESS_PROVINCIA: "MANABÍ",
                ficha_canton._IESS_CANTON: "PEDERNALES",
            }
            # The IESS's own figures for Pedernales.
            filas = [
                dict(zip([*_IESS, ficha_canton._IESS_MEDIDA], fila, strict=True))
                for fila in (
                    (2026, "NOVIEMBRE", "Con Relacion De Dependencia", 4022),
                    (2026, "NOVIEMBRE", "Sin Relacion De Dependencia", 405),
                    (2026, "NOVIEMBRE", "Trabajo No Remunerado Del Hogar", 4600),
                    (2026, "NOVIEMBRE", "Voluntarios", 84),
                    (2026, "ENERO", "Con Relacion De Dependencia", 1),
                    (2025, "DICIEMBRE", "Con Relacion De Dependencia", 2),
                    (2025, "NOVIEMBRE", "Con Relacion De Dependencia", 4071),
                )
            ]
        return {"filas": filas, "truncado": False}

    async def search_estadisticas_recaudacion(query="", limit=30, offset=0):
        return {"archivos": [{"url": "https://sri.test/canton.xlsx", "format": "XLSX"}]}

    async def read_zip_member(url, member, max_rows=50, sheet=""):
        lecturas.append(url)
        if url == "https://sri.test/canton.xlsx":
            assert (member, sheet) == ("", "1")
            return _tabla_sri()
        assert url.endswith("/2026/022026_Cifras_Seguridad.zip")
        assert member == "022026_Tabulados Seguridad.xlsx"
        assert sheet == "2.homicidios_canton" or sheet in ficha_canton._ROBOS.values()
        return _tabla_inec()

    async def get_publicacion_files(post):
        base = "https://inec.test/justicia_crimen"
        return {
            "url": "https://inec.test/justicia-y-crimen/",
            "archivos": [
                {"url": f"{base}/2025/112025_Cifras_Seguridad.zip"},
                {"url": f"{base}/2026/022026_Cifras_Seguridad.zip"},
                {"url": f"{base}/2026/otro.pdf"},
            ],
        }

    async def list_zip_contents(url):
        return {
            "members": [
                {"name": "022026_Cifras_Seguridad.pdf"},
                {"name": "022026_Tabulados Seguridad.xlsx"},
            ]
        }

    async def get_clima(latitud, longitud, desde="", hasta="", **_):
        # NASA's own values for Pedernales, October 2025 to November 2026.
        lluvia = [1.73, 0.93, 0.63, 5.5, 7.82, 5.68, 3.48, 1.96, 1.83, 0.6, 0.31, 1.6, 4.11, 7.62]
        temperatura = [25.02, 25.19, 25.49, 25.24, 25.31, 25.82, 25.57]
        temperatura += [26.29, 26.68, 27.41, 27.98, 27.9, 27.89, 27.21]
        periodos = ["2025-10", "2025-11", "2025-12", *(f"2026-{m:02d}" for m in range(1, 12))]
        return {
            "punto": {"latitud": latitud, "longitud": longitud, "elevacion_m": 141.64},
            "registros": [
                {"periodo": p, "lluvia": ll, "temperatura": t}
                for p, ll, t in zip(periodos, lluvia, temperatura, strict=True)
            ],
            "fuentes_datos": ["MERRA2"],
        }

    monkeypatch.setattr(ficha_canton.sut_powerbi_client, "query_indicador", query_indicador)
    monkeypatch.setattr(
        ficha_canton.sri_client, "search_estadisticas_recaudacion", search_estadisticas_recaudacion
    )
    monkeypatch.setattr(ficha_canton, "read_zip_member", read_zip_member)
    monkeypatch.setattr(ficha_canton, "list_zip_contents", list_zip_contents)
    monkeypatch.setattr(ficha_canton.inec_client, "get_publicacion_files", get_publicacion_files)
    monkeypatch.setattr(ficha_canton.nasa_power_client, "get_clima", get_clima)
    monkeypatch.setattr(luces_nocturnas, "_leer", leer_luces)
    return lecturas


def _server() -> MCPServer:
    server = MCPServer("test")
    register_get_ficha_canton_tool(server)
    return server


async def _json(**arguments) -> dict[str, Any]:
    result = await _server().call_tool("get_ficha_canton", {**arguments, "format": "json"})
    return json.loads(result.content[0].text)


async def test_joins_the_seven_sources_with_their_periods():
    ficha = await _json(canton="Pedernales")
    s = ficha["secciones"]

    assert ficha["canton"]["codigo"] == "1317"
    assert {name: section["estado"] for name, section in s.items()} == dict.fromkeys(
        (
            *("poblacion", "empleo_formal", "recaudacion", "homicidios", "robos", "clima"),
            "luces_nocturnas",
        ),
        "ok",
    )
    assert s["poblacion"]["habitantes"] == _canton("1317")["poblacion"]
    assert s["empleo_formal"]["periodo"] == "2026-11"
    assert s["empleo_formal"]["con_relacion_de_dependencia"] == 4022
    assert s["empleo_formal"]["afiliados_activos"] == 9111
    assert s["empleo_formal"]["un_anio_antes"]["periodo"] == "2025-11"
    assert s["empleo_formal"]["variacion_anual_pct"] == -1.2
    assert s["recaudacion"]["recaudacion_usd"] == 3994979.47
    assert s["recaudacion"]["periodo"] == "2026-01 a 2026-02"
    assert s["recaudacion"]["version"].startswith("Versión 1_Noviembre 2026")
    # In January the SRI still publishes the year before.
    assert "año en curso" not in s["recaudacion"]["nota"]
    assert s["homicidios"]["por_anio"] == [
        {"anio": 2024, "meses": 12, "homicidios": 48},
        {"anio": 2025, "meses": 12, "homicidios": 48},
        {"anio": 2026, "meses": 2, "homicidios": 8},
    ]
    # The same figures in each of the six robbery sheets of the mock.
    assert s["robos"]["por_anio"][0] == {
        "anio": 2024,
        "meses": 12,
        "total": 288,
        **dict.fromkeys(ficha_canton._ROBOS, 48),
    }
    # The last 12 months, not the 14 the source returned.
    assert s["clima"]["periodo"] == "2025-12 a 2026-11"
    assert s["clima"]["meses"] == 12
    assert s["clima"]["lluvia_mm"] == 1237.3
    for section in s.values():
        assert section["fuente"] and section["url_fuente"] and section["nota"]


async def test_the_text_marks_an_incomplete_year_and_gives_each_period():
    result = await _server().call_tool("get_ficha_canton", {"canton": "1317"})
    text = result.content[0].text

    assert (
        "4,022 trabajadores en relación de dependencia (-1.2 % frente a 4,071 en 2025-11)" in text
    )
    assert "9,111 afiliados activos en total" in text
    assert "2026 (2 meses): 8" in text
    assert "2025: 48" in text
    assert "Recaudación de impuestos, 2026-01 a 2026-02" in text


async def test_a_failed_source_says_why_and_keeps_the_others(monkeypatch):
    async def down(*_args, **_kwargs):
        raise ConnectionError("sin conexión")

    monkeypatch.setattr(ficha_canton.sri_client, "search_estadisticas_recaudacion", down)
    s = (await _json(canton="Pedernales"))["secciones"]

    assert s["recaudacion"] == {"estado": "error", "detalle": "ConnectionError: sin conexión"}
    assert s["homicidios"]["estado"] == "ok"
    text = (await _server().call_tool("get_ficha_canton", {"canton": "1317"})).content[0].text
    assert "No disponible: ConnectionError: sin conexión" in text


async def test_a_slow_source_does_not_hold_back_the_others(monkeypatch):

    async def slow(*_args, **_kwargs):
        await asyncio.sleep(5)

    monkeypatch.setattr(get_ficha_canton, "_SECTION_TIMEOUT_SECONDS", 0.05)
    monkeypatch.setattr(ficha_canton.nasa_power_client, "get_clima", slow)
    s = (await _json(canton="Pedernales"))["secciones"]

    assert s["clima"]["estado"] == "error"
    assert "No respondió" in s["clima"]["detalle"]
    assert s["poblacion"]["estado"] == "ok"


async def test_provisional_rain_carries_a_warning(monkeypatch):
    final = ficha_canton.nasa_power_client.get_clima

    async def provisional(*args, **kwargs):
        return {**await final(*args, **kwargs), "fuentes_datos": ["MERRA2", "GEOSIT"]}

    assert "provisionales" not in (await _json(canton="1317"))["secciones"]["clima"]["nota"]
    monkeypatch.setattr(ficha_canton.nasa_power_client, "get_clima", provisional)
    assert "provisionales" in (await _json(canton="1317"))["secciones"]["clima"]["nota"]


async def test_a_canton_no_source_lists_has_no_figure_instead_of_a_zero():
    s = (await _json(canton="Sevilla Don Bosco"))["secciones"]

    assert {section["estado"] for section in s.values()} == {"sin_dato"}
    assert all(section["detalle"] for section in s.values())


async def test_the_tables_are_read_once(fuentes):
    await _json(canton="Pedernales")
    first = list(fuentes)
    await _json(canton="Pedernales")

    # SRI's file, the homicide sheet and the six robbery sheets.
    assert len([x for x in first if x.startswith("http")]) == 8
    # Only the canton's own IESS series is asked for again.
    assert fuentes[len(first) :] == ["iess"]


@pytest.mark.parametrize(
    ("arguments", "codigo"),
    [
        ({"canton": "1701"}, "1701"),
        ({"canton": "El Empalme"}, "0908"),
        ({"canton": "Francisco de Orellana"}, "2201"),
        ({"canton": "durán"}, "0907"),
        ({"canton": "Olmedo", "provincia": "Manabí"}, "1318"),
        ({"canton": "Bolívar", "provincia": "Carchi"}, "0402"),
    ],
)
def test_finds_a_canton_by_code_or_any_of_its_names(arguments, codigo):
    found = get_ficha_canton._find_canton(arguments["canton"], arguments.get("provincia", ""))
    assert found["codigo"] == codigo


@pytest.mark.parametrize("canton", ["Olmedo", "Atlantis", "()"])
async def test_an_unclear_canton_is_an_error(canton):
    with pytest.raises(ToolError, match="cant"):
        await _json(canton=canton)


def test_every_canton_of_the_sri_table_finds_its_code():
    tabla = ficha_canton.leer_recaudacion(_tabla_sri())
    missing = {c["codigo"] for c in list_cantones()} - set(tabla["cantones"])

    # Created in 2024, and the four areas without a canton of their own.
    assert missing == {"1413", "9001", "9003", "9004", "9006"}
    assert tabla["nacional"] == 22816900862.34
    # Provinces that share their name with a canton, in both orders.
    assert tabla["cantones"]["1101"]["total"] == 97424982.68  # Loja, Loja
    assert tabla["cantones"]["1601"]["total"] == 19038037.63  # Pastaza, Pastaza
    assert tabla["cantones"]["1311"]["total"] == 2636443.28  # Pichincha, Manabí
    assert tabla["cantones"]["0402"]["total"] == 1571743.16  # Bolívar, Carchi
    # Not the USD 18.93 the SRI lists under Esmeraldas.
    assert tabla["cantones"]["2302"]["total"] == 5636099.13


def test_a_filtered_or_broken_sri_table_is_refused():
    with pytest.raises(ValueError, match="no trae todos los impuestos"):
        ficha_canton.leer_recaudacion(_tabla_sri(filtro="IVA"))
    with pytest.raises(ValueError, match="no suman el total nacional"):
        ficha_canton.leer_recaudacion(_tabla_sri([f for f in _SRI_FILAS if f[0] != "PEDERNALES"]))
    tabla = _tabla_sri()
    tabla["headers"][1] = "Enero"
    with pytest.raises(ValueError, match="no se reconocen los meses"):
        ficha_canton.leer_recaudacion(tabla)


def test_homicides_that_do_not_add_up_are_refused():
    tabla = _tabla_inec()
    tabla["rows"][0][3] = "9"
    with pytest.raises(ValueError, match="no suman el total nacional"):
        ficha_canton.leer_homicidios(tabla)


async def test_an_iess_regime_that_is_renamed_is_an_error_not_a_zero(monkeypatch):
    monkeypatch.setattr(ficha_canton, "_IESS_DEPENDENCIA", "Otro")
    section = (await _json(canton="Pedernales"))["secciones"]["empleo_formal"]

    assert section["estado"] == "error"
    assert "régimen" in section["detalle"]
