import json
import ssl

import httpx
import pytest

import main
from helpers import http_client, source_health
from helpers.source_health import (
    BLOCKED,
    DOWN,
    OK,
    SLOW,
    TLS,
    UNREACHABLE,
    Result,
    Source,
    classify,
    probe,
)

SOURCE = Source("ejemplo", "https://ejemplo.gob.ec/")


@pytest.fixture(autouse=True)
def _clean_state(monkeypatch):
    monkeypatch.setattr(source_health, "_results", {})
    monkeypatch.setattr(source_health, "_refreshed_at", None)
    monkeypatch.setattr(source_health, "_refresh_task", None)


@pytest.mark.parametrize(
    ("status", "seconds", "state"),
    [
        (200, 0.4, OK),
        (301, 0.1, OK),
        (200, 25.0, SLOW),
        (403, 0.3, BLOCKED),
        (401, 0.3, BLOCKED),
        (451, 0.3, BLOCKED),
        (404, 0.3, DOWN),
        (500, 0.3, DOWN),
        (503, 12.0, DOWN),
    ],
)
def test_a_response_is_classified_by_status_then_by_time(status, seconds, state):
    assert classify(status, None, seconds)[0] == state


def test_a_read_timeout_means_the_host_is_up_but_slow():
    state, detail = classify(None, httpx.ReadTimeout("slow"), 45.0)
    assert state == SLOW
    assert "45 s" in detail


@pytest.mark.parametrize(
    "error",
    [
        httpx.ConnectTimeout("no handshake"),
        httpx.ConnectError("refused"),
        httpx.RemoteProtocolError("reset"),
    ],
)
def test_a_connection_that_never_opens_is_unreachable(error):
    assert classify(None, error, 10.0)[0] == UNREACHABLE


def test_the_error_inside_an_exception_group_is_named():
    group = ExceptionGroup("transport", [httpx.ConnectError("refused")])
    assert classify(None, group, 1.0) == (UNREACHABLE, "ConnectError")


@pytest.mark.parametrize(
    "error",
    [
        ssl.SSLCertVerificationError("bad"),
        httpx.ConnectError("[SSL: CERTIFICATE_VERIFY_FAILED] certificate verify failed"),
        httpx.ConnectError("Hostname mismatch, certificate is not valid"),
    ],
)
def test_a_certificate_failure_is_its_own_state(error):
    assert classify(None, error, 0.2)[0] == TLS


async def test_probe_reads_only_the_status(httpx_mock):
    httpx_mock.add_response(url=SOURCE.url, status_code=200, text="x" * 1000)
    async with httpx.AsyncClient() as client:
        result = await probe(SOURCE, client)
    assert result.state == OK
    assert result.detail == "HTTP 200"


async def test_probe_reports_a_refusal(httpx_mock):
    httpx_mock.add_response(url=SOURCE.url, status_code=403)
    async with httpx.AsyncClient() as client:
        assert (await probe(SOURCE, client)).state == BLOCKED


async def test_probe_reports_a_host_that_does_not_connect(httpx_mock):
    httpx_mock.add_exception(httpx.ConnectError("refused"), url=SOURCE.url)
    async with httpx.AsyncClient() as client:
        result = await probe(SOURCE, client)
    assert (result.state, result.detail) == (UNREACHABLE, "ConnectError")


async def test_probe_reports_a_host_that_stalls(httpx_mock):
    httpx_mock.add_exception(httpx.ReadTimeout("stalled"), url=SOURCE.url)
    async with httpx.AsyncClient() as client:
        assert (await probe(SOURCE, client)).state == SLOW


def test_every_source_has_a_unique_name_and_an_https_url():
    names = [s.name for s in source_health.SOURCES]
    assert len(names) == len(set(names))
    assert all(s.url.startswith("https://") for s in source_health.SOURCES)


async def test_check_all_returns_one_result_per_source(monkeypatch):
    async def fake_probe(source, client=None):
        return Result(OK, "HTTP 200", 0.1, "2026-12-14T00:00:00+00:00")

    monkeypatch.setattr(source_health, "probe", fake_probe)
    results = await source_health.check_all((SOURCE, Source("otra", "https://otra.gob.ec/")))
    assert set(results) == {"ejemplo", "otra"}


async def test_probes_do_nothing_when_turned_off():
    source_health.refresh_if_stale()
    assert source_health._refresh_task is None
    assert source_health.snapshot() == {}


async def test_refresh_runs_in_the_background_and_is_not_repeated_while_fresh(monkeypatch):
    monkeypatch.setenv(source_health.PROBES_ENV, "1")
    calls = []

    async def fake_check_all(sources=source_health.SOURCES):
        calls.append(1)
        return {"ejemplo": Result(SLOW, "HTTP 200 en 25 s", 25.0, "2026-12-14T00:00:00+00:00")}

    monkeypatch.setattr(source_health, "check_all", fake_check_all)
    assert source_health.snapshot() == {}

    source_health.refresh_if_stale()
    await source_health._refresh_task
    assert source_health.snapshot()["ejemplo"]["state"] == SLOW

    source_health.refresh_if_stale()
    assert len(calls) == 1


async def test_health_reports_the_state_of_each_source(monkeypatch):
    monkeypatch.setattr(
        source_health,
        "_results",
        {"sercop_api": Result(SLOW, "sin respuesta en 45 s", 45.3, "2026-12-14T00:00:00+00:00")},
    )
    sent: list[dict] = []

    async def inner(scope, receive, send):
        raise AssertionError("/health must be answered before the inner app")

    async def receive():
        return {"type": "http.request"}

    async def send(message):
        sent.append(message)

    await main.with_health_endpoint(inner)(
        {"type": "http", "path": "/health", "headers": []}, receive, send
    )

    sources = json.loads(sent[1]["body"])["sources"]
    assert sources["sercop_api"]["state"] == SLOW
    assert sources["sercop_api"]["detail"] == "sin respuesta en 45 s"


async def test_sercop_waits_long_enough_for_a_slow_portal(monkeypatch):
    from helpers.sources import sercop_client
    from helpers.timeout_retry import SLOW_HOST_TIMEOUT

    seen = {}

    def fake_new_client(url, **kwargs):
        seen.update(kwargs)
        raise RuntimeError("stop after building the client")

    monkeypatch.setattr(sercop_client, "new_client", fake_new_client)
    with pytest.raises(RuntimeError):
        await sercop_client._get_json("https://datosabiertos.compraspublicas.gob.ec/x")
    assert seen["timeout"] is SLOW_HOST_TIMEOUT


async def test_the_retry_client_keeps_the_probe_timeout(monkeypatch):
    # The TLS retry opened a client with httpx's 5 s default.
    timeouts = []

    def handler(request):
        timeouts.append(request.extensions["timeout"])
        if len(timeouts) == 1:
            raise httpx.ConnectError("certificate verify failed")
        return httpx.Response(200)

    def client(url, **kwargs):
        return httpx.AsyncClient(transport=httpx.MockTransport(handler), **kwargs)

    monkeypatch.setattr(source_health, "verified_client", client)
    monkeypatch.setattr(http_client, "os_trust_client", client)
    monkeypatch.setattr(http_client, "should_retry_with_os_trust", lambda exc, url: True)

    assert (await probe(SOURCE)).state == source_health.OK
    assert [t["read"] for t in timeouts] == [45.0, 45.0]
