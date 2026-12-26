import asyncio
from collections.abc import Coroutine
from typing import Annotated, Any, Literal

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import CallToolResult

from helpers.ecuador_time import today_ecuador
from helpers.format_out import render_structured
from helpers.geo_proxy import hidden_tools
from helpers.guia import sugerir
from helpers.logging import log_tool
from helpers.result_types import ResultadoBusqueda
from helpers.sources import ckan_client, gobec_client, sercop_client, sgr_client
from helpers.sources.gobec_client import _clean_html
from helpers.tool_meta import READ_ONLY
from tools.search_tramites import _matches_query, _query_words

# Per-source deadline for the fan-out below: gob.ec alone can take 3x60 s on
# a bad day, and one slow source must not hold up the whole unified search.
_SOURCE_TIMEOUT_SECONDS = 20


async def _with_deadline(coro: Coroutine[Any, Any, Any]) -> Any:
    """Await one source; a timeout becomes that section's error like any other."""
    try:
        return await asyncio.wait_for(coro, timeout=_SOURCE_TIMEOUT_SECONDS)
    except TimeoutError:
        return TimeoutError(f"la fuente no respondió en {_SOURCE_TIMEOUT_SECONDS} s")


class _Omitida(Exception):
    """A section this call did not query, with the reason: not a source failure."""


def _motivo(exc: Exception) -> str:
    """The error's message; httpx timeouts have none, so name the type instead."""
    if text := str(exc).strip():
        return text
    name = type(exc).__name__
    return f"la fuente no respondió ({name})" if "Timeout" in name else name


def _seccion_sin_datos(exc: Exception) -> dict[str, str]:
    return {"omitido" if isinstance(exc, _Omitida) else "error": _motivo(exc)}


def _linea_sin_datos(exc: Exception) -> str:
    return f"{'No consultado' if isinstance(exc, _Omitida) else 'Error'}: {_motivo(exc)}"


def _sugerencia(tool: str, text: str) -> str:
    """`text`, which recommends `tool`, or nothing where this server hides it."""
    return "" if tool in hidden_tools() else f" {text}"


_SIGUIENTES = (
    "get_dataset_info",
    "query_resource_data",
    "get_tramite_info",
    "get_regulacion_info",
    "get_contrato_info",
    "search_eventos_riesgo",
)


def register_search_ecuador_tool(mcp: MCPServer) -> None:
    @mcp.tool(
        title="Buscar en todas las fuentes de Ecuador",
        description="Unified first-step search across CKAN datasets, organizations, gob.ec trámites and regulations, public contracts (where this server reaches them) and SGR risk events, a few hits per source. Also names the tool that holds a figure (inflation, jobs, GDP, taxes, companies), which it does not read itself.",
        annotations=READ_ONLY,
    )
    @log_tool
    async def search_ecuador(
        query: str, limit: int = 5, format: Literal["text", "json"] = "text"
    ) -> Annotated[CallToolResult, ResultadoBusqueda]:
        """
        Unified search across Ecuador open data, trámites, regulations, contracts
        and risk events.

        Use this as the first step for broad questions. `herramientas_sugeridas`
        names the tools that hold the figure asked for, with the call to make;
        try those before the hits below them. Then drill down with
        get_dataset_info, query_resource_data, get_tramite_info, get_regulacion_info,
        get_contrato_info or search_eventos_riesgo.

        gob.ec has no text search, so only the first page of trámites and the
        first two of regulations are read here: `cobertura` says how many pages
        were read and whether more remain (`hay_mas`). An empty list with
        `hay_mas` true is not "no results"; use search_tramites or
        search_regulaciones. A section that failed carries `error`, and one
        that was not queried (e.g. SERCOP on a server that cannot reach it)
        carries `omitido`. If every queried source fails the tool errors.

        Args:
            query: Search terms in Spanish (e.g. "salud", "RUC", "medicinas")
            limit: Max results per section (default 5, max 10)
            format: text | json
        """
        query = (query or "").strip()
        if not query:
            raise ToolError("Error: proporciona un query (ej. 'salud', 'pasaporte', 'INEC').")

        limit = min(max(limit, 1), 10)
        # Same words as search_tramites; one-letter ones match nearly everything.
        words = _query_words(query)
        ocultas = hidden_tools()

        async def _datasets() -> dict | Exception:
            try:
                return await ckan_client.search_datasets(query=query, rows=limit)
            except Exception as e:
                return e

        async def _orgs() -> list | Exception:
            try:
                return await ckan_client.list_organizations(query=query, limit=limit)
            except Exception as e:
                return e

        async def _tramites() -> dict | Exception:
            if not words:
                return _Omitida("query demasiado corto para buscar en gob.ec")
            try:
                batch = await gobec_client.search_tramites(page=0)
                return {
                    "resultados": [t for t in batch if _matches_query(t, words)],
                    "paginas_leidas": 1 if batch else 0,
                    # Only an empty page ends the listing, and page 1 is not read.
                    "hay_mas": bool(batch),
                }
            except Exception as e:
                return e

        async def _regulaciones() -> dict | Exception:
            if not words:
                return _Omitida("query demasiado corto para buscar en gob.ec")
            try:
                return await gobec_client.find_regulaciones(query, max_pages=2)
            except Exception as e:
                return e

        async def _contratos() -> dict | Exception:
            if "search_contratos" in ocultas:
                # No copy of this server connects to SERCOP: asking would only
                # hold the whole search until the section deadline.
                return _Omitida("este servidor no tiene acceso a la API de SERCOP")
            if len(query) < 3:
                return _Omitida("SERCOP exige al menos 3 caracteres")
            try:
                return await sercop_client.search_contracts(
                    search=query,
                    year=today_ecuador().year,
                    page=1,
                    fallback_years=2,
                )
            except Exception as e:
                return e

        async def _riesgos() -> dict | Exception:
            try:
                return await sgr_client.list_risk_events(query=query, limit=limit)
            except Exception as e:
                return e

        datasets_r, orgs_r, tramites_r, regs_r, contratos_r, riesgos_r = await asyncio.gather(
            _with_deadline(_datasets()),
            _with_deadline(_orgs()),
            _with_deadline(_tramites()),
            _with_deadline(_regulaciones()),
            _with_deadline(_contratos()),
            _with_deadline(_riesgos()),
        )

        consultadas = {
            nombre: r
            for nombre, r in (
                ("datasets", datasets_r),
                ("organizaciones", orgs_r),
                ("trámites", tramites_r),
                ("regulaciones", regs_r),
                ("contratos", contratos_r),
                ("riesgos", riesgos_r),
            )
            if not isinstance(r, _Omitida)
        }
        if all(isinstance(r, Exception) for r in consultadas.values()):
            detalle = "; ".join(f"{n}: {_motivo(r)}" for n, r in consultadas.items())
            raise ToolError(
                f"Ninguna fuente respondió a la búsqueda de '{query}'; no significa que no "
                f"haya resultados. {detalle}"
            )

        def _trim_datasets(value: dict | Exception) -> dict:
            if isinstance(value, Exception):
                return _seccion_sin_datos(value)
            results = []
            for ds in (value.get("results") or [])[:limit]:
                results.append(
                    {
                        "id": ds.get("id"),
                        "name": ds.get("name"),
                        "title": ds.get("title"),
                        "organization": (ds.get("organization") or {}).get("title"),
                    }
                )
            return {"count": value.get("count", len(results)), "results": results}

        def _trim_contratos(value: dict | Exception) -> dict:
            if isinstance(value, Exception):
                return _seccion_sin_datos(value)
            data = (value.get("data") or [])[:limit]
            return {
                "total": value.get("total", len(data)),
                "year": value.get("_resolved_year"),
                "data": data,
            }

        def _trim_riesgos(value: dict | Exception) -> dict:
            if isinstance(value, Exception):
                return _seccion_sin_datos(value)
            events = []
            for ev in (value.get("events") or [])[:limit]:
                events.append(
                    {
                        "evento": ev.get("Evento"),
                        "estado": ev.get("EstadoDelEvento"),
                        "provincia": ev.get("Provincia"),
                        "canton": ev.get("Canton"),
                        "fecha": ev.get("FechaDelEvento"),
                        "descripcion": (ev.get("DescripcionGeneralDeEvento") or "")[:240],
                    }
                )
            return {"total": value.get("total", len(events)), "events": events}

        sugerencias = sugerir(query)
        payload = {
            "query": query,
            "herramientas_sugeridas": sugerencias,
            "datasets": _trim_datasets(datasets_r),
            "organizations": orgs_r
            if not isinstance(orgs_r, Exception)
            else _seccion_sin_datos(orgs_r),
            "tramites": [
                {
                    "tramite_id": t.get("tramite_id"),
                    "nombre": t.get("nombre"),
                    "codigo": t.get("codigo"),
                }
                for t in tramites_r["resultados"][:limit]
            ]
            if not isinstance(tramites_r, Exception)
            else _seccion_sin_datos(tramites_r),
            "regulaciones": [
                {
                    "regulacion_id": r.get("regulacion_id"),
                    "regulacion": _clean_html(r.get("regulacion", "")).strip('"')[:160],
                    "tipo": r.get("tipo"),
                }
                for r in regs_r["resultados"][:limit]
            ]
            if not isinstance(regs_r, Exception)
            else _seccion_sin_datos(regs_r),
            "contratos": _trim_contratos(contratos_r),
            "riesgos": _trim_riesgos(riesgos_r),
            "cobertura": {
                nombre: {
                    "coincidencias_en_lo_leido": len(r["resultados"]),
                    "paginas_leidas": r["paginas_leidas"],
                    "hay_mas": r["hay_mas"],
                }
                for nombre, r in (("tramites", tramites_r), ("regulaciones", regs_r))
                if not isinstance(r, Exception)
            },
        }

        def gobec_lines(busqueda: dict, tool: str, consejo: str, row: Any) -> list[str]:
            """Matches of one partly read gob.ec listing, and what was not read."""
            found = busqueda["resultados"]
            lines = []
            if found:
                lines.append(
                    f"Coincidencias en lo leído: {len(found)} (mostrando {min(len(found), limit)})"
                )
                for i, item in enumerate(found[:limit], 1):
                    lines += row(i, item)
            elif not busqueda["hay_mas"]:
                lines.append("Sin resultados.")
            if busqueda["hay_mas"]:
                lines.append(
                    f"{'' if found else 'Sin coincidencias en lo leído. '}"
                    f"Búsqueda parcial: solo se leyó hasta la página "
                    f"{busqueda['paginas_leidas']} del listado y hay más."
                    f"{_sugerencia(tool, consejo)}"
                )
            return lines

        def to_text(_: dict) -> str:
            parts = [f"Búsqueda unificada en Ecuador para: '{query}'", ""]
            if sugerencias:
                parts.append("=== Dónde está el dato ===")
                for s in sugerencias:
                    parts.append(f"- {s['tema']}: {s['llamada']}")
                    if s.get("nota"):
                        parts.append(f"   {s['nota']}")
                parts.append("")

            parts.append("=== Datasets (datos abiertos) ===")
            if isinstance(datasets_r, Exception):
                parts.append(_linea_sin_datos(datasets_r))
            else:
                results = datasets_r.get("results") or []
                count = datasets_r.get("count", len(results))
                if not results:
                    parts.append("Sin resultados.")
                else:
                    parts.append(f"Encontrados: {count} (mostrando {len(results)})")
                    for i, ds in enumerate(results, 1):
                        title = ds.get("title") or ds.get("name", "Sin título")
                        name = ds.get("name") or ds.get("id", "")
                        org = (ds.get("organization") or {}).get("title", "")
                        parts.append(f"{i}. {title}")
                        parts.append(f"   ID: {name}")
                        if org:
                            parts.append(f"   Org: {org}")
            parts.append("")

            parts.append("=== Instituciones publicadoras (CKAN) ===")
            if isinstance(orgs_r, Exception):
                parts.append(_linea_sin_datos(orgs_r))
            elif not orgs_r:
                parts.append("Sin resultados.")
            else:
                for i, org in enumerate(orgs_r[:limit], 1):
                    title = org.get("title") or org.get("display_name") or org.get("name")
                    name = org.get("name", "")
                    parts.append(f"{i}. {title} (ID: {name})")
            parts.append("")

            parts.append("=== Trámites (gob.ec) ===")
            if isinstance(tramites_r, Exception):
                parts.append(_linea_sin_datos(tramites_r))
            else:
                parts += gobec_lines(
                    tramites_r,
                    "search_tramites",
                    "Prueba search_tramites con institution_id.",
                    lambda i, t: [
                        f"{i}. {t.get('nombre', 'Sin nombre')}",
                        f"   ID: {t.get('tramite_id', '?')}",
                    ],
                )
            parts.append("")

            parts.append("=== Regulaciones (gob.ec) ===")
            if isinstance(regs_r, Exception):
                parts.append(_linea_sin_datos(regs_r))
            else:
                parts += gobec_lines(
                    regs_r,
                    "search_regulaciones",
                    "Prueba search_regulaciones.",
                    lambda i, reg: [
                        f"{i}. " + _clean_html(reg.get("regulacion", "Sin título")).strip('"'),
                        f"   ID: {reg.get('regulacion_id', '?')}",
                    ],
                )
            parts.append("")

            parts.append("=== Contratos públicos (SERCOP/OCDS) ===")
            if isinstance(contratos_r, Exception):
                parts.append(
                    f"{_linea_sin_datos(contratos_r).rstrip('.')}."
                    + _sugerencia("search_contratos", "Prueba search_contratos.")
                )
            else:
                data = contratos_r.get("data") or []
                total = contratos_r.get("total", len(data))
                if not data:
                    actual = today_ecuador().year
                    parts.append(
                        f"Sin resultados entre {actual - 2} y {actual}. "
                        "Prueba search_contratos con otro year."
                    )
                else:
                    parts.append(
                        f"Encontrados: {total} en {contratos_r.get('_resolved_year', '?')} "
                        f"(mostrando {min(len(data), limit)})"
                    )
                    for i, item in enumerate(data[:limit], 1):
                        parts.append(f"{i}. {item.get('title') or item.get('ocid')}")
                        if item.get("ocid"):
                            parts.append(f"   OCID: {item['ocid']}")
                        if comprador := sercop_client.row_buyer(item):
                            parts.append(f"   Comprador: {comprador}")
                        if proveedor := sercop_client.row_supplier(item):
                            parts.append(f"   Proveedor: {proveedor}")
                        if (monto := sercop_client.row_amount(item)) is not None:
                            parts.append(f"   Monto (adjudicado o estimado): USD {monto:,.2f}")
            parts.append("")

            parts.append("=== Eventos de riesgo (SGR COE) ===")
            if isinstance(riesgos_r, Exception):
                parts.append(_linea_sin_datos(riesgos_r))
            else:
                events = riesgos_r.get("events") or []
                total = riesgos_r.get("total", len(events))
                if not events:
                    parts.append(
                        "Sin coincidencias."
                        + _sugerencia("search_eventos_riesgo", "Prueba search_eventos_riesgo.")
                    )
                else:
                    parts.append(f"Coincidencias: {total} (mostrando {len(events)})")
                    for i, ev in enumerate(events, 1):
                        parts.append(
                            f"{i}. {ev.get('Evento', 'Evento')} — "
                            f"{ev.get('Provincia', '?')}/{ev.get('Canton', '?')} "
                            f"({ev.get('EstadoDelEvento', '?')})"
                        )
            parts.append("")
            siguientes = [t for t in _SIGUIENTES if t not in ocultas]
            if siguientes:
                parts.append(f"Siguiente paso: {' / '.join(siguientes)}.")
            return "\n".join(parts)

        return render_structured(payload, format, text_builder=to_text)
