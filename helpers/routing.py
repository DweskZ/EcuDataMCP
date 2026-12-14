"""Multi-origin routing: send a tool call to the server that can reach its source.

Each hosted copy of this server sees a different slice of the Ecuadorian
sources (docs/ORACLE_INSTANCE.md, the 2026-12-14 survey): the Bogota VM
reaches Supercias and ANDA but not the SRI, Render reaches the SRI and CENACE
but not Supercias. SERCOP is in neither list: since 2026-12-14 no hosted copy
opens a connection to it. With ECUADOR_MCP_ORIGIN and ECUADOR_MCP_PEERS set,
every copy lists every tool and forwards a call to the origin that reaches its
source, so a client connected to either copy gets the union. With neither set
nothing changes: every tool runs where it was called.

ROUTES holds only the tools that are bound to an origin. A tool that is absent
from it runs locally on every copy.
"""

from __future__ import annotations

import contextvars
import logging
import os
import time
from collections.abc import Awaitable, Callable
from typing import Any

import httpx2
from mcp.client.client import Client
from mcp.client.streamable_http import streamable_http_client
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp_types import CallToolResult

from helpers import usage
from helpers.logging import MAIN_LOGGER_NAME

logger = logging.getLogger(MAIN_LOGGER_NAME)

ORIGIN_ENV = "ECUADOR_MCP_ORIGIN"
PEERS_ENV = "ECUADOR_MCP_PEERS"
PEER_TOKEN_ENV = "ECUADOR_MCP_PEER_TOKEN"

# Set on every forwarded request. A copy that receives it never forwards the
# call again, so two copies with different tables cannot bounce a call.
FORWARDED_HEADER = "x-ecudata-forwarded"

# Origins are listed in order of preference. Measured 2026-12-14 (29 URLs, one
# request each, plus the hidden-tool lists of the two deployments).
_SUPERCIAS_REGISTRY = ("search_companias", "get_compania_info", "search_ranking", "get_financials")
_SUPERCIAS_AUDITORS = ("search_auditores", "get_auditor_info")
_ANDA = (
    "search_anda",
    "get_anda_survey_info",
    "get_anda_materiales",
    "download_anda_microdata",
)
_SRI = ("get_sri_ruc_info", "search_sri_ruc")
_CENACE = ("get_cenace_tablero", "get_cenace_boletin")

ROUTES: dict[str, tuple[str, ...]] = {
    # Supercias exports and ANDA connect from the Bogota VM; Render drops both.
    # The auditors list is small, so Render also serves it (2026-12-14).
    **dict.fromkeys(_SUPERCIAS_REGISTRY, ("oracle",)),
    **dict.fromkeys(_SUPERCIAS_AUDITORS, ("oracle", "render")),
    **dict.fromkeys(_ANDA, ("oracle",)),
    "get_estadistica_electrica": ("oracle",),
    # The SRI connects from the VM but never answers, and CENACE is slower from
    # it. SERCOP has no entry: neither copy connects to it (see GEOBLOCKED_TOOLS).
    **dict.fromkeys(_SRI, ("render",)),
    **dict.fromkeys(_CENACE, ("render",)),
}

# A peer that failed to connect or answered 5xx is skipped for this long.
_COOLDOWN_SECONDS = 30.0
_CONNECT_TIMEOUT_SECONDS = 10.0
_CALL_TIMEOUT_SECONDS = 90.0

_forwarded_request: contextvars.ContextVar[bool] = contextvars.ContextVar(
    "forwarded_request", default=False
)
_down_until: dict[str, float] = {}


def get_origin() -> str | None:
    value = os.getenv(ORIGIN_ENV, "").strip().lower()
    return value or None


def get_peers() -> dict[str, str]:
    """Peer name to MCP endpoint, from ``name=url`` pairs split by commas."""
    peers: dict[str, str] = {}
    for item in os.getenv(PEERS_ENV, "").split(","):
        name, _, url = item.partition("=")
        name, url = name.strip().lower(), url.strip()
        if name and url:
            peers[name] = url
    return peers


def is_active() -> bool:
    return get_origin() is not None and bool(get_peers())


def remote_routes() -> dict[str, tuple[str, ...]]:
    """Tools this copy forwards, each with its configured peers in order."""
    origin, peers = get_origin(), get_peers()
    if origin is None:
        return {}
    routes = {}
    for tool, origins in ROUTES.items():
        if origin in origins:
            continue
        reachable = tuple(name for name in origins if name in peers)
        if reachable:
            routes[tool] = reachable
    return routes


async def _call_peer(url: str, tool: str, arguments: dict[str, Any]) -> CallToolResult:
    headers = {FORWARDED_HEADER: "1"}
    token = os.getenv(PEER_TOKEN_ENV, "").strip()
    if token:
        headers["Authorization"] = f"Bearer {token}"
    timeout = httpx2.Timeout(_CALL_TIMEOUT_SECONDS, connect=_CONNECT_TIMEOUT_SECONDS)
    async with httpx2.AsyncClient(headers=headers, timeout=timeout) as http:
        transport = streamable_http_client(url, http_client=http)
        async with Client(transport, read_timeout_seconds=_CALL_TIMEOUT_SECONDS) as client:
            return await client.call_tool(tool, arguments)


def _mark_origin(result: CallToolResult, peer: str) -> CallToolResult:
    """Say in the structured metadata which origin answered."""
    content = result.structured_content
    if isinstance(content, dict) and isinstance(content.get("metadatos"), dict):
        content["metadatos"]["origen"] = peer
    return result


async def forward(
    tool: str,
    arguments: dict[str, Any],
    *,
    call_peer: Callable[[str, str, dict[str, Any]], Awaitable[CallToolResult]] = _call_peer,
) -> CallToolResult:
    """Run ``tool`` on the first peer that answers.

    Only a failure to get an answer moves on to the next peer: a connection
    error, a timeout or an HTTP error. A result the peer itself marked as an
    error (a RUC that does not exist, a source that is down) comes back
    unchanged, because asking another origin the same question would repeat it.
    """
    if _forwarded_request.get():
        raise ToolError(f"{tool} no está disponible en este origen y no se reenvía otra vez.")

    peers = get_peers()
    order = remote_routes().get(tool, ())
    now = time.monotonic()
    # When every peer is cooling down, try them anyway rather than fail blind.
    candidates = [name for name in order if _down_until.get(name, 0.0) <= now] or list(order)

    failures = []
    started = time.perf_counter()
    for name in candidates:
        try:
            result = await call_peer(peers[name], tool, arguments)
        except Exception as exc:
            _down_until[name] = time.monotonic() + _COOLDOWN_SECONDS
            cause = _leaf_exception(exc)
            failures.append(f"{name} ({type(cause).__name__})")
            logger.warning("Forwarding %s to %s failed: %s", tool, name, type(cause).__name__)
            continue
        usage.record(tool, ok=not result.is_error, duration_ms=_elapsed_ms(started))
        return _mark_origin(result, name)

    usage.record(tool, ok=False, duration_ms=_elapsed_ms(started))
    if not failures:
        raise ToolError(f"{tool} no tiene un origen configurado para atender la consulta.")
    raise ToolError(
        f"{tool} depende de otro origen y ninguno respondió: {', '.join(failures)}. "
        "Reintenta en un minuto."
    )


def _leaf_exception(exc: BaseException) -> BaseException:
    """The error inside the exception groups the HTTP transport raises."""
    while isinstance(exc, BaseExceptionGroup) and exc.exceptions:
        exc = exc.exceptions[0]
    return exc


def _elapsed_ms(started: float) -> float:
    return (time.perf_counter() - started) * 1000


def _make_forwarder(tool: str) -> Callable[..., Awaitable[CallToolResult]]:
    async def forwarder(**arguments: Any) -> CallToolResult:
        return await forward(tool, arguments)

    return forwarder


def install_forwarders(mcp: MCPServer) -> list[str]:
    """Replace the body of each remote tool with a call to its peer.

    The tool stays registered with its own schema, annotations and output
    contract, so clients see the same tool whichever copy runs it. A tool that
    is not registered here (hidden, or outside the profile) is skipped.
    """
    installed = []
    for tool_name in sorted(remote_routes()):
        # The SDK has no public accessor for a registered Tool; remove_tool and
        # add_tool would drop its schema and annotations.
        registered = mcp._tool_manager.get_tool(tool_name)
        if registered is None:
            continue
        registered.fn = _make_forwarder(tool_name)
        registered.is_async = True
        installed.append(tool_name)
    return installed


def with_forward_guard(inner_app: Callable[..., Awaitable[None]]) -> Callable[..., Awaitable[None]]:
    """Remember, for the length of a request, that a peer forwarded it."""

    async def app(scope: dict, receive: Callable, send: Callable) -> None:
        if scope.get("type") == "http":
            marked = any(key.lower() == FORWARDED_HEADER.encode() for key, _ in scope["headers"])
            token = _forwarded_request.set(marked)
            try:
                await inner_app(scope, receive, send)
            finally:
                _forwarded_request.reset(token)
            return
        await inner_app(scope, receive, send)

    return app
