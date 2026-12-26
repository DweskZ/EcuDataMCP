"""Offline geographic reference data (INEC DPA provinces, cantons, parroquias)."""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

from helpers.text_utils import strip_accents as _strip

_DATA_DIR = Path(__file__).resolve().parent / "data"
_PROVINCIAS_PATH = _DATA_DIR / "provincias.json"
_CANTONES_PATH = _DATA_DIR / "cantones.json"
_PARROQUIAS_PATH = _DATA_DIR / "parroquias.json"
_PARROQUIAS_URBANAS_PATH = _DATA_DIR / "parroquias_urbanas.json"
_CENTROIDES_PATH = _DATA_DIR / "cantones_centroides.json"

# Year of the INEC classifier (CODIFICACIÓN_2026.xlsx, sheet PARROQUIAS) that
# parroquias_urbanas.json was built from.
CLASIFICADOR_ANIO = 2026

# `poblacion` is the TOTPOP field of the ArcGIS layer scripts/fetch_cantones.py
# reads. The layer's own description says it is total population "hasta el año
# 2021" joined from ArcGIS Living Atlas (Esri), over canton limits of 2012, so
# it is not an INEC census count. Sevilla Don Bosco is not in that layer.
POBLACION_NOTA = (
    "`poblacion` no es un censo del INEC: es la población total hasta 2021 de ArcGIS Living "
    "Atlas (Esri), tomada de la capa Cantones_del_Ecuador, con límites cantonales de 2012 "
    "(Morona aún incluye Sevilla Don Bosco). La cifra de Sevilla Don Bosco (1413) no viene de "
    "esa capa y su año y fuente se desconocen. Para cifras oficiales usa el censo del INEC."
)
_SIN_FUENTE_POBLACION = "1413"


@lru_cache(maxsize=1)
def list_provincias() -> list[dict[str, Any]]:
    with _PROVINCIAS_PATH.open(encoding="utf-8") as fh:
        return list(json.load(fh))


@lru_cache(maxsize=1)
def list_cantones() -> list[dict[str, Any]]:
    with _CANTONES_PATH.open(encoding="utf-8") as fh:
        return list(json.load(fh))


@lru_cache(maxsize=1)
def _list_centroides() -> dict[str, dict[str, float]]:
    with _CENTROIDES_PATH.open(encoding="utf-8") as fh:
        return dict(json.load(fh))


def canton_centroide(codigo: str) -> dict[str, float] | None:
    """Latitude and longitude of a canton's polygon centroid (WGS84), by INEC code.

    Built by scripts/fetch_canton_centroides.py. It is the geometric centre of
    the canton, not its seat, so it can sit in the sea for a canton with a
    coastline or islands. Sevilla Don Bosco (1413) and Juval (9006) have
    none.
    """
    return _list_centroides().get(codigo)


@lru_cache(maxsize=1)
def list_parroquias() -> list[dict[str, Any]]:
    with _PARROQUIAS_PATH.open(encoding="utf-8") as fh:
        return list(json.load(fh))


@lru_cache(maxsize=1)
def list_parroquias_urbanas() -> list[dict[str, Any]]:
    """Urban parishes (DPA_PARURB), each mapped to its head parish (DPA_PARROQ).

    Death, police and ECU 911 records name these (e.g. Tarqui 090112), while
    the head-parish list only has the city's head parish (Guayaquil 090150).
    """
    with _PARROQUIAS_URBANAS_PATH.open(encoding="utf-8") as fh:
        rows = json.load(fh)
    return [
        {
            "codigo_parroquia_urbana": r["codigo"],
            "nombre": r["nombre"],
            "codigo": r["parroquia_codigo"],
            "parroquia": r["parroquia"],
            "canton_codigo": r["canton_codigo"],
            "canton": r["canton"],
            "provincia_codigo": r["provincia_codigo"],
            "provincia": r["provincia"],
            "clasificador_anio": CLASIFICADOR_ANIO,
        }
        for r in rows
    ]


def _matches_filter(value: str, nombre: str, codigo: str) -> bool:
    """Match a provincia/canton filter by name substring or by exact code.

    An all-digit filter is compared to the zero-padded code, never as a
    substring: "1" would otherwise match provinces 01, 10-19 and 21 alike.
    `value` is already accent-stripped/lowercased.
    """
    if value.isdigit():
        return value.zfill(len(codigo)) == codigo
    return value in _strip(f"{nombre} {codigo}")


def _matches_query(q: str, codigo: str, *nombres: str) -> bool:
    """Match free text against a code and names; `q` is already accent-stripped.

    A number is an INEC code, compared from its start: "09" is Guayas with its
    cantons and parishes, not 0109 or 0609. Codes have an even length, so an
    odd one lost its leading zero ("901" is 0901). In names it must be a whole
    word ("24 de Mayo").
    """
    if q.isdigit():
        return codigo.startswith(q.zfill(len(q) + len(q) % 2)) or any(
            q in _strip(n).split() for n in nombres
        )
    return any(q in _strip(texto) for texto in (codigo, *nombres))


def poblacion_etiqueta(codigo: str) -> str:
    """What a canton's `poblacion` is, short enough to sit next to the number."""
    return "año y fuente desconocidos" if codigo == _SIN_FUENTE_POBLACION else "Esri, hasta 2021"


def find_provincias(
    query: str = "", region: str = "", provincia: str = "", canton: str = ""
) -> list[dict[str, Any]]:
    """Provinces by name, code or capital; `canton` keeps those that have such a canton."""
    items = list_provincias()
    q = _strip(query)
    pr = _strip(provincia)
    con_canton = (
        {c["provincia_codigo"] for c in find_cantones(canton=canton)} if _strip(canton) else None
    )
    r = _strip(region)
    out: list[dict[str, Any]] = []
    for p in items:
        if r and r not in _strip(p.get("region", "")):
            continue
        if pr and not _matches_filter(pr, p.get("nombre", ""), p.get("codigo", "")):
            continue
        if con_canton is not None and p.get("codigo") not in con_canton:
            continue
        if not q or _matches_query(
            q, p.get("codigo", ""), p.get("nombre", ""), p.get("capital", "")
        ):
            out.append(p)
    return out


def find_cantones(
    query: str = "",
    provincia: str = "",
    region: str = "",
    canton: str = "",
) -> list[dict[str, Any]]:
    items = list_cantones()
    q = _strip(query)
    cn = _strip(canton)
    p = _strip(provincia)
    r = _strip(region)
    out: list[dict[str, Any]] = []
    for c in items:
        if r and r not in _strip(c.get("region", "")):
            continue
        if p and not _matches_filter(p, c.get("provincia", ""), c.get("provincia_codigo", "")):
            continue
        if cn and not _matches_filter(cn, c.get("nombre", ""), c.get("codigo", "")):
            continue
        if not q or _matches_query(
            q, c.get("codigo", ""), c.get("nombre", ""), c.get("provincia", "")
        ):
            out.append(c)
    return out


def find_parroquias(
    query: str = "",
    canton: str = "",
    provincia: str = "",
) -> list[dict[str, Any]]:
    items = list_parroquias()
    q = _strip(query)
    c = _strip(canton)
    p = _strip(provincia)
    out: list[dict[str, Any]] = []
    for row in items:
        if p and not _matches_filter(p, row.get("provincia", ""), row.get("provincia_codigo", "")):
            continue
        if c and not _matches_filter(c, row.get("canton", ""), row.get("canton_codigo", "")):
            continue
        if not q or _matches_query(
            q,
            row.get("codigo", ""),
            row.get("nombre", ""),
            row.get("canton", ""),
            row.get("provincia", ""),
        ):
            out.append(row)
    return out


def find_parroquias_urbanas(
    query: str = "",
    canton: str = "",
    provincia: str = "",
) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    q = _strip(query)
    c = _strip(canton)
    p = _strip(provincia)
    for row in list_parroquias_urbanas():
        if p and not _matches_filter(p, row["provincia"], row["provincia_codigo"]):
            continue
        if c and not _matches_filter(c, row["canton"], row["canton_codigo"]):
            continue
        if not q or _matches_query(
            q,
            row["codigo_parroquia_urbana"],
            row["nombre"],
            row["parroquia"],
            row["canton"],
            row["provincia"],
        ):
            out.append(row)
    return out
