"""End-to-end smoke test against a running MCP HTTP server."""

from __future__ import annotations

import asyncio
import json
import os
import sys
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from functools import partial
from pathlib import Path
from typing import NamedTuple

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import httpx

from helpers.smoke_status import (
    GEOBLOCKED_SOURCES,
    SmokeAssessment,
    assess_response,
    degraded_source,
    is_transient_network_error,
)

# Tool output routinely contains non-ASCII text (accents, →, ⚠...) from
# real government sources; on Windows the console defaults to cp1252,
# which raises on those and would abort the whole run mid-loop, hiding
# every check after the one that happened to fail. utf-8 with `replace`
# keeps a crash from ever being about console encoding.
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

MCP_URL = "http://127.0.0.1:8000/mcp"
HEALTH_URL = "http://127.0.0.1:8000/health"
FIXED_RUC = "1790016919001"

# Tools this host hides on purpose (ECUADOR_MCP_HIDE_TOOLS / HIDE_GEOBLOCKED),
# read from /health at startup. The server answers "Unknown tool" for them, so
# their checks are skipped; a tool missing from a host that hides nothing is
# still a failure, which is what the scheduled run needs to catch.
HIDDEN_TOOLS: set[str] = set()

# Seconds to wait before each retry of a call that failed on a network blip
# (a timeout, a dropped connection, a 502/503/504). Two retries, so a source
# that is really down still fails the run after about 20 seconds more.
TRANSIENT_RETRY_PAUSES = (5, 15)

# A check that still timed out after those retries is held back and run once more
# after every other check, so the second try comes minutes after the first, not
# seconds. 2026-11-25: EEASA never completed the handshake from the runner in
# 20 s, and answered from both hosted servers and a home connection the same day.
SECOND_PASS_PAUSE = 60


class HiddenTool(Exception):
    """A check needs a tool this host hides on purpose."""

    def __init__(self, name: str) -> None:
        super().__init__(name)
        self.name = name


def parse_sse(text: str) -> dict | None:
    for line in text.split("\n"):
        line = line.strip()
        if line.startswith("data: "):
            try:
                return json.loads(line[6:])
            except json.JSONDecodeError:
                continue
    return None


async def mcp_post(client: httpx.AsyncClient, payload: dict) -> dict:
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
    }
    session_id = getattr(client, "_session_id", "")
    if session_id:
        headers["mcp-session-id"] = session_id
    resp = await client.post(MCP_URL, json=payload, headers=headers, timeout=90.0)
    resp.raise_for_status()
    if "text/event-stream" in resp.headers.get("content-type", ""):
        data = parse_sse(resp.text)
        if not data:
            raise ValueError(resp.text[:300])
        return data
    return resp.json()


async def initialize(client: httpx.AsyncClient) -> None:
    resp = await client.post(
        MCP_URL,
        json={
            "jsonrpc": "2.0",
            "id": 0,
            "method": "initialize",
            "params": {
                "protocolVersion": "2025-03-26",
                "capabilities": {},
                "clientInfo": {"name": "smoke-e2e", "version": "0.4.1"},
            },
        },
        headers={
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
        },
        timeout=20.0,
    )
    resp.raise_for_status()
    client._session_id = resp.headers.get("mcp-session-id", "")
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
    }
    if client._session_id:
        headers["mcp-session-id"] = client._session_id
    await client.post(
        MCP_URL,
        json={"jsonrpc": "2.0", "method": "notifications/initialized"},
        headers=headers,
        timeout=10.0,
    )


class ToolReply(NamedTuple):
    """One tools/call answer: its text, MCP ``isError`` flag and structured payload."""

    text: str
    is_error: bool
    data: dict


@dataclass(frozen=True)
class MayBeEmpty:
    """A list that must be in the payload but can legitimately have no rows today."""

    path: str


# The list a check needs rows in: a dotted path into the structured payload,
# several of which any one is enough, a MayBeEmpty, or None for no list.
Rows = str | tuple[str, ...] | MayBeEmpty | None


def _list_at(data: dict, path: str) -> list | None:
    value: object = data
    for key in path.split("."):
        value = value.get(key) if isinstance(value, dict) else None
    return value if isinstance(value, list) else None


def assess_reply(reply: ToolReply, required: list[str], rows: Rows = None) -> SmokeAssessment:
    """assess_response, plus: a check that names a list needs rows in it.

    The rows are counted in the structured payload, not looked for in the text:
    "results" is in every search answer, and a no-results message repeats the
    query, so neither proves the source returned anything. An empty answer that
    names a known outage stays degraded.
    """
    assessment = assess_response(reply.text, required, is_error=reply.is_error)
    if assessment.status != "ok" or rows is None:
        return assessment
    if isinstance(rows, MayBeEmpty):
        problem = None if _list_at(reply.data, rows.path) is not None else "is missing"
        name = rows.path
    else:
        paths = (rows,) if isinstance(rows, str) else rows
        problem = None if any(_list_at(reply.data, p) for p in paths) else "has no rows"
        name = " / ".join(paths)
    if problem is None:
        return assessment
    detail = f"'{name}' {problem}: {reply.text[:240]}"
    source = degraded_source(reply.text)
    return SmokeAssessment("degraded" if source else "failed", detail, source)


async def call_tool(client: httpx.AsyncClient, name: str, args: dict) -> tuple[str, bool]:
    """Return (text, is_error) of one tool call; see call_tool_reply."""
    reply = await call_tool_reply(client, name, args)
    return reply.text, reply.is_error


async def call_tool_reply(client: httpx.AsyncClient, name: str, args: dict) -> ToolReply:
    """Call a tool, retrying a network blip.

    A tool failure still comes back as a normal (non-protocol-error) MCP
    result with ``isError: true``, so it must be threaded through explicitly
    rather than guessed from the text: see assess_response's docstring.
    """
    if name in HIDDEN_TOOLS:
        raise HiddenTool(name)
    reply = await _post_tool_call(client, name, args)
    for pause in TRANSIENT_RETRY_PAUSES:
        # A source already named in smoke_status is retried by check_tool, not
        # here, so its known outage is not retried a second time over.
        if not (
            reply.is_error
            and is_transient_network_error(reply.text)
            and degraded_source(reply.text) is None
        ):
            break
        print(f"  RETRY    {name}: transient network error, trying again in {pause}s")
        await asyncio.sleep(pause)
        reply = await _post_tool_call(client, name, args)
    return reply


async def _post_tool_call(client: httpx.AsyncClient, name: str, args: dict) -> ToolReply:
    data = await mcp_post(
        client,
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": name, "arguments": args},
        },
    )
    if "error" in data:
        raise RuntimeError(str(data["error"]))
    result = data.get("result", {})
    content = result.get("content", [])
    text = "\n".join(c.get("text", "") for c in content if c.get("type") == "text")
    return ToolReply(text, bool(result.get("isError")), result.get("structuredContent") or {})


async def check_tool(
    client: httpx.AsyncClient, name: str, args: dict, required: list[str], rows: Rows = None
) -> tuple[str, str | None]:
    """Run a check twice when a known live source is temporarily degraded."""
    assessment = None
    for attempt in range(2):
        reply = await call_tool_reply(client, name, args)
        assessment = assess_reply(reply, required, rows)
        if assessment.status != "degraded" or attempt:
            break
        await asyncio.sleep(1)
    assert assessment is not None
    if assessment.status == "ok":
        print(f"  OK       {name}")
    elif is_geo_skipped(assessment.source):
        print(f"  SKIPPED  {name} [{assessment.source}]: geo-blocked, no tunnel")
    elif assessment.status == "degraded":
        print(f"  DEGRADED {name} [{assessment.source}]: {assessment.detail[:160]}")
    else:
        raise failure(reply, assessment.detail)
    return assessment.status, assessment.source


class TransientFailure(AssertionError):
    """A check that failed on a timeout, a dropped connection or an unread page.

    Still an AssertionError, so anything that catches that sees a failure; the
    smoke run holds these back for a second pass before counting them.
    """


def failure(reply: ToolReply, detail: str) -> AssertionError:
    """Choose the exception for a failed assertion, by the same test call_tool retries on.

    A tool that reads several pages answers without an error when only some of
    them fail, and lists those in `paginas_fallidas`. What the check looked for
    may be on one of them (EEQ, 2026-12-30 and 12-31: no files after a 30 s
    wait), so it also gets the second pass, and the message names the pages.
    """
    unread = reply.data.get("paginas_fallidas")
    if unread:
        return TransientFailure(f"pages not read: {', '.join(map(str, unread))}; {detail}")
    if reply.is_error and is_transient_network_error(reply.text):
        return TransientFailure(detail)
    return AssertionError(detail)


class DegradedChain(Exception):
    """A chain step blocked by a known external source, not by a regression."""

    def __init__(self, source: str, detail: str) -> None:
        super().__init__(detail)
        self.source = source


def chain_step(
    text: str,
    required: list[str] | None = None,
    is_error: bool = False,
    rows: Rows = None,
    data: dict | None = None,
) -> str:
    """Assert one chain step through the same classifier the flat checks use.

    Each chain used to hand-roll a Traceback/`Error:` check, so a known
    upstream degradation (the recurring datosabiertos.gob.ec 403) failed the
    whole workflow even though `check_tool` classifies the identical response
    as degraded. Routing both paths through `assess_response` keeps a real
    source change failing while a known outage only degrades.
    """
    reply = ToolReply(text, is_error, data or {})
    assessment = assess_reply(reply, required or [], rows)
    if assessment.status == "degraded":
        raise DegradedChain(assessment.source or "unknown", assessment.detail)
    if assessment.status == "failed":
        raise failure(reply, assessment.detail)
    return text


async def call_chain_step(
    client: httpx.AsyncClient,
    name: str,
    args: dict,
    required: list[str] | None = None,
    rows: Rows = None,
) -> str:
    """call_tool_reply + chain_step, threading the real isError flag between them."""
    reply = await call_tool_reply(client, name, args)
    return chain_step(reply.text, required, reply.is_error, rows, reply.data)


def is_geo_skipped(source: str | None) -> bool:
    """A geo-blocked source is expected to fail when no LatAm tunnel is set."""
    return source in GEOBLOCKED_SOURCES and not os.getenv("ECUADOR_MCP_GEO_PROXY")


def write_summary(
    total: int,
    failed: int,
    degraded: set[str],
    skipped: set[str],
    hidden: set[str] | None = None,
) -> None:
    """Write a compact GitHub Actions summary while keeping local runs plain."""
    path = os.getenv("GITHUB_STEP_SUMMARY")
    if not path:
        return
    lines = [
        "## EcuDataMCP smoke",
        "",
        f"- Checks: {total}",
        f"- Hard failures: {failed}",
        f"- Degraded external sources: {', '.join(sorted(degraded)) or 'none'}",
        f"- Skipped (geo-blocked, no tunnel): {', '.join(sorted(skipped)) or 'none'}",
    ]
    if hidden:
        lines.append(f"- Skipped (tool hidden on this host): {', '.join(sorted(hidden))}")
    with open(path, "a", encoding="utf-8") as summary:
        summary.write("\n".join(lines) + "\n")


@dataclass
class Tally:
    """What the run has found so far, shared by the first pass and the second."""

    failed: int = 0
    degraded: set[str] = field(default_factory=set)
    skipped: set[str] = field(default_factory=set)
    hidden: set[str] = field(default_factory=set)
    timed_out: list[Callable[[], Awaitable[None]]] = field(default_factory=list)


def hold_back(
    tally: Tally,
    label: str,
    exc: TransientFailure,
    rerun: Callable[[], Awaitable[None]],
    second_pass: bool,
) -> None:
    """Hold a timed-out check for the second pass; on the second pass it fails."""
    if second_pass:
        tally.failed += 1
        print(f"  FAIL {label}: {exc}")
        return
    tally.timed_out.append(rerun)
    print(f"  DEFER    {label}: timed out or incomplete; trying again after the other checks")


def mark_recovered(tally: Tally, label: str) -> None:
    """A check that timed out and then answered is degraded, not failed."""
    tally.degraded.add(f"timeout:{label}")
    print(f"  RECOVERED {label}: answered on the second pass; counted as degraded")


async def run_check(
    client: httpx.AsyncClient,
    tally: Tally,
    name: str,
    args: dict,
    required: list[str],
    rows: Rows = None,
    second_pass: bool = False,
) -> None:
    try:
        status, source = await check_tool(client, name, args, required, rows)
        if status == "degraded" and source:
            (tally.skipped if is_geo_skipped(source) else tally.degraded).add(source)
        elif status == "ok" and second_pass:
            mark_recovered(tally, name)
    except HiddenTool as exc:
        tally.hidden.add(exc.name)
        print(f"  SKIPPED  {name}: tool hidden on this host")
    except TransientFailure as exc:
        rerun = partial(run_check, client, tally, name, args, required, rows, True)
        hold_back(tally, name, exc, rerun, second_pass)
    except Exception as exc:
        tally.failed += 1
        print(f"  FAIL {name}: {exc}")


async def run_chain(
    client: httpx.AsyncClient,
    tally: Tally,
    label: str,
    chain: Callable[[httpx.AsyncClient], Awaitable[None]],
    second_pass: bool = False,
) -> None:
    try:
        await chain(client)
        print(f"  OK   {label}")
        if second_pass:
            mark_recovered(tally, label)
    except HiddenTool as exc:
        tally.hidden.add(exc.name)
        print(f"  SKIPPED  {label}: {exc.name} is hidden on this host")
    except DegradedChain as exc:
        if is_geo_skipped(exc.source):
            tally.skipped.add(exc.source)
            print(f"  SKIPPED  {label} [{exc.source}]: geo-blocked, no tunnel")
        else:
            tally.degraded.add(exc.source)
            print(f"  DEGRADED {label} [{exc.source}]: {str(exc)[:160]}")
    except TransientFailure as exc:
        rerun = partial(run_chain, client, tally, label, chain, True)
        hold_back(tally, label, exc, rerun, second_pass)
    except Exception as exc:
        tally.failed += 1
        print(f"  FAIL {label}: {exc}")


# The live checks: (tool, arguments, required, rows). Every string in
# `required` must appear in the answer, and must be something only the source
# can supply: never an argument the tool echoes back, nor a key name. `rows`
# names the list the answer must fill (see assess_reply); None is for tools that
# return a single record, which `required` identifies.
CHECKS: list[tuple[str, dict, list[str], Rows]] = [
    ("lookup_ubicacion", {"query": "Pichincha"}, ["capital: Quito"], "provincias"),
    ("lookup_ubicacion", {"query": "Cuenca", "nivel": "canton"}, ["0101"], "cantones"),
    (
        "lookup_ubicacion",
        {"query": "Tumbaco", "nivel": "parroquia", "format": "json"},
        ["170184"],
        "parroquias",
    ),
    (
        "search_datasets",
        {"sort": "recent", "page_size": 3, "format": "json"},
        [],
        "results",
    ),
    ("list_categories", {"format": "json"}, ["salud"], "categories"),
    ("list_instituciones", {"query": "SRI", "format": "json"}, [], "results"),
    ("search_datasets", {"query": "salud", "page_size": 2}, [], "results"),
    (
        "search_tramites",
        {"query": "pasaporte", "format": "json"},
        [],
        "results",
    ),
    ("search_regulaciones", {"query": "datos", "format": "json"}, [], "results"),
    (
        "get_regulacion_info",
        {"regulacion_id": "2990", "format": "json"},
        ["PROTECCIÓN DE DATOS"],
        None,
    ),
    (
        "search_eventos_riesgo",
        {"provincia": "Pichincha", "limit": 3},
        [],
        "events",
    ),
    ("list_sat_tsunami", {"limit": 3, "format": "json"}, [], "stations"),
    (
        "search_contratos",
        {"query": "agua", "year": 2024, "format": "json"},
        [],
        "results",
    ),
    (
        "search_ecuador",
        {"query": "salud", "limit": 2, "format": "json"},
        [],
        ("datasets", "tramites", "regulaciones"),
    ),
    # -- queries broad enough that an empty list means the source or its
    # parser broke, so rows are the evidence and `required` is mostly empty.
    ("search_organizations", {"query": "sri", "page_size": 3}, [], "results"),
    (
        "search_archivos",
        {"fuente": "sri_datasets", "query": "recaudacion", "limit": 3},
        [],
        "archivos",
    ),
    (
        "search_archivos",
        {"fuente": "sri_recaudacion", "query": "recaudacion", "limit": 3},
        [],
        "archivos",
    ),
    ("search_sri_ruc", {"razon_social": "BANCO", "max_resultados": 3}, [], "resultados"),
    ("search_indicadores_bce", {"query": "inflacion", "limit": 5}, [], "indicadores"),
    ("search_bce_iem", {"query": "inflacion", "limit": 5}, [], "tablas"),
    ("search_archivos", {"fuente": "bce_publicaciones", "limit": 3}, [], "archivos"),
    ("search_bce_paginas", {"catalogo": "indices", "query": "petrolero"}, [], "paginas"),
    ("search_archivos", {"fuente": "bce_remesas", "limit": 3}, [], "archivos"),
    ("list_catalogo", {"fuente": "bce_diarios"}, ["Riesgo"], "catalogo"),
    (
        "get_cenace_tablero",
        {"tablero": "produccion_tiempo_real"},
        ["PRODUCCIÓN TOTAL", "HIDRÁULICA"],
        None,
    ),
    ("get_cenace_boletin", {"mes": "ultimo"}, [], "paginas"),
    (
        "get_capa_geo_datos",
        {"fuente": "arconel", "capa": "balance_energia", "filtro": "Anio = 2024"},
        [],
        "features",
    ),
    (
        "get_capa_geo_datos",
        {
            "fuente": "arconel",
            "capa": "produccion_centrales",
            "sumar": "EnergiaNeta",
            "agrupar": "AnioProduccion",
            "filtro": "AnioProduccion >= 2025",
        },
        [],
        "grupos",
    ),
    ("search_capas_geo", {"fuente": "celec"}, ["snt_linea_transmision"], "capas"),
    ("search_cortes", {"distribuidora": "elecgalapagos"}, [], "archivos"),
    ("search_cortes", {"distribuidora": "emelnorte"}, [], "archivos"),
    (
        "get_cortes_horarios",
        {"distribuidora": "eeasa", "archivo": "vigentes"},
        [],
        MayBeEmpty("filas"),
    ),
    ("get_archivo_seccion", {"fuente": "arconel", "seccion": "regulaciones"}, [], "archivos"),
    ("list_archivo_secciones", {"fuente": "cenace"}, ["Informes de Gestión"], "secciones"),
    ("search_sismos", {"limit": 3}, [], "events"),
    (
        "search_sismos",
        {"fuente": "usgs", "desde": "2016-04-16", "hasta": "2016-04-16", "orden": "magnitud"},
        ["7.8", "Muisne"],
        "events",
    ),
    ("search_informes_igepn", {"anio": 2022, "grupo": "sismico", "limit": 3}, [], "informes"),
    ("search_companias", {"query": "BANCO", "limit": 3}, [], "companias"),
    ("search_auditores", {"query": "AUDIT", "limit": 3}, [], "auditores"),
    ("search_ranking", {"limit": 3}, [], "companias"),
    ("list_archivo_secciones", {"fuente": "sipa"}, ["economico"], "secciones"),
    ("list_archivo_secciones", {"fuente": "superbancos"}, ["boletines_financieros"], "secciones"),
    (
        "get_archivo_seccion",
        {"fuente": "superbancos", "seccion": "indicadores_solidez"},
        # Any year folder proves the OneDrive tree was crawled; a
        # fixed year flakes while the site rebuilds that folder and
        # rots every January.
        ["Año 20"],
        "archivos",
    ),
    ("search_archivos", {"fuente": "msp", "query": "vectoriales 2026", "limit": 3}, [], "archivos"),
    (
        "get_archivo_seccion",
        {"fuente": "bvg", "seccion": "historicos"},
        ["BVG_Acciones"],
        "archivos",
    ),
    ("list_archivo_secciones", {"fuente": "bvq"}, ["cotizaciones_historicas"], "secciones"),
    ("list_catalogo", {"fuente": "sut"}, [], "indicadores"),
    ("list_catalogo", {"fuente": "contraloria"}, [], "informes"),
    ("search_anda", {"query": "empleo", "limit": 3}, [], "results"),
    ("get_estadistica_electrica", {"archivo": "perdidas", "empresa": "quito"}, [], "filas"),
    ("get_observatorio_habitat", {"indicador": "SB_02", "anio_desde": 2025}, [], "filas"),
    ("search_votaciones_asamblea", {"query": "presupuesto", "limit": 3}, [], "votaciones"),
    ("list_asambleistas", {"circunscripcion": "azuay"}, [], "asambleistas"),
    ("search_proyectos_concejo", {"ciudad": "quito", "limit": 3}, [], "proyectos"),
    (
        "get_banderas_rojas",
        {"anio": 2024, "puntaje_max": 0.5, "limit": 3},
        [],
        "procedimientos",
    ),
    (
        "search_funcionarios_patrimonio",
        {"cargo": "asambleista", "limit": 3},
        [],
        "funcionarios",
    ),
    (
        "get_observatorio_judicial",
        {"dataset": "destituciones", "anio": 2012},
        [],
        "filas",
    ),
    ("search_biinec_extras", {"query": "ambiental"}, [], "resultados"),
    ("search_siniestros_ant", {"anio": 2025, "con_archivos": 1}, [], "publicaciones_inec"),
    ("search_archivos", {"fuente": "censo", "query": "poblacion", "limit": 3}, [], "archivos"),
    ("search_inec_estadisticas", {"query": "empleo", "limit": 3}, [], "temas"),
    ("search_inec_publicaciones", {"query": "empleo", "limit": 3}, [], "publicaciones"),
    # -- tools with no ID to discover: closed enums or optional-only
    # arguments, so they can be called flat.
    ("list_aip_aerodromos", {"format": "json"}, [], "aerodromos"),
    (
        "get_aip_aerodromo",
        {"designador": "SEQM", "format": "json"},
        ["Mariscal Sucre"],
        "secciones",
    ),
    ("get_aviso_aeronautico", {"tipo": "sigmet", "format": "json"}, [], MayBeEmpty("sigmets")),
    ("search_bce_calendario", {"limit": 3}, [], "publicaciones"),
    ("search_capas_geo", {"fuente": "inamhi", "format": "json"}, [], "capas"),
    ("search_capas_geo", {"fuente": "mag", "format": "json"}, [], "capas"),
    (
        "search_capas_geo",
        {"fuente": "igm", "query": "poblado"},
        ["nacional_2024:poblado_p_2024"],
        "capas",
    ),
    (
        "get_capa_geo_datos",
        {"fuente": "igm", "capa": "nacional_2024:poblado_p_2024", "count": 2},
        [],
        "features",
    ),
    ("search_archivos", {"fuente": "turismo", "limit": 3}, [], "archivos"),
    ("search_archivos", {"fuente": "fedexpor", "limit": 3}, [], "archivos"),
    (
        "search_archivos",
        {"fuente": "arcotel_series", "query": "1.1.1"},
        ["Lineas activas"],
        "archivos",
    ),
    ("search_archivos", {"fuente": "msp_precios", "limit": 2}, [], "archivos"),
    ("search_archivos", {"fuente": "mit_vias"}, [], MayBeEmpty("archivos")),
    ("search_archivos", {"fuente": "mef_deuda", "limit": 3}, [], "archivos"),
    (
        "search_archivos",
        {"fuente": "iic_quito", "query": "mercado laboral", "limit": 3},
        [],
        "archivos",
    ),
    (
        "search_archivos",
        {"fuente": "quito_como_vamos", "query": "base 2024", "limit": 3},
        ["Encuesta de Percepción Ciudadana 2024"],
        "archivos",
    ),
    (
        "search_archivos",
        {"fuente": "epmmop", "query": "presupuesto 2024 datos", "limit": 3},
        ["EPMMOP presupuesto 2024-12"],
        "archivos",
    ),
    (
        "search_archivos",
        {"fuente": "eeq", "query": "presupuesto junio 2023", "limit": 3},
        ["EEQ junio 2023: Presupuesto"],
        "archivos",
    ),
    (
        "search_archivos",
        {"fuente": "msp_datos", "query": "laboratorio 2024", "limit": 2},
        [],
        "archivos",
    ),
    ("search_proyectos_ley", {"query": "alivio financiero", "limit": 3}, [], "proyectos"),
    ("get_proyecto_ley_documentos", {"id_proyecto": "ppless2-1155"}, [], "archivos"),
    ("get_proforma_pge", {"anio": 2027, "query": "por entidad"}, ["GASTOS"], "archivos"),
    ("get_precios_combustibles", {"query": "extra automotriz"}, ["USD/galón"], "precios"),
    ("get_salario_basico", {"anio": 2026}, ["482"], "salarios"),
    ("ipc_ponderaciones", {"ciudad": "quito"}, ["01 Alimentos"], "filas"),
    # The published rate of November 2026 (Boletín Técnico 11-2026-IPC).
    (
        "ipc_indice_personal",
        {"gasto": {"01": 250, "041": 300}, "periodo": "2026-11"},
        ["Inflación oficial: 2,00 %"],
        "rubros",
    ),
    # 91,0 % is INEC's rate for 2000; the call reads the three CPI files.
    (
        "ipc_valores_reales",
        {"montos": {"2000-01": 100, "2000-12": 100, "2026-11": 100}},
        ["- 2026-11: 100,00 nominal = 100,00 real (IPC 101,64"],
        "filas",
    ),
    (
        "check_answer",
        {
            "cifras": [
                {
                    "valor": "482",
                    "herramienta": "get_salario_basico",
                    "argumentos": {"anio": 2026},
                    "periodo": "2026",
                    "unidad": "USD",
                }
            ]
        },
        ["1 confirmada(s)"],
        "confirmadas",
    ),
    (
        "get_bce_pagina_archivos",
        {"catalogo": "series", "pagina_id": "deuda-externa-total"},
        [],
        "archivos",
    ),
    (
        "search_archivos",
        {"fuente": "sni_evaluaciones", "query": "agropecuaria", "limit": 3},
        [],
        "archivos",
    ),
    (
        "search_archivos",
        {"fuente": "minedec_bases", "query": "csv 2024-2025"},
        [],
        "archivos",
    ),
    ("search_capas_geo", {"fuente": "msp"}, ["indicadores_ssr"], "capas"),
    (
        "get_capa_geo_datos",
        {
            "fuente": "msp",
            "capa": "egresos_hospitalarios",
            "sumar": "EGRESOS",
            "agrupar": "AÑO",
        },
        [],
        "grupos",
    ),
    ("search_archivos", {"fuente": "aeade", "query": "ventas", "limit": 3}, [], "archivos"),
    ("list_catalogo", {"fuente": "cfn"}, [], "indicadores"),
    (
        "query_sut_indicador",
        {
            "fuente": "cfn",
            "indicador": "estadisticas",
            "campos": [
                "Garantias FNG.nombre_provincia",
                "Medidas FNG.Monto Garantizado (USD) [medida]",
            ],
            "limite": 5,
            "format": "json",
        },
        [],
        "filas",
    ),
    (
        "query_sut_indicador",
        {
            "fuente": "iess",
            "indicador": "afiliados_activos",
            "campos": ["CALENDARIO.Fecha", "Medidas.Número Afiliados [medida]"],
            "format": "json",
        },
        [],
        "filas",
    ),
    (
        "get_serie_internacional",
        {
            "fuente": "ember",
            "indicador": "by_source/total",
            "frecuencia": "M",
            "desde": "2024-09",
            "hasta": "2024-12",
            "format": "json",
        },
        ["Hydropower"],
        "registros",
    ),
    ("search_cepalstat_indicadores", {"query": "poblacion"}, [], "indicadores"),
    (
        "get_clima_nasa_power",
        {"canton": "Quito", "desde": "2024-01", "hasta": "2024-03", "format": "json"},
        [],
        "registros",
    ),
    # Stations near Quito can all be without a reading from the last 20 minutes
    # (12-25 and 12-28); they are then in `estaciones_sin_dato`.
    (
        "get_tiempo_inamhi",
        {"canton": "Quito", "format": "json"},
        [],
        ("tiempo_real.estaciones", "tiempo_real.estaciones_sin_dato"),
    ),
    (
        "get_capa_geo_datos",
        {"fuente": "guayaquil", "capa": "cuarteles_bomberos", "count": 1, "format": "json"},
        [],
        "features",
    ),
    (
        "get_capa_geo_datos",
        {"fuente": "quito", "capa": "estaciones_metro", "count": 1, "format": "json"},
        [],
        "features",
    ),
    ("search_cortes", {"distribuidora": "eeq", "format": "json"}, [], "archivos"),
    ("search_cortes", {"distribuidora": "centrosur", "format": "json"}, [], "archivos"),
    ("search_infomies_bases_mensuales", {"serie": "anc", "format": "json"}, [], "archivos"),
    ("search_infomies_boletines_zonales", {"format": "json"}, [], "zonas"),
    ("search_sgr_sitreps", {"format": "json"}, [], "eventos"),
    ("get_category_info", {"category": "sal", "format": "json"}, ["Salud"], None),
    ("get_iess_archivos", {"coleccion": "boletines", "format": "json"}, [], "boletines"),
    (
        "get_serie_internacional",
        {"fuente": "wdi", "indicador": "NY.GDP.MKTP.CD", "ultimos": 3, "format": "json"},
        [],
        "serie",
    ),
    (
        "get_serie_internacional",
        {
            "fuente": "wdi",
            "base": "3",
            "indicador": "GOV_WGI_CC.EST",
            "desde": "2022",
            "format": "json",
        },
        ["Worldwide Governance Indicators"],
        "serie",
    ),
    (
        "get_serie_internacional",
        {"fuente": "pip", "desde": "2020", "format": "json"},
        ["ENEMDU"],
        "serie",
    ),
    (
        "get_serie_internacional",
        {
            "fuente": "unicef",
            "indicador": "CME",
            "clave": "ECU.CME_MRY0T4",
            "ultimos": "1",
            "format": "json",
        },
        ["Under-five mortality rate"],
        "series",
    ),
    (
        "get_serie_internacional",
        {"fuente": "uis", "indicador": "CR.1", "desde": "2020", "format": "json"},
        ["Completion rate"],
        "serie",
    ),
    ("get_sipa_resumen_indicadores", {"anio": 2024, "format": "json"}, [], "meses"),
    # -- fixed public RUC (Corporación Favorita, a large company that
    # is in every registry these tools read), so the lookups never
    # depend on a search ranking that shifts over time.
    ("get_sri_ruc_info", {"ruc": FIXED_RUC, "format": "json"}, ["CORPORACION FAVORITA"], None),
    (
        "get_certificado_cumplimiento_patronal",
        {"identificacion": FIXED_RUC, "format": "json"},
        ['"encontrado": true'],
        None,
    ),
    ("get_compania_info", {"ruc": FIXED_RUC, "format": "json"}, ["CORPORACION FAVORITA"], None),
    ("get_ficha_ruc", {"ruc": FIXED_RUC, "format": "json"}, ["CORPORACION FAVORITA"], None),
    # The IESS, INEC and NASA figures must be there; the SRI does not answer every origin.
    (
        "get_ficha_canton",
        {"canton": "1317", "format": "json"},
        ["con_relacion_de_dependencia", "por_anio", "lluvia_mm"],
        None,
    ),
    (
        "get_financials",
        {"expediente_or_ruc": FIXED_RUC, "desde": 2023, "format": "json"},
        [],
        "years",
    ),
]


async def main() -> int:
    async with httpx.AsyncClient() as client:
        print("== health ==")
        h = await client.get(HEALTH_URL, timeout=10.0)
        h.raise_for_status()
        print(" ", h.json())
        HIDDEN_TOOLS.clear()
        HIDDEN_TOOLS.update(h.json().get("hidden_tools") or [])
        if HIDDEN_TOOLS:
            print(
                f"  this host hides {len(HIDDEN_TOOLS)} tool(s): {', '.join(sorted(HIDDEN_TOOLS))}"
            )

        print("== initialize ==")
        client._session_id = ""
        await initialize(client)
        print("  session", getattr(client, "_session_id", "")[:16], "...")

        print("== tools ==")
        tally = Tally()
        for name, args, must, rows in CHECKS:
            await run_check(client, tally, name, args, must, rows)

        # -- dynamic list -> get chains -----------------------------------
        # A handful of the trickiest integrations (undocumented internal
        # APIs/widgets, session-bound flows) are worth exercising end to
        # end -- list the catalog, then actually fetch one real item found
        # in it -- rather than just confirming the list call responds.
        # IDs are discovered live, not hardcoded, so this doesn't rot when
        # the underlying site's IDs change.
        print("== chains ==")
        chain_checks = [
            ("sut: list -> schema", chain_sut),
            ("superbancos: list -> archivos", chain_superbancos),
            ("igepn: search -> informe", chain_igepn),
            ("ckan: search -> resources -> preview", chain_ckan_preview),
            ("ckan: search -> dataset/resource info -> query", chain_ckan_info),
            ("tramites: search -> info -> estadisticas", chain_tramites),
            ("instituciones: list -> info", chain_instituciones),
            ("organizations: search -> info", chain_organizations),
            ("ckan: search -> series pattern -> download", chain_ckan_download),
            ("bce: search -> indicador", chain_bce_indicador),
            ("bce: iem -> table", chain_bce_iem),
            ("bce: diarios -> indicador", chain_bce_diario),
            ("check_answer: bce", chain_verificar_bce),
            ("check_answer: banco mundial", chain_verificar_wdi),
            ("check_answer: inec", chain_verificar_inec),
            ("bce: paginas -> archivos", chain_bce_paginas),
            ("cepalstat: search -> indicador", chain_cepalstat),
            ("sri: ventas -> aggregate_csv", chain_sri_ventas),
            ("contraloria: list -> informe", chain_contraloria),
            ("arconel: list -> reporte", chain_arconel),
            ("inec: estadistica -> files -> zip", chain_inec_estadistica),
            ("inec: publicacion -> archivos", chain_inec_publicacion),
            ("sgr: sitreps -> archivos -> pdf", chain_sgr_pdf),
            ("anda: search -> info -> microdata", chain_anda),
            ("supercias: auditores -> auditor", chain_auditor),
            ("sercop: search -> contrato", chain_contrato),
        ]
        for label, chain in chain_checks:
            await run_chain(client, tally, label, chain)

        # A check that timed out even after its retries gets one more try now,
        # minutes after the first. Answering the second time makes it degraded;
        # timing out again is a failure, as before.
        if tally.timed_out:
            print(f"== second pass: {len(tally.timed_out)} check(s) that timed out ==")
            await asyncio.sleep(SECOND_PASS_PAUSE)
            for rerun in tally.timed_out:
                await rerun()

        print("== done ==")
        total = len(CHECKS) + len(chain_checks)
        print(
            f"failed={tally.failed}/{total}; degraded={len(tally.degraded)}; "
            f"skipped={len(tally.skipped)}"
        )
        if tally.hidden:
            print(f"hidden on this host (skipped): {', '.join(sorted(tally.hidden))}")
        write_summary(total, tally.failed, tally.degraded, tally.skipped, tally.hidden)
        return 1 if tally.failed else 0


async def chain_sut(client: httpx.AsyncClient) -> None:
    listing = json.loads(
        await call_chain_step(client, "list_catalogo", {"fuente": "sut", "format": "json"})
    )
    indicador = listing["indicadores"][0]["indicador"]
    schema = json.loads(
        await call_chain_step(
            client, "get_sut_indicador_schema", {"indicador": indicador, "format": "json"}
        )
    )
    campos = schema.get("campos") or []
    if not campos:
        raise AssertionError(f"get_sut_indicador_schema returned no fields for {indicador}")
    await call_chain_step(
        client,
        "query_sut_indicador",
        {"indicador": indicador, "campos": campos[:1], "limite": 3, "format": "json"},
        rows="filas",
    )


async def chain_superbancos(client: httpx.AsyncClient) -> None:
    listing = json.loads(
        await call_chain_step(
            client, "list_archivo_secciones", {"fuente": "superbancos", "format": "json"}
        )
    )
    seccion = listing["secciones"][0]["id"]
    await call_chain_step(
        client,
        "get_archivo_seccion",
        {"fuente": "superbancos", "seccion": seccion, "format": "json"},
        rows="archivos",
    )


async def chain_igepn(client: httpx.AsyncClient) -> None:
    resultado = json.loads(
        await call_chain_step(
            client,
            "search_informes_igepn",
            {"anio": 2022, "grupo": "volcanico", "limit": 1, "format": "json"},
        )
    )
    informes = resultado.get("informes") or []
    if not informes:
        raise AssertionError("search_informes_igepn returned no reports for 2022/volcanico")
    informe = informes[0]
    await call_chain_step(
        client,
        "get_informe_igepn",
        {
            "nombre": informe["nombre"],
            "volcan": informe.get("volcan") or "",
            "grupo": "volcanico",
            "anio": 2022,
            "pages": "1",
            "format": "json",
        },
    )


async def chain_ckan_preview(client: httpx.AsyncClient) -> None:
    search = json.loads(
        await call_chain_step(
            client,
            "search_datasets",
            {"query": "SRI recaudacion", "page_size": 5, "format": "json"},
        )
    )
    datasets = search.get("results") or []
    if not datasets:
        raise AssertionError("search_datasets returned no results for 'SRI recaudacion'")

    tabular_formats = {"csv", "xlsx", "xls", "ods"}
    for dataset in datasets:
        dataset_id = dataset.get("name") or dataset.get("id")
        if not dataset_id:
            continue
        listing = json.loads(
            await call_chain_step(
                client,
                "list_dataset_resources",
                {"dataset_id": dataset_id, "format": "json"},
            )
        )
        resources = listing.get("resources") or []
        resource = next(
            (r for r in resources if (r.get("format") or "").lower() in tabular_formats),
            resources[0] if resources else None,
        )
        if resource is None:
            continue

        await call_chain_step(
            client,
            "preview_resource_data",
            {"resource_id": resource["id"], "rows": 3, "format": "json"},
            rows="rows",
        )
        return

    raise AssertionError(
        "no dataset among the top 5 'SRI recaudacion' results had a previewable resource"
    )


async def first_result(client: httpx.AsyncClient, name: str, args: dict, key: str) -> str:
    """Call a search tool and return the first row's ``key``, failing if none."""
    search = json.loads(await call_chain_step(client, name, {**args, "format": "json"}))
    rows = search.get("results") or []
    if not rows or not rows[0].get(key):
        raise AssertionError(f"{name} returned no row with '{key}' for {args}")
    return str(rows[0][key])


async def chain_ckan_info(client: httpx.AsyncClient) -> None:
    dataset_id = await first_result(
        client, "search_datasets", {"query": "SRI recaudacion", "page_size": 3}, "name"
    )
    await call_chain_step(client, "get_dataset_info", {"dataset_id": dataset_id, "format": "json"})
    await call_chain_step(
        client,
        "investigate_dataset",
        {"query": "SRI recaudacion", "preview_rows": 3, "format": "json"},
    )
    listing = json.loads(
        await call_chain_step(
            client, "list_dataset_resources", {"dataset_id": dataset_id, "format": "json"}
        )
    )
    resources = listing.get("resources") or []
    if not resources:
        raise AssertionError(f"dataset {dataset_id} has no resources")
    resource_id = resources[0]["id"]
    await call_chain_step(
        client, "get_resource_info", {"resource_id": resource_id, "format": "json"}
    )

    # Most CKAN uploads are never loaded into the DataStore. The resource was
    # just confirmed to exist, so the tool's "sin DataStore" refusal (pointing
    # to preview_resource_data) is the documented answer, not a failure.
    text, is_error = await call_tool(
        client, "query_resource_data", {"resource_id": resource_id, "rows": 3, "format": "json"}
    )
    if not (is_error and "sin DataStore" in text):
        chain_step(text, is_error=is_error)


async def chain_tramites(client: httpx.AsyncClient) -> None:
    tramite_id = await first_result(client, "search_tramites", {"query": "pasaporte"}, "tramite_id")
    await call_chain_step(client, "get_tramite_info", {"tramite_id": tramite_id, "format": "json"})
    await call_chain_step(
        client,
        "get_tramite_estadisticas",
        {"tramite_id": tramite_id, "format": "json"},
        rows="meses",
    )


async def chain_instituciones(client: httpx.AsyncClient) -> None:
    institucion_id = await first_result(
        client, "list_instituciones", {"query": "SRI"}, "institucion_id"
    )
    await call_chain_step(
        client, "get_institucion_info", {"institucion_id": institucion_id, "format": "json"}
    )


async def chain_organizations(client: httpx.AsyncClient) -> None:
    organization_id = await first_result(
        client, "search_organizations", {"query": "sri", "page_size": 3}, "name"
    )
    await call_chain_step(
        client, "get_organization_info", {"organization_id": organization_id, "format": "json"}
    )


async def first_item(client: httpx.AsyncClient, name: str, args: dict, list_key: str) -> dict:
    """Call a tool and return the first element of ``list_key``, failing if empty."""
    data = json.loads(await call_chain_step(client, name, {**args, "format": "json"}))
    rows = data.get(list_key) or []
    if not rows:
        raise AssertionError(f"{name} returned no '{list_key}' for {args}")
    return rows[0]


async def chain_ckan_download(client: httpx.AsyncClient) -> None:
    dataset_id = await first_result(
        client, "search_datasets", {"query": "SRI recaudacion", "page_size": 3}, "name"
    )
    # "sin_serie_detectada" is a valid answer for a single-year dataset, not
    # a failure, so it is accepted before the generic classifier sees its
    # "error" key.
    text, is_error = await call_tool(
        client, "detect_series_pattern", {"dataset_id": dataset_id, "format": "json"}
    )
    try:
        no_series = json.loads(text).get("error") == "sin_serie_detectada"
    except (json.JSONDecodeError, AttributeError):
        no_series = False
    if not no_series:
        chain_step(text, is_error=is_error)
    resource = await first_item(
        client, "list_dataset_resources", {"dataset_id": dataset_id}, "resources"
    )
    # The SRI files are often over the 5 MB cap; refusing them with the
    # direct link is the tool working as documented, not a failure.
    text, is_error = await call_tool(
        client, "download_resource", {"resource_id": resource["id"], "format": "json"}
    )
    if not (is_error and "supera el límite de 5 MB" in text):
        chain_step(text, is_error=is_error)


async def chain_bce_indicador(client: httpx.AsyncClient) -> None:
    indicador = await first_item(
        client, "search_indicadores_bce", {"query": "inflacion", "limit": 1}, "indicadores"
    )
    await call_chain_step(
        client,
        "get_indicador_bce",
        {"id_grupo": int(indicador["id_grupo"]), "desde": "2025-01", "format": "json"},
        rows="series",
    )


async def chain_bce_iem(client: httpx.AsyncClient) -> None:
    tabla = await first_item(client, "search_bce_iem", {"query": "inflacion", "limit": 1}, "tablas")
    await call_chain_step(
        client, "get_bce_iem_table", {"table_id": tabla["table_id"], "rows": 3, "format": "json"}
    )


async def chain_bce_diario(client: httpx.AsyncClient) -> None:
    serie = await first_item(client, "list_catalogo", {"fuente": "bce_diarios"}, "catalogo")
    await call_chain_step(
        client,
        "get_bce_indicador_diario",
        {"archivo": serie["archivo"], "codigo": serie["codigo"], "ultimos_n": 3, "format": "json"},
    )


async def verificar_en_vivo(
    client: httpx.AsyncClient, herramienta: str, argumentos: dict, valor: float, **cita: str
) -> None:
    """check_answer must confirm a figure just read from its source and refuse a wrong one."""
    # One decimal comma and no thousands separator, so the text reads one way only.
    escritos = [f"{v:.2f}".replace(".", ",") for v in (valor, valor * 1.1 + 1)]
    cifras = [
        {"valor": v, "herramienta": herramienta, "argumentos": argumentos, **cita} for v in escritos
    ]
    salida = json.loads(
        await call_chain_step(client, "check_answer", {"cifras": cifras, "format": "json"})
    )
    confirmadas = [c["cifra"] for c in salida["confirmadas"]]
    problemas = [(p["cifra"], p["tipo"]) for p in salida["problemas"]]
    if confirmadas != [0] or problemas != [(1, "valor")]:
        raise AssertionError(
            f"check_answer on {herramienta} {escritos}: confirmadas={confirmadas}, "
            f"problemas={problemas}, no_verificadas={salida['no_verificadas']}"
        )


async def chain_verificar_bce(client: httpx.AsyncClient) -> None:
    args = {"archivo": "datos_ipc.json", "codigo": "val_var5", "ultimos_n": 3}
    datos = json.loads(
        await call_chain_step(
            client, "get_bce_indicador_diario", {**args, "format": "json"}, rows="datos"
        )
    )
    ultimo = datos["datos"][-1]
    await verificar_en_vivo(
        client,
        "get_bce_indicador_diario",
        args,
        ultimo["valores"]["Anual"],
        periodo=ultimo["fecha"][:7],
        serie="Anual",
        unidad="%",
    )


async def chain_verificar_wdi(client: httpx.AsyncClient) -> None:
    args = {"fuente": "wdi", "indicador": "SP.DYN.LE00.IN", "desde": "2019"}
    datos = json.loads(
        await call_chain_step(
            client, "get_serie_internacional", {**args, "format": "json"}, rows="serie"
        )
    )
    ultimo = datos["serie"][-1]
    await verificar_en_vivo(
        client, "get_serie_internacional", args, ultimo["valor"], periodo=str(ultimo["anio"])
    )


async def chain_verificar_inec(client: httpx.AsyncClient) -> None:
    # A spreadsheet, the usual form of an INEC result: row and column name the figure.
    args = {
        "url": "https://www.ecuadorencifras.gob.ec/documentos/web-inec/EMPLEO/2026/"
        "Noviembre_2026/202611_Tabulados_Mercado_Laboral_EXCEL.XLSX",
        "member": "",
        "sheet": "1. Poblaciones",
    }
    datos = json.loads(
        await call_chain_step(client, "read_zip_member", {**args, "format": "json"}, rows="rows")
    )
    fila = next(r for r in datos["rows"] if r[2] == "Empleo")
    await verificar_en_vivo(
        client,
        "read_zip_member",
        args,
        float(fila[3]),
        periodo=fila[1],
        serie="Empleo|Total",
    )


async def chain_bce_paginas(client: httpx.AsyncClient) -> None:
    pagina = await first_item(
        client, "search_bce_paginas", {"catalogo": "indices", "query": "petrolero"}, "paginas"
    )
    await call_chain_step(
        client,
        "get_bce_pagina_archivos",
        {
            "catalogo": "indices",
            "pagina_id": pagina["pagina_id"],
            "max_archivos": 3,
            "format": "json",
        },
        rows="archivos",
    )


async def chain_cepalstat(client: httpx.AsyncClient) -> None:
    indicador = await first_item(
        client, "search_cepalstat_indicadores", {"query": "poblacion total"}, "indicadores"
    )
    await call_chain_step(
        client,
        "get_cepalstat_indicador",
        {"indicator_id": int(indicador["indicator_id"]), "format": "json"},
        rows="registros",
    )


async def chain_sri_ventas(client: httpx.AsyncClient) -> None:
    # The file's URL carries an id that changes when the SRI re-uploads it, so
    # it is read from the listing, never hardcoded.
    listing = json.loads(
        await call_chain_step(
            client,
            "search_archivos",
            {"fuente": "sri_datasets", "query": "ventas", "format": "json"},
        )
    )
    urls = [
        a["url"]
        for a in listing.get("archivos") or []
        if str(a.get("url") or "").lower().endswith(".csv")
    ]
    if not urls:
        raise AssertionError("El SRI no listó ningún CSV de ventas")
    result = json.loads(
        await call_chain_step(
            client,
            "aggregate_csv",
            {
                "url": urls[0],
                "group_by": "PROVINCIA",
                "sum_columns": "TOTAL_VENTAS",
                "limit": 3,
                "format": "json",
            },
        )
    )
    if not result.get("rows") or result.get("filas_leidas", 0) < 1000:
        raise AssertionError(f"aggregate_csv leyó muy pocas filas: {result.get('filas_leidas')}")


async def chain_contraloria(client: httpx.AsyncClient) -> None:
    informe = await first_item(client, "list_catalogo", {"fuente": "contraloria"}, "informes")
    await call_chain_step(
        client,
        "get_contraloria_informe",
        {"informe_id": informe["id"], "rows": 3, "format": "json"},
    )


async def chain_arconel(client: httpx.AsyncClient) -> None:
    listing = json.loads(
        await call_chain_step(client, "list_catalogo", {"fuente": "arconel", "format": "json"})
    )
    tipos = listing.get("tipos") or []
    if not tipos:
        raise AssertionError("ARCONEL no devolvió tipos de reporte")
    # A catalog's first item may be a very large report (currently
    # Medidores Catastro), not a representative lightweight smoke check.
    tipo = next(
        (t for t in tipos if t.get("tipo", "").casefold() == "balance energía"),
        tipos[0],
    )
    await call_chain_step(
        client,
        "get_arconel_reporte",
        {"tipo": tipo["tipo"], "anio": 2023, "max_paginas": 1, "format": "json"},
        rows="filas",
    )


async def chain_inec_estadistica(client: httpx.AsyncClient) -> None:
    tema = await first_item(
        client, "search_inec_estadisticas", {"query": "empleo", "limit": 1}, "temas"
    )
    files = json.loads(
        await call_chain_step(
            client, "get_inec_estadistica_files", {"url": tema["url"], "format": "json"}
        )
    )
    zips = [a["url"] for a in files.get("archivos") or [] if a["url"].lower().endswith(".zip")]
    if not zips:
        raise AssertionError(f"no ZIP among the files of {tema['url']}")
    listing = json.loads(
        await call_chain_step(
            client, "list_zip_contents", {"url": zips[0], "limit": 5, "format": "json"}
        )
    )
    members = [m["name"] for m in listing.get("members") or [] if not m["is_dir"]]
    if not members:
        raise AssertionError(f"list_zip_contents returned no files for {zips[0]}")

    # Not every member is tabular (PDF manuals, .sav microdata): a refusal
    # naming the supported formats is the tool working, not a failure.
    text, is_error = await call_tool(
        client,
        "read_zip_member",
        {"url": zips[0], "member": members[0], "rows": 3, "format": "json"},
    )
    if not (is_error and "Formatos soportados" in text):
        chain_step(text, is_error=is_error)


async def chain_inec_publicacion(client: httpx.AsyncClient) -> None:
    publicacion = await first_item(
        client, "search_inec_publicaciones", {"query": "empleo", "limit": 1}, "publicaciones"
    )
    await call_chain_step(
        client,
        "get_inec_publicacion_archivos",
        {"post": str(publicacion["id"]), "format": "json"},
        rows="archivos",
    )


async def chain_sgr_pdf(client: httpx.AsyncClient) -> None:
    evento = await first_item(client, "search_sgr_sitreps", {}, "eventos")
    archivos = json.loads(
        await call_chain_step(
            client, "get_sgr_sitrep_archivos", {"evento_url": evento["url"], "format": "json"}
        )
    )
    pdfs = [a["url"] for a in archivos.get("archivos") or [] if a.get("formato") == "PDF"]
    if not pdfs:
        raise AssertionError(f"no PDF among the SITREPs of {evento['url']}")
    await call_chain_step(client, "read_pdf", {"url": pdfs[0], "pages": "1", "format": "json"})


async def chain_anda(client: httpx.AsyncClient) -> None:
    encuesta = await first_item(client, "search_anda", {"query": "empleo", "limit": 1}, "results")
    await call_chain_step(
        client, "get_anda_survey_info", {"idno": encuesta["idno"], "format": "json"}
    )
    await call_chain_step(
        client, "download_anda_microdata", {"idno": encuesta["idno"], "format": "json"}
    )


async def chain_auditor(client: httpx.AsyncClient) -> None:
    auditor = await first_item(
        client, "search_auditores", {"query": "AUDIT", "limit": 1}, "auditores"
    )
    await call_chain_step(
        client, "get_auditor_info", {"identificacion": auditor["identificacion"], "format": "json"}
    )


async def chain_contrato(client: httpx.AsyncClient) -> None:
    search = json.loads(
        await call_chain_step(
            client, "search_contratos", {"query": "agua", "year": 2024, "format": "json"}
        )
    )
    # SERCOP's search index also lists stub processes (title and method null)
    # whose OCDS record was never published, so `record` finds nothing for
    # them. Only a fully described row is expected to have a record.
    contrato = next(
        (r for r in search.get("results") or [] if r.get("ocid") and r.get("title")),
        None,
    )
    if contrato is None:
        raise AssertionError("search_contratos returned no row with an ocid and a title")
    await call_chain_step(client, "get_contrato_info", {"ocid": contrato["ocid"], "format": "json"})
    # The per-buyer summary on that same row's buyer: the search found it, so
    # the summary must find at least one process.
    if contrato.get("buyer"):
        summary = json.loads(
            await call_chain_step(
                client,
                "get_resumen_compras",
                {"comprador": contrato["buyer"][:60], "year": 2024, "format": "json"},
            )
        )
        if not summary.get("procesos_leidos"):
            raise AssertionError(f"get_resumen_compras found nothing for {contrato['buyer']!r}")


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
