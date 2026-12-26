"""get_download_script: a ready R or Python script for a file too big for the MCP.

download_resource stops at 5 MB and read_zip_member returns rows into the
conversation, so a 30-100 MB file (Supercías' balances_* ZIPs, INEC microdata)
can't come through the MCP at all. This tool fetches only metadata (the size,
and the member list of a ZIP via HTTP Range) and hands back a script the
person runs on their own machine, which downloads the file, unzips the data
file and reads it into a data frame.
"""

import json
import keyword
import re
import unicodedata
from typing import Annotated, Literal
from urllib.parse import unquote, urlparse

import httpx
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import CallToolResult

from helpers.download import probe_headers
from helpers.format_out import render_structured
from helpers.logging import log_tool
from helpers.remote_zip import list_zip_contents
from helpers.result_types import ResultadoArchivos
from helpers.safe_download import UnsafeUrlError
from helpers.sources import ckan_client
from helpers.tabular import _pick_member
from helpers.tool_meta import READ_ONLY
from tools.list_zip_contents import _human_size

_TEXT_EXTS = (".csv", ".tsv", ".txt")
_SHEET_EXTS = (".xlsx", ".xls")
_KNOWN_EXTS = (".zip", *_TEXT_EXTS, *_SHEET_EXTS)
# Extensions the URL settles: a portal that declares a .tar.gz as ZIP or CSV, or
# serves it as application/gzip, must not get a script that calls unzip().
_OTHER_ARCHIVE_EXTS = (".gz", ".tgz", ".bz2", ".xz", ".rar", ".7z")
_CONTENT_TYPE_EXTS = {
    "application/zip": ".zip",
    "application/x-zip": ".zip",
    "application/x-zip-compressed": ".zip",
    "text/csv": ".csv",
    "text/x-csv": ".csv",
    "application/csv": ".csv",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": ".xlsx",
    "application/vnd.ms-excel": ".xls",
}
_MAX_LISTED_MEMBERS = 50
_R_RESERVED = {"if", "else", "repeat", "while", "function", "for", "in", "next", "break"}


def _ext_of(name: str) -> str:
    base = name.rsplit("/", 1)[-1]
    return "." + base.rsplit(".", 1)[-1].lower() if "." in base else ""


def _strip_ext(name: str) -> str:
    base = name.rsplit("/", 1)[-1]
    return base.rsplit(".", 1)[0] if "." in base else base


def _object_name(member: str) -> str:
    """A snake_case R/Python name for the data frame, from the file name."""
    name = re.sub(r"[^0-9a-z]+", "_", _strip_ext(member).lower()).strip("_")
    if not name:
        return "datos"
    reserved = name[0].isdigit() or name in _R_RESERVED or keyword.iskeyword(name)
    return f"datos_{name}" if reserved else name


def _lit(value: str) -> str:
    """A double-quoted string literal valid in both R and Python."""
    return json.dumps(value, ensure_ascii=False)


def _comment_text(value: str) -> str:
    """Text safe inside a `#` comment: no character that could end the line."""
    return "".join(" " if unicodedata.category(c) in ("Cc", "Zl", "Zp") else c for c in value)


def _safe_file_name(name: str) -> str:
    """A local file name: letters, digits, '.', '-' and '_' only, no '..'.

    The name comes from a portal's URL and ends up both in the script's
    comments and in the path it writes to, so a decoded newline or slash
    (%0A, %2F) must not survive.
    """
    name = re.sub(r"[^\w.-]+", "_", name)
    name = re.sub(r"\.{2,}", ".", name).lstrip("._")
    return name or "descarga"


def _is_safe_member(name: str) -> bool:
    """A .zip member that extracts inside extract_dir (no '..', no absolute path)."""
    parts = name.replace("\\", "/").split("/")
    return not name.startswith(("/", "\\")) and ":" not in name and ".." not in parts


def _header(comment: str, file_name: str, url: str, size_bytes: int | None) -> list[str]:
    size = _human_size(size_bytes) if size_bytes else "desconocido"
    rule = f"{comment} " + "=" * 60
    return [
        rule,
        f"{comment} Descarga de {_comment_text(file_name)}",
        f"{comment} Fuente: {_comment_text(url)}",
        f"{comment} Tamaño: {size}. Script generado por EcuDataMCP (get_download_script).",
        rule,
        "",
    ]


# Both scripts read every column as text and convert it only when its notation
# is clear. readr's own guess drops the comma of a decimal ("12,5" -> 125) and
# both readr and polars take the thousands of "1.250" for 1.25, without warning.
_R_NUMBER_NOTATION = """\
# Los portales mezclan 1234.5, 1.234,5 y 1,234.5. Se lee todo como texto y cada
# columna se convierte solo si su notación es clara; readr leería "12,5" como 125.
# Una columna con ceros a la izquierda ("0101") es un código y queda como texto.

number_notation <- function(values) {
  values <- trimws(values[!is.na(values)])
  if (any(grepl("^-?0[0-9]+$", values))) return("codigo")
  if (!any(grepl("[.,]", values)) || !all(grepl("^-?[0-9.,]+$", values))) return("otra")
  coma_decimal <- all(grepl("^-?([0-9]+|[1-9][0-9]{0,2}([.][0-9]{3})+)(,[0-9]+)?$", values))
  punto_decimal <- all(grepl("^-?([0-9]+|[1-9][0-9]{0,2}(,[0-9]{3})+)([.][0-9]+)?$", values))
  if (coma_decimal && punto_decimal) return("ambigua")
  if (coma_decimal) return("coma_decimal")
  if (punto_decimal) return("punto_decimal")
  "ambigua"
}
notation <- vapply(text_data, number_notation, character(1))

# text_data ya está en UTF-8: type_convert() no lleva file_locale, que lo
# recodificaría y dañaría las tildes.

other <- notation == "otra"
if (any(other)) text_data[other] <- type_convert(text_data[other])
text_data[notation == "coma_decimal"] <- lapply(
  text_data[notation == "coma_decimal"],
  function(x) as.numeric(sub(",", ".", gsub(".", "", x, fixed = TRUE), fixed = TRUE))
)
text_data[notation == "punto_decimal"] <- lapply(
  text_data[notation == "punto_decimal"],
  function(x) as.numeric(gsub(",", "", x, fixed = TRUE))
)
if (any(notation == "ambigua")) {
  warning(
    "Columnas dejadas como texto: no se sabe si su coma o punto es decimal o de miles: ",
    paste(names(text_data)[notation == "ambigua"], collapse = ", ")
  )
}
"""

_PYTHON_NUMBER_NOTATION = r"""
# Los portales mezclan 1234.5, 1.234,5 y 1,234.5. Cada columna se convierte solo
# si su notación es clara; polars leería los miles de "1.250" como 1.25. Una columna
# con ceros a la izquierda ("0101", un RUC) es un código y queda como texto.


def number_notation(values):
    values = values.drop_nulls().str.strip_chars()
    if values.str.contains(r"^-?0[0-9]+$").any():
        return "codigo"
    if not values.str.contains(r"[.,]").any() or not values.str.contains(r"^-?[0-9.,]+$").all():
        return "otra"
    coma_decimal = values.str.contains(
        r"^-?([0-9]+|[1-9][0-9]{0,2}(\.[0-9]{3})+)(,[0-9]+)?$"
    ).all()
    punto_decimal = values.str.contains(
        r"^-?([0-9]+|[1-9][0-9]{0,2}(,[0-9]{3})+)(\.[0-9]+)?$"
    ).all()
    if coma_decimal != punto_decimal:
        return "coma_decimal" if coma_decimal else "punto_decimal"
    return "ambigua"


notation = {name: number_notation(text_data[name]) for name in text_data.columns}
text_data = pl.read_csv(
    text.encode("utf-8"),
    separator=separator,
    infer_schema_length=None,
    schema_overrides={name: pl.String for name, kind in notation.items() if kind != "otra"},
)
for name, kind in notation.items():
    number = pl.col(name).cast(pl.String).str.strip_chars()
    if kind == "coma_decimal":
        number = number.str.replace_all(".", "", literal=True).str.replace(",", ".", literal=True)
    elif kind == "punto_decimal":
        number = number.str.replace_all(",", "", literal=True)
    else:
        continue
    text_data = text_data.with_columns(number.cast(pl.Float64).alias(name))
ambiguous = [name for name, kind in notation.items() if kind == "ambigua"]
if ambiguous:
    print(
        "Columnas dejadas como texto: no se sabe si su coma o punto es decimal o de miles:",
        ", ".join(ambiguous),
    )
"""


# unzip() compares names byte by byte, so it misses the cp850 names that
# Spanish-language Windows writes (see remote_zip._decode_zip_name).
_R_EXTRACT_ACCENTED_MEMBER = """\
# Windows en español guarda las tildes de los nombres en la página de códigos 850 y
# unzip() no los encuentra: se ubica el archivo en la lista y se copia por bloques.

entries <- unzip(file_path, list = TRUE)$Name
entry <- entries[entries %in% member | iconv(entries, "CP850", "UTF-8") %in% member][1]
dir.create(dirname(member_path), recursive = TRUE, showWarnings = FALSE)
entry_connection <- unz(file_path, entry, open = "rb")
output_connection <- file(member_path, "wb")
while (length(block <- readBin(entry_connection, "raw", 1e7)) > 0) {
  writeBin(block, output_connection)
}
close(entry_connection)
close(output_connection)
"""


def build_r_script(
    url: str, file_name: str, ext: str, member: str | None, size_bytes: int | None
) -> str:
    """R script: download.file(), unzip() the member, read it with readr/readxl."""
    is_zip = ext == ".zip"
    data_file = member if is_zip else file_name
    data_ext = _ext_of(data_file) if data_file else ""
    reads_text = data_ext in _TEXT_EXTS
    reads_sheet = data_ext in _SHEET_EXTS

    lines = _header("#", file_name, url, size_bytes)
    if reads_text:
        lines += ["library(readr)", "library(stringr)", ""]
    elif reads_sheet:
        lines += ["library(readxl)", ""]

    lines += [f"file_url <- {_lit(url)}", f"file_path <- {_lit('data/raw/' + file_name)}"]
    if is_zip:
        lines.append(f"extract_dir <- {_lit('data/raw/' + _strip_ext(file_name))}")
        if member:
            lines.append(f"member <- {_lit(member)}")
    lines += [
        "",
        "# R corta las descargas a los 60 segundos; un archivo grande necesita más.",
        "",
        "options(timeout = 3600)",
        'dir.create("data/raw", recursive = TRUE, showWarnings = FALSE)',
        'download.file(file_url, file_path, mode = "wb")',
    ]

    if is_zip:
        lines.append("")
        if member:
            lines.append("member_path <- file.path(extract_dir, member)")
            if member.isascii():
                lines.append("unzip(file_path, files = member, exdir = extract_dir)")
            else:
                lines += _R_EXTRACT_ACCENTED_MEMBER.splitlines()
            lines += [
                "",
                "# unzip() solo advierte si falla: el .zip se borra cuando el archivo ya existe.",
                "",
                "if (isTRUE(file.size(member_path) > 0)) file.remove(file_path)",
            ]
        else:
            lines += [
                "# El .zip no trae un CSV ni una hoja de cálculo; se extrae completo.",
                "",
                "extracted <- unzip(file_path, exdir = extract_dir)",
                "if (length(extracted) > 0) file.remove(file_path)",
            ]
    data_path = "member_path" if is_zip else "file_path"
    obj = _object_name(data_file or file_name)

    if reads_text:
        lines += [
            "",
            "# Los portales publican en UTF-8 o Windows-1252. Se revisan todas las líneas:",
            "# guess_encoding() mira solo las primeras 10.000 y daría ASCII si la primera",
            "# tilde viene después, así que se usa solo para reconocer UTF-16.",
            "# El separador sale del encabezado: el que adivina read_delim() falla con",
            "# archivos en Latin-1.",
            "",
            f'data_connection <- file({data_path}, "rb")',
            "is_utf8 <- all(validUTF8(readLines(data_connection, warn = FALSE)))",
            "close(data_connection)",
            f'guessed <- c(guess_encoding({data_path})$encoding, "")[1]',
            'file_encoding <- if (is_utf8) "UTF-8" else "windows-1252"',
            'if (str_detect(guessed, "^UTF-(16|32)")) file_encoding <- guessed',
            "file_locale <- locale(encoding = file_encoding)",
            f"header_line <- read_lines({data_path}, n_max = 1, locale = file_locale)",
            'delimiters <- c(",", ";", "\\t", "|")',
            "file_delim <- delimiters[which.max(str_count(header_line, fixed(delimiters)))]",
            "",
            "text_data <- read_delim(",
            f"  {data_path},",
            "  delim = file_delim,",
            "  locale = file_locale,",
            "  col_types = cols(.default = col_character())",
            ")",
            "",
            *_R_NUMBER_NOTATION.splitlines(),
            "",
            f"{obj} <- text_data",
        ]
    elif reads_sheet:
        lines += ["", f"{obj} <- read_excel({data_path})"]
    return "\n".join(lines) + "\n"


def build_python_script(
    url: str, file_name: str, ext: str, member: str | None, size_bytes: int | None
) -> str:
    """Python script: stream to disk, extract the member, read it with polars."""
    is_zip = ext == ".zip"
    data_file = member if is_zip else file_name
    data_ext = _ext_of(data_file) if data_file else ""
    reads_text = data_ext in _TEXT_EXTS
    reads_sheet = data_ext in _SHEET_EXTS

    imports = ["shutil", "urllib.request"]
    if is_zip:
        imports.append("zipfile")
    lines = _header("#", file_name, url, size_bytes)
    lines += [f"import {name}" for name in sorted(imports)]
    lines += ["from pathlib import Path", ""]
    if reads_text or reads_sheet:
        lines += ["import polars as pl", ""]

    lines += [
        f"file_url = {_lit(url)}",
        'raw_dir = Path("data/raw")',
        f"file_path = raw_dir / {_lit(file_name)}",
    ]
    if is_zip:
        lines.append(f"extract_dir = raw_dir / {_lit(_strip_ext(file_name))}")
        if member:
            lines.append(f"member = {_lit(member)}")
    lines += [
        "",
        "# Copia a disco por bloques: el archivo no pasa entero por la memoria.",
        "",
        "raw_dir.mkdir(parents=True, exist_ok=True)",
        'request = urllib.request.Request(file_url, headers={"User-Agent": "Mozilla/5.0"})',
        "with urllib.request.urlopen(request, timeout=3600) as response:",
        '    with file_path.open("wb") as out:',
        "        shutil.copyfileobj(response, out)",
    ]

    if is_zip:
        lines.append("")
        if member:
            encoding = ""
            if not member.isascii():
                encoding = ', metadata_encoding="cp850"'
                lines += [
                    "# Windows en español guarda las tildes de los nombres en la página de",
                    "# códigos 850. metadata_encoding necesita Python 3.11 o posterior.",
                    "",
                ]
            lines += [
                f"with zipfile.ZipFile(file_path{encoding}) as archive:",
                "    member_path = Path(archive.extract(member, extract_dir))",
                "file_path.unlink()",
            ]
        else:
            lines += [
                "# El .zip no trae un CSV ni una hoja de cálculo; se extrae completo.",
                "",
                "with zipfile.ZipFile(file_path) as archive:",
                "    archive.extractall(extract_dir)",
                "file_path.unlink()",
            ]
    data_path = "member_path" if is_zip else "file_path"
    obj = _object_name(data_file or file_name)

    if reads_text:
        lines += [
            "",
            "# Los portales publican en UTF-8 o Windows-1252. El archivo se lee entero",
            "# en memoria para pasarlo a UTF-8; los cinco bytes que Windows-1252 no",
            "# define salen como U+FFFD. El separador es el más frecuente en el encabezado.",
            "",
            f"raw_bytes = {data_path}.read_bytes()",
            "try:",
            '    text = raw_bytes.decode("utf-8-sig")',
            "except UnicodeDecodeError:",
            '    text = raw_bytes.decode("cp1252", errors="replace")',
            "del raw_bytes",
            'header_line = text.split("\\n", 1)[0]',
            'separator = max([",", ";", "\\t", "|"], key=header_line.count)',
            "",
            "text_data = pl.read_csv(",
            '    text.encode("utf-8"),',
            "    separator=separator,",
            "    infer_schema=False,",
            ")",
            *_PYTHON_NUMBER_NOTATION.splitlines(),
            "",
            f"{obj} = text_data",
        ]
    elif reads_sheet:
        lines += [
            "",
            "# pl.read_excel() necesita el paquete fastexcel.",
            "",
            f"{obj} = pl.read_excel({data_path})",
        ]
    return "\n".join(lines) + "\n"


def _file_name_from_url(url: str) -> str:
    return _safe_file_name(unquote(urlparse(url).path.rsplit("/", 1)[-1]))


def register_get_download_script_tool(mcp: MCPServer) -> None:
    @mcp.tool(
        title="Script para descargar un archivo grande",
        description=(
            "For a file too big for the MCP (over download_resource's 5 MB, or a "
            "whole CSV inside a ZIP): its size, its ZIP members and a ready R or "
            "Python script that downloads it, unzips the data file and reads it. "
            "Give url or a CKAN resource_id."
        ),
        annotations=READ_ONLY,
    )
    @log_tool
    async def get_download_script(
        url: str = "",
        resource_id: str = "",
        source: ckan_client.CkanSource = "nacional",
        member: str = "",
        language: Literal["r", "python"] = "r",
        format: Literal["text", "json"] = "text",
    ) -> Annotated[CallToolResult, ResultadoArchivos]:
        """
        Build a script that downloads a large file on the person's own machine.

        The MCP can't carry a file of tens of MB into the conversation:
        download_resource stops at 5 MB, read_zip_member shows only the
        first 5 MB of a CSV, and aggregate_csv returns totals, not rows. This
        tool reads only metadata -- the size from the response headers and,
        for a .zip, the member list via HTTP Range (list_zip_contents) -- and
        returns a script to run locally. The script downloads the file to
        data/raw/, extracts the data member and deletes the .zip, then reads
        it: R with readr or readxl; Python with polars (encoding UTF-8 or
        Windows-1252 after checking the whole file, separator sniffed). Both
        keep a column of codes with leading zeros as text, convert "7.760,2" and "7,760.2" when a column's notation is clear and
        leave an ambiguous one ("1.250") as text, with a warning. A
        file that is not a CSV/TSV/TXT or XLSX/XLS is only downloaded.

        The member is chosen as in preview_resource_data (.csv > .tsv >
        .txt, then a spreadsheet); pass `member` to pick another one by its
        name in list_zip_contents. Offer the script to the person; don't run
        it yourself unless they ask.

        Args:
            url: Direct URL of the file (from search_archivos,
                get_inec_publicacion_archivos, list_dataset_resources...).
            resource_id: A CKAN resource UUID, instead of url.
            source: CKAN portal for resource_id: nacional (default), cuenca,
                latacunga or iadb.
            member: File inside the .zip to read; "" picks the data file.
            language: r (default) | python
            format: text | json
        """
        url = url.strip()
        resource_id = resource_id.strip()
        if bool(url) == bool(resource_id):
            raise ToolError("Pasa url o resource_id (uno de los dos).")

        declared_format = ""
        if resource_id:
            try:
                res = await ckan_client.get_resource(resource_id, source=source)
            except httpx.HTTPStatusError as e:
                if e.response.status_code == 404:
                    raise ToolError(f"Recurso con ID '{resource_id}' no encontrado.") from e
                raise ToolError(f"Error HTTP {e.response.status_code} al leer el recurso.") from e
            except Exception as e:
                # Not only httpx errors: the client reports a 403 or an
                # unreachable portal as RuntimeError and a CKAN error as ValueError.
                raise ToolError(f"Error al obtener metadata del recurso: {e}") from e
            url = (res.get("url") or "").strip()
            if not url:
                raise ToolError("Este recurso no tiene URL de descarga.")
            declared_format = (res.get("format") or "").lower().strip(". ")

        if urlparse(url).scheme not in ("http", "https"):
            raise ToolError(f"URL no válida: {url}")

        # URL extension first, then CKAN's declared format, then Content-Type.
        file_name = _file_name_from_url(url)
        ext = _ext_of(file_name)
        headers: httpx.Headers | None = None
        settled = ext in _KNOWN_EXTS or ext in _OTHER_ARCHIVE_EXTS
        if not settled and f".{declared_format}" in _KNOWN_EXTS:
            ext = f".{declared_format}"
            settled = True
        if not settled:
            headers = await probe_headers(url)
            content_type = (headers or {}).get("content-type", "").lower()
            ext = _CONTENT_TYPE_EXTS.get(content_type.split(";", 1)[0].strip(), ext)

        # The script decides how to read the file from its name's extension.
        if ext in _KNOWN_EXTS and not file_name.lower().endswith(ext):
            file_name += ext

        chosen: str | None = member.strip() or None
        if chosen and ext != ".zip":
            raise ToolError("`member` solo aplica a un archivo .zip.")
        if chosen and not _is_safe_member(chosen):
            raise ToolError(f"'{chosen}' se extraería fuera de la carpeta de destino.")

        size_bytes: int | None = None
        members: list[dict] | None = None
        listing_error = ""
        if ext == ".zip":
            try:
                listing = await list_zip_contents(url)
            except (ValueError, httpx.HTTPError, UnsafeUrlError) as e:
                listing_error = str(e) or type(e).__name__
            else:
                size_bytes = listing["total_size_bytes"]
                members = [m for m in listing["members"] if not m["is_dir"]]
        if size_bytes is None:
            headers = headers or await probe_headers(url)
            length = (headers or {}).get("content-length", "")
            size_bytes = int(length) if length.isdigit() else None

        if ext == ".zip" and members is not None:
            names = [m["name"] for m in members]
            if chosen and chosen not in names:
                raise ToolError(
                    f"'{chosen}' no está en el .zip. Miembros: "
                    + ", ".join(names[:_MAX_LISTED_MEMBERS])
                )
            if not chosen:
                safe_names = [n for n in names if _is_safe_member(n)]
                chosen = _pick_member(safe_names) or next(
                    (n for n in safe_names if _ext_of(n) in _SHEET_EXTS), None
                )

        build = build_r_script if language == "r" else build_python_script
        script = build(url, file_name, ext, chosen if ext == ".zip" else None, size_bytes)

        payload = {
            "url": url,
            "file_name": file_name,
            "size_bytes": size_bytes,
            "is_zip": ext == ".zip",
            "member": chosen if ext == ".zip" else None,
            "members": [
                {"name": m["name"], "uncompressed_size": m["uncompressed_size"]}
                for m in (members or [])[:_MAX_LISTED_MEMBERS]
            ],
            "total_members": len(members) if members is not None else None,
            "language": language,
            "script": script,
        }
        if listing_error:
            payload["listing_error"] = listing_error

        def to_text(data: dict) -> str:
            size = _human_size(data["size_bytes"]) if data["size_bytes"] else "desconocido"
            parts = [f"Archivo: {data['file_name']} ({size})", f"URL: {data['url']}"]
            if data["is_zip"]:
                if data.get("listing_error"):
                    parts.append(f"No se pudo listar el .zip: {data['listing_error']}")
                elif data["total_members"]:
                    parts.append(f"Miembros del .zip: {data['total_members']}")
                    for m in data["members"][:10]:
                        mark = "  <- se lee" if m["name"] == data["member"] else ""
                        size_m = _human_size(m["uncompressed_size"])
                        parts.append(f"- {m['name']} ({size_m}){mark}")
                    if data["total_members"] > 10:
                        parts.append(f"- ... y {data['total_members'] - 10} más (format='json')")
            lang = "r" if data["language"] == "r" else "python"
            parts += [
                "",
                "Script para correr en tu computadora (baja el archivo a data/raw/):",
                f"```{lang}",
                data["script"].rstrip("\n"),
                "```",
            ]
            return "\n".join(parts)

        return render_structured(payload, format, text_builder=to_text)
