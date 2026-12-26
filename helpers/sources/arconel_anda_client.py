"""Estadística del Sector Eléctrico Ecuatoriano 2024 (ARCONEL), via INEC's ANDA.

ANDA catalog 1269 (`ECU-ARCONEL-DTEII-ESEE-2024-v1.1`, direct access) holds 14
zips, each with one `.xls`: the distributors' regulatory forms (INF-020
coverage, INF-040 medium-voltage networks, ..., TRA-040 energy balance). Every
file has one sheet with the header in the first row and monthly 2024 rows by
distributor (INF-020 also by province, canton and parish: 21 distributors,
including E.E. Quito, 108 of its parishes, checked 2026-12-10).

Listing the download links goes through ANDA's one-click research-use terms
(`anda_client.list_microdata_files`), the same step `download_anda_microdata`
takes; the files themselves are plain GETs. The file ids change when ANDA
re-uploads, so files are found by the number the file name starts with.

Header cells say "Suma de ..." (pivot-table exports); some carry the unit in
parentheses ("(MWh)" in TRA-060, checked live 2026-12-10), the rest are in the
catalog's "Plan de tabulados" and "Ficha técnica" zips, so none are added here.
`.xls` stops at 65,536 rows and INF-050 (luminarias) has 65,535 data rows: it is
probably cut off, and is reported as such.
"""

from __future__ import annotations

import asyncio
import io
import re
import zipfile
from typing import Any

import xlrd

from helpers.cache import TtlCache
from helpers.download import download_bytes
from helpers.sources import anda_client
from helpers.text_utils import month_number, strip_accents

CATALOGO_ID = "1269"
ANIO = 2024
_CATALOG_URL = "https://anda.inec.gob.ec/anda5/index.php/catalog/1269"
_MAX_UNCOMPRESSED_BYTES = 20 * 1024 * 1024
_XLS_MAX_ROWS = 65536

# key -> (file number in the zip name, form code, what it holds)
ARCHIVOS: dict[str, tuple[int, str, str]] = {
    "cobertura": (1, "INF-020", "Clientes por empresa, provincia, cantón, parroquia, mes y área"),
    "redes_media_tension": (2, "INF-040", "Alimentadores de media tensión por subestación"),
    "luminarias": (3, "INF-050", "Luminarias por tipo, potencia y cantón"),
    "redes_secundarias": (4, "INF-060", "Longitud de redes secundarias por empresa y mes"),
    "acometidas": (5, "INF-070", "Acometidas de bajo voltaje por tipo de instalación"),
    "medidores": (6, "INF-080", "Medidores por fase"),
    "energia_producida": (7, "TRA-180", "Energía producida por central y unidad"),
    "balance_produccion": (8, "TRA-190", "Balance de producción por central"),
    "energia_vendida": (9, "TRA-010", "Transacciones de venta en el mercado mayorista"),
    "facturacion_regulados": (10, "TRA-130", "Facturación a clientes regulados por categoría"),
    "facturacion_no_regulados": (11, "TRA-080", "Peajes y facturación a clientes no regulados"),
    "energia_comprada": (12, "TRA-160", "Transacciones de compra en el mercado mayorista"),
    "perdidas": (13, "TRA-060", "Pérdidas técnicas y no técnicas por distribuidora y mes"),
    "balance_energia": (14, "TRA-040", "Balance de energía mensual por distribuidora"),
}

# Normalized header names the filters look for, first match wins.
_FILTER_COLUMNS = {
    "empresa": ("empresa", "distribuidora"),
    "provincia": ("provincia",),
    "canton": ("canton",),
    "parroquia": ("parroquia",),
    "mes": ("mes",),
}
_YEAR_COLUMNS = ("ano", "anio")

_cache = TtlCache(ttl_seconds=21600.0, max_entries=3)


def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", strip_accents(str(text)).lower()).strip("_")


def parse_xls(content: bytes) -> dict[str, Any]:
    """First sheet of an .xls as {columnas, filas}; empty cells are None."""
    book = xlrd.open_workbook(file_contents=content)
    sheet = book.sheet_by_index(0)
    columnas = [str(c).strip() for c in sheet.row_values(0)]
    anio_idx = [i for i, c in enumerate(columnas) if _norm(c) in _YEAR_COLUMNS]
    filas: list[list[Any]] = []
    for r in range(1, sheet.nrows):
        row = [None if value == "" else value for value in sheet.row_values(r)]
        for i in anio_idx:
            if isinstance(row[i], float):
                row[i] = int(row[i])
        filas.append(row)
    return {"columnas": columnas, "filas": filas, "filas_hoja": sheet.nrows - 1}


async def _file_url(numero: int) -> str:
    files = await anda_client.list_microdata_files(CATALOGO_ID)
    for item in files:
        name = item.get("filename") or ""
        match = re.match(r"\s*(\d+)\s*_", name)
        if match and int(match.group(1)) == numero:
            return item["url"]
    raise ValueError(f"ANDA no lista el archivo {numero} del catálogo {CATALOGO_ID}.")


async def _load(archivo: str) -> dict[str, Any]:
    cached = _cache.get(archivo)
    if cached is not None:
        return cached
    numero = ARCHIVOS[archivo][0]
    url = await _file_url(numero)
    content, truncated = await download_bytes(url)
    if truncated:
        raise ValueError("El archivo de ANDA superó el tope de descarga y no se leyó completo.")

    def read() -> dict[str, Any]:
        with zipfile.ZipFile(io.BytesIO(content)) as archive:
            names = [n for n in archive.namelist() if n.lower().endswith(".xls")]
            if not names:
                raise ValueError("El zip de ANDA no contiene un .xls.")
            if archive.getinfo(names[0]).file_size > _MAX_UNCOMPRESSED_BYTES:
                raise ValueError("El .xls de ANDA supera el tope de descompresión (20 MB).")
            return parse_xls(archive.read(names[0]))

    parsed = await asyncio.to_thread(read)
    parsed["url_descarga"] = url
    _cache.set(archivo, parsed)
    return parsed


def list_archivos() -> dict[str, Any]:
    return {
        "fuente": "ARCONEL, Estadística del Sector Eléctrico Ecuatoriano 2024 (INEC ANDA)",
        "url_fuente": _CATALOG_URL,
        "anio": ANIO,
        "total": len(ARCHIVOS),
        "archivos": [
            {"archivo": key, "formulario": code, "contenido": desc}
            for key, (_, code, desc) in ARCHIVOS.items()
        ],
    }


def _column(columnas: list[str], candidates: tuple[str, ...]) -> int | None:
    names = [_norm(c) for c in columnas]
    for candidate in candidates:
        if candidate in names:
            return names.index(candidate)
    return None


# "enero", "ene", "1", "01", with the year before or after: "2024-01", "enero de 2024".
_MES_RE = re.compile(
    r"(?:(?P<antes>\d{4})[-/ ]+)?(?P<mes>[a-z.]+|\d{1,2})(?:(?:[-/ ]|\bde(?:l)?\b)+(?P<despues>\d{4}))?"
)


def _parse_mes(value: str) -> int:
    """Month number of the `mes` filter; an unknown month or year raises."""
    match = _MES_RE.fullmatch(value)
    if match:
        numero = int(match["mes"]) if match["mes"].isdigit() else month_number(match["mes"])
        anios = {int(a) for a in (match["antes"], match["despues"]) if a}
        if numero and 1 <= numero <= 12 and anios <= {ANIO}:
            return numero
    raise ValueError(
        f"mes '{value}' no reconocido. Usa el nombre en español ('ene' o 'enero'), el número "
        f"(1 a 12) o '{ANIO}-01'; estos archivos solo tienen datos de {ANIO}."
    )


def _matches(cell: Any, needle: str | int) -> bool:
    text = strip_accents(str(cell if cell is not None else "")).lower()
    if isinstance(needle, int):
        return month_number(text[:3]) == needle
    return needle in text


async def query_archivo(
    archivo: str,
    empresa: str = "",
    provincia: str = "",
    canton: str = "",
    parroquia: str = "",
    mes: str = "",
    limit: int = 50,
    offset: int = 0,
) -> dict[str, Any]:
    """Rows of one ARCONEL file, filtered by text on the columns it has.

    Text filters ignore case and accents and match as "contains". The month is
    a Spanish name or abbreviation, a number or "2024-01"; anything else raises
    ValueError.
    A filter on a column the file lacks raises ValueError instead of being
    ignored, so a missing column never reads as "no filter".
    """
    if archivo not in ARCHIVOS:
        raise ValueError(f"Archivo '{archivo}' no existe. Disponibles: {', '.join(ARCHIVOS)}.")
    data = await _load(archivo)
    columnas = data["columnas"]
    filters = {
        "empresa": empresa,
        "provincia": provincia,
        "canton": canton,
        "parroquia": parroquia,
        "mes": mes,
    }
    active: list[tuple[int, str | int]] = []
    for name, value in filters.items():
        needle = strip_accents(value).lower().strip()
        if not needle:
            continue
        idx = _column(columnas, _FILTER_COLUMNS[name])
        if idx is None:
            raise ValueError(
                f"El archivo '{archivo}' no tiene columna de {name}. "
                f"Columnas: {', '.join(columnas)}."
            )
        active.append((idx, _parse_mes(needle) if name == "mes" else needle))
    filas = [row for row in data["filas"] if all(_matches(row[i], needle) for i, needle in active)]
    page = filas[offset : offset + limit]
    notas = [
        (
            "Las cabeceras 'Suma de ...' traen la unidad entre paréntesis cuando el formulario "
            "la define (p. ej. MWh); el resto está en el Plan de tabulados y la Ficha técnica "
            "del catálogo ANDA 1269."
        ),
        "Una celda vacía se devuelve como null: no está publicada, no es 0.",
    ]
    if data["filas_hoja"] >= _XLS_MAX_ROWS - 1:
        notas.append(
            f"El archivo tiene {data['filas_hoja']} filas, el tope del formato .xls (65.536): "
            "probablemente está cortado y faltan filas."
        )
    return {
        "archivo": archivo,
        "formulario": ARCHIVOS[archivo][1],
        "contenido": ARCHIVOS[archivo][2],
        "anio": ANIO,
        "fuente": "ARCONEL vía INEC ANDA (catálogo 1269)",
        "url_fuente": _CATALOG_URL,
        "url_descarga": data["url_descarga"],
        "columnas": columnas,
        "total": len(filas),
        "filas": page,
        "offset": offset,
        "limit": limit,
        "notas": notas,
    }
