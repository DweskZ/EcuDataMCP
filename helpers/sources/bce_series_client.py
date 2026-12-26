"""Client for the BCE pages (contenido.bce.fin.ec) that publish long data
series as files, outside the índice and Cuentas Nacionales catalogs.

`cobertura` was read in the files on 2026-12-26 (for the payment documents, in
their titles; for the rate ZIPs, in their names). Pages whose files only repeat BCEData groups were left
out: SPNF operations and financing since 2012, external debt movements,
current real exchange rate index, dollar quotations, international rates and
growth forecasts.
"""

from __future__ import annotations

from typing import Any
from urllib.parse import unquote

from helpers.cache import TtlCache
from helpers.csv_reader import download_bytes
from helpers.sources.bce_client import raise_if_rejected
from helpers.sources.bce_cuentas_nacionales_client import _BASE, _extract_archivos
from helpers.text_match import matches_all_words
from helpers.tool_errors import unrecognised_page

_SOURCE_NAME = "Banco Central del Ecuador — Series de datos en archivos"

_PAGINAS = (
    {
        "pagina_id": "tasas-de-interes-operaciones-activas-pasivas-menu-tab",
        "titulo": "Tasas de interés y montos de operaciones activas y pasivas por entidad financiera",
        "categoria": "monetario y financiero",
        "cobertura": (
            "montos mensuales por entidad desde 2019 (XLSX de 10 a 12 MB); tasas "
            "semanales y mensuales desde 2008 (ZIP de 30 a 150 MB)"
        ),
    },
    {
        "pagina_id": "series-de-datos-indicadores-monetarios-y-financieros",
        "titulo": "Encaje, liquidez e indicadores financieros de la banca privada y pública",
        "categoria": "monetario y financiero",
        "cobertura": (
            "indicadores mensuales desde 2002; liquidez doméstica desde 2010, "
            "reservas de liquidez desde 2015 y encaje desde 2022"
        ),
    },
    {
        "pagina_id": "reservas-internacionales-menu-tab",
        "titulo": "Reservas internacionales, serie histórica",
        "categoria": "monetario y financiero",
        "cobertura": "anual desde 1927, mensual desde 1990",
    },
    {
        "pagina_id": "analisis-e-investigacion-medios-de-pago-documentos",
        "titulo": "Documentos estadísticos de medios e infraestructuras de pago",
        "categoria": "sistemas de pago",
        "cobertura": "documentos PDF de 2018 en adelante, con el año en el título",
    },
    {
        "pagina_id": "operaciones-del-sector-publico-no-financiero-spnf-2000-2011",
        "titulo": "Operaciones del Sector Público No Financiero (SPNF), metodología anterior a 2012",
        "categoria": "finanzas públicas",
        "cobertura": "mensual 2000-2011; anual en porcentaje del PIB 1983-2011",
    },
    {
        "pagina_id": "deuda-externa-total",
        "titulo": "Deuda externa total, pública y privada, en dólares y porcentaje del PIB",
        "categoria": "sector externo",
        "cobertura": "anual desde 1950, mensual desde 2008",
    },
    {
        "pagina_id": "serie-historica-deuda-externa",
        "titulo": "Saldos históricos de la deuda externa y su desglose",
        "categoria": "sector externo",
        "cobertura": "anual 1938-1961",
    },
    {
        "pagina_id": "datos-inversion-directa",
        "titulo": "Inversión directa por modalidad, rama de actividad y país de origen",
        "categoria": "sector externo",
        "cobertura": "anual y trimestral desde 2000",
    },
    {
        "pagina_id": "tipo-de-cambio-nominal",
        "titulo": "Tipo de cambio nominal, sucres por dólar",
        "categoria": "sector externo",
        "cobertura": "anual y mensual 1925-2000",
    },
    {
        "pagina_id": "cifras-del-sector-petrolero",
        "titulo": (
            "Cifras del sector petrolero: producción, refinerías, oleoductos, "
            "derivados, exportaciones y precios"
        ),
        "categoria": "petróleo",
        "cobertura": "mensual desde 2007",
    },
    {
        "pagina_id": "noventa-anos-del-banco-central-del-ecuador",
        "titulo": (
            "Noventa años del Banco Central: series históricas monetarias, externas, "
            "fiscales y de producción, precios y población"
        ),
        "categoria": "histórico",
        "cobertura": "anual, desde 1927 hasta 2016 según el cuadro",
    },
)

_archivos_cache = TtlCache(ttl_seconds=21600.0, max_entries=len(_PAGINAS))


def _url(pagina_id: str) -> str:
    return f"{_BASE}/{pagina_id}/"


async def search_series(query: str = "") -> dict[str, Any]:
    """List the verified pages; the list is fixed, so nothing is downloaded."""
    paginas = [
        {**p, "url": _url(p["pagina_id"])}
        for p in _PAGINAS
        if matches_all_words(query, " ".join(p.values()))
    ]
    return {
        "total": len(paginas),
        "total_paginas": len(_PAGINAS),
        "source": _SOURCE_NAME,
        "paginas": paginas,
    }


async def get_archivo(pagina_id: str, max_archivos: int) -> dict[str, Any]:
    """Read the files one page links to today."""
    pagina = next((p for p in _PAGINAS if p["pagina_id"] == pagina_id.strip()), None)
    if pagina is None:
        raise ValueError(
            f"Página de series '{pagina_id}' no encontrada. Usa "
            "search_bce_paginas(catalogo='series') para ver los pagina_id válidos."
        )
    url = _url(pagina["pagina_id"])
    archivos = _archivos_cache.get(url)
    if archivos is None:
        content, truncated = await download_bytes(url)
        if truncated:
            raise ValueError(f"La página {url} superó el límite de descarga.")
        raise_if_rejected(content)
        archivos = _extract_archivos(content.decode("utf-8", errors="replace"))
        if not archivos:
            raise unrecognised_page(f"La página {url} respondió sin enlaces a archivos")
        for archivo in archivos:
            # Some pages title the file outside a link that only says "Abrir".
            if archivo["label"] == "Abrir":
                archivo["label"] = unquote(archivo["url"].rsplit("/", 1)[-1])
        _archivos_cache.set(url, archivos)
    limitado = archivos[: min(max(max_archivos, 1), 200)]
    return {
        "source": _SOURCE_NAME,
        "pagina": {**pagina, "url": url},
        "total_archivos": len(archivos),
        "archivos_mostrados": len(limitado),
        "truncado": len(archivos) > len(limitado),
        "archivos": limitado,
    }
