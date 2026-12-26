import httpx
import pytest
from mcp.server.mcpserver import MCPServer

from helpers import http_client
from helpers.sources import cortes_programados_client as client
from tools.cortes import register_cortes_tools


def _post(post_id: int, title: str, body: str, categories: list[int] | None = None) -> dict:
    return {
        "id": post_id,
        "date": "2026-10-15T10:00:00",
        "link": f"https://example.gob.ec/aviso-{post_id}/",
        "title": {"rendered": title},
        "content": {"rendered": body},
        "categories": categories or [7],
    }


# Bodies as the sites render them (checked live 2026-10-26).
_EMELNORTE = [
    _post(
        10989,
        "Suspensión de Servicio Eléctrico sábado 17 de octubre de 2026",
        "<p>[vc_row][vc_column]</p><p>SUSPENSIÓN POR ELECTRIFICACIÓN MALCHINGUÍ</p>"
        "<p><strong>FECHAS:</strong><br/> sábado 17 de octubre de 2026</p>"
        "<p><strong>HORA:</strong><br/> DE 08:00 A 10:00</p>"
        "<p><strong>SECTORES AFECTADOS:</strong></p>"
        "<p>Sector Cruz Loma, parroquia Malchinguí.</p>"
        "<p>Pedimos disculpas por las molestias ocasionadas.</p>"
        "<p>DIRECCIÓN DE DISTRIBUCIÓN</p>",
    ),
    _post(
        10099,
        "Suspensión de Servicio Eléctrico lunes 15 de junio de 2026",
        "<p>SUSPENSIÓN POR EXTENSION DE RED</p><p>FECHAS</p><p>: lunes 15 de junio de 2026</p>"
        "<p>HORA:</p><p>DE 09H00 A 12H00</p><p>SECTORES AFECTADOS:</p><p>San Jose de Cacho</p>",
    ),
    _post(
        11013,
        "Suspensión de Servicio Eléctrico sábado 24 de octubre de 2026",
        '<p>Mantenimiento de la Subestación Cotacachi</p><a href="https://example.gob.ec/a.png">'
        '<img src="https://example.gob.ec/a-620x540.png"/></a>',
    ),
]
_GALAPAGOS = [
    _post(
        32190,
        "Mantenimientos Programados San Cristóbal, 27 de octubre de 2026.",
        "<p>Fecha:<br> Martes, 27 de octubre de 2026</p><p>De 09H00 a 12H00</p>"
        "<p>Sector: El Chino.</p><p>Instituciones afectadas: Jocotoco.</p>"
        "<p>Desmontaje de transformador.</p><p>De 14H30 a 16H00</p>"
        "<p>Sectores:</p><p>Barrio Los Cactus.</p><p>Poda.</p>",
        [77],
    ),
    _post(
        31726,
        "Mantenimientos Programados Santa Cruz, 15 de junio de 2026.",
        "<p>Fecha de inicio: Lunes,</p><p>15/06/2026</p><p>Hora de Inicio:</p><p>17h00</p>"
        "<p>Fecha de fin : Martes,</p><p>16/06/2026</p><p>Hora de Fin:</p><p>02h00</p>"
        "<p>Sector:</p><p>Baltra</p><p>Mantenimiento de transformador de elevación.</p>",
        [78],
    ),
    _post(
        31979,
        "Mantenimientos Programados Isabela, 14 de agosto de 2026.",
        "<p>Viernes 14/08/2026</p><p>08H00 a 12H00</p><p>SECTOR:</p><p>Barrio Pedregal 2</p>"
        "<p>Reubicación de postes.</p>",
        [79],
    ),
]
_EEASA = """
<div class="card-body">
  <h5 class="card-title mb-2"><strong>Fecha:</strong> martes, 27 - octubre - 2026</h5>
  <p class="card-text mb-1"><strong>Horario:</strong> 09:00 a 14:00</p>
  <p class="card-text mb-1"><strong>Sector:</strong> PROVINCIA: PASTAZA, SECTORES: ü\tArajuno
ü\tShikulin</p>
  <p class="card-text mb-1"><strong>Motivo:</strong> CAMBIO ESTRUCTURAS MV</p>
</div>
<div class="card-body">
  <h5 class="card-title mb-2"><strong>Fecha:</strong> martes, 27 - octubre - 2026</h5>
  <p class="card-text mb-1"><strong>Horario:</strong> 10:00 a 13:00</p>
  <p class="card-text mb-1"><strong>Sector:</strong> QUISAPINCHA - TUNGURAHUA</p>
</div>
"""


@pytest.fixture(autouse=True)
def clear_cache():
    client._cache.clear()
    yield
    client._cache.clear()


@pytest.fixture
def feeds(httpx_mock):
    httpx_mock.add_response(
        url=client._FUENTES["emelnorte"]["url"], json=_EMELNORTE, is_optional=True
    )
    httpx_mock.add_response(
        url=client._FUENTES["elecgalapagos"]["url"], json=_GALAPAGOS, is_optional=True
    )
    httpx_mock.add_response(url=client._FUENTES["eeasa"]["url"], html=_EEASA, is_optional=True)
    return httpx_mock


async def test_emelnorte_text_notice(feeds):
    result = await client.get_horarios("emelnorte", "10989")

    assert result["filas"] == [
        {
            "pagina": 1,
            "fecha_texto": "sábado 17 de octubre de 2026",
            "horario": ["08:00-10:00"],
            "sectores": "Sector Cruz Loma, parroquia Malchinguí.",
            "motivo": "SUSPENSIÓN POR ELECTRIFICACIÓN MALCHINGUÍ",
        }
    ]


async def test_emelnorte_colon_on_next_line(feeds):
    fila = (await client.get_horarios("emelnorte", "10099"))["filas"][0]

    assert fila["fecha_texto"] == "lunes 15 de junio de 2026"
    assert fila["horario"] == ["09:00-12:00"]


async def test_emelnorte_image_only_notice_returns_links(feeds):
    result = await client.get_horarios("emelnorte", "11013")

    assert result["filas"] == []
    assert result["imagenes"] == ["https://example.gob.ec/a.png"]
    assert "solo como imagen" in result["nota"]


async def test_elecgalapagos_one_row_per_job(feeds):
    filas = (await client.get_horarios("elecgalapagos", "32190"))["filas"]

    assert [(f["horario"], f["sectores"], f["zona"]) for f in filas] == [
        (["09:00-12:00"], "El Chino.", "San Cristóbal"),
        (["14:30-16:00"], "Barrio Los Cactus.", "San Cristóbal"),
    ]
    assert filas[0]["instituciones"] == "Jocotoco."
    assert filas[1]["motivo"] == "Poda."


async def test_elecgalapagos_overnight_job(feeds):
    fila = (await client.get_horarios("elecgalapagos", "31726"))["filas"][0]

    assert fila["fecha_texto"] == "Lunes, 15/06/2026"
    assert fila["fecha_fin"] == "Martes, 16/06/2026"
    assert fila["horario"] == ["17:00-02:00"]
    assert fila["sectores"] == "Baltra"
    assert "_inicio" not in fila


async def test_elecgalapagos_unlabeled_layout(feeds):
    fila = (await client.get_horarios("elecgalapagos", "31979"))["filas"][0]

    assert (fila["fecha_texto"], fila["horario"], fila["sectores"], fila["zona"]) == (
        "Viernes 14/08/2026",
        ["08:00-12:00"],
        "Barrio Pedregal 2",
        "Isabela",
    )


async def test_eeasa_cards_and_query(feeds):
    result = await client.get_horarios("eeasa", "vigentes", query="tungurahua")

    assert result["total_en_archivo"] == 2
    assert [f["horario"] for f in result["filas"]] == [["10:00-13:00"]]

    todas = (await client.get_horarios("eeasa", "vigentes"))["filas"]
    assert todas[0]["sectores"] == "PROVINCIA: PASTAZA, SECTORES: Arajuno Shikulin"
    assert todas[0]["motivo"] == "CAMBIO ESTRUCTURAS MV"


async def test_search_filters_and_rejects_unknown_post(feeds):
    result = await client.search("emelnorte", query="malchingui")
    assert [a["archivo"] for a in result["archivos"]] == ["10989"]
    assert result["total_en_archivo"] == 3

    with pytest.raises(ValueError, match="no está entre los 3"):
        await client.get_horarios("emelnorte", "1")


async def test_tool_text_shows_motive_without_placeholder(feeds):
    server = MCPServer("test")
    register_cortes_tools(server)

    got = await server.call_tool(
        "get_cortes_horarios", {"distribuidora": "eeasa", "archivo": "vigentes"}
    )

    text = got.content[0].text
    assert "Motivo: CAMBIO ESTRUCTURAS MV" in text
    assert "ubicación no reconocida" not in text


async def test_non_json_answer_raises_a_clear_error(httpx_mock):
    # The runner got HTTP 202 with an empty body from Emelnorte (bot challenge).
    httpx_mock.add_response(url=client._FUENTES["emelnorte"]["url"], status_code=202, content=b"")

    with pytest.raises(ValueError, match="respuesta vacía o no válida"):
        await client.search("emelnorte")


async def test_one_dropped_connection_is_retried(httpx_mock, monkeypatch):
    # EEASA failed once with a ConnectError on 2026-12-17 and answered the next call.
    async def _no_sleep(_: float) -> None:
        return None

    monkeypatch.setattr(http_client.asyncio, "sleep", _no_sleep)
    url = client._FUENTES["eeasa"]["url"]
    httpx_mock.add_exception(httpx.ConnectError("boom"), url=url)
    httpx_mock.add_response(url=url, html=_EEASA)

    result = await client.search("eeasa")

    assert result["total"] == 1


# Notice 11318 as published on 2026-12-18: two jobs under one date.
_EMELNORTE_DOS_HORAS = _post(
    11318,
    "Suspensión de Servicio Eléctrico viernes 18 de diciembre de 2026",
    "<p>SUSPENSIÓN POR MANTENIMIENTO</p><p>FECHAS:</p><p>Viernes 18 de diciembre de 2026</p>"
    "<p>HORA:</p><p>DE 10:00 A 11:00 Horas</p><p>SECTORES AFECTADOS:</p>"
    "<p>SECTOR PICUASI PUGRO, LOMATICA, JAHUAPAMBA DE CARABUELA,</p>"
    "<p>HORA:</p><p>DE 10:00 A 14:00 Horas</p><p>SECTORES AFECTADOS:</p>"
    "<p>SECTOR PICUASI PUGRO, JAHUAPAMBA DE CARABUELA.</p>",
)


async def test_emelnorte_notice_with_two_time_blocks_gives_two_rows(httpx_mock):
    httpx_mock.add_response(url=client._FUENTES["emelnorte"]["url"], json=[_EMELNORTE_DOS_HORAS])

    filas = (await client.get_horarios("emelnorte", "11318"))["filas"]

    assert [(f["horario"], f["sectores"]) for f in filas] == [
        (["10:00-11:00"], "SECTOR PICUASI PUGRO, LOMATICA, JAHUAPAMBA DE CARABUELA,"),
        (["10:00-14:00"], "SECTOR PICUASI PUGRO, JAHUAPAMBA DE CARABUELA."),
    ]
    assert {f["fecha_texto"] for f in filas} == {"Viernes 18 de diciembre de 2026"}


async def test_eeasa_maintenance_page_is_an_error_and_is_not_cached(httpx_mock):
    url = client._FUENTES["eeasa"]["url"]
    httpx_mock.add_response(url=url, html="<h1>Página no encontrada</h1>")
    httpx_mock.add_response(url=url, html=_EEASA)

    with pytest.raises(ValueError, match="No significa que no haya cortes"):
        await client.get_horarios("eeasa", "vigentes")
    assert (await client.get_horarios("eeasa", "vigentes"))["total"] == 2


async def test_eeasa_page_without_notices_says_so(httpx_mock):
    httpx_mock.add_response(
        url=client._FUENTES["eeasa"]["url"],
        html='<h1 class="eeasa-page-title">Trabajos Programados</h1>',
    )

    result = await client.get_horarios("eeasa", "vigentes")

    assert result["filas"] == []
    assert "no lista avisos" in result["nota"]


async def test_tool_text_shows_the_note_of_each_row(monkeypatch):
    async def fake(*_args, **_kwargs):
        fila = {
            "pagina": 1,
            "fecha_texto": "18 de abril",
            "horario": ["02:00-06:00"],
            "canton": None,
            "zona": "X",
            "sectores": "Y",
        }
        return {
            "distribuidora": "centrosur",
            "url": "https://www.centrosur.gob.ec/x.pdf",
            "paginas": 1,
            "formato": "tabla",
            "nota": None,
            "total": 1,
            "total_en_archivo": 1,
            "filas_sin_horario": 0,
            "filas": [fila | {"nota": "Cantón no reconocido; el PDF dice «CUENC»."}],
        }

    monkeypatch.setattr(
        "helpers.sources.centrosur_cortes_client.get_centrosur_cortes_horarios", fake
    )
    server = MCPServer("test")
    register_cortes_tools(server)

    got = await server.call_tool(
        "get_cortes_horarios",
        {"distribuidora": "centrosur", "archivo": "https://www.centrosur.gob.ec/x.pdf"},
    )

    assert "Nota: Cantón no reconocido; el PDF dice «CUENC»." in got.content[0].text


def _galapagos(*lines: str) -> dict:
    body = "".join(f"<p>{line}</p>" for line in ("Fecha: Martes, 27 de octubre de 2026", *lines))
    return client._parse_elecgalapagos(_post(1, "Mantenimientos", body, [77]))


@pytest.mark.parametrize(
    "hora", ["De 14H30 a 16H0", "14H30 a 16H0", "De 11h0 a 14h00", "De las 14H a las 16H"]
)
def test_elecgalapagos_job_with_a_time_typo_keeps_its_own_row(hora):
    filas = _galapagos(
        "De 09H00 a 12H00", "Sector: El Chino.", "Desmontaje.", hora, "Sector: Los Cactus.", "Poda."
    )["filas"]

    assert [(f["horario"], f["sectores"], f["motivo"]) for f in filas] == [
        (["09:00-12:00"], "El Chino.", "Desmontaje."),
        ([], "Los Cactus.", "Poda."),
    ]
    assert "nota" not in filas[0]
    assert f"«{hora}»" in filas[1]["nota"]


def test_elecgalapagos_single_job_with_a_time_typo_is_not_lost():
    filas = _galapagos("De 14H30 a 16H0", "Sector: Los Cactus.")["filas"]

    assert [(f["horario"], f["sectores"]) for f in filas] == [([], "Los Cactus.")]


def test_elecgalapagos_blank_label_does_not_swallow_the_next_job():
    filas = _galapagos(
        "De 09H00 a 12H00",
        "Sector: El Chino.",
        "Instituciones afectadas:",
        "De 14H30 a 16H00",
        "Sector: Los Cactus.",
    )["filas"]

    assert [(f["horario"], f["sectores"], f["instituciones"]) for f in filas] == [
        (["09:00-12:00"], "El Chino.", None),
        (["14:30-16:00"], "Los Cactus.", None),
    ]


def test_elecgalapagos_blank_time_label_opens_a_row_without_hours():
    filas = _galapagos("Hora: 09h00 a 12h00", "Sector: El Chino.", "Hora:", "Sector: Los Cactus.")[
        "filas"
    ]

    assert [(f["horario"], f["sectores"]) for f in filas] == [
        (["09:00-12:00"], "El Chino."),
        ([], "Los Cactus."),
    ]
    # A time on the line after its label is still that label's value.
    filas = _galapagos("Hora:", "De 01h00 a 05h00", "Sector:", "El Chino.")["filas"]
    assert [(f["horario"], f["sectores"]) for f in filas] == [(["01:00-05:00"], "El Chino.")]


def test_elecgalapagos_second_sector_without_a_time_does_not_replace_the_first():
    filas = _galapagos(
        "De 09H00 a 12H00", "Sector: El Chino.", "A partir de la tarde", "Sector: Los Cactus."
    )["filas"]

    assert [(f["horario"], f["sectores"]) for f in filas] == [
        (["09:00-12:00"], "El Chino."),
        ([], "Los Cactus."),
    ]
    assert "hora reconocible" in filas[1]["nota"]


def test_elecgalapagos_motive_with_numbers_is_not_a_time_line():
    filas = _galapagos(
        "De 09H00 a 12H00", "Sector: El Chino.", "De 10 a 15 hectáreas de poda.", "De 5 horas."
    )["filas"]

    assert len(filas) == 1
    assert filas[0]["motivo"] == "De 10 a 15 hectáreas de poda. De 5 horas."


def test_elecgalapagos_overnight_time_typo_is_quoted():
    filas = _galapagos("Hora de inicio: 17h0", "Hora de fin: 02h00", "Sector: Baltra")["filas"]

    assert filas[0]["horario"] == []
    assert "«17h0» a «02h00»" in filas[0]["nota"]


def test_emelnorte_sector_lines_with_a_colon_are_all_kept():
    body = (
        "<p>SUSPENSIÓN</p><p>FECHA: sábado 17</p><p>HORA: DE 08:00 A 10:00</p>"
        "<p>SECTORES AFECTADOS:</p><p>Sector Norte: Cruz Loma, San Juan</p>"
        "<p>Sector Sur: La Merced</p>"
    )
    filas = client._parse_emelnorte(_post(1, "Aviso", body))["filas"]

    assert [f["sectores"] for f in filas] == [
        "Sector Norte: Cruz Loma, San Juan Sector Sur: La Merced"
    ]


@pytest.mark.parametrize(
    ("distribuidora", "body", "formato", "imagenes"),
    [
        (
            "emelnorte",
            '<p>Mantenimiento</p><img class="x" src="https://example.gob.ec/a.png"/>',
            "imagen",
            ["https://example.gob.ec/a.png"],
        ),
        (
            "elecgalapagos",
            '<img src="https://example.gob.ec/b.jpg"/>',
            "imagen",
            ["https://example.gob.ec/b.jpg"],
        ),
        ("elecgalapagos", "<p>Formato nuevo sin etiquetas</p>", "ilegible", []),
    ],
)
async def test_unreadable_notice_is_not_reported_as_no_results(
    httpx_mock, distribuidora, body, formato, imagenes
):
    httpx_mock.add_response(
        url=client._FUENTES[distribuidora]["url"], json=[_post(1, "Aviso", body, [77])]
    )
    server = MCPServer("test")
    register_cortes_tools(server)

    got = await server.call_tool(
        "get_cortes_horarios", {"distribuidora": distribuidora, "archivo": "1", "query": "Centro"}
    )

    text = got.content[0].text
    assert got.structured_content["formato"] == formato
    assert got.structured_content["imagenes"] == imagenes
    assert "o significa que no haya cortes" in text
    assert "Sin resultados" not in text


async def test_query_without_matches_in_a_readable_notice_is_still_no_results(feeds):
    server = MCPServer("test")
    register_cortes_tools(server)

    got = await server.call_tool(
        "get_cortes_horarios",
        {"distribuidora": "emelnorte", "archivo": "10989", "query": "Tulcán"},
    )

    assert got.structured_content["nota"] is None
    assert "Sin resultados." in got.content[0].text
