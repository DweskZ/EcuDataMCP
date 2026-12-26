"""Report-table tidying and plain-text table rendering."""

import csv
from typing import Any

from helpers.tabular import _sniff_delimiter

_HEADER_SCAN_ROWS = 30
_PREAMBLE_MAX_ROWS = 10


def _unwrap_quoted_line(row: list[str]) -> list[str]:
    """Split a row whose whole line was quoted into one cell.

    INEC's tabulados (ENDI R3, 2026-11-07) quote some entire lines, e.g.
    the line for Nacional starts with a quote and keeps its own thousands
    ("4,288") as doubled quotes inside, so the CSV reader returns the
    line as a single cell. Re-parse that cell when it clearly holds several
    fields; a lone title with a comma ("..., que están") is left alone.
    """
    cells = [c for c in row if c.strip()]
    if len(cells) != 1 or row[0] != cells[0]:
        return row
    text = cells[0]
    delimiter = _sniff_delimiter(text)
    if delimiter not in text:
        return row
    try:
        fields = next(csv.reader([text], delimiter=delimiter))
    except (csv.Error, StopIteration):
        return row
    filled = [f for f in fields if f.strip()]
    if len(filled) >= 3 or (len(filled) >= 2 and '"' in text):
        return fields
    return row


def _tidy_report_table(table: list[list[str]], skip_rows: int) -> dict[str, Any]:
    """Find the real header in a report-style table and drop empty columns.

    Statistical tabulados (INEC, BCE) open with a title block -- table
    number, indicator, population, source -- before the column header, and
    often carry hundreds of empty trailing columns. `skip_rows` < 0 detects
    the header as the first row at least half as full as the fullest of the
    first _HEADER_SCAN_ROWS rows; 0 keeps row 1; n skips n rows. A normal
    CSV, whose first row is already the fullest, comes back unchanged.
    """
    table = [_unwrap_quoted_line(row) for row in table]
    if skip_rows >= 0:
        header_row = min(skip_rows, max(len(table) - 1, 0))
    else:
        counts = [sum(1 for c in row if c.strip()) for row in table[:_HEADER_SCAN_ROWS]]
        fullest = max(counts, default=0)
        header_row = 0
        if fullest >= 2 and counts[0] * 2 < fullest:
            header_row = next(i for i, n in enumerate(counts) if n * 2 >= fullest)

    preamble = [
        " | ".join(c.strip() for c in row if c.strip())[:300]
        for row in table[:header_row]
        if any(c.strip() for c in row)
    ][:_PREAMBLE_MAX_ROWS]
    body = table[header_row:]
    if not body:
        return {
            "headers": [],
            "rows": [],
            "header_row": header_row,
            "preamble": preamble,
            "dropped_empty_columns": 0,
        }

    width = max(len(row) for row in body)
    keep = [i for i in range(width) if any(i < len(row) and row[i].strip() for row in body)]
    trimmed = [[row[i] if i < len(row) else "" for i in keep] for row in body]
    return {
        "headers": trimmed[0],
        "rows": trimmed[1:],
        "header_row": header_row,
        "preamble": preamble,
        "dropped_empty_columns": width - len(keep),
    }


def format_table(headers: list[str], rows: list[list[str]], max_col_width: int = 40) -> str:
    """Format headers and rows as a readable text table."""
    if not headers:
        return "No data available."

    def trunc(val: str) -> str:
        val = val.strip()
        return val[:max_col_width] + "..." if len(val) > max_col_width else val

    display_headers = [trunc(h) for h in headers]
    display_rows = [[trunc(cell) for cell in row] for row in rows]

    # A title line above the real header is a one-cell header: widen it to the
    # last filled cell of any row, or every other column would vanish.
    filled = (i for row in display_rows for i, cell in enumerate(row, 1) if cell)
    ncols = max(len(display_headers), max(filled, default=0))
    display_headers += [""] * (ncols - len(display_headers))
    for row in display_rows:
        while len(row) < ncols:
            row.append("")

    col_widths = [len(h) for h in display_headers]
    for row in display_rows:
        for i, cell in enumerate(row[:ncols]):
            col_widths[i] = max(col_widths[i], len(cell))

    def fmt_row(cells: list[str]) -> str:
        return " | ".join(cell.ljust(col_widths[i]) for i, cell in enumerate(cells[:ncols]))

    lines = [fmt_row(display_headers)]
    lines.append("-+-".join("-" * w for w in col_widths))
    for row in display_rows:
        lines.append(fmt_row(row))

    return "\n".join(lines)
