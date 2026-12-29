import asyncio
import json
import logging
from typing import Any, Literal

import httpx

from helpers import env_config
from helpers.acronyms import expand_acronyms
from helpers.cache import categories_cache
from helpers.geo_proxy import ensure_source_available
from helpers.http_client import base_client
from helpers.logging import MAIN_LOGGER_NAME
from helpers.tls import should_retry_insecure

logger = logging.getLogger(MAIN_LOGGER_NAME)

_TIMEOUT = 20.0

_NATIONAL_PORTAL_HOST = "datosabiertos.gob.ec"


def _forbidden_message(host: str) -> str:
    """What a 403 from `host` means, in words a caller can act on.

    The national portal sits behind a CDN that answers 403 to every request
    from outside Ecuador (seen 2026-11-17 from Render, Oracle Bogota, GitHub
    runners and Azure, whatever the host name, user agent or HTTP version),
    while the other portals still answer there, so the message says which
    `source` values to try instead of only blaming the network.
    """
    if host.endswith(_NATIONAL_PORTAL_HOST):
        return (
            "El portal de Datos Abiertos (datosabiertos.gob.ec) rechazó la "
            "conexión (403). El portal rechaza las conexiones desde fuera de "
            "Ecuador, también desde otros países de la región: hace falta una "
            "conexión o una VPN con salida en Ecuador. "
            "Mientras tanto, los otros portales (source='iadb', 'latacunga' o "
            "'cuenca') pueden responder desde fuera de Ecuador."
        )
    return f"El portal {host} rechazó la conexión (403)."


# Closed set of CKAN catalogs this client can talk to -- shared by every
# tools/*.py CKAN tool's `source` parameter so a client sees the valid
# values in the schema itself, not only in a docstring.
CkanSource = Literal["nacional", "cuenca", "latacunga", "iadb"]


def _not_public(resp: httpx.Response) -> bool:
    """CKAN's own 403, for a private or withdrawn record; a geoblock is not JSON."""
    try:
        return resp.json()["error"]["__type"] == "Authorization Error"
    except (ValueError, KeyError, TypeError):
        return False


def _solr_quote(value: str) -> str:
    """Quote a Solr filter value so spaces, colons or parentheses in it cannot
    change the query."""
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'


async def _fetch_json(
    url: str,
    params: dict[str, Any] | None = None,
    session: httpx.AsyncClient | None = None,
) -> Any:
    own = session is None
    if own:
        session = base_client(url)
    assert session is not None
    try:
        logger.debug("CKAN GET %s params=%s", url, params)
        try:
            resp = await session.get(url, params=params, timeout=_TIMEOUT)
        except httpx.ConnectError as exc:
            if not should_retry_insecure(exc, url):
                raise
            # www.datosabiertos.gob.ec's TLS certificate expired 2026-07-28.
            # Only allowlisted portal hosts retry once with verify=False.
            # Set CKAN_INSECURE_TLS=0 after the government renews the cert.
            logger.warning(
                "CKAN TLS verification failed for %s (portal cert expired); "
                "retrying without verification",
                url,
            )
            async with base_client(url, verify=False) as insecure_session:
                resp = await insecure_session.get(url, params=params, timeout=_TIMEOUT)
        if resp.status_code == 403 and _not_public(resp):
            raise RuntimeError(
                f"El portal {httpx.URL(url).host} dice que ese dataset o recurso no es público: "
                "existe, pero es privado o fue retirado. No es un bloqueo por país y cambiar de "
                "conexión no lo abre."
            )
        if resp.status_code == 403:
            # The national portal rejects connections from outside Ecuador (see
            # _forbidden_message). Give callers a message that points at the
            # likely cause instead of a bare "403 Forbidden".
            logger.warning("CKAN request to %s got 403 Forbidden", url)
            raise RuntimeError(_forbidden_message(httpx.URL(url).host))
        resp.raise_for_status()
        try:
            data = resp.json()
        except ValueError as exc:
            # data.iadb.org answers some calls with an empty 202 HTML page
            # (seen live 2026-12-25 on organization_list with all_fields).
            raise RuntimeError(
                f"{resp.request.url.host} respondió HTTP {resp.status_code} sin JSON: el portal "
                "no entregó datos para esta consulta (no significa que no haya resultados)."
            ) from exc
        if not data.get("success"):
            error = data.get("error", {})
            raise ValueError(f"CKAN API error: {error}")
        return _localize_result(data["result"])
    except httpx.HTTPStatusError as exc:
        # Already actionable: raise_for_status()'s own message includes the
        # URL and status code, and 403 is special-cased above.
        logger.error("CKAN request failed for %s: %s", url, exc)
        raise
    except httpx.RequestError as exc:
        # A bare ConnectTimeout/ConnectError often stringifies to "" or
        # "timed out" with no host in it, leaving the model unable to tell
        # the caller anything useful. Name the host and the failure kind.
        logger.error("CKAN request failed for %s: %s", url, exc)
        raise RuntimeError(
            f"No se pudo conectar a {exc.request.url} ({type(exc).__name__}). "
            "El portal de Datos Abiertos podría estar caído, lento, o "
            "bloqueando la conexión; reintenta en unos minutos."
        ) from exc
    finally:
        if own:
            await session.aclose()


# Other CKAN instances the tools can target via `source=` -- the same
# API shape (package_search/package_show/resource_show/...), just a
# different portal, so no separate client module is needed per source.
# "nacional" is the historical default (www.datosabiertos.gob.ec); "cuenca"
# is the municipal portal (cuencaendatos.cuenca.gob.ec, confirmed live: CKAN
# 2.9.6, 92 datasets); "latacunga" is another municipal portal, "Data
# Mashca" (datosabiertos.latacunga.gob.ec, confirmed live: 15 datasets);
# "iadb" is the Inter-American Development Bank's open-data portal
# (data.iadb.org, confirmed live 2026-09-10: standard CKAN
# package_search/package_show, 692+ datasets) -- NOT Ecuador-only, it's a
# regional/global catalog (Latin Macro Watch: 665 CSV resources across 26
# LAC countries including Ecuador; the World Bank/IADB Database of
# Political Institutions: ~180 countries, 1975-2023). See docs/RESEARCH.md
# § Fuentes internacionales con foco Ecuador.
_SOURCES = {
    "nacional": ("ckan", "ckan_site"),
    "cuenca": ("cuenca", "cuenca_site"),
    "latacunga": ("latacunga", "latacunga_site"),
    "iadb": ("iadb", "iadb_site"),
}


def _resolve_source(source: str) -> tuple[str, str]:
    try:
        keys = _SOURCES[source]
    except KeyError:
        raise ValueError(
            f"source inválido: {source!r}. Usa 'nacional', 'cuenca', 'latacunga' o 'iadb'."
        ) from None
    ensure_source_available("ckan", source, "source='cuenca', 'latacunga' o 'iadb'")
    return keys


_LOCALE_KEYS = ("es", "en", "fr", "pt_BR", "pt")


def _localize(value: Any, lang: str = "es") -> Any:
    """IADB's CKAN instance (unlike the national/municipal portals) returns
    package-level title/description/notes as a {"es": ..., "en": ..., ...}
    dict instead of a plain string (confirmed live 2026-09-10 against
    data.iadb.org/api/3/action/package_show — resource-level fields stay
    plain strings, only the package's own title/description/notes are
    localized this way). Collapse to one language so every existing tool's
    text rendering (which does `ds.get("title", ...)` expecting a string)
    keeps working unchanged for this source too, instead of printing a raw
    dict. A no-op for every other source, where these fields are already
    plain strings."""
    if not isinstance(value, dict):
        return value
    for key in (lang, *_LOCALE_KEYS):
        if value.get(key):
            return value[key]
    return next(iter(value.values()), value)


def _localize_package(pkg: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(pkg, dict):
        return pkg
    for field in ("title", "notes", "description"):
        if field in pkg:
            pkg[field] = _localize(pkg[field])
    org = pkg.get("organization")
    if isinstance(org, dict) and isinstance(org.get("title"), dict):
        org["title"] = _localize(org["title"])
    return pkg


def _localize_result(result: Any) -> Any:
    if isinstance(result, dict) and isinstance(result.get("results"), list):
        for pkg in result["results"]:
            _localize_package(pkg)
    elif isinstance(result, dict) and "resources" in result:
        _localize_package(result)
    return result


def _ckan_url(action: str, source: str = "nacional") -> str:
    api_key, _ = _resolve_source(source)
    return f"{env_config.get_base_url(api_key)}{action}"


def site_url(source: str = "nacional") -> str:
    """Public site base URL for `source`, for building dataset/resource links."""
    _, site_key = _resolve_source(source)
    return env_config.get_base_url(site_key)


async def search_datasets(
    query: str = "",
    rows: int = 20,
    start: int = 0,
    category: str = "",
    sort: str = "",
    source: str = "nacional",
    session: httpx.AsyncClient | None = None,
) -> dict[str, Any]:
    url = _ckan_url("package_search", source)
    # The expansions are names of Ecuadorian institutions: noise on the BID's
    # regional portal.
    expanded = query if source == "iadb" else expand_acronyms(query)
    params: dict[str, Any] = {
        "q": expanded,
        "rows": min(rows, 100),
        "start": start,
    }
    if category:
        params["fq"] = f"groups:{_solr_quote(category)}"
    if sort:
        params["sort"] = sort
    if expanded == query:
        return await _fetch_json(url, params=params, session=session)
    # The count does not depend on `start`, so every page of one search makes
    # the same choice.
    con_siglas, literal = await asyncio.gather(
        _fetch_json(url, params=params, session=session),
        _fetch_json(url, params={**params, "q": query}, session=session),
    )
    return literal if literal.get("count", 0) > con_siglas.get("count", 0) else con_siglas


async def search_datasets_by_filter(
    fq: str,
    rows: int = 50,
    source: str = "nacional",
    session: httpx.AsyncClient | None = None,
) -> dict[str, Any]:
    """package_search with a raw Solr filter query (e.g. "organization:antec")
    and no free-text `q`."""
    return await _fetch_json(
        _ckan_url("package_search", source),
        params={"fq": fq, "rows": min(rows, 100)},
        session=session,
    )


async def get_dataset(
    dataset_id: str, source: str = "nacional", session: httpx.AsyncClient | None = None
) -> dict[str, Any]:
    return await _fetch_json(
        _ckan_url("package_show", source), params={"id": dataset_id}, session=session
    )


async def get_resource(
    resource_id: str, source: str = "nacional", session: httpx.AsyncClient | None = None
) -> dict[str, Any]:
    return await _fetch_json(
        _ckan_url("resource_show", source), params={"id": resource_id}, session=session
    )


async def list_organizations(
    query: str = "",
    limit: int = 20,
    offset: int = 0,
    source: str = "nacional",
    session: httpx.AsyncClient | None = None,
) -> list[dict[str, Any]]:
    params: dict[str, Any] = {
        "all_fields": "true",
        "limit": min(limit, 100),
        "offset": offset,
    }
    if query:
        params["q"] = query
    return await _fetch_json(_ckan_url("organization_list", source), params=params, session=session)


async def _list_organization_packages(
    org_id: str, source: str, session: httpx.AsyncClient | None
) -> list[dict[str, Any]]:
    """Full package list for one organization.

    organization_show's own `packages` field is capped by the portal's
    per-page default -- confirmed live against a real 94-dataset
    organization, it silently returned only 10. package_search with an
    organization filter and an explicit high `rows` returns the true set.
    """
    result = await _fetch_json(
        _ckan_url("package_search", source),
        params={
            "fq": f"organization:{_solr_quote(org_id)}",
            "rows": 1000,
            "sort": "metadata_modified desc",
        },
        session=session,
    )
    return result.get("results", [])


async def get_organization(
    org_id: str,
    include_datasets: bool = True,
    source: str = "nacional",
    session: httpx.AsyncClient | None = None,
) -> dict[str, Any]:
    org = await _fetch_json(
        _ckan_url("organization_show", source), params={"id": org_id}, session=session
    )
    if include_datasets:
        org["packages"] = await _list_organization_packages(
            # The index holds the slug; organization_show also accepts the UUID.
            org.get("name") or org_id,
            source,
            session,
        )
    return org


async def list_groups(
    source: str = "nacional",
    session: httpx.AsyncClient | None = None,
) -> list[dict[str, Any]]:
    cache_key = f"group_list:{source}"
    cached = categories_cache.get(cache_key)
    if cached is not None:
        return cached
    result = await _fetch_json(
        _ckan_url("group_list", source), params={"all_fields": "true"}, session=session
    )
    categories_cache.set(cache_key, result)
    return result


async def get_group(
    group_id: str,
    include_datasets: bool = True,
    source: str = "nacional",
    session: httpx.AsyncClient | None = None,
) -> dict[str, Any]:
    params: dict[str, Any] = {"id": group_id}
    if include_datasets:
        params["include_datasets"] = "true"
    return await _fetch_json(_ckan_url("group_show", source), params=params, session=session)


async def datastore_search(
    resource_id: str,
    filters: dict[str, Any] | None = None,
    q: str = "",
    limit: int = 20,
    offset: int = 0,
    fields: list[str] | None = None,
    sort: str = "",
    source: str = "nacional",
    session: httpx.AsyncClient | None = None,
) -> dict[str, Any]:
    """Query a CKAN DataStore resource (tabular API, no full-file download)."""
    params: dict[str, Any] = {
        "resource_id": resource_id,
        "limit": min(max(limit, 1), 100),
        "offset": max(offset, 0),
    }
    if filters:
        params["filters"] = json.dumps(filters)
    if q:
        params["q"] = q
    if fields:
        params["fields"] = ",".join(fields)
    if sort:
        params["sort"] = sort
    return await _fetch_json(_ckan_url("datastore_search", source), params=params, session=session)
