"""Messages written by the source clients must name tools that exist."""

import ast
import re
from pathlib import Path

from mcp.server.mcpserver import MCPServer

from tools import register_maintenance_tools, register_tools

_SOURCES = Path(__file__).parent.parent / "helpers" / "sources"
_TOOL_NAME = re.compile(r"\b(?:search|get|list)_[a-z_]+")
# SERCOP's endpoint and the script file of CENACE's flipbook, not tools.
_UPSTREAM_NAMES = {"search_ocds", "search_config"}


def _literals(tree: ast.Module):
    """String literals (f-string parts included), without docstrings.

    Docstrings name the module's own functions, and no client ever sees them.
    """
    docstrings = {
        id(node.body[0].value)
        for node in ast.walk(tree)
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef))
        and node.body
        and isinstance(node.body[0], ast.Expr)
    }
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Constant)
            and isinstance(node.value, str)
            and id(node) not in docstrings
        ):
            yield node


def test_tool_names_in_source_messages_are_registered(monkeypatch):
    for name in ("ECUADOR_MCP_HIDE_TOOLS", "ECUADOR_MCP_HIDE_GEOBLOCKED", "ECUADOR_MCP_ORIGIN"):
        monkeypatch.delenv(name, raising=False)
    mcp = MCPServer("test")
    register_tools(mcp)
    register_maintenance_tools(mcp)
    known = {tool.name for tool in mcp._tool_manager.list_tools()} | _UPSTREAM_NAMES

    unknown = [
        f"{path.relative_to(_SOURCES)}:{node.lineno} {name}"
        for path in sorted(_SOURCES.rglob("*.py"))
        for node in _literals(ast.parse(path.read_text(encoding="utf-8")))
        for name in _TOOL_NAME.findall(node.value)
        if name not in known
    ]

    assert unknown == []
