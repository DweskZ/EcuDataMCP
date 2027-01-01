"""Annual night lights by canton, from the World Bank's Space2Stats (NASA Black Marble).

The source is one 233 MB CSV of every second-level unit in the world, sorted by
country code. Only Ecuador's block (1.4 MB in the middle) is read: a binary search
with HTTP Range requests finds where it starts. Checked live on 2027-01-01: 221
cantons, 2012 to 2024, all but five of cantones.json (Sevilla Don Bosco and the
non-delimited zones).
"""

import csv
from typing import Any

from helpers.cache import TtlCache
from helpers.geo_data import list_cantones
from helpers.remote_zip import _fetch_range
from helpers.sources.ficha_canton import codigo_canton

CSV_URL = (
    "https://datacatalogfiles.worldbank.org/ddh-published/0066940/DR0095685/ntl_adm2_annual.csv"
)
_BASE = {
    "fuente": ("Banco Mundial, Space2Stats: Black Marble Nighttime Lights (datos NASA), CC BY 4.0"),
    "url_fuente": "https://datacatalog.worldbank.org/search/dataset/0066940",
    "url_archivo": CSV_URL,
    "unidad": (
        "Suma de la radiancia (nW/cm²/sr, unidad de NASA Black Marble) de los píxeles de "
        "~500 m del cantón, compuesto anual"
    ),
}
_NOTA = (
    "Es un indicio de actividad y electrificación, no el PIB. La suma crece con la extensión "
    "iluminada. La quema de gas de los campos petroleros (Amazonía) infla el total: "
    "`sin_quema_5km` y `sin_quema_10km` excluyen lo que está a esa distancia de un mechero "
    "(incluidas las luces de pueblos que queden dentro). En cantones rurales pequeños las "
    "cifras son ruidosas."
)
_PROBE_BYTES = 8192
_BLOCK_BYTES = 3 * 1024 * 1024  # under the download cap; Ecuador takes 1.4 MB

_cache = TtlCache(ttl_seconds=30 * 86400.0, max_entries=1, persist="luces_nocturnas")


async def _rango(inicio: int, largo: int) -> tuple[bytes, int]:
    """(bytes, size of the whole file) of one Range request."""
    body, headers, status = await _fetch_range(
        CSV_URL, f"bytes={inicio}-{inicio + largo - 1}", cap=largo
    )
    if status != 206:
        raise ValueError("El Banco Mundial ya no acepta lecturas parciales (HTTP Range).")
    return body, int(headers["content-range"].rsplit("/", 1)[1])


def _numero(celda: str, factor: float = 1.0) -> float | None:
    return None if celda in ("", "NA") else round(float(celda) * factor, 2)


async def _leer() -> dict[str, list[dict[str, Any]]]:
    """Rows of every canton by INEC code, oldest year first."""
    cabecera, total = await _rango(0, _PROBE_BYTES)
    columnas = next(csv.reader([cabecera.split(b"\n")[0].decode().strip()]))

    # Lines that start after `bajo` are still before Ecuador's.
    bajo, alto = 0, total
    while alto - bajo > 65536:
        medio = (bajo + alto) // 2
        trozo, _ = await _rango(medio, _PROBE_BYTES)
        if trozo.split(b"\n")[1][:3] < b"ECU":
            bajo = medio
        else:
            alto = medio

    bloque, _ = await _rango(bajo, _BLOCK_BYTES)
    lineas = bloque.split(b"\n")[1:]
    propias = [linea.decode() for linea in lineas if linea.startswith(b"ECU,")]
    completo = bajo + len(bloque) >= total or any(linea[:3] > b"ECU" for linea in lineas)
    if not propias or not completo:
        raise ValueError("No se pudo leer completo el bloque de Ecuador del CSV del Banco Mundial.")

    cantones: dict[str, list[dict[str, Any]]] = {}
    for fila in csv.DictReader(propias, fieldnames=columnas):
        if codigo := codigo_canton(fila["NAM_1"], fila["NAM_2"]):
            cantones.setdefault(codigo, []).append(
                {
                    "anio": int(fila["year"]),
                    "suma": _numero(fila["ntl_sum"]),
                    "media_por_pixel": _numero(fila["ntl_mean"]),
                    "sin_quema_5km": _numero(fila["ntl_nogf_5km_sum"]),
                    "sin_quema_10km": _numero(fila["ntl_nogf_10km_sum"]),
                    "pct_pixeles_buenos": _numero(fila["ntl_quality_prop_0_good"], 100),
                }
            )
    for filas in cantones.values():
        filas.sort(key=lambda f: f["anio"])
    return cantones


async def _tabla() -> dict[str, list[dict[str, Any]]]:
    tabla = _cache.get("ecu")
    if tabla is None:
        try:
            tabla = await _leer()
        except Exception as exc:
            tabla = _cache.serve_stale("ecu", exc)
            if tabla is None:
                raise
        else:
            _cache.set("ecu", tabla)
    return tabla


def _ordenar(tabla: dict[str, list[dict[str, Any]]], anio: int) -> list[dict[str, Any]]:
    """Cantons of one year, brightest first."""
    filas = [
        {"codigo": codigo, **fila}
        for codigo, serie in tabla.items()
        for fila in serie
        if fila["anio"] == anio and fila["suma"] is not None
    ]
    return sorted(filas, key=lambda f: f["suma"], reverse=True)


async def luces_nocturnas(canton: dict[str, Any]) -> dict[str, Any]:
    """The ficha section: one canton's annual series and its place each year."""
    tabla = await _tabla()
    serie = tabla.get(canton["codigo"])
    if not serie:
        return {
            "estado": "sin_dato",
            **_BASE,
            "detalle": "El Banco Mundial no publica este cantón por separado.",
        }
    puestos = {
        fila["anio"]: puesto
        for fila_anio in serie
        for puesto, fila in enumerate(_ordenar(tabla, fila_anio["anio"]), 1)
        if fila["codigo"] == canton["codigo"]
    }
    return {
        "estado": "ok",
        **_BASE,
        "periodo": f"{serie[0]['anio']} a {serie[-1]['anio']}",
        "cantones_comparados": len(tabla),
        "por_anio": [{**fila, "puesto": puestos.get(fila["anio"])} for fila in serie],
        "nota": _NOTA,
    }


async def ranking_luces(anio: int | None = None) -> dict[str, Any]:
    """All cantons of one year (the latest by default), brightest first."""
    tabla = await _tabla()
    anios = sorted({fila["anio"] for serie in tabla.values() for fila in serie})
    anio = anio or anios[-1]
    if anio not in anios:
        raise ValueError(f"Hay luces nocturnas de {anios[0]} a {anios[-1]}, no de {anio}.")
    nombres = {c["codigo"]: c for c in list_cantones()}
    return {
        **_BASE,
        "periodo": str(anio),
        "ranking": [
            {
                "puesto": puesto,
                "nombre": nombres[fila["codigo"]]["nombre"],
                "provincia": nombres[fila["codigo"]]["provincia"],
                **fila,
            }
            for puesto, fila in enumerate(_ordenar(tabla, anio), 1)
        ],
        "nota": _NOTA,
    }
