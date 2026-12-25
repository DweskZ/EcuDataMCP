"""Radiografía Política (Fundación Ciudadanía y Desarrollo): public officials' declarations.

radiografiapolitica.org profiles current and past public officials and
candidates (Asamblea, Ejecutivo, Corte Nacional, CPCCS, CNE...), and its
judicial twin judicial.radiografiapolitica.org profiles judges and
prosecutors. Both have a /datos-abiertos page with the same JSON API, checked
2026-12-15 (robots.txt allows everything):

- `/api/json-genero`: the people (850 general, 912 judicial), with gender,
  post and branch. The same person can appear once per post.
- `/api/json-patrimonio`: sworn asset declarations (259 and 870 people):
  net worth, assets, liabilities, number of houses, cars and companies and
  the declaration date (mostly 2021-2026).
- `/api/json-estudio`: field of study, profession and number of degrees.
- `/api/json-sri`: SRI tax paid per year (2008-2024), `tipo_impuesto_sri` 1 =
  Impuesto a la Salida de Divisas and 2 = Impuesto a la Renta (matched against
  a profile page). Rows repeat, and some repeats disagree (38 person-year-tax
  combinations on 2026-12-24, e.g. 5103.56 and 0.00): nothing in the API says
  which one is right, so those come back as `{"conflicto": true, "valores":
  [...]}` instead of an amount.

The API's metadata declares CC-BY-SA-4.0; the site's footer links CC
BY-NC-SA 3.0 Ecuador. Both require attribution to FCD and share-alike, so
results carry the attribution. FCD compiles the declarations from the
Contraloría's records, the primary source. Birth dates, photos and social
media handles in the API are left out: they add nothing to the declarations.
"""

from __future__ import annotations

import asyncio
import json
from typing import Any, Literal

from helpers.cache import TtlCache
from helpers.download import download_bytes
from helpers.text_utils import strip_accents

SITES = {
    "politica": "https://www.radiografiapolitica.org",
    "judicial": "https://judicial.radiografiapolitica.org",
}
Alcance = Literal["politica", "judicial"]
FUENTE = "Radiografía Política, Fundación Ciudadanía y Desarrollo (FCD)"
LICENCIA = (
    "CC-BY-SA-4.0 según la API (el pie del sitio enlaza CC BY-NC-SA 3.0 Ecuador); cita a FCD."
)
_ENDPOINTS = {
    "genero": "datosGeneroPersona",
    "patrimonio": "datosPatrimonioPersona",
    "estudio": "datosEstudiosPersona",
    "sri": "datosSRIPersona",
}
_IMPUESTOS = {1: "impuesto_salida_divisas", 2: "impuesto_renta"}
_GENERO = {0: "Femenino", 1: "Masculino"}

_cache = TtlCache(ttl_seconds=43200.0, max_entries=2, persist="radiografia_politica_v2")


def _num(value: Any) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _valor_impuesto(valores: set[float]) -> float | dict[str, Any] | None:
    """The amount when every repeated row agrees; all of them, flagged, when not."""
    if len(valores) > 1:
        return {"conflicto": True, "valores": sorted(valores)}
    return next(iter(valores), None)


def build_personas(raw: dict[str, list[dict[str, Any]]], site: str) -> list[dict[str, Any]]:
    """Join the four endpoints by persona_id into one record per person."""
    personas: dict[int, dict[str, Any]] = {}

    def persona(row: dict[str, Any]) -> dict[str, Any]:
        pid = row["persona_id"]
        if pid not in personas:
            personas[pid] = {
                "persona_id": pid,
                "nombre": f"{row.get('nombres_persona') or ''} {row.get('apellidos_persona') or ''}".strip(),
                "genero": None,
                "cargos": [],
                "funciones": [],
                "declaraciones_patrimonio": [],
                "estudios": None,
                "impuestos_sri": {},
                "url": f"{site}/perfil/{pid}",
            }
        p = personas[pid]
        cargo, funcion = row.get("cargo"), row.get("funcion")
        if cargo and cargo not in p["cargos"]:
            p["cargos"].append(cargo)
        if funcion and funcion not in p["funciones"]:
            p["funciones"].append(funcion)
        return p

    for row in raw.get("genero", []):
        persona(row)["genero"] = _GENERO.get(row.get("genero_persona"))
    for row in raw.get("patrimonio", []):
        decl = {
            "fecha_declaracion": row.get("fecha_declaracion"),
            "patrimonio": _num(row.get("patrimonio")),
            "activos": _num(row.get("activos")),
            "pasivos": _num(row.get("pasivos")),
            "numero_casas": row.get("numero_casas"),
            "numero_carros": row.get("numero_carros"),
            "numero_companias": row.get("numero_companias"),
            "cargo": row.get("cargo"),
        }
        p = persona(row)
        if decl not in p["declaraciones_patrimonio"]:
            p["declaraciones_patrimonio"].append(decl)
    for row in raw.get("estudio", []):
        persona(row)["estudios"] = {
            "area": row.get("estudio_area"),
            "profesion": row.get("profesion_estudio"),
            "titulos_pregrado": row.get("titulos_pegrado"),
            "titulos_posgrado": row.get("titulos_posgrado"),
            "titulos_phd": row.get("titulos_phd"),
        }
    impuestos: dict[tuple[int, str, str], set[float]] = {}
    for row in raw.get("sri", []):
        tipo = _IMPUESTOS.get(row.get("tipo_impuesto_sri"))
        anio = row.get("anio_declaracion")
        if tipo and anio:
            valores = impuestos.setdefault((persona(row)["persona_id"], str(anio), tipo), set())
            valor = _num(row.get("valor_impuesto_sri"))
            if valor is not None:
                valores.add(valor)
    for (pid, anio_key, tipo), valores in impuestos.items():
        personas[pid]["impuestos_sri"].setdefault(anio_key, {})[tipo] = _valor_impuesto(valores)
    for p in personas.values():
        p["declaraciones_patrimonio"].sort(key=lambda d: d["fecha_declaracion"] or "", reverse=True)
        p["impuestos_sri"] = dict(sorted(p["impuestos_sri"].items(), reverse=True))
        ultima = p["declaraciones_patrimonio"][0] if p["declaraciones_patrimonio"] else None
        p["patrimonio_ultimo"] = ultima["patrimonio"] if ultima else None
    return list(personas.values())


async def _get(site: str, endpoint: str) -> list[dict[str, Any]]:
    raw, truncated = await download_bytes(f"{site}/api/json-{endpoint}")
    if truncated:
        raise ValueError(f"La API de {site} superó el límite de descarga.")
    data = json.loads(raw.decode("utf-8", errors="replace"))
    return data.get(_ENDPOINTS[endpoint], []) if isinstance(data, dict) else []


async def _personas(alcance: str) -> list[dict[str, Any]]:
    cached = _cache.get(alcance)
    if cached is not None:
        return cached
    site = SITES[alcance]
    try:
        parts = await asyncio.gather(*(_get(site, e) for e in _ENDPOINTS))
    except Exception as exc:
        stale = _cache.serve_stale(alcance, exc)
        if stale is None:
            raise
        return stale
    personas = build_personas(dict(zip(_ENDPOINTS, parts, strict=True)), site)
    _cache.set(alcance, personas)
    return personas


async def search_funcionarios(
    query: str = "",
    cargo: str = "",
    funcion: str = "",
    alcance: str = "politica",
    con_patrimonio: bool = False,
    orden: str = "nombre",
    limit: int = 20,
    offset: int = 0,
) -> dict[str, Any]:
    """Officials filtered by name, post and branch (accent-insensitive substrings)."""
    alcance_key = strip_accents(alcance).strip()
    if alcance_key not in SITES:
        raise ValueError("alcance debe ser 'politica' o 'judicial'.")
    personas = await _personas(alcance_key)
    q, c, f = (strip_accents(x).strip() for x in (query, cargo, funcion))
    hits = [
        p
        for p in personas
        if (not q or q in strip_accents(p["nombre"]))
        and (not c or c in strip_accents(" | ".join(p["cargos"])))
        and (not f or f in strip_accents(" | ".join(p["funciones"])))
        and (not con_patrimonio or p["patrimonio_ultimo"] is not None)
    ]
    if orden == "patrimonio":
        hits.sort(
            key=lambda p: (
                p["patrimonio_ultimo"] if p["patrimonio_ultimo"] is not None else float("-inf")
            ),
            reverse=True,
        )
    else:
        hits.sort(key=lambda p: strip_accents(p["nombre"]))
    limit = max(1, min(limit, 50))
    offset = max(0, offset)
    return {
        "source": FUENTE,
        "url_fuente": f"{SITES[alcance_key]}/datos-abiertos",
        "alcance": alcance_key,
        "licencia": LICENCIA,
        "total": len(hits),
        "offset": offset,
        "personas_en_la_base": len(personas),
        "con_declaracion_patrimonial": sum(
            1 for p in personas if p["patrimonio_ultimo"] is not None
        ),
        "funcionarios": hits[offset : offset + limit],
        "notas": [
            (
                "Datos de sociedad civil: FCD transcribe las declaraciones juramentadas de bienes "
                "(Contraloría) y los pagos de impuestos (SRI); la fuente primaria son esos registros."
            ),
            (
                "Incluye funcionarios actuales y pasados y candidatos: revisa la fecha de cada "
                "declaración y el cargo con el que se presentó."
            ),
            (
                "Montos en USD. impuestos_sri trae por año el impuesto a la renta y el impuesto a la "
                "salida de divisas pagados. Un valor con conflicto=true tiene en la API de FCD "
                "varias cifras distintas para la misma persona, año e impuesto: no se sabe cuál es "
                "la correcta; no cites ninguna sin verificarla en el SRI."
            ),
        ],
    }
