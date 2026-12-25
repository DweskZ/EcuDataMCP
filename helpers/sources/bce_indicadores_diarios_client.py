"""Client for a family of daily/monthly "indicador" widgets published by
BCE outside both BCEData and IEM (`contenido.bce.fin.ec`, the same host
already used for those two, but a separate, undocumented corner of it).

Found 2026-08-31 after being asked to cover Riesgo País specifically:
BCEData only had it as a monthly end-of-period aggregate, for something
BCE itself republishes on every business day. Several pages of
`contenido.bce.fin.ec` (estadisticas-de-publicaciones-generales,
estadisticas-del-sector-medios-y-sistemas-de-pagos,
estadisticas-del-sector-real, estadisticas-del-sector-externo-d) embed a
Highcharts widget per indicator (`data-dd-title="Riesgo País"` etc.),
each widget's own HTML page (`.../indicadores/{Nombre}.html`) declaring a
JS variable naming a plain JSON file with the actual data -- no API key,
no session, confirmed with a bare download. Several widgets share one
file (e.g. Riesgo País and Precio del Oro both live in
datos_formulario.json).

Each JSON file is a flat array of rows shaped like:
    {"Indicador": "Riesgo País", "Código Variable Dinámica": "val_ind_0003",
     "Fecha": "2026-08-28", "Carga": "2026-08-29", "Periodicidad": "D",
     "Valor": "438", "Medida": "Puntos Básicos", "Segmento": "..."}
...except datos_ipc.json (Inflación), which has no "Valor" field at all --
just three parallel series "Mensual"/"Anual"/"Acumulada" (confirmed
against the indicator's own widget, which charts all three, not one
"the" value). get_indicador_diario handles both shapes: one value field
comes back as {"fecha", "valor"}; anything else comes back as
{"fecha", "valores": {...}} with every non-metadata field included,
rather than assuming "Valor" and silently returning None where it
doesn't exist.

"Código Variable Dinámica" is only unique WITHIN one file, not across
files (val_ind_0001 means "Precio Petróleo (WTI)" in datos_diarios.json
but "Sistema de Pagos Interbancarios" in datos_pagos.json) -- so the
catalog here is discovered from each file's own rows (Indicador/
Periodicidad/Medida/date range), not a hardcoded name-to-code mapping.
Genuinely daily series confirmed live: Riesgo País (2004-present),
Precio del Oro (1999-present), Petróleo WTI, Índice Dow Jones, Tasa SOFR,
Tasa LIBOR (discontinued 2024), sovereign bonds Ecuador 2030/2035/2040,
and Producción Petrolera Nacional. The rest (sistemas de pago, inflación,
desempleo, PIB, confianza del consumidor) are monthly/quarterly/annual
and likely duplicate BCEData, but come from a single clean file here.

2026-09-02: swept the rest of the "Estadísticas" mega-menu (only 4 of 7
top-level sections had been checked before). Two sections not checked at
all (estadisticas-del-sector-monetario-d-2, estadisticas-del-sector-
fiscal) turned out to have the widget too, plus estadisticas-del-sector-
externo-d -- already "checked" -- had 7 more widgets on it that the
original pass missed by only following ones that shared a file with
already-known indicators. 4 new files:
  - datos.json ("view_ind_monetario"): Reservas Internacionales, Liquidez
    Total M2, Crédito al Sector Privado (empresas y hogares), Captaciones
    OSD (Total), Tasa Activa/Pasiva Referencial -- monthly,
    2000/2003/2015-present.
  - datos_fiscales.json ("view_ind_fiscales"): Total Ingresos SPNF, Total
    Erogaciones SPNF, Resultado Global SPNF (% del PIB), Saldo Deuda
    Pública Interna -- monthly, 2000-present.
  - datos_bpa.json ("view_ind_externo_bpa"): Cuenta Corriente, Remesas de
    Trabajadores Recibidas (both quarterly, 2016-present), Índice Tipo de
    Cambio Efectivo Real (monthly, 1995-present).
  - datos_cxt.json ("view_ind_externo_cxt"): Saldo Balanza Comercial,
    Balanza Comercial no Petrolera, Exportaciones de Bienes, Importaciones
    de Bienes -- monthly, 1990-present. Uses "Código Variable Dinámica"
    like the original 9 files, not "id_serie".
Verified complete: contenido.bce.fin.ec's own homepage aggregates every
section's widgets in one place (40 distinct `data-dd-title` values as of
this sweep) -- every one of the 40 now resolves to a file in _ARCHIVOS.

Series can run into the thousands of rows (Riesgo País: 7369+) --
get_indicador_diario never returns the full series, only a bounded
window (most recent N observations, or an explicit date range), plus the
series' full date range as metadata so an agent knows what it's not
seeing.
"""

from __future__ import annotations

import asyncio
import json
import logging
from typing import Any

from helpers.cache import TtlCache
from helpers.csv_reader import download_bytes
from helpers.logging import MAIN_LOGGER_NAME

logger = logging.getLogger(MAIN_LOGGER_NAME)

_BASE = "https://contenido.bce.fin.ec/wp-content/uploads/ESTADISTICAS-ECONOMICAS/indicadores"

# Every file found live sharing this widget infrastructure. Order matters
# only for list_indicadores' output order (grouped by file).
#
# datos.json, datos_fiscales.json, and datos_bpa.json (found 2026-09-02,
# see module docstring) are a newer generation of this same widget: same
# per-indicator HTML page pointing at a plain JSON file, but the JSON rows
# use "id_serie" (an int) instead of "Código Variable Dinámica", and add a
# "Grupo" field. datos_cxt.json (also found 2026-09-02) uses the original
# "Código Variable Dinámica" shape. See _codigo() below for how both
# shapes are read through one interface.
_ARCHIVOS: list[str] = [
    "datos_formulario.json",
    "datos_diarios.json",
    "datos_bonos_soberanos.json",
    "datos_pagos.json",
    "datos_ipc.json",
    "datos_hid.json",
    "datos_tes.json",
    "datos_icc.json",
    "datos_cna.json",
    "datos.json",
    "datos_fiscales.json",
    "datos_bpa.json",
    "datos_cxt.json",
]
_ARCHIVOS_SET = set(_ARCHIVOS)

_MAX_VENTANA = 366  # a year of daily data -- keeps responses agent-sized

# Every non-value field seen across all 9 files -- used to find the actual
# value column(s) generically instead of assuming every file uses "Valor".
# datos_ipc.json (Inflación) doesn't: it has no "Valor" at all, only three
# parallel series "Mensual"/"Anual"/"Acumulada" (confirmed against the
# indicator's own widget JS, which charts all three as separate lines --
# there's no single "the" value to pick). Blindly reading row["Valor"]
# there silently returned None for every single observation; caught by
# checking this file's actual field set instead of trusting the 8-file
# pattern to hold universally.
_METADATA_FIELDS = {
    "Indicador",
    "Código Variable Dinámica",
    "Fecha",
    "Carga",
    "Periodicidad",
    "Medida",
    "Segmento",
    "Estado",
    "Sector",
    "Grupo",
    "id_serie",
}


def _codigo(row: dict[str, Any]) -> str:
    """Row-level series identifier. "Código Variable Dinámica" in the
    original 9 files; "id_serie" (an int) in datos.json/datos_fiscales.json,
    which have no "Código Variable Dinámica" field at all. Normalized to
    str so callers never need to know which key a given file uses."""
    codigo = row.get("Código Variable Dinámica")
    if codigo is not None:
        return codigo
    return str(row.get("id_serie"))


def _datapoint(row: dict[str, Any]) -> dict[str, Any]:
    # datos_tes.json pads its figures with spaces ("        2.77").
    valores = {
        k: v.strip() if isinstance(v, str) else v
        for k, v in row.items()
        if k not in _METADATA_FIELDS
    }
    if list(valores.keys()) == ["Valor"]:
        return {"fecha": row["Fecha"], "valor": valores["Valor"]}
    return {"fecha": row["Fecha"], "valores": valores}


def _fechas_en_conflicto(
    matching: list[dict[str, Any]], ventana: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """Dates of the window for which the BCE publishes different values.

    Seen live in datos.json/9999 (2024-11-30: 10950.01 and 55523.44).  Nothing
    in the file says which is right, so every value is listed, none dropped.
    """
    por_fecha: dict[str, list[Any]] = {}
    for row in matching:
        punto = _datapoint(row)
        valor = punto.get("valor", punto.get("valores"))
        valores = por_fecha.setdefault(row["Fecha"], [])
        if valor not in valores:
            valores.append(valor)
    en_ventana = dict.fromkeys(row["Fecha"] for row in ventana)
    return [{"fecha": f, "valores": por_fecha[f]} for f in en_ventana if len(por_fecha[f]) > 1]


# Files change at most once a day (some less often); cache accordingly.
_files_cache = TtlCache(ttl_seconds=21600.0, max_entries=len(_ARCHIVOS))
# One lock per file, so a file that times out does not hold up the others.
_fetch_locks = {archivo: asyncio.Lock() for archivo in _ARCHIVOS}


async def _get_archivo(archivo: str) -> list[dict[str, Any]]:
    if archivo not in _ARCHIVOS_SET:
        raise ValueError(f"Archivo '{archivo}' no reconocido. Válidos: {', '.join(_ARCHIVOS)}")

    cached = _files_cache.get(archivo)
    if cached is not None:
        return cached

    async with _fetch_locks[archivo]:
        cached = _files_cache.get(archivo)
        if cached is not None:
            return cached

        logger.info("Descargando archivo de indicadores BCE: %s", archivo)
        content, truncated = await download_bytes(f"{_BASE}/{archivo}")
        if truncated:
            raise ValueError(f"El archivo {archivo} superó el límite de descarga.")
        data = json.loads(content.decode("utf-8"))
        # The top-level key varies by file (view_ind_formulario,
        # view_ind_generales, view_ind_pagos) -- there is always exactly
        # one, so take it positionally instead of hardcoding every name.
        rows = next(iter(data.values())) if data else []
        if rows:
            _files_cache.set(archivo, rows)
        return rows


def list_archivos() -> list[str]:
    """The fixed set of known indicator files."""
    return list(_ARCHIVOS)


async def list_indicadores() -> dict[str, Any]:
    """Every indicator found across all known files, discovered from the
    data itself (name, periodicity, unit, full date range, row count) --
    not a hardcoded catalog, since a code's meaning depends on which file
    it came from. `archivos_no_leidos` names the files that failed, whose
    indicators are missing from `catalogo`; if every file fails, it raises."""
    en_paralelo = asyncio.Semaphore(4)  # gentle with the BCE's server

    async def leer(archivo: str) -> list[dict[str, Any]]:
        async with en_paralelo:
            return await _get_archivo(archivo)

    results = await asyncio.gather(*(leer(a) for a in _ARCHIVOS), return_exceptions=True)

    catalog: list[dict[str, Any]] = []
    no_leidos: list[str] = []
    for archivo, rows_or_exc in zip(_ARCHIVOS, results):
        if isinstance(rows_or_exc, BaseException):
            logger.warning("No se pudo leer %s: %s", archivo, rows_or_exc)
            no_leidos.append(archivo)
            continue
        by_codigo: dict[str, dict[str, Any]] = {}
        for r in rows_or_exc:
            codigo = _codigo(r)
            fecha = r.get("Fecha")
            entry = by_codigo.get(codigo)
            if entry is None:
                by_codigo[codigo] = {
                    "archivo": archivo,
                    "codigo": codigo,
                    "indicador": r.get("Indicador"),
                    "periodicidad": r.get("Periodicidad"),
                    "unidad": r.get("Medida"),
                    "fecha_desde": fecha,
                    "fecha_hasta": fecha,
                    "n_datos": 1,
                }
            else:
                # A row without "Fecha" (seen live 2026-10-17) still counts
                # as data but cannot widen the date range: min()/max() would
                # raise comparing str with None.
                if fecha is not None:
                    desde, hasta = entry["fecha_desde"], entry["fecha_hasta"]
                    entry["fecha_desde"] = fecha if desde is None else min(desde, fecha)
                    entry["fecha_hasta"] = fecha if hasta is None else max(hasta, fecha)
                entry["n_datos"] += 1
        catalog.extend(by_codigo.values())
    if len(no_leidos) == len(_ARCHIVOS):
        raise ValueError(
            "contenido.bce.fin.ec no entregó ninguno de sus archivos de indicadores; "
            "reintenta en unos minutos."
        )
    return {"total": len(catalog), "catalogo": catalog, "archivos_no_leidos": no_leidos}


async def get_indicador_diario(
    archivo: str,
    codigo: str,
    ultimos_n: int = 30,
    desde: str | None = None,
    hasta: str | None = None,
) -> dict[str, Any]:
    """
    Fetch one indicator's time series, bounded to a window -- either the
    most recent N observations or an explicit [desde, hasta] date range.

    Args:
        archivo: A file name from list_archivos().
        codigo: A "Código Variable Dinámica" from list_indicadores() for
            that same archivo (codes are only unique within one file).
        ultimos_n: Most recent N observations to return when desde/hasta
            are not given. Capped at 366 (a year of daily data).
        desde: Optional start date (YYYY-MM-DD, inclusive).
        hasta: Optional end date (YYYY-MM-DD, inclusive).

    Rows the BCE publishes without "Fecha" cannot be placed in time: they are
    left out of the series and counted in filas_sin_fecha.
    """
    rows = await _get_archivo(archivo)
    matching = [r for r in rows if _codigo(r) == codigo]
    if not matching:
        raise ValueError(
            f"Código '{codigo}' no encontrado en '{archivo}'. "
            "Usa list_catalogo(fuente='bce_diarios') para ver los códigos válidos."
        )
    total = len(matching)
    matching = [r for r in matching if r.get("Fecha")]
    if not matching:
        raise ValueError(
            f"El BCE publica '{codigo}' en '{archivo}' sin fecha en ninguna de sus {total} "
            "fila(s); no se puede armar la serie."
        )
    matching.sort(key=lambda r: r["Fecha"])

    truncado = False
    observaciones_en_rango: int | None = None
    if desde or hasta:
        ventana = [
            r
            for r in matching
            if (not desde or r["Fecha"] >= desde) and (not hasta or r["Fecha"] <= hasta)
        ]
        observaciones_en_rango = len(ventana)
        # The range is cut to its most recent _MAX_VENTANA rows; say so, or a
        # 3-year window silently comes back as one year.
        if len(ventana) > _MAX_VENTANA:
            truncado = True
            ventana = ventana[-_MAX_VENTANA:]
    else:
        n = max(1, min(ultimos_n, _MAX_VENTANA))
        ventana = matching[-n:]

    first, last = matching[0], matching[-1]
    return {
        "archivo": archivo,
        "codigo": codigo,
        "indicador": first.get("Indicador"),
        "periodicidad": first.get("Periodicidad"),
        "unidad": first.get("Medida"),
        "rango_completo": {
            "desde": first["Fecha"],
            "hasta": last["Fecha"],
            "n_datos": len(matching),
        },
        "observaciones_en_rango": observaciones_en_rango,
        "truncado": truncado,
        "filas_sin_fecha": total - len(matching),
        "fechas_en_conflicto": _fechas_en_conflicto(matching, ventana),
        "datos": [_datapoint(r) for r in ventana],
    }
