import json

from helpers.format_out import cap_rows, normalize_format, render_output, render_structured
from helpers.response_contract import stale_responses


def test_normalize_format():
    assert normalize_format("JSON") == "json"
    assert normalize_format("text") == "text"
    assert normalize_format(None) == "text"


def test_render_json_and_text():
    data = {"ok": True, "n": 1}
    assert json.loads(render_output(data, "json"))["ok"] is True
    assert render_output(data, "text", text_builder=lambda d: f"n={d['n']}") == "n=1"


def test_cap_rows_leaves_small_payload_untouched():
    payload = {"results": [{"id": i} for i in range(3)]}
    assert cap_rows(payload, "results", 10_000) is payload


def test_cap_rows_truncates_and_declares_it():
    payload = {"total": 50, "results": [{"id": i, "pad": "x" * 100} for i in range(50)]}
    capped = cap_rows(payload, "results", 2_000)
    kept = len(capped["results"])
    assert 1 <= kept < 50
    assert len(json.dumps(capped).encode()) <= 2_000 + 400
    truncado = capped["metadatos"]["truncado"]
    assert truncado["filas_devueltas"] == kept
    assert truncado["filas_omitidas"] == 50 - kept
    assert "page_size" in truncado["como_pedir_el_resto"]
    assert len(payload["results"]) == 50


def test_cap_rows_uses_the_callers_hint():
    payload = {"results": [{"pad": "x" * 5_000}, {"pad": "y" * 5_000}]}
    capped = cap_rows(payload, "results", 100, hint="usar compact=true")
    assert capped["metadatos"]["truncado"]["como_pedir_el_resto"] == "usar compact=true"


def test_cap_rows_keeps_one_row_even_if_it_exceeds_the_cap():
    payload = {"results": [{"pad": "x" * 5_000}, {"pad": "y" * 5_000}]}
    capped = cap_rows(payload, "results", 100)
    assert len(capped["results"]) == 1


def _payload():
    return {"rows": [["x" * 100] for _ in range(50)]}


def test_text_output_declares_a_response_cut_by_size(monkeypatch):
    monkeypatch.setenv("ECUADOR_MCP_MAX_RESPONSE_BYTES", "2000")
    result = render_structured(_payload(), "text", text_builder=lambda d: f"{len(d['rows'])} filas")

    kept = len(result.structured_content["rows"])
    text = result.content[0].text
    assert text.startswith(f"{kept} filas")
    assert f"trae {kept} filas y faltan {50 - kept}" in text


def test_text_output_does_not_repeat_the_tools_own_notice(monkeypatch):
    monkeypatch.setenv("ECUADOR_MCP_MAX_RESPONSE_BYTES", "2000")
    result = render_structured(_payload(), "text", text_builder=lambda d: "Respuesta recortada: x")

    assert result.content[0].text == "Respuesta recortada: x"


def test_text_output_declares_a_stale_copy_and_json_stays_json():
    notices = [{"catalogo": "demo", "datos_de": "2026-12-01T10:30:00+00:00", "motivo": "x"}]
    token = stale_responses.set(notices)
    try:
        text = render_structured({"a": 1}, "text", text_builder=lambda d: "ok").content[0].text
        as_json = render_structured({"a": 1}, "json", text_builder=lambda d: "ok").content[0].text
    finally:
        stale_responses.reset(token)

    assert "última copia guardada, del 2026-12-01 10:30 UTC (demo)" in text
    assert json.loads(as_json)["metadatos"]["frescura"] == "obsoleta"


def test_text_output_is_unchanged_without_notices():
    assert render_structured({"a": 1}, "text", text_builder=lambda d: "ok").content[0].text == "ok"
