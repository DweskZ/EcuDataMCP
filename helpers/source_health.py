"""What each source does when this copy asks for it, and why it fails.

A source can fail for reasons that need different answers: it refuses this
origin's IP (a geoblock), it answers but takes longer than a client waits, its
certificate does not validate, the connection is dropped, or the service is
gone. ``classify`` names which one from the outcome of one request.

``snapshot`` returns the last result for each source in ``SOURCES``. It is
refreshed in the background, at most every ``REFRESH_SECONDS``, by the first
``/health`` call after that, so the endpoint itself never waits on a government
host. ``ECUADOR_MCP_SOURCE_PROBES=0`` turns the probes off.
"""

from __future__ import annotations

import asyncio
import os
import ssl
import time
from dataclasses import asdict, dataclass
from datetime import UTC, datetime

import httpx

from helpers.http_client import verified_client, with_tls_fallback

PROBES_ENV = "ECUADOR_MCP_SOURCE_PROBES"

OK = "ok"
SLOW = "slow"
BLOCKED = "blocked"
TLS = "tls"
UNREACHABLE = "unreachable"
DOWN = "down"

# A source that answers but needs longer than this is "slow", not "ok".
SLOW_SECONDS = 10.0
# Long enough for the slowest portal seen (SERCOP's API, 24-31 s on 2026-12-14).
PROBE_TIMEOUT = httpx.Timeout(connect=10.0, read=45.0, write=10.0, pool=10.0)
REFRESH_SECONDS = 600.0
_CONCURRENT_PROBES = 6


@dataclass(frozen=True)
class Source:
    name: str
    url: str


# One URL per host the server depends on, chosen to answer 2xx or 3xx when the
# host is healthy (a 404 here reads as "down").
SOURCES = (
    Source("ckan_nacional", "https://www.datosabiertos.gob.ec/api/3/action/package_list"),
    Source("ckan_cuenca", "https://cuencaendatos.cuenca.gob.ec/"),
    Source("ckan_latacunga", "https://datosabiertos.latacunga.gob.ec/"),
    Source("ckan_iadb", "https://data.iadb.org/"),
    Source("gobec", "https://www.gob.ec/"),
    Source("sri", "https://www.sri.gob.ec/"),
    Source("sri_en_linea", "https://srienlinea.sri.gob.ec/"),
    Source("sercop_api", "https://datosabiertos.compraspublicas.gob.ec/PLATAFORMA/"),
    Source("supercias_directorio", "https://mercadodevalores.supercias.gob.ec/"),
    Source("supercias_ranking", "https://appscvsmovil.supercias.gob.ec/"),
    Source("anda", "https://anda.inec.gob.ec/anda5/"),
    Source("inec", "https://www.ecuadorencifras.gob.ec/"),
    Source("censo", "https://www.censoecuador.gob.ec/"),
    Source("arconel", "https://reportes.arconel.gob.ec/"),
    Source("cenace", "https://www.cenace.gob.ec/"),
    Source("infomies", "https://info.desarrollohumano.gob.ec/"),
    Source("minedec", "https://educacion.gob.ec/"),
    Source("superbancos", "https://www.superbancos.gob.ec/"),
    Source("trabajo", "https://www.trabajo.gob.ec/"),
    Source("seps", "https://www.seps.gob.ec/"),
    Source("iess", "https://www.iess.gob.ec/"),
    Source("bce", "https://www.bce.fin.ec/"),
    Source("igepn", "https://www.igepn.edu.ec/"),
    Source("inamhi", "https://www.inamhi.gob.ec/"),
    Source("sgr", "https://www.gestionderiesgos.gob.ec/"),
    Source("salud", "https://www.salud.gob.ec/"),
    Source("eerssa", "https://eerssa.gob.ec/"),
)


@dataclass(frozen=True)
class Result:
    state: str
    detail: str
    seconds: float | None
    checked_at: str


def classify(status: int | None, error: BaseException | None, seconds: float) -> tuple[str, str]:
    """State and a short reason for one request's outcome."""
    if error is not None:
        if _is_certificate_error(error):
            return TLS, "el certificado no valida"
        if isinstance(_leaf(error), httpx.ReadTimeout):
            # The connection opened and the host never answered: it is up, but
            # slower than we wait, which is what SERCOP did on 2026-12-14.
            return SLOW, f"sin respuesta en {seconds:.0f} s"
        return UNREACHABLE, type(_leaf(error)).__name__
    assert status is not None
    if status in (401, 403, 451):
        return BLOCKED, f"HTTP {status}"
    if status == 404 or status >= 500:
        return DOWN, f"HTTP {status}"
    if seconds >= SLOW_SECONDS:
        return SLOW, f"HTTP {status} en {seconds:.0f} s"
    return OK, f"HTTP {status}"


def _leaf(exc: BaseException) -> BaseException:
    while isinstance(exc, BaseExceptionGroup) and exc.exceptions:
        exc = exc.exceptions[0]
    return exc


def _is_certificate_error(error: BaseException) -> bool:
    error = _leaf(error)
    if isinstance(error, ssl.SSLCertVerificationError):
        return True
    text = str(error).lower()
    return "certificate" in text or "hostname mismatch" in text


async def probe(source: Source, client: httpx.AsyncClient | None = None) -> Result:
    """One GET of the source's URL, through the same TLS ladder the tools use.

    The body is not read. Without a ``client`` one is built the way the real
    clients build theirs (legacy ciphers where a host needs them).
    """
    status: int | None = None
    error: BaseException | None = None

    async def attempt(session: httpx.AsyncClient) -> int:
        # Per request: with_tls_fallback opens its retry client with httpx's 5 s.
        async with session.stream("GET", source.url, timeout=PROBE_TIMEOUT) as response:
            return response.status_code

    started = time.monotonic()
    try:
        if client is None:
            async with verified_client(
                source.url, timeout=PROBE_TIMEOUT, follow_redirects=False
            ) as own:
                status = await with_tls_fallback(source.url, own, attempt)
        else:
            status = await with_tls_fallback(source.url, client, attempt)
    except Exception as exc:  # any failure is a classified outcome, not a crash
        error = exc
    seconds = time.monotonic() - started
    state, detail = classify(status, error, seconds)
    return Result(state, detail, round(seconds, 1), datetime.now(UTC).isoformat())


async def check_all(sources: tuple[Source, ...] = SOURCES) -> dict[str, Result]:
    gate = asyncio.Semaphore(_CONCURRENT_PROBES)

    async def one(source: Source) -> tuple[str, Result]:
        async with gate:
            return source.name, await probe(source)

    return dict(await asyncio.gather(*(one(s) for s in sources)))


_results: dict[str, Result] = {}
_refreshed_at: float | None = None
_refresh_task: asyncio.Task[None] | None = None


def probes_enabled() -> bool:
    return os.environ.get(PROBES_ENV, "1").strip().lower() not in {"0", "false", "no"}


async def _refresh() -> None:
    global _refreshed_at
    _results.update(await check_all())
    _refreshed_at = time.monotonic()


def refresh_if_stale() -> None:
    """Start a background refresh when the last one is old; never waits."""
    global _refresh_task
    if not probes_enabled():
        return
    if _refresh_task is not None and not _refresh_task.done():
        return
    if _refreshed_at is not None and time.monotonic() - _refreshed_at < REFRESH_SECONDS:
        return
    _refresh_task = asyncio.get_running_loop().create_task(_refresh())


def snapshot() -> dict[str, dict[str, object]]:
    """The last result for each source; empty until the first refresh ends."""
    return {name: asdict(result) for name, result in sorted(_results.items())}
