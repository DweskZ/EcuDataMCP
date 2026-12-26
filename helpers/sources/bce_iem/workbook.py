"""Readers and layout-preserving previews for IEM tables."""

from __future__ import annotations

import io
from typing import Any

from helpers.sources.bce_iem.legacy import _expand_table_grid, _TableGridParser
from helpers.sources.bce_iem.series import _cell, _trim_trailing_blanks


def load_workbook(*args: Any, **kwargs: Any) -> Any:
    # openpyxl costs ~0.4 s to import; deferring it keeps it off the server's
    # startup path, where slow launches made stdio clients time out.
    from openpyxl import load_workbook as _load_workbook

    return _load_workbook(*args, **kwargs)


# Columns per row in a preview.
_MAX_PREVIEW_COLUMNS = 30


def _inspect_worksheet_rows(rows_iterable: Any, max_rows: int) -> dict[str, Any]:
    """Shared row-collection logic behind _inspect_xlsx/_inspect_legacy_xls."""
    rows: list[list[str]] = []
    nonempty_total = 0
    width = 0
    for row in rows_iterable:
        rendered = _trim_trailing_blanks([_cell(value) for value in row])
        if not any(rendered):
            continue
        nonempty_total += 1
        if len(rows) < max_rows:
            rows.append(rendered[:_MAX_PREVIEW_COLUMNS])
            width = max(width, len(rendered))
    preview: dict[str, Any] = {
        "vista": rows,
        "filas_mostradas": len(rows),
        "truncada": nonempty_total > len(rows) or width > _MAX_PREVIEW_COLUMNS,
    }
    if width > _MAX_PREVIEW_COLUMNS:
        preview["columnas_totales"] = width
        preview["columnas_mostradas"] = _MAX_PREVIEW_COLUMNS
    return preview


def _inspect_xlsx(raw: bytes, max_rows: int) -> dict[str, Any]:
    """Return a layout-preserving preview without guessing a universal header.

    Individual IEM tables use different layouts.  Returning the first
    non-empty rows is safer than pretending a title row is always a header;
    dedicated parsers can be added later for high-value tables.
    """
    workbook = load_workbook(io.BytesIO(raw), read_only=True, data_only=True)
    try:
        sheets = [
            {
                "nombre": worksheet.title,
                **_inspect_worksheet_rows(worksheet.iter_rows(values_only=True), max_rows),
            }
            for worksheet in workbook.worksheets
        ]
        return {"hojas": sheets}
    finally:
        workbook.close()


class _XlsSheetAdapter:
    """Minimal openpyxl-worksheet-shaped wrapper around an xlrd Sheet.

    _extract_wide_series/_extract_long_table/_extract_matrix_series only
    ever call worksheet.iter_rows(values_only=True), so this one method is
    the entire surface needed to reuse them unchanged for legacy .xls
    tables pulled out of pre-Oct-2016 bulletin ZIPs -- normalizing xlrd's
    "" empty-cell value to None (openpyxl's convention, which the
    extraction functions' `is not None` checks depend on) and its raw date
    floats to datetime (which _period_key already handles).
    """

    def __init__(self, sheet: Any, book: Any) -> None:
        self._sheet = sheet
        self._book = book

    def iter_rows(self, values_only: bool = True):
        import xlrd

        for row_index in range(self._sheet.nrows):
            row: list[Any] = []
            for col_index in range(self._sheet.ncols):
                cell = self._sheet.cell(row_index, col_index)
                if cell.ctype in (xlrd.XL_CELL_EMPTY, xlrd.XL_CELL_BLANK) or cell.value == "":
                    row.append(None)
                elif cell.ctype == xlrd.XL_CELL_DATE:
                    row.append(xlrd.xldate.xldate_as_datetime(cell.value, self._book.datemode))
                elif (
                    cell.ctype == xlrd.XL_CELL_NUMBER
                    and isinstance(cell.value, float)
                    and cell.value.is_integer()
                ):
                    # xlrd has no separate int type -- every number comes back
                    # as float. A year header like 2025.0 stringifies to
                    # "2025.0", and _period_key's str(...).replace(".", "")
                    # turns that into "20250", breaking its 4-digit year
                    # regex. openpyxl gives plain ints for whole numbers;
                    # matching that here is what makes the shared
                    # _extract_* functions and _period_key work unchanged.
                    row.append(int(cell.value))
                else:
                    row.append(cell.value)
            yield tuple(row)


def _open_legacy_zip_member(raw: bytes) -> tuple[Any, bool]:
    """Open a ZIP-member table named ``*.xls`` as its real format.

    Confirmed live in bulletin No. 1975 (IEM-316b/312b/315a/322a.xls):
    BCE sometimes ships a modern XLSX (an OOXML zip container) inside the
    legacy bulk ZIP but keeps the old ``.xls`` filename, which made xlrd
    fail outright. Sniff the actual bytes rather than trusting the
    extension -- same principle as AGENTS.md's CKAN-format guidance.
    Returns (workbook, is_xlsx).
    """
    if raw.startswith(b"PK"):
        return load_workbook(io.BytesIO(raw), read_only=True, data_only=True), True
    import xlrd

    try:
        return xlrd.open_workbook(file_contents=raw), False
    except xlrd.XLRDError as exc:
        raise ValueError("El archivo .xls legado del boletín IEM no se pudo leer") from exc


def _inspect_legacy_xls(raw: bytes, max_rows: int) -> dict[str, Any]:
    """Layout-preserving preview for a legacy .xls table -- see _inspect_xlsx."""
    workbook, is_xlsx = _open_legacy_zip_member(raw)
    if is_xlsx:
        try:
            sheets = [
                {
                    "nombre": worksheet.title,
                    **_inspect_worksheet_rows(worksheet.iter_rows(values_only=True), max_rows),
                }
                for worksheet in workbook.worksheets
            ]
        finally:
            workbook.close()
        return {"hojas": sheets}
    sheets = [
        {
            "nombre": sheet.name,
            **_inspect_worksheet_rows(_XlsSheetAdapter(sheet, workbook).iter_rows(), max_rows),
        }
        for sheet in workbook.sheets()
    ]
    return {"hojas": sheets}


def _inspect_frameset_table(raw: bytes, max_rows: int) -> dict[str, Any]:
    """Layout-preserving preview for a frameset-era section page's raw HTML
    <TABLE>(s) -- see _inspect_xlsx. Never attempted as wide/long/matrix:
    this era's header hierarchies (nested ROWSPAN/COLSPAN groups, footnote
    markers mixed into header text) are genuinely irregular enough that
    guessing a semantic shape isn't safe -- the resolved grid is the
    honest result.
    """
    html = raw.decode("cp1252", errors="replace")
    parser = _TableGridParser()
    parser.feed(html)
    sheets = []
    for index, rows in enumerate(parser.tables, start=1):
        grid = [row for row in _expand_table_grid(rows) if any(cell for cell in row)]
        sheets.append(
            {
                "nombre": f"Tabla {index}",
                "vista": grid[:max_rows],
                "filas_mostradas": min(len(grid), max_rows),
                "truncada": len(grid) > max_rows,
            }
        )
    return {"hojas": sheets}
