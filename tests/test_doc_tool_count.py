"""The docs that state the public tool count state the real one.

The count drifted between files more than once (88 in one place, 89 in
another) because each new tool meant hand-editing several docs. The real
number comes from registering the public profile on a fresh server, with the
environment switches that hide tools turned off.
"""

import asyncio
import re
from pathlib import Path

from helpers.mcp_server import EcuadorMCPServer
from tools import register_tools

ROOT = Path(__file__).resolve().parent.parent

# Each file and the phrase that carries the count in it.
COUNT_PHRASES = {
    "CONTRIBUTING.md": r"(\d+) tools en el perfil `public`",
    "docs/CATALOG.md": r"(\d+) tools públicas",
    "docs/DEPLOYMENT.md": r"`public` \((\d+) tools\)",
    "docs/TOOLS.md": r"las (\d+) herramientas MCP del perfil público",
}


def _public_tool_count(monkeypatch) -> int:
    monkeypatch.delenv("ECUADOR_MCP_HIDE_GEOBLOCKED", raising=False)
    monkeypatch.delenv("ECUADOR_MCP_HIDE_TOOLS", raising=False)
    server = EcuadorMCPServer("doc-count")
    register_tools(server)
    return len(asyncio.run(server.list_tools()))


def test_docs_state_the_public_tool_count(monkeypatch):
    expected = _public_tool_count(monkeypatch)
    stated = {}
    for name, pattern in COUNT_PHRASES.items():
        match = re.search(pattern, (ROOT / name).read_text(encoding="utf-8"))
        stated[name] = int(match.group(1)) if match else None
    wrong = {name: n for name, n in stated.items() if n != expected}
    assert not wrong, f"public profile has {expected} tools; docs say {wrong}"
