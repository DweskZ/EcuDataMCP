"""Optional egress proxy for sources that block traffic from outside LatAm.

Set ECUADOR_MCP_GEO_PROXY (http://, https:// or socks5:// URL) to send
requests to the geoblocked hosts through an egress inside the region. Hosts
not on the list always connect directly. With no proxy set, behavior is
unchanged. See docs/GEOBLOCK_PLAN.md.
"""

from __future__ import annotations

import os
import re
from urllib.parse import urlsplit

from helpers import routing
from helpers.paths import data_dir

# Confirmed blocked from Render's network on 2026-09-30 (CKAN 403, ANDA 403,
# ARCONEL reportes 504) or documented in docs/RESEARCH.md. www.gob.ec (reset)
# and censoecuador.gob.ec (403) were confirmed from a Canadian home IP on
# 2026-10-02; listed as www.gob.ec, not gob.ec, so the suffix match doesn't
# send every *.gob.ec host through the proxy.
_DEFAULT_GEO_HOSTS = (
    "datosabiertos.gob.ec",
    "www.gob.ec",
    "censoecuador.gob.ec",
    "anda.inec.gob.ec",
    "reportes.arconel.gob.ec",
    "sisdatbi.arconel.gob.ec",
    "compraspublicas.gob.ec",
    "eerssa.gob.ec",
    # Both Supercías export hosts drop the TCP handshake from Render
    # ([Errno 110], 2026-10-07) while a Canadian home IP connects in 0.15 s.
    "mercadodevalores.supercias.gob.ec",
    "appscvsmovil.supercias.gob.ec",
    # infoMIES times out on connect from Render and the GitHub runners
    # (30 s, 2026-10-24) and loads in under a second from a Canadian home IP.
    "info.desarrollohumano.gob.ec",
    # MSP and SGR never complete the TCP handshake from Azure Brazil South
    # (30 s, 2026-11-04), though the GitHub runners reach SGR and a Canadian
    # home IP reaches MSP.
    "www.salud.gob.ec",
    "www.gestionderiesgos.gob.ec",
    "sgrportal.gestionderiesgos.gob.ec",
    # MINEDEC never completes the TCP handshake from Canada or the GitHub
    # runners (2026-11-07).
    "educacion.gob.ec",
    # Both archive sections timed out on connect from GitHub runners
    # 2026-12-10..12; the Bogotá deployment returned both catalogs on
    # 2026-12-12. Route this host via the regional egress if configured.
    "www.superbancos.gob.ec",
    # EPMMOP did not answer from Canada or the Bogotá VM (2026-11-30) and
    # loads in under a second from a connection in Ecuador (2026-12-23). Render
    # reaches it (2026-12-25), so routing sends the VM's calls there.
    "epmmop.quito.gob.ec",
    # Answers from Ecuador; times out on connect from Render and the Bogotá VM
    # (2026-12-26).
    "almacenamiento.msp.gob.ec",
)


# Tools whose only source refuses every request from Render (2026-10-07):
# ANDA answers 403, both Supercías hosts drop the connection, and infoMIES
# (2026-10-24) never completes the TCP handshake. SERCOP's API answers from
# Quito but, on 2026-12-14, opened no connection from Render or the Bogota VM
# (it did on 2026-10-07). Hidden as a whole family so a search tool never
# outlives the get tool it points to.
# CKAN, gob.ec and ARCONEL stay: from Render each either worked or fails only
# for one `source`/endpoint while the rest of the tool works.
GEOBLOCKED_TOOLS = frozenset(
    {
        "search_anda",
        "get_anda_survey_info",
        "get_anda_materiales",
        "download_anda_microdata",
        "get_estadistica_electrica",
        "search_companias",
        "get_compania_info",
        "search_auditores",
        "get_auditor_info",
        "search_ranking",
        "get_financials",
        "search_infomies_bases_mensuales",
        "search_infomies_boletines_zonales",
        "search_contratos",
        "get_contrato_info",
        "get_resumen_compras",
    }
)


# Values of a tool parameter, not whole tools, whose host refuses every hosted
# origin measured on 2026-12-19: datosabiertos.gob.ec answers 403 from Render and
# the Bogota VM, and educacion.gob.ec never opens the connection from either.
# The tools stay (the other values work), so they reject these values up front.
GEOBLOCKED_SOURCES = {
    "ckan": frozenset({"nacional"}),
    "archivos": frozenset({"minedec", "minedec_bases"}),
}


def hide_geoblocked() -> bool:
    """True when ECUADOR_MCP_HIDE_GEOBLOCKED is on and nothing else reaches the sources.

    A geo proxy or a routing peer (helpers/routing.py) reaches them, so either
    one turns the switch off.
    """
    flag = os.getenv("ECUADOR_MCP_HIDE_GEOBLOCKED", "").strip().lower()
    return (
        flag in {"1", "true", "yes", "on"} and get_geo_proxy() is None and not routing.is_active()
    )


def ensure_source_available(family: str, source: str, use_instead: str) -> None:
    """Raise ValueError when ``source`` cannot be reached from this copy.

    Applies on a copy that hides geoblocked tools (ECUADOR_MCP_HIDE_GEOBLOCKED,
    or routing between hosted origins), because no origin it knows reaches the
    source. A geo proxy reaches it, so with one set nothing is rejected, and
    neither is a copy running from Ecuador (no switch set).
    """
    if source not in GEOBLOCKED_SOURCES.get(family, ()) or get_geo_proxy() is not None:
        return
    flag = os.getenv("ECUADOR_MCP_HIDE_GEOBLOCKED", "").strip().lower()
    if flag in {"1", "true", "yes", "on"} or routing.is_active():
        raise ValueError(
            f"La fuente {source!r} no está disponible en esta copia alojada: su sitio "
            f"rechaza las conexiones desde fuera de Ecuador. Usa {use_instead}."
        )


HIDE_TOOLS_ENV = "ECUADOR_MCP_HIDE_TOOLS"


def explicit_hidden_tools() -> frozenset[str]:
    """Tool names listed in ECUADOR_MCP_HIDE_TOOLS (commas or whitespace).

    ECUADOR_MCP_HIDE_GEOBLOCKED hides a fixed set for a host that reaches
    none of the region's sources. A host that reaches some of them (the Oracle
    Bogota instance reaches ANDA and Supercias but not SERCOP or infoMIES)
    needs to say which tools cannot work there, so this names them directly.
    """
    return frozenset(name for name in re.split(r"[,\s]+", os.getenv(HIDE_TOOLS_ENV, "")) if name)


def hidden_tools() -> frozenset[str]:
    hidden = explicit_hidden_tools()
    blocked = GEOBLOCKED_TOOLS
    if any(data_dir().glob("sercop_ocds_*.sqlite3")):
        # The yearly file answers without reaching SERCOP (sercop_bulk.py).
        blocked = blocked - {"get_resumen_compras"}
    if hide_geoblocked():
        return hidden | blocked
    if routing.is_active():
        # Every origin was measured: a blocked tool that no route lists (the
        # infoMIES pair) cannot work anywhere, so it is not offered.
        return hidden | (blocked - routing.ROUTES.keys())
    return hidden


def get_geo_proxy() -> str | None:
    value = os.getenv("ECUADOR_MCP_GEO_PROXY", "").strip()
    return value or None


def get_geo_hosts() -> tuple[str, ...]:
    raw = os.getenv("ECUADOR_MCP_GEO_HOSTS", "").strip()
    if not raw:
        return _DEFAULT_GEO_HOSTS
    return tuple(h.strip().lower() for h in raw.split(",") if h.strip())


def proxy_for(url: str) -> str | None:
    """Return the geo proxy URL when ``url`` targets a listed host."""
    proxy = get_geo_proxy()
    if proxy is None:
        return None
    host = (urlsplit(url).hostname or "").lower()
    for listed in get_geo_hosts():
        if host == listed or host.endswith("." + listed):
            return proxy
    return None


def unreachable_hint(url: str) -> str:
    """Advice to append when a connection to ``url`` could not be opened."""
    if proxy_for(url) is not None:
        return "Tampoco respondió a través de ECUADOR_MCP_GEO_PROXY; reintenta en unos minutos."
    return (
        "Si el servidor corre fuera de Ecuador (por ejemplo en Render), el sitio "
        "suele descartar esas conexiones: configura ECUADOR_MCP_GEO_PROXY con "
        "una salida en la región (docs/GEOBLOCK_PLAN.md). Si no, reintenta en "
        "unos minutos."
    )
