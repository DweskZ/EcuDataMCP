"""Turn exceptions from a data source into the ToolError a tool reports.

Every tool wraps its call to a data source the same way: a ToolError raised
on purpose goes out unchanged, a few exception types carry a message meant
for the agent, and anything else becomes "<what failed>: <exception>"::

    with tool_errors("Error al buscar datasets", raw=(ValueError,)):
        result = await ckan_client.search_datasets(...)

is the same as::

    try:
        result = await ckan_client.search_datasets(...)
    except ToolError:
        raise
    except ValueError as e:
        raise ToolError(str(e)) from e
    except Exception as e:
        raise ToolError(f"Error al buscar datasets: {e}") from e

The ToolError keeps the original exception as its cause: `log_tool` reads
it to name httpx timeouts, whose message is empty.

`tool_errors` also works as a decorator on a sync or async function
(`functools.wraps` keeps the signature and docstring), but tools use the
`with` form around the source call only, so errors raised while formatting
the result still surface as before.
"""

import functools
import inspect
import logging
from collections.abc import Callable, Mapping
from types import TracebackType
from typing import Any, Literal, TypeVar

from mcp.server.mcpserver.exceptions import ToolError

F = TypeVar("F", bound=Callable[..., Any])

ExceptionTypes = tuple[type[BaseException], ...]


class tool_errors:
    """Report exceptions raised in the block as ToolError.

    Args:
        message: What failed; any other Exception becomes
            ``f"{message}: {e}{suffix}"``. None lets other exceptions
            propagate unchanged.
        raw: Exception types whose own message is the ToolError message.
        labels: Exception type (or tuple of types) -> label, reported as
            ``f"{label}: {e}"`` (e.g. ``{ValueError: "Error"}``).
        suffix: Text appended after the exception in the ``message`` case.
        logger: Logger for ``log``; required when ``log`` is given.
        log: ``(format, *args)`` logged with ``logger.exception`` before the
            ``message`` case is raised.
    """

    def __init__(
        self,
        message: str | None = None,
        *,
        raw: ExceptionTypes = (),
        labels: Mapping[type[BaseException] | ExceptionTypes, str] | None = None,
        suffix: str = "",
        logger: logging.Logger | None = None,
        log: tuple[Any, ...] = (),
    ) -> None:
        self.message = message
        self.raw = raw
        self.labels = dict(labels or {})
        self.suffix = suffix
        self.logger = logger
        self.log = log

    def __enter__(self) -> None:
        return None

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> Literal[False]:  # never swallows, so code after the block has its names bound
        if exc is None or isinstance(exc, ToolError):
            return False
        if self.raw and isinstance(exc, self.raw):
            raise ToolError(str(exc)) from exc
        for exc_class, label in self.labels.items():
            if isinstance(exc, exc_class):
                raise ToolError(f"{label}: {exc}") from exc
        if self.message is None or not isinstance(exc, Exception):
            return False
        if self.log and self.logger is not None:
            self.logger.exception(*self.log, exc_info=exc)
        raise ToolError(f"{self.message}: {exc}{self.suffix}") from exc

    def __call__(self, func: F) -> F:
        if inspect.iscoroutinefunction(func):

            @functools.wraps(func)
            async def async_wrapper(*args: Any, **kwargs: Any) -> Any:
                with self:
                    return await func(*args, **kwargs)

            return async_wrapper  # type: ignore[return-value]

        @functools.wraps(func)
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            with self:
                return func(*args, **kwargs)

        return wrapper  # type: ignore[return-value]


def unrecognised_page(what: str) -> ValueError:
    """The error for a page that answers 200 without its usual content.

    It must not pass for "no results": `what` names the page and what it lacks.
    """
    return ValueError(f"{what} (¿mantenimiento o cambio de diseño?). Reintenta más tarde.")
