"""Period parsing and structured series extraction from IEM worksheets.

The three extractors (_extract_wide_series, _extract_long_table,
_extract_matrix_series) take any object with openpyxl's
``iter_rows(values_only=True)``; get_table tries them in that order.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime
from typing import Any

from helpers.sources.bce_iem.pages import _WS_RE
from helpers.text_utils import month_number
from helpers.text_utils import strip_accents as _strip


def _cell(value: Any) -> str:
    if value is None:
        return ""
    return str(value)


def _trim_trailing_blanks(row: list[str]) -> list[str]:
    while row and not row[-1]:
        row.pop()
    return row


def _year(value: Any) -> int | None:
    match = re.match(r"\s*(\d{4})", str(value or ""))
    return int(match.group(1)) if match else None


# Bare 4-digit integers are accepted as years, so bound them to the range a
# BCE statistical series can actually cover: a data cell holding 1500 (a
# value, not a year) must not make its row look like a period header.
_MIN_YEAR = 1900


def _max_year() -> int:
    return datetime.now(UTC).year + 1


def _period_key(value: Any) -> tuple[int, int] | None:
    """Normalize annual, monthly and Spanish month-year labels for filtering.

    Returns None for anything whose year falls outside 1900..next year.
    """
    period = _period_key_unbounded(value)
    if period is None or not (_MIN_YEAR <= period[0] <= _max_year()):
        return None
    return period


# A footnote pointer after a year or month: "(1)", "(p)", "(prev.)", "(1, 2)",
# "*" or a superscript.  A longer word in brackets ("(enero)") is not one.
_LABEL_MARK = (
    r"(?:\(\s*(?:\d{1,2}(?:\s*[,;y]\s*\d{1,2})*"
    r"|(?:p|e|r|sd|prev|prel\w*|provis\w*|proy\w*|estim\w*|semidef\w*)\.?|\*+)\s*\)"
    r"|\*+|[¹²³⁰⁴-⁹]+)"
)
_LABEL_MARKS_RE = re.compile(rf"(?:\s*{_LABEL_MARK})+\s*$", re.IGNORECASE)


def _without_marks(text: str) -> str:
    return _LABEL_MARKS_RE.sub("", text)


def _period_key_unbounded(value: Any) -> tuple[int, int] | None:
    if isinstance(value, datetime):
        return value.year, value.month
    text = _strip(_without_marks(str(value or ""))).strip().replace(".", "")
    year_match = re.search(r"(?<!\d)(\d{4})(?!\d)", text)
    if year_match is None:
        return None
    year = int(year_match.group(1))
    year_month = re.fullmatch(r"\d{4}[-/](0?[1-9]|1[0-2])", text)
    if year_month:
        return year, int(year_month.group(1))
    month_year = re.fullmatch(r"(0?[1-9]|1[0-2])[-/]\d{4}", text)
    if month_year:
        return year, int(month_year.group(1))
    compact_quarter = re.fullmatch(r"\d{4}\s*(?:t|q)\s*([1-4])", text, re.IGNORECASE)
    if compact_quarter:
        return year, (int(compact_quarter.group(1)) - 1) * 3 + 1
    prefix = _without_marks(text[: year_match.start()]).strip(" -/_")
    suffix = text[year_match.end() :].strip(" -/_")
    month_name = prefix or suffix
    if month := month_number(month_name):
        return year, month
    if named_quarter := _quarter(month_name):
        return year, (named_quarter - 1) * 3 + 1
    quarter = re.search(
        r"(?<!\d)([1-4])\s*(?:er|ro|do|to)?\s*(?:trimestre|trim\.?|t)(?:\s|[-/])*"
        r"(\d{4})(?!\d)",
        text,
        re.IGNORECASE,
    )
    if quarter:
        return int(quarter.group(2)), (int(quarter.group(1)) - 1) * 3 + 1
    roman_quarter = re.search(
        r"\b((?:i{1,3}|iv))\s*(?:trimestre|trim\.?)"
        r"(?:\s|[-/])*(\d{4})\b",
        text,
        re.IGNORECASE,
    )
    if roman_quarter:
        quarter_number = {"i": 1, "ii": 2, "iii": 3, "iv": 4}[roman_quarter.group(1).lower()]
        return int(roman_quarter.group(2)), (quarter_number - 1) * 3 + 1
    numeric_month = re.search(r"(?<!\d)(0?[1-9]|1[0-2])(?=[/-])", text)
    return (year, int(numeric_month.group(1))) if numeric_month else (year, 0)


_ROMAN_QUARTERS = {"i": 1, "ii": 2, "iii": 3, "iv": 4}
_QUARTER_RE = re.compile(
    r"(?:(i{1,3}|iv)(?:\s*(?:trimestre|trim|t))?"
    r"|([1-4])\s*(?:er|ro|do|to)?\s*(?:trimestre|trim|t)"
    r"|(?:trimestre|trim|t|q)\s*([1-4]))"
)


def _quarter(value: Any) -> int | None:
    """Quarter number of a label that is only a quarter ("II", "1er trimestre", "T3")."""
    if not isinstance(value, str):
        return None
    match = _QUARTER_RE.fullmatch(_strip(_without_marks(value)).replace(".", "").strip())
    if match is None:
        return None
    roman, *digits = match.groups()
    return _ROMAN_QUARTERS[roman] if roman else int(digits[0] or digits[1])


def _quarter_in_label(label: str) -> int | None:
    """Quarter of "2024 I" or "I trimestre 2024"; 0 for a bare year, else None."""
    if _year_only(label) is not None:
        return 0
    return _quarter(re.sub(r"(?<!\d)\d{4}(?!\d)", "", label).strip(" -/_"))


def _period_bounds(desde: str, hasta: str) -> tuple[tuple[int, int] | None, tuple[int, int] | None]:
    start = _period_key(desde) if desde else None
    end = _period_key(hasta) if hasta else None
    if desde and start is None:
        raise ValueError("desde debe ser un período YYYY, YYYY-MM o mes-año")
    if hasta and end is None:
        raise ValueError("hasta debe ser un período YYYY, YYYY-MM o mes-año")
    if start and end:
        start_cmp = (start[0], start[1] or 1)
        end_cmp = (end[0], end[1] or 12)
        if start_cmp > end_cmp:
            raise ValueError("desde no puede ser mayor que hasta")
    return start, end


def _period_in_bounds(
    period: tuple[int, int],
    start: tuple[int, int] | None,
    end: tuple[int, int] | None,
) -> bool:
    year, month = period
    if month == 0:
        return (start is None or year >= start[0]) and (end is None or year <= end[0])
    return (start is None or (year, month) >= (start[0], start[1] or 1)) and (
        end is None or (year, month) <= (end[0], end[1] or 12)
    )


def _selected_columns(header: tuple[Any, ...], desde: str, hasta: str) -> list[tuple[int, str]]:
    start, end = _period_bounds(desde, hasta)

    selected = []
    for index, value in enumerate(header[1:], start=1):
        # A period header cell is a label (str), a real date, or a bare
        # integer year as openpyxl returns "2024". Floats and booleans are
        # data values: a row like ("Banano", 1950.5, 2024.0) is a series,
        # never a header, even when its label happens to contain "ano".
        if not isinstance(value, (str, datetime, int)) or isinstance(value, bool):
            continue
        period = _period_key(value)
        if period is None or not _period_in_bounds(period, start, end):
            continue
        selected.append((index, str(value)))
    return selected


def _has_text(value: Any) -> bool:
    return bool(_cell(value).strip())


# "(1)", "(p)", "(2)(3)" or "*": a pointer to a footnote, never a figure.
_NOTE_MARK_RE = re.compile(
    r"\s*(?:(?:\(\s*(?:\d{1,2}|[a-z]{1,4})\s*\)\s*)+|\*+\s*)$", re.IGNORECASE
)


def _is_note_mark(value: Any) -> bool:
    return isinstance(value, str) and _NOTE_MARK_RE.match(value) is not None


def _period_columns(
    all_rows: list[tuple[Any, ...]], header_index: int, first: int
) -> tuple[list[tuple[int, str, tuple[int, int]]], int] | None:
    """Period columns as (index, label, period), plus the first body row.

    In the monthly tables (IEM-314-e, IEM-121-e...) the year is a merged cell
    over a second row of months, so only the first month's column carries it.
    Reading that column as the whole year would mislabel January as "2025" and
    drop the other months: the year is carried right instead and joined with
    the row below ("2025-01").  Returns None when a column holds data but its
    period cannot be told.
    """
    header = all_rows[header_index]
    columns = [
        (index, str(value), period)
        for index, value in enumerate(header)
        if index >= first
        and isinstance(value, (str, datetime, int))
        and not isinstance(value, bool)
        and (period := _period_key(value)) is not None
    ]
    body_start = header_index + 1
    # The legacy HTML grid repeats a merged cell instead of leaving blanks.
    repeated = len({label for _, label, _ in columns}) != len(columns)
    years = {index: year for index, _, _ in columns if (year := _year_only(header[index]))}
    if len(columns) < 2 or not years:
        # Two columns under one label would overwrite each other.
        return None if repeated else (columns, body_start)

    # Merged header: columns right of the first year with no header cell of
    # their own, but with something below.
    width = max(len(row) for row in all_rows[header_index:])
    unlabeled = [
        index
        for index in range(columns[0][0], width)
        if (index >= len(header) or not _has_text(header[index]))
        # A column of footnote marks alone has no period and needs none.
        and any(
            index < len(row) and _has_text(row[index]) and not _is_note_mark(row[index])
            for row in all_rows[body_start:]
        )
    ]
    if len(years) != len(columns):
        # Years next to another period ("Variación 2026/2025"): a figure with no
        # header right of a year is one of its months, so the year's own column
        # is not the whole year either.  Which columns it spans is not certain.
        labeled = [i for i in range(len(header)) if _has_text(header[i])]
        under_year = any(max(i for i in labeled if i < index) in years for index in unlabeled)
        return None if repeated or under_year else (columns, body_start)
    if not unlabeled and not repeated:
        return columns, body_start

    sub_index = next(
        (i for i in range(body_start, len(all_rows)) if any(_has_text(v) for v in all_rows[i])),
        None,
    )
    if sub_index is None:
        return None
    subheader = all_rows[sub_index]
    if any(_is_number(value) or isinstance(value, datetime) for value in subheader):
        return None

    merged: list[tuple[int, str, tuple[int, int]]] = []
    year: int | None = None
    last_month = 0
    for index in range(columns[0][0], width):
        if index < len(header) and _has_text(header[index]) and index not in years:
            return None  # a non-period column among the years
        if index in years and years[index] != year:
            year, last_month = years[index], 0
        text = _clean_header_part(subheader[index]) if index < len(subheader) else ""
        if not text or _is_note_mark(text):
            if index in unlabeled:
                return None
            if index in years:
                merged.append((index, str(year), (year or 0, 0)))
            continue
        month = _month_name(text)
        if month is None:
            if any(char.isdigit() for char in text):
                return None  # already a data row (the HTML grid is all text)
            merged.append((index, f"{year} {text}", (year or 0, 0)))
            continue
        if month <= last_month:
            return None  # the year changed without saying so
        last_month = month
        merged.append((index, f"{year}-{month:02d}", (year or 0, month)))
    if len({label for _, label, _ in merged}) != len(merged):
        return None
    return merged, sub_index + 1


_UNIT_RE = re.compile(
    r"\b(?:usd|dolares|porcentajes?|porcentual(?:es)?|indices?|base|miles|millones|unidades"
    r"|tasas?|variacion(?:es)?|barriles|toneladas|puntos|habitantes|relacion con el pib)\b|%"
)
# A label that can only be a unit. Narrower than _UNIT_RE on purpose: "Variación
# de existencias" or "Índice de confianza" are also names of series.
_UNIT_LABEL_RE = re.compile(
    r"\s*(?:en\s+)?(?:"
    r"(?:miles|millones)(?:\s+de)?\s+(?:usd|us\$|dolares|barriles|toneladas|habitantes)\b"
    r"|porcentajes?(?:\s+(?:del?|respecto)\b.*)?\s*(?:\(|$)"
    r"|(?:usd|dolares|%|indices?)\s*(?:[(,]|$)"
    r"|relacion con el pib\b|variacion porcentual\b|tasas? de variacion\b)"
)


def _sheet_heading(all_rows: list[tuple[Any, ...]], header_index: int) -> dict[str, Any]:
    """The lines printed above the header, and which of them state the unit.

    BCE writes the unit once, under the table title ("Miles de USD"), and it
    differs between sibling tables: without it a value can be read 1,000 times
    off.  ``unidad_tabla`` is None when no line states it; it is never guessed.
    """
    lines = []
    for row in all_rows[:header_index]:
        cells = [_WS_RE.sub(" ", _cell(value)).strip() for value in row if _has_text(value)]
        # More than two cells is an upper header level, not a title line.
        if 1 <= len(cells) <= 2:
            lines.append(" ".join(cells))
    # The first line is the title, where words like "índice" name the topic.
    units = [line for line in lines[1:] if _UNIT_RE.search(_strip(line))]
    return {"encabezado_hoja": lines, "unidad_tabla": "; ".join(units) or None}


def _collect_blocks(
    body: list[tuple[Any, ...]],
    descriptor_columns: list[int],
    selected: list[tuple[int, str]],
    max_rows: int,
) -> list[dict[str, Any]]:
    """Group series under the banner ("Millones de USD") they sit below.

    A row with a label and no values is a banner when it opens the body or
    follows a blank row or another banner.  Directly below a data row it is one
    only if the label is itself a unit ("Porcentaje del PIB"); otherwise it is
    a series the BCE left empty ("Derivados financieros" in IEM-321-e), and
    taking it for a banner would relabel every series after it.
    """
    blocks: list[dict[str, Any]] = []
    current: dict[str, Any] | None = None
    after_data = False
    for row in body:
        descriptors = [
            _cell(row[position]).strip()
            for position in descriptor_columns
            if position < len(row) and _has_text(row[position])
        ]
        # Check the whole row, not just the desde/hasta-selected columns: a
        # series with no data in the requested range is still a series.
        rest = row[descriptor_columns[-1] + 1 :]
        has_values = any(value is not None and not _is_note_mark(value) for value in rest)
        if not descriptors:
            if not has_values:
                after_data = False
            continue
        label = " | ".join(descriptors)
        if not has_values and (not after_data or _UNIT_LABEL_RE.match(_strip(label))):
            after_data = False
            # "Variable" is the caption of the label column, not a unit.
            unit = "" if _strip(label) in {"variable", "indicador", "serie"} else label
            current = {"unidad": unit, "series": [], "truncada": False}
            blocks.append(current)
            continue
        if current is None:
            current = {"unidad": "", "series": [], "truncada": False}
            blocks.append(current)
            if _strip(label) in {"variable", "indicador", "serie"}:
                continue
        after_data = True
        if len(current["series"]) >= max_rows:
            current["truncada"] = True
            continue
        current["series"].append(
            {
                "nombre": label,
                "valores": {
                    period: row[index] if index < len(row) else None for index, period in selected
                },
            }
        )
    return [block for block in blocks if block["series"]]


def _extract_wide_series(
    worksheet: Any, desde: str, hasta: str, max_rows: int
) -> dict[str, Any] | None:
    """Read the common IEM shape: periods across columns, series down rows.

    This is verified against IEM-431-e. Other IEM tables can differ, so a
    non-match returns None and the caller gives a layout-preserving preview.
    """
    all_rows = list(worksheet.iter_rows(values_only=True))
    header_index = next(
        (
            index
            for index, row in enumerate(all_rows)
            if row
            and any(
                token in _strip(str(row[0] or "")) for token in ("period", "ano", "fecha", "mes")
            )
            and len(_selected_columns(row, "", "")) >= 2
        ),
        None,
    )
    if header_index is None:
        return None

    start, end = _period_bounds(desde, hasta)
    located = _period_columns(all_rows, header_index, 1)
    if located is None:
        return None
    columns, body_start = located
    selected = [
        (index, label) for index, label, period in columns if _period_in_bounds(period, start, end)
    ]
    if not selected:
        # The table has periods, just not any within desde/hasta -- let the
        # caller fall back to _extract_long_table / the raw preview instead
        # of failing outright.
        return None

    blocks = _collect_blocks(all_rows[body_start:], [0], selected, max_rows)
    if not blocks:
        return None
    return {
        "formato": "series_ancho",
        **_sheet_heading(all_rows, header_index),
        "periodos": [period for _, period in selected],
        "bloques": blocks,
    }


_FOOTNOTE_RE = re.compile(r"^\s*(\(\w{1,4}\)|fuente\b|nota\b|notas\b|elaboraci)", re.IGNORECASE)
_HEADER_MARKER_RE = re.compile(r"(?:\s*\(\s*(?:\d+|p|prel|sd|e)\s*\))+\s*$", re.IGNORECASE)
_YEAR_ONLY_RE = re.compile(
    rf"\s*(\d{{4}})(?:\s*(?:\(\s*\w{{1,5}}\s*\)|{_LABEL_MARK}))*\s*$", re.IGNORECASE
)
_MAX_HEADER_ROWS = 4
_HEADER_JOINER = " — "


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _year_only(value: Any) -> int | None:
    """Return the year when the cell is just a year (2024, "2024 (p)", "2024 (1)(2)*")."""
    if value is None or isinstance(value, (bool, datetime)):
        return None
    if isinstance(value, float):
        value = int(value) if value.is_integer() else None
    match = _YEAR_ONLY_RE.match(str(value)) if value is not None else None
    if match is None:
        return None
    year = int(match.group(1))
    return year if _MIN_YEAR <= year <= _max_year() else None


def _month_name(value: Any) -> int | None:
    if not isinstance(value, str):
        return None
    return month_number(_without_marks(value))


_MONTH_RANGE_RE = re.compile(r"^([^\W\d_.]+\.?)\s*[-–]\s*([^\W\d_.]+\.?)$")


def _month_range(value: Any) -> tuple[int, str] | None:
    """Return (first month, cleaned label) for "Enero - Marzo" style cells."""
    if not isinstance(value, str):
        return None
    text = _WS_RE.sub(" ", value).strip()
    match = _MONTH_RANGE_RE.match(_without_marks(text))
    if match is None:
        return None
    first, last = _month_name(match.group(1)), _month_name(match.group(2))
    return (first, text) if first and last else None


_PERIOD_HEADER_TOKENS = ("period", "ano", "fecha", "mes", "variable")


def _clean_header_part(value: Any) -> str:
    text = _WS_RE.sub(" ", _cell(value)).strip()
    return _HEADER_MARKER_RE.sub("", text).strip()


def _is_subheader_row(row: tuple[Any, ...], period_index: int) -> bool:
    """A header continuation: text-only, no period/number, period column blank."""
    if period_index < len(row) and _cell(row[period_index]).strip():
        # The period column may repeat its own caption ("Período") on a
        # continuation row; anything else there is data.
        caption = _strip(_cell(row[period_index]))
        if not any(token in caption for token in _PERIOD_HEADER_TOKENS) or any(
            ch.isdigit() for ch in caption
        ):
            return False
    cells = [value for position, value in enumerate(row) if position != period_index]
    next_cell = row[period_index + 1] if period_index + 1 < len(row) else None
    if _month_name(next_cell) is not None or _month_range(next_cell) is not None:
        return False  # a continuation month row of the body, not a header
    # Whole numbers can be header labels (tenor "30", "90", "180"); anything
    # fractional or a date is a data value.
    if any(
        isinstance(value, datetime)
        or (_is_number(value) and not (isinstance(value, int) or float(value).is_integer()))
        for value in cells
    ):
        return False
    return any(isinstance(value, str) and value.strip() for value in cells)


def _flatten_headers(levels: list[tuple[Any, ...]], width: int) -> list[str]:
    """Join stacked header rows into one name per column.

    Upper levels are forward-filled horizontally (merged cells only carry a
    value in their first cell) over columns that have any header text of their
    own; the deepest level is never filled.
    """
    grid = [
        [_clean_header_part(row[i]) if i < len(row) else "" for i in range(width)] for row in levels
    ]
    active = [any(level[i] for level in grid) for i in range(width)]
    for level in grid[:-1]:
        carry = ""
        for i in range(width):
            if level[i]:
                carry = level[i]
            elif active[i] and carry:
                level[i] = carry
    names = []
    for i in range(width):
        parts: list[str] = []
        for level in grid:
            if level[i] and (not parts or parts[-1] != level[i]):
                parts.append(level[i])
        names.append(_HEADER_JOINER.join(parts))
    return names


def _continues(
    previous: list[tuple[tuple[int, int], bool]], period: tuple[int, int], annual: bool
) -> bool:
    """Whether a period follows on from a block's rows (same frequency and order).

    ``annual`` comes from the label, not the period: "2009 Enero-mayo" (old
    IEM-25) reads as 2009 but is part of the monthly rows, back in dollars.
    """
    if not previous:
        return True
    last, last_annual = previous[-1]
    if last_annual != annual:
        return False
    descending = len(previous) > 1 and last < previous[-2][0]
    return period < last if descending else period > last


def _section_after_blank(section: str, opens_bare: bool, own_columns: bool) -> str:
    """Block of the rows below a blank row whose periods start over.

    In IEM-24-e the annual rows open the table under no banner, a block in
    "Porcentaje del PIB" follows, and the monthly rows after it are back in the
    sheet's own unit: no block.  A caption that is not a unit ("A diciembre",
    IEM-421-e) just ends.  Otherwise nothing says whether the unit still
    applies, and an empty block would hide that.
    """
    if not own_columns and (opens_bare or not _UNIT_RE.search(_strip(section))):
        return ""
    return f"Sin confirmar: filas tras una línea en blanco, después de «{section}»"


def _names_a_date(label: str) -> bool:
    """Whether an unreadable label seems to state another year ("20251", "Enero '25")."""
    text = _strip(label)
    if re.match(r"\W*(?:ano\s*)?\d{2}", text):
        return True
    words = re.findall(r"[^\W\d_]+", text)
    return bool(re.search(r"\d{2}", text)) and any(month_number(word) for word in words)


def _has_figure(values: list[Any]) -> bool:
    return any(
        _is_number(value) or re.fullmatch(r"\s*-?\d[\d.,]*\s*", _cell(value)) for value in values
    )


def _row_label(row: tuple[Any, ...]) -> str:
    return next((_cell(v).strip() for v in row if _has_text(v) and not _is_number(v)), "")


def _omitted_rows(labels: list[str]) -> dict[str, Any]:
    """Fields that say how many rows were left out for want of a period, if any."""
    if not labels:
        return {}
    named = list(dict.fromkeys(f"«{label}»" if label else "sin etiqueta" for label in labels))
    shown = ", ".join(named[:5]) + (" y otras" if len(named) > 5 else "")
    return {
        "filas_sin_periodo": len(labels),
        "aviso_periodos": (
            f"La hoja tiene {len(labels)} fila(s) con cifras cuyo período no se pudo leer "
            f"({shown}). No se incluyen aquí: revísalas en el archivo oficial."
        ),
    }


def _extract_long_table(
    worksheet: Any, desde: str, hasta: str, max_rows: int
) -> dict[str, Any] | None:
    """Read a second common shape: one observation per row.

    This handles tables whose header has columns such as Año/Período,
    Variable and Valor.  Multi-row (merged) headers are flattened into one
    name per column (levels joined with " — "), a year that appears only on
    the first month row is carried down the month rows, and blank-header
    month columns are merged into a normalized ``Período`` ("2024-01", or
    "2024" for annual rows).  Footnotes end the table; one-cell banner rows
    ("Porcentaje del PIB") become a ``Bloque`` column.  After a blank row the
    block goes on only if the periods do; see ``_section_after_blank``.  Cell
    values are never altered.  A row with figures whose period cannot be read
    is left out and reported in ``aviso_periodos``, never dated by the row above.
    """
    all_rows = list(worksheet.iter_rows(values_only=True))
    header_index = None
    header: tuple[Any, ...] | None = None
    period_index = None
    for index, row in enumerate(all_rows[:40]):
        names = [_strip(str(value or "")) for value in row]
        candidate_period = next(
            (
                position
                for position, name in enumerate(names)
                if any(token in name for token in ("period", "ano", "fecha", "mes"))
            ),
            None,
        )
        nonempty = sum(bool(name) for name in names)
        if candidate_period is not None and nonempty >= 2:
            header_index = index
            header = row
            period_index = candidate_period
            break
    if header_index is None or header is None or period_index is None:
        return None

    start, end = _period_bounds(desde, hasta)

    levels = [header]
    heading_end = header_index
    if period_index > 0 and not any(
        _cell(header[i]).strip() for i in range(min(period_index, len(header)))
    ):
        # The caption matched a later column ("Fecha Final") while the real
        # period columns (year, month) to its left have no header at all.
        lead = [r for r in all_rows[header_index + 1 : header_index + 60] if r]
        if (
            sum(_year_only(r[0]) is not None for r in lead) >= 1
            and sum(len(r) > 1 and _month_name(r[1]) is not None for r in lead) >= 2
        ):
            period_index = 0
            top = header_index
            while top > 0 and _is_subheader_row(all_rows[top - 1], 0):
                top -= 1
                levels.insert(0, all_rows[top])
            heading_end = top
    body_start = header_index + 1
    while (
        len(levels) < _MAX_HEADER_ROWS
        and body_start < len(all_rows)
        and _is_subheader_row(all_rows[body_start], period_index)
    ):
        levels.append(all_rows[body_start])
        body_start += 1
    body = all_rows[body_start:]

    if len(levels) == 1:
        names = _trim_trailing_blanks([_cell(value) for value in header])
    else:
        width = max(
            (i + 1 for row in levels for i, value in enumerate(row) if _cell(value).strip()),
            default=0,
        )
        names = _flatten_headers(levels, width)
        # Unnamed columns that do carry data stay addressable.
        carries_data = {
            i
            for row in body
            for i, value in enumerate(row[:width])
            if value is not None and _cell(value).strip()
        }
        names = [
            name or (f"Columna {_column_letter(i)}" if i in carries_data else "")
            for i, name in enumerate(names)
        ]
        names = _trim_trailing_blanks(names)

    # A blank-header column right of the period column holding month names
    # means "year in column A (first row only), month in column B".
    month_col = period_index + 1
    composite = False
    if month_col < len(names) or month_col < max((len(r) for r in levels), default=0):
        header_blank = not any(
            _cell(row[month_col]).strip() for row in levels if month_col < len(row)
        )
        month_hits = 0
        quarter_hits = 0
        for row in body:
            if _FOOTNOTE_RE.match(_cell(row[period_index]) if period_index < len(row) else ""):
                break
            if month_col < len(row) and (
                _month_name(row[month_col]) is not None or _month_range(row[month_col]) is not None
            ):
                month_hits += 1
            elif month_col < len(row) and not _has_text(row[period_index]):
                quarter_hits += _quarter(row[month_col]) is not None
        composite = header_blank and (month_hits >= 2 or quarter_hits >= 2)
    # "Año | Mes" with captions of their own: both columns stay as published.
    captioned = (
        not composite
        and month_col < len(names)
        and _strip(_clean_header_part(names[month_col])) in {"mes", "meses", "trimestre"}
    )

    period_header = "Período"
    first_data_col = month_col + 1 if composite else 0
    out_headers = [period_header, *names[first_data_col:]] if composite else list(names)

    year: int | None = None
    month: int | None = None
    month_text = ""
    section = ""
    saw_section = False
    banner_run = False
    own_columns = False
    after_blank = False
    # The table opens with rows under no banner: they carry the sheet's unit.
    opens_bare = False
    block_periods: list[tuple[tuple[int, int], bool]] = []
    seen_data = False
    # Set by a row whose label is not a period ("Variación anual (%)"): the
    # rows below keep the year only if their months go on from the last ones.
    unsure = False
    # Last quarter read in the period column, 0 below a bare year.
    quarter: int | None = None
    omitted: list[str] = []
    header_label = _cell(header[period_index]).strip()
    parsed: list[tuple[str, list[str]]] = []
    for raw_row in body:
        first = _cell(raw_row[period_index]).strip() if period_index < len(raw_row) else ""
        if seen_data and (
            _FOOTNOTE_RE.match(first)
            or (len(first) > 150 and not any(_cell(v).strip() for v in raw_row[period_index + 1 :]))
        ):
            break
        others = [
            _cell(value).strip()
            for position, value in enumerate(raw_row)
            if position != period_index and not (composite and position == month_col)
        ]
        if not any(others):
            # Banner row ("Porcentaje del PIB"), not data and not a footnote.
            # A unit banner may name a base year ("USD encadenados ... 2018").
            empty_period = _period_key(first)
            next_quarter = None if composite or quarter is None else _quarter(first)
            is_month = (
                _month_name(first) is not None
                or _month_range(first) is not None
                or next_quarter is not None
            )
            if composite and first and month_col < len(raw_row) and _has_text(raw_row[month_col]):
                # A month without figures under a label that is not a year.
                is_month = is_month or empty_period is None
                year = None if empty_period is None else year
            is_banner = not is_month and (
                empty_period is None or _UNIT_RE.search(_strip(first)) is not None
            )
            if first and is_banner and not _FOOTNOTE_RE.match(first):
                section = f"{section} — {first}" if banner_run and section else first
                banner_run = True
                saw_section = True
                own_columns = after_blank = False
                block_periods = []
            elif not any(_has_text(value) for value in raw_row):
                after_blank = not banner_run
            elif empty_period is not None:
                # "2025 | Enero" with no figures yet: skipped, but the month
                # rows below it belong to its year, not to the previous one.
                year, month, month_text = empty_period[0], None, ""
                unsure = False
                quarter = _quarter_in_label(first)
            elif next_quarter is not None and quarter is not None:
                quarter = next_quarter if abs(next_quarter - quarter) <= 1 else None
            continue
        if seen_data and first and first == header_label:
            # IEM-441-e repeats the header lower down with other variables;
            # say so in the Bloque, or GDP per capita would read as GDP.
            own = [
                f"{names[position]} = {_cell(value).strip()}"
                for position, value in enumerate(raw_row[: len(names)])
                if position != period_index and _has_text(value)
            ]
            section = " — ".join(
                [*([section] if section else []), "otras columnas: " + "; ".join(own)]
            )
            banner_run = saw_section = own_columns = True
            after_blank = False
            block_periods = []
            continue
        if composite:
            new_year = _year_only(raw_row[period_index] if period_index < len(raw_row) else None)
            month_cell = raw_row[month_col] if month_col < len(raw_row) else None
            own_label = bool(first) and new_year is None and not _is_note_mark(first)
            if new_year is not None:
                year, month, month_text, unsure = new_year, None, "", False
            elif own_label:
                stated = _period_key(first)
                if _has_text(month_cell) or (
                    _names_a_date(first) and (stated is None or stated[0] != year)
                ):
                    year = None  # a year that cannot be read
                unsure = True
            if _has_text(month_cell) and not own_label:
                text = _cell(month_cell).strip()
                month = _month_name(month_cell)
                # A marked month keeps the mark in its label: "2026 Marzo (p)".
                month_text = "" if month and _without_marks(text) == text else text
                if month is None and (ranged := _month_range(month_cell)):
                    month, month_text = ranged
                elif month is None and month_hits < 2 and (named := _quarter(month_cell)):
                    month = (named - 1) * 3 + 1
            if unsure and not own_label:
                if month and _has_text(month_cell) and block_periods and year is not None:
                    unsure = not _continues(block_periods, (year, month), False)
                if unsure:
                    year = None
            if year is None or own_label:
                if _has_figure(raw_row[first_data_col:]):
                    omitted.append(first or _row_label(raw_row))
                banner_run = banner_run and not seen_data
                continue
            period = (year, month or 0)
            label = (
                f"{year} {month_text}"
                if month_text
                else f"{year}-{month:02d}"
                if month
                else str(year)
            )
            cells = [_cell(value) for value in raw_row[first_data_col : len(names)]]
        else:
            cell = raw_row[period_index] if period_index < len(raw_row) else None
            cells = [_cell(value) for value in raw_row[: len(names)]]
            bare_month = _month_name(cell)
            bare_quarter = None if quarter is None else _quarter(cell)
            if bare_quarter is not None and abs(bare_quarter - (quarter or 0)) <= 1:
                bare_month, quarter = (bare_quarter - 1) * 3 + 1, bare_quarter
            else:
                quarter = None if first else quarter
            if unsure and bare_month is not None and year is not None:
                unsure = not (
                    block_periods and _continues(block_periods, (year, bare_month), False)
                )
                year = None if unsure else year
            period = None
            if bare_month is not None and year is not None:
                # "2024 Enero" is followed by bare "Febrero", "Marzo"... rows.
                period = (year, bare_month)
                cells[period_index] = f"{year} {_cell(cell).strip()}"
            elif bare_month is None:
                period = _period_key(cell)
                if captioned and month_col < len(raw_row):
                    own_month = _month_name(raw_row[month_col])
                    if own_month is None and (named := _quarter(raw_row[month_col])):
                        own_month = (named - 1) * 3 + 1
                    if own_month and not first and year is not None:
                        # The year is printed on its first month only.
                        period = (year, own_month)
                        cells[period_index] = str(year)
                    elif own_month and period is not None and _year_only(cell) is not None:
                        period = (period[0], own_month)
                if period is not None:
                    year, unsure = period[0], False
                    quarter = quarter if not first else _quarter_in_label(first)
                elif first and not _is_note_mark(first):
                    unsure = True
                    year = None if _names_a_date(first) or captioned else year
            label = ""
        seen_data = True
        banner_run = False
        opens_bare = opens_bare or not saw_section
        if period is not None:
            has_month = (composite or captioned) and any(
                _has_text(v) for v in raw_row[month_col : month_col + 1]
            )
            annual = _year_only(first) is not None and not has_month
            if after_blank and section and not _continues(block_periods, period, annual):
                section = _section_after_blank(section, opens_bare, own_columns)
                own_columns = False
                block_periods = []
            after_blank = False
            block_periods.append((period, annual))
        if period is None:
            if _has_figure([v for i, v in enumerate(raw_row) if i != period_index]):
                omitted.append(first or _row_label(raw_row))
            continue
        if not _period_in_bounds(period, start, end):
            continue
        parsed.append((section, [label, *cells] if composite else cells))

    if not parsed:
        return None
    with_sections = saw_section and any(sec for sec, _ in parsed)
    if with_sections:
        insert_at = 1 if composite else period_index + 1
        out_headers = [*out_headers[:insert_at], "Bloque", *out_headers[insert_at:]]
    rows: list[list[str]] = []
    for sec, cells in parsed[:max_rows]:
        if with_sections:
            insert_at = 1 if composite else period_index + 1
            cells = [*cells[:insert_at], sec, *cells[insert_at:]]
        rows.append(_trim_trailing_blanks(cells))
    result: dict[str, Any] = {
        "formato": "tabla_larga",
        **_sheet_heading(all_rows, heading_end),
        "encabezados": out_headers,
        "filas": rows,
        "filas_totales": len(parsed),
        "truncada": len(parsed) > len(rows),
        **_omitted_rows(omitted),
    }
    if len(levels) > 1:
        result["niveles_encabezado"] = len(levels)
    return result


def _column_letter(index: int) -> str:
    letters = ""
    index += 1
    while index:
        index, remainder = divmod(index - 1, 26)
        letters = chr(65 + remainder) + letters
    return letters


def _extract_matrix_series(
    worksheet: Any, desde: str, hasta: str, max_rows: int
) -> dict[str, Any] | None:
    """Normalize tables with several descriptor columns before the periods.

    Some IEM families use a matrix such as ``Código | Descripción | 2025 | …``
    or put quarterly/monthly labels in a header row that is not named
    ``Período``.  The existing wide parser intentionally stays conservative;
    this parser handles that family while preserving the source descriptors.
    """
    all_rows = list(worksheet.iter_rows(values_only=True))
    header_index = next(
        (
            index
            for index, row in enumerate(all_rows[:50])
            if sum(_period_key(value) is not None for value in row) >= 2
        ),
        None,
    )
    if header_index is None:
        return None

    start, end = _period_bounds(desde, hasta)
    located = _period_columns(all_rows, header_index, 0)
    if located is None or not located[0]:
        return None
    columns, body_start = located
    selected = [
        (index, label) for index, label, period in columns if _period_in_bounds(period, start, end)
    ]
    if not selected:
        return None

    descriptor_columns = list(range(min(index for index, _, _ in columns)))
    if not descriptor_columns:
        return None
    blocks = _collect_blocks(all_rows[body_start:], descriptor_columns, selected, max_rows)
    if not blocks:
        return None
    return {
        "formato": "series_matriz",
        **_sheet_heading(all_rows, header_index),
        "periodos": [period for _, period in selected],
        "columnas_descriptivas": [
            _cell(all_rows[header_index][position]) for position in descriptor_columns
        ],
        "bloques": blocks,
    }
