"""The spatial filter of get_capa_geo_datos: a box, or a point and a radius.

Everything is WGS84 longitude, latitude. Ecuador's longitudes (-92.5 to -75)
and latitudes (-5.1 to 1.8) do not overlap, so a swapped pair is always
detected instead of being read as another place.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

# Mainland, Galápagos and the sea between them.
_LON = (-92.5, -75.0)
_LAT = (-5.1, 1.8)
MAX_RADIO_KM = 200.0

_FORMATO = (
    "`zona` va en grados WGS84, longitud primero: 'lon_min,lat_min,lon_max,lat_max' "
    "(ej. -78.6,-0.35,-78.4,0.0) o 'lon,lat,radio_km' (ej. -78.5,-0.2,5)."
)


@dataclass(frozen=True)
class Zona:
    """`caja` is (lon_min, lat_min, lon_max, lat_max); `punto` is (lon, lat)."""

    caja: tuple[float, float, float, float] | None = None
    punto: tuple[float, float] | None = None
    radio_km: float | None = None

    def describe(self) -> str:
        if self.caja:
            return f"caja lon {self.caja[0]:g} a {self.caja[2]:g}, lat {self.caja[1]:g} a {self.caja[3]:g}"
        assert self.punto and self.radio_km  # parse_zona sets a box or a circle
        return f"a {self.radio_km:g} km de lon {self.punto[0]:g}, lat {self.punto[1]:g}"

    def arcgis_params(self) -> dict[str, str]:
        base = {"inSR": "4326", "spatialRel": "esriSpatialRelIntersects"}
        if self.caja:
            return {
                **base,
                "geometry": ",".join(map(repr, self.caja)),
                "geometryType": "esriGeometryEnvelope",
            }
        assert self.punto and self.radio_km  # parse_zona sets a box or a circle
        return {
            **base,
            "geometry": ",".join(map(repr, self.punto)),
            "geometryType": "esriGeometryPoint",
            "distance": repr(self.radio_km * 1000),
            "units": "esriSRUnit_Meter",
        }

    def wfs_params(self) -> dict[str, str]:
        """The WFS 2.0 `bbox`, with the CRS URN, whose axis order is latitude first.

        Longitude first with this URN gives 0 features and no error (checked
        on IGM, INAMHI and MAG, 2026-12-25). There is no portable radius in
        WFS: GeoServer's DWithin measures in the layer's own units.
        """
        if self.caja is None:
            assert self.punto and self.radio_km  # parse_zona sets a box or a circle
            lon, lat = self.punto
            dlat = self.radio_km / 110.57
            dlon = self.radio_km / (111.32 * math.cos(math.radians(lat)))
            caja = (
                max(lon - dlon, _LON[0]),
                max(lat - dlat, _LAT[0]),
                min(lon + dlon, _LON[1]),
                min(lat + dlat, _LAT[1]),
            )
            raise ValueError(
                "inamhi, mag e igm (WFS) no filtran por radio; usa la caja que lo contiene: "
                f"zona='{','.join(f'{v:.4f}' for v in caja)}'."
            )
        lon_min, lat_min, lon_max, lat_max = self.caja
        return {
            "bbox": f"{lat_min!r},{lon_min!r},{lat_max!r},{lon_max!r},urn:ogc:def:crs:EPSG::4326"
        }


def _check_point(lon: float, lat: float) -> None:
    if _LON[0] <= lon <= _LON[1] and _LAT[0] <= lat <= _LAT[1]:
        return
    if _LON[0] <= lat <= _LON[1] and _LAT[0] <= lon <= _LAT[1]:
        raise ValueError(
            f"Coordenadas invertidas ({lon:g},{lat:g}): la longitud va primero. {_FORMATO}"
        )
    raise ValueError(
        f"El punto lon {lon:g}, lat {lat:g} está fuera de Ecuador (longitud {_LON[0]:g} a "
        f"{_LON[1]:g}, latitud {_LAT[0]:g} a {_LAT[1]:g}). {_FORMATO}"
    )


def parse_zona(texto: str) -> Zona | None:
    """Read the `zona` parameter; empty means no spatial filter."""
    if not texto.strip():
        return None
    try:
        nums = [float(p) for p in texto.split(",")]
    except ValueError:
        raise ValueError(f"No se entiende zona='{texto}'. {_FORMATO}") from None
    if len(nums) not in (3, 4) or not all(map(math.isfinite, nums)):
        raise ValueError(f"No se entiende zona='{texto}'. {_FORMATO}")

    _check_point(nums[0], nums[1])
    if len(nums) == 3:
        if not 0 < nums[2] <= MAX_RADIO_KM:
            raise ValueError(
                f"El radio va en kilómetros, mayor que 0 y hasta {MAX_RADIO_KM:g}; "
                f"se recibió {nums[2]:g}."
            )
        return Zona(punto=(nums[0], nums[1]), radio_km=nums[2])
    _check_point(nums[2], nums[3])
    if nums[0] >= nums[2] or nums[1] >= nums[3]:
        raise ValueError(
            f"Caja invertida o vacía: el mínimo debe ser menor que el máximo en ambos ejes. {_FORMATO}"
        )
    return Zona(caja=(nums[0], nums[1], nums[2], nums[3]))
