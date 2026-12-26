"""Client for the Instituto Geográfico Militar's geoportal (GeoServer WFS).

`www.geoportaligm.gob.ec` serves Ecuador's official base cartography as open
WFS 2.0 (confirmed live 2026-11-04 and 2026-11-07, no login):

- `/nacional/wfs`: 68 layers, 1:1,000,000 national cartography 2024
  (`nacional_2024`: boundaries, settlements, roads, rivers, contours, EEZ...)
  plus older `igm` layers.
- `/50k/wfs`: 629 layers at 1:50,000 (`actualizada`, `galapagos50k`, `igm`)
  and 124 in `igm_reservada`, which answer 401 and are left out.
- `/25k/wfs`: 164 layers at 1:25,000 (`igm`).

Native CRS is EPSG:32717; `srsName=EPSG:4326` works. One province polygon is
about 1.5 MB, so feature samples never carry geometry: DescribeFeatureType
names the attributes, and GetFeature asks only for the non-geometry ones
(`propertyName`), which comes back with `geometry: null` and a few KB.
Same discovery-plus-sample scope as helpers/sources/inamhi_client.py; the
GetCapabilities catalog is cached on disk and served stale when the host
is down. The free 1:1M downloads on the portal are `.rar` (excluded).
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from helpers import wfs_common
from helpers.cache import TtlCache
from helpers.csv_reader import download_bytes
from helpers.logging import MAIN_LOGGER_NAME
from helpers.text_match import matches_all_words
from helpers.text_utils import strip_accents as _strip
from helpers.zona_geo import Zona

logger = logging.getLogger(MAIN_LOGGER_NAME)

_BASE = "https://www.geoportaligm.gob.ec"
_WHO = "IGM"
SERVICIOS = {
    "nacional": "Cartografía nacional 1:1.000.000 (2024)",
    "50k": "Cartografía 1:50.000",
    "25k": "Cartografía 1:25.000",
}
_RESTRICTED_WORKSPACES = ("igm_reservada:",)

MAX_FEATURE_COUNT = 20
_DEFAULT_FEATURE_COUNT = 5

_catalog_cache = TtlCache(ttl_seconds=43200.0, max_entries=1, persist="igm_catalogo")
_fetch_lock = asyncio.Lock()


def _wfs_url(servicio: str) -> str:
    return f"{_BASE}/{servicio}/wfs"


def parse_feature_types(xml_bytes: bytes, servicio: str) -> list[dict[str, Any]]:
    """WFS 2.0 GetCapabilities → catalog entries, restricted workspaces dropped."""
    return wfs_common.parse_feature_types(
        xml_bytes, _RESTRICTED_WORKSPACES, {"servicio": servicio, "escala": SERVICIOS[servicio]}
    )


async def _fetch_catalog_fresh() -> list[dict[str, Any]]:
    cached = _catalog_cache.get("catalog")
    if cached is not None:
        return cached
    async with _fetch_lock:
        cached = _catalog_cache.get("catalog")
        if cached is not None:
            return cached
        catalog: list[dict[str, Any]] = []
        for servicio in SERVICIOS:
            logger.info("Descargando GetCapabilities WFS del IGM (%s)", servicio)
            raw, truncated = await download_bytes(wfs_common.capabilities_url(_wfs_url(servicio)))
            if truncated:
                raise ValueError(
                    f"El GetCapabilities WFS del IGM ({servicio}) superó el límite de descarga."
                )
            entries = parse_feature_types(raw, servicio)
            if not entries:
                # Each scale holds dozens of layers, so none means a failed reply.
                raise ValueError(
                    f"El WFS del IGM ({servicio}) respondió sin capas; esto no significa que no "
                    "existan. Reintenta luego."
                )
            catalog.extend(entries)
        catalog.sort(key=lambda e: (list(SERVICIOS).index(e["servicio"]), e["name"]))
        _catalog_cache.set("catalog", catalog)
        return catalog


async def _fetch_catalog() -> list[dict[str, Any]]:
    return await wfs_common.or_stale(_catalog_cache, _fetch_catalog_fresh)


async def search_capas(query: str = "", servicio: str = "") -> dict[str, Any]:
    """List IGM layers matching ``query`` (name, title, abstract; accent-insensitive).

    ``servicio`` (nacional, 50k, 25k) narrows to one scale; a word in
    ``query`` such as "50k" does not.
    """
    if servicio and servicio not in SERVICIOS:
        raise ValueError(f"servicio debe ser uno de: {', '.join(SERVICIOS)}")
    catalog = await _fetch_catalog()
    q = _strip(query)
    matched = [
        e
        for e in catalog
        if (not servicio or e["servicio"] == servicio)
        and (
            not q
            or q in _strip(e["name"])
            or q in _strip(e["title"])
            or q in _strip(e["abstract"])
            or matches_all_words(query, e["name"], e["title"], e["abstract"])
        )
    ]
    return {
        "total": len(matched),
        "total_en_catalogo": len(catalog),
        "total_con_wfs": len(catalog),
        "por_servicio": {s: sum(1 for e in catalog if e["servicio"] == s) for s in SERVICIOS},
        "source": "IGM — Geoportal (GeoServer WFS)",
        "url_fuente": f"{_BASE}/portal/",
        "capas": matched,
    }


async def get_layer_features(
    layer_name: str, count: int = _DEFAULT_FEATURE_COUNT, zona: Zona | None = None
) -> dict[str, Any]:
    """A bounded sample of a layer's attributes (no geometry), via WFS GetFeature."""
    catalog = await _fetch_catalog()
    entry = next((e for e in catalog if e["name"] == layer_name), None)
    if entry is None:
        if layer_name.startswith(_RESTRICTED_WORKSPACES):
            raise ValueError(f"La capa '{layer_name}' es reservada en el IGM (pide credenciales).")
        raise ValueError(
            f"Capa '{layer_name}' no encontrada en el catálogo del IGM. "
            "Usa search_capas_geo(fuente='igm') para ver los nombres (con su prefijo)."
        )
    sample = await wfs_common.feature_sample(
        _wfs_url(entry["servicio"]), layer_name, max(1, min(count, MAX_FEATURE_COUNT)), _WHO, zona
    )
    url = sample.pop("url_consulta")
    return {
        "capa": layer_name,
        "titulo": entry["title"],
        "servicio": entry["servicio"],
        "escala": entry["escala"],
        **wfs_common.zona_fields(zona),
        **sample,
        "nota": (
            "Solo atributos: la geometría se omite (una provincia pesa ~1,5 MB). "
            "Para la geometría usa el WFS directamente con outputFormat=application/json "
            "o SHAPE-ZIP."
        ),
        "url_consulta": url,
    }
