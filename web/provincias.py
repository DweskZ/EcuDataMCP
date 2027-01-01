"""The "Por provincia" part of datos.html: one panel for each province.

scripts/snapshot_provincias.py fetches the figures. Each row of a panel sets the
province's figure beside the country's, both of the same source and period. As in
economia.py, no figure is typed here, and a source with no figures only loses
its rows.
"""

from __future__ import annotations

import unicodedata
from dataclasses import dataclass, field

from economia import NBSP, Words, source, year_before
from formato import MONTHS
from markupsafe import Markup

COUNTRY = "Ecuador"

Point = list  # [period, value], and [year, value, low, high] for an estimate.


@dataclass
class Row:
    name: str
    period: str
    here: str
    country: str
    note: str = ""  # About the province's figure.
    country_note: str = ""


@dataclass
class Panel:
    slug: str
    name: str
    finding: str = ""
    rows: list[Row] = field(default_factory=list)


def slug(name: str) -> str:
    letters = unicodedata.normalize("NFD", name.lower())
    return "".join(c for c in letters if not unicodedata.combining(c)).replace(" ", "-")


def last(places: dict[str, list[Point]], name: str) -> Point | None:
    """The point of the country's latest period, or None: never one of another period."""
    period = places[COUNTRY][-1][0]
    return next((p for p in places.get(name, []) if p[0] == period), None)


def rank(places: dict[str, list[Point]], name: str) -> tuple[int, int]:
    """Place from the highest, and out of how many."""
    found = {p: last(places, p)[1] for p in places if p != COUNTRY and last(places, p)}
    return 1 + sum(v > found[name] for v in found.values()), len(found)


def ordinal(n: int, lang: str) -> str:
    if lang == "es":
        return f"{n}.ª"
    ending = "th" if 10 <= n % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{ending}"


def months_of(points: list[Point], w: Words) -> str:
    """'enero a noviembre de 2026'."""
    first, end = points[0][0], points[-1][0]
    if first == end:
        return w.period(end)
    month = MONTHS[w.lang][int(first[5:7]) - 1]
    return w.say(f"{month} a {w.period(end)}", f"{month} to {w.period(end)}")


def yearly_change(points: list[Point], w: Words) -> str:
    """How much the last month differs from the same one a year before, where it is there."""
    values = dict(points)
    before = values.get(year_before(points[-1][0]))
    if not before:
        return ""
    change = w.signed((points[-1][1] / before - 1) * 100)
    return w.say(f"{change} en un año", f"{change} over a year")


def finding(name: str, series: dict[str, dict], w: Words) -> str:
    made, people, each = (series[k] for k in ("vab", "poblacion", "por_habitante"))
    share = w.percent(last(made, name)[1] / last(made, COUNTRY)[1] * 100)
    living = w.percent(last(people, name)[1] / last(people, COUNTRY)[1] * 100)
    place, total = rank(each, name)
    here = w.say(
        "la más alta" if place == 1 else f"la {ordinal(place, 'es')} más alta",
        "the highest" if place == 1 else f"the {ordinal(place, 'en')} highest",
    )
    year = made[COUNTRY][-1][0]
    return w.say(
        f"En {year}, {name} generó el {share} de la producción del país con el {living} de la "
        f"población. Por habitante, su producción fue {here} de las {total} provincias.",
        f"In {year}, {name} generated {share} of the country's output with {living} of its "
        f"people. Per person, its output was {here} of the {total} provinces.",
    )


def output_rows(name: str, item: dict, w: Words) -> list[Row]:
    made, people, each = (item["series"][k] for k in ("vab", "poblacion", "por_habitante"))
    year = made[COUNTRY][-1][0]
    period = year
    if year in item["provisional"]:
        period += w.say(", provisional", ", provisional")
    return [
        Row(
            w.say("Producción (valor agregado bruto)", "Output (gross value added)"),
            period,
            w.millions(last(made, name)[1]),
            w.millions(last(made, COUNTRY)[1]),
        ),
        Row(
            w.say("Producción por habitante", "Output per person"),
            period,
            f"US${NBSP}{w.number(last(each, name)[1])}",
            f"US${NBSP}{w.number(last(each, COUNTRY)[1])}",
        ),
        Row(
            w.say("Población", "Population"),
            year,
            w.number(last(people, name)[1]),
            w.number(last(people, COUNTRY)[1]),
        ),
    ]


def survey_row(name: str, label: str, places: dict, w: Words) -> Row:
    """An INEC estimate with its range, or that INEC gives none for the province."""

    def span(point: Point) -> str:
        low, high = w.number(point[2], 1), w.percent(point[3])
        return w.say(f"entre {low} y {high}", f"between {low} and {high}")

    here, country = last(places, name), last(places, COUNTRY)
    return Row(
        label,
        w.say(f"promedio de {country[0]}", f"average of {country[0]}"),
        w.percent(here[1]) if here else w.say("sin dato", "no figure"),
        w.percent(country[1]),
        span(here) if here else w.say("el INEC no lo publica", "INEC does not publish it"),
        span(country),
    )


def rows_of(name: str, items: dict[str, dict], w: Words) -> list[Row]:
    rows: list[Row] = []
    if "produccion" in items:
        rows += output_rows(name, items["produccion"], w)
    for key, measure, label in (
        ("empleo", "adecuado", w.say("Empleo adecuado", "Adequate employment")),
        ("empleo", "desempleo", w.say("Desempleo", "Unemployment")),
        ("pobreza", "pobreza", w.say("Pobreza por ingresos", "Income poverty")),
    ):
        if key in items:
            rows.append(survey_row(name, label, items[key]["series"][measure], w))
    if "afiliados" in items:
        members = items["afiliados"]["series"]["afiliados"]
        rows.append(
            Row(
                w.say("Afiliados al IESS", "Social security members (IESS)"),
                w.period(members[COUNTRY][-1][0]),
                w.number(members[name][-1][1]),
                w.number(members[COUNTRY][-1][1]),
                yearly_change(members[name], w),
                yearly_change(members[COUNTRY], w),
            )
        )
    if "impuestos" in items:
        taxes = items["impuestos"]["series"]["impuestos"]
        rows.append(
            Row(
                w.say("Impuestos recaudados por el SRI", "Taxes collected by the SRI"),
                months_of(taxes[COUNTRY], w),
                w.millions(sum(p[1] for p in taxes[name])),
                w.millions(sum(p[1] for p in taxes[COUNTRY])),
            )
        )
    return rows


def notes(items: dict[str, dict], w: Words) -> list[Markup]:
    """What each source counts, for the sources that are there."""
    texts = {
        "produccion": w.say(
            "<strong>Producción.</strong> Es el valor agregado bruto, en dólares de cada año: no "
            "descuenta la inflación ni incluye impuestos como el IVA, que el Banco Central no "
            "reparte por provincia. En las provincias petroleras y mineras es alta por lo que se "
            "extrae, no por lo que gana su gente.",
            "<strong>Output.</strong> It is gross value added, in the dollars of each year: it does "
            "not take out inflation or include taxes such as VAT, which the Central Bank does not "
            "split by province. In oil and mining provinces it is high because of what is "
            "extracted, not because of what people there earn.",
        ),
        "empleo": w.say(
            "<strong>Empleo y pobreza.</strong> Son promedios del año de la encuesta del INEC, así "
            "que no se comparan con las cifras mensuales de más arriba. El rango bajo cada cifra "
            "es su margen de error: si los de dos provincias se cruzan, la diferencia puede ser "
            "solo de la muestra.",
            "<strong>Jobs and poverty.</strong> These are averages of the year from INEC's survey, "
            "so they do not compare with the monthly figures above. The range under each figure is "
            "its margin of error: where those of two provinces overlap, the difference may come "
            "only from the sample.",
        ),
        "afiliados": w.say(
            "<strong>Afiliados.</strong> Se cuentan donde está la sucursal del empleador, no donde "
            "vive la persona. No incluyen el Seguro Social Campesino. El total del país suma "
            "también a quienes el IESS registra en el exterior.",
            "<strong>Members.</strong> They are counted where the employer's branch is, not where "
            "the person lives. The rural scheme (Seguro Social Campesino) is not included. The "
            "country's total also has those the IESS records abroad.",
        ),
        "impuestos": w.say(
            "<strong>Impuestos.</strong> Se cuentan en el domicilio fiscal de quien los paga. Una "
            "empresa con sede en Quito suma a Pichincha aunque venda en todo el país.",
            "<strong>Taxes.</strong> They are counted at the payer's tax domicile. A company based "
            "in Quito adds to Pichincha even if it sells across the country.",
        ),
    }
    if "empleo" not in items and "pobreza" in items:
        items = {**items, "empleo": items["pobreza"]}
    return [Markup(text) for key, text in texts.items() if key in items]


def build(items: dict[str, dict], lang: str) -> dict | None:
    """The view of the section; None when the snapshot has no figure by province."""
    if not items:
        return None
    w = Words(lang)
    series = next(iter(next(iter(items.values()))["series"].values()))
    names = sorted((n for n in series if n != COUNTRY), key=slug)
    panels = [Panel(slug(n), n, rows=rows_of(n, items, w)) for n in names]
    if "produccion" in items:
        for panel in panels:
            panel.finding = finding(panel.name, items["produccion"]["series"], w)
    return {
        "panels": panels,
        "notes": notes(items, w),
        "sources": [source(item, lang) for item in items.values()],
    }
