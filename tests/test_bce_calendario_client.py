from datetime import timedelta

import pytest

from helpers.ecuador_time import today_ecuador
from helpers.sources import bce_calendario_client

# Real header/row shape confirmed live 2026-09-09 from
# https://contenido.bce.fin.ec/documentos/CalendarioEstadistico/calendario_publicaciones.csv
# -- UTF-8 with a BOM, semicolon-delimited, dates as D/M/YYYY (not
# zero-padded). RESPONSABLE/CORREO DEL RESPONSABLE are present in the real
# file but this client deliberately never reads them (see module docstring).
_HEADER = (
    "CALENDARIO;TIPO DE PUBLICACIÓN;NOMBRE DE LA PUBLICACIÓN;"
    "OPERACIÓN ESTADÍSTICA A LA QUE PERTENECE ;SUBGERENCIA RESPONSABLE DEL PRODUCTO;"
    "GESTIÓN RESPONSABLE DEL PRODUCTO;PERIODICIDAD;PERÍODO DE REFERENCIA;FECHA DE CORTE;"
    "FECHA;DÍA;MES;RESPONSABLE;CORREO DEL RESPONSABLE;Valida Fecha;Observaciones;"
    "CALENDARIO INEC;Categoría de Publicaciones;Enlace"
)

_TODAY = today_ecuador()
_YESTERDAY = (_TODAY - timedelta(days=1)).strftime("%d/%m/%Y")
_TOMORROW = (_TODAY + timedelta(days=1)).strftime("%d/%m/%Y")
_LATER = _TODAY + timedelta(days=60)
_LATER_ISO = _LATER.isoformat()
_AFTER_TOMORROW_ISO = (_TODAY + timedelta(days=2)).isoformat()


def _row(
    fecha: str,
    nombre: str = "Reporte de la Información Estadística Mensual (IEM)",
    tipo: str = "Reporte de datos",
    periodicidad: str = "Mensual",
    categoria: str = "Información Estadística Mensual (IEM)",
    observaciones: str = "",
    enlace: str = "https://contenido.bce.fin.ec/iem-publicaciones/",
) -> str:
    return (
        f"Calendario de Publicaciones Estadísticas;{tipo};{nombre};;"
        "Subgerencia de Información Estadística - SIE;Gestión Interna;"
        f"{periodicidad};última información disponible;;{fecha};miércoles;Enero;"
        "SIE;sie@bce.ec;;"
        f"{observaciones};No;{categoria};{enlace}"
    )


_CSV_BODY = "\n".join(
    [
        _HEADER,
        _row(_YESTERDAY, nombre="Reporte de la Información Estadística Mensual (IEM)"),
        _row(
            _TOMORROW,
            nombre="Reporte del IMAEc",
            categoria="Cuentas Nacionales",
            periodicidad="Mensual",
            observaciones="Considerando el PIB",
        ),
        _row(
            _LATER.strftime("%d/%m/%Y"),
            nombre="Boletín de Cuentas Nacionales Trimestrales",
            categoria="Cuentas Nacionales",
            periodicidad="Trimestral",
        ),
    ]
)
_CSV_BYTES = ("﻿" + _CSV_BODY).encode("utf-8")


@pytest.fixture(autouse=True)
def clear_cache():
    bce_calendario_client.clear_cache()
    yield
    bce_calendario_client.clear_cache()


@pytest.mark.asyncio
async def test_search_calendario_parses_bom_and_dates(httpx_mock):
    httpx_mock.add_response(url=bce_calendario_client._CSV_URL, content=_CSV_BYTES)

    result = await bce_calendario_client.search_calendario()

    assert result["total"] == 3
    assert result["total_calendario"] == 3
    fechas = [p["fecha"] for p in result["publicaciones"]]
    assert fechas == sorted(fechas)  # sorted ascending by fecha
    assert _LATER_ISO in fechas
    entry = next(p for p in result["publicaciones"] if p["fecha"] == _LATER_ISO)
    assert entry["nombre"] == "Boletín de Cuentas Nacionales Trimestrales"
    assert entry["categoria"] == "Cuentas Nacionales"
    assert entry["periodicidad"] == "Trimestral"
    assert entry["enlace"] == "https://contenido.bce.fin.ec/iem-publicaciones/"
    # RESPONSABLE/CORREO DEL RESPONSABLE are never surfaced.
    assert "responsable" not in entry
    assert "correo_del_responsable" not in entry


@pytest.mark.asyncio
async def test_search_calendario_filters_by_query_and_categoria(httpx_mock):
    httpx_mock.add_response(url=bce_calendario_client._CSV_URL, content=_CSV_BYTES)

    result = await bce_calendario_client.search_calendario(query="imaec")

    assert result["total"] == 1
    assert result["publicaciones"][0]["nombre"] == "Reporte del IMAEc"

    result2 = await bce_calendario_client.search_calendario(categoria="cuentas nacionales")
    assert result2["total"] == 2


@pytest.mark.asyncio
async def test_search_calendario_filters_by_periodicidad_and_date_range(httpx_mock):
    httpx_mock.add_response(url=bce_calendario_client._CSV_URL, content=_CSV_BYTES)

    result = await bce_calendario_client.search_calendario(periodicidad="Trimestral")
    assert result["total"] == 1
    assert result["publicaciones"][0]["fecha"] == _LATER_ISO

    result2 = await bce_calendario_client.search_calendario(hasta="2026-06-01")
    assert result2["total"] < 3


@pytest.mark.asyncio
async def test_search_calendario_solo_proximas_excludes_past_dates(httpx_mock):
    httpx_mock.add_response(url=bce_calendario_client._CSV_URL, content=_CSV_BYTES)

    result = await bce_calendario_client.search_calendario(solo_proximas=True)

    fechas = [p["fecha"] for p in result["publicaciones"]]
    today = _TODAY.isoformat()
    assert all(f >= today for f in fechas)
    assert _YESTERDAY.split("/")[::-1] != fechas  # sanity: yesterday's entry excluded
    assert result["total"] == 2


@pytest.mark.asyncio
async def test_empty_csv_result_is_not_cached(httpx_mock):
    httpx_mock.add_response(url=bce_calendario_client._CSV_URL, content=_HEADER.encode("utf-8"))
    httpx_mock.add_response(url=bce_calendario_client._CSV_URL, content=_CSV_BYTES)

    first = await bce_calendario_client.search_calendario()
    assert first["total_calendario"] == 0

    second = await bce_calendario_client.search_calendario()
    assert second["total_calendario"] == 3


@pytest.mark.asyncio
async def test_solo_proximas_is_not_widened_by_earlier_desde(httpx_mock):
    httpx_mock.add_response(url=bce_calendario_client._CSV_URL, content=_CSV_BYTES)

    result = await bce_calendario_client.search_calendario(solo_proximas=True, desde="2000-01-01")

    assert result["total"] == 2
    assert all(p["fecha"] >= _TODAY.isoformat() for p in result["publicaciones"])


@pytest.mark.asyncio
async def test_solo_proximas_respects_later_desde(httpx_mock):
    httpx_mock.add_response(url=bce_calendario_client._CSV_URL, content=_CSV_BYTES)

    result = await bce_calendario_client.search_calendario(
        solo_proximas=True, desde=_AFTER_TOMORROW_ISO
    )

    assert [p["fecha"] for p in result["publicaciones"]] == [_LATER_ISO]


@pytest.mark.asyncio
@pytest.mark.parametrize("campo", ["desde", "hasta"])
@pytest.mark.parametrize("valor", ["2026-03", "31/12/2026", "mañana"])
async def test_invalid_dates_raise_clear_spanish_error(httpx_mock, campo, valor):
    httpx_mock.add_response(url=bce_calendario_client._CSV_URL, content=_CSV_BYTES)

    with pytest.raises(ValueError, match=f"{campo} debe ser una fecha válida"):
        await bce_calendario_client.search_calendario(**{campo: valor})


async def test_empty_upcoming_search_says_where_the_calendar_ends(httpx_mock):
    from mcp.server.mcpserver import MCPServer

    from tools.search_bce_calendario import register_search_bce_calendario_tool

    httpx_mock.add_response(url=bce_calendario_client._CSV_URL, content=_CSV_BODY.encode())
    mcp = MCPServer("test")
    register_search_bce_calendario_tool(mcp)

    result = await mcp._tool_manager.get_tool("search_bce_calendario").fn(
        query="inflación", solo_proximas=True
    )

    assert result.structured_content["calendario_hasta"] == _LATER_ISO
    assert f"llega hasta {_LATER_ISO}" in result.content[0].text


@pytest.mark.asyncio
async def test_rejection_notice_is_an_error_not_an_empty_page(httpx_mock):
    httpx_mock.add_response(
        url=bce_calendario_client._CSV_URL,
        html="<html><body>Por políticas de seguridad del BCE el requerimiento de despliegue "
        "del url fue rechazado.</body></html>",
    )

    with pytest.raises(ValueError, match="política de seguridad"):
        await bce_calendario_client.search_calendario()


@pytest.mark.asyncio
async def test_tool_text_reports_unreadable_file_and_next_offset(httpx_mock):
    from mcp.server.mcpserver import MCPServer

    from tools.search_bce_calendario import register_search_bce_calendario_tool

    httpx_mock.add_response(url=bce_calendario_client._CSV_URL, content=_HEADER.encode("utf-8"))
    httpx_mock.add_response(url=bce_calendario_client._CSV_URL, content=_CSV_BYTES)
    mcp = MCPServer("test")
    register_search_bce_calendario_tool(mcp)
    search = mcp._tool_manager.get_tool("search_bce_calendario").fn

    empty = await search()
    assert "no trae ninguna entrada legible" in empty.content[0].text

    first = await search(limit=2)
    assert "aviso" not in first.structured_content
    assert "Mostrando 2 de 3; siguiente offset=2." in first.content[0].text
    last = await search(limit=2, offset=2)
    assert "siguiente offset" not in last.content[0].text
