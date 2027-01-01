"""The economy part of datos.html: figures, sentences and charts from datos.json.

scripts/snapshot_economia.py fetches the figures. No figure or verb is typed
here: each one is read or computed from the snapshot, and each sentence takes its
words from the figures, so new data cannot leave a false one. Figures are only
compared when they are of the periods the sentence names. A section whose
figures are missing says so and leaves the rest of the page alone.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from formato import MONTHS, format_fetched, format_long_date, format_number
from markupsafe import Markup, escape

Values = dict[str, float]  # Period ("2026-11" or "2026-T3") -> value.

SHOWN = 48  # Months in a chart.
OLD = timedelta(days=4)  # The site refreshes daily; over a long weekend nothing is wrong.
MINUS = "\N{MINUS SIGN}"
NBSP = "\u00a0"  # Keeps a number and its unit on one line.

ORDINALS = {
    "es": ("primer", "segundo", "tercer", "cuarto"),
    "en": ("first", "second", "third", "fourth"),
}
# The BCE's names of the 20 industries of the quarterly accounts.
INDUSTRIES_EN = {
    "Agricultura ganadería y silvicultura": "Farming, livestock and forestry",
    "Pesca y acuicultura": "Fishing and aquaculture",
    "Explotación de minas y canteras": "Oil and mining",
    "Manufactura de productos alimenticios": "Food manufacturing",
    "Manufactura de productos no alimenticios": "Other manufacturing",
    "Refinados de petróleo": "Oil refining",
    "Suministro de electricidad y agua": "Electricity and water",
    "Construcción": "Construction",
    "Comercio": "Trade",
    "Transporte y almacenamiento": "Transport and storage",
    "Alojamiento y comidas": "Hotels and restaurants",
    "Información y comunicación": "Information and communication",
    "Actividades financieras y de seguros": "Finance and insurance",
    "Actividades inmobiliarias": "Real estate",
    "Actividades profesionales técnicas": "Professional services",
    "Administración pública": "Public administration",
    "Enseñanza": "Education",
    "Salud y asistencia social": "Health and social care",
    "Arte entretenimiento y otras actividades de servicios": "Arts and other services",
    "Actividades de los Hogares como empleadores": "Households as employers",
}
INDUSTRIES_ES = {
    "Agricultura ganadería y silvicultura": "Agricultura, ganadería y silvicultura",
    "Explotación de minas y canteras": "Petróleo y minas",
    "Manufactura de productos alimenticios": "Manufactura de alimentos",
    "Manufactura de productos no alimenticios": "Otra manufactura",
    "Actividades profesionales técnicas": "Servicios profesionales",
    "Arte entretenimiento y otras actividades de servicios": "Arte y otros servicios",
    "Actividades de los Hogares como empleadores": "Hogares como empleadores",
}
# Start or part of a name in the BCE's calendar -> its name here and its section.
RELEASES = (
    ("Reporte del IMAEc", "Actividad mensual (IMAEc)", "Monthly activity (IMAEc)", "actividad"),
    ("Cuentas Nacionales Trimestrales", "PIB trimestral", "Quarterly GDP", "actividad"),
    ("Presentación de Inflación", "Inflación", "Inflation", "precios"),
    ("Balanza Comercial por Productos", "Comercio exterior", "Foreign trade", "externo"),
    ("Reporte de las Remesas", "Remesas", "Remittances", "externo"),
    ("Cifras Petroleras", "Cifras petroleras", "Oil figures", "petroleo"),
    (
        "Reporte Mensual de Reservas Internacionales",
        "Reservas internacionales",
        "International reserves",
        "dinero",
    ),
    (
        "Sector Público No Financiero",
        "Resultado del sector público",
        "Public sector balance",
        "publico",
    ),
)


# %% Periods and arithmetic


def values(item: dict, key: str = "puntos") -> Values:
    return dict(item[key])


def month_before(period: str, months: int) -> str:
    count = int(period[:4]) * 12 + int(period[5:7]) - 1 - months
    return f"{count // 12}-{count % 12 + 1:02d}"


def quarter_before(period: str, quarters: int) -> str:
    count = int(period[:4]) * 4 + int(period[-1]) - 1 - quarters
    return f"{count // 4}-T{count % 4 + 1}"


def before(period: str, steps: int) -> str:
    return (quarter_before if "T" in period else month_before)(period, steps)


def year_before(period: str) -> str:
    return f"{int(period[:4]) - 1}{period[4:]}"


def change_over_year(data: Values) -> Values:
    """Percent change over a year, where both periods have a figure."""
    return {
        p: (v / data[past] - 1) * 100 for p, v in data.items() if (past := year_before(p)) in data
    }


def last_12(data: Values) -> Values:
    """The sum of each month and the 11 before it, where all have a figure."""
    found = {}
    for period in data:
        year = [data.get(month_before(period, n)) for n in range(12)]
        if None not in year:
            found[period] = math.fsum(v for v in year if v is not None)
    return found


def chained(quarterly: Values) -> Values:
    """Change over a year from the changes of its four quarters.

    The BCE publishes the quarterly changes before it updates its own file of
    changes over a year; both come from the same seasonally adjusted series."""
    found = {}
    for period in quarterly:
        year = [quarterly.get(quarter_before(period, n)) for n in range(4)]
        if None not in year:
            found[period] = (math.prod(1 + v / 100 for v in year if v is not None) - 1) * 100
    return found


# %% Words


class Words:
    def __init__(self, lang: str):
        self.lang = lang

    def say(self, es: str, en: str) -> str:
        return es if self.lang == "es" else en

    def number(self, value: float, decimals: int = 0) -> str:
        """Without the sign of a value that rounds to zero."""
        text = format_number(abs(value), decimals, self.lang)
        return MINUS + text if round(value, decimals) < 0 else text

    def percent(self, value: float, decimals: int = 1) -> str:
        return self.number(value, decimals) + self.say(f"{NBSP}%", "%")

    def signed(self, value: float, decimals: int = 1) -> str:
        return ("+" if round(value, decimals) > 0 else "") + self.percent(value, decimals)

    def millions(self, value: float) -> str:
        """The amounts come in millions of dollars."""
        sign, amount = (MINUS if round(value) < 0 else ""), format_number(abs(value), 0, self.lang)
        return f"{sign}US${NBSP}{amount}" + self.say(" millones", " million")

    def dollars(self, value: float) -> str:
        return f"US${NBSP}" + self.number(value, 2)

    def period(self, period: str) -> str:
        year = period[:4]
        if "T" in period:
            name = ORDINALS[self.lang][int(period[-1]) - 1]
            return self.say(f"{name} trimestre de {year}", f"{name} quarter of {year}")
        month = MONTHS[self.lang][int(period[5:7]) - 1]
        return self.say(f"{month} de {year}", f"{month} {year}")

    def the(self, period: str) -> str:
        """As it goes after 'en' or 'in'."""
        article = self.say("el ", "the ") if "T" in period else ""
        return article + self.period(period)

    def day(self, day: str) -> str:
        return format_long_date(day, self.lang)

    def moved(self, value: float, up: str, down: str, decimals: int = 1) -> str:
        """'subió 1,8 %', or that it did not change once rounded."""
        if round(value, decimals) == 0:
            return self.say("no cambió", "did not change")
        return f"{up if value > 0 else down} {self.percent(abs(value), decimals)}"


# %% Charts


@dataclass
class Line:
    name: str
    values: Values


def ticks(low: float, high: float) -> list[float]:
    """Four to six round numbers around the data."""
    span = (high - low) or abs(high) or 1.0
    size = 10 ** math.floor(math.log10(span / 4))
    step = next(m * size for m in (1, 2, 2.5, 5, 10) if span / (m * size) <= 5)
    first, last = math.floor(low / step + 1e-9), math.ceil(high / step - 1e-9)
    return [n * step for n in range(first, max(last, first + 1) + 1)]


def chart(
    title: str,
    lines: list[Line],
    w: Words,
    show: Callable[[float], str],
    columns: bool = False,
    zero: bool = True,
) -> Markup:
    """Lines or columns by month or quarter, the figure of each one on pointing at it,
    and a table with all of them."""
    end = max(max(line.values) for line in lines)
    start = min(min(line.values) for line in lines)
    periods = [end]
    while periods[0] > start and len(periods) < SHOWN:
        periods.insert(0, before(periods[0], 1))
    drawn = [line.values[p] for line in lines for p in periods if p in line.values]
    marks = ticks(min([0.0, *drawn] if zero else drawn), max([0.0, *drawn] if zero else drawn))
    low, span = marks[0], marks[-1] - marks[0]

    def height(value: float) -> float:
        return (value - low) / span * 100

    # Of the step, not of one mark: the second mark can be zero and hide a half step.

    step = marks[1] - marks[0]
    decimals = next(d for d in range(4) if d == 3 or abs(step * 10**d - round(step * 10**d)) < 1e-6)
    grid = "".join(
        f'<p{" class=zero" if mark == 0 and low < 0 else ""} style="bottom:{height(mark):.2f}%">'
        f"{w.number(mark, decimals)}</p>"
        for mark in marks
    )
    wide = 100 / len(periods)
    shapes = ""
    if columns:
        for i, period in enumerate(periods):
            if (value := lines[0].values.get(period)) is not None:
                bottom, top = sorted((height(0), height(value)))
                shapes += (
                    f"<b{' class=down' if value < 0 else ''} "
                    f'style="left:{(i + 0.15) * wide:.2f}%;width:{0.7 * wide:.2f}%;'
                    f'bottom:{bottom:.2f}%;height:{top - bottom:.2f}%"></b>'
                )
    else:
        for n, line in enumerate(lines):
            # A period without a figure breaks the line.
            runs: list[list[str]] = [[]]
            for i, period in enumerate(periods):
                if (value := line.values.get(period)) is None:
                    runs.append([])
                else:
                    runs[-1].append(f"{(i + 0.5) * wide * 10:.1f},{1000 - height(value) * 10:.1f}")
            shapes += "".join(
                f'<polyline class="line{n}" points="{" ".join(run)}"/>'
                for run in runs
                if len(run) > 1
            )
        shapes = (
            '<svg viewBox="0 0 1000 1000" preserveAspectRatio="none" aria-hidden="true">'
            f"{shapes}</svg>"
        )

    none = w.say("sin dato", "no figure")

    def cell(line: Line, period: str) -> str:
        return show(line.values[period]) if period in line.values else none

    def note(period: str) -> str:
        found = [(f"{x.name} " if len(lines) > 1 else "") + cell(x, period) for x in lines]
        return f"{w.period(period)}: {', '.join(found)}"

    hover = "".join(f'<i data-note="{escape(note(p))}"></i>' for p in periods)
    years = "".join(
        f'<span style="left:{(i + 0.5) * wide:.2f}%">{p[:4]}</span>'
        for i, p in enumerate(periods)
        if p.endswith(("-01", "-T1"))
    )
    key = "".join(
        f'<span class="line{n}">{escape(line.name)}</span>'
        for n, line in enumerate(lines)
        if len(lines) > 1
    )
    heads = "".join(f'<th scope="col">{escape(line.name)}</th>' for line in lines)
    rows = "".join(
        f'<tr><th scope="row">{w.period(p)}</th>'
        + "".join(f"<td>{cell(line, p)}</td>" for line in lines)
        + "</tr>"
        for p in reversed(periods)
    )
    when = w.say("Trimestre", "Quarter") if "T" in end else w.say("Mes", "Month")
    return Markup(
        f'<figure class="eco-chart"><figcaption>{escape(title)}</figcaption>'
        f'<div class="key">{key}</div><div class="plot">{grid}{shapes}'
        f'<div class="hover" aria-hidden="true">{hover}</div></div><div class="x">{years}</div>'
        f"<details><summary>{w.say('Ver las cifras', 'See the figures')}</summary>"
        f'<div class="figures"><table><thead><tr><th scope="col">{when}</th>{heads}</tr></thead>'
        f"<tbody>{rows}</tbody></table></div></details></figure>"
    )


def bars(title: str, rows: list[tuple[str, float]], w: Words) -> Markup:
    """One bar a row, to the right of zero or to its left."""
    low, high = min(0.0, *(v for _, v in rows)), max(0.0, *(v for _, v in rows))
    span = (high - low) or 1.0
    lines = "".join(
        f"<li><span>{escape(name)}</span><div>"
        f"<b{' class=down' if value < 0 else ''} "
        f'style="left:{(min(value, 0) - low) / span * 100:.2f}%;width:{abs(value) / span * 100:.2f}%">'
        f"</b></div><em>{w.signed(value)}</em></li>"
        for name, value in rows
    )
    return Markup(
        f'<figure class="eco-bars"><figcaption>{escape(title)}</figcaption><ul>{lines}</ul></figure>'
    )


# %% Sections


@dataclass
class Tile:
    value: str
    name: str
    period: str
    note: str = ""


@dataclass
class Section:
    id: str
    title: str
    watch: str
    items: list[tuple[str, str]]  # Card and item of the snapshot behind the section.
    finding: str = ""
    notes: list[str] = field(default_factory=list)
    charts: list[Markup] = field(default_factory=list)
    tiles: list[Tile] = field(default_factory=list)
    sources: list[dict] = field(default_factory=list)
    late: str = ""


def monitor(*names: str) -> list[tuple[str, str]]:
    return [("monitor", name) for name in names]


def activity(s: Section, items: dict[str, dict], w: Words) -> None:
    say = w.say
    quarterly = values(items["pib"])
    yearly = chained(quarterly)
    quarter = max(quarterly)
    grew, fell = say("creció", "grew"), say("se contrajo", "shrank")
    s.finding = say(
        f"La economía {w.moved(yearly[quarter], grew, fell)} en {w.the(quarter)} frente a un "
        f"año antes, y {w.moved(quarterly[quarter], grew, fell)} frente al trimestre anterior.",
        f"The economy {w.moved(yearly[quarter], grew, fell)} in {w.the(quarter)} from a year "
        f"earlier, and {w.moved(quarterly[quarter], grew, fell)} from the quarter before.",
    )
    index = values(items["actividad"])
    month = max(index)
    rose, dropped = say("subió", "rose"), say("bajó", "fell")
    s.notes.append(
        say(
            f"El índice mensual de actividad del Banco Central (IMAEc) "
            f"{w.moved(index[month], rose, dropped)} en {w.period(month)} frente a un año antes.",
            f"The Central Bank's monthly activity index (IMAEc) "
            f"{w.moved(index[month], rose, dropped)} in {w.period(month)} from a year earlier.",
        )
    )
    names = INDUSTRIES_ES if w.lang == "es" else INDUSTRIES_EN
    industries = []
    for name, points in items["pib"]["industrias"].items():
        year = chained(dict(points))
        if quarter in year:
            industries.append((names.get(name, name), year[quarter]))
    industries.sort(key=lambda row: -row[1])
    up = sum(1 for _, value in industries if value > 0)
    if industries:
        best, value = industries[0]
        s.notes.append(
            say(
                f"Crecieron {up} de las {len(industries)} industrias en ese trimestre. El mejor "
                f"resultado fue el de {best[0].lower() + best[1:]}: {w.signed(value)}.",
                f"{up} of the {len(industries)} industries grew in that quarter. The best result "
                f"was that of {best[0].lower() + best[1:]}: {w.signed(value)}.",
            )
        )
    s.charts = [
        chart(
            say("PIB real, cambio en un año, %", "Real GDP, change over a year, %"),
            [Line(say("PIB", "GDP"), yearly)],
            w,
            w.signed,
            columns=True,
        ),
        chart(
            say(
                "Actividad mensual (IMAEc), cambio en un año, %",
                "Monthly activity (IMAEc), change over a year, %",
            ),
            [Line("IMAEc", index)],
            w,
            w.signed,
            columns=True,
        ),
    ]
    if industries:
        s.charts.append(
            bars(
                say(
                    f"Cambio en un año por industria, {w.period(quarter)}",
                    f"Change over a year by industry, {w.period(quarter)}",
                ),
                industries,
                w,
            )
        )
    s.tiles = [
        Tile(
            w.signed(yearly[quarter]),
            say("PIB real, cambio en un año", "Real GDP, change over a year"),
            w.period(quarter),
            say(
                f"Frente al trimestre anterior: {w.signed(quarterly[quarter])}",
                f"From the quarter before: {w.signed(quarterly[quarter])}",
            ),
        ),
        Tile(
            w.signed(index[month]),
            say("Actividad mensual, cambio en un año", "Monthly activity, change over a year"),
            w.period(month),
        ),
    ]


def prices(s: Section, items: dict[str, dict], w: Words) -> None:
    say = w.say
    annual, monthly = values(items["inflacion"]), values(items["inflacion"], "mensual")
    month = max(annual)
    rose, fell = say("subió", "rose"), say("bajó", "fell")
    s.finding = say(
        f"El nivel de precios al consumidor {w.moved(annual[month], rose, fell)} en los 12 meses "
        f"hasta {w.period(month)}.",
        f"The level of consumer prices {w.moved(annual[month], rose, fell)} in the 12 months to "
        f"{w.period(month)}.",
    )
    s.notes.append(
        say(
            f"Solo en {w.period(month)} {w.moved(monthly[month], rose, fell, 2)}.",
            f"In {w.period(month)} alone it {w.moved(monthly[month], rose, fell, 2)}.",
        )
    )
    past = annual.get(year_before(month))
    if past is not None:
        s.notes.append(
            say(
                f"Un año antes, la inflación anual era de {w.percent(past)}.",
                f"A year earlier, annual inflation was {w.percent(past)}.",
            )
        )
    s.charts = [
        chart(
            say("Inflación anual, %", "Annual inflation, %"),
            [Line(say("Inflación anual", "Annual inflation"), annual)],
            w,
            w.signed,
        )
    ]
    s.tiles = [
        Tile(
            w.signed(annual[month]),
            say("Inflación anual", "Annual inflation"),
            w.period(month),
            say(
                f"En el mes: {w.signed(monthly[month], 2)}",
                f"In the month: {w.signed(monthly[month], 2)}",
            ),
        )
    ]


def labour(s: Section, items: dict[str, dict], w: Words) -> None:
    say, item = w.say, items["empleo"]
    good, under, none = values(item), values(item, "subempleo"), values(item, "desempleo")
    month = max(good)
    past = year_before(month)
    s.finding = say(
        f"En {w.period(month)}, {w.percent(good[month])} de la fuerza laboral tenía un empleo "
        f"adecuado y {w.percent(none[month])} estaba en el desempleo.",
        f"In {w.period(month)}, {w.percent(good[month])} of the labour force had adequate "
        f"employment and {w.percent(none[month])} was unemployed.",
    )
    if past in good and past in none:
        s.notes.append(
            say(
                f"Un año antes eran {w.percent(good[past])} y {w.percent(none[past])}.",
                f"A year earlier the figures were {w.percent(good[past])} and "
                f"{w.percent(none[past])}.",
            )
        )
    s.notes.append(
        say(
            f"Otro {w.percent(under[month])} estaba en el subempleo: trabajó menos horas o ganó "
            "menos que el salario básico, y quiere y puede trabajar más.",
            f"Another {w.percent(under[month])} was underemployed: they worked fewer hours or "
            "earned less than the minimum wage, and want and are able to work more.",
        )
    )
    s.charts = [
        chart(
            say("Porcentaje de la fuerza laboral", "Share of the labour force, %"),
            [
                Line(say("Empleo adecuado", "Adequate employment"), good),
                Line(say("Subempleo", "Underemployment"), under),
                Line(say("Desempleo", "Unemployment"), none),
            ],
            w,
            w.percent,
        )
    ]

    def compared(data: Values) -> str:
        if past not in data:
            return ""
        return say(
            f"Un año antes: {w.percent(data[past])}", f"A year earlier: {w.percent(data[past])}"
        )

    s.tiles = [
        Tile(
            w.percent(good[month]),
            say("Empleo adecuado", "Adequate employment"),
            w.period(month),
            compared(good),
        ),
        Tile(
            w.percent(none[month]),
            say("Desempleo", "Unemployment"),
            w.period(month),
            compared(none),
        ),
    ]


def external(s: Section, items: dict[str, dict], w: Words) -> None:
    say = w.say
    sold, balance = values(items["exportaciones"]), values(items["saldo_comercial"])
    # Imports are what makes the balance: only for months with both figures.
    bought = {p: sold[p] - balance[p] for p in sold.keys() & balance.keys()}
    sold_12, bought_12 = last_12(sold), last_12(bought)
    month = max(bought_12.keys() & sold_12.keys())
    net = sold_12[month] - bought_12[month]
    kind = say("un superávit", "a surplus") if net >= 0 else say("un déficit", "a deficit")
    s.finding = say(
        f"En los 12 meses hasta {w.period(month)}, el país exportó bienes por "
        f"{w.millions(sold_12[month])} e importó {w.millions(bought_12[month])}: {kind} de "
        f"{w.millions(abs(net))}.",
        f"In the 12 months to {w.period(month)}, the country exported goods worth "
        f"{w.millions(sold_12[month])} and imported {w.millions(bought_12[month])}: {kind} of "
        f"{w.millions(abs(net))}.",
    )
    other = last_12(values(items["saldo_no_petrolero"]))
    if month in other:
        s.notes.append(
            say(
                f"Sin contar el petróleo ni sus derivados, el saldo de esos 12 meses fue de "
                f"{w.millions(other[month])}.",
                f"Without oil and oil products, the balance of those 12 months was "
                f"{w.millions(other[month])}.",
            )
        )
    s.notes.append(
        say(
            f"Solo en {w.period(month)}, el saldo fue de {w.millions(balance[month])}.",
            f"In {w.period(month)} alone, the balance was {w.millions(balance[month])}.",
        )
    )
    sent = values(items["remesas"])
    quarter, growth = max(sent), change_over_year(sent)
    compared = ""
    if quarter in growth:
        compared = say(
            f", {w.signed(growth[quarter])} frente a un año antes",
            f", {w.signed(growth[quarter])} from a year earlier",
        )
    s.notes.append(
        say(
            f"Las remesas sumaron {w.millions(sent[quarter])} en {w.the(quarter)}{compared}.",
            f"Remittances added up to {w.millions(sent[quarter])} in {w.the(quarter)}{compared}.",
        )
    )
    s.charts = [
        chart(
            say(
                "Bienes, suma de 12 meses, millones de US$",
                "Goods, 12-month sum, US$ million",
            ),
            [
                Line(say("Exportaciones", "Exports"), sold_12),
                Line(say("Importaciones", "Imports"), bought_12),
            ],
            w,
            w.millions,
            zero=False,
        ),
        chart(
            say(
                "Remesas recibidas por trimestre, millones de US$",
                "Remittances received by quarter, US$ million",
            ),
            [Line(say("Remesas", "Remittances"), sent)],
            w,
            w.millions,
            columns=True,
        ),
    ]
    s.tiles = [
        Tile(
            w.millions(net),
            say("Balanza comercial, 12 meses", "Goods trade balance, 12 months"),
            w.period(month),
            say(
                f"En el mes: {w.millions(balance[month])}",
                f"In the month: {w.millions(balance[month])}",
            ),
        ),
        Tile(
            w.millions(sent[quarter]),
            say("Remesas recibidas", "Remittances received"),
            w.period(quarter),
            say(
                f"Frente a un año antes: {w.signed(growth[quarter])}",
                f"From a year earlier: {w.signed(growth[quarter])}",
            )
            if quarter in growth
            else "",
        ),
    ]


def oil(s: Section, items: dict[str, dict], w: Words) -> None:
    say, crude = w.say, values(items["crudo"])
    month, growth = max(crude), change_over_year(crude)
    compared = ""
    if month in growth:
        compared = say(
            f", {w.signed(growth[month])} frente a un año antes",
            f", {w.signed(growth[month])} from a year earlier",
        )
    s.finding = say(
        f"El barril de crudo ecuatoriano se vendió en promedio a {w.dollars(crude[month])} en "
        f"{w.period(month)}{compared}.",
        f"A barrel of Ecuadorian crude sold for {w.dollars(crude[month])} on average in "
        f"{w.period(month)}{compared}.",
    )
    pumped = items["produccion"]["puntos"]
    last = datetime.fromisoformat(pumped[-1][0])
    recent = [v for d, v in pumped if last - datetime.fromisoformat(d) < timedelta(days=30)]
    s.notes.append(
        say(
            f"El país produjo {w.number(sum(recent) / len(recent))} barriles por día en promedio "
            f"en los 30 días hasta el {w.day(pumped[-1][0])}.",
            f"The country produced {w.number(sum(recent) / len(recent))} barrels a day on average "
            f"in the 30 days to {w.day(pumped[-1][0])}.",
        )
    )
    day, price = items["wti"]["puntos"][-1]
    s.notes.append(
        say(
            f"El WTI, la referencia de Estados Unidos, cerró en {w.dollars(price)} el {w.day(day)}.",
            f"WTI, the US benchmark, closed at {w.dollars(price)} on {w.day(day)}.",
        )
    )
    s.charts = [
        chart(
            say(
                "Precio del crudo ecuatoriano, US$ por barril",
                "Price of Ecuadorian crude, US$ a barrel",
            ),
            [Line(say("Crudo ecuatoriano", "Ecuadorian crude"), crude)],
            w,
            w.dollars,
        )
    ]
    s.tiles = [
        Tile(
            w.dollars(crude[month]),
            say("Barril de crudo ecuatoriano", "Barrel of Ecuadorian crude"),
            w.period(month),
            say(
                f"Frente a un año antes: {w.signed(growth[month])}",
                f"From a year earlier: {w.signed(growth[month])}",
            )
            if month in growth
            else "",
        )
    ]


def money(s: Section, items: dict[str, dict], w: Words) -> None:
    say = w.say
    day, risk = items["riesgo_diario"]["puntos"][-1]
    monthly = values(items["riesgo_pais"])
    reserves, credit = values(items["reservas"]), values(items["credito"])
    month, lent = max(reserves), change_over_year(credit)
    s.finding = say(
        f"El riesgo país estaba en {w.number(risk)} puntos el {w.day(day)}.",
        f"Country risk stood at {w.number(risk)} points on {w.day(day)}.",
    )
    same = f"{int(day[:4]) - 1}{day[4:7]}"
    risk_note = ""
    if same in monthly:
        risk_note = say(
            f"Promedio de {w.period(same)}: {w.number(monthly[same])}",
            f"Average of {w.period(same)}: {w.number(monthly[same])}",
        )
        s.notes.append(
            say(
                f"El promedio de {w.period(same)} fue de {w.number(monthly[same])} puntos.",
                f"The average of {w.period(same)} was {w.number(monthly[same])} points.",
            )
        )
    past = year_before(month)
    reserve_note = ""
    if past in reserves:
        reserve_note = say(
            f"Un año antes: {w.millions(reserves[past])}",
            f"A year earlier: {w.millions(reserves[past])}",
        )
    s.notes.append(
        say(
            f"Las reservas internacionales cerraron {w.period(month)} en "
            f"{w.millions(reserves[month])}.",
            f"International reserves ended {w.period(month)} at {w.millions(reserves[month])}.",
        )
    )
    known = max(lent)
    s.notes.append(
        say(
            f"El crédito a empresas y hogares {w.moved(lent[known], 'creció', 'bajó')} en los "
            f"12 meses hasta {w.period(known)}.",
            f"Credit to companies and households {w.moved(lent[known], 'grew', 'fell')} in the "
            f"12 months to {w.period(known)}.",
        )
    )
    active, passive = values(items["tasa_activa"]), values(items["tasa_pasiva"])
    both = max(active.keys() & passive.keys())
    s.notes.append(
        say(
            f"Las tasas de interés referenciales para {w.period(both)} son de "
            f"{w.percent(active[both], 2)} para los créditos y {w.percent(passive[both], 2)} "
            "para los depósitos.",
            f"The reference interest rates for {w.period(both)} are {w.percent(active[both], 2)} "
            f"on loans and {w.percent(passive[both], 2)} on deposits.",
        )
    )
    s.charts = [
        chart(
            say("Riesgo país, promedio del mes, puntos", "Country risk, monthly average, points"),
            [Line(say("Riesgo país", "Country risk"), monthly)],
            w,
            w.number,
        ),
        chart(
            say(
                "Reservas internacionales a fin de mes, millones de US$",
                "International reserves at the end of the month, US$ million",
            ),
            [Line(say("Reservas", "Reserves"), reserves)],
            w,
            w.millions,
        ),
        chart(
            say("Tasas de interés referenciales, %", "Reference interest rates, %"),
            [
                Line(say("Créditos (activa)", "Loans"), active),
                Line(say("Depósitos (pasiva)", "Deposits"), passive),
            ],
            w,
            lambda value: w.percent(value, 2),
        ),
    ]
    s.tiles = [
        Tile(
            w.number(risk),
            say("Riesgo país, puntos", "Country risk, points"),
            w.day(day),
            risk_note,
        ),
        Tile(
            w.millions(reserves[month]),
            say("Reservas internacionales", "International reserves"),
            w.period(month),
            reserve_note,
        ),
    ]


def public(s: Section, items: dict[str, dict], w: Words) -> None:
    say, result = w.say, values(items["resultado_fiscal"])
    month = max(result)
    months = [f"{month[:4]}-{n:02d}" for n in range(1, int(month[5:7]) + 1)]
    # All from January: a year's shares of GDP have one GDP under them and can be added.
    so_far = math.fsum(result[m] for m in months)
    january, last = MONTHS[w.lang][0], MONTHS[w.lang][int(month[5:7]) - 1]
    span = january if len(months) == 1 else say(f"{january} a {last}", f"{january} to {last}")
    when = say(f"{span} de {month[:4]}", f"{span} {month[:4]}")

    def called(value: float) -> str:
        if round(value, 1) == 0:
            return say("un resultado cercano a cero", "a result close to zero")
        kind = say("superávit", "surplus") if value > 0 else say("déficit", "deficit")
        return say(
            f"un {kind} de {w.percent(abs(value))} del PIB",
            f"a {kind} of {w.percent(abs(value))} of GDP",
        )

    s.finding = say(
        f"De {when}, el sector público no financiero tuvo {called(so_far)}.",
        f"In {when}, the non-financial public sector had {called(so_far)}.",
    )
    note, past = "", [year_before(m) for m in months]
    if all(m in result for m in past):
        earlier = math.fsum(result[m] for m in past)
        s.notes.append(
            say(
                f"En los mismos meses de {past[0][:4]} tuvo {called(earlier)}.",
                f"In the same months of {past[0][:4]} it had {called(earlier)}.",
            )
        )
        note = say(
            f"Mismos meses de {past[0][:4]}: {w.signed(earlier)}",
            f"Same months of {past[0][:4]}: {w.signed(earlier)}",
        )
    share = values(items["deuda_externa"])
    owed = values(items["deuda_externa"], "millones")
    end = max(share)
    s.notes.append(
        say(
            f"La deuda externa pública era de {w.millions(owed[end])} al cierre de "
            f"{w.period(end)}, equivalente a {w.percent(share[end])} del PIB.",
            f"Public foreign debt was {w.millions(owed[end])} at the end of {w.period(end)}, "
            f"equal to {w.percent(share[end])} of GDP.",
        )
    )
    s.charts = [
        chart(
            say(
                "Resultado del sector público no financiero por mes, % del PIB del año",
                "Balance of the non-financial public sector by month, % of the year's GDP",
            ),
            [Line(say("Resultado", "Balance"), result)],
            w,
            lambda value: w.signed(value, 2),
            columns=True,
        )
    ]
    before_end = year_before(end)
    s.tiles = [
        Tile(
            w.signed(so_far),
            say("Resultado fiscal, % del PIB", "Fiscal balance, % of GDP"),
            when,
            note,
        ),
        Tile(
            w.percent(share[end]),
            say("Deuda externa pública, % del PIB", "Public foreign debt, % of GDP"),
            w.period(end),
            say(
                f"Un año antes: {w.percent(share[before_end])}",
                f"A year earlier: {w.percent(share[before_end])}",
            )
            if before_end in share
            else "",
        ),
    ]


def sections(w: Words) -> list[tuple[Section, Callable[[Section, dict, Words], None]]]:
    """Titles and the text that does not depend on the figures."""
    say = w.say
    return [
        (
            Section(
                "actividad",
                say("Actividad económica", "Economic activity"),
                say(
                    "descuentan la inflación y el efecto de las estaciones, y el Banco Central las "
                    "revisa. El cambio en un año sale de encadenar los cuatro últimos cambios "
                    "trimestrales que publica. Un año antes muy malo, o muy bueno, también mueve "
                    "la comparación.",
                    "these figures discount inflation and the effect of the seasons, and the "
                    "Central Bank revises them. The change over a year comes from chaining the "
                    "last four quarterly changes it publishes. A very bad, or very good, year "
                    "before also moves the comparison.",
                ),
                monitor("pib", "actividad"),
            ),
            activity,
        ),
        (
            Section(
                "precios",
                say("Precios", "Prices"),
                say(
                    "el INEC calcula este índice y el Banco Central lo reproduce. Mide cuánto "
                    "cambian los precios, no si son altos.",
                    "INEC computes this index and the Central Bank republishes it. It measures how "
                    "much prices change, not whether they are high.",
                ),
                monitor("inflacion"),
            ),
            prices,
        ),
        (
            Section(
                "empleo",
                say("Empleo", "Jobs"),
                say(
                    "son estimaciones de una encuesta del INEC (ENEMDU), que el Banco Central "
                    "reproduce sin su margen de error: un cambio pequeño, también frente a un año "
                    "antes, puede no ser real. Un desempleo bajo no significa buenos empleos, "
                    "porque quien trabaja unas horas ya no cuenta como desempleado.",
                    "these are estimates from an INEC survey (ENEMDU), which the Central Bank "
                    "republishes without their margin of error: a small change, even over a year, "
                    "may not be real. Low unemployment does not mean good jobs, because "
                    "someone who works a few hours no longer counts as unemployed.",
                ),
                monitor("empleo"),
            ),
            labour,
        ),
        (
            Section(
                "externo",
                say("Comercio y remesas", "Trade and remittances"),
                say(
                    "son solo bienes, en dólares de cada mes y sin descontar la inflación. La "
                    "página suma 12 meses porque un mes suelto cambia mucho.",
                    "this is goods only, in dollars of each month and not adjusted for inflation. "
                    "The page adds up 12 months because a single month moves a lot.",
                ),
                monitor("exportaciones", "saldo_comercial", "saldo_no_petrolero", "remesas"),
            ),
            external,
        ),
        (
            Section(
                "petroleo",
                say("Petróleo", "Oil"),
                say(
                    "el precio del crudo ecuatoriano sale con unos dos meses de retraso, así que "
                    "no es del mismo momento que el WTI ni que la producción.",
                    "the price of Ecuadorian crude comes out about two months late, so it is not "
                    "of the same moment as WTI or as production.",
                ),
                [*monitor("crudo"), ("petroleo", "produccion"), ("petroleo", "wti")],
            ),
            oil,
        ),
        (
            Section(
                "dinero",
                say("Riesgo país, reservas y crédito", "Country risk, reserves and credit"),
                say(
                    "100 puntos de riesgo país son un punto porcentual más de interés que el que "
                    "paga el Tesoro de Estados Unidos.",
                    "100 points of country risk are one percentage point more in interest than "
                    "the US Treasury pays.",
                ),
                [
                    ("economia", "riesgo_pais"),
                    *monitor("riesgo_pais", "reservas", "credito", "tasa_activa", "tasa_pasiva"),
                ],
            ),
            money,
        ),
        (
            Section(
                "publico",
                say("Finanzas públicas", "Public finances"),
                say(
                    "el sector público no financiero reúne al gobierno central, los municipios, la "
                    "seguridad social y las empresas públicas. La deuda externa no incluye lo que "
                    "el Estado debe dentro del país.",
                    "the non-financial public sector brings together the central government, "
                    "municipalities, social security and public companies. Foreign debt leaves out "
                    "what the State owes inside the country.",
                ),
                monitor("resultado_fiscal", "deuda_externa"),
            ),
            public,
        ),
    ]


def source(item: dict, lang: str) -> dict:
    return {
        "call": item["llamada"],
        "url": item["url"],
        "fetched": format_fetched(item["consultado"], lang),
    }


def upcoming(item: dict | None, today: str, w: Words) -> dict:
    """The next releases of these figures, or that the calendar has none."""
    rows: list[dict] = []
    if item:
        for p in sorted(item["publicaciones"], key=lambda p: p["fecha"]):
            found = next((r for r in RELEASES if r[0] in p["nombre"]), None)
            if found is None or p["fecha"] < today or p["periodicidad"] == "Semanal":
                continue
            row = {"name": w.say(found[1], found[2]), "day": w.day(p["fecha"]), "id": found[3]}
            if row["name"] not in [r["name"] for r in rows]:
                rows.append(row)
    return {
        "rows": rows,
        "until": w.day(item["hasta"]) if item else None,
        "url": item["url"] if item else None,
        "sources": [source(item, w.lang)] if item else [],
    }


def build(cards: dict, generated: str, lang: str) -> dict:
    """The economy part of datos.html."""
    w = Words(lang)
    now = datetime.fromisoformat(generated)
    shown = []
    for section, fill in sections(w):
        items = {}
        for card, name in section.items:
            found = cards.get(card, {}).get(name)
            if found is None:
                continue
            items["riesgo_diario" if card == "economia" else name] = found
            section.sources.append(source(found, lang))
        try:
            fill(section, items, w)
        except (LookupError, TypeError, ValueError, ArithmeticError) as exc:
            # One source that changes must not stop the site. The page says it.
            print(f"::warning::datos.html ({lang}), {section.id}: {exc!r}")
            section.finding, section.notes, section.charts, section.tiles = "", [], [], []
        fetched = [datetime.fromisoformat(i["consultado"]) for i in items.values()]
        if fetched and now - min(fetched) > OLD:
            day = format_fetched(min(fetched).isoformat(), lang).split(", ")
            section.late = w.say(
                f"Alguna fuente no responde: hay cifras que se consultaron por última vez el "
                f"{', '.join(day[:-1])}.",
                f"A source is not answering: some figures were last fetched on "
                f"{', '.join(day[:-1])}.",
            )
        shown.append(section)
    local = (now - timedelta(hours=5)).date().isoformat()
    return {
        "sections": shown,
        "date": w.day(local),
        "next": upcoming(cards.get("monitor", {}).get("calendario"), local, w),
    }
