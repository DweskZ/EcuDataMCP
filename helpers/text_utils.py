"""Shared text-normalization helpers used across search/matching code."""

from __future__ import annotations

from unicodedata import category, normalize


def strip_accents(text: str | None, *, lower: bool = True) -> str:
    """Remove diacritics: inscripción -> inscripcion, cédula -> cedula.

    `lower=True` (the default) also lowercases, for case-insensitive
    matching -- most callers want this. Pass `lower=False` to keep case
    (e.g. when the caller already normalized case itself, or needs it
    preserved for display).
    """
    nfkd = normalize("NFKD", text or "")
    stripped = "".join(c for c in nfkd if category(c) != "Mn")
    return stripped.lower() if lower else stripped


# Spanish month names, lowercase and unaccented. The full names include
# "setiembre", the spelling some Ecuadorian portals use for September.
SPANISH_MONTHS_FULL = {
    "enero": 1,
    "febrero": 2,
    "marzo": 3,
    "abril": 4,
    "mayo": 5,
    "junio": 6,
    "julio": 7,
    "agosto": 8,
    "septiembre": 9,
    "setiembre": 9,
    "octubre": 10,
    "noviembre": 11,
    "diciembre": 12,
}
# Three-letter abbreviations, one per month.
SPANISH_MONTHS_ABBR = {
    "ene": 1,
    "feb": 2,
    "mar": 3,
    "abr": 4,
    "may": 5,
    "jun": 6,
    "jul": 7,
    "ago": 8,
    "sep": 9,
    "oct": 10,
    "nov": 11,
    "dic": 12,
}
# Every accepted spelling: full names, abbreviations and the September
# variants "sept" and "set".
SPANISH_MONTHS = {**SPANISH_MONTHS_FULL, **SPANISH_MONTHS_ABBR, "sept": 9, "set": 9}


def month_number(text: str | None) -> int | None:
    """Month number of a Spanish month name or abbreviation, else None.

    Case, accents, surrounding whitespace and dots are ignored, so "Enero",
    "ENE.", "sept" and "Setiembre" all resolve.
    """
    return SPANISH_MONTHS.get(strip_accents(text).strip().replace(".", "").strip())
