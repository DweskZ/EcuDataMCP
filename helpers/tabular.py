"""Tabular parsing: CSV/JSON/XLS/XLSX/XLSB/ODS and .zip/.tar.gz previews."""

import asyncio
import codecs
import csv
import io
import json
import re
import struct
import tarfile
import zipfile
import zlib
from collections.abc import Callable, Iterator
from typing import Any, TypeVar
from xml.etree import ElementTree

import httpx

from helpers.download import MAX_DOWNLOAD_BYTES, _no_range_zip_limit, download_bytes

_MAX_DECOMPRESSED_BYTES = 20 * 1024 * 1024  # 20 MB
# Synchronous parsers (openpyxl, xlrd, pyxlsb, odfpy, pypdf) run in a worker
# thread with this bound, so a huge or pathological file never stalls every
# other request on the event loop.
PARSE_TIMEOUT_SECONDS = 60.0

T = TypeVar("T")


async def run_parser_off_loop(fn: Callable[..., T], *args: Any, **kwargs: Any) -> T:
    """Run a blocking parser in a thread, failing with a clear message on timeout."""
    try:
        return await asyncio.wait_for(
            asyncio.to_thread(fn, *args, **kwargs), timeout=PARSE_TIMEOUT_SECONDS
        )
    except TimeoutError as e:
        raise ValueError(
            f"El archivo tardó más de {int(PARSE_TIMEOUT_SECONDS)} s en analizarse; "
            "es demasiado grande o está dañado para previsualizarlo aquí."
        ) from e


_GEOM_COLUMN_NAMES = {"geom", "geometry", "the_geom", "wkt", "wkt_geom", "shape"}
_WKT_PREFIXES = (
    "POINT",
    "LINESTRING",
    "POLYGON",
    "MULTIPOINT",
    "MULTILINESTRING",
    "MULTIPOLYGON",
    "GEOMETRYCOLLECTION",
)

# "7.760,2" (thousands dot, decimal comma) or plain "168,15". A lone comma
# followed by exactly 3 digits ("1,500", "23,000") is NOT matched: it is the
# US thousands format as often as a 3-decimal European value, and guessing
# wrong is a 1000x error, so such columns are left untouched.
_EU_DECIMAL_RE = re.compile(r"^-?(?:\d{1,3}(?:\.\d{3})+,\d+|\d+,\d{1,2}|\d+,\d{4,})$")
_EU_AMBIGUOUS_RE = re.compile(r"^-?\d{1,3},\d{3}$")
# "1.000" / "12.500.000": a whole number with dot thousands. Only converted
# once the column has qualified as European through its sampled cells.
_EU_THOUSANDS_RE = re.compile(r"^-?\d{1,3}(?:\.\d{3})+$")


def _looks_like_wkt(value: str) -> bool:
    return value.strip().upper().startswith(_WKT_PREFIXES)


def strip_geometry_columns(
    headers: list[str], rows: list[list[str]]
) -> tuple[list[str], list[list[str]], list[str]]:
    """Drop columns that look like WKT/geometry data, by column name or content.

    A single polygon/multipolygon cell can be tens of KB of coordinates,
    which drowns out the rest of a preview. Returns (headers, rows, dropped_names).
    """
    if not headers:
        return headers, rows, []

    drop_idx: list[int] = []
    for i, name in enumerate(headers):
        if name.strip().lower() in _GEOM_COLUMN_NAMES:
            drop_idx.append(i)
            continue
        sample = [row[i] for row in rows[:5] if i < len(row) and row[i]]
        if sample and all(_looks_like_wkt(v) for v in sample):
            drop_idx.append(i)

    if not drop_idx:
        return headers, rows, []

    drop_set = set(drop_idx)
    dropped_names = [headers[i] for i in drop_idx]
    new_headers = [h for i, h in enumerate(headers) if i not in drop_set]
    new_rows = [[cell for i, cell in enumerate(row) if i not in drop_set] for row in rows]
    return new_headers, new_rows, dropped_names


def _convert_eu_decimal(value: str) -> str:
    v = value.strip()
    sign = "-" if v.startswith("-") else ""
    v = v.lstrip("-").replace(".", "").replace(",", ".")
    return sign + v


def normalize_eu_decimal_columns(
    headers: list[str], rows: list[list[str]]
) -> tuple[list[list[str]], list[str]]:
    """Convert columns formatted as European decimals (7.760,2 -> 7760.2).

    Ecuadorian government CSVs commonly use dot-thousands/comma-decimal
    notation. Left as-is, those values sort and parse wrong downstream.
    A column only qualifies if every sampled value matches the pattern, so
    genuinely ambiguous columns are left untouched. Returns (rows, converted_names).
    """
    if not headers or not rows:
        return rows, []

    def all_cells(i: int) -> list[str]:
        return [row[i] for row in rows if i < len(row) and row[i]]

    idxs: list[int] = []
    for i in range(len(headers)):
        sample = [row[i] for row in rows[:5] if i < len(row) and row[i]]
        if (
            sample
            and all(_EU_DECIMAL_RE.match(v.strip()) for v in sample)
            and not any(_EU_AMBIGUOUS_RE.match(c.strip()) for c in all_cells(i))
        ):
            idxs.append(i)

    if not idxs:
        return rows, []

    idx_set = set(idxs)
    new_rows = [
        [
            _convert_eu_decimal(cell)
            if i in idx_set
            and cell
            and (_EU_DECIMAL_RE.match(cell.strip()) or _EU_THOUSANDS_RE.match(cell.strip()))
            else cell
            for i, cell in enumerate(row)
        ]
        for row in rows
    ]
    return new_rows, [headers[i] for i in idxs]


def _decode_text(raw: bytes, truncated: bool = False) -> str:
    if raw.startswith(b"\xef\xbb\xbf"):
        raw = raw[3:]
    try:
        # A download cut at the size cap can end inside a multibyte UTF-8
        # character; final=False tolerates that instead of falling through
        # to latin-1 and garbling every accent in the file.
        return codecs.getincrementaldecoder("utf-8")().decode(raw, final=not truncated)
    except UnicodeDecodeError:
        pass
    # cp1252 before latin-1: latin-1 never fails, and would leave Windows
    # smart quotes and the euro sign as C1 control characters.
    for encoding in ("cp1252", "latin-1"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


_MAX_CONTAINER_UNCOMPRESSED_BYTES = 200 * 1024 * 1024


def _expanded_size(raw: bytes) -> int:
    """Size of a .zip-based file once expanded; 0 when it cannot be opened."""
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as zf:
            return sum(info.file_size for info in zf.infolist())
    except zipfile.BadZipFile:
        return 0  # the real parser reports the corrupt container


def _check_zip_container_size(raw: bytes, label: str) -> None:
    """Reject a .xlsx/.ods whose parts expand far beyond the download cap.

    The 20 MB limit applies to the compressed bytes; openpyxl and odfpy parse
    shared strings / content.xml fully into memory, so a hostile file could
    expand to gigabytes.
    """
    if _expanded_size(raw) > _MAX_CONTAINER_UNCOMPRESSED_BYTES:
        raise ValueError(
            f"El archivo {label} se expande a más de "
            f"{_MAX_CONTAINER_UNCOMPRESSED_BYTES // (1024 * 1024)} MB al "
            "descomprimirse; el preview lo rechaza. Descarga el enlace directo del "
            "recurso."
        )


def _sniff_delimiter(sample: str) -> str:
    """Guess the field delimiter from a text sample.

    Prefers csv.Sniffer (which weighs consistency across rows, not just raw
    counts) since a naive whole-sample character count is skewed by
    comma-heavy free-text fields (e.g. Spanish prose descriptions) that can
    outnumber a real ';'/tab delimiter — confirmed live against Contraloría's
    audit-report CSVs, where "," (30 occurrences, mostly inside description
    text) narrowly beat ";" (29, the actual delimiter) in a 2000-char
    sample. Falls back to counting occurrences in just the header line
    (first row only, not the whole sample) when Sniffer can't decide.
    """
    try:
        return csv.Sniffer().sniff(sample, delimiters=",;\t|").delimiter
    except csv.Error:
        pass
    first_line = sample.split("\n", 1)[0]
    delimiter = ","
    for candidate in (";", "\t", "|"):
        if first_line.count(candidate) > first_line.count(delimiter):
            delimiter = candidate
    return delimiter


def _parse_csv_bytes(raw: bytes, max_rows: int, truncated: bool = False) -> dict[str, Any]:
    cut = truncated
    text = _decode_text(raw, truncated)

    sample = text[:2000]
    delimiter = _sniff_delimiter(sample)

    reader = csv.reader(io.StringIO(text), delimiter=delimiter)
    rows_read: list[list[str]] = []
    try:
        for row in reader:
            rows_read.append(row)
            if len(rows_read) > max_rows + 1:
                truncated = True
                break
        else:
            # The bytes were cut at the size cap, so the last row can end in
            # the middle of a number (1234567 read as 1234): leave it out.
            if cut and len(rows_read) > 1:
                rows_read.pop()
    except csv.Error as e:
        # Found for real: a .zip's picked "first tabular-looking member" can
        # still turn out to be a binary file misidentified by its extension,
        # or a genuinely malformed export. Keep whatever rows parsed cleanly
        # before the bad one rather than losing the whole preview to it.
        truncated = True
        if not rows_read:
            raise ValueError(
                "El contenido no se pudo parsear como CSV (formato inválido "
                f"o no es realmente texto tabular): {e}"
            ) from e

    if not rows_read:
        return {"headers": [], "rows": [], "total_rows_in_preview": 0, "truncated": truncated}

    headers = rows_read[0]
    data_rows = rows_read[1 : max_rows + 1]
    # Below a one-cell title line the rows are wider than the "header".
    filled = max((i + 1 for row in data_rows for i, cell in enumerate(row) if cell), default=0)
    headers.extend([""] * (filled - len(headers)))

    headers, data_rows, dropped_geom = strip_geometry_columns(headers, data_rows)
    data_rows, converted_decimals = normalize_eu_decimal_columns(headers, data_rows)

    result: dict[str, Any] = {
        "headers": headers,
        "rows": data_rows,
        "total_rows_in_preview": len(data_rows),
        "truncated": truncated,
    }
    if dropped_geom:
        result["dropped_columns"] = dropped_geom
    if converted_decimals:
        result["converted_decimal_columns"] = converted_decimals
    return result


async def preview_csv(
    url: str, max_rows: int = 20, session: httpx.AsyncClient | None = None
) -> dict[str, Any]:
    """
    Download a CSV file and return the first N rows parsed.

    Returns:
        dict with 'headers', 'rows', 'total_rows_in_preview', 'truncated'
    """
    raw, truncated = await download_bytes(url, session=session)
    result = _parse_csv_bytes(raw, max_rows, truncated=truncated)
    result["format"] = "csv"
    return result


def _json_cell(value: Any) -> str:
    """Cell text of a JSON value; null is an empty cell, not the word "None"."""
    return "" if value is None else str(value)


def _cut_cell(text: str, limit: int) -> str:
    """Cell text up to ``limit`` characters; the ellipsis says it was cut."""
    return text if len(text) <= limit else text[:limit] + "…"


def _json_records_table(records: list[dict[str, Any]], max_rows: int) -> dict[str, Any]:
    """Preview of a list of JSON objects: one row each, one column per key."""
    shown = records[:max_rows]
    keys = list(dict.fromkeys(key for item in shown for key in item))
    full = [[_json_cell(item.get(k)) for k in keys] for item in shown]
    cut = {k for row in full for k, text in zip(keys, row, strict=True) if len(text) > 120}
    rows = [[_cut_cell(text, 120) for text in row] for row in full]
    keys, rows, dropped_geom = strip_geometry_columns(keys, rows)
    cut_columns = [k for k in keys if k in cut]
    result: dict[str, Any] = {
        "headers": keys,
        "rows": rows,
        "total_rows_in_preview": len(rows),
        "truncated": len(records) > max_rows or bool(cut_columns),
        "format": "json",
        "total_records": len(records),
    }
    if dropped_geom:
        result["dropped_columns"] = dropped_geom
    if cut_columns:
        result["cut_columns"] = cut_columns
    return result


async def preview_json(
    url: str, max_rows: int = 20, session: httpx.AsyncClient | None = None
) -> dict[str, Any]:
    """Preview JSON / GeoJSON as a tabular sample when possible."""
    raw, truncated = await download_bytes(url, session=session)
    if truncated:
        raise ValueError(
            "El archivo JSON supera el límite de 5 MB de este preview, así que "
            "se descargó incompleto y no se puede interpretar. Usa "
            "el enlace directo del recurso para bajarlo completo."
        )
    text = _decode_text(raw, truncated)
    data = json.loads(text)

    if isinstance(data, dict) and "features" in data and isinstance(data["features"], list):
        features = data["features"]
        rows: list[list[str]] = []
        headers = ["id", "geometry_type", "properties"]
        for feat in features[:max_rows]:
            props = feat.get("properties") or {}
            geom = feat.get("geometry") or {}
            rows.append(
                [
                    _json_cell(feat.get("id")),
                    _json_cell(geom.get("type")),
                    json.dumps(props, ensure_ascii=False)[:200],
                ]
            )
        return {
            "headers": headers,
            "rows": rows,
            "total_rows_in_preview": len(rows),
            "truncated": truncated or len(features) > max_rows,
            "format": "geojson",
            "total_records": len(features),
        }

    if isinstance(data, list):
        if not data:
            return {
                "headers": [],
                "rows": [],
                "total_rows_in_preview": 0,
                "truncated": truncated,
                "format": "json",
            }
        if all(isinstance(item, dict) for item in data[:max_rows]):
            return _json_records_table(data, max_rows)
        preview_items = data[:max_rows]
        return {
            "headers": ["value"],
            "rows": [[json.dumps(item, ensure_ascii=False)[:200]] for item in preview_items],
            "total_rows_in_preview": len(preview_items),
            "truncated": truncated or len(data) > max_rows,
            "format": "json",
            "total_records": len(data),
        }

    if isinstance(data, dict):
        record_lists = [
            k
            for k, v in data.items()
            if isinstance(v, list) and v and all(isinstance(item, dict) for item in v)
        ]
        if len(record_lists) == 1:
            # An API answer ({"success": true, "data": [...]}): its records are
            # the table, and the other keys (a total, a next page) go along.
            (records_key,) = record_lists
            return {
                **_json_records_table(data[records_key], max_rows),
                "records_key": records_key,
                "other_keys": {
                    str(k): _cut_cell(_json_cell(v), 200)
                    for k, v in data.items()
                    if k != records_key
                },
            }
        # No total_records: the number of keys is not a number of records.
        items = [(str(k), _json_cell(v)) for k, v in data.items()]
        shown = items[:max_rows]
        return {
            "headers": ["key", "value"],
            "rows": [[k, _cut_cell(text, 200)] for k, text in shown],
            "total_rows_in_preview": len(shown),
            "truncated": len(items) > max_rows or any(len(text) > 200 for _, text in shown),
            "format": "json",
        }

    return {
        "headers": ["value"],
        "rows": [[str(data)[:500]]],
        "total_rows_in_preview": 1,
        "truncated": truncated,
        "format": "json",
    }


def _cell_text(value: Any) -> str:
    """Text of a cell from a format that stores every number as a double.

    .xls and .xlsb keep 2024 as 2024.0, which would print as "2024.0" where
    the same sheet saved as .xlsx prints "2024": whole numbers drop the ".0".
    """
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer() and abs(value) < 1e15:
        return str(int(value))
    return str(value)


_MAX_EXCEL_SERIAL = 2958465  # 9999-12-31, the last date Excel can show
_EXCEL_ERRORS = {
    0x00: "#NULL!",
    0x07: "#DIV/0!",
    0x0F: "#VALUE!",
    0x17: "#REF!",
    0x1D: "#NAME?",
    0x24: "#NUM!",
    0x2A: "#N/A",
    0x2B: "#GETTING_DATA",
}


def _excel_date_text(serial: float, date1904: bool) -> str:
    """A date cell's serial number written as the .xlsx parser writes dates.

    Serials 1 to 60 (January and February 1900) are durations over a day far
    more often than dates, so they stay as the number, as does anything
    outside Excel's calendar.
    """
    from openpyxl.utils.datetime import CALENDAR_MAC_1904, CALENDAR_WINDOWS_1900, from_excel

    if not 0 <= serial <= _MAX_EXCEL_SERIAL or 1 <= serial < 61:
        return _cell_text(serial)
    return str(from_excel(serial, CALENDAR_MAC_1904 if date1904 else CALENDAR_WINDOWS_1900))


def _pad_rows(headers: list[str], rows: list[list[str]]) -> None:
    """Give every row, header included, the width of the widest one, in place."""
    width = max(map(len, (headers, *rows)))
    for row in (headers, *rows):
        row.extend([""] * (width - len(row)))


def _select_sheet(names: list[str], sheet: str) -> int:
    """Index of the requested sheet: "" -> 0, else a name, else a 1-based number.

    A name wins over a number, so a workbook whose sheets are called "2023" and
    "2024" (common in statistical publications) is read by those names, not by
    position. Names match exactly first, then case-insensitively and ignoring
    surrounding spaces; only a value that names no sheet and is a number picks
    by position. A miss raises ValueError listing the workbook's sheets.
    """
    wanted = (sheet or "").strip()
    if not wanted:
        return 0
    if wanted in names:
        return names.index(wanted)
    folded = [n.strip().casefold() for n in names]
    if wanted.casefold() in folded:
        return folded.index(wanted.casefold())
    if wanted.isdigit() and 1 <= int(wanted) <= len(names):
        return int(wanted) - 1
    listed = "; ".join(f"{i + 1}. {n}" for i, n in enumerate(names))
    raise ValueError(f"No hay una hoja '{sheet}' en el libro. Hojas disponibles: {listed}.")


def _parse_xlsx_bytes(
    raw: bytes, max_rows: int, truncated: bool, sheet: str = ""
) -> dict[str, Any]:
    from openpyxl import load_workbook

    _check_zip_container_size(raw, ".xlsx")
    wb = load_workbook(filename=io.BytesIO(raw), read_only=True, data_only=True)
    try:
        names = list(wb.sheetnames)
        ws = wb[names[_select_sheet(names, sheet)]] if sheet.strip() else wb.active
        if ws is None:
            return {
                "headers": [],
                "rows": [],
                "total_rows_in_preview": 0,
                "truncated": truncated,
                "format": "xlsx",
            }
        # Read-only mode trusts the sheet's <dimension> tag, and some exporters
        # write "A1" there for a full sheet, which came back as one cell.
        ws.reset_dimensions()
        rows_iter = ws.iter_rows(values_only=True)
        try:
            header_row = next(rows_iter)
        except StopIteration:
            return {
                "headers": [],
                "rows": [],
                "total_rows_in_preview": 0,
                "truncated": truncated,
                "format": "xlsx",
            }
        headers = [str(c) if c is not None else "" for c in header_row]
        data_rows: list[list[str]] = []
        for i, row in enumerate(rows_iter):
            if i >= max_rows:
                truncated = True
                break
            data_rows.append([str(c) if c is not None else "" for c in row])
        _pad_rows(headers, data_rows)
        return {
            "headers": headers,
            "rows": data_rows,
            "total_rows_in_preview": len(data_rows),
            "truncated": truncated,
            "format": "xlsx",
            "sheet": ws.title,
            "sheets": names,
        }
    finally:
        wb.close()


def _xls_cell_text(cell: Any, date1904: bool) -> str:
    """Text of an xlrd cell, by its type.

    xlrd gives an error cell as its code (#N/A is 42) and a date as its serial
    (2024-01-31 is 45322): both would read as figures.
    """
    import xlrd

    if cell.ctype == xlrd.XL_CELL_ERROR:
        return _EXCEL_ERRORS.get(cell.value, "#ERROR")
    if cell.ctype == xlrd.XL_CELL_DATE:
        return _excel_date_text(cell.value, date1904)
    if cell.ctype == xlrd.XL_CELL_BOOLEAN:
        return str(bool(cell.value))
    return _cell_text(cell.value)


def _parse_xls_bytes(raw: bytes, max_rows: int, truncated: bool, sheet: str = "") -> dict[str, Any]:
    import xlrd

    wb = xlrd.open_workbook(file_contents=raw)
    names = list(wb.sheet_names())
    ws = wb.sheet_by_index(_select_sheet(names, sheet))

    if ws.nrows == 0:
        return {
            "headers": [],
            "rows": [],
            "total_rows_in_preview": 0,
            "truncated": truncated,
            "format": "xls",
        }

    def row_text(index: int) -> list[str]:
        return [_xls_cell_text(cell, bool(wb.datemode)) for cell in ws.row(index)]

    headers = row_text(0)
    data_rows: list[list[str]] = []
    for i in range(1, ws.nrows):
        if len(data_rows) >= max_rows:
            truncated = True
            break
        data_rows.append(row_text(i))

    return {
        "headers": headers,
        "rows": data_rows,
        "total_rows_in_preview": len(data_rows),
        "truncated": truncated,
        "format": "xls",
        "sheet": ws.name,
        "sheets": names,
    }


# BIFF12 record ids that pyxlsb does not name.
_XLSB_WORKBOOK_PROPS, _XLSB_FORMAT, _XLSB_XF = 0x0199, 0x002C, 0x002F
_XLSB_CELL_XFS, _XLSB_CELL_XFS_END = 0x04E9, 0x04EA


def _xlsb_records(raw: bytes) -> Iterator[tuple[int, bytes]]:
    from pyxlsb.reader import BIFF12Reader

    stream = io.BytesIO(raw)
    reader = BIFF12Reader(fp=stream)
    while True:
        record_id, length = reader.read_id(), reader.read_len()
        if record_id is None or length is None:
            return
        yield record_id, stream.read(length)


def _xlsb_date_styles(raw: bytes) -> tuple[set[int], bool]:
    """(cell style indexes with a date format, workbook counts from 1904).

    pyxlsb reads neither, so every date came back as its serial number.
    """
    from openpyxl.styles.numbers import builtin_format_code, is_date_format, is_timedelta_format

    date1904 = False
    formats: dict[int, str] = {}
    dates: set[int] = set()
    with zipfile.ZipFile(io.BytesIO(raw)) as zf:
        for record_id, data in _xlsb_records(zf.read("xl/workbook.bin")):
            if record_id == _XLSB_WORKBOOK_PROPS and data:
                date1904 = bool(data[0] & 1)
                break
        if "xl/styles.bin" not in zf.namelist():
            return dates, date1904
        styles = zf.read("xl/styles.bin")
    index = -1  # -1 outside the cell formats block
    for record_id, data in _xlsb_records(styles):
        if record_id == _XLSB_FORMAT and len(data) >= 6:
            format_id, length = struct.unpack_from("<HI", data)
            formats[format_id] = data[6 : 6 + 2 * length].decode("utf-16-le", errors="replace")
        elif record_id == _XLSB_CELL_XFS:
            index = 0
        elif record_id == _XLSB_CELL_XFS_END:
            break
        elif record_id == _XLSB_XF and index >= 0 and len(data) >= 4:
            (format_id,) = struct.unpack_from("<H", data, 2)
            code = formats.get(format_id) or builtin_format_code(format_id)
            if is_date_format(code) and not is_timedelta_format(code):
                dates.add(index)
            index += 1
    return dates, date1904


class _XlsbCells:
    """pyxlsb's record reader with date and error cells turned into text.

    Worksheet.rows() keeps a cell's value and drops its style, so the
    conversion has to happen on the records it reads.
    """

    def __init__(self, reader: Any, date_styles: set[int], date1904: bool) -> None:
        self._reader = reader
        self._date_styles = date_styles
        self._date1904 = date1904
        self.seek, self.close = reader.seek, reader.close

    def __iter__(self) -> Iterator[tuple[int, Any]]:
        from pyxlsb import biff12

        numbers = {biff12.NUM, biff12.FLOAT, biff12.FORMULA_FLOAT}
        errors = {biff12.BOOLERR, biff12.FORMULA_BOOLERR}
        for record_id, item in self._reader:
            if record_id in errors:
                item = item._replace(v=_EXCEL_ERRORS.get(int(item.v, 16), "#ERROR"))
            # The style index is the low 24 bits; the rest are flags.
            elif record_id in numbers and item.style & 0xFFFFFF in self._date_styles:
                item = item._replace(v=_excel_date_text(item.v, self._date1904))
            yield record_id, item


def _parse_xlsb_bytes(
    raw: bytes, max_rows: int, truncated: bool, sheet: str = ""
) -> dict[str, Any]:
    from pyxlsb import open_workbook

    _check_zip_container_size(raw, ".xlsb")
    wb = open_workbook(io.BytesIO(raw))
    try:
        if not wb.sheets:
            return {
                "headers": [],
                "rows": [],
                "total_rows_in_preview": 0,
                "truncated": truncated,
                "format": "xlsb",
            }
        names = list(wb.sheets)
        index = _select_sheet(names, sheet)
        ws = wb.get_sheet(index + 1)
        ws._reader = _XlsbCells(ws._reader, *_xlsb_date_styles(raw))
        try:
            rows_iter = ws.rows()

            try:
                header_row = next(rows_iter)
            except StopIteration:
                return {
                    "headers": [],
                    "rows": [],
                    "total_rows_in_preview": 0,
                    "truncated": truncated,
                    "format": "xlsb",
                }
            headers = [_cell_text(c.v) for c in header_row]
            data_rows: list[list[str]] = []
            for i, row in enumerate(rows_iter):
                if i >= max_rows:
                    truncated = True
                    break
                data_rows.append([_cell_text(c.v) for c in row])
            return {
                "headers": headers,
                "rows": data_rows,
                "total_rows_in_preview": len(data_rows),
                "truncated": truncated,
                "format": "xlsb",
                "sheet": names[index],
                "sheets": names,
            }
        finally:
            ws.close()
    finally:
        wb.close()


_ODS_MAX_COLUMNS = 1024
_ODS_NUMBER_TYPES = {"float", "percentage", "currency"}
# "#N/A", "#¡DIV/0!" or "Err:502": some editors store these as a float 0.
_ODS_ERROR_RE = re.compile(r"#[^\d\s]|Err:\d")


def _ods_cell_text(cell: Any) -> str:
    """The stored value of an ODS cell, as the .xlsx parser would give it.

    The text inside the cell is what the sheet displayed: 1234 formatted with
    Spanish thousands reads "1.234", and 12.3456 with one decimal, "12,3". A
    comment is one more child of the cell, so its text is left out.
    """
    from odf.namespaces import OFFICENS
    from odf.teletype import extractText

    def stored(name: str) -> str:
        return str(cell.getAttrNS(OFFICENS, name) or "")

    # extractText takes an element, not a loose text node.
    text = "".join(
        extractText(child) if child.nodeType == child.ELEMENT_NODE else str(child.data)
        for child in cell.childNodes
        if getattr(child, "qname", None) != (OFFICENS, "annotation")
    ).strip()
    kind = stored("value-type")
    if kind in _ODS_NUMBER_TYPES and not _ODS_ERROR_RE.match(text):
        try:
            return _cell_text(float(stored("value")))
        except ValueError:
            return text
    if kind == "date":
        return stored("date-value").replace("T", " ") or text
    if kind == "boolean" and stored("boolean-value"):
        return str(stored("boolean-value") == "true")
    return text or stored("string-value").strip()


def _parse_ods_bytes(raw: bytes, max_rows: int, truncated: bool, sheet: str = "") -> dict[str, Any]:
    from odf.opendocument import load
    from odf.table import CoveredTableCell, Table, TableCell, TableRow

    if _expanded_size(raw) > _MAX_CONTAINER_UNCOMPRESSED_BYTES:
        return _parse_ods_head(raw, max_rows, sheet)
    doc = load(io.BytesIO(raw))
    tables = doc.spreadsheet.getElementsByType(Table)
    empty = {
        "headers": [],
        "rows": [],
        "total_rows_in_preview": 0,
        "truncated": truncated,
        "format": "ods",
    }
    if not tables:
        return empty
    names = [str(t.getAttribute("name")) for t in tables]
    table = tables[_select_sheet(names, sheet)]

    cell_types = {TableCell(check_grammar=False).qname, CoveredTableCell(check_grammar=False).qname}
    covered = CoveredTableCell(check_grammar=False).qname

    def row_values(row: TableRow) -> list[str]:
        values: list[str] = []
        blanks = 0
        for cell in row.childNodes:
            if getattr(cell, "qname", None) not in cell_types:
                continue
            repeat = int(cell.getAttribute("numbercolumnsrepeated") or 1)
            # A cell hidden under a merged one is its own element: skipping it
            # moved the rest of the row one column to the left.
            text = "" if cell.qname == covered else _ods_cell_text(cell)
            if not text:
                # Only written if a value follows: ODS pads the end of a row
                # with one blank cell repeated up to the sheet's full width.
                blanks += repeat
                continue
            if len(values) + blanks + repeat > _ODS_MAX_COLUMNS:
                raise ValueError(
                    f"La hoja .ods tiene más de {_ODS_MAX_COLUMNS:,} columnas; el preview "
                    "no la lee. Descarga el enlace directo del recurso."
                )
            values.extend([""] * blanks + [text] * repeat)
            blanks = 0
        return values

    all_rows: list[list[str]] = []
    for row in table.getElementsByType(TableRow):
        values = row_values(row)
        if not values:
            continue
        repeat = min(int(row.getAttribute("numberrowsrepeated") or 1), max_rows + 2)
        for _ in range(repeat):
            all_rows.append(values)
            if len(all_rows) > max_rows + 1:
                break
        if len(all_rows) > max_rows + 1:
            break

    if not all_rows:
        return empty

    headers = all_rows[0]
    data_rows = all_rows[1 : max_rows + 1]
    if len(all_rows) - 1 > max_rows:
        truncated = True

    return {
        "headers": headers,
        "rows": data_rows,
        "total_rows_in_preview": len(data_rows),
        "truncated": truncated,
        "format": "ods",
        "sheet": table.getAttribute("name"),
        "sheets": names,
    }


_ODS_TABLE_NS = "urn:oasis:names:tc:opendocument:xmlns:table:1.0"
_ODS_OFFICE_NS = "urn:oasis:names:tc:opendocument:xmlns:office:1.0"
_ODS_TEXT_NS = "urn:oasis:names:tc:opendocument:xmlns:text:1.0"


def _ods_stream_cell(cell: ElementTree.Element) -> str:
    """_ods_cell_text for a cell read straight from content.xml."""
    text = "\n".join("".join(p.itertext()) for p in cell.findall(f"{{{_ODS_TEXT_NS}}}p")).strip()

    def stored(name: str) -> str:
        return cell.get(f"{{{_ODS_OFFICE_NS}}}{name}", "")

    kind = stored("value-type")
    if kind in _ODS_NUMBER_TYPES and not _ODS_ERROR_RE.match(text):
        try:
            return _cell_text(float(stored("value")))
        except ValueError:
            return text
    if kind == "date":
        return stored("date-value").replace("T", " ") or text
    if kind == "boolean" and stored("boolean-value"):
        return str(stored("boolean-value") == "true")
    return text or stored("string-value").strip()


def _parse_ods_head(raw: bytes, max_rows: int, sheet: str) -> dict[str, Any]:
    """First rows of one sheet of an .ods too large to load whole.

    content.xml is read as a stream and reading stops at the last row wanted,
    so memory does not grow with the file. The other sheets are not listed.
    """
    wanted = sheet.strip()
    row_tag = f"{{{_ODS_TABLE_NS}}}table-row"
    table_tag = f"{{{_ODS_TABLE_NS}}}table"
    cells = (f"{{{_ODS_TABLE_NS}}}table-cell", f"{{{_ODS_TABLE_NS}}}covered-table-cell")
    all_rows: list[list[str]] = []
    name = ""
    number = 0
    inside = False
    with zipfile.ZipFile(io.BytesIO(raw)) as zf, zf.open("content.xml") as fh:
        stream = _CappedReader(fh, _MAX_CONTAINER_UNCOMPRESSED_BYTES)
        for event, element in ElementTree.iterparse(stream, events=("start", "end")):
            if element.tag == table_tag:
                if event == "start":
                    number += 1
                    current = element.get(f"{{{_ODS_TABLE_NS}}}name", "")
                    inside = not wanted or wanted in (current, str(number))
                    name = current if inside else name
                elif inside:
                    break
                continue
            if event != "end" or element.tag != row_tag:
                continue
            if inside:
                values: list[str] = []
                blanks = 0
                for cell in element:
                    if cell.tag not in cells:
                        continue
                    repeat = int(cell.get(f"{{{_ODS_TABLE_NS}}}number-columns-repeated", "1"))
                    text = "" if cell.tag == cells[1] else _ods_stream_cell(cell)
                    if not text:
                        blanks += repeat
                        continue
                    if len(values) + blanks + repeat > _ODS_MAX_COLUMNS:
                        raise ValueError(
                            f"La hoja .ods tiene más de {_ODS_MAX_COLUMNS:,} columnas."
                        )
                    values.extend([""] * blanks + [text] * repeat)
                    blanks = 0
                if values:
                    times = int(element.get(f"{{{_ODS_TABLE_NS}}}number-rows-repeated", "1"))
                    all_rows.extend([values] * min(times, max_rows + 2 - len(all_rows)))
                if len(all_rows) > max_rows + 1:
                    break
            element.clear()
    if wanted and not name:
        raise ValueError(f"No hay una hoja '{sheet}' en la parte leída del .ods.")
    return {
        "headers": all_rows[0] if all_rows else [],
        "rows": all_rows[1 : max_rows + 1],
        "total_rows_in_preview": len(all_rows[1 : max_rows + 1]),
        "truncated": True,
        "format": "ods",
        "sheet": name,
        "sheets": [name],
    }


class _CappedReader:
    """A file that refuses to hand out more than `limit` bytes."""

    def __init__(self, fh: Any, limit: int) -> None:
        self._fh = fh
        self._left = limit

    def read(self, size: int = -1) -> bytes:
        data = self._fh.read(size)
        self._left -= len(data)
        if self._left < 0:
            raise ValueError(
                "La hoja pedida está después de los primeros 200 MB del .ods; no se lee."
            )
        return data


async def preview_xlsx(
    url: str, max_rows: int = 20, session: httpx.AsyncClient | None = None
) -> dict[str, Any]:
    """Preview the first sheet of an Excel workbook.

    .xlsx is a ZIP container whose central directory lives at the end of
    the file, so a download truncated at the default cap can't open at all
    (not a degraded-but-useful partial read the way a truncated CSV is) --
    see download_bytes' max_bytes docstring. Worth the larger cap since the
    alternative is a guaranteed failure, not a safety margin.
    """
    raw, truncated = await download_bytes(url, session=session, max_bytes=_MAX_DECOMPRESSED_BYTES)
    if truncated:
        raise ValueError(
            "El archivo .xlsx supera el límite de 20 MB de este preview, así "
            "que se descargó incompleto y no se puede abrir (el índice del "
            "contenedor ZIP interno vive al final del archivo). Usa "
            "el enlace directo del recurso para bajarlo completo."
        )

    return await run_parser_off_loop(_parse_xlsx_bytes, raw, max_rows, truncated)


async def preview_xls(
    url: str, max_rows: int = 20, session: httpx.AsyncClient | None = None
) -> dict[str, Any]:
    """Preview the first sheet of a legacy Excel (.xls) workbook."""
    raw, truncated = await download_bytes(url, session=session, max_bytes=_MAX_DECOMPRESSED_BYTES)
    if truncated:
        raise ValueError(
            "El archivo .xls supera el límite de 20 MB de este preview, así "
            "que se descargó incompleto y no se puede abrir. Usa "
            "el enlace directo del recurso para bajarlo completo."
        )
    return await run_parser_off_loop(_parse_xls_bytes, raw, max_rows, truncated)


async def preview_xlsb(
    url: str, max_rows: int = 20, session: httpx.AsyncClient | None = None
) -> dict[str, Any]:
    """Preview the first sheet of an Excel Binary Workbook (.xlsb)."""
    raw, truncated = await download_bytes(url, session=session, max_bytes=_MAX_DECOMPRESSED_BYTES)
    if truncated:
        # .xlsb is a ZIP container (BIFF12 records instead of XLSX's XML),
        # so it fails the exact same way a truncated .zip does: the central
        # directory lives at the end of the file, a download cut off before
        # the end is missing it, and zipfile can't open it at all -- same
        # reasoning as preview_xlsx/preview_ods, so this uses the same
        # raised _MAX_DECOMPRESSED_BYTES cap (20 MB) rather than the default
        # MAX_DOWNLOAD_BYTES (5 MB). Confirmed live against a real 9.3 MB
        # resource (Registro Civil's "Defunciones Generales", now well
        # inside the 20 MB cap) that a truncated read fails outright with
        # "File is not a zip file", not a partial/degraded one -- skip the
        # doomed parse attempt and say what actually happened, same as
        # preview_zip.
        raise ValueError(
            "El archivo .xlsb supera el límite de 20 MB de este preview, así "
            "que se descargó incompleto y no se puede abrir (el índice del "
            "contenedor ZIP interno vive al final del archivo). Usa "
            "el enlace directo del recurso para bajarlo completo."
        )

    return await run_parser_off_loop(_parse_xlsb_bytes, raw, max_rows, truncated)


async def preview_ods(
    url: str, max_rows: int = 20, session: httpx.AsyncClient | None = None
) -> dict[str, Any]:
    """Preview the first sheet of an OpenDocument Spreadsheet (.ods).

    .ods is a ZIP container like .xlsx/.xlsb (see download_bytes' max_bytes
    docstring) -- same higher cap, same reasoning: a truncated download
    can't open at all, so there's no safety benefit to stopping early at
    the default cap, only a guaranteed failure.
    """

    raw, truncated = await download_bytes(url, session=session, max_bytes=_MAX_DECOMPRESSED_BYTES)
    if truncated:
        raise ValueError(
            "El archivo .ods supera el límite de 20 MB de este preview, así "
            "que se descargó incompleto y no se puede abrir (el índice del "
            "contenedor ZIP interno vive al final del archivo). Usa "
            "el enlace directo del recurso para bajarlo completo."
        )

    return await run_parser_off_loop(_parse_ods_bytes, raw, max_rows, truncated)


def _gunzip_capped(raw: bytes, cap: int = _MAX_DECOMPRESSED_BYTES) -> tuple[bytes, bool]:
    """Decompress gzip bytes, stopping once `cap` output bytes are produced."""
    return _inflate_capped(raw, 16 + zlib.MAX_WBITS, cap)


def _inflate_capped(raw: bytes, wbits: int, cap: int) -> tuple[bytes, bool]:
    """Decompress zlib-family bytes, stopping once `cap` output bytes are produced.

    `wbits` picks the container: 16 + MAX_WBITS for gzip (.tar.gz), -MAX_WBITS
    for the raw deflate stream inside a .zip member. Returns (output,
    truncated).

    Bounds memory use against a decompression bomb: a small, highly
    compressible input (already capped at MAX_DOWNLOAD_BYTES on the wire)
    could otherwise expand to gigabytes once decompressed. Passing
    max_length to decompress() is essential here -- a single 64 KB
    compressed chunk can still expand far past `cap` in one call, so the
    cap must be enforced *within* a chunk, not just checked between chunks.
    """
    decompressor = zlib.decompressobj(wbits)
    out = bytearray()
    chunk_size = 64 * 1024
    pos = 0
    pending = b""
    while True:
        if not pending:
            if pos >= len(raw):
                break
            pending = raw[pos : pos + chunk_size]
            pos += chunk_size
        budget = cap - len(out)
        if budget <= 0:
            return bytes(out[:cap]), True
        piece = decompressor.decompress(pending, budget)
        out += piece
        new_pending = decompressor.unconsumed_tail
        if not piece and new_pending == pending:
            # No forward progress possible (truncated/malformed stream) --
            # stop instead of looping forever on the same unconsumed bytes.
            break
        pending = new_pending
    budget = cap - len(out)
    if budget > 0:
        out += decompressor.flush(budget)
    return bytes(out[:cap]), len(out) > cap


def _other_files(names: list[str], chosen: str) -> list[str]:
    """The archive's other data files, so a preview of one does not pass for all."""
    extensions = (".csv", ".tsv", ".txt", ".xlsx", ".xls", ".xlsb", ".ods", ".zip")
    return [
        n
        for n in names
        if n != chosen
        and n.lower().endswith(extensions)
        and not n.startswith("__MACOSX/")
        and not n.rsplit("/", 1)[-1].startswith("._")
    ]


def _pick_member(names: list[str]) -> str | None:
    """Pick the best-priority member name: .csv > .tsv > .txt, or None if no
    member looks tabular.

    Prevents a bundled readme.txt from winning over the actual data file
    just because it comes first in the archive. Deliberately does NOT fall
    back to "just take the first file" -- confirmed against a real GIS
    raster .zip on the live portal (.lyr/.tif/.tif.aux.xml, no CSV at all)
    that a naive first-file fallback force-feeds a binary file into the CSV
    parser, which fails with a confusing raw csv.Error instead of a message
    that explains there's simply no tabular content in the archive.
    """
    # __MACOSX/._data.csv resource forks end in .csv but are binary.
    names = [
        n
        for n in names
        if not n.startswith("__MACOSX/") and not n.rsplit("/", 1)[-1].startswith("._")
    ]
    for ext in (".csv", ".tsv", ".txt"):
        match = next((n for n in names if n.lower().endswith(ext)), None)
        if match is not None:
            return match
    return None


async def preview_targz(
    url: str, max_rows: int = 20, session: httpx.AsyncClient | None = None
) -> dict[str, Any]:
    """Preview the first CSV/TSV-like member inside a .tar.gz archive."""
    raw, truncated = await download_bytes(url, session=session)
    decompressed, capped = _gunzip_capped(raw)
    truncated = truncated or capped

    try:
        with tarfile.open(fileobj=io.BytesIO(decompressed), mode="r:") as tar:
            members = {m.name: m for m in tar.getmembers() if m.isfile()}
            if not members:
                return {
                    "headers": [],
                    "rows": [],
                    "total_rows_in_preview": 0,
                    "truncated": truncated,
                    "format": "tar_gz",
                }
            member_name = _pick_member(list(members))
            if member_name is None:
                sample = ", ".join(list(members)[:10])
                raise ValueError(
                    "Este .tar.gz no contiene ningún archivo .csv/.tsv/.txt "
                    f"identificable (archivos internos: {sample}). Puede que "
                    "no sea un dataset tabular. Descarga el enlace directo del "
                    "recurso (un .tar.gz no se puede leer por partes)."
                )
            extracted = tar.extractfile(members[member_name])
            inner_raw = extracted.read(MAX_DOWNLOAD_BYTES + 1) if extracted else b""
    except (tarfile.TarError, zlib.error) as e:
        if truncated:
            # Confirmed against a real 17MB .zip on the live portal (same
            # failure mode applies here): a real archive larger than the 5MB
            # download cap gets cut off mid-stream, which reads as corrupt to
            # tarfile. We already know why, so say that instead of guessing.
            raise ValueError(
                "El archivo .tar.gz descomprimido supera el límite de 5 MB de "
                "este preview y se cortó a la mitad. Descarga el enlace "
                "directo del recurso (un .tar.gz no se puede leer por partes)."
            ) from e
        raise ValueError("El archivo .tar.gz no se pudo leer: está corrupto") from e

    truncated = truncated or len(inner_raw) > MAX_DOWNLOAD_BYTES
    inner_raw = inner_raw[:MAX_DOWNLOAD_BYTES]

    result = _parse_csv_bytes(inner_raw, max_rows, truncated=truncated)
    result["format"] = "tar_gz"
    result["member_name"] = member_name
    result["other_members"] = _other_files(list(members), member_name)
    return result


async def preview_zip(
    url: str, max_rows: int = 20, session: httpx.AsyncClient | None = None
) -> dict[str, Any]:
    """Preview the first CSV/TSV-like member inside a .zip archive.

    Unlike .tar.gz, a .zip's central directory lists members without
    decompressing anything, so there is no need for a capped-decompression
    pass up front — bounding the single chosen member's `.read()` call is
    enough to keep a decompression bomb from blowing up memory.
    """
    raw, truncated = await download_bytes(url, session=session)
    if truncated:
        # A .zip's central directory lives at the end of the file, so a
        # download cut off at MAX_DOWNLOAD_BYTES is missing it entirely --
        # zipfile can't open it at all, not even partially. Confirmed
        # against a real 17MB resource on the live portal: parsing wasn't
        # just degraded, it failed outright with "File is not a zip file".
        # Skip the doomed parse attempt and say what actually happened.
        raise ValueError(
            "El archivo .zip supera el límite de 5 MB de este preview, así "
            "que se descargó incompleto y no se puede abrir (el índice del "
            ".zip vive al final del archivo). Para leer un archivo de su interior "
            "sin bajarlo entero, pasa la URL del recurso a list_zip_contents y "
            "luego a read_zip_member (sirve cuando el servidor admite HTTP Range y, "
            "si no, hasta "
            f"{_no_range_zip_limit() // (1024 * 1024)} MB); o descarga el enlace "
            "directo."
        )

    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as zf:
            names = [n for n in zf.namelist() if not n.endswith("/")]
            if not names:
                return {
                    "headers": [],
                    "rows": [],
                    "total_rows_in_preview": 0,
                    "truncated": truncated,
                    "format": "zip",
                }
            member_name = _pick_member(names)
            if member_name is None:
                sample = ", ".join(names[:10])
                raise ValueError(
                    "Este .zip no contiene ningún archivo .csv/.tsv/.txt "
                    f"identificable (archivos internos: {sample}). Puede que "
                    "no sea un dataset tabular (ej. un paquete GIS/raster). "
                    "Descarga el enlace directo del recurso, o lee un archivo "
                    "concreto con list_zip_contents y read_zip_member."
                )
            with zf.open(member_name) as f:
                inner_raw = f.read(MAX_DOWNLOAD_BYTES + 1)
    except zipfile.BadZipFile as e:
        raise ValueError("El archivo .zip no se pudo leer: está corrupto") from e

    truncated = truncated or len(inner_raw) > MAX_DOWNLOAD_BYTES
    inner_raw = inner_raw[:MAX_DOWNLOAD_BYTES]

    result = _parse_csv_bytes(inner_raw, max_rows, truncated=truncated)
    result["format"] = "zip"
    result["member_name"] = member_name
    result["other_members"] = _other_files(names, member_name)
    return result
