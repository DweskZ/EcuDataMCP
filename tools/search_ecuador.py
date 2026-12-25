import asyncio
from collections.abc import Coroutine
from functools import partial
from typing import Annotated, Any, Literal

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import CallToolResult

from helpers.ecuador_time import today_ecuador
from helpers.format_out import render_structured
from helpers.logging import log_tool
from helpers.result_types import ResultadoBusqueda
from helpers.sources import ckan_client, gobec_client, sercop_client, sgr_client
from helpers.sources.gobec_client import _clean_html
from helpers.text_utils import strip_accents
from helpers.tool_meta import READ_ONLY

_strip_accents = partial(strip_accents, lower=False)

# Per-source deadline for the fan-out below: gob.ec alone can take 3x60 s on
# a bad day, and one slow source must not hold up the whole unified search.
_SOURCE_TIMEOUT_SECONDS = 20


async def _with_deadline(coro: Coroutine[Any, Any, Any]) -> Any:
    """Await one source; a timeout becomes that section's error like any other."""
    try:
        return await asyncio.wait_for(coro, timeout=_SOURCE_TIMEOUT_SECONDS)
    except TimeoutError:
        return TimeoutError(f"la fuente no respondió en {_SOURCE_TIMEOUT_SECONDS} s")


def register_search_ecuador_tool(mcp: MCPServer) -> None:
    @mcp.tool(
        title="Buscar en todas las fuentes de Ecuador",
        description="Unified first-step search across CKAN datasets, organizations, gob.ec trámites and regulations, SERCOP contracts and SGR risk events, a few hits per source. Drill down with the source-specific get_* tools; for CKAN datasets alone use search_datasets.",
        annotations=READ_ONLY,
    )
    @log_tool
    async def search_ecuador(
        query: str, limit: int = 5, format: Literal["text", "json"] = "text"
    ) -> Annotated[CallToolResult, ResultadoBusqueda]:
        """
        Unified search across Ecuador open data, trámites, regulations, contracts
        and risk events.

        Use this as the first step for broad questions. Then drill down with
        get_dataset_info, query_resource_data, get_tramite_info, get_regulacion_info,
        get_contrato_info or search_eventos_riesgo.

        Args:
            query: Search terms in Spanish (e.g. "salud", "RUC", "medicinas")
            limit: Max results per section (default 5, max 10)
            format: text | json
        """
        query = (query or "").strip()
        if not query:
            raise ToolError("Error: proporciona un query (ej. 'salud', 'pasaporte', 'INEC').")

        limit = min(max(limit, 1), 10)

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

        async def _tramites() -> list | Exception:
            try:
                words = [_strip_accents(w.lower()) for w in query.split() if len(w) >= 2]
                batch = await gobec_client.search_tramites(page=0)
                if not words:
                    return batch[:limit]

                def matches(t: dict) -> bool:
                    blob = _strip_accents(
                        f"{t.get('nombre', '')} {t.get('codigo', '')} "
                        f"{t.get('descripcion', '')}".lower()
                    )
                    return all(w in blob for w in words)

                return [t for t in batch if matches(t)][:limit]
            except Exception as e:
                return e

        async def _regulaciones() -> list | Exception:
            try:
                busqueda = await gobec_client.find_regulaciones(query, max_pages=2)
                return busqueda["resultados"]
            except Exception as e:
                return e

        async def _contratos() -> dict | Exception:
            if len(query) < 3:
                return ValueError("query corto para SERCOP")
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

        def _trim_datasets(value: dict | Exception) -> dict:
            if isinstance(value, Exception):
                return {"error": str(value)}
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
                return {"error": str(value)}
            data = (value.get("data") or [])[:limit]
            return {
                "total": value.get("total", len(data)),
                "year": value.get("_resolved_year"),
                "data": data,
            }

        def _trim_riesgos(value: dict | Exception) -> dict:
            if isinstance(value, Exception):
                return {"error": str(value)}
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

        payload = {
            "query": query,
            "datasets": _trim_datasets(datasets_r),
            "organizations": orgs_r
            if not isinstance(orgs_r, Exception)
            else {"error": str(orgs_r)},
            "tramites": [
                {
                    "tramite_id": t.get("tramite_id"),
                    "nombre": t.get("nombre"),
                    "codigo": t.get("codigo"),
                }
                for t in (tramites_r if not isinstance(tramites_r, Exception) else [])
            ]
            if not isinstance(tramites_r, Exception)
            else {"error": str(tramites_r)},
            "regulaciones": [
                {
                    "regulacion_id": r.get("regulacion_id"),
                    "regulacion": _clean_html(r.get("regulacion", "")).strip('"')[:160],
                    "tipo": r.get("tipo"),
                }
                for r in (regs_r if not isinstance(regs_r, Exception) else [])[:limit]
            ]
            if not isinstance(regs_r, Exception)
            else {"error": str(regs_r)},
            "contratos": _trim_contratos(contratos_r),
            "riesgos": _trim_riesgos(riesgos_r),
        }

        def to_text(_: dict) -> str:
            parts = [f"Búsqueda unificada en Ecuador para: '{query}'", ""]

            parts.append("=== Datasets (datos abiertos) ===")
            if isinstance(datasets_r, Exception):
                parts.append(f"Error: {datasets_r}")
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
                parts.append(f"Error: {orgs_r}")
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
                parts.append(f"Error: {tramites_r}")
            elif not tramites_r:
                parts.append(
                    "Sin resultados en la primera página. "
                    "Prueba search_tramites con institution_id."
                )
            else:
                for i, t in enumerate(tramites_r, 1):
                    parts.append(f"{i}. {t.get('nombre', 'Sin nombre')}")
                    parts.append(f"   ID: {t.get('tramite_id', '?')}")
            parts.append("")

            parts.append("=== Regulaciones (gob.ec) ===")
            if isinstance(regs_r, Exception):
                parts.append(f"Error: {regs_r}")
            elif not regs_r:
                parts.append("Sin resultados. Prueba search_regulaciones.")
            else:
                for i, reg in enumerate(regs_r[:limit], 1):
                    title = _clean_html(reg.get("regulacion", "Sin título")).strip('"')
                    parts.append(f"{i}. {title}")
                    parts.append(f"   ID: {reg.get('regulacion_id', '?')}")
            parts.append("")

            parts.append("=== Contratos públicos (SERCOP/OCDS) ===")
            if isinstance(contratos_r, Exception):
                parts.append(
                    f"No disponible ahora: {contratos_r}. "
                    "Usa search_contratos (la API a veces rate-limita)."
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
                parts.append(f"No disponible ahora: {riesgos_r}")
            else:
                events = riesgos_r.get("events") or []
                total = riesgos_r.get("total", len(events))
                if not events:
                    parts.append("Sin coincidencias. Prueba search_eventos_riesgo.")
                else:
                    parts.append(f"Coincidencias: {total} (mostrando {len(events)})")
                    for i, ev in enumerate(events, 1):
                        parts.append(
                            f"{i}. {ev.get('Evento', 'Evento')} — "
                            f"{ev.get('Provincia', '?')}/{ev.get('Canton', '?')} "
                            f"({ev.get('EstadoDelEvento', '?')})"
                        )
            parts.append("")
            parts.append(
                "Siguiente paso: get_dataset_info / query_resource_data / "
                "get_tramite_info / get_regulacion_info / get_contrato_info / "
                "search_eventos_riesgo."
            )
            return "\n".join(parts)

        return render_structured(payload, format, text_builder=to_text)
