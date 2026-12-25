"""Banderas rojas en contratación pública (Fundación Ciudadanía y Desarrollo).

contratostransparentes.ec, FCD's Observatorio de Contratación Pública, scores
each procedure of SERCOP's OCDS data (Plataforma de Contrataciones Abiertas)
with "Flagfetti", a rules engine by Datasketch adapted to Ecuadorian law
(github.com/datasketch/banderas-ecuador-back): about 20 indicators grouped in
four procedure-level categories, competitividad (`comp`), trazabilidad
(`traz`), transparencia (`trans`) and temporalidad (`temp`). Every score runs
from 0 to 1 and, per the site's methodology page, the closer to 1 the better:
a 0 or a low value is the red flag. A fifth category, confiabilidad, is
computed per buyer or supplier and is not in these files.

The "Descarga todas las banderas" section of /banderas-rojas offers one CSV
per year. Its code builds the link as
`s3.amazonaws.com/uploads.dskt.ch/fcd/banderas-rojas/<year>.csv`, except for
2024 and "Todos", which point to corporatetrails.com, a host that now
redirects elsewhere; the 2024 file is at the S3 address too. Checked
2026-12-15: 2015-2023 are 104-232 MB each, 2024 is 1.1 MB and covers only
2024-01-02 to 2024-03-06 (1,563 procedures); all were last modified on
2024-08-02, so the data stop there. The column dictionary is a public Google
Sheet linked from the same page.

Only the 2024 file fits under the server's download caps, so it is the only
one filtered here; for the others the tool returns the file's head as a
sample and points to get_download_script.
"""

from __future__ import annotations

import csv
import io
from datetime import UTC, datetime
from typing import Any

from helpers.cache import TtlCache
from helpers.download import download_bytes
from helpers.text_utils import strip_accents

SITE = "https://www.contratostransparentes.ec"
_S3 = "https://s3.amazonaws.com/uploads.dskt.ch/fcd/banderas-rojas"
DICCIONARIO_URL = (
    "https://docs.google.com/spreadsheets/d/17R_5TrYdQRKtcFyiMlH7sch4nBU9RS1isJWNx2ae7yg/edit"
)
FUENTE = "Observatorio de Contratación Pública (banderas rojas), Fundación Ciudadanía y Desarrollo"

# year -> size in bytes (HEAD on 2026-12-15; all last modified 2024-08-02).
ARCHIVOS: dict[int, int] = {
    2015: 187_657_258,
    2016: 181_058_521,
    2017: 217_750_724,
    2018: 232_044_105,
    2019: 178_665_902,
    2020: 104_259_710,
    2021: 110_183_378,
    2022: 138_615_455,
    2023: 139_520_879,
    2024: 1_102_298,
}
_FULL_MAX_BYTES = 5_000_000
_SAMPLE_BYTES = 400_000

CATEGORIAS = {
    "comp": "Competitividad: condiciones para una competencia abierta con varios oferentes.",
    "traz": "Trazabilidad: se puede rastrear el procedimiento con los datos publicados.",
    "trans": "Transparencia: cantidad de información publicada según OCDS y la norma ecuatoriana.",
    "temp": "Temporalidad: el procedimiento respetó los plazos de la norma ecuatoriana.",
}
# Indicator columns as in the CSV (the dictionary's wording, translated).
INDICADORES = {
    "tender_single_bidder_only": "Un solo oferente en el concurso",
    "key_fields_traceability": "Campos clave de trazabilidad presentes",
    "planning_sections": "Secciones de planificación presentes",
    "key_fields_temporality": "Campos clave de temporalidad presentes",
    "price_awarded_bidder_below_reference_budget": "Precio adjudicado por debajo del presupuesto referencial",
    "wide_disparity_bid_prices": "Gran disparidad entre precios ofertados",
    "bids_exact_percentage_apart": "Ofertas separadas por un porcentaje exacto",
    "winning_bid_round_numbers": "Oferta ganadora en números redondos",
    "late_bidder_winning_bidder": "Oferente tardío que gana",
    "supplier_address_same_project_officials": "Proveedor con la misma dirección que funcionarios",
    "large_difference_between_award_value_final_contract": "Gran diferencia entre adjudicación y contrato final",
    "unanswered_bidder_questions": "Preguntas de oferentes sin responder",
    "understanding_title": "Título comprensible",
    "information_matches": "La información coincide entre etapas",
    "supplier_address_not_fully_specified": "Dirección del proveedor incompleta",
    "companies_domiciled_tax_havens": "Empresas domiciliadas en paraísos fiscales",
    "presence_suspicious_dates": "Fechas sospechosas",
    "duration_questioning_stage": "Duración de la etapa de preguntas",
    "bidders_who_bid_and_dont_win": "Oferentes que siempre ofertan y nunca ganan",
    "short_awards_procedures": "Procedimientos con adjudicación muy rápida",
}

_cache = TtlCache(ttl_seconds=86400.0, max_entries=2, persist="banderas_rojas_v2")


def url_archivo(anio: int) -> str:
    return f"{_S3}/{anio}.csv"


def _num(value: str) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _texto(value: str | None) -> str | None:
    """None for an empty cell or the file's "NA", which is missing data, not a name."""
    return None if value in (None, "", "NA") else value


def _fecha(value: str) -> str | None:
    if not (value or "").isdigit():
        return None
    return datetime.fromtimestamp(int(value), UTC).strftime("%Y-%m-%d")


def parse_filas(text: str, complete: bool = True) -> list[dict[str, Any]]:
    """CSV text as procedure records; drops a cut-off last row when `complete` is False."""
    lines = text.splitlines(keepends=True)
    if not complete and lines and not lines[-1].endswith("\n"):
        lines = lines[:-1]
    out = []
    for row in csv.DictReader(io.StringIO("".join(lines))):
        puntajes = {k: _num(row.get(k, "")) for k in CATEGORIAS}
        indicadores = {k: _num(row.get(k, "")) for k in INDICADORES}
        valid = [v for v in puntajes.values() if v is not None]
        out.append(
            {
                "ocid": row.get("ocid"),
                "fecha": _fecha(row.get("date", "")),
                "fecha_publicacion": _fecha(row.get("start_date", "")),
                "modalidad": _texto(row.get("procurement_method")),
                "tipo_procedimiento": _texto(row.get("procurement_method_details")),
                "titulo": _texto(row.get("title")),
                "descripcion": _texto(row.get("description")),
                "monto": _num(row.get("amount", "")),
                "entidad": _texto(row.get("buyer_names")),
                "entidad_id": _texto(row.get("buyer_ids")),
                "proveedor": _texto(row.get("awards_suppliers_name")),
                "proveedor_id": _texto(row.get("supplier_ids")),
                "cpc": _texto(row.get("awards_items_classification_id")),
                "puntajes": puntajes,
                "puntaje_minimo": min(valid) if valid else None,
                "banderas": {k: v for k, v in indicadores.items() if v is not None and v < 1},
            }
        )
    return out


async def _load_2024() -> list[dict[str, Any]]:
    cached = _cache.get(2024)
    if cached is not None:
        return cached
    raw, truncated = await download_bytes(url_archivo(2024), max_bytes=_FULL_MAX_BYTES)
    if truncated:
        raise ValueError("El archivo de 2024 de banderas rojas superó el límite de descarga.")
    filas = parse_filas(raw.decode("utf-8", errors="replace"))
    _cache.set(2024, filas)
    return filas


def _catalogo() -> dict[str, Any]:
    return {
        "source": FUENTE,
        "url_fuente": f"{SITE}/banderas-rojas",
        "fuente": "contratostransparentes.ec",
        "total": len(ARCHIVOS),
        "archivos": [
            {
                "anio": anio,
                "url": url_archivo(anio),
                "tamano_mb": round(size / 1_000_000, 1),
                "consultable_aqui": size <= _FULL_MAX_BYTES,
            }
            for anio, size in ARCHIVOS.items()
        ],
        "categorias": CATEGORIAS,
        "indicadores": INDICADORES,
        "diccionario_url": DICCIONARIO_URL,
        "metodologia_url": f"{SITE}/metodologia",
        "notas": _notas(),
    }


def _notas() -> list[str]:
    return [
        (
            "Escala de 0 a 1: cuanto más cerca de 1, mejor desempeño. Un 0 o un valor bajo es la "
            "bandera roja: un comportamiento que pide verificación, no una prueba de irregularidad."
        ),
        (
            "Datos de sociedad civil calculados por FCD sobre el OCDS de SERCOP; no se actualizan "
            "desde agosto de 2024. El archivo de 2024 solo cubre del 2 de enero al 6 de marzo."
        ),
        (
            "Los archivos 2015-2023 pesan 104-232 MB: para analizarlos completos, usa "
            "get_download_script con su URL."
        ),
    ]


def _match(fila: dict[str, Any], entidad: str, proveedor: str, ocid: str, bandera: str) -> bool:
    if ocid and ocid.lower() not in (fila["ocid"] or "").lower():
        return False
    if entidad and entidad not in strip_accents(
        f"{fila['entidad'] or ''} {fila['entidad_id'] or ''}"
    ):
        return False
    if proveedor and proveedor not in strip_accents(
        f"{fila['proveedor'] or ''} {fila['proveedor_id'] or ''}"
    ):
        return False
    return not bandera or bandera in fila["banderas"]


async def get_banderas(
    anio: int | None = None,
    entidad: str = "",
    proveedor: str = "",
    ocid: str = "",
    bandera: str = "",
    puntaje_max: float | None = None,
    limit: int = 20,
    offset: int = 0,
) -> dict[str, Any]:
    """Without `anio`, the catalog; with 2024, filtered procedures; with another year, a sample."""
    if anio is None:
        return _catalogo()
    if anio not in ARCHIVOS:
        raise ValueError(f"No hay archivo de banderas rojas para {anio}. Años: 2015-2024.")
    bandera_key = bandera.strip()
    if bandera_key and bandera_key not in INDICADORES:
        raise ValueError(f"Indicador '{bandera}' no existe. Usa uno de: {', '.join(INDICADORES)}.")
    limit = max(1, min(limit, 100))
    offset = max(0, offset)
    filtros = any(
        [entidad.strip(), proveedor.strip(), ocid.strip(), bandera_key, puntaje_max is not None]
    )
    base = {
        "source": FUENTE,
        "url_fuente": f"{SITE}/banderas-rojas",
        "anio": anio,
        "url_archivo": url_archivo(anio),
        "diccionario_url": DICCIONARIO_URL,
        "categorias": CATEGORIAS,
        "notas": _notas(),
    }
    if ARCHIVOS[anio] > _FULL_MAX_BYTES:
        if filtros:
            raise ValueError(
                f"El archivo de {anio} pesa {ARCHIVOS[anio] // 1_000_000} MB y aquí solo se "
                "filtra el de 2024. Para filtrar este año, usa get_download_script con "
                f"url={url_archivo(anio)} y analízalo en tu computadora."
            )
        raw, _ = await download_bytes(url_archivo(anio), max_bytes=_SAMPLE_BYTES)
        filas = parse_filas(raw.decode("utf-8", errors="ignore"), complete=False)
        return {
            **base,
            "muestra": True,
            "total": len(filas[:limit]),
            "procedimientos": filas[:limit],
        }
    filas = await _load_2024()
    hits = [
        f
        for f in filas
        if _match(
            f,
            strip_accents(entidad).strip(),
            strip_accents(proveedor).strip(),
            ocid.strip(),
            bandera_key,
        )
        and (
            puntaje_max is None
            or (f["puntaje_minimo"] is not None and f["puntaje_minimo"] <= puntaje_max)
        )
    ]
    hits.sort(
        key=lambda f: (
            f["puntaje_minimo"] if f["puntaje_minimo"] is not None else 2,
            -len(f["banderas"]),
        )
    )
    conteo = {k: sum(1 for f in hits if k in f["banderas"]) for k in INDICADORES}
    return {
        **base,
        "muestra": False,
        "total": len(hits),
        "offset": offset,
        "procedimientos_en_el_archivo": len(filas),
        "banderas_por_indicador": {
            k: v for k, v in sorted(conteo.items(), key=lambda kv: -kv[1]) if v
        },
        "procedimientos": hits[offset : offset + limit],
    }
