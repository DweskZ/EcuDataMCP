"""Client for the Ministry of Environment's spatial data infrastructure (GeoServer WFS).

The Ministerio de Ambiente y Energía (formerly MAATE) serves its environmental
layers from an open GeoServer at `ide.ambiente.gob.ec:8080/geoserver`, found
through the `config.js` of its interactive map
(`http://ide.ambiente.gob.ec/mapainteractivo/`, an nfms4redd portal) and
confirmed live 2026-11-24, no login. WFS 2.0.0 GetCapabilities lists 94
feature types: 93 in the ministry's `mae_ide` workspace and GeoServer's own
`tiger` demo layer, which is left out. They include:

- land cover (`v_ff010_cobertura_vegetal_<año>_a`) for 1990, 2000, 2008, 2014,
  2016, 2018, 2020, 2022 and 2024;
- deforestation by period (`v_fc010_deforestacion_<desde>_<hasta>_a`),
  1990-2024;
- the protected-area system (`v_fa210_snap_a`, 81 areas, and a Galápagos
  layer), protective forests and vegetation, carbon by forest stratum,
  ecosystems, protected springs, and mining contamination 2009-2023.

The service answers over plain HTTP on port 8080 only; the HTTPS host does not
answer. Polygon layers are large (2024 land cover has 290,004 features), so
feature samples never carry geometry: DescribeFeatureType names the
attributes and GetFeature asks only for the non-geometry ones (`propertyName`).
Same discovery-plus-sample scope as helpers/sources/igm_client.py; the GetCapabilities
catalog is cached on disk and served stale when the host is down.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from helpers import wfs_common
from helpers.cache import TtlCache
from helpers.csv_reader import download_bytes
from helpers.logging import MAIN_LOGGER_NAME
from helpers.text_utils import strip_accents as _strip

logger = logging.getLogger(MAIN_LOGGER_NAME)

_PORTAL = "http://ide.ambiente.gob.ec/mapainteractivo/"
_WFS_URL = "http://ide.ambiente.gob.ec:8080/geoserver/ows"
_WHO = "Ministerio de Ambiente"
# GeoServer ships a demo workspace; it is not the ministry's data.
_EXCLUDED_WORKSPACES = ("tiger:",)

MAX_FEATURE_COUNT = 20
_DEFAULT_FEATURE_COUNT = 5

_catalog_cache = TtlCache(ttl_seconds=43200.0, max_entries=1, persist="maate_catalogo")
_fetch_lock = asyncio.Lock()


def parse_feature_types(xml_bytes: bytes) -> list[dict[str, Any]]:
    """WFS 2.0 GetCapabilities → catalog entries, the demo workspace dropped."""
    return wfs_common.parse_feature_types(xml_bytes, _EXCLUDED_WORKSPACES)


async def _fetch_catalog_fresh() -> list[dict[str, Any]]:
    cached = _catalog_cache.get("catalog")
    if cached is not None:
        return cached
    async with _fetch_lock:
        cached = _catalog_cache.get("catalog")
        if cached is not None:
            return cached
        logger.info("Descargando GetCapabilities WFS del Ministerio de Ambiente")
        raw, truncated = await download_bytes(wfs_common.capabilities_url(_WFS_URL))
        if truncated:
            raise ValueError(
                "El GetCapabilities WFS del Ministerio de Ambiente superó el límite de descarga."
            )
        catalog = sorted(parse_feature_types(raw), key=lambda e: e["name"])
        if catalog:
            _catalog_cache.set("catalog", catalog)
        return catalog


async def _fetch_catalog() -> list[dict[str, Any]]:
    return await wfs_common.or_stale(_catalog_cache, _fetch_catalog_fresh)


async def search_capas(query: str = "") -> dict[str, Any]:
    """List layers matching ``query`` (name, title, abstract; accent-insensitive).

    Every word of the query must appear somewhere in the layer's name, title or
    abstract, so "deforestacion 22" finds ``v_fc010_deforestacion_22_24_a``
    (names use underscores, so the whole phrase would never be a substring).
    """
    catalog = await _fetch_catalog()
    words = _strip(query).split()
    matched = [
        e
        for e in catalog
        if all(word in _strip(f"{e['name']} {e['title']} {e['abstract'] or ''}") for word in words)
    ]
    return {
        "total": len(matched),
        "total_en_catalogo": len(catalog),
        "total_con_wfs": len(catalog),
        "source": "Ministerio de Ambiente y Energía — IDE (GeoServer WFS)",
        "url_fuente": _PORTAL,
        "capas": matched,
    }


async def get_layer_features(
    layer_name: str, count: int = _DEFAULT_FEATURE_COUNT
) -> dict[str, Any]:
    """A bounded sample of a layer's attributes (no geometry), via WFS GetFeature."""
    catalog = await _fetch_catalog()
    entry = next((e for e in catalog if e["name"] == layer_name), None)
    if entry is None:
        raise ValueError(
            f"Capa '{layer_name}' no encontrada en el catálogo del Ministerio de Ambiente. "
            "Usa search_capas_geo(fuente='maate') para ver los nombres (con su prefijo mae_ide:)."
        )
    sample = await wfs_common.feature_sample(
        _WFS_URL, layer_name, max(1, min(count, MAX_FEATURE_COUNT)), _WHO
    )
    url = sample.pop("url_consulta")
    return {
        "capa": layer_name,
        "titulo": entry["title"],
        **sample,
        "nota": (
            "Solo atributos: la geometría se omite (las capas de cobertura y deforestación "
            "tienen cientos de miles de polígonos). Para la geometría usa el WFS directamente "
            "con outputFormat=application/json o SHAPE-ZIP. El servicio responde solo por HTTP, "
            "puerto 8080."
        ),
        "url_consulta": url,
    }
