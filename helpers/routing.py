"""Multi-origin routing: send a tool call to the server that can reach its source.

Each hosted copy of this server sees a different slice of the Ecuadorian
sources (docs/ORACLE_INSTANCE.md, the 2026-12-14 survey): the Bogota VM
reaches Supercias and ANDA but not the SRI, Render reaches the SRI and CENACE
but not Supercias. SERCOP is in neither list: since 2026-12-14 no hosted copy
opens a connection to it. With ECUADOR_MCP_ORIGIN and ECUADOR_MCP_PEERS set,
every copy lists every tool and forwards a call to the origin that reaches its
source, so a client connected to either copy gets the union. With neither set
nothing changes: every tool runs where it was called.

ROUTES holds only the tools that are bound to origins, and says which origins
may serve each one. Among those, the copy that runs a call is picked from what
every origin measured for the tool's source (helpers/source_health.py, read from
each peer's /health): origins where the source is blocked, unreachable or down
are skipped, `ok` beats `slow`, and a tie goes to this copy so a call that can
run here does not take a hop. When nothing has been measured yet, the order in
ROUTES decides. A tool that is absent from ROUTES runs locally on every copy,
except for the parameter values VALUE_ROUTES names: those go to the origin that
reaches their host, while the tool's other values stay where they were called.
"""

from __future__ import annotations

import asyncio
import contextvars
import inspect
import logging
import os
import time
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urlsplit

import httpx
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
    # The SRI connects from the VM but never answers. CENACE answers from both
    # (0.2 s from the VM, 2026-12-14). SERCOP has no entry: neither copy connects
    # to it (see GEOBLOCKED_TOOLS).
    **dict.fromkeys(_SRI, ("render",)),
    **dict.fromkeys(_CENACE, ("oracle", "render")),
}

# Tool -> (parameter, value -> origins), for a tool that reads a different host for
# each value. EPMMOP's site answers Render (four queries, 1-7 s) and times out on
# connect from the Bogota VM (2026-12-25).
VALUE_ROUTES: dict[str, tuple[str, dict[str, tuple[str, ...]]]] = {
    "search_archivos": ("fuente", {"epmmop": ("render",)}),
}

# The source (a name in helpers/source_health.SOURCES) whose state decides where
# a tool runs. A tool missing here, like get_estadistica_electrica, keeps the
# order in ROUTES: nothing measures the host it reads.
SOURCE_FOR: dict[str, str] = {
    **dict.fromkeys(("search_companias", "get_compania_info"), "supercias_directorio"),
    **dict.fromkeys(_SUPERCIAS_AUDITORS, "supercias_directorio"),
    **dict.fromkeys(("search_ranking", "get_financials"), "supercias_ranking"),
    **dict.fromkeys(_ANDA, "anda"),
    **dict.fromkeys(_SRI, "sri"),
    **dict.fromkeys(_CENACE, "cenace"),
}

# State names from helpers/source_health.py, kept here as strings because that
# module imports the HTTP layer, which imports geo_proxy, which imports this one.
# A state not listed (blocked, tls, unreachable, down) rules the origin out.
_STATE_RANK = {"ok": 0, "unknown": 1, "slow": 2}
# A measurement older than this is treated as unknown.
_MAX_MEASUREMENT_AGE_SECONDS = 1800.0
_PEER_HEALTH_TTL_SECONDS = 60.0
_PEER_HEALTH_TIMEOUT_SECONDS = 5.0

# A peer that failed to connect or answered 5xx is skipped for this long.
_COOLDOWN_SECONDS = 30.0
_CONNECT_TIMEOUT_SECONDS = 10.0
_CALL_TIMEOUT_SECONDS = 90.0

_forwarded_request: contextvars.ContextVar[bool] = contextvars.ContextVar(
    "forwarded_request", default=False
)
_down_until: dict[str, float] = {}
# peer name -> (monotonic time its /health was read, its answer or None)
_peer_health: dict[str, tuple[float, dict[str, Any] | None]] = {}
# tool -> origins in the order the last call tried them, for /health
_last_order: dict[str, list[str]] = {}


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


def remote_values() -> list[str]:
    """Parameter values this copy forwards, as ``tool(parameter=value)``."""
    own, peers = get_origin(), get_peers()
    if own is None:
        return []
    return sorted(
        f"{tool}({parameter}={value})"
        for tool, (parameter, values) in VALUE_ROUTES.items()
        for value, origins in values.items()
        if own not in origins and any(n in peers for n in origins)
    )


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


def _peer_health_url(mcp_url: str) -> str:
    parts = urlsplit(mcp_url)
    return f"{parts.scheme}://{parts.netloc}/health"


async def _fetch_peer_health(url: str) -> dict[str, Any] | None:
    timeout = httpx2.Timeout(_PEER_HEALTH_TIMEOUT_SECONDS)
    try:
        async with httpx2.AsyncClient(timeout=timeout) as http:
            response = await http.get(_peer_health_url(url))
            response.raise_for_status()
            data = response.json()
    except Exception as exc:
        logger.warning("Reading /health of %s failed: %s", url, type(_leaf_exception(exc)).__name__)
        return None
    if not isinstance(data, dict):
        return None
    return {
        "sources": data.get("sources") if isinstance(data.get("sources"), dict) else {},
        "hidden_tools": set(data.get("hidden_tools") or ()),
    }


async def _peer_data(names: list[str]) -> dict[str, dict[str, Any] | None]:
    """Each peer's sources and hidden tools, read at most once a minute."""
    peers = get_peers()
    now = time.monotonic()
    stale = [
        n
        for n in names
        if n not in _peer_health or _peer_health[n][0] + _PEER_HEALTH_TTL_SECONDS <= now
    ]
    answers = await asyncio.gather(*(_fetch_peer_health(peers[n]) for n in stale))
    for name, data in zip(stale, answers, strict=True):
        _peer_health[name] = (time.monotonic(), data)
    return {name: _peer_health[name][1] for name in names}


def _measurement(sources: dict[str, Any] | None, source: str | None) -> tuple[str, float]:
    """State and seconds of ``source`` in one origin's sources; unknown if absent or old."""
    entry = (sources or {}).get(source) if source else None
    if not isinstance(entry, dict) or "state" not in entry:
        return "unknown", 0.0
    try:
        age = (datetime.now(UTC) - datetime.fromisoformat(entry["checked_at"])).total_seconds()
    except (KeyError, TypeError, ValueError):
        return "unknown", 0.0
    if age > _MAX_MEASUREMENT_AGE_SECONDS:
        return "unknown", 0.0
    return str(entry["state"]), float(entry.get("seconds") or 0.0)


def rank_origins(
    tool: str,
    *,
    own: str | None,
    peers: set[str],
    own_sources: dict[str, Any],
    peer_data: dict[str, dict[str, Any] | None],
) -> list[str]:
    """Origins to try for ``tool``, best first; this copy appears as ``own``.

    Only origins ROUTES allows for the tool, and that this copy can reach, are
    considered. One whose source is blocked, unreachable, down or fails TLS is
    dropped, and so is a peer that hides the tool. The rest sort by state (`ok`,
    then not measured, then `slow`), then this copy first, then the faster
    measurement, then ROUTES order. When nothing is left, every allowed origin
    is tried in ROUTES order: a stale or wrong measurement must not leave a
    tool with nowhere to run.
    """
    allowed = [n for n in ROUTES.get(tool, ()) if n == own or n in peers]
    source = SOURCE_FOR.get(tool)
    ranked = []
    for index, name in enumerate(allowed):
        if name == own:
            state, seconds = _measurement(own_sources, source)
        else:
            data = peer_data.get(name)
            if data is not None and tool in data["hidden_tools"]:
                continue
            state, seconds = _measurement(data["sources"] if data else None, source)
        if state not in _STATE_RANK:
            continue
        ranked.append(((_STATE_RANK[state], name != own, seconds, index), name))
    return [name for _, name in sorted(ranked)] or allowed


async def plan(tool: str) -> list[str]:
    """Where to run ``tool`` now, from this copy's and its peers' measurements."""
    # Imported here: see the note on _STATE_RANK.
    from helpers import source_health

    source_health.refresh_if_stale()
    own, peers = get_origin(), get_peers()
    wanted = [n for n in ROUTES.get(tool, ()) if n != own and n in peers]
    peer_data = await _peer_data(wanted)
    return rank_origins(
        tool,
        own=own,
        peers=set(peers),
        own_sources=source_health.snapshot(),
        peer_data=peer_data,
    )


async def _run_local(local: Callable[..., Any], arguments: dict[str, Any]) -> Any:
    result = local(**arguments)
    return await result if inspect.isawaitable(result) else result


async def route(
    tool: str,
    arguments: dict[str, Any],
    local: Callable[..., Any],
    *,
    call_peer: Callable[[str, str, dict[str, Any]], Awaitable[CallToolResult]] | None = None,
    origins: tuple[str, ...] | None = None,
) -> Any:
    """Run ``tool`` here or on the best peer, and fall through the list on failure.

    Only a failure to get an answer moves on to the next origin: a connection
    error, a timeout or an HTTP error. A result a peer itself marked as an error
    (a RUC that does not exist, a source that is down) comes back unchanged,
    because asking another origin the same question would repeat it. A request
    that a peer forwarded here always runs here, or fails if ROUTES does not
    allow this copy to serve the tool.

    ``origins`` replaces ROUTES for a value in VALUE_ROUTES; nothing measures
    those hosts, so they are tried in the order given.
    """
    call_peer = call_peer or _call_peer
    own = get_origin()
    if _forwarded_request.get():
        if own in (origins or ROUTES.get(tool, ())):
            return await _run_local(local, arguments)
        raise ToolError(f"{tool} no está disponible en este origen y no se reenvía otra vez.")

    peers = get_peers()
    if origins is None:
        order = await plan(tool)
        _last_order[tool] = order
    else:
        order = [n for n in origins if n == own or n in peers]
    now = time.monotonic()
    # When every peer is cooling down, try them anyway rather than fail blind.
    candidates = [n for n in order if n == own or _down_until.get(n, 0.0) <= now] or order

    failures = []
    started = time.perf_counter()
    for name in candidates:
        if name == own:
            try:
                return await _run_local(local, arguments)
            except ToolError as exc:
                # The source did not answer from here; another origin may reach it.
                transport_error = _transport_cause(exc)
                if name == candidates[-1] or transport_error is None:
                    raise
                failures.append(f"{name} ({type(transport_error).__name__})")
                continue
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


def last_orders() -> dict[str, list[str]]:
    """The origins each routed tool tried on its last call, best first."""
    return dict(sorted(_last_order.items()))


def _transport_cause(exc: BaseException) -> httpx.TransportError | None:
    """The connection error behind ``exc``; some clients wrap it more than once."""
    cause = exc.__cause__
    while cause is not None and not isinstance(cause, httpx.TransportError):
        cause = cause.__cause__
    return cause


def _leaf_exception(exc: BaseException) -> BaseException:
    """The error inside the exception groups the HTTP transport raises."""
    while isinstance(exc, BaseExceptionGroup) and exc.exceptions:
        exc = exc.exceptions[0]
    return exc


def _elapsed_ms(started: float) -> float:
    return (time.perf_counter() - started) * 1000


def _make_router(tool: str, local: Callable[..., Any]) -> Callable[..., Awaitable[Any]]:
    async def router(**arguments: Any) -> Any:
        return await route(tool, arguments, local)

    return router


def _make_value_router(tool: str, local: Callable[..., Any]) -> Callable[..., Awaitable[Any]]:
    parameter, values = VALUE_ROUTES[tool]

    async def router(**arguments: Any) -> Any:
        origins = values.get(arguments.get(parameter, ""))
        if origins is None or get_origin() in origins:
            return await _run_local(local, arguments)
        return await route(tool, arguments, local, origins=origins)

    return router


def install_forwarders(mcp: MCPServer) -> list[str]:
    """Put each routed tool behind the router, keeping its own code as the local branch.

    The tool stays registered with its own schema, annotations and output
    contract, so clients see the same tool whichever copy runs it. A tool is
    wrapped when ROUTES allows at least one configured peer to serve it; one that
    is not registered here (hidden, or outside the profile) is skipped.
    """
    own, peers = get_origin(), set(get_peers())
    installed = []
    for tool_name, allowed in sorted(ROUTES.items()):
        if not any(n in peers for n in allowed if n != own):
            continue
        # The SDK has no public accessor for a registered Tool; remove_tool and
        # add_tool would drop its schema and annotations.
        registered = mcp._tool_manager.get_tool(tool_name)
        if registered is None:
            continue
        registered.fn = _make_router(tool_name, registered.fn)
        registered.is_async = True
        installed.append(tool_name)
    for tool_name in sorted({value.partition("(")[0] for value in remote_values()}):
        registered = mcp._tool_manager.get_tool(tool_name)
        if registered is None:
            continue
        registered.fn = _make_value_router(tool_name, registered.fn)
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
