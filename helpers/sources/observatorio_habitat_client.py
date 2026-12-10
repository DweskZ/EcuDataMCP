"""Observatorio del Hábitat de Quito: indicator series for the DMQ and Ecuador.

geoquito.quito.gob.ec/observatorio_habitat publishes one small zip per
edition (`observatorio-indicadores-2025.zip`, 12 KB, checked 2026-12-10) with
a README and 15 CSVs, one series per indicator. Most come from the INEC's
ENEMDU household survey (2019 and 2021-2025; the 2020 survey is not usable),
and carry the standard error (`se_*`) and coefficient of variation (`cv_*`)
the Observatorio computes with the survey design. Quito is the cantón 1701, a
disaggregation of the Observatorio's own, not of the INEC; "urbano" and
"rural" are the survey's areas, not the DMQ parishes.

The page that links the zip is a JavaScript table, so the edition is a
constant here: when a new edition appears, change `_ZIP_URL` and the
metadata below.
"""

from __future__ import annotations

import csv
import io
import zipfile
from typing import Any

from helpers.cache import TtlCache
from helpers.download import download_bytes
from helpers.text_utils import strip_accents

_SITE = "https://geoquito.quito.gob.ec/observatorio_habitat"
_ZIP_URL = f"{_SITE}/data/downloads/observatorio-indicadores-2025.zip"
_MAX_ZIP_BYTES = 2_000_000
EDICION = "Anual 2025"

# code -> (name, unit, source). Names and units are the portal's own
# (data/indicators_real.js and the zip's README). IN_01 mixes a median in
# USD and the shares of households by income bracket, so its unit is per row.
INDICADORES: dict[str, tuple[str, str, str]] = {
    "DH_01": ("Déficit habitacional cuantitativo", "%", "ENEMDU"),
    "DH_02": ("Déficit habitacional cualitativo", "%", "ENEMDU"),
    "DH_03": ("Hacinamiento", "%", "ENEMDU"),
    "AT_01": ("Tenencia de la vivienda", "%", "ENEMDU"),
    "SB_01": ("Hogares con acceso a servicios básicos", "%", "ENEMDU"),
    "SB_02": ("Hogares con eliminación adecuada de excretas", "%", "ENEMDU"),
    "SB_03": ("Hogares con recolección de basura", "%", "ENEMDU"),
    "CT_01": ("Total de hogares", "hogares", "ENEMDU"),
    "CT_02": ("Total de población", "personas", "Proyecciones de población del INEC"),
    "IN_01": ("Ingreso mensual de los hogares", "USD de 2025 (mediana) y % por tramo", "ENEMDU"),
    "ED_01": ("Viviendas a construir por cada 10 mil habitantes", "viviendas", "ESED"),
    "ED_02": ("Superficie por vivienda nueva", "m²", "ESED"),
    "MU_01": ("Mancha urbana consolidada", "km²", "Observatorio del Hábitat"),
    "MU_02": ("Tasa de expansión urbana", "%", "Observatorio del Hábitat"),
    "EP_01": ("Cobertura verde en parques", "%", "Observatorio del Hábitat"),
}

_cache = TtlCache(ttl_seconds=21600.0, max_entries=1, persist="observatorio_habitat")


def ficha_url(codigo: str) -> str:
    return f"{_SITE}/fichas/{codigo}.pdf"


def _number(value: str) -> float | int | str | None:
    """A CSV cell as a number. An empty cell is None (not reported), never 0."""
    text = value.strip()
    if not text:
        return None
    try:
        number = float(text)
    except ValueError:
        return text
    return int(number) if number.is_integer() and "." not in text else number


def parse_zip(content: bytes) -> dict[str, dict[str, Any]]:
    """Each `csv/<CODE>.csv` of the zip as {columnas, filas}."""
    out: dict[str, dict[str, Any]] = {}
    with zipfile.ZipFile(io.BytesIO(content)) as archive:
        for name in archive.namelist():
            if not (name.startswith("csv/") and name.endswith(".csv")):
                continue
            codigo = name[4:-4].upper()
            text = archive.read(name).decode("utf-8-sig")
            reader = csv.DictReader(io.StringIO(text))
            columnas = list(reader.fieldnames or [])
            filas = [{k: _number(v or "") for k, v in row.items()} for row in reader]
            out[codigo] = {"columnas": columnas, "filas": filas}
    return out


async def _load() -> dict[str, dict[str, Any]]:
    cached = _cache.get("zip")
    if cached is not None:
        return cached
    content, _ = await download_bytes(_ZIP_URL, max_bytes=_MAX_ZIP_BYTES)
    parsed = parse_zip(content)
    _cache.set("zip", parsed)
    return parsed


def _describe(codigo: str, data: dict[str, Any]) -> dict[str, Any]:
    nombre, unidad, fuente = INDICADORES.get(codigo, (codigo, "", ""))
    anios = sorted({f["anio"] for f in data["filas"] if isinstance(f.get("anio"), int)})
    return {
        "codigo": codigo,
        "nombre": nombre,
        "unidad": unidad,
        "fuente_primaria": fuente,
        "anios": anios,
        "columnas": data["columnas"],
        "ficha_url": ficha_url(codigo),
    }


async def list_indicadores() -> dict[str, Any]:
    data = await _load()
    return {
        "fuente": "Observatorio del Hábitat de Quito",
        "edicion": EDICION,
        "url_fuente": f"{_SITE}/Descargas.html",
        "url_descarga": _ZIP_URL,
        "total": len(data),
        "indicadores": [_describe(code, data[code]) for code in sorted(data)],
    }


async def get_indicador(
    codigo: str,
    anio_desde: int | None = None,
    anio_hasta: int | None = None,
    categoria: str = "",
) -> dict[str, Any]:
    """One indicator's rows, optionally cut by year range and category.

    `categoria` is matched against `categoria_cod` and `categoria` without
    accents or case. Raises ValueError for an unknown code.
    """
    data = await _load()
    key = codigo.strip().upper()
    if key not in data:
        raise ValueError(f"Indicador '{codigo}' no existe. Disponibles: {', '.join(sorted(data))}.")
    serie = data[key]
    needle = strip_accents(categoria).lower().strip()
    filas = []
    for fila in serie["filas"]:
        anio = fila.get("anio")
        if isinstance(anio, int):
            if anio_desde is not None and anio < anio_desde:
                continue
            if anio_hasta is not None and anio > anio_hasta:
                continue
        if needle:
            haystack = strip_accents(f"{fila.get('categoria_cod', '')} {fila.get('categoria', '')}")
            if needle not in haystack.lower():
                continue
        filas.append(fila)
    return {
        **_describe(key, serie),
        "edicion": EDICION,
        "url_fuente": f"{_SITE}/Descargas.html",
        "total": len(filas),
        "filas": filas,
        "notas": [
            "Un valor vacío en el CSV se devuelve como null: no está publicado, no es 0.",
            (
                "quito es el cantón 1701 (DMQ), desagregación propia del Observatorio; "
                "quito_urbano y quito_rural son las áreas de la ENEMDU, no las parroquias."
            ),
            (
                "se_* es el error estándar y cv_* el coeficiente de variación (%), con el "
                "diseño muestral de la ENEMDU. No hay ENEMDU 2020."
            ),
        ],
    }
