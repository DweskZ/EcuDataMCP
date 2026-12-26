import httpx
import pytest

from helpers.sources import msp_datos_client as msp

_DAV_URL = "https://almacenamiento.msp.gob.ec/public.php/webdav/"
_DATE = "Tue, 01 Jul 2025 03:56:33 GMT"


def _listing(folder: str, *entries: tuple[str, int | None]) -> str:
    """A WebDAV answer in the shape the server gives; size None is a folder."""
    rows = "".join(
        f"<d:response><d:href>/public.php/webdav/{path}</d:href><d:propstat><d:prop>"
        f"<d:getlastmodified>{_DATE}</d:getlastmodified>"
        + ("" if size is None else f"<d:getcontentlength>{size}</d:getcontentlength>")
        + "</d:prop></d:propstat></d:response>"
        for path, size in ((folder, None), *entries)
    )
    return f'<?xml version="1.0"?><d:multistatus xmlns:d="DAV:">{rows}</d:multistatus>'


@pytest.fixture(autouse=True)
def _clean(monkeypatch):
    msp._cache.clear()
    monkeypatch.setattr(
        msp, "_SHARES", {"Nutrición": ("tokenA", ""), "Emergencias": ("tokenB", "2020/")}
    )


def _mock(httpx_mock, token: str, folder: str, **response) -> None:
    httpx_mock.add_response(
        method="PROPFIND",
        url=_DAV_URL + folder,
        match_headers={"Authorization": httpx.BasicAuth(token, "")._auth_header},
        **response,
    )


async def test_walks_year_folders_and_builds_direct_links(httpx_mock):
    _mock(httpx_mock, "tokenA", "", status_code=207, text=_listing("", ("2024/", None)))
    _mock(
        httpx_mock,
        "tokenA",
        "2024/",
        status_code=207,
        text=_listing(
            "2024/",
            ("2024/1.1.%20Metadatos%20nutricion.csv", 562),
            ("2024/MSP_Nutrici%c3%b3n_2024.xlsx", 7323),
            ("2024/MSP_Nutrici%c3%b3n_DD_2024.xls", 100),
        ),
    )
    # Only the 2020 folder is asked for: later years hold patient records.
    _mock(
        httpx_mock,
        "tokenB",
        "2020/",
        status_code=207,
        text=_listing("2020/", ("2020/MSP_Emergencias_2020.csv", 5361)),
    )

    result = await msp.search_archivos()
    assert [(a["anio"], a["tipo"], a["formato"]) for a in result["archivos"]] == [
        (2024, "datos", "XLSX"),
        (2024, "diccionario", "XLS"),
        (2020, "datos", "CSV"),
    ]
    first = result["archivos"][0]
    assert first["url"] == (
        "https://almacenamiento.msp.gob.ec/index.php/s/tokenA/download"
        "?path=%2F2024&files=MSP_Nutrici%C3%B3n_2024.xlsx"
    )
    assert (first["tamano_bytes"], first["fecha"]) == (7323, "2025-07-01")
    assert result["paginas_fallidas"] == []

    # The second call answers from the cache.
    found = await msp.search_archivos("nutricion 2024 diccionario")
    assert [a["formato"] for a in found["archivos"]] == ["XLS"]


async def test_a_folder_that_fails_is_reported(httpx_mock):
    _mock(httpx_mock, "tokenA", "", status_code=401)
    _mock(
        httpx_mock,
        "tokenB",
        "2020/",
        status_code=207,
        text=_listing("2020/", ("2020/MSP_Emergencias_2020.csv", 5361)),
    )
    result = await msp.search_archivos()
    assert len(result["archivos"]) == 1
    assert result["paginas_fallidas"] == ["Nutrición"]


async def test_pages_without_a_listing_raise(httpx_mock):
    _mock(httpx_mock, "tokenA", "", status_code=200, text="<html>Mantenimiento</html>")
    _mock(httpx_mock, "tokenB", "2020/", status_code=207, text=_listing("2020/"))
    with pytest.raises(ValueError, match="no trae su lista"):
        await msp.search_archivos()
