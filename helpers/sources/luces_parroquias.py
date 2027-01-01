"""Night lights by parish: a figure derived here, not one the World Bank publishes.

helpers/data/luces_parroquias.json (years) and luces_parroquias_mensual.json
(months) hold it, built pixel by pixel from the
monthly VIIRS composites of Light Every Night (about 460 m) over INEC's parish
polygons; luces_parroquias_build.py is the recipe. It is bundled because one
parish's 13 years would take minutes to read live.

Checked on 2027-01-01 by adding parishes up to their 221 cantons against the
Black Marble canton series: rank correlation 0.97-0.99 in every year, 0.85 for
2012-2024 growth, but only 0.3 for one year's change to the next. The floor of
0.5 nW on a pixel's year was picked in that comparison (without it the
sensor's background gave Amazon cantons up to 30 times Black Marble's sum).
The source also steps up in 2023: bright urban pixels read about 50 % higher
than in 2016-2022, on both satellites, which Black Marble does not show.

Months against Black Marble's canton months (156 of them): median rank
correlation across cantons 0.91 (worst 0.41), but only 0.47 over time within a
canton, so a single parish month says little.
"""

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

from helpers.sources.luces_parroquias_build import (
    BUCKET,
    LIMITES_URL,
    SALIDA,
    SALIDA_MENSUAL,
    UMBRAL,
)

_ARCHIVO: Path = SALIDA
_ARCHIVO_MENSUAL: Path = SALIDA_MENSUAL
_NOTA_MENSUAL = (
    "Suma de los píxeles observados sin nubes en el mes, bajo el mismo umbral; sin la mediana "
    "anual, incluye luces pasajeras. `cobertura_pct` es la parte de la parroquia observada: "
    "si es baja, la suma queda corta. Los meses sueltos son ruidosos: en el tiempo se parecen "
    "poco a la serie cantonal de Black Marble (correlación mediana 0,47)."
)
# First year of the source's new level.
_SALTO = 2023
_AVISO = (
    f"Desde {_SALTO} la fuente marca bastante más (un cambio suyo, que Black Marble no "
    "muestra): no compares su `suma` con años anteriores; usa `puesto` o `pct_del_canton`."
)
_BASE = {
    "fuente": (
        "Cálculo propio con Banco Mundial, Light Every Night (compuestos mensuales VIIRS) y "
        "límites parroquiales del INEC (OCHA COD-AB, edición 2017)"
    ),
    "url_fuente": "https://registry.opendata.aws/wb-light-every-night/",
    "url_archivo": BUCKET + "?list-type=2&prefix=composites/",
    "url_limites": LIMITES_URL,
    "unidad": "Suma de la radiancia VIIRS de los píxeles de la parroquia (nW/cm²/sr)",
}
_METODO = (
    "Cada píxel (~460 m) es de la parroquia que contiene su centro. Su valor del año es la "
    f"mediana de los meses sin nubes; bajo {UMBRAL} nW/cm²/sr cuenta como cero (ruido de "
    "fondo). Se suman los píxeles."
)
_NOTA = (
    "Sirve para comparar parroquias en un año y tendencias de varios años; el cambio de un año "
    "al siguiente es poco confiable. Cero significa luz bajo el umbral, no que no haya luz. "
    "Validado solo a nivel cantonal (no hay cifra oficial parroquial) y es otro producto que "
    "la serie cantonal (Black Marble): no compares sus cifras."
)


@lru_cache(maxsize=1)
def _tabla() -> dict[str, Any]:
    datos = json.loads(_ARCHIVO.read_text(encoding="utf-8"))
    # Per year: every parish's rank, and what each canton's parishes add up to.
    datos["puestos"], datos["cantones"] = [], []
    for i in range(len(datos["anios"])):
        sumas = {c: p["serie"][i][0] for c, p in datos["parroquias"].items()}
        orden = sorted((c for c in sumas if sumas[c] is not None), key=lambda c: -sumas[c])
        datos["puestos"].append({c: n for n, c in enumerate(orden, 1)})
        cantones: dict[str, float] = {}
        for c in orden:
            cantones[c[:4]] = cantones.get(c[:4], 0) + sumas[c]
        datos["cantones"].append(cantones)
    return datos


@lru_cache(maxsize=1)
def _mensual() -> dict[str, Any]:
    return json.loads(_ARCHIVO_MENSUAL.read_text(encoding="utf-8"))


def _meses(codigo: str, anio: int) -> dict[str, Any]:
    """The months of one year, the empty ones included and explained."""
    tabla = _mensual()
    propia = tabla["parroquias"][codigo]
    filas = {m: {"mes": m, "suma": None, "motivo": t} for m, t in tabla["sin_dato"].items()}
    for mes, suma, cobertura in zip(
        tabla["meses"], propia["suma"], propia["cobertura"], strict=True
    ):
        filas[mes] = {"mes": mes, "suma": suma, "cobertura_pct": cobertura}
        if suma is None:
            filas[mes]["motivo"] = "ningún píxel observado sin nubes"
    del_anio = [filas[m] for m in sorted(filas) if m.startswith(f"{anio}-")]
    if not del_anio:
        primero, ultimo = tabla["meses"][0], tabla["meses"][-1]
        raise ValueError(f"Hay meses de {primero} a {ultimo}, no de {anio}.")
    return {"anio": anio, "por_mes": del_anio, "nota": _NOTA_MENSUAL}


def luces_parroquia(parroquia: dict[str, Any], anio_mensual: int | None = None) -> dict[str, Any]:
    """The annual series of one parish (a row of helpers/data/parroquias.json).

    With `anio_mensual`, also the months of that year.
    """
    codigo = parroquia["codigo"]
    datos_parroquia = {k: parroquia[k] for k in ("codigo", "nombre", "canton", "provincia")}
    tabla = _tabla()
    propia = tabla["parroquias"].get(codigo)
    if propia is None:
        return {
            "estado": "sin_dato",
            **_BASE,
            "parroquia": datos_parroquia,
            "detalle": "La capa de límites no tiene esta parroquia.",
        }
    por_anio = []
    for i, anio in enumerate(tabla["anios"]):
        suma, con_luz, cobertura, meses = propia["serie"][i]
        if suma is None:
            continue
        canton = tabla["cantones"][i][codigo[:4]]
        compuestos = tabla["meses_con_compuesto"][str(anio)]
        parcial = {}
        if i == len(tabla["anios"]) - 1 and compuestos < 12:
            parcial["parcial"] = f"Año incompleto: solo {compuestos} meses, desde enero"
        por_anio.append(
            {
                "anio": anio,
                "suma": suma,
                "puesto": tabla["puestos"][i][codigo],
                "pct_del_canton": round(100 * suma / canton, 1) if canton else None,
                "pixeles_con_luz": con_luz,
                "cobertura_pct": cobertura,
                "meses_observados": meses,
                "meses_con_compuesto": compuestos,
            }
            | parcial
            | ({"aviso": _AVISO} if anio >= _SALTO else {})
        )
    resultado = {
        "estado": "ok",
        **_BASE,
        "parroquia": datos_parroquia,
        "periodo": f"{tabla['anios'][0]} a {tabla['anios'][-1]}",
        "calculado": tabla["generado"],
        "pixeles": propia["pixeles"],
        "parroquias_comparadas": len(tabla["puestos"][-1]),
        "por_anio": por_anio,
        "metodo": _METODO,
        "nota": _NOTA,
    }
    if anio_mensual is not None:
        resultado["mensual"] = _meses(codigo, anio_mensual)
    return resultado
