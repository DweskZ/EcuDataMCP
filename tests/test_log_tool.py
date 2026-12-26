import logging

import httpx
import pytest

from helpers.logging import log_tool, mask_identifiers


async def test_log_tool_does_not_log_argument_values_at_info(caplog):
    @log_tool
    async def sample_tool(ruc: str = "") -> dict:
        return {}

    with caplog.at_level(logging.INFO, logger="ecuador_mcp"):
        await sample_tool(ruc="1790012345001")

    assert "sample_tool" in caplog.text
    assert "ruc" in caplog.text
    assert "1790012345001" not in caplog.text


RUC = "0000000000001"


def _failing_call(ruc):
    request = httpx.Request("GET", f"https://srienlinea.example/ruc-datos2.jspa?ruc={ruc}&x=1")
    httpx.Response(500, request=request).raise_for_status()


async def test_a_failed_call_logs_its_traceback_without_the_ruc(caplog):
    @log_tool
    async def get_sri_ruc_info(ruc: str = "") -> dict:
        try:
            _failing_call(ruc)
        except httpx.HTTPError as exc:
            raise ValueError(f"Error al consultar {ruc}: {exc}") from exc
        return {}

    with pytest.raises(ValueError, match=RUC):
        await get_sri_ruc_info(ruc=RUC)

    assert RUC not in caplog.text
    assert "Tool get_sri_ruc_info failed" in caplog.text
    # Still useful to find the fault: the chain, the types and the host.
    assert "HTTPStatusError" in caplog.text and "in _failing_call" in caplog.text
    assert "https://srienlinea.example/ruc-datos2.jspa?***" in caplog.text


async def test_a_failed_call_does_not_log_the_text_searched(caplog):
    @log_tool
    async def search_companias(query: str = "") -> dict:
        raise ValueError(f"Sin resultados para {query.upper()}")

    with pytest.raises(ValueError):
        await search_companias(query="Persona Ficticia")

    assert "ficticia" not in caplog.text.lower()


@pytest.mark.parametrize(
    ("text", "masked"),
    [
        ("RUC '0000000000001' no existe", "RUC '***' no existe"),
        ("cédula 000000000-1", "cédula ***"),
        ("https://x.ec/a%200000000001/b", "https://x.ec/a%***/b"),
        ("error en 2026-12-25, línea 1234567", "error en 2026-12-25, línea 1234567"),
    ],
)
def test_mask_identifiers(text, masked):
    assert mask_identifiers(text) == masked
