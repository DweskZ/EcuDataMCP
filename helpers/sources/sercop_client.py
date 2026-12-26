"""Client for SERCOP Open Contracting (OCDS) public API."""

from __future__ import annotations

import asyncio
import logging
import time
from datetime import datetime
from typing import Any

import httpx

from helpers import env_config
from helpers.acronyms import buyer_name
from helpers.cache import TtlCache, sercop_search_cache
from helpers.ecuador_time import ECUADOR_TZ
from helpers.http_client import RateLimitedError, get_with_retry, new_client
from helpers.logging import MAIN_LOGGER_NAME
from helpers.timeout_retry import SLOW_HOST_TIMEOUT

# Ecuador mainland is UTC-5 year-round (no DST); UTC would flip the default
# year at 19:00 local time on 31 Dec.
_ECUADOR_TZ = ECUADOR_TZ

logger = logging.getLogger(MAIN_LOGGER_NAME)

_MAX_RETRIES = 4
_negative_cache = TtlCache(ttl_seconds=90.0, max_entries=64)


class SercopResponseError(RuntimeError):
    """SERCOP returned an unexpected response instead of usable API data."""


class SercopRateLimitError(RateLimitedError):
    """Raised when SERCOP keeps returning HTTP 429 after retries."""

    def __init__(self, message: str, seconds_left: float = 0.0) -> None:
        RuntimeError.__init__(self, message)
        self.host = "datosabiertos.compraspublicas.gob.ec"
        self.seconds_left = seconds_left


def _sercop_url(path: str) -> str:
    return f"{env_config.get_base_url('sercop')}{path.lstrip('/')}"


async def _get_json(
    url: str,
    params: dict[str, Any] | None = None,
    session: httpx.AsyncClient | None = None,
) -> Any:
    own = session is None
    if own:
        # The OCDS search took 24-45 s from Quito on 2026-12-14, past the default
        # 30 s read budget: every attempt timed out and the tool failed after
        # about two minutes of retries.
        session = new_client(
            url,
            headers={"Accept": "application/json"},
            timeout=SLOW_HOST_TIMEOUT,
        )
    assert session is not None
    try:
        # Names only: a search or supplier can be a RUC.
        logger.debug("SERCOP GET %s params=%s", url, sorted(params or {}))
        try:
            resp = await get_with_retry(session, url, params=params, attempts=_MAX_RETRIES)
        except RateLimitedError as exc:
            raise SercopRateLimitError(
                "SERCOP limitó las consultas (HTTP 429) tras varios reintentos. "
                f"Espera ~{exc.seconds_left:.0f} s o usa un year/query distinto.",
                exc.seconds_left,
            ) from exc
        except httpx.TransportError as exc:
            logger.error("SERCOP request failed for %s: %s", url, exc)
            # A bare ConnectError/ConnectTimeout stringifies to something
            # like "All connection attempts failed", naming no host.
            # compraspublicas.gob.ec has been observed dropping the TCP
            # handshake entirely for connections from outside Ecuador/Latin
            # America -- the same regional restriction datosabiertos.gob.ec
            # enforces with a 403 (see ckan_client._fetch_json).
            raise RuntimeError(
                "No se pudo conectar al portal de Datos Abiertos de "
                "Compras Públicas (compraspublicas.gob.ec). Esto suele "
                "pasar cuando el servidor se conecta desde fuera de "
                "Latinoamérica. Si el problema persiste, prueba "
                "conectando desde una VPN con salida en algún país de "
                "la región."
            ) from exc
        try:
            resp.raise_for_status()
        except httpx.HTTPStatusError:
            # `from None`: httpx's message quotes the URL with its query, which
            # can carry a RUC, and the traceback goes to the server log.
            raise SercopResponseError(
                f"SERCOP devolvió HTTP {resp.status_code}; no se pudieron obtener los datos."
            ) from None
        content_type = resp.headers.get("content-type", "").split(";", 1)[0].strip().lower()
        if content_type != "application/json" and not content_type.endswith("+json"):
            redirected = " tras una redirección" if resp.history else ""
            raise SercopResponseError(
                f"SERCOP devolvió contenido inesperado ({content_type or 'sin Content-Type'})"
                f"{redirected}; se esperaba JSON. La fuente podría no estar disponible."
            )
        try:
            return resp.json()
        except ValueError as exc:
            raise SercopResponseError(
                "SERCOP devolvió JSON inválido; no se pudieron obtener los datos."
            ) from exc
    finally:
        if own:
            await session.aclose()


def _require_search_page(result: Any) -> dict[str, Any]:
    """A search_ocds page, or an error: any other JSON is not "0 results"."""
    if (
        not isinstance(result, dict)
        or not isinstance(result.get("data"), list)
        or not all(isinstance(row, dict) for row in result["data"])
    ):
        raise SercopResponseError(
            "SERCOP devolvió una respuesta de búsqueda con estructura inesperada; "
            "no se pudieron obtener los contratos."
        )
    return result


async def search_contracts(
    search: str,
    year: int | None = None,
    page: int = 1,
    buyer: str = "",
    supplier: str = "",
    fallback_years: int = 0,
    session: httpx.AsyncClient | None = None,
) -> dict[str, Any]:
    """
    Search OCDS contracting procedures.

    Required by API: year + search (>= 3 chars).
    If fallback_years > 0 and the chosen year returns empty data, try previous
    years (useful early in a calendar year or when a topic is sparse). The
    year is chosen by page 1; later pages stay in that same year.
    """
    search = (search or "").strip()
    if len(search) < 3:
        raise ValueError("search debe tener al menos 3 caracteres")

    start_year = year or datetime.now(_ECUADOR_TZ).year
    if start_year < 2015:
        raise ValueError("SERCOP publica datos OCDS desde 2015")
    if fallback_years > 0 and page > 1:
        # An empty page 2 means the year ran out of pages, not that it has no
        # contracts: falling back from it would jump into another year's page 2.
        first = await search_contracts(
            search,
            year=start_year,
            buyer=buyer,
            supplier=supplier,
            fallback_years=fallback_years,
            session=session,
        )
        start_year = first.get("_resolved_year", start_year)
        fallback_years = 0
    years = [start_year]
    if fallback_years > 0:
        years.extend(start_year - i for i in range(1, fallback_years + 1))

    cache_key = (
        "search",
        search.lower(),
        start_year,
        max(page, 1),
        buyer.strip().lower(),
        supplier.strip().lower(),
        fallback_years,
    )
    cached = sercop_search_cache.get(cache_key)
    if isinstance(cached, dict):
        return cached
    neg = _negative_cache.get(cache_key)
    if neg is True:
        raise SercopRateLimitError(
            "SERCOP rate limited recientemente para esta consulta. Reintenta pronto."
        )

    last: dict[str, Any] = {"total": 0, "page": page, "pages": 0, "data": []}
    try:
        for y in years:
            if y < 2015:
                continue
            params: dict[str, Any] = {
                "year": y,
                "search": search,
                "page": max(page, 1),
            }
            if buyer.strip():
                params["buyer"] = buyer_name(buyer)
            if supplier.strip():
                params["supplier"] = supplier.strip()

            result = _require_search_page(
                await _get_json(_sercop_url("search_ocds"), params=params, session=session)
            )
            last = result
            last["_resolved_year"] = y
            if result.get("data"):
                sercop_search_cache.set(cache_key, last)
                return last
    except SercopRateLimitError:
        _negative_cache.set(cache_key, True)
        raise

    sercop_search_cache.set(cache_key, last)
    return last


async def get_contract_record(
    ocid: str, session: httpx.AsyncClient | None = None
) -> dict[str, Any]:
    """Fetch the OCDS package for a procedure OCID.

    For some processes (seen 2026-11-17 with a `CDC-...` ocid) the endpoint
    answers with a release package, a top-level `releases` list, instead of a
    record package with `records`. Both are valid and get_contrato_info reads
    either, so both are accepted here.
    """
    ocid = (ocid or "").strip()
    if not ocid:
        raise ValueError("ocid es obligatorio")
    cache_key = ("record", ocid)
    cached = sercop_search_cache.get(cache_key)
    if isinstance(cached, dict):
        return cached
    result = await _get_json(_sercop_url("record"), params={"ocid": ocid}, session=session)
    if not isinstance(result, dict) or not (
        isinstance(result.get("records"), list) or isinstance(result.get("releases"), list)
    ):
        raise SercopResponseError(
            "SERCOP devolvió un registro con estructura inesperada; no se pudo obtener el contrato."
        )
    sercop_search_cache.set(cache_key, result)
    return result


# -- per-buyer summary ----------------------------------------------------------

# search_ocds returns 10 rows a page. 30 pages (300 processes) keeps one
# summary to a few seconds and well under SERCOP's rate limit; past it the
# summary says it is partial.
SUMMARY_MAX_PAGES = 30
_SUMMARY_CONCURRENCY = 2
# Request budget as a multiple of the page count: the source samples rows at
# random per request, so completing needs several passes.
_SUMMARY_SWEEPS = 6
# Wall-clock cap so a rate-limited source cannot hold a tool call for minutes.
_SUMMARY_DEADLINE_SECONDS = 150.0
# Distinct rows already collected for a (buyer, search, year, total): a repeat
# call resumes from them, so successive runs converge on the same full set.
_summary_rows_cache = TtlCache(ttl_seconds=900.0, max_entries=32)
_SUMMARY_TOP_BUYERS = 10
_SUMMARY_TOP_SUPPLIERS = 10
_SUMMARY_TOP_PROCESSES = 5


def row_buyer(row: dict[str, Any]) -> str:
    """Buyer of a search row; the source has used both field names."""
    return str(row.get("buyer") or row.get("buyerName") or "").strip()


def row_supplier(row: dict[str, Any]) -> str:
    """Supplier of a search row; the source has used both field names."""
    return str(row.get("suppliers") or row.get("single_provider") or "").strip()


def row_amount(row: dict[str, Any]) -> float | None:
    """`amount` of a search row (awarded value, else estimated), in USD."""
    return _money(row.get("amount"))


def _money(value: Any) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _month(row: dict[str, Any]) -> int | None:
    month = row.get("month")
    if isinstance(month, int) and 1 <= month <= 12:
        return month
    date = str(row.get("date") or "")
    if len(date) >= 7 and date[5:7].isdigit():
        value = int(date[5:7])
        return value if 1 <= value <= 12 else None
    return None


def _ranked(groups: dict[str, dict[str, Any]], top: int, label: str) -> list[dict[str, Any]]:
    rows = [
        {label: name, "procesos": g["procesos"], "monto": round(g["monto"], 2)}
        for name, g in groups.items()
    ]
    rows.sort(key=lambda r: (-r["monto"], -r["procesos"], r[label]))
    return rows[:top]


def _largest(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The processes with the largest budget or amount, whichever is higher."""
    largest: list[dict[str, Any]] = [
        {
            "ocid": row.get("ocid"),
            "descripcion": str(row.get("description") or "")[:160],
            "tipo": row.get("internal_type") or row.get("method"),
            "fecha": str(row.get("date") or "")[:10],
            "presupuesto": _money(row.get("budget")),
            "monto": _money(row.get("amount")),
        }
        for row in rows
    ]
    largest.sort(key=lambda r: -max(r["presupuesto"] or 0, r["monto"] or 0))
    return largest[:_SUMMARY_TOP_PROCESSES]


def summarize_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Group search_ocds rows by exact buyer name and total them.

    ``amount`` (awarded or estimated value) is summed into ``monto_total`` and
    ``budget`` into ``presupuesto_total``; a process without an amount is
    counted but adds nothing, and ``procesos_con_monto`` says how many did.
    Buyers come back sorted by ``monto_total``.
    """
    buyers: dict[str, dict[str, Any]] = {}
    for row in rows:
        name = row_buyer(row) or "(sin comprador)"
        b = buyers.setdefault(
            name,
            {
                "comprador": name,
                "procesos": 0,
                "procesos_con_monto": 0,
                "monto_total": 0.0,
                "presupuesto_total": 0.0,
                "_tipos": {},
                "_meses": {},
                "_proveedores": {},
                "_fechas": [],
                "_filas": [],
            },
        )
        b["_filas"].append(row)
        amount = _money(row.get("amount"))
        budget = _money(row.get("budget"))
        b["procesos"] += 1
        if amount is not None:
            b["procesos_con_monto"] += 1
            b["monto_total"] += amount
        if budget is not None:
            b["presupuesto_total"] += budget
        for key, value in (
            ("_tipos", row.get("internal_type") or row.get("method") or "(sin tipo)"),
            ("_meses", _month(row)),
            ("_proveedores", row_supplier(row)),
        ):
            if value in (None, ""):
                continue
            group = b[key].setdefault(value, {"procesos": 0, "monto": 0.0})
            group["procesos"] += 1
            group["monto"] += amount or 0.0
        if row.get("date"):
            b["_fechas"].append(str(row["date"])[:10])

    result = []
    for b in buyers.values():
        fechas = sorted(b.pop("_fechas"))
        meses = b.pop("_meses")
        result.append(
            {
                **{k: v for k, v in b.items() if not k.startswith("_")},
                "monto_total": round(b["monto_total"], 2),
                "presupuesto_total": round(b["presupuesto_total"], 2),
                "por_tipo": _ranked(b.pop("_tipos"), 20, "tipo"),
                "por_mes": [
                    {"mes": m, "procesos": g["procesos"], "monto": round(g["monto"], 2)}
                    for m, g in sorted(meses.items())
                ],
                "proveedores": _ranked(b.pop("_proveedores"), _SUMMARY_TOP_SUPPLIERS, "proveedor"),
                "procesos_mayores": _largest(b.pop("_filas")),
                "primera_fecha": fechas[0] if fechas else None,
                "ultima_fecha": fechas[-1] if fechas else None,
            }
        )
    result.sort(key=lambda r: (-r["monto_total"], -r["procesos"], r["comprador"]))
    return result


def _row_key(row: dict[str, Any]) -> str:
    """Identity of a search row: the OCID, else the numeric process id."""
    return str(row.get("ocid") or row.get("id") or "")


def _stable_rows(by_key: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    """Unique rows in a fixed order, so the sums never depend on arrival order."""
    return [by_key[k] for k in sorted(by_key)]


async def summarize_buyer(
    buyer: str,
    year: int,
    query: str = "",
    desde: str = "",
    hasta: str = "",
    max_pages: int = SUMMARY_MAX_PAGES,
    max_requests: int | None = None,
) -> dict[str, Any]:
    """Collect one buyer's search_ocds rows and summarize them.

    ``search`` goes empty unless ``query`` narrows the topic: the API accepts
    that next to a buyer, and repeating the buyer there drops every process
    that does not name it in its own text (58 of the IESS's 1,798 in 2025).
    ``buyer`` is a keyword, so several institutions can match: each is
    summarized on its own. ``desde``/``hasta`` (YYYY-MM-DD) keep the processes
    of those dates once collected, since the API only filters by year.

    search_ocds has no stable ordering: the same ``page`` returns a different
    set of rows on each call (``sort``/``order`` are ignored), so one pass
    over pages 1..N repeats some processes and misses others while the row
    count still equals ``total``. The pages are therefore swept repeatedly
    (uncached) and the rows de-duplicated by OCID until every distinct
    process has been seen or the request budget runs out. Rows are summed in
    OCID order. The result is ``parcial`` unless as many distinct processes
    as the source reports were collected.
    """
    buyer = (buyer or "").strip()
    if len(buyer) < 3:
        raise ValueError("comprador debe tener al menos 3 caracteres")
    search = (query or "").strip()
    name = buyer_name(buyer)
    budget = max_requests if max_requests is not None else max_pages * _SUMMARY_SWEEPS

    by_key: dict[str, dict[str, Any]] = {}
    failed: set[int] = set()
    requests_made = 0
    stop_reason = ""
    deadline = time.monotonic() + _SUMMARY_DEADLINE_SECONDS
    semaphore = asyncio.Semaphore(_SUMMARY_CONCURRENCY)

    def absorb(result: dict[str, Any]) -> None:
        for row in result["data"]:
            key = _row_key(row)
            if key:
                by_key.setdefault(key, row)

    # Same read budget as _get_json: a search takes 24-45 s on a slow day.
    session = new_client(
        _sercop_url("search_ocds"),
        headers={"Accept": "application/json"},
        timeout=SLOW_HOST_TIMEOUT,
    )
    try:

        async def fetch(page: int) -> dict[str, Any]:
            return _require_search_page(
                await _get_json(
                    _sercop_url("search_ocds"),
                    params={"year": year, "search": search, "page": page, "buyer": name},
                    session=session,
                )
            )

        first = await fetch(1)
        requests_made = 1
        if first.get("total") is None:
            raise SercopResponseError(
                "SERCOP devolvió una respuesta sin el total de procesos (estructura "
                "inesperada); no se pudo calcular el resumen."
            )
        total = int(first["total"])
        pages = int(first.get("pages") or 0)
        absorb(first)
        memo_key = (search.lower(), year, buyer.lower(), total)
        remembered = _summary_rows_cache.get(memo_key)
        if isinstance(remembered, dict):
            for key, row in remembered.items():
                by_key.setdefault(key, row)
        to_read = min(pages, max_pages)
        # Past the page cap the summary is partial by design; never collect
        # more than the cap so the output size stays bounded.
        goal = min(total, to_read * 10) if pages else 0

        async def fetch_guarded(page: int) -> None:
            nonlocal requests_made, stop_reason

            def exhausted() -> bool:
                return bool(stop_reason) or requests_made >= budget or time.monotonic() > deadline

            if exhausted():
                return
            async with semaphore:
                if exhausted():
                    return
                requests_made += 1
                try:
                    absorb(await fetch(page))
                except SercopRateLimitError as exc:
                    # The host is cooling down; hammering it only extends the block.
                    logger.warning("SERCOP resumen: página %d limitada: %s", page, exc)
                    failed.add(page)
                    stop_reason = "rate_limited"
                except Exception as exc:  # one bad page must not sink the summary
                    logger.warning("SERCOP resumen: página %d falló: %s", page, exc)
                    failed.add(page)

        sweep = 0
        while len(by_key) < goal and requests_made < budget and not stop_reason:
            if time.monotonic() > deadline:
                break
            # Sweep 0 reads pages 2..N once; later sweeps re-draw every page,
            # since a page is a random sample of the not-yet-seen rows too.
            first_page = 2 if sweep == 0 else 1
            before = len(by_key)
            await asyncio.gather(*(fetch_guarded(p) for p in range(first_page, to_read + 1)))
            sweep += 1
            if sweep > 1 and len(by_key) == before and failed:
                break
    finally:
        await session.aclose()

    if by_key:
        _summary_rows_cache.set(memo_key, dict(by_key))
    rows = _stable_rows(by_key)
    in_dates = [
        r for r in rows if (desde or "0") <= str(r.get("date") or "")[:10] <= (hasta or "9")
    ]
    compradores = summarize_rows(in_dates)
    complete = len(rows) >= total and not (pages > max_pages)
    return {
        "comprador": buyer,
        "query": search,
        "year": year,
        "desde": desde,
        "hasta": hasta,
        "total_en_fuente": total,
        "procesos_leidos": len(rows),
        "procesos_en_fechas": len(in_dates),
        "parcial": not complete,
        "paginas_fallidas": sorted(failed),
        "solicitudes": requests_made,
        "monto_total": round(sum(c["monto_total"] for c in compradores), 2),
        "procesos_con_monto": sum(c["procesos_con_monto"] for c in compradores),
        "compradores": compradores[:_SUMMARY_TOP_BUYERS],
        "otros_compradores": max(len(compradores) - _SUMMARY_TOP_BUYERS, 0),
    }
