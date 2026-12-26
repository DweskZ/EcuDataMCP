"""Single kind -> preview_* dispatch shared by the resource-reading tools.

preview_resource_data, investigate_dataset and detect_series_pattern each
kept their own copy of this table and the copies drifted (detect_series_pattern
never gained ODS). Add new previewable kinds here only.
"""

import httpx

from helpers.csv_reader import (
    preview_csv,
    preview_json,
    preview_ods,
    preview_targz,
    preview_xls,
    preview_xlsb,
    preview_xlsx,
    preview_zip,
)

PREVIEW_DISPATCH = {
    "TARGZ": preview_targz,
    "ZIP": preview_zip,
    "XLS": preview_xls,
    "XLSB": preview_xlsb,
    "XLSX": preview_xlsx,
    "ODS": preview_ods,
    "JSON": preview_json,
    "CSV": preview_csv,
}

PREVIEWABLE_KINDS = frozenset(PREVIEW_DISPATCH)

_MAX_LISTED = 30  # sheets or files named in the text; the JSON lists them all


def preview_scope(preview: dict) -> dict:
    """The fields of a preview that say which part of the file it shows."""
    return {
        "sheet": preview.get("sheet"),
        "sheets": preview.get("sheets") or [],
        "member_name": preview.get("member_name"),
        "other_members": preview.get("other_members") or [],
        "total_records": preview.get("total_records"),
        "records_key": preview.get("records_key"),
        "other_keys": preview.get("other_keys"),
        "cut_columns": preview.get("cut_columns"),
        "dropped_columns": preview.get("dropped_columns"),
        "converted_decimal_columns": preview.get("converted_decimal_columns"),
    }


def preview_scope_lines(scope: dict, kind: str) -> list[str]:
    """Text lines for `preview_scope`; `kind` is the preview's own format."""
    parts = []
    if scope["sheet"]:
        parts.append(f"Hoja: {scope['sheet']}")
    if len(scope["sheets"]) > 1:
        parts.append(
            f"⚠ El libro tiene {len(scope['sheets'])} hojas y esta es solo una: "
            f"{'; '.join(scope['sheets'][:_MAX_LISTED])}. Lee otra con read_zip_member "
            "(url del recurso, member='', sheet=nombre)."
        )
    if scope["member_name"]:
        parts.append(f"Archivo interno: {scope['member_name']}")
    if scope["other_members"]:
        others = scope["other_members"]
        parts.append(
            f"⚠ El archivo comprimido trae {len(others)} archivo(s) de datos más, que no "
            f"se muestran: {'; '.join(others[:_MAX_LISTED])}."
            + (
                " Léelos con read_zip_member (url del recurso, member=nombre)."
                if kind == "zip"
                else ""
            )
        )
    if scope["records_key"]:
        others = "; ".join(f"{k}={v}" for k, v in (scope["other_keys"] or {}).items())
        parts.append(
            f"Lista mostrada: '{scope['records_key']}'"
            + (f" (otras claves del JSON: {others})" if others else "")
        )
    if scope["total_records"] is not None:
        parts.append(f"Registros totales (en archivo): {scope['total_records']}")
    if scope["dropped_columns"]:
        parts.append(
            "⚠ Columnas de geometría omitidas (WKT): " + ", ".join(scope["dropped_columns"])
        )
    if scope["converted_decimal_columns"]:
        parts.append(
            "Columnas convertidas de formato decimal europeo (7.760,2 → 7760.2): "
            + ", ".join(scope["converted_decimal_columns"])
        )
    return parts


async def preview_by_kind(
    kind: str,
    url: str,
    max_rows: int,
    session: httpx.AsyncClient | None = None,
) -> dict:
    """Run the preview function for `kind`; ValueError if there is none or the
    file can't be read as that format.

    The parsers fail with their own types (BadZipFile, XLRDError, zlib.error,
    KeyError...), e.g. on an error page served under an .xlsx name. A caller
    that expects ValueError would let those escape, and the MCP library then
    hides the message from the client.
    """
    func = PREVIEW_DISPATCH.get(kind)
    if func is None:
        raise ValueError(f"formato '{kind}' no soportado")
    try:
        if session is None:
            return await func(url, max_rows=max_rows)
        return await func(url, max_rows=max_rows, session=session)
    except (ValueError, httpx.HTTPError):
        raise
    except Exception as e:
        raise ValueError(
            f"no se pudo leer como {kind}: el archivo está dañado o su contenido no "
            f"es de ese formato ({type(e).__name__}: {e})"
        ) from e
