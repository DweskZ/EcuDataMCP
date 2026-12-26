import asyncio

from starlette.testclient import TestClient

import main
from helpers import http_security
from helpers.http_security import with_http_security


async def _call(app, path="/mcp", headers=(), client=None, method="POST"):
    messages = []

    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message):
        messages.append(message)

    scope = {
        "type": "http",
        "method": method,
        "path": path,
        "headers": list(headers),
        "client": client,
    }
    await app(scope, receive, send)
    return messages


async def _ok_app(scope, receive, send):
    await send({"type": "http.response.start", "status": 204, "headers": []})
    await send({"type": "http.response.body", "body": b""})


async def test_mcp_requires_bearer_token_when_configured():
    app = with_http_security(_ok_app, auth_token="secret")

    messages = await _call(app)

    assert messages[0]["status"] == 401
    assert (b"www-authenticate", b"Bearer") in messages[0]["headers"]

    messages = await _call(app, headers=[(b"authorization", b"Bearer secret")])
    assert messages[0]["status"] == 204


async def test_a_path_that_is_not_mcp_never_reaches_the_app():
    async def must_not_run(scope, receive, send):
        raise AssertionError(f"reached the app: {scope['path']!r}")

    app = with_http_security(must_not_run, auth_token="secret")

    for path in ("/unknown", "/mcp\n", "/mcp/\n", "/mcp//", "//mcp", "/MCP", "/mcp\r"):
        assert (await _call(app, path=path))[0]["status"] == 404


def test_the_real_server_guards_every_path_the_router_takes_as_mcp(monkeypatch):
    # /mcp%0A decodes to "/mcp\n", which Starlette's route regex accepts.
    monkeypatch.setenv("MCP_AUTH_TOKEN", "token-de-prueba")
    request = {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}}
    headers = {"accept": "application/json, text/event-stream"}
    # Without the lifespan a request that gets past the guard fails loudly.
    client = TestClient(main.build_asgi_app("127.0.0.1"), base_url="http://127.0.0.1:8000")
    with client:
        statuses = {
            path: client.post(
                path, json=request, headers=headers, follow_redirects=False
            ).status_code
            for path in ("/mcp", "/mcp/", "/mcp%0A", "/mcp/%0A", "/mcp%0D", "/mcp%20", "/mcp%00")
        }
        allowed = client.post(
            "/mcp", json=request, headers={**headers, "authorization": "Bearer token-de-prueba"}
        )
        health = client.get("/health")

    assert statuses.pop("/mcp") == statuses.pop("/mcp/") == 401
    assert set(statuses.values()) == {404}
    assert allowed.status_code == 200 and "search_ecuador" in allowed.text
    assert health.status_code == 200


async def test_mcp_rejects_work_when_concurrency_limit_is_reached():
    started = asyncio.Event()
    release = asyncio.Event()

    async def blocking_app(scope, receive, send):
        started.set()
        await release.wait()
        await _ok_app(scope, receive, send)

    app = with_http_security(blocking_app, max_concurrent_requests=1)
    first = asyncio.create_task(_call(app))
    await started.wait()

    second = await _call(app)
    assert second[0]["status"] == 503

    release.set()
    assert (await first)[0]["status"] == 204


async def test_mcp_applies_per_client_rate_limit():
    app = with_http_security(_ok_app, rate_limit_requests=1, rate_limit_window_seconds=60)

    first = await _call(app)
    second = await _call(app)

    assert first[0]["status"] == 204
    assert second[0]["status"] == 429
    assert (b"retry-after", b"60") in second[0]["headers"]


async def test_mcp_non_ascii_bearer_token_returns_401():
    app = with_http_security(_ok_app, auth_token="secret")

    messages = await _call(app, headers=[(b"authorization", "Bearer sécret".encode())])

    assert messages[0]["status"] == 401


async def test_rate_limiter_evicts_expired_clients(monkeypatch):
    monkeypatch.setattr(http_security, "_RATE_PRUNE_THRESHOLD", 2)
    clock = [100.0]
    monkeypatch.setattr(http_security.time, "monotonic", lambda: clock[0])
    app = with_http_security(_ok_app, rate_limit_requests=5, rate_limit_window_seconds=10)
    seen = {}

    async def call_as(ip):
        scope = {"type": "http", "path": "/mcp", "headers": [], "client": (ip, 1)}

        async def send(message):
            seen["status"] = message.get("status", seen.get("status"))

        await app(scope, None, send)

    for ip in ("1.1.1.1", "2.2.2.2", "3.3.3.3"):
        await call_as(ip)
    clock[0] += 60
    await call_as("4.4.4.4")

    hits = app.__closure__ and [
        c.cell_contents
        for c in app.__closure__
        if isinstance(c.cell_contents, dict) and "4.4.4.4" in c.cell_contents
    ]
    assert hits and list(hits[0]) == ["4.4.4.4"]


async def test_get_streams_do_not_take_the_slots():
    async def never_ends(scope, receive, send):
        await asyncio.Event().wait()

    app = with_http_security(never_ends, max_concurrent_requests=1)
    for _ in range(3):
        messages = await asyncio.wait_for(_call(app, method="GET"), timeout=1)
        assert messages[0]["status"] == 405
        assert (b"allow", b"POST") in messages[0]["headers"]
