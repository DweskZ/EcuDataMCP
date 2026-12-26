import re

import httpx
import pytest

from helpers.sources import msp_gacetas_client as client

_WP_URL = re.compile(rf"^{re.escape(client._WP_API_URL)}\?.*search=gaceta")

# Slugs as the live search returned them on 2026-11-04: several families per
# series, an unrelated news post, and an empty landing page that matches no
# series.
_POSTS = [
    {
        "slug": "gacetas-vectoriales-2026",
        "link": "https://www.salud.gob.ec/gacetas-vectoriales-2026/",
    },
    {"slug": "gaceta-etas-se-2022", "link": "https://www.salud.gob.ec/gaceta-etas-se-2022/"},
    {"slug": "brotes", "link": "https://www.salud.gob.ec/brotes/"},
    {
        "slug": "gacetas-inmunoprevenibles-2025",
        "link": "https://www.salud.gob.ec/gacetas-inmunoprevenibles-2025/",
    },
    {
        "slug": "gacetas-epidemiologicas-2",
        "link": "https://www.salud.gob.ec/gacetas-epidemiologicas-2/",
    },
    {
        "slug": "ministerio-presenta-gaceta",
        "link": "https://www.salud.gob.ec/ministerio-presenta-gaceta/",
    },
]

_VECTORIALES = """
<table>
<tr><td><a href="https://www.salud.gob.ec/wp-content/uploads/2026/10/ETV_Gaceta_42.pdf">42</a></td></tr>
<tr><td><a href="https://www.salud.gob.ec/wp-content/uploads/2026/10/ETV_Gaceta_42.pdf">42</a></td></tr>
<tr><td><a href="https://www.salud.gob.ec/wp-content/uploads/2025/06/Eventos-FA-SE-24.pdf">FA</a></td></tr>
<tr><td><a href="//www.salud.gob.ec/wp-content/uploads/downloads/2019/03/VECTORES-10_20.pdf">10</a></td></tr>
<tr><td><a href="http://instituciones.msp.gob.ec/images/gaceta1.pdf">2012</a></td></tr>
</table>
"""
_ETAS = '<a href="https://www.salud.gob.ec/wp-content/uploads/2022/12/ETAS-52.pdf">52</a>'
_BROTES = (
    '<a href="https://www.salud.gob.ec/wp-content/uploads/2022/10/5.-Gaceta-brotes_SE-34.pdf">x</a>'
)
_INMUNO = (
    '<a href="https://www.salud.gob.ec/wp-content/uploads/2025/12/'
    'Eventos-tosferina-CT_-DNVE-SE-48.pdf">x</a>'
)


@pytest.fixture(autouse=True)
def clear_cache():
    client._paginas_cache.clear()
    client._pagina_cache.clear()
    yield
    client._paginas_cache.clear()
    client._pagina_cache.clear()


@pytest.mark.parametrize(
    ("stem", "semana", "desde"),
    [
        ("Gaceta-EPV-SE-35", 35, None),
        ("Gaceta-EPV-SE-22-1", 22, None),
        ("indicadores-SIVE_2025-SE-01-53", 53, 1),
        ("BOLETIN-IRAG-ANO-2025-SE-01-SE45", 45, 1),
        ("Lepra-SE-01-03", 3, 1),
        ("5.-Gaceta-brotes-41", 41, None),
        ("ETV_Gaceta_42", 42, None),
        ("VECTORES-10_20", 10, None),
        ("INMUNO_03_2020", 3, None),
        ("gaceta_brotesSE31", 31, None),
        ("gaceta_epidemiologica_s30", 30, None),
        ("Eventos-INMUNOPREVENIBLES-DNVE-SE-341", 34, None),
        ("INMUNOPREVENIBLES-SE-81", 8, None),
        ("SEMANA-47", 47, None),
        ("Gaceta N35", 35, None),
        ("Gaceta-N36", 36, None),
        ("Neumonia", None, None),
        ("Gaceta-MNN-I-trimestre-2026", None, None),
        ("CIERRE-PROCESO-MM-2018", None, None),
    ],
)
def test_semana_handles_every_naming_convention(stem, semana, desde):
    assert client._semana(stem) == (semana, desde)


def test_slugs_map_to_series():
    assert (
        client._serie_de_slug("gacetas-enfermedades-transmitidas-por-agua-o-alimentos-2019")
        == "etas"
    )
    assert client._serie_de_slug("gacetas-epidemiologicas-2023") == "irag"
    assert client._serie_de_slug("informacion-de-enfermedades-de-la-piel-reemergentes") == (
        "piel_reemergentes"
    )
    assert client._serie_de_slug("gacetas-de-muerte-materna-2017") == "muerte_materna"
    assert client._serie_de_slug("gacetas-epidemiologicas-2") is None
    assert client._serie_de_slug("brotes-2023") == "brotes"


def test_series_candidatas_narrow_only_on_series_words():
    assert client._series_candidatas(["vectoriales", "2026"]) == {"vectoriales"}
    assert client._series_candidatas(["dengue"]) == {"vectoriales"}
    assert client._series_candidatas(["2026"]) == set(client._SERIES_BY_KEY)


async def test_search_gacetas_parses_classifies_and_dedups(httpx_mock):
    httpx_mock.add_response(url=_WP_URL, json=_POSTS, headers={"X-WP-TotalPages": "1"})
    httpx_mock.add_response(
        url="https://www.salud.gob.ec/gacetas-vectoriales-2026/", text=_VECTORIALES
    )
    httpx_mock.add_response(url="https://www.salud.gob.ec/gaceta-etas-se-2022/", text=_ETAS)
    httpx_mock.add_response(url="https://www.salud.gob.ec/brotes/", text=_BROTES)
    httpx_mock.add_response(
        url="https://www.salud.gob.ec/gacetas-inmunoprevenibles-2025/", text=_INMUNO
    )

    result = await client.search_gacetas()

    assert result["por_serie"] == {"brotes": 1, "etas": 1, "inmunoprevenibles": 1, "vectoriales": 3}
    assert result["paginas_con_error"] == []
    vect = [a for a in result["archivos"] if a["serie"] == "vectoriales"]
    old = next(a for a in vect if a["titulo"] == "VECTORES-10_20")
    assert old["url"].startswith("https://www.salud.gob.ec/wp-content/uploads/downloads/2019/")
    # Uploaded in 2019 but listed on the 2026 page: neither is a safe year.
    assert (old["anio"], old["anio_subida"], old["mes_subida"]) == (None, "2019", "03")
    assert old["anio_nota"] == "su página es de 2026 y se subió en 2019"
    assert old["semana"] == "10"
    assert next(a for a in vect if "FA" in a["titulo"])["tipo"] == "fiebre_amarilla"
    assert not any("instituciones.msp" in a["url"] for a in result["archivos"])
    inmuno = next(a for a in result["archivos"] if a["serie"] == "inmunoprevenibles")
    assert (inmuno["tipo"], inmuno["semana"]) == ("tosferina", "48")


async def test_search_gacetas_fetches_only_the_named_series(httpx_mock):
    httpx_mock.add_response(url=_WP_URL, json=_POSTS, headers={"X-WP-TotalPages": "1"})
    httpx_mock.add_response(url="https://www.salud.gob.ec/gaceta-etas-se-2022/", text=_ETAS)

    result = await client.search_gacetas("etas 52")

    assert [a["titulo"] for a in result["archivos"]] == ["ETAS-52"]


async def test_failed_page_is_reported_not_fatal(httpx_mock, monkeypatch):
    async def no_sleep(_):
        return None

    monkeypatch.setattr(client.asyncio, "sleep", no_sleep)
    httpx_mock.add_response(url=_WP_URL, json=_POSTS, headers={"X-WP-TotalPages": "1"})
    httpx_mock.add_response(
        url="https://www.salud.gob.ec/gacetas-vectoriales-2026/", text=_VECTORIALES
    )
    httpx_mock.add_response(url="https://www.salud.gob.ec/gaceta-etas-se-2022/", text=_ETAS)
    httpx_mock.add_response(
        url="https://www.salud.gob.ec/gacetas-inmunoprevenibles-2025/", text=_INMUNO
    )
    httpx_mock.add_response(
        url="https://www.salud.gob.ec/brotes/", status_code=503, is_reusable=True
    )

    result = await client.search_gacetas()

    assert result["paginas_con_error"] == ["https://www.salud.gob.ec/brotes/"]
    assert "incompleta" in result["nota"]


async def test_wp_api_is_paged(httpx_mock):
    httpx_mock.add_response(
        url=re.compile(rf"^{re.escape(client._WP_API_URL)}\?.*page=1&"),
        json=_POSTS[:1],
        headers={"X-WP-TotalPages": "2"},
    )
    httpx_mock.add_response(
        url=re.compile(rf"^{re.escape(client._WP_API_URL)}\?.*page=2&"),
        json=_POSTS[1:2],
        headers={"X-WP-TotalPages": "2"},
    )

    paginas = await client._fetch_paginas()

    assert [p["serie"] for p in paginas] == ["vectoriales", "etas"]


def test_unknown_host_is_not_salud():
    assert not client._is_salud_url(str(httpx.URL("https://salud.gob.ec.evil.com/x.pdf")))


async def test_unreachable_site_names_the_host(httpx_mock):
    httpx_mock.add_exception(httpx.ConnectTimeout(""), url=_WP_URL)

    with pytest.raises(ValueError, match=r"salud.gob.ec no respondió \(ConnectTimeout\)"):
        await client.search_gacetas("vih")


@pytest.mark.parametrize(
    ("stem", "slug", "subida", "anio", "nota"),
    [
        # Week 53 of 2025, uploaded in January 2026.
        ("Gaceta-EPV-SE-53", "gacetas-inmunoprevenibles-2025", "2026", "2025", None),
        # Every file of this page sits under 2017.
        ("VECTORES-SE-10", "gacetas-vectoriales-2018", "2017", "2018", None),
        # The template version is not a period.
        ("Eventos_Zoo_DNVE-SE-28_2026_v2025.3", "gacetas-zoonosis-2026", "2026", "2026", None),
        ("BOLETIN-IRAG-ANO-2022_2026_SE_10", "gacetas-irag-2026", "2026", "2026", None),
        ("Eventos-SE-34_2022", "brotes", "2022", "2022", None),
        ("5.-Gaceta-brotes_SE-34", "brotes", "2022", None, "ni el archivo ni su página"),
        ("TOXI-SE-37_2017", "gacetas-toxicos-2019", "2019", None, "dice 2017 y su página 2019"),
        ("SE-12", "sive-alerta-2018", "2013", None, "de 2018 y se subió en 2013"),
    ],
)
def test_anio_is_the_epidemiological_year_or_unknown(stem, slug, subida, anio, nota):
    result = client._anio(stem, f"https://www.salud.gob.ec/{slug}/", subida)

    assert result[0] == anio
    assert (nota in result[1]) if nota else result[1] is None


async def test_unknown_year_is_still_found_by_upload_year(httpx_mock):
    httpx_mock.add_response(url=_WP_URL, json=_POSTS[2:3], headers={"X-WP-TotalPages": "1"})
    httpx_mock.add_response(url="https://www.salud.gob.ec/brotes/", text=_BROTES)

    result = await client.search_gacetas("brotes 2022")

    assert [a["anio"] for a in result["archivos"]] == [None]
    assert "1 archivo(s) el año epidemiológico no es seguro" in result["nota"]


def _pagina(slug: str, *pdfs: str) -> tuple[dict, str]:
    url = f"https://www.salud.gob.ec/{slug}/"
    base = "https://www.salud.gob.ec/wp-content/uploads"
    return {"slug": slug, "link": url}, "".join(f'<a href="{base}/{p}.pdf">x</a>' for p in pdfs)


_ARCHIVO = [
    _pagina("gacetas-vectoriales-2019", "2019/10/ETV_Gaceta_41", "2019/10/ETV_Gaceta_42"),
    _pagina("gacetas-epidemiologicas-gaceta-general-2019", "2019/03/General-SE-10"),
    _pagina("gacetas-epidemiologicas-gaceta-general-2022", "2022/03/General-SE-11"),
    _pagina("gacetas-desnutricion-2016", "2016/05/DNT-SE-12"),
    _pagina("gacetas-muerte-materna-2024", "2024/02/MM-SE-4"),
]


@pytest.mark.parametrize(
    ("query", "titulos"),
    [
        # A year is not the name of a series, although some names carry one.
        ("2019", {"ETV_Gaceta_41", "ETV_Gaceta_42", "General-SE-10"}),
        ("general 2022", {"General-SE-11"}),
        ("desnutricion 2016", {"DNT-SE-12"}),
        ("gaceta 2019", {"ETV_Gaceta_41", "ETV_Gaceta_42", "General-SE-10"}),
        ("gacetas vectoriales 2019 semana 42", {"ETV_Gaceta_42"}),
        ("muerte materna de 2024", {"MM-SE-4"}),
        ("muerte_materna", {"MM-SE-4"}),
        # A whole number: not the 4 of 42 or 2024.
        ("semana 4", {"MM-SE-4"}),
        ("vectoriales 2030", set()),
    ],
)
async def test_years_and_generic_words_in_the_query(httpx_mock, query, titulos):
    httpx_mock.add_response(
        url=_WP_URL, json=[p for p, _ in _ARCHIVO], headers={"X-WP-TotalPages": "1"}
    )
    for pagina, html in _ARCHIVO:
        httpx_mock.add_response(url=pagina["link"], text=html, is_optional=True)

    result = await client.search_gacetas(query)

    assert {a["titulo"] for a in result["archivos"]} == titulos
