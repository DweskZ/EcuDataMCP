import asyncio
import logging
import sqlite3
from datetime import date
from typing import Annotated, Any, Literal

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import CallToolResult

from helpers.ecuador_time import today_ecuador
from helpers.env_config import get_base_url
from helpers.format_out import render_structured
from helpers.logging import MAIN_LOGGER_NAME, log_tool
from helpers.result_types import ResultadoTabla
from helpers.sources import sercop_bulk, sercop_client
from helpers.sources.sercop_client import SUMMARY_MAX_PAGES, SercopRateLimitError
from helpers.tool_errors import tool_errors
from helpers.tool_meta import READ_ONLY

logger = logging.getLogger(MAIN_LOGGER_NAME)

_BULK_NOTE = (
    "Totales de todos los procesos del comprador en el archivo anual, no de SERCOP en vivo. "
    "El registro de Open Contracting no recolecta todos los meses: ver cobertura. "
    "monto_total suma solo el valor adjudicado (awards); un proceso sin adjudicación se cuenta "
    "pero no suma, y la fuente no distingue los desiertos o cancelados. Las órdenes de catálogo "
    "electrónico incluyen IVA; en los demás procedimientos la fuente no lo indica. "
    "El presupuesto falta en todo el catálogo y en cerca de la mitad de los demás procesos, "
    "así que no es comparable con lo adjudicado. El año y el "
    "mes son los de la fecha del proceso, no los de la adjudicación. Los compradores se agrupan "
    "por RUC."
)
_STREAM_LABELS = {
    "procedimientos": "procedimientos",
    "catalogo_electronico": "órdenes de catálogo electrónico",
}


def _usd(value: float | None) -> str:
    return "sin monto" if value is None else f"USD {value:,.2f}"


def _from_bulk(comprador: str, year: int, desde: str, hasta: str) -> dict[str, Any] | None:
    try:
        return sercop_bulk.summarize_buyer(comprador, year, desde, hasta)
    except sqlite3.Error as exc:
        # The database is optional: an unreadable one means the live search.
        logger.warning("SERCOP: base anual %s ilegible, se usa la API: %s", year, exc)
        return None


def _bulk_lines(p: dict[str, Any]) -> list[str]:
    lines = [
        (
            f"Fuente: archivo OCDS {p['year']} del registro de Open Contracting, actualizado el "
            f"{p['archivo_actualizado']}; último proceso del {p['ultimo_proceso']}."
        ),
        f"Procesos en el archivo: {p['procesos_leidos']}",
        f"Monto adjudicado: {_usd(p['monto_total'])} ({p['procesos_con_monto']} procesos con monto)",
    ]
    for key, label in _STREAM_LABELS.items():
        gaps = p["cobertura"][key]
        for field, what in (
            ("meses_sin_datos", "no trae datos de"),
            ("meses_con_muy_pocos", "casi no trae datos de"),
        ):
            if gaps[field]:
                months = ", ".join(map(str, gaps[field]))
                lines.append(f"⚠ PARCIAL: el archivo {what} {label} en los meses {months}.")
    if p["archivo_actualizado"][:4] == str(p["year"]):
        lines.append("⚠ PARCIAL: el año no había terminado cuando se publicó el archivo.")
    return lines


def _live_lines(p: dict[str, Any]) -> list[str]:
    return [
        f"Procesos leídos: {p['procesos_leidos']} de {p['total_en_fuente']}"
        + (
            f" (PARCIAL: faltan procesos; máximo {SUMMARY_MAX_PAGES * 10}, "
            "repite la consulta más tarde)"
            if p["parcial"]
            else ""
        ),
        f"Monto total: {_usd(p['monto_total'])} ({p['procesos_con_monto']} procesos con monto)",
    ]


def register_get_resumen_compras_tool(mcp: MCPServer) -> None:
    @mcp.tool(
        title="Resumir las compras públicas de una institución (SERCOP)",
        description=(
            "Summarize one buyer's SERCOP procurement in a year: process count, "
            "total amount, by type and month, top suppliers and largest processes. Reads up "
            "to 300 processes, or a prebuilt yearly file if installed; says when partial."
        ),
        annotations=READ_ONLY,
    )
    @log_tool
    async def get_resumen_compras(
        comprador: str,
        year: int = 0,
        query: str = "",
        desde: str = "",
        hasta: str = "",
        format: Literal["text", "json"] = "text",
    ) -> Annotated[CallToolResult, ResultadoTabla]:
        """
        Summarize the public procurement of one buyer (institution) in a year,
        from SERCOP's OCDS open data.

        Pages through the same search search_contratos uses, filtered by
        buyer, and totals what it reads: number of processes, total amount
        (the OCDS `amount`, awarded or estimated value) and budget, split by
        procedure type, by month and by supplier, plus first and last dates.
        `comprador` is a keyword, so several institutions can match ("agua"
        matches every water utility); each is summarized on its own, largest
        first, top 10. `procesos_mayores` holds the five with the largest
        budget or amount. IESS, EPMAPS, EPMMOP and CELEC are searched by their
        registered name; for any other, use the name rather than the acronym.

        Limits: reads at most 300 processes (30 pages); past that the summary
        is marked `parcial` with `total_en_fuente`. SERCOP returns a different
        sample of rows for the same page on every call, so the pages are swept
        repeatedly and de-duplicated by OCID; `parcial` is true unless as many
        distinct processes as `total_en_fuente` were collected (a rate-limited
        or slow source can leave it short; `solicitudes` counts the calls).
        Processes without an amount are counted but add nothing
        (`procesos_con_monto`). Supplier names are only present on some search
        rows. A page that fails is listed in `paginas_fallidas`. For one
        process's full record use get_contrato_info(ocid).

        If this server has the year's prebuilt database (made by hand with
        scripts/build_sercop_db.py from the Open Contracting registry's OCDS
        bulk file) and `query` is empty, the summary comes from it instead
        (`origen: archivo_anual`): every process in the file, no 300 cap,
        buyers grouped by RUC (a 13-digit RUC also works as `comprador`),
        awarded amounts only. It is as old as
        `archivo_actualizado`, and the file misses whole months in some years,
        listed in `cobertura` and marked `parcial`.

        Args:
            comprador: Buyer/institution keyword, min 3 chars (e.g. "Municipio de Quito", "IESS").
            year: Year of the processes (2015-current). 0 = current year.
            query: Optional topic keyword (min 3 chars) to narrow the processes.
            desde: First process date, YYYY-MM-DD, inside `year`.
            hasta: Last process date, YYYY-MM-DD, inside `year`.
            format: text | json
        """
        comprador = (comprador or "").strip()
        if len(comprador) < 3:
            raise ToolError("Error: comprador debe tener al menos 3 caracteres.")
        query = (query or "").strip()
        if query and len(query) < 3:
            raise ToolError("Error: query debe tener al menos 3 caracteres o ir vacío.")
        try:
            fechas = [date.fromisoformat(f) for f in (desde, hasta) if f]
        except ValueError:
            raise ToolError("Error: desde y hasta van como AAAA-MM-DD.") from None
        if year <= 0:
            year = fechas[0].year if fechas else today_ecuador().year
        if any(f.year != year for f in fechas):
            raise ToolError(
                f"Error: desde y hasta deben estar en {year}; consulta cada año aparte."
            )
        if year < 2015:
            raise ToolError("Error: SERCOP publica datos OCDS desde 2015.")

        # The yearly file holds no descriptions, so a topic needs the live search.
        result = (
            None if query else await asyncio.to_thread(_from_bulk, comprador, year, desde, hasta)
        )
        bulk = result is not None
        if result is None:
            with tool_errors(
                "Error al resumir las compras en SERCOP",
                raw=(ValueError,),
                labels={SercopRateLimitError: "SERCOP ocupado"},
                suffix=".",
            ):
                result = await sercop_client.summarize_buyer(
                    comprador, year, query=query, desde=desde, hasta=hasta
                )

        site = get_base_url("sercop_site").rstrip("/")
        payload = {
            **result,
            "source": "SERCOP — Datos Abiertos de Compras Públicas (OCDS)"
            + (", archivo anual del registro de Open Contracting (CC BY 3.0 EC)" if bulk else ""),
            "url_fuente": sercop_bulk.PUBLICATION_URL if bulk else f"{site}/procedimientos",
            "nota": _BULK_NOTE
            if bulk
            else (
                "Montos según el campo amount de la búsqueda OCDS (valor adjudicado o "
                "estimado; el valor adjudicado tiene prioridad sobre el estimado, y el "
                "presupuesto se suma aparte); los procesos sin monto se cuentan pero no suman. "
                "La fuente devuelve filas distintas para la misma página, así que se "
                "deduplica por OCID; si faltan procesos el resultado es parcial."
            ),
        }

        def to_text(p: dict) -> str:
            parts = [
                f"Compras públicas (SERCOP) — comprador '{p['comprador']}' — {p['year']}"
                + (f", del {p['desde'] or 'inicio'} al {p['hasta'] or 'final'}" if fechas else ""),
                *(_bulk_lines(p) if bulk else _live_lines(p)),
            ]
            if p["paginas_fallidas"]:
                parts.append(f"⚠ Páginas que fallaron: {p['paginas_fallidas']}")
            if not p["compradores"]:
                parts.append(
                    "\nNo hay procesos de ese comprador en esas fechas."
                    if fechas and not p.get("sugerencias")
                    else "\nNingún comprador del archivo coincide con ese nombre o RUC."
                    if bulk
                    else "\nNo se encontraron procesos para ese comprador y año."
                )
                if p.get("sugerencias"):
                    parts.append("Compradores con nombre parecido:")
                    parts += [f"- {s['comprador']} (RUC {s['ruc']})" for s in p["sugerencias"]]
                return "\n".join(parts)
            for c in p["compradores"]:
                parts.append("")
                parts.append(f"■ {c['comprador']}" + (f" (RUC {c['ruc']})" if bulk else ""))
                if c.get("otros_nombres"):
                    parts.append(f"  También figura como: {'; '.join(c['otros_nombres'])}")
                parts.append(
                    f"  {c['procesos']} procesos · {_usd(c['monto_total'])} · "
                    f"presupuesto {_usd(c['presupuesto_total'])} · "
                    f"{c['primera_fecha'] or '?'} a {c['ultima_fecha'] or '?'}"
                )
                for t in c["por_tipo"][:5]:
                    parts.append(f"  - {t['tipo']}: {t['procesos']} · {_usd(t['monto'])}")
                if c["proveedores"]:
                    top = ", ".join(
                        f"{s['proveedor']} ({_usd(s['monto'])})" for s in c["proveedores"][:5]
                    )
                    parts.append(f"  Proveedores principales: {top}")
                if c["procesos_mayores"]:
                    parts.append("  Procesos mayores:")
                for m in c["procesos_mayores"]:
                    parts.append(
                        f"  - {m['fecha'][:10]} · {m['ocid']} · {m['tipo']} · presupuesto "
                        f"{_usd(m['presupuesto'])} · adjudicado o estimado {_usd(m['monto'])}"
                        + (f" · {m['descripcion']}" if m.get("descripcion") else "")
                    )
            if p["otros_compradores"]:
                parts.append(
                    f"\n… y {p['otros_compradores']} compradores más"
                    + ("; precisa el nombre o usa el RUC." if bulk else " (ver format=json).")
                )
            if bulk:
                parts.append(f"\n{p['nota']}")
            parts.append(
                "\nTip: search_contratos lista los procesos; get_contrato_info(ocid) da el expediente."
            )
            return "\n".join(parts)

        return render_structured(payload, format, text_builder=to_text)
