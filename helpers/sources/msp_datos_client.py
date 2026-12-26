"""Ministry of Public Health (MSP) open data: yearly tables of services and vaccines.

https://www.salud.gob.ec/informacion-de-salud/ links eight public folders
("Datos Abiertos") on the ministry's Nextcloud, almacenamiento.msp.gob.ec. Each
one lists its files without login through the public WebDAV endpoint, where the
share token is the user name (checked 2026-12-26 from a connection in Ecuador).

Only tables of counts are listed. Outpatient visits, COVID-19 cases and
emergencies from 2021 on hold one row per patient, so they are left out. The
folders are fixed here, not read from the page, because a new one has to be
checked for patient records first.
"""

from __future__ import annotations

import asyncio
import re
from email.utils import parsedate_to_datetime
from typing import Any
from urllib.parse import quote, unquote, urlencode
from xml.etree import ElementTree as ET

import httpx

from helpers.cache import TtlCache
from helpers.geo_proxy import unreachable_hint
from helpers.http_client import new_client, retry
from helpers.text_match import matches_all_words
from helpers.tool_errors import unrecognised_page

_PAGE = "https://www.salud.gob.ec/informacion-de-salud/"
_SITE = "https://almacenamiento.msp.gob.ec"
_DAV_PATH = "/public.php/webdav/"
_DAV = {"d": "DAV:"}

# category -> (share token, folder inside the share)
_SHARES = {
    "Vacunas del esquema regular": ("CSL4rrp6FW3mmLV", ""),
    "Vacunas COVID-19": ("1U8rDQu0cfKgW9G", ""),
    "Exámenes de laboratorio e imagen": ("gWZmGBhe7hfbOzZ", ""),
    "Cirugías y anestesias": ("7O77wNbzbs4VE0p", ""),
    "Nutrición": ("aPUzCOnx0Ip1MyA", ""),
    # The later years are one row per patient.
    "Emergencias": ("yDCA3vZfSgZZpJk", "2020/"),
}

_NOTA = (
    "Tablas anuales de conteos del MSP, sin datos de pacientes. 2020 viene por cantón y año; de "
    "2021 a 2024, por mes: vacunas por establecimiento, laboratorio y cirugías por cantón y "
    "servicio o especialidad. Vacunas COVID-19 cubre solo del 21 de enero al 30 de junio de 2021 "
    "(dosis por día, provincia, sexo y grupo de edad): no es el total del año. Nutrición y "
    "emergencias, solo 2020. Los CSV usan `;` y latin-1. El "
    "`diccionario` de cada año explica las columnas, que cambian de un año a otro. El ministerio "
    "publica además consulta externa, casos COVID-19 y emergencias desde 2021 con una fila por "
    "paciente: no se listan aquí."
)

_cache = TtlCache(ttl_seconds=86400.0, persist="msp_datos")


def _item(categoria: str, token: str, path: str, size: int, modified: str) -> dict[str, Any]:
    folder, _, name = path.rpartition("/")
    year = re.search(r"20\d\d", path)
    params = urlencode({"path": f"/{folder}", "files": name}, quote_via=quote)
    return {
        "titulo": f"{categoria}: {name}",
        "url": f"{_SITE}/index.php/s/{token}/download?{params}",
        "formato": name.rsplit(".", 1)[-1].upper(),
        "tipo": "diccionario" if "_DD_" in name else "datos",
        "categoria": categoria,
        "anio": int(year[0]) if year else None,
        "fecha": parsedate_to_datetime(modified).date().isoformat(),
        "tamano_bytes": size,
    }


async def _list_folder(
    client: httpx.AsyncClient, categoria: str, token: str, folder: str
) -> list[dict[str, Any]]:
    url = f"{_SITE}{_DAV_PATH}{quote(folder)}"
    response = await retry(
        lambda: client.request("PROPFIND", url, auth=(token, ""), headers={"Depth": "1"})
    )
    response.raise_for_status()
    if response.status_code != 207:
        raise unrecognised_page(f"La carpeta {_SITE}/index.php/s/{token} no trae su lista")
    out = []
    for entry in ET.fromstring(response.content).iterfind("d:response", _DAV):
        path = unquote(entry.findtext("d:href", "", _DAV)).removeprefix(_DAV_PATH)
        if path == folder:
            continue
        if path.endswith("/"):
            out.extend(await _list_folder(client, categoria, token, path))
        # "1.1. Metadatos ...csv" only names the staff member in charge.
        elif "metadatos" not in path.lower():
            size = int(entry.findtext(".//d:getcontentlength", "", _DAV))
            modified = entry.findtext(".//d:getlastmodified", "", _DAV)
            out.append(_item(categoria, token, path, size, modified))
    return out


async def _share_files(client: httpx.AsyncClient, categoria: str) -> list[dict[str, Any]]:
    cached = _cache.get(categoria)
    if cached is not None:
        return cached
    token, folder = _SHARES[categoria]
    try:
        files = await _list_folder(client, categoria, token, folder)
        if not files:
            raise unrecognised_page(f"La carpeta {_SITE}/index.php/s/{token} está vacía")
    except Exception as exc:
        stale = _cache.serve_stale(categoria, exc)
        if stale is None:
            raise
        return stale
    _cache.set(categoria, files)
    return files


async def search_archivos(query: str = "") -> dict[str, Any]:
    """Files whose category, name, type, format or year hold every word of `query`."""
    async with new_client(_SITE) as client:
        results = await asyncio.gather(
            *(_share_files(client, categoria) for categoria in _SHARES), return_exceptions=True
        )
    failed = {c: r for c, r in zip(_SHARES, results, strict=True) if isinstance(r, BaseException)}
    if len(failed) == len(_SHARES):
        exc = next(iter(failed.values()))
        if isinstance(exc, (httpx.ConnectError, httpx.ConnectTimeout)):
            raise httpx.ConnectError(
                f"No se pudo conectar a {_SITE} ({type(exc).__name__}). {unreachable_hint(_SITE)}"
            ) from exc
        raise exc
    archivos = [
        a
        for files in results
        if not isinstance(files, BaseException)
        for a in files
        if matches_all_words(query, a["titulo"], a["tipo"], a["formato"], str(a["anio"]))
    ]
    # Newest year first; within a category the data before its dictionary.
    archivos.sort(key=lambda a: (-(a["anio"] or 0), list(_SHARES).index(a["categoria"]), a["tipo"]))
    return {
        "source": "Ministerio de Salud Pública, Datos Abiertos",
        "url_fuente": _PAGE,
        "nota": _NOTA,
        "archivos": archivos,
        "paginas_fallidas": list(failed),
    }
