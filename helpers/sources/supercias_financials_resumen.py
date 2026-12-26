"""Grouped totals and medians over the Supercías ranking, computed in SQL.

One figure per group (fiscal year, CIIU section or division, province or
company size) instead of thousands of company rows. Every row belongs to one
fiscal year: amounts are never added across years, since assets or equity of
two years are the same money counted twice.

Rows without a financial statement, columns the source never loaded and
impossible values would each ruin a total: the first two are missing values,
and the third are left out and counted (supercias_financials_calidad.py).
"""

from __future__ import annotations

import asyncio
import sqlite3
from typing import Any

from helpers.sources import supercias_financials as sf
from helpers.sources import supercias_financials_calidad as calidad
from helpers.sources.supercias_financials_calidad import AMOUNT_METRICS

DEFAULT_METRIC = "ingresos_ventas"

# SQL key and optional label lookup of each grouping.
GROUPS = {
    "anio": "r.anio",
    "ciiu_seccion": "r.ciiu_n1",
    "ciiu_division": "substr(r.ciiu_n6, 1, 3)",
    "provincia": "c.provincia",
    "tamano": "r.cod_segmento",
}

# From here a group's total says more about one company than about the group.
_DOMINANT_SHARE_PCT = 25


def _value_sql(metric: str) -> str:
    if metric in calidad.UNSIGNED_RATIOS:
        return calidad.signed_ratio_sql(metric)
    # The build already turned uncalculated ratios into NULL.
    return f"r.{metric}" if metric in sf.RATIO_COLUMNS else calidad.value_sql(metric)


def _labels(conn: sqlite3.Connection, group: str) -> dict[Any, str]:
    if group in ("ciiu_seccion", "ciiu_division"):
        length = 1 if group == "ciiu_seccion" else 3
        rows = conn.execute(
            "SELECT ciiu, descripcion FROM ciiu WHERE length(ciiu) = ?", (length,)
        ).fetchall()
        # "DEPURAR" is how Supercías labels codes it has yet to clean up.
        pending = "Actividad por depurar en la fuente"
        labels = {r[0]: " ".join((r[1] or "").split()).rstrip(".") for r in rows}
        return {**labels, "Z": pending, "ZZZ": pending}
    if group == "tamano":
        return dict(conn.execute("SELECT id_segmento, segmento FROM segmentos").fetchall())
    return {}


def _round(value: float | None) -> float | None:
    return round(value, 2) if value is not None else None


def _query(
    agrupar: str, metric: str, anio: int | None, ciiu: str, provincia: str, tamano: str
) -> dict[str, Any]:
    if agrupar not in GROUPS:
        raise ValueError(f"agrupar inválido '{agrupar}'. Disponibles: {', '.join(GROUPS)}")
    is_ratio = metric in sf.RATIO_COLUMNS
    if metric not in AMOUNT_METRICS and not is_ratio:
        raise ValueError(
            f"order_by='{metric}' no se puede resumir. Con agrupar, order_by es la métrica: "
            f"{', '.join(AMOUNT_METRICS)}; o un ratio (solo mediana): {', '.join(sf.RATIO_COLUMNS)}."
        )
    ciiu = ciiu.strip().upper()

    conn = sf._connect()
    try:
        loaded = sf._available_years(conn)
        if anio is not None and anio not in loaded:
            raise sf._year_not_loaded(anio, loaded)
        if anio is None and agrupar != "anio" and loaded:
            anio = loaded[-1]
        years = [anio] if anio is not None else loaded
        if not years:
            raise ValueError("La base local de Supercías no tiene ningún año cargado.")

        if anio is not None:
            if not sf._year_has_data(conn, anio, metric):
                raise ValueError(f"{metric} no tiene datos para {anio}: {sf.COLUMN_COVERAGE_NOTE}")
            by_ciiu = ciiu or agrupar.startswith("ciiu")
            by_size = tamano.strip() or agrupar == "tamano"
            if by_ciiu and not sf._year_has_data(conn, anio, "ciiu_n1"):
                raise ValueError(
                    f"El CIIU no está disponible para {anio}: {sf.COLUMN_COVERAGE_NOTE}"
                )
            if by_size and not sf._year_has_data(conn, anio, "cod_segmento"):
                raise ValueError(
                    f"El tamaño no está disponible para {anio}: {sf.COLUMN_COVERAGE_NOTE}"
                )

        clauses = [f"r.anio IN ({', '.join('?' for _ in years)})"]
        params: list[Any] = list(years)
        filters: dict[str, str] = {}
        if ciiu:
            if (
                len(ciiu) not in (1, 3)
                or not conn.execute("SELECT 1 FROM ciiu WHERE ciiu = ?", (ciiu,)).fetchone()
            ):
                raise ValueError(
                    f"ciiu_n1='{ciiu}' no existe: con agrupar usa la letra de la sección "
                    "(p. ej. C) o la división (letra y dos dígitos, p. ej. C10)."
                )
            clauses.append("r.ciiu_n1 = ?")
            params.append(ciiu[0])
            if len(ciiu) == 3:
                clauses.append("substr(r.ciiu_n6, 1, 3) = ?")
                params.append(ciiu)
            filters["ciiu"] = ciiu
        extra, extra_params, extra_names = sf.company_filters(conn, provincia, tamano)
        clauses += extra
        params += extra_params
        filters.update(extra_names)

        facts = calidad.year_facts(conn)
        not_loaded = set(years) & facts.not_loaded.get(metric, frozenset())
        if metric in calidad.UNSIGNED_RATIOS:
            not_loaded = set(years) - calidad.signed_benchmark_years(years)
        limits = ", ".join("(?, ?)" for _ in years)
        # Only the province needs the registry; without it the full history takes
        # a third less time.
        join = (
            "LEFT JOIN companias c ON c.expediente = r.expediente" if agrupar == "provincia" else ""
        )
        # MAX is the only min/max here, so SQLite takes the bare `expediente`
        # from the row that holds it: the company behind the largest value.
        rows = conn.execute(
            f"""
            WITH tope(anio, tope) AS (VALUES {limits}), base AS (
                SELECT {GROUPS[agrupar]} AS g, r.expediente, r.id_estado_financiero AS ef,
                       {_value_sql(metric)} AS v, coalesce({calidad.impossible_sql(metric)}, 0) AS malo
                FROM ranking r JOIN tope t ON t.anio = r.anio
                {join}
                WHERE {" AND ".join(clauses)}
            ), limpio AS (
                SELECT g, expediente, ef, v, malo, CASE WHEN malo THEN NULL ELSE v END AS w
                FROM base
            ), orden AS (
                SELECT *, ROW_NUMBER() OVER (PARTITION BY g ORDER BY w IS NULL, w) AS pos,
                       COUNT(w) OVER (PARTITION BY g) AS n
                FROM limpio
            )
            SELECT g, COUNT(*) AS companias, COUNT(w) AS con_valor, SUM(v IS NULL) AS sin_valor,
                   SUM(malo) AS excluidos, SUM(w = 0) AS en_cero, SUM(ef IS NULL) AS sin_estado,
                   SUM(w) AS suma, SUM(abs(w)) AS suma_abs, MAX(abs(w)) AS mayor, expediente,
                   AVG(CASE WHEN pos IN ((n + 1) / 2, (n + 2) / 2) THEN w END) AS mediana
            FROM orden GROUP BY g
            """,
            [value for year in years for value in (year, facts.largest.get(year))] + params,
        ).fetchall()
        labels = _labels(conn, agrupar)
    finally:
        conn.close()

    groups: list[dict[str, Any]] = []
    for r in rows:
        year = r["g"] if agrupar == "anio" else anio
        usable = year not in not_loaded
        entry: dict[str, Any] = {
            "grupo": r["g"],
            "nombre": labels.get(r["g"]) if r["g"] is not None else "Sin dato en la fuente",
            "anio": year,
            "suma": _round(r["suma"]) if usable and not is_ratio else None,
            "mediana": _round(r["mediana"]) if usable else None,
            "companias": r["companias"],
            "con_valor": r["con_valor"],
            "sin_valor": r["sin_valor"],
            "excluidos_por_imposibles": r["excluidos"],
            "en_cero": r["en_cero"] or 0,
            "sin_estado_financiero": r["sin_estado"],
        }
        if usable and not is_ratio and r["suma_abs"]:
            # Of the sum of absolute values: a profit total nets gains and losses.
            entry["mayor_compania"] = {
                "expediente": r["expediente"],
                "pct": round(100 * r["mayor"] / r["suma_abs"], 1),
            }
        groups.append(entry)

    if agrupar in ("anio", "tamano"):
        groups.sort(key=lambda e: (e["grupo"] is None, e["grupo"] or 0))
    else:
        key = "mediana" if is_ratio else "suma"
        groups.sort(key=lambda e: (e["grupo"] is None, e[key] is None, -(e[key] or 0)))

    return {
        "anio": anio,
        "agrupar": agrupar,
        "metrica": metric,
        "unidad": "razón" if is_ratio else "personas" if metric == "n_empleados" else "USD",
        "filtros": filters,
        "total": len(groups),
        "grupos": groups,
        "notas": _notes(agrupar, metric, years, loaded, groups, not_loaded, filters),
    }


def _notes(
    agrupar: str,
    metric: str,
    years: list[int],
    loaded: list[int],
    groups: list[dict[str, Any]],
    not_loaded: set[int],
    filters: dict[str, str],
) -> list[str]:
    is_ratio = metric in sf.RATIO_COLUMNS
    notes = [
        (
            "'sin valor' son compañías listadas sin ese dato: no cuentan como 0. "
            "'en 0' son ceros que figuran en la fuente y sí entran en la mediana."
        )
    ]
    if is_ratio:
        notes.append("Es un ratio: se da solo la mediana, porque sumar ratios no significa nada.")
    if loaded[-1] in years:
        notes.append(
            f"{loaded[-1]} es el año fiscal más reciente y puede estar incompleto: "
            "faltarían las compañías que aún no presentan balances."
        )
    if metric in calidad.UNSIGNED_RATIOS:
        notes.append(f"Mediana de {calidad.signed_name(metric)}. {calidad.UNSIGNED_RATIOS_NOTE}")
        if not_loaded & {2020, 2021}:
            notes.append(
                "Mediana omitida en 2020 y 2021: cerca de un tercio de las compañías con ganancia no "
                "tiene una utilidad_neta fiable esos años."
            )
    if metric in calidad.PLACEHOLDER_RATIOS and calidad.PLACEHOLDER_YEAR in not_loaded:
        notes.append(calidad.PLACEHOLDER_NOTE)
    if not_loaded and not is_ratio:
        notes.append(
            f"Suma y mediana omitidas en {sf.format_years(sorted(not_loaded))}: la fuente trae "
            f"{metric} en 0 para casi todas las compañías de ese año (dato no cargado, no un cero real)."
        )
    excluded = sum(g["excluidos_por_imposibles"] for g in groups)
    if excluded:
        notes.append(
            f"Se excluyeron {excluded} valor(es) imposibles en la fuente ({calidad.impossible_rule(metric)})."
        )
    if metric == "n_empleados":
        notes.append(
            "Empleados es autorreportado y aún contiene cifras inverosímiles (p. ej. 100.002 "
            "en una sola compañía): para comparar usa la mediana."
        )
    negated = calidad.negated_profit_note([metric], years)
    if negated:
        notes.append(negated)
    zeroed = calidad.losses_at_zero_note(metric, set(years) - not_loaded)
    if zeroed:
        notes.append(zeroed)
    if metric in calidad.BREAK_COLUMNS:
        notes.append(calidad.BREAK_NOTE)
    if metric in sf.UNRELIABLE_RATIOS:
        notes.append(sf.UNRELIABLE_RATIOS_NOTE)
    dominated = [
        _group_name(g, agrupar, short=True)
        for g in groups
        if (g.get("mayor_compania") or {}).get("pct", 0) >= _DOMINANT_SHARE_PCT
    ]
    if dominated:
        notes.append(
            f"Una sola compañía aporta el {_DOMINANT_SHARE_PCT}% o más de la suma en: "
            f"{', '.join(dominated)}. Puede ser real o un error de la fuente; revísala con "
            "get_financials(expediente)."
        )
    if agrupar == "anio" and len(years) > 1:
        missing = sorted(set(years) - {g["grupo"] for g in groups if g["con_valor"]})
        if missing:
            notes.append(
                f"Sin dato para esta consulta en {sf.format_years(missing)}. "
                f"{sf.COLUMN_COVERAGE_NOTE}"
            )
        notes.append(
            "El número de compañías que reportan cambia mucho entre años, así que la suma no "
            "mide solo crecimiento."
            + (" Dólares corrientes, sin ajustar por inflación." if _is_usd(metric) else "")
        )
    if agrupar == "provincia" or "provincia" in filters:
        notes.append(
            "La provincia es la del directorio actual de la compañía, no la que tenía cada año; "
            "las compañías que ya no figuran en él no tienen provincia."
        )
    return notes


def _group_name(group: dict[str, Any], agrupar: str, short: bool = False) -> str:
    code, name = group["grupo"], group["nombre"]
    if code is None or (agrupar == "tamano" and name):
        return name
    return str(code) if short or not name else f"{code} — {name}"


def _is_usd(metric: str) -> bool:
    return metric in AMOUNT_METRICS and metric != "n_empleados"


async def summarize_ranking(
    agrupar: str,
    metric: str = DEFAULT_METRIC,
    anio: int | None = None,
    ciiu: str = "",
    provincia: str = "",
    tamano: str = "",
) -> dict[str, Any]:
    """Sum, median and company counts of one metric per group.

    Args:
        agrupar: One of GROUPS. "anio" covers every loaded year unless `anio`
            is given; the others cover one year, the latest by default.
        metric: An amount in AMOUNT_METRICS, or a ratio (median only).
        anio: Fiscal year; raises YearNotLoaded if it isn't in the DB.
        ciiu: CIIU section ("C") or division ("C10") filter.
        provincia: Province filter, accents and case ignored.
        tamano: Company size filter (micro, pequeña, mediana, grande).
    """
    return await asyncio.to_thread(_query, agrupar, metric, anio, ciiu, provincia, tamano)


def _figure(value: float | None, unit: str) -> str:
    if value is None:
        return "sin dato"
    if unit == "USD":
        return f"USD {value:,.2f}"
    return f"{value:,.2f}" if unit == "razón" else f"{value:,.10g}"


def summary_text(data: dict[str, Any]) -> str:
    unit = data["unidad"]
    title = f"Resumen Supercías — {data['metrica']} por {data['agrupar']}"
    if data["anio"] is not None:
        title += f" — año fiscal {data['anio']}"
    parts = [title]
    if data["filtros"]:
        parts.append("Filtros: " + ", ".join(f"{k}={v}" for k, v in data["filtros"].items()))
    parts += sf.bulk_copy_lines(data) + sf.stale_warning_lines(data)
    parts += [f"Nota: {nota}" for nota in data["notas"]] + [""]
    if not data["grupos"]:
        return "\n".join([*parts, "Sin compañías con esos filtros."])
    for g in data["grupos"]:
        name = _group_name(g, data["agrupar"])
        figures = [] if unit == "razón" else [f"suma {_figure(g['suma'], unit)}"]
        figures.append(f"mediana {_figure(g['mediana'], unit)}")
        counts = [
            f"{g['companias']:,} compañías",
            f"{g['con_valor']:,} con valor",
            f"{g['sin_valor']:,} sin valor",
            f"{g['en_cero']:,} en 0",
        ]
        if g["excluidos_por_imposibles"]:
            counts.append(f"{g['excluidos_por_imposibles']:,} excluidas")
        if g.get("mayor_compania"):
            mayor = g["mayor_compania"]
            counts.append(f"la mayor (expediente {mayor['expediente']}) pesa {mayor['pct']}%")
        parts += [f"{name}: {' · '.join(figures)}", f"   {' · '.join(counts)}"]
    return "\n".join(parts)
