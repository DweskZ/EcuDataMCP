"""IPC weights and the personal index, checked against what INEC published.

fixtures/ipc_noviembre_2026.json holds the total, divisions and groups of INEC's
own workbooks (tabulados of November 2026 and spliced series), read on
2026-12-31. The published rates are those of Boletín Técnico 11-2026-IPC.
"""

import copy
import io
import json
import re
import zipfile
from pathlib import Path

import httpx
import pytest
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from openpyxl import Workbook

from helpers.guia import sugerir
from helpers.sources import inec_client, ipc_client
from tools.ipc import register_ipc_tools

INEC = json.loads(
    (Path(__file__).parent / "fixtures" / "ipc_noviembre_2026.json").read_text(encoding="utf-8")
)
TABULADOS = (
    "https://www.ecuadorencifras.gob.ec/documentos/web-inec/Inflacion/2026/noviembre/"
    "Tabulados_y_series_historicas_Excel.zip"
)
DOMINIOS = {"Nacional": "nacional", "Quito": "quito"}


def _libro(tabla: dict) -> bytes:
    """The sheet as INEC lays it out: an index sheet first, a title block, a source line."""
    wb = Workbook()
    portada = wb.active
    portada.title = "Contenido"
    portada.append(["TABULADOS DEL IPC"])
    ws = wb.create_sheet("1.Índice")
    ws.append(["CUADRO N° 1 | Contenido"])
    ws.append(["ÍNDICE DE PRECIOS AL CONSUMIDOR (IPC) BASE JULIO 2025 - JUNIO 2026 = 100"])
    ws.append([])
    ws.append(tabla["headers"])
    for fila in tabla["rows"]:
        ws.append(fila)
    ws.append(["Producto", "0111101", "Arroz", *[1.0] * (len(tabla["headers"]) - 3)])
    ws.append([])
    ws.append(["Fuente: Índice de Precios al Consumidor (IPC)"])
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def _servir_zip(httpx_mock, url: str, archivos: dict[str, bytes]) -> None:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for nombre, contenido in archivos.items():
            zf.writestr(nombre, contenido)
    datos = buf.getvalue()

    def responder(request: httpx.Request) -> httpx.Response:
        desde, hasta = re.fullmatch(r"bytes=(\d*)-(\d*)", request.headers["Range"]).groups()
        fin = min(int(hasta), len(datos) - 1) if desde else len(datos) - 1
        inicio = int(desde) if desde else max(len(datos) - int(hasta), 0)
        return httpx.Response(
            206,
            content=datos[inicio : fin + 1],
            headers={"Content-Range": f"bytes {inicio}-{fin}/{len(datos)}"},
        )

    httpx_mock.add_callback(responder, url=url, is_reusable=True, is_optional=True)


@pytest.fixture
def servir(httpx_mock, monkeypatch):
    """INEC's page and its two .zip files, with the real figures of two domains."""

    def _servir(datos=INEC, enlace=TABULADOS):
        async def pagina(url):
            assert url == ipc_client.PAGINA_URL
            return {"archivos": [{"url": enlace}]}

        monkeypatch.setattr(inec_client, "get_publicacion_files", pagina)
        for url, clave, prefijo in (
            (TABULADOS, "mensual", "DECON_02_IPC_ind_var_{}_CCIF_2026_11.xlsx"),
            (ipc_client._EMPALME_URL, "empalme", "DECON_05_IPC_ind_var_emp_{}_CCIF_2026_07.xlsx"),
        ):
            _servir_zip(
                httpx_mock,
                url,
                {f"libros/{prefijo.format(d)}": _libro(t[clave]) for d, t in datos.items()},
            )

    ipc_client.clear_caches()
    yield _servir
    ipc_client.clear_caches()


@pytest.fixture
def ask(servir):
    async def _ask(tool, **kwargs):
        servir()
        mcp = MCPServer("test")
        register_ipc_tools(mcp)
        result = await mcp._tool_manager.get_tool(tool).fn(**kwargs)
        return result.content[0].text, result.structured_content

    return _ask


@pytest.fixture
def ipc():
    """Both domains already parsed, for the calculations alone."""

    def _ipc(dominio="Nacional"):
        def leer(clave):
            t = INEC[dominio][clave]
            return ipc_client.leer_hoja(
                {"headers": t["headers"], "rows": [[str(c) for c in f] for f in t["rows"]]}
            )

        mensual, empalme = leer("mensual"), leer("empalme")
        ipc_client.comprobar(mensual)
        peso = mensual["Total"]["peso"]
        rubros = {
            c: {
                **r,
                "peso": r["peso"] / peso * 100,
                "indices": {**empalme[c]["indices"], **r["indices"]},
            }
            for c, r in mensual.items()
        }
        return {"rubros": rubros, "meses": sorted(rubros["Total"]["indices"])}

    return _ipc


# --- Against the published CPI ---


@pytest.mark.parametrize("dominio", DOMINIOS)
def test_official_weights_give_back_the_published_index_exactly(ipc, dominio):
    datos = ipc(dominio)
    meses = [m for m in datos["meses"] if m >= ipc_client.BASE_NUEVA]
    assert len(meses) == 5
    for nivel in ("division", "grupo"):
        pesos = {c: r["peso"] for c, r in datos["rubros"].items() if r["nivel"] == nivel}
        assert sum(pesos.values()) == pytest.approx(100, abs=1e-9)
        for mes in meses:
            publicado = datos["rubros"]["Total"]["indices"][mes]
            assert ipc_client.costo(pesos, datos["rubros"], mes) / 100 == pytest.approx(
                publicado, abs=1e-9
            )


def test_no_spending_reproduces_the_monthly_rate_of_the_bulletin(ipc):
    for periodo, desde, publicada in (("2026-11", "2026-10", 0.16), ("2026-10", "2026-09", 0.33)):
        r = ipc_client.indice_personal(ipc(), None, periodo, desde)
        assert round(r["inflacion_personal_pct"], 2) == publicada
        assert r["diferencia_pp"] == 0
        assert r["verificacion"]["brecha_pp"] == 0
    quito = ipc_client.indice_personal(ipc("Quito"), None, "2026-11", "2026-10")
    assert round(quito["inflacion_personal_pct"], 2) == 0.22


@pytest.mark.parametrize(
    ("periodo", "publicada"),
    [
        ("2026-07", 1.39),
        ("2026-08", 1.12),
        ("2026-09", 1.34),
        ("2026-10", 1.39),
        ("2026-11", 2.00),
    ],
)
def test_annual_rate_beside_the_published_one(ipc, periodo, publicada):
    r = ipc_client.indice_personal(ipc(), None, periodo)
    assert r["desde"] == ipc_client.un_anio_antes(periodo)
    assert round(r["inflacion_oficial_pct"], 2) == publicada
    # The year crosses the change of basket, so the match is close, not exact.
    assert 0 < abs(r["diferencia_pp"]) < 0.11
    assert r["verificacion"]["brecha_pp"] == r["diferencia_pp"]


# --- The calculation ---


def _dos_rubros():
    """Invented: food doubles and clothing stays, from July to August 2026."""
    rubros = {
        "Total": ("total", 100.0, 120.0, 150.0),
        "01": ("division", 50.0, 100.0, 200.0),
        "011": ("grupo", 40.0, 100.0, 200.0),
        "03": ("division", 50.0, 100.0, 100.0),
    }
    return {
        "meses": ["2026-07", "2026-08"],
        "rubros": {
            c: {"nivel": n, "nombre": c, "peso": p, "indices": {"2026-07": a, "2026-08": b}}
            for c, (n, p, a, b) in rubros.items()
        },
    }


def test_spending_is_at_the_prices_of_the_last_month():
    # USD 100 of food today cost 50 a month ago; clothing still costs 100.
    r = ipc_client.indice_personal(_dos_rubros(), {"01": 100, "03": 100}, desde="2026-07")

    assert r["inflacion_personal_pct"] == round((200 / 150 - 1) * 100, 4)
    assert r["inflacion_oficial_pct"] == 25
    assert [(d["codigo"], d["peso_pct"], d["variacion_pct"]) for d in r["rubros"]] == [
        ("01", 50, 100),
        ("03", 50, 0),
    ]
    assert sum(d["aporte_pp"] for d in r["rubros"]) == pytest.approx(33.3333)
    assert r["serie"] == [
        {"periodo": "2026-07", "indice_personal": 100, "indice_oficial": 100},
        {"periodo": "2026-08", "indice_personal": 133.3333, "indice_oficial": 125},
    ]


def test_amounts_and_percentages_give_the_same_rate(ipc):
    dolares = ipc_client.indice_personal(ipc(), {"01": 300, "041": 200, "07": 0})
    partes = ipc_client.indice_personal(ipc(), {"1": 60, " 041 ": 40})

    assert dolares["inflacion_personal_pct"] == partes["inflacion_personal_pct"]
    assert {d["codigo"] for d in dolares["rubros"]} == {"01", "041"}


def test_one_category_alone_moves_as_its_index(ipc):
    r = ipc_client.indice_personal(ipc(), {"07": 50})

    assert r["inflacion_personal_pct"] == r["rubros"][0]["variacion_pct"]


@pytest.mark.parametrize(
    ("gasto", "mensaje"),
    [
        ({"99": 10}, "'99' no es una división ni un grupo"),
        ({"Total": 10}, "'Total' no es una división"),
        ({"01": -1}, "cero o más"),
        ({"01": float("nan")}, "cero o más"),
        ({"1": 10, "01": 10}, "está dos veces"),
        ({"01": 10, "011": 5}, "ya está dentro de la división 01"),
        ({"01": 0}, "al menos un monto"),
        ({}, "al menos un monto"),
    ],
)
def test_spending_that_cannot_be_priced_is_refused(ipc, gasto, mensaje):
    with pytest.raises(ValueError, match=mensaje):
        ipc_client.indice_personal(ipc(), gasto)


@pytest.mark.parametrize(
    ("periodo", "desde", "mensaje"),
    [
        ("2026-12", "", "periodo='2026-12' no está disponible"),
        ("noviembre", "", "usa AAAA-MM entre 2025-07 y 2026-11"),
        ("2026-05", "", "desde='2025-05' no está disponible"),
        ("2026-08", "2026-08", "debe ser anterior"),
    ],
)
def test_months_out_of_range_are_refused(ipc, periodo, desde, mensaje):
    with pytest.raises(ValueError, match=mensaje):
        ipc_client.indice_personal(ipc(), None, periodo, desde)


# --- A workbook that changed ---


@pytest.mark.parametrize(
    ("cambio", "mensaje"),
    [
        (lambda t: t["rows"].pop(1), "trae 12 divisiones"),
        (lambda t: t["rows"][1].__setitem__(-1, 250.0), "no se obtiene el IPC publicado"),
        (lambda t: t["rows"][1].__setitem__(-1, ""), "le faltan índices de 2026-11"),
        (lambda t: t["headers"].__setitem__(3, "Peso"), "todas las ponderaciones"),
        (lambda t: t["headers"].__setitem__(1, "Código"), "columnas esperadas"),
    ],
)
async def test_a_changed_workbook_is_an_error_not_a_figure(servir, cambio, mensaje):
    datos = copy.deepcopy(INEC)
    tabla = datos["Nacional"]["mensual"]
    tabla["rows"].sort(key=lambda f: f[0] != "General" and f[0] != "División")
    cambio(tabla)
    servir(datos)

    with pytest.raises(ValueError, match=mensaje):
        await ipc_client.get_ipc("nacional")


async def test_spliced_series_without_a_month_is_an_error(servir):
    datos = copy.deepcopy(INEC)
    datos["Nacional"]["empalme"]["rows"][5][-1] = ""
    servir(datos)

    with pytest.raises(ValueError, match="le faltan meses"):
        await ipc_client.get_ipc("nacional")


async def test_page_without_the_workbook_is_an_error(servir):
    servir(enlace="https://www.ecuadorencifras.gob.ec/otro.pdf")

    with pytest.raises(ValueError, match="no enlaza los tabulados"):
        await ipc_client.get_ipc("nacional")


# --- The tools ---


async def test_weights_tool_scales_a_city_to_its_own_basket(ask):
    text, data = await ask("ipc_ponderaciones", ciudad="quito")

    assert data["periodo"] == "2026-11"
    assert len(data["filas"]) == 14
    total, alimentos = data["filas"][:2]
    assert (total["codigo"], total["ponderacion_pct"], total["indice"]) == ("Total", 100, 101.562)
    # 0.0515 of the national basket over Quito's 0.3172.
    assert alimentos["ponderacion_pct"] == 16.2449
    assert "01 Alimentos y bebidas no alcohólicas: 16,24 % de la canasta" in text


async def test_weights_tool_lists_the_groups(ask):
    _, data = await ask("ipc_ponderaciones", nivel="grupo")

    assert len(data["filas"]) == 44
    assert "041" in {f["codigo"] for f in data["filas"]}


async def test_personal_tool_states_both_rates_and_its_limits(ask):
    text, data = await ask("ipc_indice_personal", gasto={"01": 300, "041": 250, "07": 60})

    assert data["canasta"] == "gasto indicado"
    assert data["inflacion_oficial_pct"] == pytest.approx(2.0014, abs=1e-4)
    personal = f"{data['inflacion_personal_pct']:.2f}".replace(".", ",")
    assert f"de 2025-11 a 2026-11: {personal} %" in text
    assert "Inflación oficial: 2,00 %" in text
    assert "no es una estadística oficial" in text
    assert "da 2,02 % frente al 2,00 %" in text
    assert "julio de 2027" not in text


async def test_personal_tool_in_a_city_says_whose_annual_rate_it_is(ask):
    text, _ = await ask("ipc_indice_personal", gasto={"01": 1}, ciudad="quito")

    assert "precios: Quito" in text
    assert "desde julio de 2027" in text


async def test_no_splice_note_when_both_months_use_the_current_basket(ask):
    text, data = await ask("ipc_indice_personal", periodo="2026-11", desde="2026-07")

    assert data["canasta"] == "canasta oficial del INEC"
    assert data["diferencia_pp"] == 0
    assert "canasta de 2014" not in text


async def test_personal_tool_passes_on_the_reason(ask):
    with pytest.raises(ToolError, match="^El grupo 011 ya está dentro"):
        await ask("ipc_indice_personal", gasto={"01": 1, "011": 1})


def test_guide_offers_the_personal_rate_after_the_published_one():
    llamadas = [s["llamada"].split("(")[0] for s in sugerir("inflación personal")]

    assert llamadas[:2] == ["search_inec_publicaciones", "ipc_indice_personal"]
    assert "ipc_indice_personal" not in str(sugerir("personal del IESS") + sugerir("gasto público"))
