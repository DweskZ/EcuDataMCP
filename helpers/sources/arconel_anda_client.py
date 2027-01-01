"""Estadística del Sector Eléctrico Ecuatoriano (ARCONEL), via INEC's ANDA.

Years 2012-2024, one ANDA catalog each (`CATALOGOS`), 14 zips per catalog with
one workbook each. Only two 2016 workbooks have more than one sheet; all are
served (`_EXTRAS`). Checked live 2027-01-01.

The 2013 (535) and 2014 (793) catalogs hold the 2012 files again, cell by cell,
so they are served with a warning and reported as 2012 data. The real 2013 and
2014 figures are on reportes.arconel.gob.ec (get_arconel_reporte) and in the
annual books (get_archivo_seccion "estadistica"), which the warning names.

Nothing is corrected: damaged or mislabelled values are served as published,
with a warning (`_AVISOS`). Published total and subtotal rows go in
`filas_totales`, apart from `filas`, so a sum over `filas` does not count them
twice.

Listing the download links goes through ANDA's one-click research-use terms
(`anda_client.list_microdata_files`), the same step `download_anda_microdata`
takes; the files themselves are plain GETs. The file ids change when ANDA
re-uploads and names differ by year, so files are found by the form code.

Header cells say "Suma de ..." (pivot-table exports); some carry the unit in
parentheses, the rest are in the catalog's "Plan de tabulados" and "Ficha
técnica" zips, so none are added here. `.xls` stops at 65,536 rows: an INF-050
(luminarias) file that reaches it is probably cut off, and is reported as such.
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

CATALOGOS = {
    2012: "460",
    2013: "535",
    2014: "793",
    2015: "795",
    2016: "796",
    2017: "856",
    2018: "857",
    2019: "860",
    2020: "867",
    2021: "907",
    2022: "981",
    2023: "1080",
    2024: "1269",
}
# Catalogs that hold another year's files: catalog year -> year of the data.
_REPETIDOS = {2013: 2012, 2014: 2012}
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

# Only in the year given: key -> (form code, what it holds). They are the extra
# sheets of the 2016 TRA-080 workbook (TRA-130 carries identical copies).
_EXTRAS: dict[int, dict[str, tuple[str, str]]] = {
    2016: {
        "facturacion_historica": (
            "TRA-080",
            "Facturación a clientes regulados y no regulados, 1999-2009",
        ),
        "hoja5": ("TRA-080", "Detalle de facturación 2001-2009, con una columna 'respaldo'"),
        "fact_total": ("TRA-080", "Resumen mensual por grupo de consumo y cliente, sin año"),
        "hoja4": ("TRA-080", "Tablas dinámicas anuales 2000-2009, celdas tal cual"),
        "hoja6": ("TRA-080", "Tabla dinámica de no regulados, Eléctrica de Guayaquil 2009"),
    }
}
# Worksheet to read when it is not the first one.
_HOJAS = {
    (2016, "facturacion_regulados"): "Fac_Clientes_Regulados",
    (2016, "facturacion_no_regulados"): "Fact_Clientes_No_Regulados",
    (2016, "facturacion_historica"): "Fac_total_temporal",
    (2016, "hoja5"): "Hoja5",
    (2016, "fact_total"): "Fact_Total.",
    (2016, "hoja4"): "Hoja4",
    (2016, "hoja6"): "Hoja6",
}
# Sheets with no table header: returned as a grid of cells.
_REJILLAS = {(2016, "hoja4")}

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
_CEROS = " vienen con los clientes en cero en todas sus filas: es un hueco, no una caída."
_NO_INCORPORADA = (
    "'Suma de Energia Generada No Incorporada al MEM (MWh)' tiene cifras negativas en cerca "
    "de la mitad de las filas (en 2019 y 2022 es casi siempre positiva o cero): la columna "
    "no es creíble." + _TAL_CUAL
)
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
        "El archivo de 2015 solo trae de enero a agosto.",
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
            "2009. ANDA no la documenta; no son datos de 2016. Tiene una columna sin cabecera "
            "con cifras sueltas en 173 filas."
        ),
    ),
    (2016, "hoja5"): (
        (
            "Hoja sobrante 'Hoja5' (2001-2009), no documentada: repite en parte "
            "facturacion_historica, no sumes las dos."
        ),
    ),
    (2016, "fact_total"): (
        (
            "Hoja sobrante 'Fact_Total.': no tiene columna de año ni dice de qué año es; no la "
            "tomes como 2016."
        ),
    ),
    (2016, "hoja4"): (
        (
            "Hoja sobrante 'Hoja4' con tablas dinámicas: las columnas A-H son las de Excel. Solo "
            "las primeras tablas (Factura Energía MWh por año) tienen cabeceras; los bloques "
            "siguientes son cifras sin etiqueta. Hay totales mezclados: no sumes columnas."
        ),
    ),
    (2016, "hoja6"): (
        (
            "Hoja sobrante 'Hoja6': tabla dinámica con el filtro Agente Proveedor = Eléctrica de "
            "Guayaquil, Año = 2009. No son datos de 2016."
        ),
    ),
    (2020, "redes_secundarias"): (
        "46 filas de E.E. Sur tienen Año 2015 y son idénticas a las del archivo de 2015.",
    ),
    (2021, "energia_comprada"): (
        (
            "En 14 filas de febrero, 'Otros USD' e 'Inflexibilidades' traen cifras enormes que "
            "se compensan entre sí (hasta -130 y +134 millones); no las uses por separado."
        ),
    ),
    (2023, "balance_produccion"): (_NO_INCORPORADA,),
    (2024, "balance_produccion"): (_NO_INCORPORADA,),
    (2023, "cobertura"): (
        "CNEL-El Oro en julio, CNEL-Milagro en octubre y CNEL-Sta. Elena en diciembre" + _CEROS,
    ),
    (2024, "cobertura"): (
        "CNEL-Guayas Los Ríos en febrero, CNEL-Los Ríos en marzo, CNEL-Manabí en julio y "
        "CNEL-Sucumbíos en septiembre" + _CEROS,
    ),
    (2023, "facturacion_regulados"): (
        (
            "El archivo de 2023 está incompleto: solo enero y parte de febrero (9 de 20 "
            "distribuidoras)."
        ),
    ),
    (2024, "perdidas"): (
        "El archivo de 2024 solo trae de enero a mayo (y una fila de junio).",
        (
            "En 14 filas 'Pérdidas Sistema' difiere de archivo='balance_energia' (p. ej. E.E. "
            "Galápagos en febrero: 55,31 aquí y 173,76 allá)."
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
    if anio not in CATALOGOS:
        raise ValueError(
            f"No hay datos de {anio}. Años disponibles: {min(CATALOGOS)} a {max(CATALOGOS)}."
        )


def _aviso_repetido(anio: int) -> str:
    return (
        f"Lo que ANDA publica como {anio} (catálogo {CATALOGOS[anio]}) son los archivos de "
        f"2012, celda por celda: estas filas NO son de {anio}. Las cifras reales de {anio} "
        f"están en get_arconel_reporte(tipo, anio={anio}) y en los libros anuales de "
        "get_archivo_seccion(seccion='estadistica')."
    )


def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", strip_accents(str(text)).lower()).strip("_")


def _rellenar(columnas: list[str], filas: list[list[Any]]) -> list[list[Any]]:
    """Restore the row labels a pivot table leaves blank while they repeat.

    A blank label is filled only when nothing to its left is printed; the
    measures ("Suma de ...") are never touched. Total rows take the labels to
    the left of their own and do not feed the rows below them.
    """
    etiquetas = next(
        (i for i, c in enumerate(columnas) if _norm(c).startswith(("suma_de", "cuenta_de"))), 0
    )
    salida: list[list[Any]] = []
    previa: list[Any] = [None] * len(columnas)
    for row in filas:
        primera = next((i for i, value in enumerate(row) if value is not None), None)
        if primera is None:
            continue
        corte = min(primera, etiquetas)
        row = previa[:corte] + row[corte:]
        salida.append(row)
        if not _es_total(row):
            previa = row
    return salida


def _es_total(row: Sequence[Any]) -> bool:
    """A published total or subtotal: "Total Ene", "Total general", "Grand Total"."""
    return any(isinstance(v, str) and v.startswith(("Total", "Grand Total")) for v in row)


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
    datos = [[None if value == "" else value for value in raw] for raw in iterator]
    # Values past the last header are kept under an unnamed column.
    width = max(
        [len(columnas)]
        + [i + 1 for row in datos for i in range(len(columnas), len(row)) if row[i] is not None]
    )
    columnas += ["(sin cabecera)"] * (width - len(columnas))
    anio_idx = [i for i, c in enumerate(columnas) if _norm(c) in _YEAR_COLUMNS]
    filas: list[list[Any]] = []
    for raw in datos:
        row = raw[:width]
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
    return {"columnas": columnas, "filas": filas, "filas_hoja": len(datos), "pivote": pivote}


def _rejilla(rows: Iterable[Sequence[Any]]) -> dict[str, Any]:
    """A sheet without a table header: its cells under Excel's column letters."""
    filas = [[None if v == "" else v for v in row] for row in rows]
    filas = [row for row in filas if any(v is not None for v in row)]
    width = max((i + 1 for row in filas for i, v in enumerate(row) if v is not None), default=0)
    filas = [(row + [None] * width)[:width] for row in filas]
    columnas = [chr(ord("A") + i) for i in range(width)]
    return {"columnas": columnas, "filas": filas, "filas_hoja": len(filas), "pivote": False}


def parse_xls(content: bytes) -> dict[str, Any]:
    """First sheet of an .xls."""
    sheet = xlrd.open_workbook(file_contents=content).sheet_by_index(0)
    table = _tabla(sheet.row_values(r) for r in range(sheet.nrows))
    return table | {"cortado": sheet.nrows >= _XLS_MAX_ROWS}


def parse_xlsx(content: bytes, hoja: str = "", rejilla: bool = False) -> dict[str, Any]:
    """The named sheet of an .xlsx, or the first one."""
    _check_zip_container_size(content, ".xlsx")
    book = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
    try:
        sheet = book[hoja] if hoja else book.worksheets[0]
        return (_rejilla if rejilla else _tabla)(sheet.iter_rows(values_only=True))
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
            return parse_xlsx(member, _HOJAS.get((anio, archivo), ""), (anio, archivo) in _REJILLAS)
        return parse_xls(member)

    parsed = await asyncio.to_thread(read)
    filas = parsed["filas"]
    if (anio, archivo) in _REJILLAS:
        parsed["filas_totales"] = []
    else:
        parsed["filas"] = [row for row in filas if not _es_total(row)]
        parsed["filas_totales"] = [row for row in filas if _es_total(row)]
    parsed["url_descarga"] = url
    _cache.set(f"{anio} {archivo}", parsed)
    return parsed


def list_archivos(anio: int = ANIO) -> dict[str, Any]:
    _check_anio(anio)
    datos = _REPETIDOS.get(anio, anio)
    fuente = f"ARCONEL, Estadística del Sector Eléctrico Ecuatoriano {datos} (INEC ANDA)"
    if anio in _REPETIDOS:
        fuente += f". ADVERTENCIA: {_aviso_repetido(anio)}"
    return {
        "fuente": fuente,
        "url_fuente": _CATALOG_URL + CATALOGOS[anio],
        "anio": datos,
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
    # "Total Ene" in the month column of a subtotal row is still January.
    text = text.removeprefix("total ")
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
    datos = _REPETIDOS.get(anio, anio)
    year = _column(columnas, _YEAR_COLUMNS)
    anios = {datos}
    if year is not None:
        anios = {int(float(row[year])) for row in data["filas"] if row[year] is not None}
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
        numero, pedido = _parse_mes(needle, anios or {datos})
        active.append((idx, numero))
        if pedido is not None and year is not None:
            active.append((year, str(pedido)))
    filas, totales = (
        [row for row in data[key] if all(_matches(row[i], needle) for i, needle in active)]
        for key in ("filas", "filas_totales")
    )
    avisos = _AVISOS.get((datos, archivo), ())
    if anio in _REPETIDOS:
        avisos = (_aviso_repetido(anio), *avisos)
    notas = [f"ADVERTENCIA: {aviso}" for aviso in avisos]
    if data["pivote"]:
        notas.append(
            "El archivo es una tabla dinámica: las etiquetas repetidas venían en blanco y se "
            "rellenaron con la de la fila anterior; las cifras no se tocan."
        )
    if totales:
        notas.append(
            "filas_totales son los totales y subtotales que publica el archivo: ya incluyen "
            "las cifras de filas, no las sumes juntas."
        )
    if anios - {datos}:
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
        "anio": datos,
        "fuente": f"ARCONEL vía INEC ANDA (catálogo {CATALOGOS[anio]})",
        "url_fuente": _CATALOG_URL + CATALOGOS[anio],
        "url_descarga": data["url_descarga"],
        "columnas": columnas,
        "total": len(filas),
        "filas": filas[offset : offset + limit],
        "total_filas_totales": len(totales),
        "filas_totales": totales[offset : offset + limit],
        "offset": offset,
        "limit": limit,
        "notas": notas,
    }
