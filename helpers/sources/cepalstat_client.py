"""Client for CEPALSTAT, ECLAC's (Comisión Económica para América Latina y
el Caribe) public statistics API (api-cepalstat.cepal.org) — a real REST
API confirmed live 2026-09-09/2026-09-10 (docs/RESEARCH.md § Vigésimo
quinta pasada), no authentication, documented by a genuine OpenAPI 3 spec
(`/apispec_1.json`, no `securityDefinitions`).

**NOT Ecuador-only.** CEPALSTAT is CEPAL's regional statistics catalog for
all of Latin America and the Caribbean (and, for many indicators, the rest
of the world) — 2,059 indicators confirmed live across a nested thematic
tree (Demográficos y sociales / Económicos / Ambientales / Temas
transversales). Ecuador is one queryable country among the catalog's ~145
country/territory/aggregate entries, not a separate Ecuador-specific
dataset. This module defaults every data pull to Ecuador (`pais="Ecuador"`)
because that is what this project is scoped to, but the underlying API
covers the whole region.

Two real endpoints under `/cepalstat/api/v1/`:

- `thematic-tree` — the full indicator catalog as a nested tree (theme >
  area > ... > indicator leaf). ~418 KB, confirmed live; cached with a long
  TTL since the catalog itself is stable.
- `indicator/{id}/dimensions` — one indicator's full dimension/member
  catalog (e.g. a "País" dimension with ~145 members, an "Años" dimension
  with ~200 members, sometimes a "Sexo" dimension) — used here only to
  resolve a country name to its numeric member id before requesting data,
  not exposed as its own tool.
- `indicator/{id}/data` — the actual observations, confirmed live against
  indicator 4788 ("Población total, según sexo"): an unfiltered call
  returns ~2.5 MB (every country, 1950-2100); passing `members=<país_id>`
  (confirmed: a single member id is enough — the API does not require one
  id per dimension) drops that to ~85 KB, just Ecuador's rows across every
  other free dimension (sex, year). Each row's dimensions come back as
  opaque `dim_<dimension_id>: <member_id>` pairs; this module decodes them
  back into `{dimension_name: member_name}` using the same response's own
  `dimensions` block (which lists every member of every dimension present
  in the indicator, not just the ones matching the filter) — otherwise a
  caller would see meaningless integers instead of "Sexo": "Mujeres".

Downloads go through helpers/csv_reader.download_bytes for the same 5 MB
cap and TLS handling every other client in this project uses, even though
this endpoint returns JSON rather than a file — CEPALSTAT has no separate
size-limiting mechanism of its own, and an unfiltered `/data` call on a
richer indicator than the one tested here could plausibly exceed a few MB.
"""

from __future__ import annotations

import asyncio
import json
import logging
import math
import re
import struct
from datetime import UTC, datetime
from itertools import pairwise
from typing import Any
from urllib.parse import urlencode

from helpers.cache import TtlCache
from helpers.csv_reader import download_bytes
from helpers.logging import MAIN_LOGGER_NAME
from helpers.sources.wdi_client import LATAM_ISO3
from helpers.text_utils import strip_accents as _strip

logger = logging.getLogger(MAIN_LOGGER_NAME)

_BASE = "https://api-cepalstat.cepal.org/cepalstat/api/v1"

# The indicator catalog changes rarely (CEPAL adds/retires indicators a few
# times a year at most) -- long TTL, same rationale as this project's other
# hand-maintained catalog pages.
_tree_cache = TtlCache(ttl_seconds=43200.0, max_entries=4, persist="cepalstat_tree")
_dimensions_cache = TtlCache(ttl_seconds=43200.0, max_entries=256)
_tree_lock = asyncio.Lock()
# The pages of one long series come from one download; a history of every country
# can take minutes at the source.
_data_cache = TtlCache(ttl_seconds=3600.0, max_entries=8)

# Main indicators for a country comparison, checked live 2027-01-01; all but the
# public debt publish a Latin American figure (the Gini as a simple average).
# query="principales" lists them, with the limitation of those that have one.
PRINCIPALES = (2206, 2207, 2484, 127, 3328, 3289, 1240, 746, 740, 4784)
_LIMITACIONES = {
    1240: "sin cifra regional",
    4784: ("estimaciones y proyecciones 1950-2100; el último año de una comparación es proyectado"),
}
_LATAM_AGREGADOS = (
    "América Latina",
    "América Latina y el Caribe",
    "América Latina (promedio simple)",
    "América Latina (promedio ponderado)",
)

# The dimension names follow `lang`: "País"/"Años" or "Country"/"Years".
_PAIS_DIM_HINTS = ("pais", "country")
# Exact names: "Años de estudios" is another dimension, not the year.
_YEAR_DIMS = ("Años", "Years")


def _pais_dimension(dimensions: list[dict[str, Any]]) -> dict[str, Any] | None:
    return next(
        (d for d in dimensions if any(h in _strip(d.get("name", "")) for h in _PAIS_DIM_HINTS)),
        None,
    )


def _build_url(path: str, **params: Any) -> str:
    query = urlencode({k: v for k, v in params.items() if v is not None})
    return f"{_BASE}{path}?{query}" if query else f"{_BASE}{path}"


async def _fetch_json(path: str, **params: Any) -> dict[str, Any]:
    url = _build_url(path, **params)
    logger.info("CEPALSTAT GET %s", url)
    content, truncated = await download_bytes(url)
    if truncated:
        raise ValueError(
            f"La respuesta de {url} superó el límite de descarga — pide un "
            "indicador o filtro más acotado."
        )
    return json.loads(content)


def _flatten_tree(node: dict[str, Any], trail: list[str]) -> list[dict[str, Any]]:
    """Walk the nested thematic tree into a flat list of indicator leaves,
    each carrying the breadcrumb of area/sub-area names above it."""
    children = node.get("children") or []
    name = node.get("name", "")
    if "indicator_id" in node and not children:
        return [
            {
                "indicator_id": node["indicator_id"],
                "nombre": name,
                "area": " > ".join(trail),
            }
        ]
    leaves: list[dict[str, Any]] = []
    next_trail = [*trail, name] if name else trail
    for child in children:
        leaves.extend(_flatten_tree(child, next_trail))
    return leaves


async def _fetch_indicadores(lang: str) -> list[dict[str, Any]]:
    """Fresh fetch, or the last good copy when the source fails (see TtlCache.serve_stale)."""
    try:
        return await _fetch_indicadores_fresh(lang)
    except Exception as exc:
        stale = _tree_cache.serve_stale(f"tree:{lang}", exc)
        if stale is None:
            raise
        return stale


async def _fetch_indicadores_fresh(lang: str) -> list[dict[str, Any]]:
    cache_key = f"tree:{lang}"
    cached = _tree_cache.get(cache_key)
    if cached is not None:
        return cached

    async with _tree_lock:
        cached = _tree_cache.get(cache_key)
        if cached is not None:
            return cached

        data = await _fetch_json("/thematic-tree", lang=lang)
        root = data.get("body") or {}
        indicadores = _flatten_tree(root, [])
        if indicadores:
            _tree_cache.set(cache_key, indicadores)
        return indicadores


async def search_indicadores(query: str = "", lang: str = "es") -> dict[str, Any]:
    """
    Search CEPALSTAT's full indicator catalog (2,059 indicators across
    Demográficos y sociales, Económicos, Ambientales, and Temas
    transversales) by name.

    Args:
        query: Free text matched (accent-insensitive) against the
            indicator's nombre or its area breadcrumb. Empty returns all
            indicators (large — prefer a query).
        lang: "es" (default) or "en"
    """
    indicadores = await _fetch_indicadores(lang)
    q = _strip(query)
    matched = [
        i for i in indicadores if not q or q in _strip(i["nombre"]) or q in _strip(i["area"])
    ]
    if q == "principales":
        por_id = {i["indicator_id"]: i for i in indicadores}
        matched = [
            {**por_id[i], **({"limitacion": _LIMITACIONES[i]} if i in _LIMITACIONES else {})}
            for i in PRINCIPALES
            if i in por_id
        ]
    return {
        "total": len(matched),
        "total_catalogo": len(indicadores),
        "source": "CEPALSTAT — CEPAL",
        "url_fuente": "https://statistics.cepal.org/portal/cepalstat/",
        "indicadores": matched,
    }


async def _fetch_dimensions(indicator_id: int, lang: str) -> list[dict[str, Any]]:
    cache_key = f"{indicator_id}:{lang}"
    cached = _dimensions_cache.get(cache_key)
    if cached is not None:
        return cached

    data = await _fetch_json(f"/indicator/{indicator_id}/dimensions", lang=lang)
    dimensions = (data.get("body") or {}).get("dimensions") or []
    if dimensions:
        _dimensions_cache.set(cache_key, dimensions)
    return dimensions


# ISO 3166-1 alpha-3 -> accent-stripped CEPALSTAT member name (the part
# before any parenthetical), for the countries and territories CEPALSTAT
# reports. Lets "BOL" or "PER" resolve; the table doubles as the list of
# genuine countries whose names contain " y " (see _is_aggregate).
_ISO3_TO_NAME: dict[str, str] = {
    "ARG": "argentina",
    "ATG": "antigua y barbuda",
    "BHS": "bahamas",
    "BRB": "barbados",
    "BLZ": "belice",
    "BOL": "bolivia",
    "BRA": "brasil",
    "CHL": "chile",
    "COL": "colombia",
    "CRI": "costa rica",
    "CUB": "cuba",
    "DMA": "dominica",
    "DOM": "republica dominicana",
    "ECU": "ecuador",
    "SLV": "el salvador",
    "GRD": "granada",
    "GTM": "guatemala",
    "GUY": "guyana",
    "HTI": "haiti",
    "HND": "honduras",
    "JAM": "jamaica",
    "MEX": "mexico",
    "NIC": "nicaragua",
    "PAN": "panama",
    "PRY": "paraguay",
    "PER": "peru",
    "KNA": "saint kitts y nevis",
    "LCA": "santa lucia",
    "VCT": "san vicente y las granadinas",
    "SUR": "suriname",
    "TTO": "trinidad y tabago",
    "URY": "uruguay",
    "VEN": "venezuela",
    "PRI": "puerto rico",
    "ESP": "espana",
    "USA": "estados unidos",
    "CAN": "canada",
    "PRT": "portugal",
    "FRA": "francia",
    "DEU": "alemania",
    "ITA": "italia",
    "GBR": "reino unido",
    "CHN": "china",
    "JPN": "japon",
}


def _pais_names(member: dict[str, Any]) -> tuple[str, str, str]:
    """(full name, name before the parenthetical, parenthetical text),
    accent-stripped and lowercased."""
    full = _strip(member.get("name", "")).strip()
    base, _, rest = full.partition("(")
    return full, base.strip(), rest.rstrip(") ").strip()


def _is_aggregate(member: dict[str, Any]) -> bool:
    """True for regional groupings and lists of countries ("Mercado Comun
    del Sur (MERCOSUR), Bolivia (...) y Chile"): names with a comma, or
    joined with " y " when the name is not a known country such as
    "Trinidad y Tabago"."""
    full, base, _ = _pais_names(member)
    if "," in full:
        return True
    return " y " in full and base not in _ISO3_TO_NAME.values()


def _find_pais_member(dimensions: list[dict[str, Any]], pais: str) -> dict[str, Any] | None:
    """The country member matching `pais`, in this order:

    1. exact (accent-insensitive) full name, name before the parenthetical
       ("Bolivia" -> "Bolivia (Estado Plurinacional de)") or the
       parenthetical itself ("MERCOSUR");
    2. an ISO3 code ("BOL"). Any three letters stop here: as a fragment of
       a name, a code finds another country ("CAN" is in "Republica
       DominiCANa", "CHE" in "Republica CHEca");
    3. the single partial match among real countries; aggregates (regional
       groupings, "A, B y C" lists) are considered only when no country
       matches, i.e. when they are named explicitly.

    Several remaining partial matches ("Guin" -> Guinea, Guinea
    Ecuatorial) raise, listing only those candidates."""
    q = _strip(pais).strip()
    pais_dim = _pais_dimension(dimensions)
    if pais_dim is None:
        return None
    members = pais_dim.get("members") or []
    if not q:
        return None

    def exact(target: str) -> dict[str, Any] | None:
        hits = [m for m in members if target in _pais_names(m)]
        # Prefer a real country over an aggregate that shares the label.
        hits.sort(key=_is_aggregate)
        return hits[0] if hits else None

    found = exact(q)
    if found is not None:
        return found
    if len(q) == 3 and q.isalpha():
        iso = _ISO3_TO_NAME.get(q.upper())
        return exact(iso) if iso is not None else None
    partial = [m for m in members if q in _pais_names(m)[0]]
    countries = [m for m in partial if not _is_aggregate(m)]
    candidates = countries or partial
    if len(candidates) == 1:
        return candidates[0]
    if len(candidates) > 1:
        listado = "; ".join(str(m.get("name", "")) for m in candidates[:8])
        raise ValueError(
            f"País ambiguo: '{pais}' coincide con varios países del indicador "
            f"({listado}). Usa el nombre completo."
        )
    return None


def _decode_dimension_labels(
    dimensions: list[dict[str, Any]], lang: str
) -> dict[str, dict[int, str]]:
    """dim_<dimension_id> -> {member_id: member_name}, so a raw data row's
    opaque `dim_208: 229` can be turned into `"País": "Ecuador"`."""
    labels: dict[str, dict[int, str]] = {}
    for dim in dimensions:
        member_names = {m["id"]: m["name"] for m in dim.get("members") or []}
        # Strip CEPALSTAT's internal classification-scheme suffix
        # ("País__ESTANDAR" -> "País") -- confirmed live it denotes a
        # specific variant of the dimension, not reader-meaningful content.
        dim_name = dim.get("name", "").split("__", 1)[0]
        labels[f"dim_{dim['id']}"] = {"__dim_name__": dim_name, **member_names}
    return labels


def _unwiden(value: Any) -> Any:
    """63.70000076293945 -> 63.7: the API stores 32-bit floats and prints them as
    64-bit, as text. Only the exact 32-bit form of a shorter number changes."""
    if isinstance(value, str):
        try:
            number = float(value)
        except ValueError:
            return value
        short = _unwiden(number)
        return value if short == number else str(short)
    if not isinstance(value, float) or not math.isfinite(value) or abs(value) > 3e38:
        return value
    short = float(f"{value:.7g}")
    return short if struct.unpack("f", struct.pack("f", short))[0] == value else value


def _decode_record(record: dict[str, Any], dim_labels: dict[str, dict[int, str]]) -> dict[str, Any]:
    decoded: dict[str, Any] = {}
    for key, value in record.items():
        if key.startswith("dim_") and key in dim_labels:
            dim_name = dim_labels[key].get("__dim_name__", key)
            decoded[dim_name] = dim_labels[key].get(value, value)
        elif key == "value":
            decoded["valor"] = _unwiden(value)
        elif key == "notes_ids":
            # Footnotes such as "based on fewer than 30 observations" apply to
            # some rows only, so each row keeps the ids of its own.
            ids = [int(n) for n in re.findall(r"\d+", str(value or ""))]
            if ids:
                decoded["notas_ids"] = ids
        else:
            decoded[key] = value
    return decoded


_QUIEBRE_UMBRAL_PP = 25.0


def _detectar_quiebres(registros: list[dict[str, Any]], unit: str) -> list[dict[str, Any]]:
    """Year-over-year jumps above 25 percentage points in a percentage
    series, per (country, other-dimension) group. Real changes of that size
    are rare; they are usually a methodology or survey change, so the
    caller is told to check the source's footnotes before reading a trend."""
    if "porcentaje" not in _strip(unit) and "percent" not in _strip(unit) and "%" not in unit:
        return []
    groups: dict[tuple, dict[int, float]] = {}
    for r in registros:
        year = next((r[k] for k in _YEAR_DIMS if k in r), None)
        try:
            y, v = int(str(year)), float(str(r.get("valor")).replace(",", "."))
        except (TypeError, ValueError):
            continue
        key = tuple(
            sorted(
                (k, str(val))
                for k, val in r.items()
                if k not in ("valor", "iso3", "source_id", "notas_ids", "proyeccion", *_YEAR_DIMS)
            )
        )
        groups.setdefault(key, {})[y] = v
    out: list[dict[str, Any]] = []
    for key, serie in groups.items():
        years = sorted(serie)
        for prev, cur in pairwise(years):
            if cur - prev == 1 and abs(serie[cur] - serie[prev]) > _QUIEBRE_UMBRAL_PP:
                out.append(
                    {
                        "serie": dict(key),
                        "desde": prev,
                        "hasta": cur,
                        "valor_desde": serie[prev],
                        "valor_hasta": serie[cur],
                        "salto_pp": round(serie[cur] - serie[prev], 1),
                    }
                )
    return out


async def _resolve_pais(indicator_id: int, pais: str, lang: str) -> dict[str, Any]:
    dimensions = await _fetch_dimensions(indicator_id, lang)
    pais_dim = _pais_dimension(dimensions)
    if pais_dim is None:
        names = ", ".join(d.get("name", "").split("__", 1)[0] for d in dimensions)
        raise ValueError(
            f"El indicador {indicator_id} no se desagrega por país, así que no se puede "
            f"filtrar a '{pais}' (dimensiones: {names or 'ninguna; ¿existe el indicador?'}). "
            'Usa pais="" para traerlo sin filtrar.'
        )
    # An ISO3 code must not reach the partial match on English names ("PAN" is
    # also in "Japan"): the ISO3 table is in Spanish.
    iso_in_english = lang != "es" and pais.strip().upper() in _ISO3_TO_NAME
    member = None if iso_in_english else _find_pais_member(dimensions, pais)
    if member is None and lang != "es":
        # Match on the Spanish catalog; member ids are the same in both languages.
        spanish = _find_pais_member(await _fetch_dimensions(indicator_id, "es"), pais)
        if spanish is not None:
            member = next((m for m in pais_dim["members"] if m["id"] == spanish["id"]), None)
    if member is None:
        raise ValueError(
            f"El indicador {indicator_id} sí se desagrega por país, pero '{pais}' no está "
            "entre sus países. Revisa el nombre; si usaste un código, escribe el nombre "
            "completo del país."
        )
    return member


def _marcar_proyecciones(registros: list[dict[str, Any]]) -> bool:
    """Mark rows of years still to come; True if there was any."""
    this_year = datetime.now(UTC).year
    found = False
    for r in registros:
        year = next((str(r[k]) for k in _YEAR_DIMS if k in r), "")
        if year.isdigit() and int(year) > this_year:
            r["proyeccion"] = found = True
    return found


def _lista_paises(pais: str) -> list[str]:
    """Countries of a comparison, or [] for a single one. Names are separated
    by ";" because some member names carry commas."""
    text = pais.strip()
    if text.upper() == "LATAM":
        return [*LATAM_ISO3, *_LATAM_AGREGADOS]
    if ";" in text:
        return [p.strip() for p in text.split(";") if p.strip()]
    if re.fullmatch(r"[A-Za-z]{3}(\s*,\s*[A-Za-z]{3})+", text):
        return [p.strip() for p in text.split(",")]
    return []


def _mas_recientes_primero(registros: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Observed years newest first, then the years to come, nearest first, so the
    first page of a long series holds the current figures of every country."""

    def anio(r: dict[str, Any]) -> str:
        return str(next((r[k] for k in _YEAR_DIMS if k in r), ""))

    observados = [r for r in registros if not r.get("proyeccion")]
    futuros = [r for r in registros if r.get("proyeccion")]
    return sorted(observados, key=anio, reverse=True) + sorted(futuros, key=anio)


def _ultimo_por_serie(registros: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The latest observed year of each (country, breakdown) series; a year
    still to come only when the series has nothing else."""
    latest: dict[tuple, dict[str, Any]] = {}
    ignoradas = ("valor", "iso3", "source_id", "notas_ids", "proyeccion", *_YEAR_DIMS)

    def orden(r: dict[str, Any]) -> tuple[bool, str]:
        return not r.get("proyeccion"), str(next((r[k] for k in _YEAR_DIMS if k in r), ""))

    for r in registros:
        key = tuple((k, str(v)) for k, v in sorted(r.items()) if k not in ignoradas)
        if key not in latest or orden(r) > orden(latest[key]):
            latest[key] = r
    return [latest[k] for k in sorted(latest)]


def _en_rango(record: dict[str, Any], desde: int, hasta: int) -> bool:
    """Rows without a year (an indicator with no year dimension) are kept."""
    year = next((str(record[k])[:4] for k in _YEAR_DIMS if k in record), "")
    return not year.isdigit() or (desde or 0) <= int(year) <= (hasta or 9999)


async def get_indicador(
    indicator_id: int, pais: str = "Ecuador", lang: str = "es", desde: int = 0, hasta: int = 0
) -> dict[str, Any]:
    """
    Fetch one CEPALSTAT indicator's observations, filtered to one country by
    default (Ecuador) to keep the payload small — the raw API returns every
    country in the region (and often the world) per indicator otherwise.

    Args:
        indicator_id: An "indicator_id" from search_indicadores.
        pais: Country name to filter to (accent-insensitive, e.g.
            "Ecuador", "Peru"). Empty string fetches every country the
            indicator covers — can be large (a few MB for a rich
            indicator). "LATAM" or several countries ("Ecuador;Peru" or
            "ECU,PER") compare them: latest year of each series, unless a
            range is given.
        lang: "es" (default) or "en"
        desde, hasta: Keep the years in this range (0 = open end).
    """
    if desde and hasta and desde > hasta:
        raise ValueError("`desde` no puede ser mayor que `hasta`.")
    params: dict[str, Any] = {"lang": lang, "format": "json"}
    pais_filtrado = None
    paises = _lista_paises(pais)
    if paises:
        if pais.strip().upper() == "LATAM":
            # Not every indicator covers every country: take those it has.
            dims = await _fetch_dimensions(indicator_id, "es")
            members = [m for p in paises if (m := _find_pais_member(dims, p))]
        else:
            members = [await _resolve_pais(indicator_id, p, lang) for p in paises]
        if not members:
            raise ValueError(f"El indicador {indicator_id} no tiene datos por país de la región.")
        params["members"] = ",".join(str(m["id"]) for m in members)
        pais_filtrado = "; ".join(str(m["name"]) for m in members)
    elif pais:
        member = await _resolve_pais(indicator_id, pais, lang)
        params["members"] = member["id"]
        # Label the result with CEPALSTAT's own member name, not the user's
        # spelling, so "peru" reads back as "Perú".
        pais_filtrado = member.get("name") or pais

    cache_key = f"{indicator_id}:{sorted(params.items())}"
    data = _data_cache.get(cache_key)
    if data is None:
        data = await _fetch_json(f"/indicator/{indicator_id}/data", **params)
        if (data.get("body") or {}).get("data"):
            _data_cache.set(cache_key, data)
    body = data.get("body") or {}
    dim_labels = _decode_dimension_labels(body.get("dimensions") or [], lang)
    registros = [_decode_record(r, dim_labels) for r in body.get("data") or []]
    if desde or hasta:
        registros = [r for r in registros if _en_rango(r, desde, hasta)]

    metadata = body.get("metadata") or {}
    result: dict[str, Any] = {
        "indicator_id": indicator_id,
        "pais_filtrado": pais_filtrado,
        "metadata": metadata,
        "total_registros": len(registros),
        "registros": registros,
        "fuentes": body.get("sources") or [],
        "notas": body.get("footnotes") or [],
        "source": "CEPALSTAT — CEPAL",
    }
    quiebres = _detectar_quiebres(registros, str(metadata.get("unit") or ""))
    futuros = _marcar_proyecciones(registros)
    features = _strip(str(metadata.get("data_features") or ""))
    if futuros or "proyecc" in features or "projection" in features:
        result["aviso_proyecciones"] = (
            "La serie mezcla estimaciones y proyecciones de la fuente; las de años futuros "
            "llevan `proyeccion`, pero otras más recientes también pueden serlo (ver "
            "`metadata`)."
        )
    if quiebres:
        result["posible_quiebre_serie"] = quiebres
    if paises:
        if desde or hasta:
            result["registros"] = _mas_recientes_primero(registros)
            alcance = "todos los años del rango pedido."
        else:
            result["registros"] = _ultimo_por_serie(registros)
            result["total_registros"] = len(result["registros"])
            alcance = (
                "solo el último año de cada serie (usa desde/hasta para la historia); "
                "el año puede diferir entre países."
            )
        result["aviso_comparacion"] = (
            f"Comparación: {alcance} Los promedios regionales son los que publica CEPAL."
        )
    else:
        result["registros"] = _mas_recientes_primero(registros)
    return result
