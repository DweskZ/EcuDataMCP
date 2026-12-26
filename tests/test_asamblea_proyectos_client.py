import re

import pytest

from helpers.sources import asamblea_proyectos_client as client

_LISTA = re.compile(r".*/getProjectsByFilter\?.*")


def _row(system: str, id_project: int, name: str, phase: str, **extra) -> dict:
    return {
        "datePresentation": "2020-03-01T05:00:00.000Z",
        "description": name,
        "idMeetingGroup": 0,
        "idProject": id_project,
        "idTracking": 100 + id_project,
        "meetingGroupName": "No Asignada",
        "phaseName": phase,
        "procedure": "111111",
        "proposer": "PROPONENTE FICTICIO",
        "retired": False,
        "system": system,
        **extra,
    }


_ROWS = [
    _row("PPLESS_1", 7, "Ley de Prueba Antigua", "Publicado", idTracking=5007),
    _row(
        "PPLESS_2",
        7,
        "LEY DE ECONOMÍA\r\nDE PRUEBA",
        "REGISTRO OFICIAL",
        datePresentation="2025-06-02T05:00:00.000Z",
        procedure="222222",
    ),
    _row("PPLESS_2", 8, "Ley Tercera", "INFORME PARA SEGUNDO DEBATE"),
]


@pytest.fixture(autouse=True)
def _fresh_cache():
    client._cache.clear()


async def test_search_filters_both_systems(httpx_mock):
    httpx_mock.add_response(url=_LISTA, json=_ROWS)

    por_texto = await client.search_proyectos("prueba economia")
    assert [p["id_proyecto"] for p in por_texto["proyectos"]] == ["ppless2-7"]
    assert por_texto["proyectos"][0]["nombre"] == "LEY DE ECONOMÍA DE PRUEBA"

    # The site's own "Publicado" filter misses the PPLESS_2 bills.
    publicados = await client.search_proyectos(fase="publicado", limit=1)
    assert (publicados["total"], len(publicados["proyectos"])) == (2, 1)

    assert (await client.search_proyectos(tramite="222222"))["total"] == 1
    assert (await client.search_proyectos(desde="2025-01-01", hasta="2025-06-02"))["total"] == 1
    with pytest.raises(ValueError, match="AAAA-MM-DD"):
        await client.search_proyectos(desde="2025")


async def test_empty_or_changed_list_is_an_error(httpx_mock):
    httpx_mock.add_response(url=_LISTA, json=[])
    with pytest.raises(ValueError, match="vacía"):
        await client.search_proyectos("x")

    httpx_mock.add_response(url=_LISTA, html="<html>mantenimiento</html>")
    with pytest.raises(ValueError, match="no devolvió una lista"):
        await client.search_proyectos("x")


async def test_documents_use_the_endpoint_of_each_system(httpx_mock):
    httpx_mock.add_response(url=_LISTA, json=_ROWS)
    httpx_mock.add_response(
        url=f"{client._API}/getFilesListPpless1?parProcessInstanceId=5007",
        json=[{"estado": "Registro Oficial", "nombreArchivo": "Año 1.pdf", "url": "abc-1"}],
    )
    httpx_mock.add_response(
        url=f"{client._API}/getFilesListPpless2?parIdProject=7",
        json=[
            {
                "documentType": "Votaciones",
                "fileName": "voto 1.zip",
                "filePresentationDate": "2025-07-01T05:00:00.000Z",
                "phaseName": "INFORME PARA SEGUNDO DEBATE",
                "url": "ppless/9_task/",
            }
        ],
    )

    antiguo = (await client.get_documentos("ppless1-7"))["archivos"][0]
    assert antiguo["url"] == f"{client._ALFRESCO}/abc-1/A%C3%B1o%201.pdf"

    nuevo = await client.get_documentos("ppless2-7")
    assert nuevo["archivos"][0]["url"] == (
        f"{client.SITE}/api-download/?parFileName=voto+1.zip&parSystem=ppless"
        "&parSubDirectory=ppless%2F9_task%2F"
    )
    assert nuevo["archivos"][0]["formato"] == "zip"
    assert "ni el publicado en el Registro Oficial" in nuevo["notas"][0]


async def test_bare_number_shared_by_two_bills_is_not_guessed(httpx_mock):
    httpx_mock.add_response(url=_LISTA, json=_ROWS)
    with pytest.raises(ValueError, match="ppless2-7.*ppless1-7"):
        await client.get_documentos("7")
    with pytest.raises(ValueError, match="No hay un proyecto"):
        await client.get_documentos("999")
