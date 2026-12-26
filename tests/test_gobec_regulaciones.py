import asyncio

import httpx
import pytest
from mcp.server.mcpserver import MCPServer

from helpers.sources import gobec_client
from tools.list_instituciones import register_list_instituciones_tool
from tools.search_regulaciones import register_search_regulaciones_tool


@pytest.mark.asyncio
async def test_list_regulaciones(httpx_mock):
    httpx_mock.add_response(
        url="https://www.gob.ec/api/v1/regulaciones?page=0",
        json=[
            {
                "regulacion_id": "5051",
                "regulacion": "Reglamento demo",
                "tipo": "Acuerdo ministerial",
                "descripcion": "Texto sobre protección",
            }
        ],
    )
    items = await gobec_client.list_regulaciones(page=0)
    assert len(items) == 1
    assert items[0]["regulacion_id"] == "5051"


@pytest.mark.asyncio
async def test_find_regulaciones(httpx_mock):
    httpx_mock.add_response(
        url="https://www.gob.ec/api/v1/regulaciones?page=0",
        json=[
            {
                "regulacion_id": "1",
                "regulacion": "Ley de datos personales",
                "descripcion": "Protección de datos",
                "tipo": "Ley",
            },
            {
                "regulacion_id": "2",
                "regulacion": "Reglamento de tránsito",
                "descripcion": "Vehículos",
                "tipo": "Reglamento",
            },
        ],
    )
    httpx_mock.add_response(
        url="https://www.gob.ec/api/v1/regulaciones?page=1",
        json=[],
    )
    busqueda = await gobec_client.find_regulaciones("datos personales", max_pages=2)
    matches = busqueda["resultados"]
    assert len(matches) == 1
    assert matches[0]["regulacion_id"] == "1"
    # Page 1 came back empty, so the listing was exhausted.
    assert busqueda["hay_mas"] is False
    assert busqueda["paginas_leidas"] == 1


@pytest.mark.asyncio
async def test_find_regulaciones_flags_unread_pages_at_cap(httpx_mock):
    httpx_mock.add_response(
        url="https://www.gob.ec/api/v1/regulaciones?page=0",
        json=[{"regulacion_id": "1", "regulacion": "Reglamento de tránsito"}],
    )

    busqueda = await gobec_client.find_regulaciones("datos personales", max_pages=1)

    assert busqueda["resultados"] == []
    assert busqueda["hay_mas"] is True
    assert busqueda["paginas_leidas"] == 1


@pytest.mark.asyncio
async def test_find_institucion_flags_unread_pages_at_cap(httpx_mock):
    for page in range(gobec_client._MAX_PAGINAS_INSTITUCIONES):
        httpx_mock.add_response(
            url=f"https://www.gob.ec/api/v1/instituciones?page={page}",
            json=[{"institucion_id": str(page), "institucion": "Ministerio X", "siglas": "MX"}],
        )

    busqueda = await gobec_client.find_institucion("ministerio")

    assert len(busqueda["resultados"]) == gobec_client._MAX_PAGINAS_INSTITUCIONES
    assert busqueda["hay_mas"] is True
    assert busqueda["paginas_leidas"] == gobec_client._MAX_PAGINAS_INSTITUCIONES


@pytest.mark.asyncio
async def test_find_institucion_exhausted_listing_has_no_more(httpx_mock):
    httpx_mock.add_response(
        url="https://www.gob.ec/api/v1/instituciones?page=0",
        json=[
            {"institucion_id": "8", "institucion": "Servicio de Rentas Internas", "siglas": "SRI"}
        ],
    )
    httpx_mock.add_response(url="https://www.gob.ec/api/v1/instituciones?page=1", json=[])

    busqueda = await gobec_client.find_institucion("sri")

    assert [i["institucion_id"] for i in busqueda["resultados"]] == ["8"]
    assert busqueda["hay_mas"] is False


@pytest.mark.asyncio
async def test_get_tramite_estadisticas(httpx_mock):
    httpx_mock.add_response(
        url="https://www.gob.ec/api/v1/tramites-transparencia/11752",
        json=[
            {
                "tramite_transparencia_id": "420887",
                "tramite_id": "11752",
                "ano": "2026",
                "mes": "07",
                "atenciones": "253729",
                "quejas": "6",
                "modificado": '<time datetime="2026-08-11T11:22:05-05:00">2026-08-11T11:22:05-0500</time>\n',
            }
        ],
    )
    rows = await gobec_client.get_tramite_estadisticas("11752")
    assert len(rows) == 1
    assert rows[0]["ano"] == "2026"
    assert rows[0]["atenciones"] == "253729"


@pytest.mark.asyncio
async def test_get_tramite_estadisticas_missing_returns_empty_list(httpx_mock):
    httpx_mock.add_response(
        url="https://www.gob.ec/api/v1/tramites-transparencia/999999",
        json=[],
    )
    rows = await gobec_client.get_tramite_estadisticas("999999")
    assert rows == []


@pytest.mark.asyncio
async def test_list_regulaciones_raises_on_empty_body(httpx_mock):
    # Confirmed live 2026-09-19: gob.ec answers a blocked/bot-suspected
    # request with HTTP 200 and an empty body instead of a 4xx, so
    # resp.json() raises json.JSONDecodeError. _fetch_json must turn that
    # into a message naming the likely cause, not let the bare
    # JSONDecodeError text reach the caller.
    httpx_mock.add_response(
        url="https://www.gob.ec/api/v1/regulaciones?page=0",
        text="",
    )
    with pytest.raises(RuntimeError, match="respuesta vacía o no válida"):
        await gobec_client.list_regulaciones(page=0)


@pytest.fixture
def _no_retry_sleep(monkeypatch):
    sleeps = []

    async def instant(seconds):
        sleeps.append(seconds)

    monkeypatch.setattr(gobec_client.asyncio, "sleep", instant)
    return sleeps


@pytest.mark.asyncio
async def test_tramites_retried_after_connection_dropped_mid_body(httpx_mock, _no_retry_sleep):
    # Seen from Render 2026-10-07: gob.ec answered 200 for the ~1.8 MB SRI
    # page, then dropped the connection while the body was streaming.
    url = "https://www.gob.ec/api/v1/tramites?page=0&institution=8"
    httpx_mock.add_exception(httpx.ReadError(""), url=url)
    httpx_mock.add_response(url=url, json=[{"tramite_id": "18009"}])

    items = await gobec_client.search_tramites(institution_id="8", page=0)

    assert items == [{"tramite_id": "18009"}]


@pytest.mark.asyncio
async def test_tramites_error_names_failure_after_retries(httpx_mock, _no_retry_sleep):
    url = "https://www.gob.ec/api/v1/tramites?page=0&institution=8"
    for _ in range(gobec_client._ATTEMPTS):
        httpx_mock.add_exception(httpx.ReadError(""), url=url)

    with pytest.raises(RuntimeError, match="ReadError"):
        await gobec_client.search_tramites(institution_id="8", page=0)


@pytest.mark.asyncio
async def test_retry_backs_off_one_then_two_seconds(httpx_mock, _no_retry_sleep):
    url = "https://www.gob.ec/api/v1/tramites?page=0&institution=8"
    for _ in range(gobec_client._ATTEMPTS):
        httpx_mock.add_exception(httpx.ReadTimeout(""), url=url)

    with pytest.raises(RuntimeError, match="ReadTimeout"):
        await gobec_client.search_tramites(institution_id="8", page=0)

    assert _no_retry_sleep == [1, 2]


@pytest.mark.asyncio
async def test_slow_attempt_is_cut_off_and_retried(httpx_mock, _no_retry_sleep, monkeypatch):
    url = "https://www.gob.ec/api/v1/tramites?page=0&institution=8"
    monkeypatch.setattr(gobec_client, "_ATTEMPT_DEADLINE", 0.05)

    async def hang(request):
        await asyncio.Event().wait()
        return httpx.Response(200, json=[])

    httpx_mock.add_callback(hang, url=url)
    httpx_mock.add_response(url=url, json=[{"tramite_id": "1"}])

    items = await gobec_client.search_tramites(institution_id="8", page=0)

    assert items == [{"tramite_id": "1"}]


@pytest.mark.asyncio
async def test_http_error_status_is_not_retried(httpx_mock, _no_retry_sleep):
    url = "https://www.gob.ec/api/v1/tramites?page=0&institution=8"
    httpx_mock.add_response(url=url, status_code=500)

    with pytest.raises(httpx.HTTPStatusError):
        await gobec_client.search_tramites(institution_id="8", page=0)

    assert _no_retry_sleep == []


@pytest.mark.asyncio
@pytest.mark.parametrize("bad", ["", "abc", "1/../2", "8?x=1", " "])
async def test_get_institucion_and_regulacion_reject_non_numeric_id(bad):
    with pytest.raises(ValueError, match="numérico"):
        await gobec_client.get_institucion(bad)
    with pytest.raises(ValueError, match="numérico"):
        await gobec_client.get_regulacion(bad)


@pytest.mark.asyncio
async def test_get_institucion_list_response_is_not_found(monkeypatch):
    async def fake_fetch(url, params=None, session=None):
        return [{"institucion": "Otra"}]

    monkeypatch.setattr(gobec_client, "_fetch_json", fake_fetch)
    assert await gobec_client.get_institucion("8") is None
    assert await gobec_client.get_regulacion("8") is None


# gob.ec answers /regulaciones/{id} (and /instituciones/{id}) with a
# one-element list, which the stricter getters treated as "not found".


async def test_get_regulacion_accepts_single_matching_list_record(monkeypatch):
    async def fake_fetch(url, params=None, session=None):
        return [{"regulacion_id": "5051", "regulacion": "Reglamento 0080"}]

    monkeypatch.setattr(gobec_client, "_fetch_json", fake_fetch)

    result = await gobec_client.get_regulacion("5051")

    assert result == {"regulacion_id": "5051", "regulacion": "Reglamento 0080"}


async def test_get_regulacion_collection_list_is_still_not_found(monkeypatch):
    async def fake_fetch(url, params=None, session=None):
        return [
            {"regulacion_id": "1", "regulacion": "A"},
            {"regulacion_id": "2", "regulacion": "B"},
        ]

    monkeypatch.setattr(gobec_client, "_fetch_json", fake_fetch)

    assert await gobec_client.get_regulacion("8") is None


async def test_get_institucion_accepts_single_matching_list_record(monkeypatch):
    async def fake_fetch(url, params=None, session=None):
        return [{"institucion_id": "8", "institucion": "Ministerio X"}]

    monkeypatch.setattr(gobec_client, "_fetch_json", fake_fetch)

    assert (await gobec_client.get_institucion("8"))["institucion"] == "Ministerio X"


@pytest.mark.parametrize(
    ("register", "name", "client_fn", "id_key", "api_size", "size"),
    [
        (
            register_search_regulaciones_tool,
            "search_regulaciones",
            "list_regulaciones",
            "regulacion_id",
            250,
            20,
        ),
        (
            register_list_instituciones_tool,
            "list_instituciones",
            "list_instituciones",
            "institucion_id",
            500,
            30,
        ),
    ],
)
async def test_listing_pages_are_consecutive(
    monkeypatch, register, name, client_fn, id_key, api_size, size
):
    listing = [{id_key: str(i)} for i in range(api_size + 5)]

    async def fake_list(page=0, session=None):
        return listing[page * api_size : (page + 1) * api_size]

    monkeypatch.setattr(gobec_client, client_fn, fake_list)
    mcp = MCPServer("test")
    register(mcp)
    fn = mcp._tool_manager.get_tool(name).fn

    seen, page = [], 1
    while True:
        data = (await fn(page=page, format="json")).structured_content
        seen += [r.get("id") or r.get(id_key) for r in data["results"]]
        if not data["hay_mas"]:
            break
        page += 1

    assert seen == [str(i) for i in range(api_size + 5)]
    assert page == -(-(api_size + 5) // size)
    assert "pide page=2" in (await fn()).content[0].text


async def test_find_regulaciones_matches_at_the_start_of_a_word(httpx_mock):
    httpx_mock.add_response(
        url="https://www.gob.ec/api/v1/regulaciones?page=0",
        json=[
            {"regulacion_id": "1", "regulacion": "ESTRUCTURA TARIFARIA"},
            {"regulacion_id": "2", "regulacion": "Reglamento del RUC"},
        ],
    )

    busqueda = await gobec_client.find_regulaciones("RUC", max_pages=1)

    assert [r["regulacion_id"] for r in busqueda["resultados"]] == ["2"]


@pytest.mark.parametrize("query", ["¿datos personales?", "ley, datos", "«Datos» de personales"])
async def test_find_regulaciones_ignores_punctuation(httpx_mock, query):
    httpx_mock.add_response(
        url="https://www.gob.ec/api/v1/regulaciones?page=0",
        json=[
            {"regulacion_id": "1", "regulacion": "Ley de datos personales"},
            {"regulacion_id": "2", "regulacion": "Reglamento de tránsito"},
        ],
    )

    busqueda = await gobec_client.find_regulaciones(query, max_pages=1)

    assert [r["regulacion_id"] for r in busqueda["resultados"]] == ["1"]


async def test_find_regulaciones_keeps_codes_whole(httpx_mock):
    httpx_mock.add_response(
        url="https://www.gob.ec/api/v1/regulaciones?page=0",
        json=[
            {"regulacion_id": "1", "regulacion": "Acuerdo MDT-2019-003"},
            {"regulacion_id": "2", "regulacion": "Acuerdo MDT-2020-003 que reforma el de 2019"},
        ],
    )

    busqueda = await gobec_client.find_regulaciones("MDT-2019-003", max_pages=1)

    assert [r["regulacion_id"] for r in busqueda["resultados"]] == ["1"]


@pytest.mark.parametrize(
    ("query", "ids"),
    [
        # Acronym first; "importantes" and "garantizar" are not the ANT.
        ("ANT", ["48", "7"]),
        ("ministerio salud", ["9"]),
        ("ministerio de salud", ["9"]),
        # In the name before in the description.
        ("tránsito", ["48", "7"]),
    ],
)
async def test_find_institucion_matches_words_and_ranks(httpx_mock, query, ids):
    httpx_mock.add_response(
        url="https://www.gob.ec/api/v1/instituciones?page=0",
        json=[
            {
                "institucion_id": "1",
                "institucion": "GAD Uno",
                "siglas": None,
                "descripcion": "Garantizar servicios importantes mediante la planificación",
            },
            {
                "institucion_id": "7",
                "institucion": "GAD Dos",
                "siglas": "GD",
                "descripcion": "Delegado de la ANT para el tránsito",
            },
            {
                "institucion_id": "48",
                "institucion": "Agencia Nacional de Tránsito",
                "siglas": "ANT",
            },
            {"institucion_id": "9", "institucion": "Ministerio de Salud Pública", "siglas": "MSP"},
        ],
    )
    httpx_mock.add_response(url="https://www.gob.ec/api/v1/instituciones?page=1", json=[])

    busqueda = await gobec_client.find_institucion(query)

    assert [i["institucion_id"] for i in busqueda["resultados"]] == ids
