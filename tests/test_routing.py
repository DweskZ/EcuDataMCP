import pytest
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp_types import CallToolResult, TextContent

from helpers import routing
from helpers.geo_proxy import GEOBLOCKED_TOOLS, hidden_tools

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
    routing._down_until.clear()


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


def test_nothing_is_routed_without_configuration():
    assert not routing.is_active()
    assert routing.remote_routes() == {}


def test_peers_are_parsed_from_name_url_pairs(monkeypatch):
    monkeypatch.setenv(routing.PEERS_ENV, " Oracle = https://a.example/mcp?x=1 , broken, =nope")
    assert routing.get_peers() == {"oracle": "https://a.example/mcp?x=1"}


def test_origin_without_peers_is_not_active(monkeypatch):
    monkeypatch.setenv(routing.ORIGIN_ENV, "oracle")
    assert not routing.is_active()


def test_oracle_forwards_what_only_render_reaches(monkeypatch):
    _route_as(monkeypatch, "oracle")
    remote = routing.remote_routes()
    assert remote["get_sri_ruc_info"] == ("render",)
    assert "search_contratos" not in remote
    assert remote["get_cenace_tablero"] == ("render",)
    assert "search_companias" not in remote
    assert "search_auditores" not in remote


def test_render_forwards_supercias_registry_and_anda_to_oracle(monkeypatch):
    _route_as(monkeypatch, "render")
    remote = routing.remote_routes()
    assert remote["search_companias"] == ("oracle",)
    assert remote["search_anda"] == ("oracle",)
    # main() skips the 356 MB financials download on a copy that forwards this.
    assert remote["get_financials"] == ("oracle",)
    assert "get_sri_ruc_info" not in remote
    # Both copies serve the auditors list, so neither forwards it.
    assert "search_auditores" not in remote


def test_a_route_lists_only_peers_that_are_configured(monkeypatch):
    _route_as(monkeypatch, "local", peers="render=https://render.example/mcp")
    remote = routing.remote_routes()
    assert remote["get_sri_ruc_info"] == ("render",)
    assert "search_companias" not in remote
    assert remote["search_auditores"] == ("render",)


def test_every_route_names_a_known_origin():
    assert {o for origins in routing.ROUTES.values() for o in origins} <= {"oracle", "render"}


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


async def test_forward_returns_the_first_peers_answer_and_names_it(monkeypatch):
    _route_as(monkeypatch, "oracle")
    calls = []

    async def call_peer(url, tool, arguments):
        calls.append((url, tool, arguments))
        return _result(metadatos={"contrato": "v1"})

    result = await routing.forward("get_sri_ruc_info", {"ruc": "1"}, call_peer=call_peer)
    assert calls == [("https://render.example/mcp", "get_sri_ruc_info", {"ruc": "1"})]
    assert result.structured_content["metadatos"] == {"contrato": "v1", "origen": "render"}


async def test_forward_leaves_a_result_without_metadata_alone(monkeypatch):
    _route_as(monkeypatch, "oracle")

    async def call_peer(url, tool, arguments):
        return _result()

    result = await routing.forward("get_sri_ruc_info", {}, call_peer=call_peer)
    assert result.structured_content is None


async def test_forward_moves_to_the_next_peer_when_one_does_not_answer(monkeypatch):
    # Neither origin is "local", so a route with two origins forwards to both.
    _route_as(monkeypatch, "local")
    seen = []

    async def call_peer(url, tool, arguments):
        seen.append(url)
        if "oracle" in url:
            raise ConnectionError("down")
        return _result(metadatos={})

    result = await routing.forward("search_auditores", {}, call_peer=call_peer)
    assert seen == ["https://oracle.example/mcp", "https://render.example/mcp"]
    assert result.structured_content["metadatos"]["origen"] == "render"


async def test_a_peer_that_failed_is_skipped_during_the_cooldown(monkeypatch):
    _route_as(monkeypatch, "local")
    seen = []

    async def call_peer(url, tool, arguments):
        seen.append(url)
        if "oracle" in url:
            raise ConnectionError("down")
        return _result(metadatos={})

    await routing.forward("search_auditores", {}, call_peer=call_peer)
    seen.clear()
    await routing.forward("search_auditores", {}, call_peer=call_peer)
    assert seen == ["https://render.example/mcp"]


async def test_a_result_marked_as_error_is_returned_without_trying_another_peer(monkeypatch):
    _route_as(monkeypatch, "local")
    seen = []

    async def call_peer(url, tool, arguments):
        seen.append(url)
        return _result("no se encontró el RUC", error=True)

    result = await routing.forward("search_auditores", {}, call_peer=call_peer)
    assert result.is_error
    assert len(seen) == 1


async def test_forward_reports_every_peer_that_failed(monkeypatch):
    _route_as(monkeypatch, "local")

    async def call_peer(url, tool, arguments):
        raise ExceptionGroup("transport", [TimeoutError("slow")])

    with pytest.raises(ToolError) as caught:
        await routing.forward("search_auditores", {}, call_peer=call_peer)
    message = str(caught.value)
    assert "oracle (TimeoutError)" in message
    assert "render (TimeoutError)" in message


async def test_when_every_peer_is_cooling_down_they_are_tried_anyway(monkeypatch):
    _route_as(monkeypatch, "oracle")
    routing._down_until["render"] = 1e12
    seen = []

    async def call_peer(url, tool, arguments):
        seen.append(url)
        return _result(metadatos={})

    await routing.forward("get_sri_ruc_info", {}, call_peer=call_peer)
    assert seen == ["https://render.example/mcp"]


async def test_a_forwarded_request_is_never_forwarded_again(monkeypatch):
    _route_as(monkeypatch, "oracle")
    called = False

    async def call_peer(url, tool, arguments):
        nonlocal called
        called = True
        return _result()

    token = routing._forwarded_request.set(True)
    try:
        with pytest.raises(ToolError, match="no se reenvía otra vez"):
            await routing.forward("get_sri_ruc_info", {}, call_peer=call_peer)
    finally:
        routing._forwarded_request.reset(token)
    assert not called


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


async def test_install_forwarders_keeps_the_tool_schema_and_swaps_the_body(monkeypatch):
    _route_as(monkeypatch, "oracle")
    mcp = MCPServer("test")

    @mcp.tool()
    async def get_sri_ruc_info(ruc: str, format: str = "text") -> CallToolResult:
        """Look up a RUC."""
        return _result("local")

    @mcp.tool()
    async def search_auditores(query: str = "") -> CallToolResult:
        """Stays local on this origin."""
        return _result("local")

    forwarded = []

    async def fake_forward(tool, arguments, **kwargs):
        forwarded.append((tool, arguments))
        return _result("from peer")

    monkeypatch.setattr(routing, "forward", fake_forward)
    assert routing.install_forwarders(mcp) == ["get_sri_ruc_info"]

    listed = {tool.name: tool for tool in await mcp.list_tools()}
    assert set(listed) == {"get_sri_ruc_info", "search_auditores"}
    assert set(listed["get_sri_ruc_info"].input_schema["properties"]) == {"ruc", "format"}

    result = await mcp.call_tool("get_sri_ruc_info", {"ruc": "1790016919001"})
    assert forwarded == [("get_sri_ruc_info", {"ruc": "1790016919001", "format": "text"})]
    assert result.content[0].text == "from peer"

    local = await mcp.call_tool("search_auditores", {"query": "x"})
    assert local.content[0].text == "local"


def test_install_forwarders_skips_a_tool_that_is_not_registered(monkeypatch):
    _route_as(monkeypatch, "oracle")
    assert routing.install_forwarders(MCPServer("empty")) == []
