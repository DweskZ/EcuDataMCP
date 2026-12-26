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
- In 2017 and 2019-2021 utilidad_neta (and utilidad_an_imp from 2019) often has
  the wrong sign: equity moves the way utilidad_ejercicio says, not the way they do.
- From 2015 to 2019 77-90% of the losses are stored as 0 in utilidad_neta, and
  utilidad_an_imp carries almost no losses before 2020 (2010-2013 aside).
- roe, roa, rent_neta_ventas and rent_neta_activo are trunc(abs(ratio), 2) from
  2019 (every 2020-2025 row matches), so a loss reads as a gain. The published
  value is kept and flagged; the signed one goes in a separate field.
- The profitability, margin and turnover ratios of 2018 are filler: one constant
  (1.00 or 0) for 80-99% of the filings, and half of the rest is wrong too.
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
# Also checked for years never loaded: 98-99% of 0 from 2022, 75-82% before.
_LOAD_CHECKED = (*AMOUNT_METRICS, "deuda_total_c_plazo")

# Share of 0 among a year's filings past which the column was not loaded. The
# loaded years reach 65% at most (impuesto_renta), the others start at 90%.
_NOT_LOADED_ZERO_SHARE = 0.85
# A profit or tax cannot exceed the company's own income and assets; 10x leaves
# room for one-off gains and only catches misplaced decimals.
_PROFIT_TO_SIZE_LIMIT = 10
# The largest real private employers have some 10,000 people.
_MAX_EMPLOYEES = 1_000_000
# In these years 9,000-15,000 companies a year have a positive utilidad_ejercicio
# and a negative value here, while the equity of 78-80% of them rose: the loss is
# false. Its size is wrong too (over twice utilidad_ejercicio at the median), so
# changing the sign would not recover it. The same conflict in other years looks
# real (equity fell), e.g. taxes above the profit.
_FALSE_LOSS_YEARS = {
    "utilidad_an_imp": frozenset({2020, 2021}),
    "utilidad_neta": frozenset({2017, 2020, 2021}),
}
# The opposite case, a loss in utilidad_ejercicio and a gain here: 3,454 companies
# in 2019 and 755 in 2020, with equity falling in 84% and 70% of them (about 15%
# among real gains).
_FALSE_GAIN_YEARS = frozenset({2019, 2020})
# Years whose losses are (almost) all stored as 0.
_LOSSES_AT_ZERO_YEARS = {
    "utilidad_an_imp": frozenset({2008, 2009, *range(2014, 2020)}),
    "utilidad_neta": frozenset(range(2015, 2020)),
}

# Ratios published without sign, and the amount that divides utilidad_neta.
UNSIGNED_RATIOS = {
    "roe": "patrimonio",
    "roa": "activos",
    "rent_neta_ventas": "ingresos_ventas",
    "rent_neta_activo": "activos",
}
# Every column signed_ratio_sql and the row checks read.
SIGNED_INPUTS = (*_SIZE_COLUMNS, *PROFIT_COLUMNS, "patrimonio")
_SIGNED_FROM_YEAR = 2019
# 33% and 30% of the profitable companies have no usable utilidad_neta these years,
# so a median of the signed ratio would lean towards the losses.
_NO_SIGNED_BENCHMARK_YEARS = frozenset({2020, 2021})
UNSIGNED_RATIOS_NOTE = (
    "Supercías publica roe, roa, rent_neta_ventas y rent_neta_activo sin signo y truncados a dos "
    "decimales: una pérdida se lee como ganancia. Usa los campos *_con_signo (desde 2019: "
    "utilidad_neta entre patrimonio, activos o ingresos_ventas). Si utilidad_neta falta o "
    "contradice a utilidad_ejercicio, usan utilidad_ejercicio cuando es pérdida y quedan vacíos "
    "cuando es ganancia, porque es antes de impuestos."
)

PLACEHOLDER_YEAR = 2018
PLACEHOLDER_RATIOS = (
    *UNSIGNED_RATIOS,
    "rot_ventas",
    "rot_cartera",
    "rot_activo_fijo",
    "margen_bruto",
    "margen_operacional",
    "per_med_cobranza",
    "per_med_pago",
    "impac_gasto_a_v",
    "impac_carga_finan",
)
PLACEHOLDER_NOTE = (
    f"En {PLACEHOLDER_YEAR} Supercías trae un valor fijo de relleno (1 o 0) en la mayoría de las "
    f"compañías para {', '.join(PLACEHOLDER_RATIOS)}: se muestran sin dato y sirven desde "
    f"{PLACEHOLDER_YEAR + 1}. La liquidez y el endeudamiento de {PLACEHOLDER_YEAR} sí son válidos."
)

# Medians for medium and large manufacturers and traders, 2021 against 2022:
# cobertura_interes 4.1 and -30.7, rent_ope_activo 0.04 and -0.45,
# rent_ope_patrimonio 0.18 and -1.44, gastos_admin_ventas 5% and 17% of sales.
# impac_gasto_a_v goes from 0.04 to 0.81 in 2023, the median of those expenses
# over gross profit. deuda_total loses the short-term debt, 0 for 99%.
BREAK_YEAR = 2022
BREAK_COLUMNS = (
    "cobertura_interes",
    "rent_ope_activo",
    "rent_ope_patrimonio",
    "impac_gasto_a_v",
    "gastos_admin_ventas",
    "deuda_total",
)
BREAK_NOTE = (
    f"{', '.join(BREAK_COLUMNS)} cambian de escala o de contenido en {BREAK_YEAR} en la fuente: no "
    "compares los años anteriores con los posteriores. Desde ese año los tres primeros salen "
    "negativos en compañías normales, impac_gasto_a_v ya no es una proporción de las ventas y "
    "deuda_total casi no incluye deuda de corto plazo."
)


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


def _years_sql(years: Iterable[int]) -> str:
    return f"r.anio IN ({', '.join(map(str, sorted(years)))})"


def missing_zero_sql(metric: str) -> str:
    """Condition: the 0 of `metric` contradicts utilidad_ejercicio, so it is no figure."""
    if metric == "utilidad_neta":
        return "(r.utilidad_neta = 0 AND r.utilidad_ejercicio <> 0)"
    if metric == "utilidad_an_imp":
        # Beside a profit it is 0 for a quarter of the companies, every year.
        return "(r.utilidad_an_imp = 0 AND r.utilidad_ejercicio < 0)"
    return "0"


def wrong_sign_sql(metric: str) -> str:
    """Condition: the sign of `metric` contradicts utilidad_ejercicio in a year it often does."""
    if metric not in _FALSE_LOSS_YEARS:
        return "0"
    return (
        f"((r.{metric} < 0 AND r.utilidad_ejercicio > 0 AND {_years_sql(_FALSE_LOSS_YEARS[metric])})"
        f" OR (r.{metric} > 0 AND r.utilidad_ejercicio < 0 AND {_years_sql(_FALSE_GAIN_YEARS)}))"
    )


def signed_name(ratio: str) -> str:
    return f"{ratio}_con_signo"


def signed_ratio_sql(ratio: str) -> str:
    """The ratio with its sign, NULL if it cannot be known. Needs `t.tope` (impossible_sql)."""
    base = UNSIGNED_RATIOS[ratio]
    return (
        f"CASE WHEN r.{ratio} IS NOT NULL AND r.anio >= {_SIGNED_FROM_YEAR} AND r.{base} > 0 "
        f"AND NOT coalesce({impossible_sql('utilidad_neta')}, 0) "
        f"AND NOT coalesce({impossible_sql('utilidad_ejercicio')}, 0) "
        f"THEN CASE WHEN {missing_zero_sql('utilidad_neta')} OR {wrong_sign_sql('utilidad_neta')} "
        "THEN CASE WHEN r.utilidad_ejercicio < 0 THEN r.utilidad_ejercicio END "
        f"ELSE r.utilidad_neta END / r.{base} END"
    )


def signed_benchmark_years(years: Iterable[int]) -> set[int]:
    """The years whose signed ratios can give a median or quartiles."""
    return {y for y in years if y >= _SIGNED_FROM_YEAR} - _NO_SIGNED_BENCHMARK_YEARS


@dataclass(frozen=True)
class YearFacts:
    largest: dict[int, float]  # highest sales or assets of any company, per year
    not_loaded: dict[str, frozenset[int]]  # years whose 0 is unknown, per metric

    def is_unknown(self, metric: str, anio: int | None, value: Any) -> bool:
        if anio not in self.not_loaded.get(metric, frozenset()):
            return False
        return value is not None if metric in PLACEHOLDER_RATIOS else value == 0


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
    metrics = [m for m in _LOAD_CHECKED if m in present]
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
    facts = YearFacts(
        largest,
        {m: frozenset(years) for m, years in not_loaded.items()}
        | {ratio: frozenset({PLACEHOLDER_YEAR}) for ratio in PLACEHOLDER_RATIOS},
    )
    _cached = (key, facts)
    return facts


def flag_row(conn: sqlite3.Connection, facts: YearFacts, row: dict[str, Any]) -> None:
    """Null the unknown values of one company-year, flag its doubtful ones and
    add the signed version of the ratios published without sign."""
    anio = row["anio"]
    doubtful: dict[str, str] = {}
    unknown = [
        m
        for m in (*_LOAD_CHECKED, *PLACEHOLDER_RATIOS)
        if m in row and facts.is_unknown(m, anio, row[m])
    ]

    if row.keys() >= {*SIGNED_INPUTS}:
        checked = [m for m in (*PROFIT_COLUMNS, "n_empleados") if row.get(m)]
        ratios = [r for r in UNSIGNED_RATIOS if row.get(r) is not None]
        conditions = {
            **{("imposible", m): impossible_sql(m) for m in checked},
            **{("cero", m): missing_zero_sql(m) for m in _FALSE_LOSS_YEARS},
            **{("signo", m): wrong_sign_sql(m) for m in _FALSE_LOSS_YEARS},
            **{("ratio", r): signed_ratio_sql(r) for r in ratios},
        }
        # "+" keeps SQLite off the index on anio, which would read the whole
        # year for each company instead of the company's few rows.
        found = dict(
            zip(
                conditions,
                conn.execute(
                    f"SELECT {', '.join(conditions.values())} "
                    "FROM ranking r, (SELECT ? AS tope) t WHERE +r.anio = ? AND r.expediente = ?",
                    (facts.largest.get(anio), anio, row["expediente"]),
                ).fetchone(),
                strict=True,
            )
        )
        for metric in checked:
            if found["imposible", metric]:
                doubtful[metric] = f"valor imposible: {impossible_rule(metric)}"
        for metric in _FALSE_LOSS_YEARS:
            if found["cero", metric] and metric not in unknown:
                unknown.append(metric)
            if found["signo", metric] and metric not in doubtful:
                sign, other = (
                    ("negativa", "positiva") if row[metric] < 0 else ("positiva", "negativa")
                )
                doubtful[metric] = f"{sign} con utilidad_ejercicio {other}: signo poco fiable"
        for ratio in ratios:
            if anio < _SIGNED_FROM_YEAR:
                continue
            signed = found["ratio", ratio]
            if signed is not None:
                row[signed_name(ratio)] = round(signed, 4)
            why = _unsigned_ratio_problem(row, ratio, signed)
            if why:
                doubtful[ratio] = why

    for metric in unknown:
        row[metric] = None
    if unknown:
        row["valores_desconocidos"] = unknown
    if doubtful:
        row["valores_dudosos"] = doubtful


def _unsigned_ratio_problem(row: dict[str, Any], ratio: str, signed: float | None) -> str | None:
    """Why the published value of an unsigned ratio cannot be read as it is."""
    if (row[UNSIGNED_RATIOS[ratio]] or 0) < 0:
        return f"{UNSIGNED_RATIOS[ratio]} negativo: el ratio no tiene interpretación"
    if signed is None:
        return "calculado con una utilidad_neta que no es fiable"
    if signed < 0:
        return "publicado sin signo: la compañía tuvo pérdida ese año"
    if (row["utilidad_ejercicio"] or 0) < 0:
        return "utilidad_ejercicio negativa y utilidad_neta positiva: revisa si hubo pérdida"
    if signed == 0 and row[ratio]:
        return "valor de relleno: utilidad_neta es 0"
    return None


def negated_profit_note(metrics: Iterable[str], years: Iterable[int]) -> str | None:
    shown, years = set(metrics), set(years)
    affected = {
        m: years & (false_loss | _FALSE_GAIN_YEARS)
        for m, false_loss in _FALSE_LOSS_YEARS.items()
        if m in shown and years & (false_loss | _FALSE_GAIN_YEARS)
    }
    if not affected:
        return None
    return (
        f"En {', '.join(map(str, sorted(set().union(*affected.values()))))} el signo de "
        f"{' y '.join(affected)} no es fiable: en miles de compañías por año contradice a "
        "utilidad_ejercicio, y el patrimonio cambia como indica esta última. Usa "
        "utilidad_ejercicio."
    )


def losses_at_zero_note(metric: str, years: Iterable[int]) -> str | None:
    """For totals of a profit column: the years that leave out most losses."""
    affected = sorted(_LOSSES_AT_ZERO_YEARS.get(metric, frozenset()) & set(years))
    if not affected:
        return None
    return (
        f"En {', '.join(map(str, affected))} la fuente guarda como 0 la mayoría de las pérdidas en "
        f"{metric}: la suma las deja fuera y sale más alta que la real. Usa utilidad_ejercicio "
        "(disponible desde 2010)."
    )


def row_notes(rows: list[dict[str, Any]]) -> list[str]:
    """Notes for company records already passed through flag_row."""
    notes = []
    contradicted = {
        (r["anio"], m)
        for r in rows
        for m in _FALSE_LOSS_YEARS
        if m in r.get("valores_desconocidos", ()) and r.get("utilidad_ejercicio")
    }
    unknown = {
        (r["anio"], m)
        for r in rows
        for m in r.get("valores_desconocidos", ())
        if m not in PLACEHOLDER_RATIOS and (r["anio"], m) not in contradicted
    }
    if unknown:
        notes.append(
            f"En {', '.join(map(str, sorted({y for y, _ in unknown})))} el propio archivo de "
            "Supercías trae 0 en la mayoría de las compañías para "
            f"{', '.join(sorted({m for _, m in unknown}))}: el valor real no se conoce y se "
            "muestra sin dato, no como 0."
        )
    if contradicted:
        notes.append(
            f"En {', '.join(map(str, sorted({y for y, _ in contradicted})))} la fuente trae 0 en "
            f"{' y '.join(sorted({m for _, m in contradicted}))} de compañías con resultado en "
            "utilidad_ejercicio: se muestra sin dato, no como 0. Usa utilidad_ejercicio."
        )
    if any(r["anio"] in (2008, 2009) and r.get("utilidad_an_imp") == 0 for r in rows):
        notes.append(
            "En 2008 y 2009 utilidad_an_imp casi no trae pérdidas: un 0 puede ser una pérdida."
        )
    if any(
        r["anio"] == PLACEHOLDER_YEAR
        and set(PLACEHOLDER_RATIOS) & {*r.get("valores_desconocidos", ())}
        for r in rows
    ):
        notes.append(PLACEHOLDER_NOTE)
    if any(
        r["anio"] >= _SIGNED_FROM_YEAR and r.get(ratio) is not None
        for r in rows
        for ratio in UNSIGNED_RATIOS
    ):
        notes.append(UNSIGNED_RATIOS_NOTE)
    if any(
        r["anio"] >= BREAK_YEAR and r.get(column) is not None
        for r in rows
        for column in BREAK_COLUMNS
    ):
        notes.append(BREAK_NOTE)
    if any("imposible" in why for r in rows for why in r.get("valores_dudosos", {}).values()):
        notes.append(
            "Hay valores imposibles en la fuente, marcados en valores_dudosos: se muestran tal "
            "como los publica Supercías; no los uses como cifras."
        )
    shown = {m for r in rows for m in _FALSE_LOSS_YEARS if r.get(m)}
    years = {r["anio"] for r in rows if any(r.get(m) for m in _FALSE_LOSS_YEARS)}
    negated = negated_profit_note(shown, years)
    if negated:
        notes.append(negated)
    return notes


def row_lines(row: dict[str, Any], indent: str) -> list[str]:
    """Text lines for what flag_row found in one record."""
    lines = []
    unknown = row.get("valores_desconocidos") or []
    zeros = [m for m in unknown if m not in PLACEHOLDER_RATIOS]
    filler = [m for m in unknown if m in PLACEHOLDER_RATIOS]
    if zeros:
        lines.append(f"{indent}Sin dato (la fuente trae 0, valor desconocido): {', '.join(zeros)}")
    if filler:
        lines.append(f"{indent}Sin dato (la fuente trae un relleno): {', '.join(filler)}")
    for metric, why in (row.get("valores_dudosos") or {}).items():
        lines.append(f"{indent}Dudoso — {metric} {row[metric]}: {why}")
    return lines
