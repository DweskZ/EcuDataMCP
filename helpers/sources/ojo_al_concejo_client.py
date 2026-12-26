"""Ojo al Concejo (Fundación Ciudadanía y Desarrollo): municipal council bills.

ojoalconcejo.org follows the councils of Quito, Guayaquil and Cuenca: the
ordinance bills (proyectos de ordenanza) and resolution bills (proyectos de
resolución) each council handles, with sponsor, filing date and stage. It is
civil-society data: FCD records it from the councils' agendas; the councils'
own records are the primary source.

Each city's list page has a public "Descargar CSV" button
(`wp-admin/admin-ajax.php?action=oda_generate_csv_listado_ordenanzas&city=<id>`,
and `oda_generate_csv_listado_resoliciones`, FCD's spelling) whose CSV
shares the FCD encoding bug decoded in `fcd_common`. robots.txt allows
admin-ajax.php. What the exports held on 2026-12-15:

- Quito (city 9): 199 ordinances (filed 2023-05 to 2025-04) and 97
  resolutions (to 2025-04).
- Guayaquil (city 11): 70 ordinances, two of them dated (to 2023-12); no
  resolutions.
- Cuenca (city 13): 15 ordinances, six dated (to 2023-12); no resolutions.

The site has not been updated since May 2025. Dates are month/day/year. The
ordinance CSV's "Comisión tratante" column holds the bill's name again (or a
longer version of it), not a committee, so it is returned as `nombre_completo`
only when it differs from the name. Council members' votes per motion exist
too (`oda_generate_csv_votacion`), but nothing public links a motion to its
city, date or bill except the HTML pages, so they are left out.
"""

from __future__ import annotations

import re
from collections import Counter
from typing import Any, Literal
from urllib.parse import urlencode

from helpers.cache import TtlCache
from helpers.download import download_bytes
from helpers.sources.fcd_common import decode_csv
from helpers.text_utils import strip_accents

SITE = "https://ojoalconcejo.org"
_AJAX = f"{SITE}/wp-admin/admin-ajax.php"
FUENTE = "Ojo al Concejo, Fundación Ciudadanía y Desarrollo (FCD)"

CIUDADES: dict[str, int] = {"quito": 9, "guayaquil": 11, "cuenca": 13}
Ciudad = Literal["quito", "guayaquil", "cuenca"]
Tipo = Literal["ordenanza", "resolucion"]
_ACTIONS: dict[str, tuple[str, str]] = {
    "ordenanza": ("oda_generate_csv_listado_ordenanzas", "proyectos-de-ordenanza"),
    "resolucion": ("oda_generate_csv_listado_resoliciones", "proyectos-de-resolucion"),
}
_CONTROL_RE = re.compile(r"[\x00-\x1f\x7f]+")

_cache = TtlCache(ttl_seconds=21600.0, max_entries=8, persist="ojo_al_concejo")


def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", _CONTROL_RE.sub(" ", text or "")).strip()


def _fecha_iso(fecha: str) -> str | None:
    """'04/23/2025' (month/day/year) -> '2025-04-23'; None otherwise."""
    parts = (fecha or "").strip().split("/")
    if len(parts) != 3 or not all(p.isdigit() for p in parts) or len(parts[2]) != 4:
        return None
    mes, dia, anio = (int(p) for p in parts)
    if not (1 <= mes <= 12 and 1 <= dia <= 31):
        return None
    return f"{anio:04d}-{mes:02d}-{dia:02d}"


def parse_proyectos(rows: list[dict[str, str]]) -> list[dict[str, Any]]:
    """CSV rows as records, newest filing first (undated last, in the file's order)."""
    out = []
    for row in rows:
        nombre = _clean(row.get("Nombre del proyecto", ""))
        if not nombre:
            continue
        completo = _clean(row.get("Comisión tratante", ""))
        out.append(
            {
                "nombre": nombre,
                "nombre_completo": completo if completo and completo != nombre else None,
                "proponente": _clean(row.get("Proponente", "")) or None,
                "fecha_presentacion": _fecha_iso(row.get("Fecha de presentación", "")),
                "estado": _clean(row.get("Estado", "")) or None,
            }
        )
    fechados = sorted(
        (p for p in out if p["fecha_presentacion"]),
        key=lambda p: p["fecha_presentacion"],
        reverse=True,
    )
    return fechados + [p for p in out if not p["fecha_presentacion"]]


async def _proyectos(ciudad: str, tipo: str) -> list[dict[str, Any]]:
    key = (ciudad, tipo)
    cached = _cache.get(key)
    if cached is not None:
        return cached
    action, _ = _ACTIONS[tipo]
    url = f"{_AJAX}?{urlencode({'action': action, 'city': CIUDADES[ciudad]})}"
    try:
        raw, truncated = await download_bytes(url)
        if truncated:
            raise ValueError(f"El CSV de {SITE} superó el límite de descarga.")
        proyectos = parse_proyectos(decode_csv(raw, "Nombre del proyecto"))
    except Exception as exc:
        stale = _cache.serve_stale(key, exc)
        if stale is None:
            raise
        return stale
    _cache.set(key, proyectos)
    return proyectos


async def search_proyectos(
    ciudad: str = "quito",
    tipo: str = "ordenanza",
    query: str = "",
    estado: str = "",
    proponente: str = "",
    anio: int | None = None,
    limit: int = 20,
    offset: int = 0,
) -> dict[str, Any]:
    """A council's bills filtered by text, stage, sponsor and filing year (accent-insensitive)."""
    ciudad_key = strip_accents(ciudad).strip()
    if ciudad_key not in CIUDADES:
        raise ValueError(
            f"Ciudad '{ciudad}' no está en Ojo al Concejo. Usa: {', '.join(CIUDADES)}."
        )
    tipo_key = strip_accents(tipo).strip()
    if tipo_key not in _ACTIONS:
        raise ValueError("tipo debe ser 'ordenanza' o 'resolucion'.")
    proyectos = await _proyectos(ciudad_key, tipo_key)
    q = strip_accents(query).strip()
    e = strip_accents(estado).strip()
    p = strip_accents(proponente).strip()
    hits = [
        x
        for x in proyectos
        if (not q or q in strip_accents(f"{x['nombre']} {x['nombre_completo'] or ''}"))
        and (not e or e in strip_accents(x["estado"] or ""))
        and (not p or p in strip_accents(x["proponente"] or ""))
        and (anio is None or (x["fecha_presentacion"] or "").startswith(f"{anio:04d}"))
    ]
    limit = max(1, min(limit, 100))
    offset = max(0, offset)
    fechas = [x["fecha_presentacion"] for x in proyectos if x["fecha_presentacion"]]
    _, slug = _ACTIONS[tipo_key]
    return {
        "source": FUENTE,
        "url_fuente": f"{SITE}/ciudad/{ciudad_key}/{slug}/",
        "ciudad": ciudad_key,
        "tipo": tipo_key,
        "total": len(hits),
        "offset": offset,
        "proyectos_en_el_archivo": len(proyectos),
        "con_fecha": len(fechas),
        "cobertura": {"desde": min(fechas), "hasta": max(fechas)} if fechas else None,
        "por_estado": dict(Counter(x["estado"] or "Sin estado" for x in hits).most_common()),
        "proyectos": hits[offset : offset + limit],
        "notas": [
            (
                "Datos de sociedad civil: FCD sigue los concejos; la fuente primaria son las actas y "
                "el orden del día de cada concejo. El sitio no se actualiza desde mayo de 2025."
            ),
            "Guayaquil y Cuenca tienen pocos proyectos con fecha y ninguna resolución cargada.",
            (
                "`estado` es la etapa del trámite que registró FCD (iniciativa, informe para primer "
                "o segundo debate, sanción, promulgación); puede no ser la actual."
            ),
        ],
    }
