"""Curated pointer to three BIINEC environmental modules that are easy to miss.

BIINEC (aplicaciones3.ecuadorencifras.gob.ec/BIINEC-war) mostly duplicates
ANDA and ecuadorencifras.gob.ec/estadisticas/ behind a much costlier JSF
session flow (multi-step ViewState postbacks, no static download URLs) — see
RESEARCH.md § Ecuador en Cifras. This is a small, manually-verified list of
modules missing from ANDA and from the topic menu. They were once believed to
exist only in BIINEC, but INEC also publishes nearly every year as a post on
Ecuador en Cifras, with databases: each entry names those posts (checked live
2026-12-25) and, in `anios_solo_biinec`, the years no post was found for.
Anything not in this list should be searched on the site directly — this is
deliberately not a live scraper or a general BIINEC client.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

from helpers.text_utils import strip_accents as _strip_accents

BIINEC_URL = "https://aplicaciones3.ecuadorencifras.gob.ec/BIINEC-war/index.xhtml"

_DATA_PATH = Path(__file__).resolve().parents[1] / "data" / "biinec_extras.json"


@lru_cache(maxsize=1)
def list_extras() -> list[dict[str, Any]]:
    with _DATA_PATH.open(encoding="utf-8") as fh:
        return list(json.load(fh))


def search_extras(query: str = "") -> list[dict[str, Any]]:
    """Entries whose name/description contain every query word (accent-insensitive)."""
    words = _strip_accents(query).split()
    return [
        item
        for item in list_extras()
        if all(w in _strip_accents(f"{item['nombre']} {item['descripcion']}") for w in words)
    ]
