"""Instituto de Investigaciones de la Ciudad (IIC), Municipio de Quito.

The IIC, created in July 2024 (Resolución ADMQ 029-2024), publishes studies and
bulletins on the Distrito Metropolitano de Quito: labour market ("Boletín
Tendencias del Mercado Laboral", "Mercado Laboral Anual"), poverty by NBI,
housing, ENIGHUR results for the DMQ, census comparisons, urban expansion,
water availability, the "Quiteñas en cifras" series, and others. They are the
institute's analysis, not a statistical release of their own: the figures come
from the sources each document cites.

investigaciones.quito.gob.ec is WordPress and its media API is open; there is
no page that lists every publication, so the API is the listing (checked
2026-11-30: 145 PDFs among 380 files). About two thirds of the PDFs are the
institute's accountability paperwork (CPCCS forms, minutes, POA, budgets,
official letters); those are left out by name.

The server is very slow for files: 10-23 KB/s, it ignores HTTP Range and a
HEAD returns a 2.4 KB HTML page, so read_pdf on a 1-5 MB PDF can take minutes
or time out. The media API itself answers in seconds.
"""

from __future__ import annotations

import html
import json
import re
from typing import Any
from urllib.parse import quote, unquote, urlencode

from helpers.cache import TtlCache
from helpers.download import download_bytes
from helpers.text_match import matches_all_words
from helpers.text_utils import strip_accents

_SITE = "https://investigaciones.quito.gob.ec"
_MEDIA_URL = f"{_SITE}/wp-json/wp/v2/media"
_PER_PAGE = 100
_MAX_PAGES = 5

# Accountability and administrative files, matched on the accent-free title and
# file name. `rdc` is "rendición de cuentas"; IIC-/GADDMQ- numbers are letters.
_ADMIN_RE = re.compile(
    r"cpccs|\brdc\b|rdc20|plan[ _-]de[ _-]trabajo|informe[ _-]narrativo|informe de cumplimiento"
    r"|deliberacion|convocatoria|orden[ _-]del[ _-]dia|\bacta\b|comisi(on|ones)[ _-]mixta"
    r"|presupuesto|\bpoa\b|plan operativo|competencias[ _-]de[ _-]la[ _-]entidad"
    r"|plan[ _-]de[ _-]gobierno|pmdot|formulario|correo|invitaciones|representante ciudadano"
    r"|designacion|aprobacion|\bentrega\b|portada|planme|mesas de trabajo"
    r"|\bpac\b|terminos y condiciones|plan de innovacion|pestana explicativa"
    r"|^(iic|gaddmq)-\S*\d{4}-\d"
)
# "(1)", "-signed-signed", "_vf" and similar upload noise, dropped from titles.
_NOISE_RE = re.compile(r"(\s*\(\d+\))+|(-signed)+|signedsigned\S*|\s*_vf\b|\bvf\b", re.IGNORECASE)

_cache = TtlCache(ttl_seconds=21600.0, max_entries=1, persist="iic_quito")


def _tipo(plain: str) -> str:
    if "boletin" in plain:
        return "boletin"
    if "anexo" in plain:
        return "anexo"
    return "estudio"


def parse_media(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Studies and bulletins from media-API pages, newest upload first.

    The same document uploaded twice (an edited copy, a "-1" file name) is
    listed once, the newest upload.
    """
    out = []
    seen: set[str] = set()
    ordered = sorted(items, key=lambda i: str(i.get("date") or ""), reverse=True)
    for item in ordered:
        url = item.get("source_url") or ""
        name = unquote(url.rsplit("/", 1)[-1])
        if not name.lower().endswith(".pdf"):
            continue
        raw_title = html.unescape((item.get("title") or {}).get("rendered") or "")
        titulo = _NOISE_RE.sub("", raw_title or name[:-4]).replace("_", " ").strip(" .-")
        plain = strip_accents(f"{raw_title} {name}")
        if _ADMIN_RE.search(plain):
            continue
        key = strip_accents(titulo)
        if key in seen:
            continue
        seen.add(key)
        out.append(
            {
                "titulo": titulo,
                # The API can return raw accents in the path; a link must be encoded.
                "url": quote(url, safe=":/%"),
                "formato": "PDF",
                "tipo": _tipo(plain),
                "fecha": str(item.get("date") or "")[:10] or None,
            }
        )
    return out


async def _fetch_fresh() -> list[dict[str, Any]]:
    cached = _cache.get("archivos")
    if cached is not None:
        return cached
    items: list[dict[str, Any]] = []
    for page in range(1, _MAX_PAGES + 1):
        query = urlencode(
            {
                "mime_type": "application/pdf",
                "per_page": _PER_PAGE,
                "page": page,
                "_fields": "date,title,source_url",
            }
        )
        raw, truncated = await download_bytes(
            # WordPress answers 400 past the last page; on page 1 it is an
            # API error, not an empty catalog.
            f"{_MEDIA_URL}?{query}",
            raise_for_status=frozenset({400}) if page > 1 else True,
        )
        if truncated:
            raise ValueError(
                "La API de medios de investigaciones.quito.gob.ec superó el límite de descarga."
            )
        batch = json.loads(raw.decode("utf-8", errors="replace"))
        if not isinstance(batch, list):
            if page == 1:
                raise ValueError(
                    "La API de medios de investigaciones.quito.gob.ec no devolvió la lista de "
                    "archivos. Reintenta más tarde."
                )
            break  # 400 past the last page
        items.extend(batch)
        if len(batch) < _PER_PAGE:
            break
    archivos = parse_media(items)
    if archivos:
        _cache.set("archivos", archivos)
    return archivos


async def _fetch() -> list[dict[str, Any]]:
    """Fresh fetch, or the last good copy when the source fails (see TtlCache.serve_stale)."""
    try:
        return await _fetch_fresh()
    except Exception as exc:
        stale = _cache.serve_stale("archivos", exc)
        if stale is None:
            raise
        return stale


async def search_publicaciones(query: str = "") -> dict[str, Any]:
    """IIC studies and bulletins, filtered by free text (accent-insensitive)."""
    archivos = [a for a in await _fetch() if matches_all_words(query, a["titulo"], a["tipo"])]
    return {
        "source": "Instituto de Investigaciones de la Ciudad (IIC), Municipio de Quito",
        "url_fuente": _SITE,
        "nota": (
            "Estudios y boletines del IIC sobre el DMQ (mercado laboral, pobreza, vivienda, "
            "ENIGHUR, censo, expansión urbana...). Son análisis del instituto: las cifras vienen "
            "de las fuentes que cita cada documento (para una cifra oficial, ve a esa fuente). "
            "`fecha` es cuando se subió el PDF. El servidor entrega los archivos muy lento "
            "(10-23 KB/s, sin HTTP Range): read_pdf puede tardar minutos o agotar el tiempo con "
            "un PDF de más de 1 MB. No se listan los documentos de rendición de cuentas."
        ),
        "archivos": archivos,
    }
