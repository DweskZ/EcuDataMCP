"""The figures behind the economy part of "Ecuador en datos" (datos.html).

snapshot_datos.py runs these fetches with its own, so they share the daily run
and the rule that a failed item keeps its previous version. Each function
returns one item: the values by period ("2026-11" or "2026-T3"), the call that
produced them and the source link. web/economia.py turns them into the page.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from typing import Any

Caller = Callable[..., Awaitable[dict]]
Points = list[list[Any]]

BCE_FILES = "https://contenido.bce.fin.ec/wp-content/uploads/ESTADISTICAS-ECONOMICAS/indicadores/"
BCE_DATA = "https://contenido.bce.fin.ec/bcedata/"

SHOWN = 48  # Months in a chart; a change over a year needs 12 more.

# Item -> (archivo, codigo, number of latest points).
SERIES = {
    "exportaciones": ("datos_cxt.json", "val_var0003", SHOWN + 12),
    "saldo_comercial": ("datos_cxt.json", "val_var0001", SHOWN + 12),
    "saldo_no_petrolero": ("datos_cxt.json", "val_var0002", 24),
    "remesas": ("datos_bpa.json", "542", 24),
    "crudo": ("datos_hid.json", "val_var2510", SHOWN),
    "reservas": ("datos.json", "805", SHOWN),
    "credito": ("datos.json", "1691", SHOWN + 12),
    "tasa_activa": ("datos.json", "2345", SHOWN),
    "tasa_pasiva": ("datos.json", "2344", SHOWN),
    # From January of last year to the latest month, whichever that is.
    "resultado_fiscal": ("datos_fiscales.json", "val_ind_0003", 24),
}
LABOUR = {
    "adecuado": "nacional\\empleo adecuado/pleno",
    "subempleo": "nacional\\subempleo",
    "desempleo": "nacional\\desempleo",
}
# Rows of the quarterly accounts that are not industries.
NOT_INDUSTRIES = (
    "Producto Interno Bruto",
    "Gasto de Consumo",
    "Formación Bruta",
    "Exportaciones",
    "Importaciones",
    "VAB Total",
    "Impuestos Netos",
)
MONTHS = ("ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic")
QUARTERS = {"I": 1, "II": 2, "III": 3, "IV": 4}


def month_ago(months: int) -> str:
    """The month this many before the current one in Ecuador, as YYYY-MM."""
    today = datetime.now(UTC) - timedelta(hours=5)
    count = today.year * 12 + today.month - 1 - months
    return f"{count // 12}-{count % 12 + 1:02d}"


def month_of(name: str, year: str) -> str:
    """('Septiembre', '2026') -> '2026-09'. The BCE also writes 'Sep' and 'sep'."""
    return f"{int(year)}-{MONTHS.index(name.strip().lower()[:3]) + 1:02d}"


def period_of(day: str, quarterly: bool) -> str:
    """A quarter comes as its first day in some files and as its last in others."""
    year, month = day[:4], int(day[5:7])
    return f"{year}-T{(month + 2) // 3}" if quarterly else f"{year}-{month:02d}"


def points_of(values: dict[str, Any], period: Callable[[str], str]) -> Points:
    """Periods and values, without the periods that have none."""
    return [[period(p), round(float(v), 4)] for p, v in values.items() if v is not None]


def item(points: Points, tool: str, args: dict, url: str, **more: Any) -> dict:
    if not points:
        raise RuntimeError(f"{tool} returned no points for {args}")
    return {"puntos": points, "llamada": {"tool": tool, "args": args}, "url": url, **more}


async def daily_file(call: Caller, archivo: str, codigo: str, n: int) -> tuple[dict, dict]:
    args = {"archivo": archivo, "codigo": codigo, "ultimos_n": n}
    data = await call("get_bce_indicador_diario", **args)
    if data.get("fechas_en_conflicto"):
        # Nothing in the file says which of the two values is right.
        raise ValueError(f"BCE {archivo}/{codigo} gives two values for one date")
    return data, args


async def fetch_series(call: Caller, archivo: str, codigo: str, n: int) -> dict:
    data, args = await daily_file(call, archivo, codigo, n)
    quarterly = data["periodicidad"] == "T"
    points = [
        [period_of(row["fecha"], quarterly), round(float(str(row["valor"]).strip()), 4)]
        for row in data["datos"]
    ]
    return item(points, "get_bce_indicador_diario", args, BCE_FILES + archivo)


async def fetch_inflation(call: Caller) -> dict:
    """The only file with several values a date: monthly and annual changes."""
    data, args = await daily_file(call, "datos_ipc.json", "val_var5", SHOWN)
    changes = {
        kind: [
            [period_of(row["fecha"], False), round(float(row["valores"][kind]), 4)]
            for row in data["datos"]
        ]
        for kind in ("Anual", "Mensual")
    }
    return item(
        changes["Anual"],
        "get_bce_indicador_diario",
        args,
        BCE_FILES + "datos_ipc.json",
        mensual=changes["Mensual"],
    )


async def bcedata(call: Caller, group: int, frequency: str, unit: str, since: str) -> tuple:
    args = {"id_grupo": group, "frecuencia": frequency, "unidad": unit, "desde": since}
    return await call("get_indicador_bce", **args), args


async def fetch_gdp(call: Caller) -> dict:
    """Change of GDP and of each industry against the quarter before."""
    # Seven years give 24 changes over a year, wherever in the year we are.
    data, args = await bcedata(call, 95, "Trimestral", "Porcentaje", month_ago(84))

    def quarter(period: str) -> str:
        year, number = period.split("-")
        return f"{year}-T{QUARTERS[number]}"

    rows = {s["label"]: points_of(s["valores"], quarter) for s in data["series"]}
    return item(
        rows["Producto Interno Bruto (PIB)"],
        "get_indicador_bce",
        args,
        BCE_DATA,
        industrias={
            name: points[-4:]
            for name, points in rows.items()
            if not name.startswith(NOT_INDUSTRIES)
        },
    )


def bcedata_month(period: str) -> str:
    return month_of(*period.split(" "))


async def fetch_labour(call: Caller) -> dict:
    data, args = await bcedata(call, 68, "Mensual", "Porcentaje", month_ago(SHOWN))
    rows = {s["ruta"]: points_of(s["valores"], bcedata_month) for s in data["series"]}
    found = {name: rows[path] for name, path in LABOUR.items()}
    return item(found.pop("adecuado"), "get_indicador_bce", args, BCE_DATA, **found)


async def fetch_country_risk(call: Caller) -> dict:
    data, args = await bcedata(call, 8, "Mensual", "Puntos Básicos", month_ago(SHOWN))
    average = next(s for s in data["series"] if "Promedio" in s["label"])
    points = points_of(average["valores"], bcedata_month)
    return item(points, "get_indicador_bce", args, BCE_DATA)


async def fetch_activity(call: Caller) -> dict:
    """IMAEc, the monthly activity index: its change over a year, seasonally adjusted."""
    page = await call(
        "get_bce_pagina_archivos",
        catalogo="cuentas_nacionales",
        pagina_id="imaec-cuadros-de-resultados",
    )
    url = next(f["url"] for f in page["archivos"] if f["formato"] == "XLSX")
    args = {"url": url, "member": "", "sheet": "Of_Ivol_ajus_clas_vY", "rows": 500}
    table = await call("read_zip_member", **args)
    column = table["headers"].index("IMAEc")
    points = []
    for row in table["rows"]:
        year, dot, month = row[0].partition(".")
        if dot and year.isdigit() and row[column]:
            points.append([month_of(month, year), round(float(row[column]), 4)])
    return item(points[-SHOWN:], "read_zip_member", args, url)


async def fetch_foreign_debt(call: Caller) -> dict:
    """Public foreign debt at the end of each month, in dollars and as a share of GDP."""
    args = {"table_id": "iem-331-e", "desde": month_ago(16), "rows": 24}
    data = await call("get_bce_iem_table", **args)
    heads = data["encabezados"]
    balance = next(i for i, h in enumerate(heads) if h.startswith("SALDO FINAL — TOTAL"))
    share = next(i for i, h in enumerate(heads) if "Porcentajes del PIB" in h)
    dollars, percent = [], []
    for row in data["filas"]:
        year, space, month = row[0].partition(" ")
        if not space:
            continue  # The total of a year.
        period = month_of(month, year)
        dollars.append([period, round(float(row[balance]), 4)])
        percent.append([period, round(float(row[share]), 4)])
    return item(percent, "get_bce_iem_table", args, data["tabla"]["url"], millones=dollars)


async def fetch_calendar(call: Caller) -> dict:
    """What the BCE says it will publish, and how far its calendar goes."""
    args = {"solo_proximas": True, "limit": 200}
    data = await call("search_bce_calendario", **args)
    return {
        "hasta": data["calendario_hasta"],
        "publicaciones": [
            {k: p[k] for k in ("fecha", "nombre", "periodicidad", "periodo_referencia")}
            for p in data["publicaciones"]
        ],
        "llamada": {"tool": "search_bce_calendario", "args": args},
        "url": data["url_pagina"],
    }


def plan(call: Caller) -> dict[str, Callable[[], Awaitable[dict]]]:
    items: dict[str, Callable[[], Awaitable[dict]]] = {
        name: (lambda s=series: fetch_series(call, *s)) for name, series in SERIES.items()
    }
    return items | {
        "pib": lambda: fetch_gdp(call),
        "actividad": lambda: fetch_activity(call),
        "inflacion": lambda: fetch_inflation(call),
        "empleo": lambda: fetch_labour(call),
        "riesgo_pais": lambda: fetch_country_risk(call),
        "deuda_externa": lambda: fetch_foreign_debt(call),
        "calendario": lambda: fetch_calendar(call),
    }
