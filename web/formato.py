"""Numbers and dates as each language writes them, shared by build.py and economia.py."""

from datetime import datetime, timedelta, timezone

MONTHS = {
    "es": [
        "enero",
        "febrero",
        "marzo",
        "abril",
        "mayo",
        "junio",
        "julio",
        "agosto",
        "septiembre",
        "octubre",
        "noviembre",
        "diciembre",
    ],
    "en": [
        "January",
        "February",
        "March",
        "April",
        "May",
        "June",
        "July",
        "August",
        "September",
        "October",
        "November",
        "December",
    ],
}


def format_long_date(iso: str, lang: str) -> str:
    """'2026-11-08' -> '8 de noviembre de 2026' / 'November 8, 2026'."""
    year, month, day = (int(part) for part in iso.split("-"))
    name = MONTHS[lang][month - 1]
    return f"{day} de {name} de {year}" if lang == "es" else f"{name} {day}, {year}"


def format_number(value: float, decimals: int, lang: str) -> str:
    """1234.5 -> '1.234,5' (es) / '1,234.5' (en)."""
    text = f"{value:,.{decimals}f}"
    if lang == "es":
        text = text.replace(",", "_").replace(".", ",").replace("_", ".")
    return text


def format_fetched(iso: str, lang: str) -> str:
    """UTC timestamp -> date and time in Ecuador (UTC-5), e.g. '19 de diciembre de 2026, 06:02'."""
    local = datetime.fromisoformat(iso).astimezone(timezone(timedelta(hours=-5)))
    return f"{format_long_date(local.date().isoformat(), lang)}, {local:%H:%M}"
