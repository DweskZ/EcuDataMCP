"""Observatorio Legislativo (Fundación Ciudadanía y Desarrollo): Asamblea Nacional.

observatoriolegislativo.ec records the plenary votes of the Asamblea Nacional
since the 2025-2029 period began (405 votes from 14-05-2025 to 21-05-2026,
checked 2026-12-15) and profiles its 151 members. It is civil-society data,
not an official record: FCD transcribes the votes from the Asamblea's
sessions, and the Asamblea's own voting system is the primary source.

Three public routes, all checked live on 2026-12-15:

- The WordPress REST API (`/wp-json/wp/v2/votacion`) lists the votes with
  their date, session, number, short name and the ids of their `tema`,
  `subtema`, `tipo`, `categoria_votacion` and `estado_votacion` terms, whose
  names come from `/wp-json/wp/v2/<taxonomy>`. `estado_votacion` (Aprobado /
  Rechazado) is filled in for fewer than half the votes.
- The "CSV" button of each vote
  (`admin-ajax.php?action=ol_generate_csv_votacion&votacion=<id>`): one row
  per legislator with party, vote and whether the alternate voted.
- The profiles in the REST API (`/wp-json/wp/v2/perfil?tipo_perfil=87`, the
  151 "Legislador" profiles; the other 1,000-odd are staff) with party,
  caucus, gender, province or overseas district and committees, and the "CSV"
  button of the legislators page
  (`admin-ajax.php?action=ol_generate_csv_legisladores`), which adds each
  member's alternate and the constituency type. Its committee column is empty
  for all 151, so committees come from the REST terms (missing for about a
  third of the members).

The CSVs share the FCD encoding bug decoded in `fcd_common`.
"""

from __future__ import annotations

import asyncio
import html
import json
from collections import Counter
from typing import Any
from urllib.parse import urlencode

from helpers.cache import TtlCache
from helpers.download import download_bytes
from helpers.sources.fcd_common import decode_csv
from helpers.text_utils import strip_accents

SITE = "https://observatoriolegislativo.ec"
_REST = f"{SITE}/wp-json/wp/v2"
_AJAX = f"{SITE}/wp-admin/admin-ajax.php"
_PER_PAGE = 100
_MAX_PAGES = 10
_TAXONOMIES = ("tema", "subtema", "tipo", "categoria_votacion", "estado_votacion")
_INDEX_FIELDS = ",".join(
    [
        "id",
        "link",
        "title",
        *_TAXONOMIES,
        "acf.nombre_corto",
        "acf.fecha",
        "acf.numero",
        "acf.sesion_de_origen",
    ]
)

FUENTE = "Observatorio Legislativo, Fundación Ciudadanía y Desarrollo (FCD)"

# Codes in the per-vote CSV. Anything else is returned as it comes.
VOTOS = {
    "SI": "a favor",
    "NO": "en contra",
    "AB": "abstención",
    "BL": "blanco",
    "AU": "ausente",
}

_cache = TtlCache(ttl_seconds=21600.0, max_entries=64, persist="observatorio_legislativo")


async def _get_list(url: str, page: int = 1) -> list[dict[str, Any]]:
    """One REST page. WordPress answers 400 past the last page, which is an empty
    page here; any other 400, or an answer that is not a list, is a failure."""
    raw, truncated = await download_bytes(
        url, raise_for_status=frozenset({400}) if page > 1 else True
    )
    if truncated:
        raise ValueError(f"La respuesta de {SITE} superó el límite de descarga.")
    data = json.loads(raw.decode("utf-8", errors="replace"))
    if isinstance(data, list):
        return data
    if page > 1 and isinstance(data, dict) and data.get("code") == "rest_post_invalid_page_number":
        return []
    raise ValueError(f"La API de {SITE} no respondió el listado esperado.")


async def _get_csv(params: dict[str, Any]) -> list[dict[str, str]]:
    raw, truncated = await download_bytes(f"{_AJAX}?{urlencode(params)}")
    if truncated:
        raise ValueError(f"El CSV de {SITE} superó el límite de descarga.")
    return decode_csv(raw, "Asambleísta Principal")


def _fecha_iso(fecha: str) -> str | None:
    """'21/05/2026' -> '2026-05-21'; None when it is not dd/mm/yyyy."""
    parts = (fecha or "").strip().split("/")
    if len(parts) != 3 or not all(p.isdigit() for p in parts) or len(parts[2]) != 4:
        return None
    dia, mes, anio = (int(p) for p in parts)
    return f"{anio:04d}-{mes:02d}-{dia:02d}"


def _names(ids: list[int] | None, terms: dict[int, str]) -> list[str]:
    return [terms[i] for i in ids or [] if i in terms]


def parse_votaciones(
    items: list[dict[str, Any]], terms: dict[str, dict[int, str]]
) -> list[dict[str, Any]]:
    """REST items as flat records, newest vote first (date, then number)."""
    out = []
    for item in items:
        acf = item.get("acf") or {}
        if not isinstance(acf, dict):
            acf = {}
        sesion = acf.get("sesion_de_origen")
        estado = _names(item.get("estado_votacion"), terms.get("estado_votacion", {}))
        numero = str(acf.get("numero") or "").strip()
        out.append(
            {
                "id": item.get("id"),
                "fecha": _fecha_iso(str(acf.get("fecha") or "")),
                "sesion": html.unescape(sesion.get("post_title") or "")
                if isinstance(sesion, dict)
                else None,
                "numero": int(numero) if numero.isdigit() else (numero or None),
                "nombre_corto": html.unescape(str(acf.get("nombre_corto") or "")).strip(),
                "titulo": html.unescape((item.get("title") or {}).get("rendered") or "").strip(),
                "tipo": _names(item.get("tipo"), terms.get("tipo", {})),
                "tema": _names(item.get("tema"), terms.get("tema", {})),
                "subtema": _names(item.get("subtema"), terms.get("subtema", {})),
                "categorias": _names(
                    item.get("categoria_votacion"), terms.get("categoria_votacion", {})
                ),
                "estado": estado[0] if estado else None,
                "url": item.get("link"),
            }
        )
    out.sort(
        key=lambda v: (v["fecha"] or "", v["numero"] if isinstance(v["numero"], int) else 0),
        reverse=True,
    )
    return out


async def _terms(taxonomy: str) -> dict[int, str]:
    query = urlencode({"per_page": 100, "_fields": "id,name"})
    data = await _get_list(f"{_REST}/{taxonomy}?{query}")
    return {t["id"]: html.unescape(t.get("name") or "") for t in data if "id" in t}


async def _fetch_index_fresh() -> list[dict[str, Any]]:
    cached = _cache.get("votaciones")
    if cached is not None:
        return cached
    term_maps = await asyncio.gather(*(_terms(t) for t in _TAXONOMIES))
    terms = dict(zip(_TAXONOMIES, term_maps, strict=True))
    items: list[dict[str, Any]] = []
    for page in range(1, _MAX_PAGES + 1):
        query = urlencode({"per_page": _PER_PAGE, "page": page, "_fields": _INDEX_FIELDS})
        batch = await _get_list(f"{_REST}/votacion?{query}", page)
        items.extend(batch)
        if len(batch) < _PER_PAGE:
            break
    votaciones = parse_votaciones(items, terms)
    if votaciones:
        _cache.set("votaciones", votaciones)
    return votaciones


async def _fetch_index() -> list[dict[str, Any]]:
    """Fresh index, or the last good copy when the site fails (TtlCache.serve_stale)."""
    try:
        return await _fetch_index_fresh()
    except Exception as exc:
        stale = _cache.serve_stale("votaciones", exc)
        if stale is None:
            raise
        return stale


def _nota_fuente() -> str:
    return (
        "Datos de sociedad civil: FCD transcribe las votaciones del Pleno; la fuente primaria "
        "es el sistema de votación de la Asamblea Nacional. Cubre el periodo 2025-2029."
    )


async def search_votaciones(
    query: str = "",
    anio: int | None = None,
    tema: str = "",
    estado: str = "",
    limit: int = 20,
    offset: int = 0,
) -> dict[str, Any]:
    """Votes filtered by text, year, topic and outcome (accent- and case-insensitive).

    `query` matches title, short name, session and the labels; `tema` matches
    only the labels: tipo, tema, subtema and categories.
    """
    votaciones = await _fetch_index()
    q = strip_accents(query).strip()
    t = strip_accents(tema).strip()
    e = strip_accents(estado).strip()
    hits = []
    sin_estado = 0
    for v in votaciones:
        if anio is not None and not (v["fecha"] or "").startswith(f"{anio:04d}"):
            continue
        labels = " | ".join(v["tipo"] + v["tema"] + v["subtema"] + v["categorias"])
        if q and q not in strip_accents(
            f"{v['titulo']} | {v['nombre_corto']} | {v['sesion'] or ''} | {labels}"
        ):
            continue
        if t and t not in strip_accents(labels):
            continue
        if e and e not in strip_accents(v["estado"] or ""):
            sin_estado += v["estado"] is None
            continue
        hits.append(v)
    limit = max(1, min(limit, 100))
    offset = max(0, offset)
    fechas = [v["fecha"] for v in votaciones if v["fecha"]]
    con_estado = [v["fecha"] for v in votaciones if v["fecha"] and v["estado"]]
    nota_estado = (
        "`estado` (Aprobado/Rechazado) solo está cargado en parte de las votaciones"
        + (f", ninguna posterior al {max(con_estado)}" if con_estado else "")
        + "; null no significa que no se aprobó."
    )
    if sin_estado:
        nota_estado += (
            f" {sin_estado} votación(es) que cumplen los demás filtros no tienen resultado "
            "cargado y quedaron fuera."
        )
    return {
        "source": FUENTE,
        "url_fuente": f"{SITE}/analisis-de-voto/",
        "total": len(hits),
        "offset": offset,
        "votaciones_en_el_archivo": len(votaciones),
        "cobertura": {"desde": min(fechas), "hasta": max(fechas)} if fechas else None,
        "votaciones": hits[offset : offset + limit],
        "notas": [
            _nota_fuente(),
            "Pasa `votacion_id` para ver el voto de cada asambleísta y el conteo por partido.",
            nota_estado,
        ],
    }


def resumen_votos(filas: list[dict[str, str]]) -> dict[str, Any]:
    """Totals by vote and by party from the per-vote CSV rows."""
    por_voto: Counter[str] = Counter()
    por_partido: dict[str, Counter[str]] = {}
    for fila in filas:
        voto = fila.get("Voto", "").upper() or "SIN DATO"
        por_voto[voto] += 1
        partido = fila.get("Organización Política") or "Sin organización"
        por_partido.setdefault(partido, Counter())[voto] += 1
    return {
        "por_voto": dict(por_voto.most_common()),
        "por_partido": [
            {"organizacion_politica": p, "total": sum(c.values()), **dict(c.most_common())}
            for p, c in sorted(por_partido.items(), key=lambda kv: -sum(kv[1].values()))
        ],
    }


async def get_votacion(votacion_id: int) -> dict[str, Any]:
    """One vote: its metadata from the index and each legislator's vote from its CSV."""
    votaciones = await _fetch_index()
    meta = next((v for v in votaciones if v["id"] == votacion_id), None)
    if meta is None:
        raise ValueError(
            f"No hay una votación con id {votacion_id} en el Observatorio Legislativo. "
            "Búscala con search_votaciones_asamblea."
        )
    cache_key = ("votacion", votacion_id)
    filas = _cache.get(cache_key)
    if filas is None:
        filas = await _get_csv({"action": "ol_generate_csv_votacion", "votacion": votacion_id})
        if filas:
            _cache.set(cache_key, filas)
    votos = [
        {
            "asambleista": f.get("Asambleísta Principal", ""),
            "organizacion_politica": f.get("Organización Política", ""),
            "voto": f.get("Voto", "").upper(),
            "voto_significado": VOTOS.get(f.get("Voto", "").upper()),
            "voto_suplente": f.get("Voto Suplente", "").lower() == "si",
            "suplente": f.get("Suplente") or None,
        }
        for f in filas
    ]
    return {
        "source": FUENTE,
        "url_fuente": meta["url"],
        **meta,
        "resumen": resumen_votos(filas),
        "total": len(votos),
        "votos": votos,
        "codigos_voto": VOTOS,
        "notas": [
            _nota_fuente(),
            (
                "voto_suplente=true: votó el suplente (nombrado en `suplente`) en lugar del "
                "principal; el voto registrado es el de esa curul."
            ),
            (
                "AU es ausente. El resultado oficial (votos necesarios) depende del tipo de "
                "votación; `estado` lo trae solo cuando FCD lo cargó."
            ),
        ],
    }


_PERFIL_TAXONOMIES = ("partido_politico", "bancada", "circunscripcion", "comision", "genero")
_LEGISLADOR = 87  # tipo_perfil "Legislador"; the other profiles are staff and ex-members


def parse_asambleistas(
    perfiles: list[dict[str, Any]],
    terms: dict[str, dict[int, str]],
    csv_rows: list[dict[str, str]],
) -> list[dict[str, Any]]:
    """REST profiles joined by name to the legislators CSV (alternate, constituency type)."""
    by_name = {strip_accents(r.get("Asambleísta Principal", "")): r for r in csv_rows}
    out = []
    for p in perfiles:
        nombre = html.unescape((p.get("title") or {}).get("rendered") or "").strip()
        row = by_name.get(strip_accents(nombre), {})
        genero = _names(p.get("genero"), terms.get("genero", {}))
        partido = _names(p.get("partido_politico"), terms.get("partido_politico", {}))
        bancada = _names(p.get("bancada"), terms.get("bancada", {}))
        out.append(
            {
                "asambleista": nombre,
                "genero": genero[0] if genero else row.get("Género") or None,
                "organizacion_politica": partido[0]
                if partido
                else row.get("Organización Política") or None,
                "bancada": bancada[0] if bancada else row.get("Bancada") or None,
                "tipo_circunscripcion": row.get("Circunscripción") or None,
                "circunscripcion": _names(
                    p.get("circunscripcion"), terms.get("circunscripcion", {})
                ),
                "comisiones": _names(p.get("comision"), terms.get("comision", {})),
                "suplente": row.get("Suplente") or None,
                "url": p.get("link"),
            }
        )
    out.sort(key=lambda a: strip_accents(a["asambleista"]))
    return out


async def _fetch_asambleistas() -> list[dict[str, Any]]:
    cached = _cache.get("asambleistas")
    if cached is not None:
        return cached
    term_maps = await asyncio.gather(*(_terms(t) for t in _PERFIL_TAXONOMIES))
    terms = dict(zip(_PERFIL_TAXONOMIES, term_maps, strict=True))
    perfiles: list[dict[str, Any]] = []
    fields = "id,title,link," + ",".join(_PERFIL_TAXONOMIES)
    for page in range(1, _MAX_PAGES + 1):
        query = urlencode(
            {"tipo_perfil": _LEGISLADOR, "per_page": _PER_PAGE, "page": page, "_fields": fields}
        )
        batch = await _get_list(f"{_REST}/perfil?{query}", page)
        perfiles.extend(batch)
        if len(batch) < _PER_PAGE:
            break
    csv_rows = await _get_csv({"action": "ol_generate_csv_legisladores"})
    asambleistas = parse_asambleistas(perfiles, terms, csv_rows)
    if asambleistas:
        _cache.set("asambleistas", asambleistas)
    return asambleistas


async def list_asambleistas(
    query: str = "",
    organizacion: str = "",
    circunscripcion: str = "",
    comision: str = "",
) -> dict[str, Any]:
    """The Asamblea's members, filtered by name, party or caucus, constituency and committee.

    Matching is accent- and case-insensitive and by substring.
    """
    asambleistas = await _fetch_asambleistas()
    q = strip_accents(query).strip()
    o = strip_accents(organizacion).strip()
    c = strip_accents(circunscripcion).strip()
    k = strip_accents(comision).strip()
    hits = [
        a
        for a in asambleistas
        if (not q or q in strip_accents(f"{a['asambleista']} {a['suplente'] or ''}"))
        and (not o or o in strip_accents(f"{a['organizacion_politica']} {a['bancada']}"))
        and (
            not c
            or c
            in strip_accents(" | ".join([a["tipo_circunscripcion"] or "", *a["circunscripcion"]]))
        )
        and (not k or k in strip_accents(" | ".join(a["comisiones"])))
    ]
    genero = Counter(a["genero"] or "Sin dato" for a in hits)
    bancadas = Counter(a["bancada"] or "Sin bancada" for a in hits)
    return {
        "source": FUENTE,
        "url_fuente": f"{SITE}/perfil/",
        "total": len(hits),
        "por_genero": dict(genero.most_common()),
        "por_bancada": dict(bancadas.most_common()),
        "asambleistas": hits,
        "notas": [
            (
                "Composición actual según FCD (periodo 2025-2029). FCD no tiene cargadas la "
                "provincia o la comisión de todos: una lista vacía es dato faltante, no que no "
                "tenga."
            ),
        ],
    }
