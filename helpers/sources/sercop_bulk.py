"""Read the optional per-year SERCOP database built from the OCDS bulk files.

sercop_bulk_build.py makes one SQLite file per year from the Open Contracting
data registry (publication 110). When a year's file is present,
get_resumen_compras answers from it: every process in the bulk file instead of
the live search's 300-process cap, and no request to SERCOP. Nothing here
downloads or builds anything.

"Every process in the file" is not "every process SERCOP has": the registry's
collection misses whole months (seen 2026-12-25: 2021 has no June, 2022 has
catalogue orders for four months only). `coverage_gaps` finds them from the
file's own monthly counts, and a summary over a year with gaps is `parcial`.
"""

from __future__ import annotations

import re
import sqlite3
from contextlib import closing
from datetime import date
from pathlib import Path
from statistics import median
from typing import Any

from helpers.acronyms import buyer_name, expand_acronyms
from helpers.paths import data_dir
from helpers.text_utils import strip_accents

PUBLICATION_URL = "https://data.open-contracting.org/en/publication/110"
SCHEMA_VERSION = "1"
# Below this share of the stream's median month, a month is reported as having
# very few processes: November 2021 holds 216 procedures against a median of
# 1,500, which is a hole in the collection rather than a quiet month.
_FEW_SHARE = 0.15
_TOP_BUYERS = 10
_TOP_SUPPLIERS = 10
_TOP_PROCESSES = 5
_STOPWORDS = {"de", "del", "la", "las", "el", "los", "y", "en"}
_STREAMS = {0: "procedimientos", 1: "catalogo_electronico"}


def db_path(year: int) -> Path:
    return data_dir() / f"sercop_ocds_{year}.sqlite3"


def _words(text: str) -> list[str]:
    return re.findall(r"[0-9a-z]+", strip_accents(text))


def _name_matches(query: str, name: str) -> bool:
    """Every word of the query starts a word of the name.

    Word starts, not substrings: "Manta" must not add Imantag's purchases.
    """
    wanted = _words(query)
    wanted = [w for w in wanted if w not in _STOPWORDS] or wanted
    have = _words(name)
    return bool(wanted) and all(any(h.startswith(w) for h in have) for w in wanted)


def _matching_buyers(conn: sqlite3.Connection, buyer: str) -> list[str]:
    queries = [buyer]
    if len(_words(buyer)) == 1:
        # "IESS" alone also means the spelled-out name; the source uses both.
        queries += [expand_acronyms(buyer)[len(buyer) :], buyer_name(buyer)]
    rows = conn.execute("SELECT ruc, nombre FROM nombres")
    return sorted(
        {
            r["ruc"]
            for r in rows
            if r["ruc"] == buyer or any(_name_matches(q, r["nombre"]) for q in queries)
        }
    )


def _suggestions(conn: sqlite3.Connection, buyer: str) -> list[dict[str, Any]]:
    """Busiest buyers sharing the query's rarest word, for a query that found none.

    Institutions rarely go by their everyday name: "Municipio de Quito" is
    registered as "GAD DEL DISTRITO METROPOLITANO DE QUITO".
    """
    rows = conn.execute(
        "SELECT ruc, nombre, procesos FROM nombres ORDER BY procesos DESC"
    ).fetchall()
    by_word = [
        [r for r in rows if _name_matches(word, r["nombre"])]
        for word in _words(buyer)
        if word not in _STOPWORDS
    ]
    rarest = min((found for found in by_word if found), key=len, default=[])
    return [{"comprador": r["nombre"], "ruc": r["ruc"]} for r in rarest[:5]]


def coverage_gaps(counts: dict[int, int], last_month: int) -> tuple[list[int], list[int]]:
    """Months with no process at all, and with suspiciously few, up to last_month."""
    months = range(1, last_month + 1)
    present = [counts[m] for m in months if counts.get(m)]
    floor = median(present) * _FEW_SHARE if present else 0
    empty = [m for m in months if not counts.get(m)]
    few = [m for m in months if 0 < counts.get(m, 0) < floor]
    return empty, few


def _coverage(conn: sqlite3.Connection, finished: bool, last_month: int) -> dict[str, Any]:
    # A finished year must reach December: a file that stops in October has two
    # months missing. In a running year the last month is still filling up.
    checked = 12 if finished else last_month - 1
    result: dict[str, Any] = {}
    for flag, label in _STREAMS.items():
        counts = dict(
            conn.execute(
                "SELECT CAST(substr(fecha, 6, 2) AS INTEGER), COUNT(*) FROM procesos "
                "WHERE catalogo=? GROUP BY 1",
                (flag,),
            ).fetchall()
        )
        empty, few = coverage_gaps(counts, checked)
        shown = range(1, (12 if finished else last_month) + 1)
        result[label] = {
            "procesos_por_mes": {str(m): counts.get(m, 0) for m in shown},
            "meses_sin_datos": empty,
            "meses_con_muy_pocos": few,
        }
    return result


def _rounded(rows: sqlite3.Cursor) -> list[dict[str, Any]]:
    return [
        {k: round(r[k], 2) if isinstance(r[k], float) else r[k] for k in r.keys()}  # noqa: SIM118
        for r in rows
    ]


# monto is NULL for a process without an award, and SUM skips NULLs, so a
# group where nothing was awarded totals NULL ("no figure") rather than 0.
_TOTALS = "COUNT(*) AS procesos, COUNT(monto) AS procesos_con_monto, SUM(monto) AS monto_total"


def _buyer_summary(conn: sqlite3.Connection, ruc: str) -> dict[str, Any]:
    totals = _rounded(
        conn.execute(
            f"SELECT {_TOTALS}, SUM(presupuesto) AS presupuesto_total, "
            "MIN(fecha) AS primera_fecha, MAX(fecha) AS ultima_fecha FROM procesos WHERE ruc=?",
            (ruc,),
        )
    )[0]
    names = [
        r["nombre"]
        for r in conn.execute(
            "SELECT nombre FROM nombres WHERE ruc=? ORDER BY procesos DESC, nombre", (ruc,)
        )
    ]
    return {
        "comprador": names[0],
        "ruc": ruc,
        "otros_nombres": names[1:],
        **totals,
        "por_tipo": _rounded(
            conn.execute(
                "SELECT tipo, COUNT(*) AS procesos, SUM(monto) AS monto FROM procesos "
                "WHERE ruc=? GROUP BY tipo ORDER BY monto DESC, procesos DESC, tipo",
                (ruc,),
            )
        ),
        "por_mes": _rounded(
            conn.execute(
                "SELECT CAST(substr(fecha, 6, 2) AS INTEGER) AS mes, COUNT(*) AS procesos, "
                "SUM(monto) AS monto FROM procesos WHERE ruc=? GROUP BY 1 ORDER BY 1",
                (ruc,),
            )
        ),
        "proveedores": _rounded(
            conn.execute(
                "SELECT v.nombre AS proveedor, COUNT(DISTINCT a.proceso) AS procesos, "
                "SUM(a.monto) AS monto FROM adjudicaciones a "
                "JOIN procesos p ON p.id = a.proceso JOIN proveedores v ON v.id = a.proveedor "
                "WHERE p.ruc=? GROUP BY v.id ORDER BY monto DESC, procesos DESC, proveedor LIMIT ?",
                (ruc, _TOP_SUPPLIERS),
            )
        ),
        "procesos_mayores": _rounded(
            conn.execute(
                "SELECT ocid, tipo, fecha, presupuesto, monto FROM procesos WHERE ruc=? "
                "ORDER BY MAX(COALESCE(presupuesto, 0), COALESCE(monto, 0)) DESC, ocid LIMIT ?",
                (ruc, _TOP_PROCESSES),
            )
        ),
    }


def summarize_buyer(
    buyer: str, year: int, desde: str = "", hasta: str = ""
) -> dict[str, Any] | None:
    """Summary of the buyers matching ``buyer`` in the prebuilt file.

    None when the year has no database, or one from another schema version;
    the caller then uses the live search. ``buyer`` is a name keyword or a
    13-digit RUC. Buyers are grouped by RUC, since the source spells one
    institution several ways ("MUNICIPIO DE MANTA" and "GOBIERNO AUTONOMO
    DESCENTRALIZADO MUNICIPAL DEL CANTON MANTA" share theirs).
    """
    path = db_path(year)
    if not path.is_file():
        return None
    with closing(sqlite3.connect(f"{path.as_uri()}?mode=ro", uri=True)) as conn:
        conn.row_factory = sqlite3.Row
        meta = {r["clave"]: r["valor"] for r in conn.execute("SELECT clave, valor FROM meta")}
        if meta.get("version") != SCHEMA_VERSION:
            return None
        finished = meta["archivo_actualizado"][:4] > meta["year"]
        coverage = _coverage(conn, finished, int(meta["ultimo_proceso"][5:7]))
        if desde or hasta:
            # Shadows the table for the queries below. A view takes no bound
            # parameters, so the dates are checked to be dates first.
            first, last = (
                date.fromisoformat(d or e)
                for d, e in ((desde, "0001-01-01"), (hasta, "9999-12-31"))
            )
            conn.execute(
                "CREATE TEMP VIEW procesos AS SELECT * FROM main.procesos "
                f"WHERE substr(fecha, 1, 10) BETWEEN '{first}' AND '{last}'"
            )
        rucs = _matching_buyers(conn, buyer)
        buyers = [_buyer_summary(conn, ruc) for ruc in rucs]
        buyers = [b for b in buyers if b["procesos"]]
        suggestions = [] if rucs else _suggestions(conn, buyer)
    buyers.sort(key=lambda b: (-(b["monto_total"] or 0), -b["procesos"], b["comprador"]))
    total = sum(b["procesos"] for b in buyers)
    amounts = [b["monto_total"] for b in buyers if b["monto_total"] is not None]
    return {
        "comprador": buyer,
        "query": "",
        "year": year,
        "desde": desde,
        "hasta": hasta,
        "origen": "archivo_anual",
        "total_en_fuente": total,
        "procesos_leidos": total,
        "procesos_en_fechas": total,
        "parcial": not finished
        or any(c["meses_sin_datos"] or c["meses_con_muy_pocos"] for c in coverage.values()),
        "paginas_fallidas": [],
        "solicitudes": 0,
        "monto_total": round(sum(amounts), 2) if amounts else None,
        "procesos_con_monto": sum(b["procesos_con_monto"] for b in buyers),
        "compradores": buyers[:_TOP_BUYERS],
        "otros_compradores": max(len(buyers) - _TOP_BUYERS, 0),
        "sugerencias": suggestions,
        "archivo_actualizado": meta["archivo_actualizado"],
        "ultimo_proceso": meta["ultimo_proceso"],
        "cobertura": coverage,
    }
