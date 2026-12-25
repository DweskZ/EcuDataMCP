import httpx
import pytest

from helpers.cache import TtlCache
from helpers.sources import (
    arcgis_client,
    arcotel_client,
    minedec_client,
    mit_client,
    msp_precios_client,
)

# -- ARCOTEL series ---------------------------------------------------------------


def test_series_key_reads_the_code_and_name():
    assert arcotel_client.series_key("3-1-1-Cuentas-internet-fijos-y-moviles_jun_2026_V2.xlsx") == (
        "3.1.1",
        "Cuentas internet fijos y moviles",
    )
    assert arcotel_client.series_key(
        "15.1.-Listado_Radioaficionados_Mes_Septiembre_2026-1.xlsx"
    ) == (
        "15.1",
        "Listado Radioaficionados",
    )
    assert (
        arcotel_client.series_key("Informe_Series_Tel_Fija_Sep2026.xlsx")[0]
        == "informe_series_tel_fija"
    )
    assert arcotel_client.series_key("RI-1700-1800-Jul-Sep-2026.xlsx") is None


def test_parse_series_media_keeps_the_newest_real_series():
    base = "https://www.arcotel.gob.ec/wp-content/uploads/2026"
    items = [
        {
            "date": "2026-10-29T10:00:00",
            "source_url": f"{base}/10/1.1.1-Lineas-activas-por-servicio_y_Densidad_septiembre_2026.xlsx",
        },
        {
            "date": "2026-10-05T10:00:00",
            "source_url": f"{base}/10/1.1.1-Lineas-activas-por-servicio_y_Densidad_agosto_2026.xlsx",
        },
        {
            "date": "2025-12-29T10:00:00",
            "source_url": f"{base}/12/1-Formulario-observaciones-OTECEL.xls",
        },
        {
            "date": "2023-12-20T10:00:00",
            "source_url": f"{base}/12/2.1.181223-OBSERVACIONES-PRI.xlsx",
        },
        {
            "date": "2026-10-13T10:00:00",
            "source_url": f"{base}/10/5.1.1-Usuarios-enlaces-SPT_septiembre_2026.xls",
        },
    ]

    series = arcotel_client.parse_series_media(items)

    assert [s["codigo"] for s in series] == ["1.1.1", "5.1.1"]
    assert series[0]["url"].endswith("septiembre_2026.xlsx")
    assert series[0]["versiones_vistas"] == 2
    assert series[1]["formato"] == "XLS"


# -- MSP prices -----------------------------------------------------------------


def test_msp_price_releases_carry_their_cutoff_date():
    items = [
        {
            "date": "2026-10-30T09:00:00",
            "source_url": "https://www.salud.gob.ec/wp-content/uploads/2026/10/Consolidado-precios-techo-actualizado-2026-10-30.xlsx",
        },
        {
            "date": "2021-09-21T09:00:00",
            "source_url": "https://www.salud.gob.ec/wp-content/uploads/2021/09/Consolidado-precios-techo-actualizado-2021-08-23..xlsx",
        },
        {
            "date": "2019-03-28T09:00:00",
            "source_url": "https://www.salud.gob.ec/wp-content/uploads/2019/03/LISTADO.pdf",
        },
    ]

    files = msp_precios_client.parse_media(items, "precios_techo")

    assert [f["fecha_corte"] for f in files] == ["2026-10-30", "2021-08-23"]
    assert files[1]["titulo"] == "Consolidado precios techo actualizado 2021 08 23"
    assert {f["tipo"] for f in files} == {"precios_techo"}


_PAST_LAST_PAGE = {"code": "rest_post_invalid_page_number", "data": {"status": 400}}


def _media(base: str, name: str, n: int) -> list[dict]:
    return [
        {"date": "2026-10-30T09:00:00", "source_url": f"{base}/{name}-{i}.xlsx"} for i in range(n)
    ]


@pytest.mark.parametrize(
    ("client", "search"),
    [
        (msp_precios_client, msp_precios_client.search_precios),
        (arcotel_client, arcotel_client.search_series_estadisticas),
    ],
)
async def test_a_400_on_the_first_media_page_is_an_error_not_an_empty_list(
    client, search, monkeypatch, httpx_mock
):
    for name in ("_cache", "_series_cache"):
        if hasattr(client, name):
            monkeypatch.setattr(client, name, TtlCache(ttl_seconds=60))
    httpx_mock.add_response(
        status_code=400, json={"code": "rest_invalid_param"}, is_reusable=True, is_optional=True
    )

    with pytest.raises(httpx.HTTPStatusError):
        await search()


async def test_msp_paging_stops_at_the_400_past_the_last_page(monkeypatch, httpx_mock):
    monkeypatch.setattr(msp_precios_client, "_cache", TtlCache(ttl_seconds=60))
    base = "https://www.salud.gob.ec/wp-content/uploads/2026/10"

    def respond(request):
        params = request.url.params
        if params["page"] != "1":
            return httpx.Response(400, json=_PAST_LAST_PAGE)
        return httpx.Response(200, json=_media(base, params["search"], 100))

    httpx_mock.add_callback(respond, is_reusable=True)

    result = await msp_precios_client.search_precios()

    assert len(result["archivos"]) == 200


async def test_arcotel_paging_tolerates_the_400_past_the_last_page(monkeypatch, httpx_mock):
    monkeypatch.setattr(arcotel_client, "_series_cache", TtlCache(ttl_seconds=60))
    url = "https://www.arcotel.gob.ec/wp-content/uploads/2026/10/1.1.1-Lineas-activas_agosto_2026.xlsx"

    def respond(request):
        if request.url.params["page"] != "1":
            return httpx.Response(400, json=_PAST_LAST_PAGE)
        return httpx.Response(200, json=[{"date": "2026-10-05T10:00:00", "source_url": url}])

    httpx_mock.add_callback(respond, is_reusable=True)

    result = await arcotel_client.search_series_estadisticas()

    assert [a["codigo"] for a in result["archivos"]] == ["1.1.1"]


# -- MIT road status --------------------------------------------------------------


def test_mit_home_links_the_daily_road_report():
    page = (
        '<a href="http://www.mit.gob.ec/wp-content/uploads/downloads/2017/04/Plan_Estrategico.pdf">x</a>'
        '<div id="banner"><a href="https://www.mit.gob.ec/wp-content/uploads/downloads/2026/11/RVE_VIE06NOV.pdf" target="_self">'
    )

    [report] = mit_client.parse_home(page)

    assert report["fecha"] == "2026-11-06"
    assert report["titulo"] == "Informe Red Vial Estatal 06 NOV 2026"


@pytest.mark.parametrize(
    ("folder", "name", "fecha", "titulo"),
    [
        ("2026/08", "RVE_MAR01SEP", "2026-09-01", "Informe Red Vial Estatal 01 SEP 2026"),
        ("2026/12", "RVE_VIE01ENE", "2027-01-01", "Informe Red Vial Estatal 01 ENE 2027"),
        ("2026/11", "RVE_VIE06MAR", None, "Informe Red Vial Estatal 06 MAR"),
    ],
)
def test_mit_date_comes_from_the_file_name(folder, name, fecha, titulo):
    base = "https://www.mit.gob.ec/wp-content/uploads/downloads"

    [report] = mit_client.parse_home(f'<a href="{base}/{folder}/{name}.pdf">')

    assert (report["fecha"], report["titulo"]) == (fecha, titulo)


# -- MINEDEC base-de-datos --------------------------------------------------------

_BASES = """
<a href="//educacion.gob.ec/wp-content/uploads/downloads/2025/04/MINEDUC_RegistrosAdministrativos_2024-2025-Inicio.xlsx"><img></a>
<a href="//educacion.gob.ec/wp-content/uploads/downloads/2025/04/2_MINEDUC_RegistrosAdministrativos_2024-2025Inicio.csv"><img></a>
<a href="https://educacion.gob.ec/wp-content/uploads/downloads/2025/03/3MINEDUC_diccionario_RegistroAdministrativo_2024-2025Inicio.xlsx"><img></a>
<a href="https://educacion.gob.ec/wp-content/uploads/downloads/2019/02/Manual-MAIS-CE.pdf">Manual</a>
<a class="downloadlink" href="https://educacion.gob.ec/wp-content/plugins/download-monitor/download.php?id=3256">1993-1994 (4320)</a>
<a class="downloadlink" href="https://educacion.gob.ec/wp-content/plugins/download-monitor/download.php?id=22597">Conectividad de instituciones educativas fiscales con fines pedag&oacute;gicos (489)</a>
"""


def test_parse_bases_classifies_registers_and_downloads():
    files = minedec_client.parse_bases(_BASES)

    by_tipo = {f["tipo"]: f for f in files}
    assert set(by_tipo) == {
        "registro_xlsx",
        "registro_csv",
        "diccionario",
        "historico_1993_2007",
        "tematico",
    }
    assert by_tipo["registro_csv"]["url"].startswith("https://educacion.gob.ec/")
    assert (by_tipo["registro_csv"]["periodo"], by_tipo["registro_csv"]["corte"]) == (
        "2024-2025",
        "Inicio",
    )
    assert (
        by_tipo["tematico"]["titulo"]
        == "Conectividad de instituciones educativas fiscales con fines pedagógicos"
    )
    assert by_tipo["historico_1993_2007"]["periodo"] == "1993-1994"
    assert not any("MAIS" in f["url"] for f in files)


# -- MSP ArcGIS -------------------------------------------------------------------


async def test_msp_layers_are_listed_with_their_ids():
    result = await arcgis_client.search_capas("msp", query="reproductiva")

    assert [c["capa"] for c in result["capas"]] == ["indicadores_ssr"]
    assert arcgis_client._entry("msp", "establecimientos_rpis")["url"].endswith(
        "/rpis_202501_p/FeatureServer/0"
    )
