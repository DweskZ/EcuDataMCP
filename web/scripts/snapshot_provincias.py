"""The figures by province of "Ecuador en datos" (datos.html).

Run by snapshot_datos.py like every other item. Each function returns one item:
``series`` holds, for each measure, the points of "Ecuador" and of each province;
``puntos`` repeats the national points of the first one, which is what the rule
against older files compares. Points are [period, value], and [year, value, low,
high] for the figures INEC estimates from a survey, with its 95 % interval. Only
the periods that the page shows are kept: the tools give the rest.

Every name goes through ``province``: the five sources write them in four ways,
and a table with a province missing is an error, not a page with a hole.
"""

from __future__ import annotations

import math
import re
import unicodedata
from collections.abc import Awaitable, Callable
from typing import Any

from snapshot_economia import Caller, month_of

Series = dict[str, list[list[Any]]]  # "Ecuador" or a province -> its points.

COUNTRY = "Ecuador"
PROVINCES = (
    "Azuay",
    "Bolívar",
    "Cañar",
    "Carchi",
    "Chimborazo",
    "Cotopaxi",
    "El Oro",
    "Esmeraldas",
    "Galápagos",
    "Guayas",
    "Imbabura",
    "Loja",
    "Los Ríos",
    "Manabí",
    "Morona Santiago",
    "Napo",
    "Orellana",
    "Pastaza",
    "Pichincha",
    "Santa Elena",
    "Santo Domingo de los Tsáchilas",
    "Sucumbíos",
    "Tungurahua",
    "Zamora Chinchipe",
)
IESS_PAGE = "https://www.iess.gob.ec/visor-afiliados-activos/"
# INEC replaces the files of this publication each year: "ENEMDU Anual".
ENEMDU_YEAR = "30047"
LABOUR = {"adecuado": "Empleo Adecuado/Pleno", "desempleo": "Desempleo"}
POVERTY = {"pobreza": "Pobreza por ingresos"}
ESTIMATE = ("Indicador", "Límite inferior", "Límite superior")


def plain(name: str) -> str:
    """Upper case, without accents or spaces around."""
    letters = unicodedata.normalize("NFD", name.strip().upper())
    return "".join(c for c in letters if not unicodedata.combining(c))


NAMES = {plain(name): name for name in PROVINCES} | {
    "SANTO DOMINGO": "Santo Domingo de los Tsáchilas",
}


def year_before(month: str) -> str:
    return f"{int(month[:4]) - 1}{month[4:]}"


def province(name: str) -> str | None:
    return NAMES.get(plain(name))


def complete(series: dict[str, Series], but: tuple[str, ...] = ()) -> dict[str, Series]:
    """The same series, or an error that names what a measure lacks."""
    for measure, places in series.items():
        gone = {COUNTRY, *PROVINCES} - set(but) - {k for k, points in places.items() if points}
        if gone:
            raise ValueError(f"{measure} has no figures for {', '.join(sorted(gone))}")
    return series


def item(series: dict[str, Series], tool: str, args: dict, url: str) -> dict:
    first = next(iter(series.values()))
    return {
        "puntos": [point[:2] for point in first[COUNTRY]],
        "series": series,
        "llamada": {"tool": tool, "args": args},
        "url": url,
    }


# %% BCE: production and population


async def fetch_production(call: Caller) -> dict:
    """Gross value added (millions of dollars), population and the first per person."""
    page = await call(
        "get_bce_pagina_archivos",
        catalogo="cuentas_nacionales",
        pagina_id="cuadros-de-resultados-cuentas-nacionales-anuales-regionales",
    )
    # The newest file comes first.
    url = next(f["url"] for f in page["archivos"] if f["titulo"].startswith("VAB per cápita prov"))
    args = {"url": url, "member": "", "sheet": "VAB per cápita provincial", "rows": 40}
    table = await call("read_zip_member", **args)

    # One header for four blocks: value added, population, per person and its change.
    years = [h[:4] for h in table["headers"][2:]]
    size = next(i for i in range(1, len(years)) if years[i] == years[0])
    blocks = {"vab": 0, "poblacion": size, "por_habitante": 2 * size}
    found: dict[str, Series] = {measure: {} for measure in blocks}
    for row in table["rows"]:
        place = COUNTRY if plain(row[1]) == "VALOR AGREGADO BRUTO" else province(row[1])
        if place is None:
            continue
        for measure, start in blocks.items():
            scale = 1000 if measure == "vab" else 1
            cell = row[2 + start + size - 1]
            found[measure][place] = [[years[size - 1], round(float(cell) / scale, 2)]]
    return item(complete(found), "read_zip_member", args, url) | {
        "provisional": "(p)" in table["headers"][2 + size - 1]
    }


# %% IESS: members


async def fetch_members(call: Caller) -> dict:
    """Active members by month. The country includes employers abroad and unplaced ones."""
    day, place, count = (
        "CALENDARIO.Fecha",
        "PROVINCIAS.Provincia",
        "Medidas.Número Afiliados [medida]",
    )
    args = {
        "indicador": "afiliados_activos",
        "fuente": "iess",
        "campos": [day, place, count],
        "limite": 5000,
    }
    data = await call("query_sut_indicador", **args)
    if data["truncado"]:
        raise ValueError("the IESS answer is cut")
    total: dict[str, int] = {}
    found: Series = {name: [] for name in PROVINCES}
    for row in sorted(data["filas"], key=lambda r: r[day]):
        month = row[day][:7]
        total[month] = total.get(month, 0) + row[count]
        name = province(row[place])
        if name:
            found[name].append([month, row[count]])
    found[COUNTRY] = [[month, n] for month, n in total.items()]
    last = found[COUNTRY][-1][0]
    late = [name for name in PROVINCES if not found[name] or found[name][-1][0] != last]
    if late:
        raise ValueError(f"no IESS members in {last} for {', '.join(late)}")
    shown = {
        name: [p for p in points if p[0] in (last, year_before(last))]
        for name, points in found.items()
    }
    return item({"afiliados": shown}, "query_sut_indicador", args, IESS_PAGE)


# %% SRI: taxes


def provinces_of(rows: list[list[str]]) -> dict[str, list[str]]:
    """The rows of the provinces in a table that lists each one and then its cantons.

    Nothing marks them, and Bolívar or Loja name a province and also a canton: a
    province is the row whose total is the sum of the rows that follow it."""
    found: dict[str, list[str]] = {}
    i = 0
    while i < len(rows) and rows[i][0]:
        total, cantons, j = float(rows[i][-1]), 0.0, i + 1
        while j < len(rows) and rows[j][-1] and not math.isclose(cantons, total, abs_tol=1):
            cantons += float(rows[j][-1])
            j += 1
        if not math.isclose(cantons, total, abs_tol=1):
            break  # The national total: nothing follows it.
        name = province(rows[i][0])
        if name:
            found[name] = rows[i]
        i = j
    return found


async def fetch_taxes(call: Caller) -> dict:
    """Taxes collected by month of this year (millions of dollars), by tax domicile."""
    files = await call("search_archivos", fuente="sri_recaudacion", query="provincia")
    file = files["archivos"][0]
    month, year = re.search(r"([a-z]{3})[a-z]*[ _]?(20\d\d)", file["titulo"].lower()).groups()
    last = month_of(month, year)
    args = {"url": file["url"], "member": "", "sheet": "Recaudación cantones", "rows": 500}
    table = await call("read_zip_member", **args)

    months = [f"{year}-{h[:2]}" for h in table["headers"] if re.match(r"\d\d_", h)]
    months = [m for m in months if m <= last]
    rows = provinces_of(table["rows"])
    rows[COUNTRY] = next(r for r in table["rows"] if plain(r[0]).startswith("TOTAL"))
    found = {
        name: [
            [period, round(float(cell or 0) / 1e6, 4)]
            for period, cell in zip(months, row[1 : 1 + len(months)], strict=True)
        ]
        for name, row in rows.items()
    }
    for name, row in rows.items():
        # Months after the one in the title would be in the total and not in the sum.
        if not math.isclose(math.fsum(v for _, v in found[name]), float(row[-1]) / 1e6, abs_tol=1):
            raise ValueError(f"the months of {name} do not add up to its total")
    return item(complete({"impuestos": found}), "read_zip_member", args, file["url"])


# %% INEC: jobs and poverty


def percent(cell: str) -> float:
    """INEC writes most years as fractions and some as '37.1%'."""
    cell = cell.strip()
    return float(cell[:-1]) if cell.endswith("%") else round(float(cell) * 100, 2)


async def fetch_survey(
    call: Caller, file: str, measures: dict[str, str], but: tuple[str, ...] = ()
) -> dict:
    """Annual figures of the ENEMDU survey, as INEC publishes them, for its last year."""
    page = await call("get_inec_publicacion_archivos", post=ENEMDU_YEAR)
    url = next(
        f["url"]
        for f in page["archivos"]
        if "tabulados" in f["label"].lower() and "excel" in f["label"].lower()
    )
    members = await call("list_zip_contents", url=url)
    member = next(m["name"] for m in members["members"] if file in m["name"])
    args = {"url": url, "member": member, "sheet": "1. Estimadores", "rows": 500}
    rows: list[list[str]] = []
    while True:  # A long table comes in pages.
        table = await call("read_zip_member", **args, offset=len(rows))
        rows += table["rows"]
        if not table["truncated"] or not table["rows"]:
            break

    places = {
        i: name
        for i, head in enumerate(table["headers"])
        if (name := COUNTRY if head.strip() == "Total" else province(head))
    }
    wanted = {label: measure for measure, label in measures.items()}
    cells: dict[tuple, float] = {}
    for row in rows:
        if row[1] in wanted and row[2] in ESTIMATE:
            for i, name in places.items():
                if row[i].strip():
                    cells[wanted[row[1]], name, row[0], row[2]] = percent(row[i])
    last = max(row[0] for row in rows if row[1] in wanted)
    found: dict[str, Series] = {measure: {} for measure in measures}
    for measure, name, year, kind in cells:
        if year == last and kind == ESTIMATE[0]:
            point = [year, *(cells[measure, name, year, k] for k in ESTIMATE)]
            found[measure][name] = [point]
    return item(complete(found, but), "read_zip_member", args, url)


def plan(call: Caller) -> dict[str, Callable[[], Awaitable[dict]]]:
    return {
        "produccion": lambda: fetch_production(call),
        "empleo": lambda: fetch_survey(call, "Mercado_Laboral", LABOUR),
        # INEC leaves Galápagos out of its poverty figures.
        "pobreza": lambda: fetch_survey(call, "Pobreza", POVERTY, ("Galápagos",)),
        "afiliados": lambda: fetch_members(call),
        "impuestos": lambda: fetch_taxes(call),
    }
