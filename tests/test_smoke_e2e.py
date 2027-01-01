"""Unit tests for scripts/smoke_e2e.py, the live end-to-end smoke run.

The run calls every tool on a hosted server; these tests drive it against
fake MCP answers. They cover the chain steps, the in-call retry on a network
blip, the second pass for checks that only timed out, the tools a host hides
on purpose, and the hand-picked arguments of individual chains.
"""

from __future__ import annotations

import json

import httpx
import pytest

from scripts import smoke_e2e as smoke
from scripts.smoke_e2e import DegradedChain, chain_step

CENTROSUR_TIMEOUT = (
    "Error al consultar el archivo de cortes de centrosur: ConnectTimeout "
    "(la fuente no respondió a tiempo; reintenta en unos minutos)"
)
EEASA_TIMEOUT = (
    "Error al procesar el horario de cortes de eeasa: ConnectTimeout "
    "(la fuente no respondió a tiempo; reintenta en unos minutos)"
)
IESS_TIMEOUT = (
    "Error al consultar el certificado de cumplimiento patronal del IESS: "
    "ConnectTimeout (la fuente no respondió a tiempo; reintenta en unos minutos)"
)


@pytest.fixture
def sleeps(monkeypatch):
    """Record the pauses instead of waiting them out."""
    pauses: list[float] = []

    async def fake_sleep(seconds):
        pauses.append(seconds)

    monkeypatch.setattr(smoke.asyncio, "sleep", fake_sleep)
    return pauses


def _answers(monkeypatch, *responses: tuple[str, bool]) -> list[int]:
    """Serve `responses` in order from every tools/call; return the call counter."""
    calls: list[int] = []

    async def fake_post(client, payload):
        text, is_error = responses[min(len(calls), len(responses) - 1)]
        calls.append(1)
        return {"result": {"content": [{"type": "text", "text": text}], "isError": is_error}}

    monkeypatch.setattr(smoke, "mcp_post", fake_post)
    return calls


# -- chain steps ------------------------------------------------------
# The dynamic list -> get chains used to hand-roll their own error check,
# so the recurring datosabiertos.gob.ec 403 failed the workflow even though
# the flat checks classified the identical response as degraded.


def test_chain_step_degrades_on_known_source_block():
    text = (
        '{"error": "El portal de Datos Abiertos (datosabiertos.gob.ec) rechazó la conexión (403)."}'
    )

    with pytest.raises(DegradedChain) as excinfo:
        chain_step(text)

    assert excinfo.value.source == "datos_abiertos_ckan"


def test_chain_step_still_fails_on_an_unknown_error():
    with pytest.raises(AssertionError):
        chain_step("Error: unexpected source response")


def test_chain_step_returns_a_healthy_response_unchanged():
    text = '{"results": [{"id": "abc"}]}'

    assert chain_step(text, ['"results"']) == text


def test_chain_step_degrades_on_plain_text_tool_error_via_is_error_flag():
    # Regression: chain_ckan_preview crashed with a JSONDecodeError instead
    # of degrading, because the ToolError text here doesn't start with
    # "Error:" and isn't itself JSON -- only the isError flag reveals it's a
    # failure at all.
    text = (
        "Error al buscar datasets: El portal de Datos Abiertos "
        "(datosabiertos.gob.ec) rechazó la conexión (403)."
    )

    with pytest.raises(DegradedChain) as excinfo:
        chain_step(text, is_error=True)

    assert excinfo.value.source == "datos_abiertos_ckan"


# -- in-call retry ----------------------------------------------------
# The scheduled run failed on a different source almost daily (a
# ConnectTimeout from CentroSur, a ReadTimeout from CEPALSTAT, a 503 from
# ARCONEL), each time on one call that answered normally on the next run.


async def test_a_blip_is_retried_and_the_second_answer_is_returned(monkeypatch, sleeps):
    calls = _answers(monkeypatch, (CENTROSUR_TIMEOUT, True), ("cortes: 12 resultados", False))

    assert await smoke.call_tool(None, "search_cortes", {}) == ("cortes: 12 resultados", False)
    assert len(calls) == 2
    assert sleeps == [5]


async def test_a_source_that_stays_down_fails_after_two_retries(monkeypatch, sleeps, capsys):
    calls = _answers(monkeypatch, (CENTROSUR_TIMEOUT, True))

    assert await smoke.call_tool(None, "search_cortes", {}) == (CENTROSUR_TIMEOUT, True)
    assert len(calls) == 3
    assert sleeps == [5, 15]
    assert capsys.readouterr().out.count("RETRY    search_cortes") == 2


async def test_an_error_that_is_not_a_network_blip_is_not_retried(monkeypatch, sleeps):
    calls = _answers(monkeypatch, ("Error: no hay datos para ese RUC", True))

    await smoke.call_tool(None, "get_sri_ruc_info", {})

    assert len(calls) == 1 and sleeps == []


async def test_a_successful_answer_that_mentions_a_timeout_is_not_retried(monkeypatch, sleeps):
    calls = _answers(monkeypatch, ("Un ReadTimeout se explica en la sección 3", False))

    await smoke.call_tool(None, "search_normativa", {})

    assert len(calls) == 1 and sleeps == []


async def test_a_known_degraded_source_is_left_to_check_tool(monkeypatch, sleeps):
    # cenace's certificate failure surfaces as a ConnectError, but the source is
    # already named in smoke_status and check_tool retries it itself.
    text = "Error al consultar CENACE: ConnectError: certificate_verify_failed (cenace.gob.ec)"
    calls = _answers(monkeypatch, (text, True))

    await smoke.call_tool(None, "get_cenace_tablero", {})

    assert len(calls) == 1 and sleeps == []


# -- second pass ------------------------------------------------------
# On 2026-11-25 get_cortes_horarios for EEASA hit a ConnectTimeout three
# times within 20 s on the runner and failed the whole scheduled run, while
# the same call answered from both hosted servers that day. The in-call
# retries only span 20 s; the second pass comes minutes later.

# A first try plus its two in-call retries all time out, then the second pass runs.
THREE_TIMEOUTS = ((EEASA_TIMEOUT, True),) * 3


async def test_a_check_that_keeps_timing_out_is_held_back_not_failed(monkeypatch, sleeps, capsys):
    calls = _answers(monkeypatch, (EEASA_TIMEOUT, True))
    tally = smoke.Tally()

    await smoke.run_check(None, tally, "get_cortes_horarios", {}, [])

    assert len(calls) == 3
    assert tally.failed == 0
    assert len(tally.timed_out) == 1
    assert "DEFER    get_cortes_horarios" in capsys.readouterr().out


async def test_a_held_back_check_that_answers_the_second_time_is_degraded(
    monkeypatch, sleeps, capsys
):
    _answers(monkeypatch, *THREE_TIMEOUTS, ("5 avisos", False))
    tally = smoke.Tally()
    await smoke.run_check(None, tally, "get_cortes_horarios", {}, [])

    await tally.timed_out[0]()

    assert tally.failed == 0
    assert tally.degraded == {"timeout:get_cortes_horarios"}
    assert "RECOVERED get_cortes_horarios" in capsys.readouterr().out


async def test_a_held_back_check_that_times_out_again_fails(monkeypatch, sleeps, capsys):
    _answers(monkeypatch, (EEASA_TIMEOUT, True))
    tally = smoke.Tally()
    await smoke.run_check(None, tally, "get_cortes_horarios", {}, [])

    await tally.timed_out[0]()

    assert tally.failed == 1
    assert tally.degraded == set()
    assert "FAIL get_cortes_horarios" in capsys.readouterr().out


async def test_a_check_missing_what_an_unread_page_holds_gets_the_second_pass(
    monkeypatch, sleeps, capsys
):
    # EEQ, 2026-12-30: one of its two pages timed out and the answer, not an
    # error, had no files.
    page = "https://www.eeq.com.ec/es/transparencia-2023"
    partial = {"archivos": [], "paginas_fallidas": [page]}
    whole = {"archivos": [{"titulo": "EEQ junio 2023: Presupuesto"}]}
    answers = [partial, partial, whole]

    async def fake_post(client, payload):
        data = answers.pop(0)
        content = [{"type": "text", "text": json.dumps(data)}]
        return {"result": {"content": content, "structuredContent": data}}

    monkeypatch.setattr(smoke, "mcp_post", fake_post)
    check = ("search_archivos", {"fuente": "eeq"}, ["EEQ junio 2023: Presupuesto"], "archivos")

    still_down = smoke.Tally()
    await smoke.run_check(None, still_down, *check)
    assert (still_down.failed, len(still_down.timed_out)) == (0, 1)
    await still_down.timed_out[0]()
    assert still_down.failed == 1
    assert f"pages not read: {page}" in capsys.readouterr().out

    recovered = smoke.Tally()
    await smoke.run_check(None, recovered, *check, second_pass=True)
    assert recovered.failed == 0
    assert recovered.degraded == {"timeout:search_archivos"}


async def test_a_failure_that_is_not_a_timeout_fails_at_once(monkeypatch, sleeps):
    _answers(monkeypatch, ("Error: no hay datos para ese RUC", True))
    tally = smoke.Tally()

    await smoke.run_check(None, tally, "get_sri_ruc_info", {}, [])

    assert tally.failed == 1
    assert tally.timed_out == []


async def test_a_timeout_from_a_source_already_known_as_degraded_is_not_held_back(
    monkeypatch, sleeps
):
    _answers(monkeypatch, (IESS_TIMEOUT, True))
    tally = smoke.Tally()

    await smoke.run_check(None, tally, "get_certificado_cumplimiento_patronal", {}, [])

    assert tally.failed == 0
    assert tally.degraded == {"iess_certificado_timeout"}
    assert tally.timed_out == []


async def test_a_chain_that_times_out_is_held_back_and_recovers(monkeypatch, sleeps, capsys):
    _answers(monkeypatch, *THREE_TIMEOUTS, ("lista", False))

    async def chain(client):
        await smoke.call_chain_step(client, "list_catalogo", {})

    tally = smoke.Tally()
    await smoke.run_chain(None, tally, "cepalstat: search -> indicador", chain)
    assert tally.failed == 0 and len(tally.timed_out) == 1

    await tally.timed_out[0]()

    out = capsys.readouterr().out
    assert tally.failed == 0
    assert tally.degraded == {"timeout:cepalstat: search -> indicador"}
    assert "OK   cepalstat: search -> indicador" in out


async def test_a_chain_that_fails_for_another_reason_fails_at_once(monkeypatch, sleeps):
    async def chain(client):
        raise AssertionError("search_informes_igepn returned no reports")

    tally = smoke.Tally()
    await smoke.run_chain(None, tally, "igepn: search -> informe", chain)

    assert tally.failed == 1 and tally.timed_out == []


def _timing_out_server(timeouts: int):
    """Answer every tool with "ok", except get_cortes_horarios, which times out `timeouts` times."""
    seen: list[int] = []

    def reply(text: str, is_error: bool) -> httpx.Response:
        result = {"content": [{"type": "text", "text": text}], "isError": is_error}
        if not is_error:
            result["structuredContent"] = {"filas": []}  # EEASA has no cuts today
        return httpx.Response(200, json={"jsonrpc": "2.0", "id": 1, "result": result})

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/health":
            return httpx.Response(200, json={"status": "ok", "hidden_tools": []})
        body = json.loads(request.content or b"{}")
        method = body.get("method")
        if method == "initialize":
            return httpx.Response(
                200,
                json={"jsonrpc": "2.0", "id": 0, "result": {}},
                headers={"mcp-session-id": "test-session"},
            )
        if method == "tools/call":
            if body["params"]["name"] == "get_cortes_horarios":
                seen.append(1)
                if len(seen) <= timeouts:
                    return reply(EEASA_TIMEOUT, True)
            return reply("ok", False)
        return httpx.Response(202)

    return handler


def _serve(monkeypatch, timeouts: int) -> None:
    real_client = httpx.AsyncClient
    monkeypatch.setattr(
        smoke.httpx,
        "AsyncClient",
        lambda *a, **k: real_client(transport=httpx.MockTransport(_timing_out_server(timeouts))),
    )


async def test_main_runs_a_second_pass_and_reports_a_recovered_check(monkeypatch, sleeps, capsys):
    _serve(monkeypatch, timeouts=3)

    await smoke.main()
    out = capsys.readouterr().out

    assert "DEFER    get_cortes_horarios" in out
    assert "== second pass: 1 check(s) that timed out ==" in out
    assert "RECOVERED get_cortes_horarios" in out
    assert "FAIL get_cortes_horarios" not in out
    assert smoke.SECOND_PASS_PAUSE in sleeps


async def test_main_fails_a_check_that_times_out_in_both_passes(monkeypatch, sleeps, capsys):
    _serve(monkeypatch, timeouts=99)

    await smoke.main()
    out = capsys.readouterr().out

    assert "DEFER    get_cortes_horarios" in out
    assert "FAIL get_cortes_horarios" in out
    assert "RECOVERED" not in out


async def test_main_has_no_second_pass_when_nothing_timed_out(monkeypatch, sleeps, capsys):
    _serve(monkeypatch, timeouts=0)

    await smoke.main()

    assert "second pass" not in capsys.readouterr().out
    assert smoke.SECOND_PASS_PAUSE not in sleeps


# -- tools a host hides -----------------------------------------------
# Run against the Oracle VM, which hides the tools its network cannot reach,
# the script reported "Unknown tool" for each as a hard failure. /health now
# lists the hidden tools and the script skips their checks; on a host that
# hides nothing a missing tool is still a failure.


@pytest.fixture
def _clean_env(monkeypatch):
    for name in ("ECUADOR_MCP_HIDE_TOOLS", "ECUADOR_MCP_HIDE_GEOBLOCKED", "ECUADOR_MCP_GEO_PROXY"):
        monkeypatch.delenv(name, raising=False)


@pytest.mark.usefixtures("_clean_env")
async def test_a_hidden_tool_is_never_called(monkeypatch):
    monkeypatch.setattr(smoke, "HIDDEN_TOOLS", {"search_contratos"})

    with pytest.raises(smoke.HiddenTool) as exc_info:
        await smoke.call_tool(None, "search_contratos", {})  # no client: it must not be used

    assert exc_info.value.name == "search_contratos"


@pytest.mark.usefixtures("_clean_env")
async def test_a_tool_that_is_not_hidden_is_still_called(monkeypatch):
    monkeypatch.setattr(smoke, "HIDDEN_TOOLS", {"search_contratos"})

    async def fake_post(client, payload):
        return {"result": {"content": [{"type": "text", "text": "hola"}], "isError": False}}

    monkeypatch.setattr(smoke, "mcp_post", fake_post)

    assert await smoke.call_tool(None, "search_sismos", {}) == ("hola", False)


def _hiding_server(hidden: list[str]):
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/health":
            return httpx.Response(200, json={"status": "ok", "hidden_tools": hidden})
        body = json.loads(request.content or b"{}")
        method = body.get("method")
        if method == "initialize":
            return httpx.Response(
                200,
                json={"jsonrpc": "2.0", "id": 0, "result": {}},
                headers={"mcp-session-id": "test-session"},
            )
        if method == "tools/call":
            return httpx.Response(
                200,
                json={
                    "jsonrpc": "2.0",
                    "id": 1,
                    "result": {
                        "content": [{"type": "text", "text": "ok"}],
                        "isError": False,
                    },
                },
            )
        return httpx.Response(202)

    return handler


@pytest.mark.usefixtures("_clean_env")
async def test_main_skips_hidden_tools_in_checks_and_chains(monkeypatch, capsys):
    real_client = httpx.AsyncClient
    monkeypatch.setattr(
        smoke.httpx,
        "AsyncClient",
        lambda *a, **k: real_client(
            transport=httpx.MockTransport(_hiding_server(["search_contratos"]))
        ),
    )

    await smoke.main()
    out = capsys.readouterr().out

    assert "this host hides 1 tool(s): search_contratos" in out
    assert "SKIPPED  search_contratos: tool hidden on this host" in out
    assert "SKIPPED  sercop: search -> contrato: search_contratos is hidden on this host" in out
    assert "hidden on this host (skipped): search_contratos" in out
    assert "FAIL search_contratos" not in out


@pytest.mark.usefixtures("_clean_env")
async def test_main_still_calls_every_tool_when_the_host_hides_nothing(monkeypatch, capsys):
    real_client = httpx.AsyncClient
    monkeypatch.setattr(
        smoke.httpx,
        "AsyncClient",
        lambda *a, **k: real_client(transport=httpx.MockTransport(_hiding_server([]))),
    )

    await smoke.main()
    out = capsys.readouterr().out

    assert "hidden on this host" not in out
    assert "search_contratos" in out  # called, so it is reported as an OK or a FAIL, never skipped


# -- a check needs data, not just an answer ----------------------------
# "results" is a key of every search answer and a no-results message repeats
# the query, so a source whose parser returned nothing used to pass.


def _reply(data: dict, text: str | None = None) -> smoke.ToolReply:
    return smoke.ToolReply(text or json.dumps(data, ensure_ascii=False), False, data)


def test_a_broad_query_with_no_rows_fails():
    empty = _reply({"query": "agua", "total": 0, "results": []})

    assert smoke.assess_reply(empty, [], "results").status == "failed"
    assert smoke.assess_reply(_reply({"results": [{"ocid": "x"}]}), [], "results").status == "ok"


def test_a_renamed_or_missing_list_fails():
    assert smoke.assess_reply(_reply({"filas": [1]}), [], "results").status == "failed"
    assert smoke.assess_reply(_reply({"filas": [1]}), [], smoke.MayBeEmpty("x")).status == "failed"


def test_a_list_that_may_be_empty_passes_empty():
    assert smoke.assess_reply(_reply({"sigmets": []}), [], smoke.MayBeEmpty("sigmets")).status == (
        "ok"
    )


def test_rows_are_found_in_nested_and_alternative_lists():
    nested = _reply({"tiempo_real": {"estaciones": [{"id": 1}]}})
    assert smoke.assess_reply(nested, [], "tiempo_real.estaciones").status == "ok"
    either = _reply({"datasets": {"error": "x"}, "tramites": [{"id": 1}]}, text="salud")
    assert smoke.assess_reply(either, [], ("datasets", "tramites")).status == "ok"


def test_inamhi_stations_without_a_current_reading_are_enough():
    rows = next(rows for name, _, _, rows in smoke.CHECKS if name == "get_tiempo_inamhi")
    stale = {"tiempo_real": {"estaciones": [], "estaciones_sin_dato": [{"codigo": "M0024"}]}}
    empty = {"tiempo_real": {"estaciones": [], "estaciones_sin_dato": []}}

    assert smoke.assess_reply(_reply(stale), [], rows).status == "ok"
    assert smoke.assess_reply(_reply(empty), [], rows).status == "failed"


def test_no_rows_because_of_a_known_outage_stays_degraded():
    blocked = _reply(
        {"results": []}, "El portal datosabiertos.gob.ec rechazó la conexión (403). Sin resultados."
    )

    assessment = smoke.assess_reply(blocked, [], "results")

    assert (assessment.status, assessment.source) == ("degraded", "datos_abiertos_ckan")


def test_every_required_text_must_be_present():
    reply = _reply({}, "PRODUCCIÓN TOTAL: 102829")

    assert smoke.assess_reply(reply, ["PRODUCCIÓN TOTAL"]).status == "ok"
    assert smoke.assess_reply(reply, ["PRODUCCIÓN TOTAL", "HIDRÁULICA"]).status == "failed"


def test_every_check_asks_for_evidence_the_call_does_not_supply():
    for name, args, required, rows in smoke.CHECKS:
        assert required or rows, f"{name} {args} would pass on any answer"
        sent = json.dumps(args, ensure_ascii=False).casefold()
        echoed = [token for token in required if token.casefold() in sent]
        assert not echoed, f"{name} {args}: {echoed} is the caller's own input"


async def test_a_chain_step_with_no_rows_fails(monkeypatch):
    async def fake_post(client, payload):
        text = '{"series": []}'
        return {
            "result": {
                "content": [{"type": "text", "text": text}],
                "structuredContent": {"series": []},
            }
        }

    monkeypatch.setattr(smoke, "mcp_post", fake_post)

    with pytest.raises(AssertionError, match="has no rows"):
        await smoke.call_chain_step(None, "get_indicador_bce", {}, rows="series")


@pytest.mark.usefixtures("_clean_env")
async def test_main_goes_red_when_every_source_answers_without_data(monkeypatch, capsys):
    real_client = httpx.AsyncClient
    monkeypatch.setattr(
        smoke.httpx,
        "AsyncClient",
        lambda *a, **k: real_client(transport=httpx.MockTransport(_hiding_server([]))),
    )

    assert await smoke.main() == 1
    flat = capsys.readouterr().out.split("== chains ==")[0]
    assert flat.count("  FAIL ") == len(smoke.CHECKS)


# -- chain arguments --------------------------------------------------


async def test_chain_arconel_prefers_known_sample_over_catalog_first(monkeypatch):
    from scripts import smoke_e2e as smoke

    calls = []

    async def fake_call_chain_step(client, name, args, required=None, rows=None):
        calls.append((name, args))
        if name == "list_catalogo":
            return '{"tipos": [{"tipo": "Medidores Catastro"}, {"tipo": "Balance Energía"}]}'
        return '{"filas": []}'

    monkeypatch.setattr(smoke, "call_chain_step", fake_call_chain_step)
    await smoke.chain_arconel(object())

    assert calls[-1][0] == "get_arconel_reporte"
    assert calls[-1][1]["tipo"] == "Balance Energía"
    assert calls[-1][1]["anio"] == 2023
