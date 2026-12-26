"""Observatorio Judicial (Fundación Ciudadanía y Desarrollo): historical justice data.

observatoriojudicial.ec has a "Datos Abiertos" page
(/datos-abiertos-observatorio-judicial) with a JSON API, checked 2026-12-15
(robots.txt allows everything). Its metadata date is 2019-10-23 and nothing
has been added since, so this is a historical snapshot, not a live series.
Licence CC0. The metadata's `fuente_general` is a placeholder ("Sample
content for validation testing"); the figures come from the Consejo de la
Judicatura and the Corte Nacional de Justicia, per the observatory.

Datasets (`json-numeros-accesibilidad` repeats `json-accesibilidad-
edificaciones` and is left out):

- movimiento_causas: cases received, resolved and pending per chamber of the
  Corte Nacional de Justicia, 2012-2019.
- destituciones: dismissals of judges and judicial staff by province and
  year, 2009-2019, with the ground (320 rows, 1,625 dismissals).
- consultorios: 71 free legal-aid clinics (universities and others) with
  province, canton, lead lawyers and cases taken in 2019.
- accesibilidad: 12 accessibility criteria in 569 judicial buildings, 2015.
- servidores: Consejo de la Judicatura staff, jurisdictional and
  administrative, 2019.
"""

from __future__ import annotations

import json
from typing import Any, Literal

from helpers.cache import TtlCache
from helpers.download import download_bytes
from helpers.text_utils import strip_accents

SITE = "https://observatoriojudicial.ec"
FUENTE = "Observatorio Judicial, Fundación Ciudadanía y Desarrollo (FCD)"

Dataset = Literal[
    "movimiento_causas", "destituciones", "consultorios", "accesibilidad", "servidores"
]
DATASETS: dict[str, tuple[str, str, str]] = {
    "movimiento_causas": (
        "json-movimientos-causas-consolidado",
        "datosMovimientoCausas",
        "Causas recibidas, resueltas y pendientes por sala de la Corte Nacional de Justicia, 2012-2019",
    ),
    "destituciones": (
        "json-destituciones-jueces-servidores",
        "datosDestitucionesJuecesServidores",
        "Destituciones de jueces y servidores judiciales por provincia, año y causal, 2009-2019",
    ),
    "consultorios": (
        "json-consultorios-nivel-nacional",
        "datosConsultoriosNacionales",
        "Consultorios jurídicos gratuitos: provincia, cantón, abogados y patrocinios de 2019",
    ),
    "accesibilidad": (
        "json-accesibilidad-edificaciones",
        "datosAccesibilidadEdificaciones",
        "Edificios judiciales que cumplen y no cumplen 12 parámetros de accesibilidad, 2015",
    ),
    "servidores": (
        "json-servidores",
        "datosServidoresConsejoJudicatura",
        "Servidores del Consejo de la Judicatura, jurisdiccionales y administrativos, 2019",
    ),
}
_DROP = {"id", "created_at", "updated_at", "deleted_at", "provincia_id", "organizacion_id"}
_CON_PROVINCIA = ("destituciones", "consultorios")
_YEAR_KEYS = ("anio_tasa_causa", "anio_destitucion_judicial", "anio", "anio_rubro")

_cache = TtlCache(ttl_seconds=86400.0, max_entries=8, persist="observatorio_judicial")


def clean_rows(rows: list[dict[str, Any]], dataset: str) -> list[dict[str, Any]]:
    out = []
    for row in rows:
        clean = {k: v for k, v in row.items() if k not in _DROP}
        if dataset == "consultorios":
            clean["patrocinios"] = {
                str(p.get("anio")): p.get("total_patrocinios") for p in row.get("patrocinios") or []
            }
        if "sala_contencioso_administraivo" in clean:  # the API's typo
            clean["sala_contencioso_administrativo"] = clean.pop("sala_contencioso_administraivo")
        out.append(clean)
    return out


async def _rows(dataset: str) -> list[dict[str, Any]]:
    cached = _cache.get(dataset)
    if cached is not None:
        return cached
    endpoint, key, _ = DATASETS[dataset]
    try:
        raw, _ = await download_bytes(f"{SITE}/api/{endpoint}")
        data = json.loads(raw.decode("utf-8", errors="replace"))
        filas = data.get(key) if isinstance(data, dict) else None
        if filas is None:
            raise ValueError(f"La API de {SITE} no respondió el dataset '{dataset}'.")
        rows = clean_rows(filas, dataset)
    except Exception as exc:
        stale = _cache.serve_stale(dataset, exc)
        if stale is None:
            raise
        return stale
    _cache.set(dataset, rows)
    return rows


def _year(row: dict[str, Any]) -> Any:
    return next((row[k] for k in _YEAR_KEYS if k in row), None)


async def get_dataset(
    dataset: str = "", provincia: str = "", anio: int | None = None
) -> dict[str, Any]:
    base = {
        "source": FUENTE,
        "url_fuente": f"{SITE}/datos-abiertos-observatorio-judicial",
        "licencia": "CC0",
        "notas": [
            "Instantánea histórica: la fuente no se actualiza desde octubre de 2019.",
            (
                "Datos compilados por FCD a partir del Consejo de la Judicatura y la Corte Nacional; "
                "la fuente primaria son esas instituciones."
            ),
        ],
    }
    if not dataset.strip():
        return {
            **base,
            "fuente": "observatoriojudicial.ec",
            "total": len(DATASETS),
            "datasets": [
                {"dataset": k, "descripcion": v[2], "url": f"{SITE}/api/{v[0]}"}
                for k, v in DATASETS.items()
            ],
        }
    key = dataset.strip().lower()
    if key not in DATASETS:
        raise ValueError(f"Dataset '{dataset}' no existe. Usa: {', '.join(DATASETS)}.")
    # These filters would match no row and read as "there are no data".
    if provincia.strip() and key not in _CON_PROVINCIA:
        raise ValueError(
            f"El dataset '{key}' no tiene provincia. 'provincia' solo filtra: "
            f"{', '.join(_CON_PROVINCIA)}."
        )
    if anio is not None and key == "consultorios":
        raise ValueError(
            "El dataset 'consultorios' no se filtra por año: consúltalo sin 'anio'; las causas "
            "patrocinadas en 2019 vienen en el campo 'patrocinios' de cada consultorio."
        )
    rows = await _rows(key)
    p = strip_accents(provincia).strip()
    filas = [
        r
        for r in rows
        if (not p or p in strip_accents(str(r.get("provincia") or "")))
        and (anio is None or _year(r) == anio)
    ]
    resumen: dict[str, Any] = {}
    if key == "destituciones":
        resumen["total_destituciones"] = sum(
            r.get("numero_destitucion_judicial") or 0 for r in filas
        )
    return {
        **base,
        "dataset": key,
        "descripcion": DATASETS[key][2],
        "url_api": f"{SITE}/api/{DATASETS[key][0]}",
        "total": len(filas),
        **resumen,
        "filas": filas,
    }
