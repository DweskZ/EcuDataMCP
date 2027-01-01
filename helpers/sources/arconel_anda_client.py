"""Estadística del Sector Eléctrico Ecuatoriano (ARCONEL), via INEC's ANDA.

Years: 2012 (catalog 460), 2015 (795), 2016 (796), 2017 (856) and 2024 (1269).
2013 (535) and 2014 (793) hold the 2012 files again, cell by cell (checked
2027-01-01; two of the 14 members differ in bytes, none in values), so they
are refused. Nothing is corrected: damaged values are served as published,
with a warning (`_AVISOS`).

- 2012: four files lost their decimal separators.
- 2016: pivot-table exports, mostly .xlsx, with the header a few rows down and
  repeated row labels left blank (filled here). INF-020 is not coverage, TRA-130
  holds 2015 rows, and the TRA-080 workbook also carries a 1999-2009 billing
  sheet (`facturacion_historica`); its other extra sheets are a subset of that
  one and pivot summaries of it, and are not served.

ANDA catalog 1269 (`ECU-ARCONEL-DTEII-ESEE-2024-v1.1`, direct access) holds 14
zips, each with one `.xls`: the distributors' regulatory forms (INF-020
coverage, INF-040 medium-voltage networks, ..., TRA-040 energy balance). Every
file has one sheet with the header in the first row and monthly 2024 rows by
distributor (INF-020 also by province, canton and parish: 21 distributors,
including E.E. Quito, 108 of its parishes, checked 2026-12-10).

Listing the download links goes through ANDA's one-click research-use terms
(`anda_client.list_microdata_files`), the same step `download_anda_microdata`
takes; the files themselves are plain GETs. The file ids change when ANDA
re-uploads and names differ by year, so files are found by the form code.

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
from collections.abc import Iterable, Sequence
from typing import Any

import xlrd
from openpyxl import load_workbook

from helpers.cache import TtlCache
from helpers.download import download_bytes
from helpers.sources import anda_client
from helpers.tabular import _check_zip_container_size
from helpers.text_utils import month_number, strip_accents

CATALOGOS = {2012: "460", 2015: "795", 2016: "796", 2017: "856", 2024: "1269"}
_REPETIDOS = {2013: "535", 2014: "793"}
ANIO = 2024
_CATALOG_URL = "https://anda.inec.gob.ec/anda5/index.php/catalog/"
# The 2016 billing zips are 15 and 18 MB, with 15 and 24 MB workbooks inside.
_MAX_DOWNLOAD_BYTES = 25 * 1024 * 1024
_MAX_UNCOMPRESSED_BYTES = 40 * 1024 * 1024
_XLS_MAX_ROWS = 65536

# key -> (form code, what it holds)
ARCHIVOS: dict[str, tuple[str, str]] = {
    "cobertura": ("INF-020", "Clientes por empresa, provincia, cantón, parroquia, mes y área"),
    "redes_media_tension": ("INF-040", "Alimentadores de media tensión por subestación"),
    "luminarias": ("INF-050", "Luminarias por tipo, potencia y cantón"),
    "redes_secundarias": ("INF-060", "Longitud de redes secundarias por empresa y mes"),
    "acometidas": ("INF-070", "Acometidas de bajo voltaje por tipo de instalación"),
    "medidores": ("INF-080", "Medidores por fase"),
    "energia_producida": ("TRA-180", "Energía producida por central y unidad"),
    "balance_produccion": ("TRA-190", "Balance de producción por central"),
    "energia_vendida": ("TRA-010", "Transacciones de venta en el mercado mayorista"),
    "facturacion_regulados": ("TRA-130", "Facturación a clientes regulados por categoría"),
    "facturacion_no_regulados": ("TRA-080", "Peajes y facturación a clientes no regulados"),
    "energia_comprada": ("TRA-160", "Transacciones de compra en el mercado mayorista"),
    "perdidas": ("TRA-060", "Pérdidas técnicas y no técnicas por distribuidora y mes"),
    "balance_energia": ("TRA-040", "Balance de energía mensual por distribuidora"),
}

# Only in the year given: key -> (form code, what it holds).
_EXTRAS: dict[int, dict[str, tuple[str, str]]] = {
    2016: {
        "facturacion_historica": (
            "TRA-080",
            "Facturación a clientes regulados y no regulados, 1999-2009",
        )
    }
}
# Worksheet to read when it is not the first one.
_HOJAS = {
    (2016, "facturacion_regulados"): "Fac_Clientes_Regulados",
    (2016, "facturacion_no_regulados"): "Fact_Clientes_No_Regulados",
    (2016, "facturacion_historica"): "Fac_total_temporal",
}

_TAL_CUAL = " Se devuelven tal como están publicados."
_SIN_DECIMALES = (
    " perdieron el separador decimal: los números salen como enteros miles o millones de "
    "veces mayores. El factor cambia según los decimales de cada celda, así que no dividas "
    "por una constante ni los compares con otros años." + _TAL_CUAL
)
_COMA = " vienen como texto con coma decimal (p. ej. '206,634444')." + _TAL_CUAL
_PRODUCCION = (
    "Enero viene como una sola fila con el total del mes, sin empresa ni central.",
    "'Cuenta de ConsumoAuxiliaresUnidades (MWh)' es un conteo de registros, no MWh.",
)
_HASTA_AGOSTO = "El archivo de 2016 solo trae de enero a agosto."
_HASTA_JUNIO = "El archivo de 2016 solo trae de enero a junio"
_AVISOS: dict[tuple[int, str], tuple[str, ...]] = {
    (2015, "energia_producida"): _PRODUCCION,
    (2016, "energia_producida"): _PRODUCCION,
    (2016, "redes_media_tension"): (
        (
            "El archivo de 2016 solo trae alimentadores de E.E. Ambato, no de las demás "
            "distribuidoras."
        ),
    ),
    (2016, "acometidas"): (_HASTA_AGOSTO,),
    (2016, "perdidas"): (_HASTA_AGOSTO,),
    (2016, "medidores"): (_HASTA_JUNIO + " y 6 filas de julio.",),
    (2016, "energia_vendida"): (_HASTA_JUNIO + " y 21 filas de julio.",),
    (2016, "energia_comprada"): (_HASTA_JUNIO + ".",),
    (2012, "redes_secundarias"): (
        "Las tres columnas de longitud" + _SIN_DECIMALES,
        "Los ceros vienen como texto '0.000000' y 'NULL' es texto literal.",
    ),
    (2012, "facturacion_regulados"): (
        "Energía, demanda facturada, subsidios y todas las columnas en USD" + _SIN_DECIMALES,
        (
            "Los valores menores que 1 sobrevivieron como texto ('0.550000') y 'NULL' es texto "
            "literal. IdEmpresa y Clientes no están afectadas."
        ),
    ),
    (2012, "facturacion_no_regulados"): (
        "Energia, Potencia y las columnas Valor*, Impuesto* y Total*" + _SIN_DECIMALES,
        (
            "Los valores menores que 1 sobrevivieron como texto ('0.265740') y 'NULL' es texto "
            "literal."
        ),
    ),
    (2012, "balance_energia"): (
        "Las columnas de energía, potencia y pérdidas" + _SIN_DECIMALES,
        (
            "'Pérdidas Sistema (MWh)' es exactamente 1.000.000 veces el valor de "
            "archivo='perdidas' en las 240 filas; 'Pérdidas Sistema Real (%)' tampoco es un "
            "porcentaje legible (8692127211 corresponde a 8,69 %)."
        ),
    ),
    (2012, "acometidas"): (
        "En CNEL-Milagro de diciembre las columnas km mono y bifásicas (2381772 y 205936) "
        "no son creíbles como kilómetros (probablemente metros)." + _TAL_CUAL,
    ),
    (2015, "acometidas"): (
        "En filas de CNEL-Los Ríos las columnas km valen decenas de veces el número de "
        "acometidas (p. ej. 1977672 km para 65922): probablemente son metros." + _TAL_CUAL,
    ),
    (2012, "energia_producida"): (
        "Consumo Auxiliares y las dos columnas de Energia Entregada" + _COMA,
    ),
    (2012, "energia_vendida"): ("Potencia Remunerar MW y Valores Recibidos USD" + _COMA,),
    (2012, "energia_comprada"): (
        "Las columnas entre 'Potencia Remunerar MW' y 'Otros USD'" + _COMA,
    ),
    (2016, "cobertura"): (
        (
            "El INF-020 que ANDA publica para 2016 NO trae clientes ni parroquias: es una tabla "
            "de acometidas por empresa y mes, con el mismo total general que archivo='acometidas' (solo de enero a agosto)."
        ),
    ),
    (2016, "facturacion_regulados"): (
        "El TRA-130 publicado para 2016 trae filas de 2015 (columna Año), no de 2016.",
    ),
    (2016, "facturacion_historica"): (
        (
            "Hoja sobrante 'Fac_total_temporal' del libro TRA-080 de 2016, con datos de 1999 a "
            "2009. ANDA no la documenta; no son datos de 2016."
        ),
    ),
}

# Normalized header names the filters look for, first match wins.
_FILTER_COLUMNS = {
    "empresa": (
        "empresa",
        "distribuidora",
        "areaconcesion",
        "agente_proveedor",
    ),
    "provincia": ("provincia",),
    "canton": ("canton",),
    "parroquia": ("parroquia",),
    "mes": ("mes",),
}
_YEAR_COLUMNS = ("ano", "anio")
_ANIO_RE = re.compile(r"\d{4}(\.0)?")

_cache = TtlCache(ttl_seconds=21600.0, max_entries=3)


def _check_anio(anio: int) -> None:
    if anio in _REPETIDOS:
        raise ValueError(
            f"No hay datos de {anio}: lo que ANDA publica como {anio} (catálogo "
            f"{_REPETIDOS[anio]}) son los mismos archivos de 2012, celda por celda. "
            "Usa anio=2012."
        )
    if anio not in CATALOGOS:
        raise ValueError(
            f"No hay datos de {anio}. Años disponibles: {', '.join(map(str, CATALOGOS))}."
        )


def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", strip_accents(str(text)).lower()).strip("_")


def _rellenar(columnas: list[str], filas: list[list[Any]]) -> list[list[Any]]:
    """Restore the row labels a pivot table leaves blank while they repeat.

    A blank label is filled only when nothing to its left is printed; the
    measures ("Suma de ...") are never touched. Subtotal rows are dropped.
    """
    etiquetas = next(
        (i for i, c in enumerate(columnas) if _norm(c).startswith(("suma_de", "cuenta_de"))), 0
    )
    salida: list[list[Any]] = []
    previa: list[Any] = [None] * len(columnas)
    for row in filas:
        primera = next((i for i, value in enumerate(row) if value is not None), None)
        if primera is None or str(row[primera]).startswith(("Total", "Grand Total")):
            continue
        corte = min(primera, etiquetas)
        row = previa[:corte] + row[corte:]
        salida.append(row)
        previa = row
    return salida


def _tabla(rows: Iterable[Sequence[Any]]) -> dict[str, Any]:
    """{columnas, filas} from a sheet's rows; empty cells are None.

    The header is the first row with a "Mes" cell: 2012's balance and the 2016
    pivot exports have blank rows and a "Valores" caption above it.
    """
    iterator = iter(rows)
    arriba: list[Any] = []
    for header in iterator:
        if any(_norm(c) == "mes" for c in header if c is not None):
            break
        arriba.extend(header)
    else:
        raise ValueError("No se encontró la fila de cabeceras (columna Mes) en el archivo.")
    columnas = ["" if c is None else str(c).strip() for c in header]
    while columnas and not columnas[-1]:
        columnas.pop()
    width = len(columnas)
    anio_idx = [i for i, c in enumerate(columnas) if _norm(c) in _YEAR_COLUMNS]
    filas: list[list[Any]] = []
    total = 0
    for raw in iterator:
        total += 1
        row = [None if value == "" else value for value in raw[:width]]
        # Some workbooks declare a million formatted but empty rows.
        if all(value is None for value in row):
            continue
        row += [None] * (width - len(row))
        for i in anio_idx:
            if isinstance(row[i], float):
                row[i] = int(row[i])
        filas.append(row)
    pivote = any(str(c).strip() == "Valores" for c in arriba)
    if pivote:
        filas = _rellenar(columnas, filas)
    return {"columnas": columnas, "filas": filas, "filas_hoja": total, "pivote": pivote}


def parse_xls(content: bytes) -> dict[str, Any]:
    """First sheet of an .xls."""
    sheet = xlrd.open_workbook(file_contents=content).sheet_by_index(0)
    table = _tabla(sheet.row_values(r) for r in range(sheet.nrows))
    return table | {"cortado": sheet.nrows >= _XLS_MAX_ROWS}


def parse_xlsx(content: bytes, hoja: str = "") -> dict[str, Any]:
    """The named sheet of an .xlsx, or the first one."""
    _check_zip_container_size(content, ".xlsx")
    book = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
    try:
        sheet = book[hoja] if hoja else book.worksheets[0]
        return _tabla(sheet.iter_rows(values_only=True))
    finally:
        book.close()


async def _file_url(codigo: str, anio: int) -> str:
    files = await anda_client.list_microdata_files(CATALOGOS[anio])
    # "INF_020_Cobertura", "INF-040_Redes", "tra_130_Facturacion".
    patron = re.compile(codigo.replace("-", "[-_ ]?"), re.IGNORECASE)
    for item in files:
        if patron.search(item.get("filename") or ""):
            return item["url"]
    raise ValueError(f"ANDA no lista {codigo} en el catálogo {CATALOGOS[anio]}.")


def _solo_datos(columnas: list[str], filas: list[list[Any]]) -> list[list[Any]]:
    """Drop the blank, total and subtotal rows of the pivot exports. Every year stays.

    2015's and 2016's TRA-180 carry "Total <empresa>" subtotals in the company column.
    """
    year = _column(columnas, _YEAR_COLUMNS)
    month = _column(columnas, ("mes",))
    return [
        row
        for row in filas
        if (year is None or _ANIO_RE.fullmatch(str(row[year])))
        and (month is None or not str(row[month]).startswith("Total"))
        and not any(str(value).startswith("Total ") for value in row)
    ]


def _archivos(anio: int) -> dict[str, tuple[str, str]]:
    return ARCHIVOS | _EXTRAS.get(anio, {})


async def _load(archivo: str, anio: int = ANIO) -> dict[str, Any]:
    cached = _cache.get(f"{anio} {archivo}")
    if cached is not None:
        return cached
    url = await _file_url(_archivos(anio)[archivo][0], anio)
    content, truncated = await download_bytes(url, max_bytes=_MAX_DOWNLOAD_BYTES)
    if truncated:
        raise ValueError("El archivo de ANDA superó el tope de descarga y no se leyó completo.")

    def read() -> dict[str, Any]:
        with zipfile.ZipFile(io.BytesIO(content)) as archive:
            names = [n for n in archive.namelist() if n.lower().endswith((".xls", ".xlsx"))]
            if not names:
                raise ValueError("El zip de ANDA no contiene un .xls ni un .xlsx.")
            if archive.getinfo(names[0]).file_size > _MAX_UNCOMPRESSED_BYTES:
                raise ValueError("El libro de ANDA supera el tope de descompresión (40 MB).")
            member = archive.read(names[0])
        if names[0].lower().endswith(".xlsx"):
            return parse_xlsx(member, _HOJAS.get((anio, archivo), ""))
        return parse_xls(member)

    parsed = await asyncio.to_thread(read)
    parsed["filas"] = _solo_datos(parsed["columnas"], parsed["filas"])
    parsed["url_descarga"] = url
    _cache.set(f"{anio} {archivo}", parsed)
    return parsed


def list_archivos(anio: int = ANIO) -> dict[str, Any]:
    _check_anio(anio)
    return {
        "fuente": f"ARCONEL, Estadística del Sector Eléctrico Ecuatoriano {anio} (INEC ANDA)",
        "url_fuente": _CATALOG_URL + CATALOGOS[anio],
        "anio": anio,
        "total": len(_archivos(anio)),
        "archivos": [
            {"archivo": key, "formulario": code, "contenido": desc}
            for key, (code, desc) in _archivos(anio).items()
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


def _parse_mes(value: str, anios: set[int]) -> tuple[int, int | None]:
    """(month, year or None) of the `mes` filter; an unknown one raises."""
    match = _MES_RE.fullmatch(value)
    if match:
        numero = int(match["mes"]) if match["mes"].isdigit() else month_number(match["mes"])
        pedidos = {int(a) for a in (match["antes"], match["despues"]) if a}
        if numero and 1 <= numero <= 12 and len(pedidos) <= 1 and pedidos <= anios:
            return numero, next(iter(pedidos), None)
    raise ValueError(
        f"mes '{value}' no reconocido. Usa el nombre en español ('ene' o 'enero'), el número "
        f"(1 a 12) o '{max(anios)}-01'; este archivo solo tiene datos de "
        f"{', '.join(map(str, sorted(anios)))}."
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
    anio: int = ANIO,
) -> dict[str, Any]:
    """Rows of one ARCONEL file, filtered by text on the columns it has.

    Text filters ignore case and accents and match as "contains". The month is
    a Spanish name or abbreviation, a number or "2024-01"; anything else raises
    ValueError.
    A filter on a column the file lacks raises ValueError instead of being
    ignored, so a missing column never reads as "no filter".
    """
    _check_anio(anio)
    archivos = _archivos(anio)
    if archivo not in archivos:
        raise ValueError(
            f"Archivo '{archivo}' no existe en {anio}. Disponibles: {', '.join(archivos)}."
        )
    data = await _load(archivo, anio)
    columnas = data["columnas"]
    year = _column(columnas, _YEAR_COLUMNS)
    anios = {anio} if year is None else {int(float(row[year])) for row in data["filas"]}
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
        if name != "mes":
            active.append((idx, needle))
            continue
        numero, pedido = _parse_mes(needle, anios or {anio})
        active.append((idx, numero))
        if pedido is not None and year is not None:
            active.append((year, str(pedido)))
    filas = [row for row in data["filas"] if all(_matches(row[i], needle) for i, needle in active)]
    page = filas[offset : offset + limit]
    notas = [f"ADVERTENCIA: {aviso}" for aviso in _AVISOS.get((anio, archivo), ())]
    if data["pivote"]:
        notas.append(
            "El archivo es una tabla dinámica: las etiquetas repetidas venían en blanco y se "
            "rellenaron con la de la fila anterior; las cifras no se tocan."
        )
    if len(anios) > 1:
        notas.append(
            f"Este archivo de {anio} trae filas de {', '.join(map(str, sorted(anios)))} "
            "(columna Año); mes='AAAA-MM' filtra por año y mes."
        )
    notas += [
        (
            "Las cabeceras 'Suma de ...' traen la unidad entre paréntesis cuando el formulario "
            "la define (p. ej. MWh); el resto está en el Plan de tabulados y la Ficha técnica "
            f"del catálogo ANDA {CATALOGOS[anio]}."
        ),
        "Una celda vacía se devuelve como null: no está publicada, no es 0.",
    ]
    month = _column(columnas, _FILTER_COLUMNS["mes"])
    meses = set() if month is None else {row[month] for row in data["filas"]}
    if len(meses) == 1:
        notas.append(f"El archivo de {anio} solo trae el mes '{meses.pop()}'.")
    if data.get("cortado"):
        notas.append(
            f"El archivo tiene {data['filas_hoja']} filas, el tope del formato .xls (65.536): "
            "probablemente está cortado y faltan filas."
        )
    return {
        "archivo": archivo,
        "formulario": archivos[archivo][0],
        "contenido": archivos[archivo][1],
        "anio": anio,
        "fuente": f"ARCONEL vía INEC ANDA (catálogo {CATALOGOS[anio]})",
        "url_fuente": _CATALOG_URL + CATALOGOS[anio],
        "url_descarga": data["url_descarga"],
        "columnas": columnas,
        "total": len(filas),
        "filas": page,
        "offset": offset,
        "limit": limit,
        "notas": notas,
    }
