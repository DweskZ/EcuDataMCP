"""Classify live-source smoke responses without hiding server regressions."""

from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class SmokeAssessment:
    """One smoke assertion outcome."""

    status: str
    detail: str = ""
    source: str | None = None


_DEGRADED_SOURCES = (
    # A wait page instead of the listing (gremios_client._page), 2026-12-25.
    ("fedexpor_wait_page", "fedexpor.com", "página de espera"),
    (
        # Seen 2026-12-12 from a GitHub runner, a home connection and the
        # Bogotá VM: every path under /server/rest/services (the folder
        # listing, COE2, SAT) answers an IIS 404 and the host root is the
        # default IIS page, so the ArcGIS Server behind it is gone. Not a
        # regression in the client; revisit if the SGR publishes a new URL.
        "sgr_arcgis_unavailable",
        "sgrportal.gestionderiesgos.gob.ec",
        "404 not found",
    ),
    (
        # The same ArcGIS server from 2026-12-15 on: the runner no longer
        # completes the TCP handshake with sgrportal.gestionderiesgos.gob.ec
        # (ConnectTimeout on every retry, on the 12-15, 12-16 and 12-16
        # evening runs). A server that answered 404 on every path three days
        # earlier and now does not answer at all is being taken down, not
        # blocked. The two tools below read only that server; their other
        # errors (a parse failure, a changed layer) still fail.
        "sgr_arcgis_unavailable",
        "error al consultar eventos sgr",
        "connecttimeout",
    ),
    (
        "sgr_arcgis_unavailable",
        "error al listar estaciones sat",
        "connecttimeout",
    ),
    (
        "datos_abiertos_ckan",
        "datosabiertos.gob.ec",
        "rechazó la conexión (403)",
    ),
    (
        "cenace_tls",
        "cenace.gob.ec",
        "certificate_verify_failed",
    ),
    (
        "sercop_compras_publicas",
        "compraspublicas.gob.ec",
        "fuera de latinoamérica",
    ),
    (
        "censo_ecuador_geoblock",
        "censoecuador.gob.ec",
        "bloqueo geográfico",
    ),
    (
        # Seen 2026-10-08 and 2026-10-10: the ~37 MB directory download on a
        # cold runner outlasts search_companias's inline wait.
        "supercias_directory_cold_start",
        "directorio de supercías",
        "segundo plano",
    ),
    (
        # "no existe todavía" is the first-build wording. The schema-version
        # mismatch message shares the "segundo plano" suffix but is a
        # regression signal (a stale DB that needs rebuilding), not a
        # cold start.
        "supercias_financials_cold_start",
        "base de datos financiera de supercías",
        "no existe todavía",
        "automáticamente en segundo plano",
    ),
    (
        # Seen 2026-10-17 on the runner: both Supercías hosts
        # (mercadodevalores, appscvsmovil) drop the TCP handshake from
        # datacenter IPs (geo_proxy._DEFAULT_GEO_HOSTS), so search_companias,
        # search_auditores and the financials build all end in a
        # ConnectTimeout. A geo block, not a regression.
        "supercias_geoblock",
        "supercias.gob.ec",
        "no se pudo conectar",
    ),
    (
        # Seen 2026-11-04 from a home connection in Ecuador: the SRI's public
        # RUC pages answer every RUC with their own "Error en el Sistema"
        # page and HTTP 500 (tried 1790016919001 and 0990004196001 by
        # hand). The SRI's system, not this repo. On 2026-11-25 only the
        # establishments page (ruc-establec.jspa) did, from both hosted
        # servers; get_sri_ruc_info now returns the registry record without
        # establishments in that case, so this entry covers the registry page.
        "sri_ficha_ruc_down",
        "ruc-establec.jspa",
        "500 internal server error",
    ),
    (
        # Seen 2026-11-04 from a home connection in Ecuador: the ASP.NET
        # report site answered its own landing page with a 500, so
        # list_catalogo(fuente='arconel') and get_arconel_reporte both fail.
        # The site is down, not this repo.
        "arconel_reportes_down",
        "reportes.arconel.gob.ec",
        "500 internal server error",
    ),
    (
        # Seen 2026-11-05 to 2026-11-07 on the runner: the IESS certificate
        # form never answers in time, while the same call from Render (no
        # proxy for iess.gob.ec) returned the certificate on 2026-11-07. On
        # 2026-11-25 the submit took 12 to 30 s or more from a home connection
        # as well, so this is the IESS generating the PDF slowly rather than a
        # block; the client waits 75 s since then, and this entry covers what
        # still outlasts it.
        "iess_certificado_timeout",
        "certificado de cumplimiento patronal del iess",
        "readtimeout",
    ),
    (
        # Seen 2026-11-09 and 2026-11-10 on the runner: the same IESS form,
        # this time failing at the TCP handshake instead of mid-response.
        "iess_certificado_timeout",
        "certificado de cumplimiento patronal del iess",
        "connecttimeout",
    ),
    (
        # Seen 2026-11-10 on the runner: Emelnorte's WordPress answered the
        # posts API with HTTP 202 and an empty body, while the same URL gave
        # JSON from a home connection. A bot challenge for datacenter IPs.
        "emelnorte_bot_block",
        "cortes de emelnorte",
        "respuesta vacía o no válida",
    ),
    (
        # Seen 2026-11-09 on the runner: ElecGalápagos' WordPress returned
        # 503 on the posts API; it answered normally the next day.
        "elecgalapagos_down",
        "elecgalapagos.com.ec",
        "503 service unavailable",
    ),
    (
        # Seen 2026-10-23 and 2026-10-24 on the runner: infoMIES never
        # completes the TCP handshake from datacenter IPs (30 s timeout), the
        # same block Render hits. A geo block, not a regression.
        "infomies_geoblock",
        "info.desarrollohumano.gob.ec",
        "no se pudo conectar",
    ),
    (
        # Seen 2026-11-07 on the runner and from Canada: educacion.gob.ec
        # never completes the TCP handshake from outside Ecuador.
        "minedec_geoblock",
        "educacion.gob.ec",
        "no se pudo conectar",
    ),
    (
        # EPMMOP did not answer from Canada or the Bogotá VM (2026-11-30) and
        # answers from a connection in Ecuador (2026-12-23).
        "epmmop_geoblock",
        "epmmop.quito.gob.ec",
        "no se pudo conectar",
    ),
    (
        # Answers from Ecuador, not from Render or the Bogotá VM (2026-12-26).
        "msp_datos_geoblock",
        "almacenamiento.msp.gob.ec",
        "no se pudo conectar",
    ),
    (
        # Confirmed live 2026-09-18: search_anda 503'd on one run, then
        # 403'd on the next from a different network -- the same
        # GitHub-Actions-runner geo/bot block already seen on INEC's other
        # censoecuador.gob.ec property, not a transient blip (the generic
        # 5xx check below wouldn't have caught this consistent 403).
        "anda_inec_geoblock",
        "anda.inec.gob.ec",
        "403 forbidden",
    ),
    (
        # Confirmed live 2026-09-19: list_instituciones/search_tramites/
        # search_regulaciones/get_regulacion_info all failed the same way in
        # one run -- gob.ec answered a (likely geo/bot-blocked) request with
        # HTTP 200 and an empty/non-JSON body rather than a 4xx, so
        # resp.json() raised instead of raise_for_status(). See
        # gobec_client._fetch_json, which now wraps that into this message.
        "gobec_geoblock",
        "el portal gob.ec devolvió una respuesta vacía o no válida",
    ),
    (
        # Confirmed live 2026-09-19: www.censoecuador.gob.ec's TLS
        # certificate (notAfter 2026-09-18 23:59:59 GMT, per `openssl
        # s_client`) expired the day before this run -- a genuine upstream
        # outage, not the missing-intermediate case helpers/tls.py's
        # _OS_TRUST_HOST_SUFFIXES retry already handles (that retry still
        # fully verifies the chain, so it fails the same way once the leaf
        # itself is expired).
        "censo_ecuador_tls_expired",
        "censo ecuador",
        "certificate has expired",
    ),
    (
        # Seen 2026-10-11 on the runner: www.superbancos.gob.ec serves a leaf
        # valid until 2027-04 but omits its intermediate, and the verification
        # chain the runner builds ends in an expired certificate. An upstream
        # TLS chain problem, not a regression here.
        "superbancos_tls_chain",
        "superbancos",
        "certificate has expired",
    ),
    (
        # Same host, same missing intermediate; the runner's trust store
        # reports it as an unknown issuer on some runs instead of expired.
        "superbancos_tls_chain",
        "superbancos",
        "unable to get local issuer certificate",
    ),
    (
        # Both financial archive sections failed at TCP connect from GitHub
        # 2026-12-10..12, but the Bogotá deployment returned their catalogs
        # 2026-12-12. The restriction is network-dependent; its exact cause
        # is not confirmed, so continue testing and report degradation, not
        # a geo skip. Other Superbancos errors still fail.
        "superbancos_connect_timeout",
        "de superbancos: connecttimeout",
    ),
    (
        # The INAMHI GeoServer failed to connect from GitHub on 2026-12-11
        # and 12 and from Bogotá on 2026-12-12. This is not evidence of a
        # geo block. Keep parsing errors and other sources' failures hard.
        "inamhi_geoserver_unreachable",
        "de inamhi: all connection attempts failed",
    ),
    (
        # The same GeoServer from 2026-12-25 on: it accepts the connection and
        # then sends nothing for 30 s. Every try of the scheduled runs of
        # 12-25, 12-26 and 12-28 to 12-31 ended so; on 12-27 it answered.
        # INAMHI's server being slow, not a changed catalog.
        "inamhi_geoserver_unreachable",
        "de inamhi: readtimeout",
    ),
    (
        # Seen on the runner 2026-12-29, 12-30 and 12-31: eppetroecuador.ec
        # never completes the TCP handshake, on both passes. It answered on
        # 12-27 and 12-28, so this is not listed as a geo block. A page that
        # loads but parses wrong still fails.
        "petroecuador_connect_timeout",
        "precios de combustibles: connecttimeout",
    ),
    (
        # Seen 2026-11-16 on the runner and from a local machine: both SGR
        # ArcGIS services (COE2 and SAT) answer HTTP 200 with
        # {"error": {"code": 500, "message": "9017$SITE_NOT_INITIALIZED"}},
        # i.e. the ArcGIS site itself is not running. The day before it was a
        # bare ConnectError, which stays a failure on purpose. SGR's server,
        # not this repo.
        "sgr_arcgis_down",
        "sgr (arcgis)",
        "site_not_initialized",
    ),
    (
        # Seen on the runner 2026-11-12, 11-14, 11-15 and 11-16, and from a
        # local machine 2026-11-16: api.worldbank.org answers its metadata
        # endpoints in ~0.2 s but never returns the /country/{iso}/indicator/
        # data endpoint (30-60 s without a byte, for ECU and COL and several
        # indicators). wdi_client already bounds each attempt at 35 s and
        # retries, so this is the source, not a missing retry.
        "wdi_data_timeout",
        "error al consultar wdi",
        "readtimeout",
    ),
    (
        # www.sri.gob.ec/datasets fails intermittently from the cloud: a
        # ConnectError on the runner 2026-11-18 and a ReadError from the Oracle
        # VM on 2026-11-20 and 11-21, while the same call (130 files) loaded
        # from the VM and from a Colombian VPN exit on 2026-11-23/24. Not an
        # outage and not a block: the page needs this repo's legacy-cipher TLS
        # client (curl cannot even handshake with it), and the host drops
        # connections now and then. Only these two observed shapes of the
        # sri_datasets error count; a page that loads but parses wrong, or
        # another source's ConnectError, stays a failure.
        "sri_datasets_intermittent",
        "archivos de sri_datasets",
        "connecterror",
    ),
    (
        "sri_datasets_intermittent",
        "archivos de sri_datasets",
        "readerror",
    ),
)

# Sources blocked by country or datacenter IP. Without a LatAm egress
# (ECUADOR_MCP_GEO_PROXY, see docs/GEOBLOCK_PLAN.md) these are expected to
# fail, so the smoke run reports them as skipped rather than degraded.
GEOBLOCKED_SOURCES = frozenset(
    {
        "datos_abiertos_ckan",
        "sercop_compras_publicas",
        "censo_ecuador_geoblock",
        "anda_inec_geoblock",
        "gobec_geoblock",
        "supercias_geoblock",
        "infomies_geoblock",
        "minedec_geoblock",
        "epmmop_geoblock",
        "msp_datos_geoblock",
    }
)

# httpx's own raise_for_status() message format (confirmed against
# httpx._models.Response.raise_for_status): "Server error '503 Service
# Unavailable' for url '<url>'". A 5xx from a known-flaky live source is
# that source misbehaving (down, overloaded, restarting). Confirmed live:
# anda.inec.gob.ec 503'd on 2026-09-18's scheduled run and was unreachable/
# inconsistent (timeout, then 403) minutes later -- a flaky host, not a
# regression in this repo.
_HTTPX_SERVER_ERROR_RE = re.compile(r"Server error '5\d\d[^']*' for url 'https?://([^/']+)")

# Only hosts already named by a known-degradation entry above get the 5xx
# pass. A 5xx from any other host can be a changed endpoint or a request
# this repo builds wrongly (a 500 on a malformed query), so it stays a
# failure until it is understood and added to _DEGRADED_SOURCES.
_HOST_MARKER_RE = re.compile(r"[a-z0-9-]+(\.[a-z0-9-]+)+")
_UPSTREAM_5XX_HOSTS = frozenset(
    marker
    for _name, *markers in _DEGRADED_SOURCES
    for marker in markers
    if _HOST_MARKER_RE.fullmatch(marker)
)


# A network blip on one call: the request timed out, the connection dropped, or
# a gateway answered 502/503/504. The scheduled smoke run failed on a different
# source nearly every day of 2026-11-16..23 (CEPALSTAT, World Bank, BVG,
# CentroSur, ARCONEL's 503, ANDA, salud.gob.ec), each a single call that
# answered normally on the next run. Retrying such a call once or twice tells a
# blip from a source that is really down, without a per-source allowlist entry
# for every host that happens to time out on a given day.
_TRANSIENT_NETWORK_RE = re.compile(
    r"ConnectTimeout|ReadTimeout|PoolTimeout|ConnectError|ReadError"
    r"|RemoteProtocolError|All connection attempts failed|la fuente no respondió a tiempo"
    r"|Server error '50[234][^']*' for url",
    re.IGNORECASE,
)


def is_transient_network_error(text: str) -> bool:
    """True when `text` describes a timeout, dropped connection or 502/503/504."""
    return bool(_TRANSIENT_NETWORK_RE.search(text))


def _known_5xx_host(host: str) -> bool:
    host = host.casefold().rsplit(":", 1)[0]
    return any(host == known or host.endswith(f".{known}") for known in _UPSTREAM_5XX_HOSTS)


def degraded_source(text: str) -> str | None:
    """Return a known external degradation label, never a generic error."""
    normalized = text.casefold()
    for name, *markers in _DEGRADED_SOURCES:
        if all(marker.casefold() in normalized for marker in markers):
            return name
    match = _HTTPX_SERVER_ERROR_RE.search(text)
    if match and _known_5xx_host(match.group(1)):
        return f"upstream_5xx:{match.group(1)}"
    return None


def assess_response(text: str, required: list[str], is_error: bool = False) -> SmokeAssessment:
    """Classify one MCP tool response for the live smoke workflow.

    A known upstream restriction is ``degraded``. Everything else that does
    not meet the assertion is a real smoke failure, so the workflow remains a
    guard against regressions in this server and unexpected source changes.

    ``is_error`` should carry the MCP result's own ``isError`` flag when the
    caller has it. Tool failures raise ``ToolError`` with a per-tool message
    ("Error al buscar datasets: ...", "Error: ...", a bare RuntimeError
    string, ...) that does not reliably start with "Error:" or contain a
    literal ``"error"`` JSON key, so guessing failure from the text alone
    (the pre-``isError`` fallback below, kept for callers that only have
    text) can misclassify a real failure as ``ok`` -- which then crashes a
    caller that expects the text to be parseable JSON.
    """
    source = degraded_source(text)
    if "traceback" in text[:300].casefold():
        return SmokeAssessment("failed", "traceback in response")
    if is_error:
        if source:
            return SmokeAssessment("degraded", text[:240], source)
        return SmokeAssessment("failed", text[:240])
    missing = [token for token in required if token.casefold() not in text.casefold()]
    if missing:
        if source:
            return SmokeAssessment("degraded", "required fields unavailable", source)
        return SmokeAssessment("failed", f"{missing!r} not found: {text[:240]}")
    stripped = text.strip()
    if stripped.startswith(("Error:", "ERROR:")) or '"error"' in stripped[:300]:
        if source:
            return SmokeAssessment("degraded", stripped[:240], source)
        return SmokeAssessment("failed", stripped[:240])
    return SmokeAssessment("ok")
