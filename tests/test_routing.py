from datetime import UTC, datetime, timedelta

import httpx
import pytest
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp_types import CallToolResult, TextContent

from helpers import routing, source_health
from helpers.cache import TtlCache
from helpers.geo_proxy import GEOBLOCKED_TOOLS, hidden_tools
from helpers.sources import supercias_client
from tools.get_auditor_info import register_get_auditor_info_tool
from tools.search_auditores import register_search_auditores_tool

PEERS = "oracle=https://oracle.example/mcp,render=https://render.example/mcp"


@pytest.fixture(autouse=True)
def _clean_state(monkeypatch):
    for name in (
        routing.ORIGIN_ENV,
        routing.PEERS_ENV,
        routing.PEER_TOKEN_ENV,
        "ECUADOR_MCP_HIDE_GEOBLOCKED",
        "ECUADOR_MCP_HIDE_TOOLS",
        "ECUADOR_MCP_GEO_PROXY",
    ):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(routing, "_down_until", {})
    monkeypatch.setattr(routing, "_peer_health", {})
    monkeypatch.setattr(routing, "_last_order", {})
    monkeypatch.setattr(source_health, "_results", {})


def _route_as(monkeypatch, origin, peers=PEERS):
    monkeypatch.setenv(routing.ORIGIN_ENV, origin)
    monkeypatch.setenv(routing.PEERS_ENV, peers)


def _result(text="ok", *, error=False, metadatos=None):
    structured = {"metadatos": metadatos} if metadatos is not None else None
    return CallToolResult(
        content=[TextContent(type="text", text=text)],
        structured_content=structured,
        is_error=error,
    )


def _sources(minutes_old=0, **states):
    """Sources as a /health reports them: name -> (state, seconds) pairs."""
    checked = (datetime.now(UTC) - timedelta(minutes=minutes_old)).isoformat()
    return {
        name: {"state": state, "seconds": seconds, "detail": "", "checked_at": checked}
        for name, (state, seconds) in states.items()
    }


def _peer(sources=None, hidden=()):
    return {"sources": sources or {}, "hidden_tools": set(hidden)}


def _rank(tool, own, *, own_sources=None, peer_data=None, peers=("oracle", "render")):
    return routing.rank_origins(
        tool,
        own=own,
        peers={p for p in peers if p != own},
        own_sources=own_sources or {},
        peer_data=peer_data or {},
    )


# -- configuration ----------------------------------------------------------


def test_nothing_is_routed_without_configuration():
    assert not routing.is_active()
    assert routing.remote_routes() == {}


def test_peers_are_parsed_from_name_url_pairs(monkeypatch):
    monkeypatch.setenv(routing.PEERS_ENV, " Oracle = https://a.example/mcp?x=1 , broken, =nope")
    assert routing.get_peers() == {"oracle": "https://a.example/mcp?x=1"}


def test_origin_without_peers_is_not_active(monkeypatch):
    monkeypatch.setenv(routing.ORIGIN_ENV, "oracle")
    assert not routing.is_active()


def test_oracle_forwards_only_what_render_alone_serves(monkeypatch):
    _route_as(monkeypatch, "oracle")
    remote = routing.remote_routes()
    assert remote["get_sri_ruc_info"] == ("render",)
    assert "search_contratos" not in remote
    # Either copy may serve CENACE and the auditors list.
    assert "get_cenace_tablero" not in remote
    assert "search_auditores" not in remote
    assert "search_companias" not in remote


def test_render_forwards_supercias_registry_and_anda_to_oracle(monkeypatch):
    _route_as(monkeypatch, "render")
    remote = routing.remote_routes()
    assert remote["search_companias"] == ("oracle",)
    assert remote["search_anda"] == ("oracle",)
    # main() skips the 356 MB financials download on a copy that forwards this.
    assert remote["get_financials"] == ("oracle",)
    assert "get_sri_ruc_info" not in remote
    assert "search_auditores" not in remote


def test_every_route_names_a_known_origin():
    assert {o for origins in routing.ROUTES.values() for o in origins} <= {"oracle", "render"}


def test_every_source_a_tool_depends_on_is_measured():
    measured = {s.name for s in source_health.SOURCES}
    assert set(routing.SOURCE_FOR.values()) <= measured
    assert set(routing.SOURCE_FOR) <= set(routing.ROUTES)


def test_sercop_has_no_route_and_is_hidden_where_routing_is_active(monkeypatch):
    sercop = {"search_contratos", "get_contrato_info", "get_resumen_compras"}
    assert not sercop & set(routing.ROUTES)
    _route_as(monkeypatch, "render")
    assert sercop <= hidden_tools()


def test_routing_turns_off_hide_geoblocked_but_hides_what_no_origin_reaches(monkeypatch):
    monkeypatch.setenv("ECUADOR_MCP_HIDE_GEOBLOCKED", "1")
    assert hidden_tools() == GEOBLOCKED_TOOLS
    _route_as(monkeypatch, "render")
    assert hidden_tools() == {
        "search_infomies_bases_mensuales",
        "search_infomies_boletines_zonales",
        "search_contratos",
        "get_contrato_info",
        "get_resumen_compras",
    }


# -- ranking by what each origin measured -----------------------------------


def test_this_copy_goes_first_when_both_origins_reach_the_source():
    ok = _sources(cenace=("ok", 3.0))
    order = _rank(
        "get_cenace_tablero",
        "render",
        own_sources=ok,
        peer_data={"oracle": _peer(_sources(cenace=("ok", 0.2)))},
    )
    assert order == ["render", "oracle"]


def test_an_origin_that_cannot_reach_the_source_is_dropped():
    order = _rank(
        "get_sri_ruc_info",
        "oracle",
        own_sources=_sources(sri=("unreachable", 4.0)),
        peer_data={"render": _peer(_sources(sri=("ok", 0.8)))},
        peers=("render",),
    )
    assert order == ["render"]


@pytest.mark.parametrize("state", ["blocked", "tls", "unreachable", "down"])
def test_every_failure_state_rules_a_peer_out(state):
    order = _rank(
        "get_cenace_tablero",
        "oracle",
        own_sources=_sources(cenace=("ok", 0.2)),
        peer_data={"render": _peer(_sources(cenace=(state, 1.0)))},
    )
    assert order == ["oracle"]


def test_an_ok_peer_beats_a_slow_local_source():
    order = _rank(
        "get_cenace_tablero",
        "oracle",
        own_sources=_sources(cenace=("slow", 30.0)),
        peer_data={"render": _peer(_sources(cenace=("ok", 3.0)))},
    )
    assert order == ["render", "oracle"]


def test_a_measured_ok_beats_an_origin_that_was_never_measured():
    order = _rank(
        "get_cenace_tablero",
        "oracle",
        own_sources={},
        peer_data={"render": _peer(_sources(cenace=("ok", 3.0)))},
    )
    assert order == ["render", "oracle"]


def test_nothing_measured_falls_back_to_this_copy_then_the_routes_order():
    assert _rank("search_auditores", "render") == ["render", "oracle"]
    assert _rank("search_auditores", "oracle") == ["oracle", "render"]


def test_a_stale_measurement_counts_as_not_measured():
    old = _sources(minutes_old=60, cenace=("unreachable", 10.0))
    order = _rank("get_cenace_tablero", "oracle", own_sources=old)
    assert order == ["oracle", "render"]


def test_when_every_origin_is_measured_bad_they_are_all_tried_in_routes_order():
    bad = _sources(cenace=("blocked", 1.0))
    order = _rank("get_cenace_tablero", "render", own_sources=bad, peer_data={"oracle": _peer(bad)})
    assert order == ["oracle", "render"]


def test_a_peer_that_hides_the_tool_is_not_asked():
    order = _rank(
        "get_cenace_tablero",
        "oracle",
        own_sources=_sources(cenace=("slow", 30.0)),
        peer_data={"render": _peer(_sources(cenace=("ok", 3.0)), hidden=["get_cenace_tablero"])},
    )
    assert order == ["oracle"]


def test_an_origin_that_routes_does_not_allow_is_never_chosen():
    # The company directory (37 MB) stays off Render whatever Render measures.
    order = _rank(
        "search_companias",
        "render",
        own_sources=_sources(supercias_directorio=("ok", 1.8)),
        peer_data={"oracle": _peer(_sources(supercias_directorio=("ok", 0.2)))},
    )
    assert order == ["oracle"]


def test_a_tool_with_no_measured_source_keeps_the_routes_order():
    assert _rank("get_estadistica_electrica", "render") == ["oracle"]


def test_an_origin_without_a_configured_peer_is_left_out():
    assert _rank("get_cenace_tablero", "oracle", peers=("oracle",)) == ["oracle"]


# -- reading the peers' /health ----------------------------------------------


def test_the_peers_health_url_is_at_the_root_of_its_host():
    assert routing._peer_health_url("https://a.example/mcp") == "https://a.example/health"
    assert routing._peer_health_url("http://10.0.0.5:8000/mcp") == "http://10.0.0.5:8000/health"


async def test_peer_health_is_read_once_a_minute(monkeypatch):
    _route_as(monkeypatch, "oracle")
    reads = []

    async def fake_fetch(url):
        reads.append(url)
        return _peer(_sources(sri=("ok", 0.8)))

    monkeypatch.setattr(routing, "_fetch_peer_health", fake_fetch)
    await routing._peer_data(["render"])
    await routing._peer_data(["render"])
    assert reads == ["https://render.example/mcp"]


async def test_plan_reads_this_copys_own_measurements_and_the_peers(monkeypatch):
    _route_as(monkeypatch, "oracle")
    monkeypatch.setattr(
        source_health,
        "_results",
        {
            "sri": source_health.Result(
                "unreachable", "ConnectTimeout", 10.0, datetime.now(UTC).isoformat()
            )
        },
    )

    async def fake_fetch(url):
        return _peer(_sources(sri=("ok", 0.8)))

    monkeypatch.setattr(routing, "_fetch_peer_health", fake_fetch)
    assert await routing.plan("get_sri_ruc_info") == ["render"]


async def test_a_peer_that_does_not_answer_health_is_treated_as_unmeasured(monkeypatch):
    _route_as(monkeypatch, "render")

    async def fake_fetch(url):
        return None

    monkeypatch.setattr(routing, "_fetch_peer_health", fake_fetch)
    assert await routing.plan("search_auditores") == ["render", "oracle"]


# -- running a call ---------------------------------------------------------


async def _local(**arguments):
    return _result("local", metadatos={})


def _plan_is(monkeypatch, order):
    async def fake_plan(tool):
        return list(order)

    monkeypatch.setattr(routing, "plan", fake_plan)


async def test_a_call_runs_here_when_this_copy_is_first(monkeypatch):
    _route_as(monkeypatch, "oracle")
    _plan_is(monkeypatch, ["oracle", "render"])

    async def call_peer(url, tool, arguments):
        raise AssertionError("should not leave this copy")

    result = await routing.route("get_cenace_tablero", {}, _local, call_peer=call_peer)
    assert result.content[0].text == "local"


async def test_a_synchronous_local_tool_also_runs(monkeypatch):
    _route_as(monkeypatch, "oracle")
    _plan_is(monkeypatch, ["oracle"])

    def sync_local(**arguments):
        return "sync"

    assert await routing.route("get_cenace_tablero", {}, sync_local) == "sync"


async def test_a_call_goes_to_the_peer_and_names_it(monkeypatch):
    _route_as(monkeypatch, "oracle")
    _plan_is(monkeypatch, ["render"])
    calls = []

    async def call_peer(url, tool, arguments):
        calls.append((url, tool, arguments))
        return _result(metadatos={"contrato": "v1"})

    result = await routing.route("get_sri_ruc_info", {"ruc": "1"}, _local, call_peer=call_peer)
    assert calls == [("https://render.example/mcp", "get_sri_ruc_info", {"ruc": "1"})]
    assert result.structured_content["metadatos"] == {"contrato": "v1", "origen": "render"}
    assert routing.last_orders() == {"get_sri_ruc_info": ["render"]}


async def test_a_result_without_metadata_is_left_alone(monkeypatch):
    _route_as(monkeypatch, "oracle")
    _plan_is(monkeypatch, ["render"])

    async def call_peer(url, tool, arguments):
        return _result()

    result = await routing.route("get_sri_ruc_info", {}, _local, call_peer=call_peer)
    assert result.structured_content is None


async def test_a_peer_that_does_not_answer_hands_the_call_to_the_next_origin(monkeypatch):
    _route_as(monkeypatch, "oracle")
    _plan_is(monkeypatch, ["render", "oracle"])

    async def call_peer(url, tool, arguments):
        raise ConnectionError("down")

    result = await routing.route("get_cenace_tablero", {}, _local, call_peer=call_peer)
    assert result.content[0].text == "local"


async def test_a_peer_that_failed_is_skipped_during_the_cooldown(monkeypatch):
    _route_as(monkeypatch, "local")
    _plan_is(monkeypatch, ["oracle", "render"])
    seen = []

    async def call_peer(url, tool, arguments):
        seen.append(url)
        if "oracle" in url:
            raise ConnectionError("down")
        return _result(metadatos={})

    await routing.route("search_auditores", {}, _local, call_peer=call_peer)
    seen.clear()
    await routing.route("search_auditores", {}, _local, call_peer=call_peer)
    assert seen == ["https://render.example/mcp"]


async def test_a_result_marked_as_error_is_returned_without_trying_another_peer(monkeypatch):
    _route_as(monkeypatch, "local")
    _plan_is(monkeypatch, ["oracle", "render"])
    seen = []

    async def call_peer(url, tool, arguments):
        seen.append(url)
        return _result("no se encontró el RUC", error=True)

    result = await routing.route("search_auditores", {}, _local, call_peer=call_peer)
    assert result.is_error
    assert len(seen) == 1


async def test_every_peer_that_failed_is_reported(monkeypatch):
    _route_as(monkeypatch, "local")
    _plan_is(monkeypatch, ["oracle", "render"])

    async def call_peer(url, tool, arguments):
        raise ExceptionGroup("transport", [TimeoutError("slow")])

    with pytest.raises(ToolError) as caught:
        await routing.route("search_auditores", {}, _local, call_peer=call_peer)
    message = str(caught.value)
    assert "oracle (TimeoutError)" in message
    assert "render (TimeoutError)" in message


async def test_when_every_peer_is_cooling_down_they_are_tried_anyway(monkeypatch):
    _route_as(monkeypatch, "oracle")
    _plan_is(monkeypatch, ["render"])
    routing._down_until["render"] = 1e12
    seen = []

    async def call_peer(url, tool, arguments):
        seen.append(url)
        return _result(metadatos={})

    await routing.route("get_sri_ruc_info", {}, _local, call_peer=call_peer)
    assert seen == ["https://render.example/mcp"]


async def test_this_copy_is_not_skipped_for_a_peers_cooldown(monkeypatch):
    _route_as(monkeypatch, "oracle")
    _plan_is(monkeypatch, ["oracle", "render"])
    routing._down_until["oracle"] = 1e12
    result = await routing.route("get_cenace_tablero", {}, _local)
    assert result.content[0].text == "local"


async def test_a_forwarded_request_runs_here_when_routes_allow_it(monkeypatch):
    _route_as(monkeypatch, "oracle")
    _plan_is(monkeypatch, ["render"])  # would send it on; a forwarded call must not
    token = routing._forwarded_request.set(True)
    try:
        result = await routing.route("get_cenace_tablero", {}, _local)
    finally:
        routing._forwarded_request.reset(token)
    assert result.content[0].text == "local"


async def test_a_forwarded_request_is_never_sent_on_when_routes_do_not_allow_it(monkeypatch):
    _route_as(monkeypatch, "oracle")
    token = routing._forwarded_request.set(True)
    try:
        with pytest.raises(ToolError, match="no se reenvía otra vez"):
            await routing.route("get_sri_ruc_info", {}, _local)
    finally:
        routing._forwarded_request.reset(token)


async def test_forward_guard_marks_only_requests_that_carry_the_header():
    seen = []

    async def inner(scope, receive, send):
        seen.append(routing._forwarded_request.get())

    app = routing.with_forward_guard(inner)
    await app({"type": "http", "headers": [(b"x-ecudata-forwarded", b"1")]}, None, None)
    await app({"type": "http", "headers": [(b"accept", b"*/*")]}, None, None)
    await app({"type": "lifespan"}, None, None)
    assert seen == [True, False, False]
    assert routing._forwarded_request.get() is False


# -- installing the router ---------------------------------------------------


def _tool_named(name):
    async def body(value: str = "") -> CallToolResult:
        return _result(f"{name} local")

    body.__name__ = name
    body.__doc__ = f"{name}."
    return body


def _server_with(*tools):
    mcp = MCPServer("test")
    for name in tools:
        mcp.tool()(_tool_named(name))
    return mcp


async def test_install_keeps_the_schema_and_runs_the_original_when_this_copy_is_first(
    monkeypatch,
):
    _route_as(monkeypatch, "oracle")
    mcp = _server_with("get_cenace_tablero", "search_companias")
    _plan_is(monkeypatch, ["oracle", "render"])

    installed = routing.install_forwarders(mcp)
    assert installed == ["get_cenace_tablero"]

    listed = {tool.name: tool for tool in await mcp.list_tools()}
    assert set(listed) == {"get_cenace_tablero", "search_companias"}
    assert set(listed["get_cenace_tablero"].input_schema["properties"]) == {"value"}

    result = await mcp.call_tool("get_cenace_tablero", {"value": "x"})
    assert result.content[0].text == "get_cenace_tablero local"


async def test_install_sends_the_call_to_the_peer_the_plan_picks(monkeypatch):
    _route_as(monkeypatch, "oracle")
    mcp = _server_with("get_cenace_tablero")
    _plan_is(monkeypatch, ["render"])
    sent = []

    async def call_peer(url, tool, arguments):
        sent.append((tool, arguments))
        return _result("from render")

    monkeypatch.setattr(routing, "_call_peer", call_peer)
    routing.install_forwarders(mcp)
    result = await mcp.call_tool("get_cenace_tablero", {"value": "x"})
    assert sent == [("get_cenace_tablero", {"value": "x"})]
    assert result.content[0].text == "from render"


def test_install_skips_a_tool_that_is_not_registered(monkeypatch):
    _route_as(monkeypatch, "oracle")
    assert routing.install_forwarders(MCPServer("empty")) == []


def test_install_leaves_alone_a_tool_no_configured_peer_can_serve(monkeypatch):
    _route_as(monkeypatch, "oracle", peers="oracle=https://oracle.example/mcp")
    mcp = _server_with("get_sri_ruc_info")
    assert routing.install_forwarders(mcp) == []


async def test_a_local_connection_failure_moves_on_to_the_peer(monkeypatch):
    _route_as(monkeypatch, "oracle")
    _plan_is(monkeypatch, ["oracle", "render"])

    async def unreachable():
        try:
            raise httpx.ConnectTimeout("sin respuesta")
        except httpx.ConnectTimeout as exc:
            raise ToolError("Error al consultar") from exc

    async def not_found():
        raise ToolError("no existe") from ValueError("no existe")

    async def call_peer(url, tool, arguments):
        return _result("del par", metadatos={})

    result = await routing.route("search_auditores", {}, unreachable, call_peer=call_peer)
    assert result.content[0].text.startswith("del par")
    with pytest.raises(ToolError, match="no existe"):
        await routing.route("search_auditores", {}, not_found, call_peer=call_peer)


@pytest.mark.parametrize(
    ("tool", "register", "arguments"),
    [
        ("search_auditores", register_search_auditores_tool, {"query": "auditora"}),
        ("get_auditor_info", register_get_auditor_info_tool, {"identificacion": "0000000000001"}),
    ],
)
async def test_a_connection_error_wrapped_twice_still_moves_on(
    monkeypatch, tool, register, arguments
):
    # The Supercías client turns the timeout into a RuntimeError of its own.
    _route_as(monkeypatch, "oracle")
    _plan_is(monkeypatch, ["oracle", "render"])
    sent = []

    async def unreachable(*args, **kwargs):
        raise httpx.ConnectTimeout("sin respuesta")

    async def call_peer(url, name, arguments):
        sent.append(name)
        return _result("del par", metadatos={})

    monkeypatch.setattr(supercias_client, "_download_once", unreachable)
    monkeypatch.setattr(
        supercias_client, "_auditores_cache", TtlCache(ttl_seconds=60.0, max_entries=1)
    )
    mcp = MCPServer("test")
    register(mcp)
    local = mcp._tool_manager.get_tool(tool).fn

    result = await routing.route(tool, arguments, local, call_peer=call_peer)

    assert sent == [tool]
    assert result.content[0].text.startswith("del par")


# -- routes by parameter value ----------------------------------------------


def _search_archivos_server(calls):
    mcp = MCPServer("test")

    async def search_archivos(fuente: str, query: str = "") -> CallToolResult:
        calls.append(fuente)
        return _result("local")

    mcp.tool()(search_archivos)
    return mcp


def _record_peer_calls(monkeypatch):
    sent = []

    async def call_peer(url, tool, arguments):
        sent.append((url, tool, arguments))
        return _result("from render")

    monkeypatch.setattr(routing, "_call_peer", call_peer)
    return sent


def test_every_value_route_names_a_known_origin_and_no_routed_tool():
    for tool, (_, values) in routing.VALUE_ROUTES.items():
        assert tool not in routing.ROUTES
        assert {o for origins in values.values() for o in origins} <= {"oracle", "render"}


async def test_only_the_routed_value_goes_to_the_peer(monkeypatch):
    _route_as(monkeypatch, "oracle")
    local, sent = [], _record_peer_calls(monkeypatch)
    mcp = _search_archivos_server(local)
    assert routing.install_forwarders(mcp) == ["search_archivos"]
    assert routing.remote_values() == ["search_archivos(fuente=epmmop)"]

    epmmop = await mcp.call_tool("search_archivos", {"fuente": "epmmop", "query": "planes"})
    mef = await mcp.call_tool("search_archivos", {"fuente": "mef"})

    assert epmmop.content[0].text == "from render"
    assert mef.content[0].text == "local"
    assert local == ["mef"]
    assert sent == [
        (
            "https://render.example/mcp",
            "search_archivos",
            {"fuente": "epmmop", "query": "planes"},
        )
    ]


def test_the_origin_that_reaches_the_value_installs_nothing(monkeypatch):
    _route_as(monkeypatch, "render")
    assert routing.remote_values() == []
    assert routing.install_forwarders(_search_archivos_server([])) == []


async def test_a_forwarded_value_is_never_sent_on(monkeypatch):
    _route_as(monkeypatch, "oracle")
    local, sent = [], _record_peer_calls(monkeypatch)
    mcp = _search_archivos_server(local)
    routing.install_forwarders(mcp)
    token = routing._forwarded_request.set(True)
    try:
        with pytest.raises(ToolError, match="no se reenvía otra vez"):
            await mcp.call_tool("search_archivos", {"fuente": "epmmop"})
    finally:
        routing._forwarded_request.reset(token)
    assert sent == local == []
