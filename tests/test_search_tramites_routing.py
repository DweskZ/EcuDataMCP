import pytest
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from helpers.sources import gobec_client
from tools.get_tramite_estadisticas import register_get_tramite_estadisticas_tool
from tools.get_tramite_info import register_get_tramite_info_tool
from tools.search_tramites import (
    _guess_institution,
    _matches_query,
    _query_words,
    register_search_tramites_tool,
)


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("inscripción RUC persona natural", "8"),
        ("licencia de conducir", "48"),
        ("matrícula vehicular", "48"),
        ("renovar pasaporte", "23"),
        ("fondo de reserva IESS", "163"),
        ("pensión jubilar", "163"),
        ("cédula de identidad", "23"),
        ("ANT turno", "48"),
        # Substrings of longer words must not route to an institution.
        ("instrucciones generales", ""),
        ("información importante", ""),
        ("revisar solicitud", ""),
        ("antecedentes penales", ""),
        ("", ""),
        # Accents, plurals and spacing the old substring test handled.
        ("vehículos", "48"),
        ("pensiones jubilares", "163"),
        ("afiliación voluntaria", "163"),
        ("cesantía", "163"),
        ("legalización de documentos", "6"),
        ("visas", "6"),
        ("visado", "6"),
        ("RUCs", "8"),
        ("(RUC)", "8"),
        ("ruc/rimpe", "8"),
        ("registro  civil", "23"),
        # First keyword in the query wins, not dict order.
        ("visa con cédula", "6"),
        ("SRI y matrícula", "8"),
        ("fondos de reserva", "163"),
    ],
)
def test_guess_institution(query, expected):
    assert _guess_institution(query) == expected


def test_matches_query_uses_word_starts():
    tramite = {"nombre": "Devolución del IVA", "descripcion": "<p>construcción</p>"}
    assert not _matches_query(tramite, ["ruc"])
    assert _matches_query(tramite, ["construccion"])
    assert _matches_query(tramite, ["devolucion", "iva"])


def _tool(register, name):
    mcp = MCPServer("test")
    register(mcp)
    return mcp._tool_manager.get_tool(name).fn


@pytest.mark.asyncio
async def test_query_without_institution_uses_guessed_id_and_stops_on_empty_page(
    monkeypatch,
):
    calls = []
    pages = {
        0: [{"tramite_id": "1", "nombre": "Inscripción RUC", "descripcion": ""}],
        1: [{"tramite_id": "2", "nombre": "Devolución IVA", "descripcion": "construcción"}],
    }

    async def fake_search(institution_id="", page=0, session=None):
        calls.append((institution_id, page))
        return pages.get(page, [])

    monkeypatch.setattr(gobec_client, "search_tramites", fake_search)
    fn = _tool(register_search_tramites_tool, "search_tramites")

    result = await fn(query="RUC", format="json")

    assert [c[0] for c in calls] == ["8", "8", "8"]
    assert [c[1] for c in calls] == [0, 1, 2]
    assert result.structured_content["total"] == 1
    assert result.structured_content["total_scanned"] == 2


@pytest.mark.asyncio
async def test_search_error_is_wrapped_in_tool_error(monkeypatch):
    async def boom(**_kwargs):
        raise RuntimeError("gob.ec cortó")

    monkeypatch.setattr(gobec_client, "search_tramites", boom)
    fn = _tool(register_search_tramites_tool, "search_tramites")

    with pytest.raises(ToolError, match="Error al buscar trámites: gob.ec cortó"):
        await fn(query="RUC", institution_id="8")


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("register", "name"),
    [
        (register_get_tramite_info_tool, "get_tramite_info"),
        (register_get_tramite_estadisticas_tool, "get_tramite_estadisticas"),
    ],
)
async def test_non_numeric_tramite_id_is_rejected(register, name):
    fn = _tool(register, name)

    with pytest.raises(ToolError, match="ID de trámite inválido"):
        await fn(tramite_id="abc")


def _tramites(n, start=0):
    return [
        {"tramite_id": str(i), "nombre": f"Licencia {i}", "descripcion": ""}
        for i in range(start, start + n)
    ]


async def test_pages_without_query_reach_every_row(monkeypatch):
    # 250 rows per gob.ec page were cut to 20, and page=2 jumped to row 251.
    listing = _tramites(255)

    async def fake_search(institution_id="", page=0, session=None):
        return listing[page * 250 : (page + 1) * 250]

    monkeypatch.setattr(gobec_client, "search_tramites", fake_search)
    fn = _tool(register_search_tramites_tool, "search_tramites")

    seen = []
    for page in range(1, 14):
        data = (await fn(institution_id="48", page=page, format="json")).structured_content
        seen += [t["tramite_id"] for t in data["results"]]
        assert data["hay_mas"] is (page < 13)
        assert data["total"] is None
    assert seen == [t["tramite_id"] for t in listing]
    assert "pide page=2" in (await fn(institution_id="48")).content[0].text


async def test_query_results_are_paged(monkeypatch):
    async def fake_search(institution_id="", page=0, session=None):
        return _tramites(45) if page == 0 else []

    monkeypatch.setattr(gobec_client, "search_tramites", fake_search)
    fn = _tool(register_search_tramites_tool, "search_tramites")

    data = (
        await fn(query="licencia", institution_id="48", page=3, format="json")
    ).structured_content

    assert [t["tramite_id"] for t in data["results"]] == [str(i) for i in range(40, 45)]
    assert (data["total"], data["hay_mas"], data["busqueda_incompleta"]) == (45, False, False)


async def test_changed_page_size_is_an_error_not_skipped_rows():
    async def fetch(page):
        return _tramites(100, page * 100)

    with pytest.raises(RuntimeError, match="cambió el tamaño"):
        await gobec_client.fetch_window(fetch, 250, 90, 20)


async def test_wrong_institution_guess_falls_back_to_the_whole_portal(monkeypatch):
    # "licencia" points to the ANT (48); the environmental licence is at 651.
    ambiental = {"tramite_id": "18694", "nombre": "Licencia ambiental", "institucion_id": "651"}

    async def fake_search(institution_id="", page=0, session=None):
        if page:
            return []
        return _tramites(3) if institution_id == "48" else [ambiental]

    monkeypatch.setattr(gobec_client, "search_tramites", fake_search)
    fn = _tool(register_search_tramites_tool, "search_tramites")

    data = (await fn(query="licencia ambiental", format="json")).structured_content

    assert [t["tramite_id"] for t in data["results"]] == ["18694"]
    assert data["institucion_descartada"] == "48"
    assert data["institucion_deducida"] is False


# Trámite 15674 and its regulation as gob.ec serves them (trimmed).
_TRAMITE = {
    "tramite_id": "15674",
    "nombre": "Solicitud de habilitación de vehículo",
    "institucion_id": "48",
    "requisitos_especiales": "<p>Póliza vigente</p>",
    "costo": "Sí",
    "costo_detalle": "<p>&lt;p&gt;Interprovincial: 34.00 USD No grava IVA&lt;/p&gt;</p>",
    "vigencia": "Sí",
    "vigencia_detalle": "<p>Un año</p>",
    "tiempo_atencion": "57600",
    "horario": "<p>8h00 a 16h30</p>",
    "contacto_telefono": "023828890",
}


async def test_tramite_info_reads_the_real_field_names(monkeypatch):
    async def fake_get(tramite_id, session=None):
        return _TRAMITE

    async def fake_regs(tramite_id, session=None):
        return [
            {
                "regulacion_id": "793",
                "regulacion_nombre": '<a href="/regulaciones/x" hreflang="es">Código Tributario</a>',
                "articulo": "Art. 119",
            }
        ] * 10

    monkeypatch.setattr(gobec_client, "get_tramite", fake_get)
    monkeypatch.setattr(gobec_client, "get_tramite_regulaciones", fake_regs)
    fn = _tool(register_get_tramite_info_tool, "get_tramite_info")

    text = (await fn(tramite_id="15674")).content[0].text

    for expected in (
        "34.00 USD",
        "Póliza vigente",
        "Un año",
        "8h00 a 16h30",
        "023828890",
        "57600 (gob.ec no declara la unidad)",
        "Código Tributario",
        "Art. 119",
        "(8 de 10)",
    ):
        assert expected in text


async def test_tramite_info_says_when_regulations_failed(monkeypatch):
    async def fake_get(tramite_id, session=None):
        return _TRAMITE

    async def boom(tramite_id, session=None):
        raise RuntimeError("gob.ec cortó")

    monkeypatch.setattr(gobec_client, "get_tramite", fake_get)
    monkeypatch.setattr(gobec_client, "get_tramite_regulaciones", boom)
    fn = _tool(register_get_tramite_info_tool, "get_tramite_info")

    text = (await fn(tramite_id="15674")).content[0].text

    assert "No se pudieron leer las regulaciones relacionadas: gob.ec cortó" in text


def _fake_portal(monkeypatch, por_institucion):
    async def fake_search(institution_id="", page=0, session=None):
        return por_institucion.get(institution_id, []) if page == 0 else []

    monkeypatch.setattr(gobec_client, "search_tramites", fake_search)
    return _tool(register_search_tramites_tool, "search_tramites")


def test_query_words_drop_punctuation_and_question_filler():
    assert _query_words("¿Cómo saco el RUC?") == ["ruc"]
    assert _query_words("cómo sacar la cédula por primera vez") == ["cedula", "primera", "vez"]
    # A query made only of filler still filters by it.
    assert _query_words("como sacar") == ["como", "sacar"]


async def test_question_finds_the_ruc(monkeypatch):
    fn = _fake_portal(monkeypatch, {"8": [{"tramite_id": "1", "nombre": "Inscripción de RUC"}]})

    data = (await fn(query="¿Cómo saco el RUC?", format="json")).structured_content

    assert [t["tramite_id"] for t in data["results"]] == ["1"]
    assert data["coincidencia_parcial"] is False


_PASAPORTES = {
    "23": [{"tramite_id": "11761", "nombre": "Pasaporte para mayores de 18 años"}],
    "6": [{"tramite_id": "4095", "nombre": "Emisión de pasaporte diplomático"}],
}


async def test_passport_goes_to_the_registro_civil_and_names_cancilleria(monkeypatch):
    fn = _fake_portal(monkeypatch, _PASAPORTES)

    result = await fn(query="pasaporte")

    assert result.structured_content["institution_id"] == "23"
    assert [t["tramite_id"] for t in result.structured_content["results"]] == ["11761"]
    assert "Cancillería (institution_id=6) en el exterior" in result.content[0].text


async def test_diplomatic_passport_is_still_found_at_cancilleria(monkeypatch):
    fn = _fake_portal(monkeypatch, _PASAPORTES)

    data = (await fn(query="pasaporte diplomático", format="json")).structured_content

    assert [t["tramite_id"] for t in data["results"]] == ["4095"]
    assert (data["institution_id"], data["institucion_descartada"]) == ("6", "23")


async def test_no_full_match_returns_the_closest_and_says_so(monkeypatch):
    # The ANT writes "renovación", so no trámite has the word "renovar".
    ant = [
        {
            "tramite_id": "3",
            "nombre": "Certificado del conductor",
            "descripcion": "Datos de la licencia de conducir",
        },
        {"tramite_id": "1", "nombre": "Matrícula"},
        {"tramite_id": "2", "nombre": "Renovación de licencia de conducir tipo B"},
    ]
    fn = _fake_portal(monkeypatch, {"48": ant})

    result = await fn(query="renovar licencia de conducir")

    data = result.structured_content
    assert [t["tramite_id"] for t in data["results"]] == ["2", "3"]
    assert data["coincidencia_parcial"] is True
    assert data["institution_id"] == "48"
    assert "Ningún trámite tiene todas las palabras" in result.content[0].text
