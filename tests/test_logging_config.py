import logging
import logging.config

import pytest

from helpers.logging import log_level, setup_logging, uvicorn_log_level, uvicorn_logging_config


def test_uvicorn_loggers_follow_log_level(monkeypatch):
    # LOG_LEVEL used to change only the app logger while uvicorn (and its
    # access log) stayed hard-coded at INFO.
    monkeypatch.setenv("LOG_LEVEL", "warning")

    config = uvicorn_logging_config()

    assert log_level() == logging.WARNING
    assert uvicorn_log_level() == "warning"
    assert {lg["level"] for lg in config["loggers"].values()} == {"WARNING"}


def test_debug_log_level_reaches_access_log(monkeypatch):
    monkeypatch.setenv("LOG_LEVEL", "DEBUG")
    assert uvicorn_logging_config()["loggers"]["uvicorn.access"]["level"] == "DEBUG"
    assert uvicorn_log_level() == "debug"


@pytest.mark.parametrize("value", ["", "ruidoso", "15"])
def test_unknown_log_level_falls_back_to_info(monkeypatch, value):
    monkeypatch.setenv("LOG_LEVEL", value)
    assert log_level() == logging.INFO
    assert uvicorn_log_level() == "info"


def test_log_level_aliases_map_to_uvicorn_names(monkeypatch):
    # uvicorn only accepts critical/error/warning/info/debug.
    monkeypatch.setenv("LOG_LEVEL", "WARN")
    assert uvicorn_log_level() == "warning"
    monkeypatch.setenv("LOG_LEVEL", "FATAL")
    assert uvicorn_log_level() == "critical"


@pytest.mark.parametrize(("value", "expected"), [("INFO", logging.WARNING), ("DEBUG", 0)])
def test_request_urls_are_only_logged_in_debug(monkeypatch, value, expected):
    # The SRI lookup sends the RUC in the query string.
    monkeypatch.setenv("LOG_LEVEL", value)
    client_logger = logging.getLogger("httpx")
    before = client_logger.level
    client_logger.setLevel(logging.NOTSET)
    try:
        setup_logging()
        assert client_logger.level == expected
    finally:
        client_logger.setLevel(before)


def test_every_logger_masks_identity_numbers_and_tracebacks(monkeypatch, capsys):
    # The MCP SDK logs each failed tool's message, and clients log their own
    # tracebacks: only the handler sees them all.
    monkeypatch.setattr(logging.root, "handlers", [])
    monkeypatch.setattr(logging.root, "level", logging.INFO)
    setup_logging()
    try:
        raise ValueError("falló https://x.example/a?ruc=0000000000001")
    except ValueError as exc:
        logging.getLogger("otra.libreria").exception("RUC %s", "0000000000001")
        logging.getLogger("mcp.server").info("Tool %r failed: %r", "t", str(exc))

    err = capsys.readouterr().err
    assert "0000000000001" not in err
    assert "Traceback" in err and "Tool 't' failed" in err


def test_uvicorn_lines_are_masked_too():
    formatter = logging.config.DictConfigurator(uvicorn_logging_config()).configure_formatter(
        uvicorn_logging_config()["formatters"]["default"]
    )
    record = logging.LogRecord("uvicorn.error", 40, "", 0, "ruc 0000000000001", (), None)
    line = formatter.format(record)
    assert line.endswith("| uvicorn | ERROR | ruc ***")
