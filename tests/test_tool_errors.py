import inspect
import logging

import httpx
import pytest
from mcp.server.mcpserver.exceptions import ToolError

from helpers.tool_errors import tool_errors


def _raise(exc: BaseException) -> None:
    raise exc


def test_value_error_raw_message():
    err = ValueError("RUC inválido")
    with pytest.raises(ToolError) as info, tool_errors("Error al consultar", raw=(ValueError,)):
        _raise(err)
    assert str(info.value) == "RUC inválido"
    assert info.value.__cause__ is err


def test_value_error_label():
    guard = tool_errors("Error al consultar", labels={ValueError: "Error"})
    with pytest.raises(ToolError) as info, guard:
        _raise(ValueError("fecha mal escrita"))
    assert str(info.value) == "Error: fecha mal escrita"


def test_tuple_label():
    labels = {(httpx.HTTPError, ValueError): "Error al descargar el archivo: download_failed"}
    with pytest.raises(ToolError) as info, tool_errors(labels=labels):
        _raise(httpx.ConnectError("sin red"))
    assert str(info.value) == "Error al descargar el archivo: download_failed: sin red"


def test_tool_error_passes_through_unchanged():
    original = ToolError("Error: parámetro obligatorio")
    guard = tool_errors("Error al consultar", raw=(ValueError,), labels={Exception: "X"})
    with pytest.raises(ToolError) as info, guard:
        _raise(original)
    assert info.value is original


def test_generic_exception_gets_message_and_suffix():
    err = RuntimeError("HTTP 500")
    guard = tool_errors("Error al buscar contratos en SERCOP", suffix=".")
    with pytest.raises(ToolError) as info, guard:
        _raise(err)
    assert str(info.value) == "Error al buscar contratos en SERCOP: HTTP 500."
    assert info.value.__cause__ is err


def test_empty_message_exception_keeps_cause_for_log_tool():
    # httpx timeouts stringify to "": log_tool names them from __cause__.
    with pytest.raises(ToolError) as info, tool_errors("Error al consultar NASA POWER"):
        _raise(httpx.ReadTimeout(""))
    assert str(info.value) == "Error al consultar NASA POWER: "
    assert isinstance(info.value.__cause__, httpx.ReadTimeout)


def test_without_message_other_exceptions_propagate():
    with pytest.raises(KeyError), tool_errors(labels={ValueError: "Error"}):
        _raise(KeyError("x"))


def test_base_exceptions_are_not_wrapped():
    with pytest.raises(KeyboardInterrupt), tool_errors("Error"):
        _raise(KeyboardInterrupt())


def test_logs_generic_path_only(caplog):
    logger = logging.getLogger("test_tool_errors")
    guard = tool_errors(
        "Error al consultar", raw=(ValueError,), logger=logger, log=("failed (q=%r)", "abc")
    )
    with caplog.at_level(logging.ERROR, logger="test_tool_errors"):
        with pytest.raises(ToolError), guard:
            _raise(ValueError("bad"))
        assert caplog.records == []
        with pytest.raises(ToolError), guard:
            _raise(RuntimeError("boom"))
    [record] = caplog.records
    assert record.getMessage() == "failed (q='abc')"
    assert record.exc_info[0] is RuntimeError


def test_no_exception_returns_normally():
    with tool_errors("Error"):
        value = 1
    assert value == 1


async def test_decorator_on_async_function_keeps_signature():
    async def tool(query: str, page: int = 1) -> str:
        """Search things."""
        raise ValueError(f"{query}:{page}")

    wrapped = tool_errors("Error", raw=(ValueError,))(tool)
    assert inspect.iscoroutinefunction(wrapped)
    assert inspect.signature(wrapped) == inspect.signature(tool)
    assert wrapped.__doc__ == "Search things."
    assert wrapped.__name__ == "tool"
    with pytest.raises(ToolError, match="^x:2$"):
        await wrapped("x", page=2)


def test_decorator_on_sync_function():
    @tool_errors("Error al leer")
    def read(path: str) -> str:
        raise OSError(path)

    with pytest.raises(ToolError, match="^Error al leer: a.csv$"):
        read("a.csv")
