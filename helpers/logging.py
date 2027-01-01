import inspect
import logging
import os
import re
import time
import traceback
from collections.abc import Callable
from functools import wraps
from typing import Any

from helpers import usage
from helpers.response_contract import current_tool, stale_responses

MAIN_LOGGER_NAME = "ecuador_mcp"

logger = logging.getLogger(MAIN_LOGGER_NAME)


# A cédula has 10 digits and a RUC 13. Longer runs count too: "%20" before the
# number in an encoded URL glues two more digits to it.
_IDENTITY_NUMBER_RE = re.compile(r"\d{10,}|\d{9}-\d")
_URL_QUERY_RE = re.compile(r"(https?://[^\s'\"<>?]+)\?[^\s'\"<>]+")


def mask_identifiers(text: str) -> str:
    """Hide identity numbers and the query string of URLs in a log line."""
    return _IDENTITY_NUMBER_RE.sub("***", _URL_QUERY_RE.sub(r"\1?***", text))


class MaskingFormatter(logging.Formatter):
    """Formatter that masks the finished line, traceback included.

    Error messages quote the URL that failed, and libraries log them too (the
    MCP SDK writes each failed tool's message at INFO), so masking at the
    handler is the only place that covers every logger.
    """

    def format(self, record: logging.LogRecord) -> str:
        return mask_identifiers(super().format(record))


def log_level() -> int:
    """The LOG_LEVEL env var as a stdlib level; INFO when unset or unknown."""
    level_name = os.getenv("LOG_LEVEL", "INFO").upper()
    return logging.getLevelNamesMapping().get(level_name, logging.INFO)


def setup_logging() -> None:
    level = log_level()
    handler = logging.StreamHandler()
    handler.setFormatter(
        MaskingFormatter(
            "%(asctime)s | %(name)s | %(levelname)s | %(message)s", datefmt="%Y-%m-%d %H:%M:%S"
        )
    )
    logging.basicConfig(level=level, handlers=[handler])
    logger.setLevel(level)
    # At INFO they log every request URL, and some carry a RUC or a search term.
    if level > logging.DEBUG:
        for name in ("httpx", "httpx2"):
            logging.getLogger(name).setLevel(max(level, logging.WARNING))


# uvicorn validates its log_level against this set (no WARN/FATAL/NOTSET).
_UVICORN_LEVELS = frozenset({"critical", "error", "warning", "info", "debug"})


def uvicorn_log_level() -> str:
    """LOG_LEVEL in the lower-case spelling `uvicorn.run(log_level=)` accepts."""
    name = logging.getLevelName(log_level()).lower()
    return name if name in _UVICORN_LEVELS else "info"


def uvicorn_logging_config() -> dict[str, Any]:
    """dictConfig for uvicorn's loggers at the same level as LOG_LEVEL, so a
    quieter/louder setting also applies to the access log."""
    level = logging.getLevelName(log_level())
    return {
        "version": 1,
        "disable_existing_loggers": False,
        "formatters": {
            "default": {
                "class": "helpers.logging.MaskingFormatter",
                "format": "%(asctime)s | uvicorn | %(levelname)s | %(message)s",
                "datefmt": "%Y-%m-%d %H:%M:%S",
            },
        },
        "handlers": {
            "default": {
                "formatter": "default",
                "class": "logging.StreamHandler",
                "stream": "ext://sys.stderr",
            },
        },
        "loggers": {
            "uvicorn": {"handlers": ["default"], "level": level, "propagate": False},
            "uvicorn.error": {"level": level},
            "uvicorn.access": {
                "handlers": ["default"],
                "level": level,
                "propagate": False,
            },
        },
    }


# Full docstring of every tool, by name. Tools advertise a short
# `description=` in tools/list (it's paid for in every conversation's
# context); the full reference is served on demand by the
# ecuador://herramientas/{nombre} resource from this registry.
TOOL_DOCS: dict[str, str] = {}


def _elapsed_ms(started: float) -> float:
    return (time.perf_counter() - started) * 1000


_SENSITIVE_KEYS = frozenset(
    {
        "identificacion",
        "ruc",
        "cedula",
        "expediente_or_ruc",
        "razon_social",
        "proveedor",
        "query",
        "q",
        "token",
        "gasto",
        "montos",
        "supplier",
        "buyer",
    }
)
# Shorter values would blank out unrelated parts of a traceback.
_MIN_MASKED_CHARS = 4


def _redact(params: dict[str, Any]) -> dict[str, Any]:
    return {k: "***" if k.lower() in _SENSITIVE_KEYS else v for k, v in params.items()}


def _masked_traceback(params: dict[str, Any]) -> str:
    """The current traceback without the call's sensitive values."""
    text = traceback.format_exc().rstrip()
    for key, value in params.items():
        value = value.strip() if isinstance(value, str) else ""
        if key.lower() in _SENSITIVE_KEYS and len(value) >= _MIN_MASKED_CHARS:
            text = re.sub(re.escape(value), "***", text, flags=re.IGNORECASE)
    return mask_identifiers(text)


def _name_silent_cause(exc: Exception) -> Exception | None:
    """Rebuild a tool error whose cause has no message of its own.

    Tools raise ``ToolError(f"Error al ...: {e}")``. httpx timeouts
    (ReadTimeout, ConnectTimeout, PoolTimeout) stringify to "", so the
    agent got "Error al consultar ...: " with nothing after the colon. Name
    the exception type instead. Returns None when there is nothing to fix.
    """
    cause = exc.__cause__
    if cause is None or str(cause).strip() or not str(exc).rstrip().endswith(":"):
        return None
    detail = type(cause).__name__
    if "Timeout" in detail:
        detail += " (la fuente no respondió a tiempo; reintenta en unos minutos)"
    return type(exc)(f"{str(exc).rstrip()} {detail}")


def log_tool(func: Callable[..., Any]) -> Callable[..., Any]:
    """Decorator to log MCP tool invocations and record their usage."""
    TOOL_DOCS[func.__name__] = inspect.cleandoc(func.__doc__ or "")

    @wraps(func)
    async def wrapper(*args: Any, **kwargs: Any) -> Any:
        tool_name = func.__name__
        # Argument values can be RUCs/cédulas (see helpers/usage.py): INFO
        # carries only the tool and argument names; values are DEBUG-only
        # and redacted for sensitive keys.
        logger.info("Tool called: %s | args: %s", tool_name, sorted(kwargs))
        if logger.isEnabledFor(logging.DEBUG):
            logger.debug("Tool %s params: %s", tool_name, _redact(kwargs))
        started = time.perf_counter()
        token = current_tool.set(tool_name)
        stale_token = stale_responses.set([])
        try:
            result = await func(*args, **kwargs)
        except Exception as exc:
            usage.record(tool_name, ok=False, duration_ms=_elapsed_ms(started))
            logger.error("Tool %s failed\n%s", tool_name, _masked_traceback(kwargs))
            named = _name_silent_cause(exc)
            if named is not None:
                raise named from exc.__cause__
            raise
        finally:
            current_tool.reset(token)
            stale_responses.reset(stale_token)
        usage.record(tool_name, ok=True, duration_ms=_elapsed_ms(started))
        logger.debug("Tool %s completed successfully", tool_name)
        return result

    return wrapper
