"""Client for the World Bank's Poverty and Inequality Platform (PIP), public
API at api.worldbank.org/pip/v1, no key. Checked live 2026-11-29
(docs/RESEARCH.md § Quincuagésima segunda pasada).

`GET /pip/v1/pip?country=ECU&year=all` returns one row per survey year with
the poverty rate at the API's default international poverty line, the poverty
gap and severity, the Gini index and the mean and median of the welfare
measure. For Ecuador it gave 29 rows (1987-2025, ~26 KB, one poverty line of 3
per row): the 1987, 1995 and 1998 rows cover urban areas only, and the
`comparable_spell` values (single years up to 2000, then 2003-2006 and
2007-2025) are not comparable with each other. Rates and the Gini come as
fractions (0.0342 is 3.42%). The rows are survey estimates (`fill_gaps` off),
not interpolated years.
"""

from __future__ import annotations

import re
from typing import Any

from helpers.cache import TtlCache
from helpers.intl_http import get_json

_URL = "https://api.worldbank.org/pip/v1/pip"

_data_cache = TtlCache(ttl_seconds=21600.0, max_entries=64)

_COUNTRY = re.compile(r"^[A-Za-z]{3}$")


async def get_pobreza(
    pais: str = "ECU", desde: int | None = None, hasta: int | None = None
) -> dict[str, Any]:
    """Poverty and inequality estimates per survey year for one country (ISO3)."""
    # "all" is three letters too, and the API takes it as every country; this reads one.
    if not _COUNTRY.match(pais) or pais.lower() == "all":
        raise ValueError(f"Código de país inválido: {pais!r} (usa ISO3, p. ej. ECU)")
    if desde is not None and hasta is not None and desde > hasta:
        raise ValueError("`desde` no puede ser mayor que `hasta`.")
    country = pais.upper()
    rows = _data_cache.get(country)
    if rows is None:
        payload = await get_json(_URL, fuente="PIP", params={"country": country, "year": "all"})
        if not isinstance(payload, list):
            raise ValueError("PIP devolvió una respuesta inesperada.")
        rows = payload
        if rows:
            _data_cache.set(country, rows)
    if not rows:
        raise ValueError(f"PIP no tiene estimaciones para {country}.")

    serie = [
        {
            "anio": r.get("reporting_year"),
            "anio_encuesta": r.get("survey_year"),
            "cobertura": r.get("reporting_level"),
            "bienestar": r.get("welfare_type"),
            "encuesta": r.get("survey_acronym"),
            "tramo_comparable": r.get("comparable_spell"),
            "linea_pobreza": r.get("poverty_line"),
            "pobreza": r.get("headcount"),
            "brecha_pobreza": r.get("poverty_gap"),
            "severidad_pobreza": r.get("poverty_severity"),
            "gini": r.get("gini"),
            "media": r.get("mean"),
            "mediana": r.get("median"),
            "poblacion": r.get("reporting_pop"),
        }
        for r in rows
        if (desde is None or (r.get("reporting_year") or 0) >= desde)
        and (hasta is None or (r.get("reporting_year") or 0) <= hasta)
    ]
    # Oldest first; national before urban if a year ever has both.
    serie.sort(key=lambda r: (r["anio"] or 0, r["cobertura"] != "national"))
    return {
        "pais": rows[0].get("country_name") or country,
        "region": rows[0].get("region_name"),
        "total_registros": len(serie),
        "serie": serie,
        "nota": (
            "Estimaciones de años con encuesta, no interpoladas. `pobreza`, `brecha_pobreza`, "
            "`severidad_pobreza` y `gini` son fracciones (0,0342 = 3,42 %); `linea_pobreza` "
            "es la línea internacional por persona al día en dólares PPA que usa la API por "
            "defecto, y `media` y `mediana` van en las mismas unidades. Las filas con "
            "`cobertura` urban solo cubren zonas urbanas, y los tramos de `tramo_comparable` "
            "no son comparables entre sí."
        ),
        "source": "Poverty and Inequality Platform (PIP) — Banco Mundial",
        "url_fuente": f"{_URL}?country={country}&year=all",
    }
