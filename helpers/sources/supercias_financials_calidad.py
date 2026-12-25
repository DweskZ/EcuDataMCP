"""Which figures of the Supercías ranking cannot be read as published.

One definition for the grouped totals (supercias_financials_resumen.py) and
for single companies (supercias_financials.py). Checked against the
24-12-2026 export:

- Whole year/column pairs were never loaded and hold 0 for 90-99% of the
  filings: every amount of 2010 and 2011, and profit and total income of 2014.
  Supercías' own ranking_2010.xlsx has the same zeros. A 0 there is unknown;
  the few non-zero values are real.
- A few filings carry impossible profits, taxes or head counts (a profit of
  488 trillion dollars in 2014).
- In 2020 and 2021 two profit columns often have the wrong sign.
"""

from __future__ import annotations

import os
import sqlite3
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

PROFIT_COLUMNS = ("utilidad_an_imp", "utilidad_ejercicio", "utilidad_neta", "impuesto_renta")
AMOUNT_METRICS = (
    "ingresos_ventas",
    "ingresos_totales",
    "activos",
    "patrimonio",
    *PROFIT_COLUMNS,
    "n_empleados",
)
_SIZE_COLUMNS = ("ingresos_ventas", "ingresos_totales", "activos")

# Share of 0 among a year's filings past which the column was not loaded. The
# loaded years reach 65% at most (impuesto_renta), the others start at 90%.
_NOT_LOADED_ZERO_SHARE = 0.85
# A profit or tax cannot exceed the company's own income and assets; 10x leaves
# room for one-off gains and only catches misplaced decimals.
_PROFIT_TO_SIZE_LIMIT = 10
# The largest real private employers have some 10,000 people.
_MAX_EMPLOYEES = 1_000_000
# In these years 9,000-15,000 companies a year have a positive utilidad_ejercicio
# and a negative utilidad_an_imp/utilidad_neta.
_NEGATED_PROFIT_YEARS = frozenset({2020, 2021})
_NEGATED_PROFIT_COLUMNS = ("utilidad_an_imp", "utilidad_neta")


def value_sql(column: str) -> str:
    """The column, NULL where a row without a statement was filled with 0."""
    return (
        f"CASE WHEN r.id_estado_financiero IS NULL AND r.{column} = 0 THEN NULL ELSE r.{column} END"
    )


def impossible_sql(metric: str) -> str:
    """Condition on `ranking r` and `t.tope`, that year's YearFacts.largest."""
    if metric == "n_empleados":
        return f"r.n_empleados > {_MAX_EMPLOYEES}"
    if metric not in PROFIT_COLUMNS:
        return "0"
    size = ", ".join(f"abs(coalesce(r.{column}, 0))" for column in _SIZE_COLUMNS)
    # A loss can exceed what is left of a company, so losses are only compared
    # with the largest sales or assets in the country that year.
    return f"(r.{metric} > {_PROFIT_TO_SIZE_LIMIT} * max({size}) OR abs(r.{metric}) > t.tope)"


def impossible_rule(metric: str) -> str:
    if metric == "n_empleados":
        return "más de un millón de empleados"
    return (
        f"más de {_PROFIT_TO_SIZE_LIMIT} veces los ingresos y activos de la propia compañía, "
        "o más que la mayor cifra de ventas o activos del país ese año"
    )


@dataclass(frozen=True)
class YearFacts:
    largest: dict[int, float]  # highest sales or assets of any company, per year
    not_loaded: dict[str, frozenset[int]]  # years whose 0 is unknown, per metric

    def is_unknown(self, metric: str, anio: int | None, value: Any) -> bool:
        return value == 0 and anio in self.not_loaded.get(metric, frozenset())


# The facts take a full scan (~1 s), so they are kept until the DB file changes.
_cached: tuple[tuple[str, int, int], YearFacts] | None = None


def year_facts(conn: sqlite3.Connection) -> YearFacts:
    global _cached
    path = conn.execute("PRAGMA database_list").fetchone()[2]
    stat = os.stat(path)
    key = (path, stat.st_mtime_ns, stat.st_size)
    if _cached is not None and _cached[0] == key:
        return _cached[1]

    present = {row[1] for row in conn.execute("PRAGMA table_info(ranking)")}
    metrics = [m for m in AMOUNT_METRICS if m in present]
    counts = ", ".join(f"COUNT({value_sql(m)}), SUM({value_sql(m)} = 0)" for m in metrics)
    largest: dict[int, float] = {}
    not_loaded: dict[str, set[int]] = {m: set() for m in metrics}
    for row in conn.execute(
        f"SELECT r.anio, max(MAX(r.ingresos_ventas), MAX(r.activos)), {counts} "
        "FROM ranking r WHERE r.anio IS NOT NULL GROUP BY r.anio"
    ):
        largest[row[0]] = row[1]
        for i, metric in enumerate(metrics):
            n, zeros = row[2 + 2 * i], row[3 + 2 * i]
            if n and zeros / n >= _NOT_LOADED_ZERO_SHARE:
                not_loaded[metric].add(row[0])
    facts = YearFacts(largest, {m: frozenset(years) for m, years in not_loaded.items()})
    _cached = (key, facts)
    return facts


def flag_row(conn: sqlite3.Connection, facts: YearFacts, row: dict[str, Any]) -> None:
    """Null the unknown zeros of one company-year and flag its doubtful values."""
    anio = row["anio"]
    metrics = [m for m in AMOUNT_METRICS if m in row]
    doubtful: dict[str, str] = {}

    checked = [m for m in metrics if row[m] and (m == "n_empleados" or m in PROFIT_COLUMNS)]
    if checked and row.keys() >= set(_SIZE_COLUMNS):
        # "+" keeps SQLite off the index on anio, which would read the whole
        # year for each company instead of the company's few rows.
        found = conn.execute(
            f"SELECT {', '.join(impossible_sql(m) for m in checked)} "
            "FROM ranking r, (SELECT ? AS tope) t WHERE +r.anio = ? AND r.expediente = ?",
            (facts.largest.get(anio), anio, row["expediente"]),
        ).fetchone()
        for metric, impossible in zip(checked, found, strict=True):
            if impossible:
                doubtful[metric] = f"valor imposible: {impossible_rule(metric)}"
    if anio in _NEGATED_PROFIT_YEARS and (row.get("utilidad_ejercicio") or 0) > 0:
        for metric in _NEGATED_PROFIT_COLUMNS:
            if (row.get(metric) or 0) < 0 and metric not in doubtful:
                doubtful[metric] = "negativa con utilidad_ejercicio positiva: signo poco fiable"

    unknown = [m for m in metrics if facts.is_unknown(m, anio, row[m])]
    for metric in unknown:
        row[metric] = None
    if unknown:
        row["valores_desconocidos"] = unknown
    if doubtful:
        row["valores_dudosos"] = doubtful


def negated_profit_note(metrics: Iterable[str], years: Iterable[int]) -> str | None:
    affected = [m for m in _NEGATED_PROFIT_COLUMNS if m in metrics]
    if not affected or not _NEGATED_PROFIT_YEARS & set(years):
        return None
    return (
        f"En 2020 y 2021 el signo de {' y '.join(affected)} no es fiable: entre 9.000 y 15.000 "
        "compañías por año traen un valor negativo con utilidad_ejercicio positiva. Usa "
        "utilidad_ejercicio."
    )


def row_notes(rows: list[dict[str, Any]]) -> list[str]:
    """Notes for company records already passed through flag_row."""
    notes = []
    unknown = sorted({r["anio"] for r in rows if r.get("valores_desconocidos")})
    if unknown:
        notes.append(
            f"En {', '.join(map(str, unknown))} el propio archivo de Supercías trae 0 en la "
            "mayoría de las compañías para los campos de valores_desconocidos: el valor real no "
            "se conoce y se muestra sin dato, no como 0."
        )
    if any("imposible" in why for r in rows for why in r.get("valores_dudosos", {}).values()):
        notes.append(
            "Hay valores imposibles en la fuente, marcados en valores_dudosos: se muestran tal "
            "como los publica Supercías; no los uses como cifras."
        )
    shown = {m for r in rows for m in _NEGATED_PROFIT_COLUMNS if r.get(m)}
    years = {r["anio"] for r in rows if any(r.get(m) for m in _NEGATED_PROFIT_COLUMNS)}
    negated = negated_profit_note(shown, years)
    if negated:
        notes.append(negated)
    return notes


def row_lines(row: dict[str, Any], indent: str) -> list[str]:
    """Text lines for what flag_row found in one record."""
    lines = []
    if row.get("valores_desconocidos"):
        lines.append(
            f"{indent}Sin dato (la fuente trae 0, valor desconocido): "
            f"{', '.join(row['valores_desconocidos'])}"
        )
    for metric, why in (row.get("valores_dudosos") or {}).items():
        lines.append(f"{indent}Dudoso — {metric} {row[metric]}: {why}")
    return lines
