"""What the GeoServer clients share (IGM, INAMHI and the MAG geoportal).

The WFS-only source (IGM) is an open GeoServer read the same way: GetCapabilities lists the
feature types, DescribeFeatureType names a layer's attributes, and GetFeature
returns a bounded sample asked for without geometry. `who` is the source's
name as it reads after "del" in a Spanish message ("IGM", "Ministerio de
Ambiente").
"""

from __future__ import annotations

import json
import logging
from collections.abc import Awaitable, Callable
from typing import Any
from urllib.parse import urlencode
from xml.etree import ElementTree as ET

from helpers.cache import TtlCache
from helpers.csv_reader import download_bytes
from helpers.logging import MAIN_LOGGER_NAME
from helpers.zona_geo import Zona

logger = logging.getLogger(MAIN_LOGGER_NAME)


def local(tag: str) -> str:
    """An XML tag without its namespace."""
    return tag.rsplit("}", 1)[-1]


def capabilities_root(xml_bytes: bytes, expected: str) -> ET.Element:
    """The root of a GetCapabilities reply, `expected` being its tag.

    GeoServer reports an error as another XML document under HTTP 200, which
    would otherwise parse as a service without layers.
    """
    root = ET.fromstring(xml_bytes)
    if local(root.tag) != expected:
        raise ValueError(f"GetCapabilities no devolvió el catálogo: {_exception_text(xml_bytes)}")
    return root


def capabilities_url(base: str) -> str:
    return f"{base}?" + urlencode(
        {"service": "WFS", "version": "2.0.0", "request": "GetCapabilities"}
    )


def parse_feature_types(
    xml_bytes: bytes, excluded_prefixes: tuple[str, ...], extra: dict[str, Any] | None = None
) -> list[dict[str, Any]]:
    """WFS 2.0 GetCapabilities → catalog entries, `excluded_prefixes` workspaces dropped.

    `extra` is added to every entry, after the abstract.
    """
    root = capabilities_root(xml_bytes, "WFS_Capabilities")
    entries = []
    for feature_type in root.iter():
        if local(feature_type.tag) != "FeatureType":
            continue
        fields: dict[str, Any] = {}
        bbox = None
        for child in feature_type:
            tag = local(child.tag)
            if tag in ("Name", "Title", "Abstract") and child.text:
                fields[tag] = child.text.strip()
            elif tag == "WGS84BoundingBox":
                corners = {local(c.tag): [float(v) for v in (c.text or "").split()] for c in child}
                lower, upper = corners.get("LowerCorner"), corners.get("UpperCorner")
                if lower and upper and len(lower) == 2 and len(upper) == 2:
                    bbox = {"minx": lower[0], "miny": lower[1], "maxx": upper[0], "maxy": upper[1]}
        name = fields.get("Name")
        if not name or name.startswith(excluded_prefixes):
            continue
        entries.append(
            {
                "name": name,
                "title": fields.get("Title") or name,
                "abstract": fields.get("Abstract") or None,
                **(extra or {}),
                "bbox_geografico": bbox,
                "wfs_disponible": True,
            }
        )
    return entries


async def or_stale(
    cache: TtlCache, fresh: Callable[[], Awaitable[list[dict[str, Any]]]]
) -> list[dict[str, Any]]:
    """`fresh()`, or the last good catalog when the source fails (TtlCache.serve_stale)."""
    try:
        return await fresh()
    except Exception as exc:
        stale = cache.serve_stale("catalog", exc)
        if stale is None:
            raise
        return stale


def _exception_text(raw: bytes) -> str:
    message = raw.decode("utf-8", errors="replace")[:300]
    try:
        root = ET.fromstring(raw)
        text = next(
            (
                el.text
                for el in root.iter()
                if local(el.tag) in ("ExceptionText", "ServiceException") and el.text
            ),
            None,
        )
        return text.strip() if text else message
    except ET.ParseError:
        return message


async def _get_json(url: str, what: str, who: str) -> dict[str, Any]:
    raw, truncated = await download_bytes(url)
    if truncated:
        raise ValueError(
            f"La respuesta {what} del {who} superó el límite de descarga; reduce count."
        )
    try:
        return json.loads(raw.decode("utf-8", errors="replace"))
    except json.JSONDecodeError as exc:
        # GeoServer reports errors as an XML ows:ExceptionReport even when JSON was asked for.
        raise ValueError(f"{what} falló: {_exception_text(raw)}") from exc


def _total(payload: dict[str, Any]) -> int | str | None:
    """Features matching the request; 0 is an answer, not a missing value."""
    matched = payload.get("numberMatched")
    return payload.get("totalFeatures") if matched is None else matched


def zona_fields(zona: Zona | None) -> dict[str, str]:
    """What a result says about its spatial filter."""
    if zona is None:
        return {}
    return {
        "zona": zona.describe(),
        "aviso": (
            "En WFS la caja puede incluir líneas y polígonos cuyo rectángulo envolvente la "
            "toca aunque su forma no."
        ),
    }


async def feature_sample(
    base: str, layer_name: str, count: int, who: str, zona: Zona | None = None
) -> dict[str, Any]:
    """A layer's attribute names and `count` features without geometry.

    Returns the fields every WFS client reports the same way: `tipo_geometria`,
    `campos`, `total_features_en_capa`, `features_devueltas`, `features` and
    `url_consulta`.
    """
    describe = await _get_json(
        f"{base}?"
        + urlencode(
            {
                "service": "WFS",
                "version": "2.0.0",
                "request": "DescribeFeatureType",
                "typeNames": layer_name,
                "outputFormat": "application/json",
            }
        ),
        "DescribeFeatureType",
        who,
    )
    props = ((describe.get("featureTypes") or [{}])[0]).get("properties") or []
    geometry = next((p for p in props if str(p.get("type", "")).startswith("gml:")), None)
    campos = [p["name"] for p in props if p is not geometry and p.get("name")]

    params = {
        "service": "WFS",
        "version": "2.0.0",
        "request": "GetFeature",
        "typeNames": layer_name,
        "count": count,
        "outputFormat": "application/json",
        "srsName": "EPSG:4326",
    }
    if campos:
        params["propertyName"] = ",".join(campos)
    if zona:
        params.update(zona.wfs_params())
    url = f"{base}?" + urlencode(params)
    logger.info("Consultando GetFeature del %s para la capa %s (count=%d)", who, layer_name, count)
    payload = await _get_json(url, "GetFeature", who)

    tipo = geometry.get("localType") if geometry else None
    features = [
        {"id": f.get("id"), "tipo_geometria": tipo, "propiedades": f.get("properties") or {}}
        for f in payload.get("features") or []
    ]
    return {
        "tipo_geometria": tipo,
        "campos": campos,
        "total_features_en_capa": _total(payload),
        "features_devueltas": len(features),
        "features": features,
        "url_consulta": url,
    }


_WMS_NS = {"wms": "http://www.opengis.net/wms"}


def parse_wms_layers(xml_bytes: bytes) -> list[dict[str, Any]]:
    """WMS 1.3 GetCapabilities → one entry per named layer under the root layer."""
    root = capabilities_root(xml_bytes, "WMS_Capabilities")
    capability = root.find("wms:Capability", _WMS_NS)
    top_layer = None if capability is None else capability.find("wms:Layer", _WMS_NS)
    if top_layer is None:
        return []

    layers: list[dict[str, Any]] = []
    for layer_el in top_layer.findall("wms:Layer", _WMS_NS):
        name_el = layer_el.find("wms:Name", _WMS_NS)
        if name_el is None or not (name_el.text and name_el.text.strip()):
            continue
        name = name_el.text.strip()
        title_el = layer_el.find("wms:Title", _WMS_NS)
        abstract_el = layer_el.find("wms:Abstract", _WMS_NS)
        bbox_el = layer_el.find("wms:EX_GeographicBoundingBox", _WMS_NS)
        layers.append(
            {
                "name": name,
                "title": title_el.text.strip() if title_el is not None and title_el.text else name,
                "abstract": (
                    abstract_el.text.strip()
                    if abstract_el is not None and abstract_el.text
                    else None
                ),
                "crs": sorted(
                    {c.text.strip() for c in layer_el.findall("wms:CRS", _WMS_NS) if c.text}
                ),
                "bbox_geografico": (
                    None
                    if bbox_el is None
                    else {local(c.tag): float(c.text) for c in bbox_el if c.text is not None}
                ),
            }
        )
    return layers


async def feature_attributes(url: str, label: str) -> dict[str, Any]:
    """GET a WFS GetFeature URL (JSON) and keep each feature's attributes.

    Geometry coordinates can be tens of KB per feature, so only the geometry
    type is kept. `label` names the layer in error messages.
    """
    raw, truncated = await download_bytes(url)
    if truncated:
        raise ValueError(
            f"La respuesta GetFeature de '{label}' superó el límite de descarga; "
            "reduce el parámetro count."
        )
    try:
        payload = json.loads(raw.decode("utf-8", errors="replace"))
    except json.JSONDecodeError as exc:
        # GeoServer reports errors as an XML ows:ExceptionReport even when JSON was asked for.
        raise ValueError(f"GetFeature falló para '{label}': {_exception_text(raw)}") from exc
    features = [
        {
            "id": f.get("id"),
            "tipo_geometria": (f.get("geometry") or {}).get("type"),
            "propiedades": f.get("properties") or {},
        }
        for f in payload.get("features") or []
    ]
    return {
        "total_features_en_capa": _total(payload),
        "features_devueltas": len(features),
        "features": features,
        "url_consulta": url,
    }
