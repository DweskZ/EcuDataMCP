"""Snapshot the figures shown on the site's "Ecuador en datos" page.

Calls the same MCP tools an assistant would, in-process (no server), and
writes ``web/data/datos.json``. The page is static: ``build.py`` turns this
file into cards and charts, so nobody needs an AI or a running server to see
the numbers.

Usage (from the repo root, with the project environment)::

    uv run python web/scripts/snapshot_datos.py [--previous FILE]

Every item (one series, one city, one distributor...) is fetched on its own.
When a call fails, that item keeps its previous version, with its own
``consultado`` date, so the page never shows a number newer than what was
really fetched. ``--previous`` defaults to the output file; the Pages
workflow passes the copy published on the live site. An item that copy does not
have yet comes from the one committed in the repository, so a new item is not
blank if its source is down the first day.

Exit code: 0 when at least one item was refreshed, 3 when none was.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import subprocess
import sys
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import snapshot_economia
import snapshot_provincias

WEB = Path(__file__).resolve().parents[1]
ROOT = WEB.parent
OUT_PATH = WEB / "data" / "datos.json"
CALL_TIMEOUT = 120  # seconds per tool call

BCE_FILES = "https://contenido.bce.fin.ec/wp-content/uploads/ESTADISTICAS-ECONOMICAS/indicadores/"
CENACE_URL = "https://www.cenace.gob.ec/info-operativa/InformacionOperativa.htm"

Caller = Callable[..., Awaitable[dict]]

# BCE series: (item id, archivo, codigo, number of latest points). The labels
# and units shown on the page live in build.py, per language.
BCE_SERIES = {
    "economia": [
        ("riesgo_pais", "datos_formulario.json", "1", 90),
    ],
    "petroleo": [
        ("produccion", "datos_hid.json", "val_var5", 90),
        ("wti", "datos_diarios.json", "6", 90),
    ],
}

# INAMHI publishes forecasts for a handful of localities (on 2026-12-19, only
# Coast and Galapagos ones); get_tiempo_inamhi returns the nearest of them, so
# these cantons are ones that have their own forecast.
CITIES = [("Guayaquil", "Guayas"), ("Esmeraldas", "Esmeraldas"), ("Santa Cruz", "Galápagos")]


def now_utc() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat()


def to_float(value: Any) -> float:
    """BCE values come as numbers or as space-padded strings."""
    return float(str(value).strip())


def make_caller() -> Caller:
    """Call the real tool functions in-process (no server, no transport)."""
    sys.path.insert(0, str(ROOT))
    from mcp.server.mcpserver import MCPServer

    from tools import register_tools

    server = MCPServer("snapshot-datos")
    register_tools(server)

    async def call(name: str, **args: Any) -> dict:
        result = await asyncio.wait_for(
            server.call_tool(name, {**args, "format": "json"}), CALL_TIMEOUT
        )
        if getattr(result, "isError", False):
            text = result.content[0].text if result.content else ""
            raise RuntimeError(f"{name}: {text[:200]}")
        structured = getattr(result, "structured_content", None)
        if not isinstance(structured, dict):
            raise TypeError(f"{name} returned no structured content")
        return structured

    return call


# Each fetch_* returns one item: the values, the call that produced them and
# the source link. An exception means "keep the previous version".


async def fetch_bce(call: Caller, archivo: str, codigo: str, n: int) -> dict:
    args = {"archivo": archivo, "codigo": codigo, "ultimos_n": n}
    data = await call("get_bce_indicador_diario", **args)
    puntos = [[row["fecha"], to_float(row["valor"])] for row in data["datos"]]
    if not puntos:
        raise RuntimeError(f"BCE {archivo}/{codigo} returned no points")
    return {
        "indicador": data["indicador"],
        "unidad": data["unidad"],
        "periodicidad": data["periodicidad"],
        "puntos": puntos,
        "llamada": {"tool": "get_bce_indicador_diario", "args": args},
        "url": BCE_FILES + archivo,
    }


async def fetch_cenace(call: Caller, tablero: str) -> dict:
    data = await call("get_cenace_tablero", tablero=tablero)
    resumen = data["resumen"]
    return {
        "periodo": data["periodo"],
        "total": resumen["PRODUCCIÓN TOTAL"],
        "hidraulica": resumen["HIDRÁULICA"],
        "termica": resumen["TÉRMICA"],
        "no_convencional": resumen["R. NO CONVENCIONAL"],
        "importacion": resumen["IMPORTACIÓN"],
        "exportacion": resumen["EXPORTACIÓN"],
        "llamada": {"tool": "get_cenace_tablero", "args": {"tablero": tablero}},
        "url": CENACE_URL,
    }


async def fetch_eeasa(call: Caller) -> dict:
    args = {"distribuidora": "eeasa", "archivo": "vigentes"}
    data = await call("get_cortes_horarios", **args)
    avisos = [
        {
            "fecha": row["fecha_texto"],
            "horario": ", ".join(row["horario"]),
            "lugar": row["sectores"],
        }
        for row in data["filas"]
    ]
    return {
        "avisos": avisos,
        "llamada": {"tool": "get_cortes_horarios", "args": args},
        "url": data["url"],
    }


async def fetch_cortes_lista(call: Caller, distribuidora: str, n: int) -> dict:
    """Latest notices of a distributor that publishes one post per job."""
    data = await call("search_cortes", distribuidora=distribuidora)
    avisos = [
        {"fecha": a["fecha"], "titulo": a["titulo"], "url": a["url"]} for a in data["archivos"][:n]
    ]
    return {
        "avisos": avisos,
        "llamada": {"tool": "search_cortes", "args": {"distribuidora": distribuidora}},
        "url": avisos[0]["url"] if avisos else "",
    }


async def fetch_sismos(call: Caller) -> dict:
    args = {"dias": 30, "limit": 100}  # 100 is the most the tool returns
    data = await call("search_sismos", **args)
    eventos = [
        {
            "id": e["id"],
            "magnitud": e["magnitud"],
            "profundidad_km": e["profundidad_km"],
            "latitud": e["latitud"],
            "longitud": e["longitud"],
            "hora_local": e["tiempo_local"],
            "lugar": e["localizacion"],
        }
        for e in data["events"]
    ]
    return {
        # Events in the period; `eventos` holds only the latest 100 of them.
        "total": data["total"],
        # Set when the feed does not reach back 30 days, so the page says so.
        "cobertura_desde": data["feed_desde"][:10] if data.get("aviso") else None,
        "eventos": eventos,
        "llamada": {"tool": "search_sismos", "args": args},
        "url": data["url_fuente"],
    }


async def fetch_clima(call: Caller, canton: str, provincia: str) -> dict:
    args = {"canton": canton, "provincia": provincia}
    data = await call("get_tiempo_inamhi", **args)
    pronostico = data["pronostico"]
    # The page draws both temperatures: without one, keep the previous forecast.
    if pronostico["temp_min_c"] is None or pronostico["temp_max_c"] is None:
        raise ValueError(f"INAMHI no publicó las temperaturas de {canton}")
    return {
        "localidad": pronostico["localidad"],
        "fecha": pronostico["fecha"],
        "temp_min_c": pronostico["temp_min_c"],
        "temp_max_c": pronostico["temp_max_c"],
        "periodos": pronostico["periodos"],
        "llamada": {"tool": "get_tiempo_inamhi", "args": args},
        "url": data["url_fuente"],
    }


def plan_items(call: Caller) -> dict[str, dict[str, Callable[[], Awaitable[dict]]]]:
    """Every card and its items, as zero-argument coroutine factories."""
    cards: dict[str, dict[str, Callable[[], Awaitable[dict]]]] = {}
    for card, series in BCE_SERIES.items():
        cards[card] = {
            item: (lambda a=archivo, c=codigo, n=n: fetch_bce(call, a, c, n))
            for item, archivo, codigo, n in series
        }
    cards["electricidad"] = {
        "ayer": lambda: fetch_cenace(call, "operativa_diaria"),
        "anio": lambda: fetch_cenace(call, "acumulada_anual"),
    }
    cards["cortes"] = {
        "eeasa": lambda: fetch_eeasa(call),
        "emelnorte": lambda: fetch_cortes_lista(call, "emelnorte", 4),
        "elecgalapagos": lambda: fetch_cortes_lista(call, "elecgalapagos", 3),
    }
    cards["sismos"] = {"ultimos_30_dias": lambda: fetch_sismos(call)}
    cards["clima"] = {
        canton.lower(): (lambda c=canton, p=provincia: fetch_clima(call, c, p))
        for canton, provincia in CITIES
    }
    cards["monitor"] = snapshot_economia.plan(call)
    cards["provincias"] = snapshot_provincias.plan(call)
    return cards


def goes_back(new: dict, old: dict | None) -> bool:
    """A source that serves an old file must not replace newer figures."""
    if not old or not new.get("puntos") or not old.get("puntos"):
        return False
    return new["puntos"][-1][0] < old["puntos"][-1][0]


async def snapshot(call: Caller, previous: dict) -> tuple[dict, list[str], int]:
    """Fetch every item; a failed one keeps its previous version."""
    plan = plan_items(call)
    keys = [(card, item) for card, items in plan.items() for item in items]
    results = await asyncio.gather(
        *(plan[card][item]() for card, item in keys), return_exceptions=True
    )

    cards: dict[str, dict[str, Any]] = {card: {} for card in plan}
    warnings: list[str] = []
    refreshed = 0
    old_cards = previous.get("cards", {})
    for (card, item), result in zip(keys, results, strict=True):
        old = old_cards.get(card, {}).get(item)
        if not isinstance(result, BaseException) and goes_back(result, old):
            result = ValueError(f"ends before the saved one ({result['puntos'][-1][0]})")
        if isinstance(result, BaseException):
            if old is not None:
                cards[card][item] = old
            warnings.append(f"{card}/{item}: {result}")
            continue
        cards[card][item] = {**result, "consultado": now_utc()}
        refreshed += 1

    return {"generado": now_utc(), "cards": cards}, warnings, refreshed


def committed() -> dict:
    """The snapshot in the last commit: the workflow replaces the file itself."""
    path = OUT_PATH.relative_to(ROOT).as_posix()
    found = subprocess.run(
        ["git", "show", f"HEAD:{path}"], cwd=ROOT, capture_output=True, check=False
    )
    return json.loads(found.stdout) if found.returncode == 0 else {}


def with_new_items(previous: dict, saved: dict) -> dict:
    """The previous snapshot, plus the saved items it does not have."""
    old = previous.get("cards", {})
    new = saved.get("cards", {})
    return {"cards": {card: {**new.get(card, {}), **old.get(card, {})} for card in {*new, *old}}}


def main(argv: list[str] | None = None, call: Caller | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--previous", type=Path, default=OUT_PATH, help="last good snapshot")
    ap.add_argument("--out", type=Path, default=OUT_PATH)
    args = ap.parse_args(argv)

    previous = {}
    if args.previous.exists():
        previous = json.loads(args.previous.read_text(encoding="utf-8"))

    previous = with_new_items(previous, committed())
    data, warnings, refreshed = asyncio.run(snapshot(call or make_caller(), previous))
    args.out.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")

    print(f"Refreshed {refreshed} item(s); {len(warnings)} failed -> {args.out}")
    for w in warnings:
        print(f"  kept previous: {w}")
    return 0 if refreshed else 3


if __name__ == "__main__":
    sys.exit(main())
