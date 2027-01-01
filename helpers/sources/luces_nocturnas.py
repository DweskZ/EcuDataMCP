"""Night lights by canton, from the World Bank's Space2Stats (NASA Black Marble).

The catalog (dataset 0066940) has one annual CSV (2012-2024) and one monthly CSV
per year (2012-2025), each ~233 MB with every second-level unit in the world,
sorted by country code. Only Ecuador's block (1.4 MB in the middle) is read: a
binary search with HTTP Range requests finds where it starts. The column meanings
come from the catalog's "Data Description and Variables" PDF (DR0095677). Checked
live on 2027-01-01: 221 cantons, all but five of cantones.json (Sevilla Don Bosco
and the non-delimited zones), and every monthly year 2012-2025 has its twelve months
for all of them. The source has no parishes; luces_parroquias.py estimates them.
"""

import csv
from typing import Any

from helpers.cache import TtlCache
from helpers.geo_data import list_cantones
from helpers.remote_zip import _fetch_range
from helpers.sources.ficha_canton import codigo_canton

_ARCHIVOS = "https://datacatalogfiles.worldbank.org/ddh-published/0066940"
CSV_URL = f"{_ARCHIVOS}/DR0095685/ntl_adm2_annual.csv"
# One monthly file per year, with consecutive resource ids from 2012's.
_ANIOS_MENSUALES = range(2012, 2026)
_PRIMER_RECURSO_MENSUAL = 95686
_BASE = {
    "fuente": ("Banco Mundial, Space2Stats: Black Marble Nighttime Lights (datos NASA), CC BY 4.0"),
    "url_fuente": "https://datacatalog.worldbank.org/search/dataset/0066940",
    "url_archivo": CSV_URL,
    "unidad": (
        "Suma de la radiancia (nW/cm²/sr, unidad de NASA Black Marble) de los píxeles de "
        "~500 m del cantón, compuesto anual"
    ),
}
_UNIDAD_MENSUAL = (
    "La misma radiancia, en compuestos mensuales; los primeros meses de 2012 tienen pocas "
    "observaciones y suman mucho menos"
)
_COLUMNAS = (
    "`suma`, `media_por_pixel`, `mediana_por_pixel`, `maximo_pixel`, `p05_pixel` y "
    "`p95_pixel` (percentiles 5 y 95) son de todos los píxeles del cantón; `sin_quema_5km` y "
    "`sin_quema_10km`, la suma lejos de mecheros. `quema` repite suma, media, mediana, "
    "máximo y percentiles solo `cerca_` de un mechero (5 o 10 km) y `sin_` esas zonas. "
    "`pct_pixeles_*`: calidad del compuesto, en % de píxeles: buenos (más de tres "
    "observaciones), pobres (tres o menos), rellenados con un período anterior y sin dato."
)
_NOTA_SITIOS = (
    "Columna `n_gasflaring_locs`. El diccionario la define como mecheros por unidad, pero trae "
    "el mismo valor en todos los cantones: léela como un total del país, no del cantón."
)
# Our name -> the suffix or prefix of the source's column.
_ESTADISTICOS = {
    "suma": "sum",
    "media": "mean",
    "mediana": "median",
    "maximo": "max",
    "p05": "q05",
    "p95": "q95",
}
_GRUPOS = {
    "cerca_5km": "gf_5km",
    "sin_5km": "nogf_5km",
    "cerca_10km": "gf_10km",
    "sin_10km": "nogf_10km",
}
_CALIDAD = {
    "buenos": "0_good",
    "pobres": "1_poor",
    "rellenados": "2_gapfilled",
    "sin_dato": "na",
}
# Left out of the ranking unless all columns are asked for.
_SOLO_SERIE = ("maximo_pixel", "p05_pixel", "p95_pixel", "quema", "sitios_quema")
_NOTA = (
    "Es un indicio de actividad y electrificación, no el PIB. La suma crece con la extensión "
    "iluminada. La quema de gas de los campos petroleros (Amazonía) infla el total: "
    "`sin_quema_5km` y `sin_quema_10km` excluyen lo que está a esa distancia de un mechero "
    "(incluidas las luces de pueblos que queden dentro). En cantones rurales pequeños las "
    "cifras son ruidosas."
)
_PAGINA_COMPLETA = 50  # ranking rows per page with every column
_PROBE_BYTES = 8192
_BLOCK_BYTES = 3 * 1024 * 1024  # under the download cap; Ecuador takes 1.4 MB

_cache = TtlCache(ttl_seconds=30 * 86400.0, max_entries=4, persist="luces_nocturnas")


async def _rango(url: str, inicio: int, largo: int) -> tuple[bytes, int]:
    """(bytes, size of the whole file) of one Range request."""
    body, headers, status = await _fetch_range(
        url, f"bytes={inicio}-{inicio + largo - 1}", cap=largo
    )
    if status != 206:
        raise ValueError("El Banco Mundial ya no acepta lecturas parciales (HTTP Range).")
    return body, int(headers["content-range"].rsplit("/", 1)[1])


def _numero(celda: str, factor: float = 1.0) -> float | None:
    return None if celda in ("", "NA") else round(float(celda) * factor, 2)


def _fila(fila: dict[str, str]) -> dict[str, Any]:
    """Every column of one row that describes the canton; `periodo` is a year or a month."""
    return {
        "periodo": fila["date"][:7] if "date" in fila else int(fila["year"]),
        "suma": _numero(fila["ntl_sum"]),
        "media_por_pixel": _numero(fila["ntl_mean"]),
        "mediana_por_pixel": _numero(fila["ntl_median"]),
        "maximo_pixel": _numero(fila["ntl_max"]),
        "p05_pixel": _numero(fila["ntl_q05"]),
        "p95_pixel": _numero(fila["ntl_q95"]),
        "sin_quema_5km": _numero(fila["ntl_nogf_5km_sum"]),
        "sin_quema_10km": _numero(fila["ntl_nogf_10km_sum"]),
        **{
            f"pct_pixeles_{nombre}": _numero(fila[f"ntl_quality_prop_{sufijo}"], 100)
            for nombre, sufijo in _CALIDAD.items()
        },
        "quema": {
            grupo: {
                nombre: _numero(fila[f"ntl_{prefijo}_{sufijo}"])
                for nombre, sufijo in _ESTADISTICOS.items()
            }
            for grupo, prefijo in _GRUPOS.items()
        },
        "sitios_quema": int(fila["n_gasflaring_locs"]),
    }


async def _leer(url: str) -> dict[str, list[dict[str, Any]]]:
    """Rows of every canton by INEC code, oldest first."""
    cabecera, total = await _rango(url, 0, _PROBE_BYTES)
    columnas = next(csv.reader([cabecera.split(b"\n")[0].decode().strip()]))

    # Lines that start after `bajo` are still before Ecuador's.
    bajo, alto = 0, total
    while alto - bajo > 65536:
        medio = (bajo + alto) // 2
        trozo, _ = await _rango(url, medio, _PROBE_BYTES)
        if trozo.split(b"\n")[1][:3] < b"ECU":
            bajo = medio
        else:
            alto = medio

    bloque, _ = await _rango(url, bajo, _BLOCK_BYTES)
    lineas = bloque.split(b"\n")[1:]
    propias = [linea.decode() for linea in lineas if linea.startswith(b"ECU,")]
    completo = bajo + len(bloque) >= total or any(linea[:3] > b"ECU" for linea in lineas)
    if not propias or not completo:
        raise ValueError("No se pudo leer completo el bloque de Ecuador del CSV del Banco Mundial.")

    cantones: dict[str, list[dict[str, Any]]] = {}
    for fila in csv.DictReader(propias, fieldnames=columnas):
        if codigo := codigo_canton(fila["NAM_1"], fila["NAM_2"]):
            cantones.setdefault(codigo, []).append(_fila(fila))
    for filas in cantones.values():
        filas.sort(key=lambda f: f["periodo"])
    return cantones


async def _tabla(clave: str = "anual", url: str = CSV_URL) -> dict[str, list[dict[str, Any]]]:
    tabla = _cache.get(clave)
    if tabla is None:
        try:
            tabla = await _leer(url)
        except Exception as exc:
            tabla = _cache.serve_stale(clave, exc)
            if tabla is None:
                raise
        else:
            _cache.set(clave, tabla)
    return tabla


def _publica(fila: dict[str, Any], columna: str = "anio") -> dict[str, Any]:
    """A row as it is returned: `periodo` named, the country's flare count apart."""
    return {columna: fila["periodo"]} | {
        clave: valor for clave, valor in fila.items() if clave not in ("periodo", "sitios_quema")
    }


def _validar_mensual(anio: int) -> None:
    if anio not in _ANIOS_MENSUALES:
        raise ValueError(
            f"Hay luces nocturnas mensuales de {_ANIOS_MENSUALES[0]} a "
            f"{_ANIOS_MENSUALES[-1]}, no de {anio}."
        )


def _url_mensual(anio: int) -> str:
    recurso = _PRIMER_RECURSO_MENSUAL + anio - _ANIOS_MENSUALES[0]
    return f"{_ARCHIVOS}/DR{recurso:07d}/ntl_adm2_monthly_{anio}.csv"


def _ordenar(tabla: dict[str, list[dict[str, Any]]], anio: int | str) -> list[dict[str, Any]]:
    """Cantons of one year, brightest first."""
    filas = [
        {"codigo": codigo, **fila}
        for codigo, serie in tabla.items()
        for fila in serie
        if fila["periodo"] == anio and fila["suma"] is not None
    ]
    return sorted(filas, key=lambda f: f["suma"], reverse=True)


async def luces_nocturnas(
    canton: dict[str, Any], anio_mensual: int | None = None
) -> dict[str, Any]:
    """The ficha section: one canton's annual series and its place each year.

    With `anio_mensual`, also the twelve months of that year.
    """
    if anio_mensual is not None:
        _validar_mensual(anio_mensual)
    tabla = await _tabla()
    serie = tabla.get(canton["codigo"])
    if not serie:
        return {
            "estado": "sin_dato",
            **_BASE,
            "detalle": "El Banco Mundial no publica este cantón por separado.",
        }
    puestos = {
        fila["periodo"]: puesto
        for fila_anio in serie
        for puesto, fila in enumerate(_ordenar(tabla, fila_anio["periodo"]), 1)
        if fila["codigo"] == canton["codigo"]
    }
    seccion = {
        "estado": "ok",
        **_BASE,
        "periodo": f"{serie[0]['periodo']} a {serie[-1]['periodo']}",
        "cantones_comparados": len(tabla),
        "por_anio": [{**_publica(f), "puesto": puestos.get(f["periodo"])} for f in serie],
        "columnas": _COLUMNAS,
        "sitios_quema_pais": {"valor": serie[-1]["sitios_quema"], "nota": _NOTA_SITIOS},
        "nota": _NOTA,
    }
    if anio_mensual is not None:
        url = _url_mensual(anio_mensual)
        meses = await _tabla(f"mensual-{anio_mensual}", url)
        seccion["mensual"] = {
            "anio": anio_mensual,
            "url_archivo": url,
            "unidad": _UNIDAD_MENSUAL,
            "por_mes": [_publica(f, "mes") for f in meses.get(canton["codigo"], [])],
        }
    return seccion


async def ranking_luces(
    anio: int | None = None,
    anio_mensual: int | None = None,
    mes: int | None = None,
    todas_columnas: bool = False,
    offset: int = 0,
) -> dict[str, Any]:
    """All cantons of one year or month, brightest first.

    The latest year by default; with `anio_mensual`, one month of it (the latest
    by default). With `todas_columnas`, pages of 50 rows from `offset`.
    """
    if anio_mensual is None:
        if mes is not None:
            raise ValueError("`mes` necesita `anio_mensual`.")
        tabla, fuente = await _tabla(), _BASE
    else:
        if anio is not None:
            raise ValueError("Indica `anio_ranking` (anual) o `anio_mensual`, no los dos.")
        _validar_mensual(anio_mensual)
        url = _url_mensual(anio_mensual)
        tabla = await _tabla(f"mensual-{anio_mensual}", url)
        fuente = _BASE | {"url_archivo": url, "unidad": _UNIDAD_MENSUAL}
        anio = anio_mensual
    periodos = sorted({fila["periodo"] for serie in tabla.values() for fila in serie})
    if anio_mensual is None:
        periodo = anio or periodos[-1]
        if periodo not in periodos:
            raise ValueError(
                f"Hay luces nocturnas de {periodos[0]} a {periodos[-1]}, no de {anio}."
            )
    else:
        periodo = periodos[-1] if mes is None else f"{anio}-{mes:02d}"
        if periodo not in periodos:
            raise ValueError(f"No hay datos de {periodo}; hay de {periodos[0]} a {periodos[-1]}.")
    filas = _ordenar(tabla, periodo)
    if not 0 <= offset < len(filas):
        raise ValueError(f"`offset` va de 0 a {len(filas) - 1}.")
    fin = offset + _PAGINA_COMPLETA if todas_columnas else len(filas)
    nombres = {c["codigo"]: c for c in list_cantones()}
    omitidas = () if todas_columnas else _SOLO_SERIE
    return {
        **fuente,
        "periodo": str(periodo),
        "total": len(filas),
        "offset": offset,
        "ranking": [
            {
                "puesto": puesto,
                "nombre": nombres[fila["codigo"]]["nombre"],
                "provincia": nombres[fila["codigo"]]["provincia"],
                "codigo": fila["codigo"],
                **{k: v for k, v in _publica(fila).items() if k not in omitidas and k != "anio"},
            }
            for puesto, fila in enumerate(filas[offset:fin], offset + 1)
        ],
        "columnas": _COLUMNAS
        if todas_columnas
        else (
            "Resumen por cantón; `todas_columnas=true` añade máximo, percentiles 5 y 95 y las "
            "cifras cerca de mecheros."
        ),
        "nota": _NOTA,
    }
