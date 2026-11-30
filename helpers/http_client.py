"""Shared HTTP layer: client construction, TLS fallbacks and retry policy.

Every source builds its clients and retries here (docs/MCP_ARCHITECTURE.md
§ Fase 7):

- ``base_client`` is the one place an ``httpx.AsyncClient`` gets the
  User-Agent and the geo proxy for geo-blocked hosts; ``new_client`` adds a
  timeout chosen by profile and redirects.
- ``verified_client``, ``os_trust_client`` and ``insecure_client`` are the
  three TLS rungs, and ``with_tls_fallback`` climbs them for one request:
  certificate verified (SECLEVEL=1 for hosts that need legacy ciphers), then
  the OS trust store for hosts that omit their intermediate CA, then no
  verification for the allow-listed portals with expired certificates
  (helpers/tls.py decides which host gets which).
- ``safe_stream`` (helpers/safe_download.py) is the SSRF guard for URLs taken
  from external metadata; downloads go through it, re-exported here.
- ``retry`` retries a call on transport errors with backoff;
  ``send_with_retry`` also retries retryable statuses; ``get_with_retry``
  adds ``Retry-After`` and the per-host 429 cooldown, so later calls fail
  fast instead of hammering a source that already asked us to slow down.
"""

from __future__ import annotations

import asyncio
import logging
import ssl
import time
from collections.abc import Awaitable, Callable
from email.utils import parsedate_to_datetime
from typing import Any, Literal, TypeVar
from urllib.parse import urlsplit

import httpx

from helpers.geo_proxy import proxy_for
from helpers.safe_download import UnsafeUrlError, safe_stream
from helpers.tls import (
    host_allows_insecure_tls,
    host_needs_legacy_ciphers,
    legacy_cipher_context,
    os_trust_context,
    should_retry_insecure,
    should_retry_with_os_trust,
)
from helpers.user_agent import USER_AGENT

__all__ = [
    "MAX_RETRY_WAIT",
    "RETRY_STATUSES",
    "TIMEOUTS",
    "RateLimitedError",
    "UnsafeUrlError",
    "base_client",
    "cooldown_remaining",
    "get_with_retry",
    "insecure_client",
    "new_client",
    "os_trust_client",
    "reset_cooldowns",
    "retry",
    "retry_wait",
    "safe_stream",
    "send_with_retry",
    "trip_cooldown",
    "verified_client",
    "with_tls_fallback",
]

logger = logging.getLogger("ecuador_mcp")

T = TypeVar("T")

Profile = Literal["rapido", "normal", "lento"]

# rapido: small JSON APIs. normal: HTML pages and catalogs. lento: large
# files and slow government portals (bulk downloads, report servers).
TIMEOUTS: dict[str, float] = {"rapido": 15.0, "normal": 30.0, "lento": 120.0}

RETRY_STATUSES = frozenset({429, 500, 502, 503, 504})
MAX_RETRY_WAIT = 20.0

# host -> monotonic time the cooldown ends
_cooldowns: dict[str, float] = {}


# -- clients -----------------------------------------------------------------


def base_client(
    url: str, *, headers: dict[str, str] | None = None, **kwargs: Any
) -> httpx.AsyncClient:
    """An AsyncClient for ``url``'s host: User-Agent and geo proxy, nothing else.

    Other settings (timeout, redirects, verify, cookies, transport) are the
    caller's; httpx's own defaults apply to what it leaves out.
    """
    return httpx.AsyncClient(
        headers={"User-Agent": USER_AGENT, **(headers or {})},
        proxy=proxy_for(url),
        **kwargs,
    )


def new_client(
    url: str,
    *,
    profile: Profile = "normal",
    timeout: float | httpx.Timeout | None = None,
    headers: dict[str, str] | None = None,
    follow_redirects: bool = True,
    **kwargs: Any,
) -> httpx.AsyncClient:
    """base_client with a timeout (by profile unless given) and redirects followed."""
    return base_client(
        url,
        headers=headers,
        timeout=TIMEOUTS[profile] if timeout is None else timeout,
        follow_redirects=follow_redirects,
        **kwargs,
    )


def verified_client(url: str, **kwargs: Any) -> httpx.AsyncClient:
    """The client a download of ``url`` starts with, certificate verified.

    Hosts with old TLS configs need SECLEVEL=1 to complete the handshake at
    all. download_bytes and the Range readers share this, so a .zip on such a
    host is read by Range the same way its other files are downloaded.
    """
    verify: ssl.SSLContext | bool = (
        legacy_cipher_context() if host_needs_legacy_ciphers(url) else True
    )
    return base_client(url, verify=verify, **kwargs)


def os_trust_client(url: str, **kwargs: Any) -> httpx.AsyncClient:
    """Fully verified, with the OS trust store plus the bundled intermediates."""
    return base_client(url, verify=os_trust_context(), **kwargs)


def insecure_client(url: str, **kwargs: Any) -> httpx.AsyncClient:
    """Cliente sin verificación TLS, limitado a hosts de la lista permitida.

    El reintento inseguro se decide sobre la URL original, pero safe_stream()
    sigue las redirecciones salto a salto; sin este hook un redirect a otro
    host heredaría verify=False. El hook corre en cada petición y rechaza
    cualquier host fuera de la lista.
    """

    async def _only_allowed_hosts(request: httpx.Request) -> None:
        if not host_allows_insecure_tls(str(request.url)):
            raise UnsafeUrlError(
                f"Redirección a '{request.url.host}' rechazada: no se permite "
                "TLS sin verificar fuera de los hosts permitidos"
            )

    return base_client(url, verify=False, event_hooks={"request": [_only_allowed_hosts]}, **kwargs)


async def with_tls_fallback(
    url: str,
    session: httpx.AsyncClient | None,
    attempt: Callable[[httpx.AsyncClient], Awaitable[T]],
) -> T:
    """Run ``attempt(client)``, retrying on the next TLS rung when the handshake fails.

    Without a ``session`` the first try uses verified_client(url), closed at
    the end. A ConnectError that helpers/tls.py recognises as a missing
    intermediate CA retries on os_trust_client; one from an allow-listed
    portal with a broken certificate retries on insecure_client. The retry
    only happens when the handshake fails, before any byte is read.
    """
    own = session is None
    client = verified_client(url) if session is None else session
    try:
        try:
            return await attempt(client)
        except httpx.ConnectError as exc:
            if should_retry_with_os_trust(exc, url):
                logger.warning(
                    "TLS verification failed for %s: server didn't send its "
                    "intermediate CA; retrying with it bundled locally "
                    "(still fully verified)",
                    url,
                )
                async with os_trust_client(url) as os_trust_session:
                    return await attempt(os_trust_session)
            if not should_retry_insecure(exc, url):
                raise
            logger.warning(
                "TLS verification failed for %s (portal cert expired); "
                "retrying without verification",
                url,
            )
            async with insecure_client(url) as insecure_session:
                return await attempt(insecure_session)
    finally:
        if own:
            await client.aclose()


# -- retries -----------------------------------------------------------------


async def _sleep(seconds: float) -> None:
    # Looked up at call time, so a test that patches asyncio.sleep reaches it.
    await asyncio.sleep(seconds)


async def retry(
    call: Callable[[], Awaitable[T]],
    *,
    attempts: int = 3,
    retry_on: type[BaseException] | tuple[type[BaseException], ...] = httpx.TransportError,
    retry_if: Callable[[BaseException], bool] | None = None,
    backoff: Callable[[int], float] = lambda attempt: 2.0 * attempt,
    label: str = "",
    sleep: Callable[[float], Awaitable[None]] = _sleep,
) -> T:
    """Await ``call()``, retrying when it raises ``retry_on``.

    ``retry_if`` narrows that further (an HTTPStatusError only for some
    statuses, say). ``backoff(attempt)`` gives the wait after a failed
    attempt (1-based). The last attempt's error is raised as is. With a
    ``label`` each retry is logged as a warning.
    """
    for attempt in range(1, attempts + 1):
        try:
            return await call()
        except retry_on as exc:
            if attempt == attempts or (retry_if is not None and not retry_if(exc)):
                raise
            if label:
                logger.warning(
                    "%s: %s (intento %d de %d); reintentando",
                    label,
                    type(exc).__name__,
                    attempt,
                    attempts,
                )
            await sleep(backoff(attempt))
    raise AssertionError("unreachable: attempts must be >= 1")


async def send_with_retry(
    send: Callable[[], Awaitable[httpx.Response]],
    *,
    attempts: int = 3,
    retry_statuses: frozenset[int] = RETRY_STATUSES,
    status_wait: Callable[[httpx.Response, int], float],
    transport_wait: Callable[[int], float],
    label: str = "",
    sleep: Callable[[float], Awaitable[None]] = _sleep,
) -> httpx.Response:
    """Send a request, retrying transport errors and retryable statuses.

    Attempts are 1-based in both wait functions. A transport error on the
    last attempt is raised; a retryable status on the last attempt is
    returned for the caller to judge.
    """
    for attempt in range(1, attempts + 1):
        last = attempt == attempts
        try:
            response = await send()
        except httpx.TransportError:
            if last:
                raise
            await sleep(transport_wait(attempt))
            continue
        if response.status_code not in retry_statuses or last:
            return response
        wait = status_wait(response, attempt)
        logger.warning("%s answered %s; retrying in %.1f s", label, response.status_code, wait)
        await sleep(wait)
    raise AssertionError("unreachable: attempts must be >= 1")


class RateLimitedError(RuntimeError):
    """A host kept answering 429, or is still in its cooldown."""

    def __init__(self, host: str, seconds_left: float) -> None:
        super().__init__(
            f"{host} limitó las consultas (HTTP 429); reintenta en ~{seconds_left:.0f} s"
        )
        self.host = host
        self.seconds_left = seconds_left


def _host(url: str) -> str:
    return (urlsplit(url).hostname or "").lower()


def cooldown_remaining(host: str) -> float:
    return max(0.0, _cooldowns.get(host, 0.0) - time.monotonic())


def trip_cooldown(host: str, seconds: float) -> None:
    _cooldowns[host] = max(_cooldowns.get(host, 0.0), time.monotonic() + seconds)
    logger.warning("Cooldown for %s: %.0f s after repeated HTTP 429", host, seconds)


def reset_cooldowns() -> None:
    _cooldowns.clear()


def retry_wait(response: httpx.Response, attempt: int) -> float:
    """Seconds to wait before the next attempt, from Retry-After when given.

    Retry-After can be seconds or an HTTP date. Without it the wait grows
    with the attempt (0-based here). Always between 1 s and MAX_RETRY_WAIT,
    so a source asking for an hour does not hang a tool call.
    """
    default = 2.0 * (attempt + 1)
    raw = response.headers.get("Retry-After")
    wait = default
    if raw:
        try:
            wait = float(raw)
        except ValueError:
            try:
                wait = parsedate_to_datetime(raw).timestamp() - time.time()
            except (TypeError, ValueError):
                wait = default
    return min(max(wait, 1.0), MAX_RETRY_WAIT)


async def get_with_retry(
    client: httpx.AsyncClient,
    url: str,
    *,
    params: dict[str, Any] | None = None,
    attempts: int = 3,
    cooldown_seconds: float = 45.0,
    **kwargs: Any,
) -> httpx.Response:
    """GET with the shared retry policy; the caller checks the status.

    Transport errors are retried and re-raised after the last attempt. A
    retryable status on the last attempt is returned as is (5xx) or, for
    429, trips the host's cooldown and raises RateLimitedError.
    """
    host = _host(url)
    left = cooldown_remaining(host)
    if left:
        raise RateLimitedError(host, left)
    response = await send_with_retry(
        lambda: client.get(url, params=params, **kwargs),
        attempts=attempts,
        status_wait=lambda resp, attempt: retry_wait(resp, attempt - 1),
        transport_wait=lambda attempt: 1.0 * attempt,
        label=host,
    )
    if response.status_code == 429:
        trip_cooldown(host, cooldown_seconds)
        raise RateLimitedError(host, cooldown_seconds)
    return response
