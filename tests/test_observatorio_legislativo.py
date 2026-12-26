import asyncio
import json

import pytest
from mcp.server.mcpserver import MCPServer

from helpers.sources import observatorio_legislativo_client as client
from helpers.sources.fcd_common import decode_csv
from tools import register_tools


def _fcd_csv(rows: list[list[str]]) -> bytes:
    """An export as FCD serves it: UTF-16LE cells joined by single-byte separators."""
    lines = []
    for row in rows:
        cells = []
        for cell in row:
            encoded = cell.encode("utf-16-le")
            cells.append(b'"' + encoded + b'"' if "," in cell or " " in cell else encoded)
        lines.append(b",".join(cells))
    return b"\n".join(lines) + b"\n"


# Shapes as the site served them on 2026-12-15, trimmed.
_TERMS = {
    "tema": [{"id": 328, "name": "Resoluciones"}, {"id": 226, "name": "Proyecto de Ley"}],
    "subtema": [{"id": 334, "name": "Acuerdos y resoluciones"}],
    "tipo": [{"id": 232, "name": "Resoluciones"}],
    "categoria_votacion": [{"id": 233, "name": "Aprobación acuerdos y resoluciones"}],
    "estado_votacion": [{"id": 346, "name": "Aprobado"}, {"id": 347, "name": "Rechazado"}],
    "partido_politico": [{"id": 453, "name": "Movimiento Acción Democrática Nacional - ADN"}],
    "bancada": [{"id": 438, "name": "ADN y Aliados"}],
    "circunscripcion": [{"id": 167, "name": "Azuay"}],
    "comision": [{"id": 88, "name": "Derecho a la Salud y Deporte"}],
    "genero": [{"id": 6, "name": "Femenino"}],
}
_VOTACIONES = [
    {
        "id": 15984,
        "link": "https://observatoriolegislativo.ec/votacion/a/",
        "title": {"rendered": "Aprobaci&oacute;n de la Resoluci&oacute;n de seguridad"},
        "tema": [328],
        "subtema": [334],
        "tipo": [],
        "categoria_votacion": [233],
        "estado_votacion": [346],
        "acf": {
            "nombre_corto": "Aprobación Resolución seguridad",
            "fecha": "21/05/2026",
            "numero": "3",
            "sesion_de_origen": {"ID": 1, "post_title": "Sesión No. 093-AN-2026 (21-05-2026)"},
        },
    },
    {
        "id": 15504,
        "link": "https://observatoriolegislativo.ec/votacion/b/",
        "title": {"rendered": "Aprobación de la Proforma del Presupuesto General del Estado 2026"},
        "tema": [226],
        "subtema": [],
        "tipo": [],
        "categoria_votacion": [],
        "estado_votacion": [],
        "acf": {
            "nombre_corto": "Proforma presupuesto 2026",
            "fecha": "29/11/2025",
            "numero": "5",
            "sesion_de_origen": {"ID": 2, "post_title": "Sesión No. 055-AN-2025 (29-11-2025)"},
        },
    },
]
_VOTO_CSV = _fcd_csv(
    [
        [
            "Votación",
            "Asambleísta Principal",
            "Organización Política",
            "Voto Suplente",
            "Suplente",
            "Voto",
        ],
        ["Resolución", "Acuña Vaca María Cristina", "ADN - Semilla", "", "", "SI"],
        [
            "Resolución",
            "Chávez Zavala Patricio",
            "Revolución Ciudadana",
            "Si",
            "Salazar Rosa",
            "NO",
        ],
        ["Resolución", "Pérez Juan", "Revolución Ciudadana", "", "", "AU"],
    ]
)
_PERFILES = [
    {
        "id": 15412,
        "link": "https://observatoriolegislativo.ec/perfil/munoz/",
        "title": {"rendered": "Muñoz Aroca Annie Christina"},
        "partido_politico": [453],
        "bancada": [438],
        "circunscripcion": [167],
        "comision": [88],
        "genero": [6],
    },
    {
        "id": 15413,
        "link": "https://observatoriolegislativo.ec/perfil/perez/",
        "title": {"rendered": "Pérez Juan"},
        "partido_politico": [],
        "bancada": [],
        "circunscripcion": [],
        "comision": [],
        "genero": [],
    },
]
_LEGISLADORES_CSV = _fcd_csv(
    [
        [
            "Asambleísta Principal",
            "Género",
            "Organización Política",
            "Bancada",
            "Circunscripción",
            "Comisiones",
            "Suplente",
        ],
        [
            "Muñoz Aroca Annie Christina",
            "Femenino",
            "ADN",
            "ADN y Aliados",
            "Provincial",
            "",
            "Astudillo Elizabeth",
        ],
        [
            "Pérez Juan",
            "Masculino",
            "Revolución Ciudadana",
            "Revolución Ciudadana y Aliados",
            "Nacional",
            "",
            "",
        ],
    ]
)


@pytest.fixture(autouse=True)
def _fake_site(monkeypatch):
    monkeypatch.setenv("ECUADOR_MCP_DISK_CACHE", "0")
    client._cache.clear()
    calls: list[str] = []

    async def fake_download(url, *args, **kwargs):
        calls.append(url)
        if "admin-ajax.php" in url:
            if "ol_generate_csv_votacion" in url:
                return _VOTO_CSV, False
            return _LEGISLADORES_CSV, False
        path = url.split("/wp-json/wp/v2/", 1)[1].split("?", 1)[0]
        if path == "votacion":
            return json.dumps(_VOTACIONES).encode(), False
        if path == "perfil":
            assert "tipo_perfil=87" in url
            return json.dumps(_PERFILES).encode(), False
        return json.dumps(_TERMS.get(path, [])).encode(), False

    monkeypatch.setattr(client, "download_bytes", fake_download)
    return calls


def test_decode_csv_recovers_fcd_mixed_encoding():
    rows = decode_csv(_VOTO_CSV)

    assert rows[0]["Asambleísta Principal"] == "Acuña Vaca María Cristina"
    assert rows[1]["Voto Suplente"] == "Si" and rows[1]["Voto"] == "NO"


def test_decode_csv_reads_plain_utf8_if_fcd_fixes_the_export():
    rows = decode_csv("﻿Nombre,Estado\nOrdenanza de tránsito,Iniciativa\n".encode())

    assert rows == [{"Nombre": "Ordenanza de tránsito", "Estado": "Iniciativa"}]


def test_search_votaciones_filters_and_names_terms():
    result = asyncio.run(client.search_votaciones("presupuesto"))

    assert result["total"] == 1
    v = result["votaciones"][0]
    assert v["id"] == 15504 and v["fecha"] == "2025-11-29" and v["numero"] == 5
    assert v["tema"] == ["Proyecto de Ley"] and v["estado"] is None
    assert result["cobertura"] == {"desde": "2025-11-29", "hasta": "2026-05-21"}


def test_search_votaciones_by_year_topic_and_outcome():
    assert asyncio.run(client.search_votaciones(anio=2026))["total"] == 1
    assert asyncio.run(client.search_votaciones(tema="acuerdos y resoluciones"))["total"] == 1
    hit = asyncio.run(client.search_votaciones(estado="aprobado"))["votaciones"][0]
    assert hit["titulo"] == "Aprobación de la Resolución de seguridad"
    assert hit["sesion"].startswith("Sesión No. 093")


def test_get_votacion_counts_by_vote_and_party():
    result = asyncio.run(client.get_votacion(15984))

    assert result["total"] == 3
    assert result["resumen"]["por_voto"] == {"SI": 1, "NO": 1, "AU": 1}
    rc = next(
        p
        for p in result["resumen"]["por_partido"]
        if p["organizacion_politica"] == "Revolución Ciudadana"
    )
    assert rc["total"] == 2 and rc["NO"] == 1 and rc["AU"] == 1
    chavez = result["votos"][1]
    assert chavez["voto_suplente"] is True and chavez["suplente"] == "Salazar Rosa"
    assert chavez["voto_significado"] == "en contra"


def test_get_votacion_unknown_id_raises():
    with pytest.raises(ValueError, match="search_votaciones_asamblea"):
        asyncio.run(client.get_votacion(1))


def test_list_asambleistas_joins_profiles_with_csv():
    result = asyncio.run(client.list_asambleistas(circunscripcion="azuay"))

    assert result["total"] == 1
    a = result["asambleistas"][0]
    assert a["organizacion_politica"] == "Movimiento Acción Democrática Nacional - ADN"
    assert a["comisiones"] == ["Derecho a la Salud y Deporte"]
    assert a["suplente"] == "Astudillo Elizabeth" and a["tipo_circunscripcion"] == "Provincial"


def test_list_asambleistas_falls_back_to_csv_when_terms_are_missing():
    result = asyncio.run(client.list_asambleistas(organizacion="revolucion"))

    assert result["total"] == 1
    perez = result["asambleistas"][0]
    assert perez["genero"] == "Masculino" and perez["circunscripcion"] == []
    assert result["por_bancada"] == {"Revolución Ciudadana y Aliados": 1}


def test_tools_are_registered_and_render_text():
    mcp = MCPServer("test")
    register_tools(mcp)
    names = {t.name for t in asyncio.run(mcp.list_tools())}
    assert {"search_votaciones_asamblea", "list_asambleistas"} <= names

    result = asyncio.run(mcp.call_tool("search_votaciones_asamblea", {"votacion_id": 15984}))
    text = result.content[0].text
    assert "Por organización política" in text and "votó el suplente Salazar Rosa" in text

    result = asyncio.run(mcp.call_tool("list_asambleistas", {"query": "muñoz"}))
    assert "Muñoz Aroca Annie Christina" in result.content[0].text


def _con_error(monkeypatch, falla, body=b'{"code": "rest_forbidden", "data": {"status": 400}}'):
    """The fake site, with `body` where `falla(url)` is true."""
    original = client.download_bytes

    async def fake(url, *args, **kwargs):
        return (body, False) if falla(url) else await original(url, *args, **kwargs)

    monkeypatch.setattr(client, "download_bytes", fake)


@pytest.mark.parametrize("ruta", ["/votacion?", "/estado_votacion?"])
def test_api_error_is_not_zero_votes(monkeypatch, ruta):
    _con_error(monkeypatch, lambda url: ruta in url)

    with pytest.raises(ValueError, match="no respondió el listado"):
        asyncio.run(client.search_votaciones())
    with pytest.raises(ValueError, match="no respondió el listado"):
        asyncio.run(client.get_votacion(15984))


def test_api_error_uses_the_last_good_index(monkeypatch):
    now = 1_000_000.0
    monkeypatch.setattr("helpers.cache.time.time", lambda: now)
    assert asyncio.run(client.search_votaciones())["total"] == 2
    now += 21601
    _con_error(monkeypatch, lambda url: "/votacion?" in url)

    assert asyncio.run(client.search_votaciones())["total"] == 2


def test_api_error_is_not_zero_legislators(monkeypatch):
    _con_error(monkeypatch, lambda url: "/perfil?" in url)

    with pytest.raises(ValueError, match="no respondió el listado"):
        asyncio.run(client.list_asambleistas())


@pytest.mark.parametrize(
    ("code", "completo"), [("rest_post_invalid_page_number", True), ("rest_forbidden", False)]
)
def test_only_the_past_the_end_answer_closes_the_listing(monkeypatch, code, completo):
    monkeypatch.setattr(client, "_PER_PAGE", 2)  # page 1 is full, so page 2 is asked for
    _con_error(
        monkeypatch,
        lambda url: "/votacion?" in url and "&page=2" in url,
        json.dumps({"code": code}).encode(),
    )

    if completo:
        assert asyncio.run(client.search_votaciones())["total"] == 2
    else:
        with pytest.raises(ValueError, match="no respondió el listado"):
            asyncio.run(client.search_votaciones())


def test_html_instead_of_the_vote_csv_raises(monkeypatch):
    _con_error(monkeypatch, lambda url: "ol_generate_csv_votacion" in url, b"<html>\nx\n</html>")

    with pytest.raises(ValueError, match="CSV esperado"):
        asyncio.run(client.get_votacion(15984))


def test_query_also_matches_the_topic_labels():
    # "Acuerdos y resoluciones" is only the subtopic of the vote.
    result = asyncio.run(client.search_votaciones("acuerdos y resoluciones"))

    assert [v["id"] for v in result["votaciones"]] == [15984]


def test_outcome_filter_tells_what_it_leaves_out():
    result = asyncio.run(client.search_votaciones(estado="rechazado", anio=2025))

    assert result["total"] == 0
    nota = next(n for n in result["notas"] if n.startswith("`estado`"))
    assert "ninguna posterior al 2026-05-21" in nota
    assert "1 votación(es) que cumplen los demás filtros no tienen resultado" in nota
