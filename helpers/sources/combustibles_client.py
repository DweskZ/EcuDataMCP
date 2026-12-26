"""Client for EP Petroecuador's fuel prices ("Precios de venta de combustibles").

Confirmed live 2026-12-26, two WordPress pages:
- `?p=8062` links the PDFs in force: "Automotriz - Pesquero" (monthly, from the
  12th) and "Aéreo" (jet fuel, weekly).
- `?p=20421` ("Otros") is a year/month table of "Estructura de precios" PDFs
  since January 2018, one per month with every sector; a month revised midway
  has a second link ("Mayo (3)").

The PDFs have a text layer and one row per product. pypdf's layout mode keeps
the sector headings above their rows; the default mode puts them at the end.
A document holds several tables, each starting with a "DECRETO(S) EJECUTIVO(S)"
line and with its own IVA rate, validity dates and price type, so those are
carried from line to line. Decimal marks alternate between comma and point
("4,210225", "1,434.183949"), always with six decimals.
"""

from __future__ import annotations

import asyncio
import calendar
import io
import re
from datetime import date
from html import unescape
from typing import Any
from urllib.parse import urljoin

import httpx
from pypdf import PdfReader
from pypdf.errors import PyPdfError

from helpers.cache import TtlCache
from helpers.download import download_bytes
from helpers.tabular import run_parser_off_loop
from helpers.text_match import matches_all_words
from helpers.text_utils import month_number
from helpers.tool_errors import unrecognised_page

_BASE = "https://www.eppetroecuador.ec/"
VIGENTES_URL = f"{_BASE}?p=8062"
HISTORICO_URL = f"{_BASE}?p=20421"
_SOURCE = "EP Petroecuador — Precios de venta de combustibles, eppetroecuador.ec"
_NOTA = (
    "Precios de venta en terminal para las comercializadoras, no el precio al público de la "
    "gasolinera. En USD por la unidad de cada fila."
)

# Pages and parsed PDFs. Six hours: the aviation price changes every week and
# a download.php link can start serving a corrected file.
_cache = TtlCache(ttl_seconds=21600.0, max_entries=200)
_MAX_PARALLEL = 4

_CONTENT_RE = re.compile(r'<section id="postcontent".*?</section>', re.DOTALL)
_ROW_RE = re.compile(r"<tr\b.*?</tr>", re.DOTALL)
_YEAR_RE = re.compile(r"<strong>\s*(20\d{2})\s*</strong>")
_LINK_RE = re.compile(r'<a\s[^>]*?href="([^"]+)"[^>]*>(.*?)</a>', re.DOTALL)
_TAG_RE = re.compile(r"<[^>]+>")

_UNIDADES = {
    "galones": "USD/galón",
    "kilogramos": "USD/kg",
    "millón de btus": "USD/millón de BTU",
    "toneladas": "USD/tonelada",
}
_PRECIO_RE = re.compile(
    rf"^\s*(?P<producto>\S.*?)\s+(?P<unidad>{'|'.join(_UNIDADES)})"
    r"\s*\$\s*(?P<entero>\d[\d.,]*)[.,](?P<decimales>\d{6})\s*$",
    re.IGNORECASE,
)
_SECTOR_RE = re.compile(r"^\s*SECTOR(?:ES)?\s+(\S.*?)\s*$")
_IVA_RE = re.compile(r"Incluye\s+el\s+(\d+)\s*%")
_VIGENCIA_RE = re.compile(r"PERIODO DE VIGENCIA:\s*(.+?)(?:\s{2,}|$)")
_DIA = r"(\d{1,2})(?:\s+(?:DE\s+)?([A-Z]+))?(?:\s+(?:DEL?\s+)?(\d{4}))?"
_RANGO_RE = re.compile(rf"^DEL?\s+{_DIA}\s+AL\s+{_DIA}$")
_DESDE_RE = re.compile(rf"^A PARTIR DEL?\s+{_DIA}$")
_MES_RE = re.compile(r"^([A-Z]+)\s+(?:DEL?\s+)?(\d{4})$")


def _fechas(texto: str) -> tuple[str | None, str | None]:
    """ISO start and end of a validity text; None for what it does not state."""
    texto = " ".join(texto.upper().split())
    try:
        if m := _RANGO_RE.match(texto):
            d1, mes1, a1, d2, mes2, a2 = m.groups()
            fin = date(int(a2), month_number(mes2) or 0, int(d2))
            # "DEL 24 AL 30 DE DICIEMBRE DE 2026" states month and year once.
            mes = month_number(mes1) or 0 if mes1 else fin.month
            anio = int(a1) if a1 else fin.year - (mes > fin.month)
            return date(anio, mes, int(d1)).isoformat(), fin.isoformat()
        if m := _DESDE_RE.match(texto):
            return date(int(m[3]), month_number(m[2]) or 0, int(m[1])).isoformat(), None
        if m := _MES_RE.match(texto):
            anio, mes = int(m[2]), month_number(m[1]) or 0
            fin = date(anio, mes, calendar.monthrange(anio, mes)[1])
            return fin.replace(day=1).isoformat(), fin.isoformat()
    except (TypeError, ValueError):
        pass
    return None, None


def parse_precios(raw: bytes) -> dict[str, Any]:
    """Price rows of one PDF, plus the lines with a price that could not be read."""
    try:
        paginas = [
            p.extract_text(extraction_mode="layout") for p in PdfReader(io.BytesIO(raw)).pages
        ]
    except PyPdfError as e:
        raise ValueError("el archivo no se pudo leer como PDF") from e

    precios: list[dict[str, Any]] = []
    no_leidas: list[str] = []
    sector = tipo = vigencia = desde = hasta = None
    iva: int | None = None
    for linea in "\n".join(paginas).splitlines():
        if m := _PRECIO_RE.match(linea):
            entero = re.sub(r"[.,]", "", m["entero"])
            precios.append(
                {
                    # The PDFs always misspell this one; a search for "diesel" must find it.
                    "producto": re.sub(r"^DESEL\b", "DIESEL", " ".join(m["producto"].split())),
                    "sector": sector,
                    "precio": float(f"{entero}.{m['decimales']}"),
                    "unidad": _UNIDADES[m["unidad"].lower()],
                    "iva_incluido_pct": iva,
                    "tipo_precio": tipo,
                    "vigencia_desde": desde,
                    "vigencia_hasta": hasta,
                    "vigencia": vigencia,
                }
            )
            continue
        if "$ " in linea and re.search(r"\d", linea):
            no_leidas.append(" ".join(linea.split()))
            continue
        if re.match(r"\s*DECRETOS? EJECUTIVOS?", linea):
            sector = None
        if m := _VIGENCIA_RE.search(linea):
            vigencia = m[1]
            desde, hasta = _fechas(vigencia)
        if "PRECIO EN TERMINAL" in linea:
            tipo, iva = "en terminal", None
        elif "PRECIO DE VENTA AL" in linea:
            tipo, iva = "de venta al público", None
        if m := _IVA_RE.search(linea):
            iva = int(m[1])
        if m := _SECTOR_RE.match(linea):
            sector = m[1]
    return {"precios": precios, "no_leidas": no_leidas}


async def _links(url: str) -> list[dict[str, Any]]:
    """Documents linked in a page's own content; `anio`/`mes` only in the history."""
    cached = _cache.get(url)
    if cached is not None:
        return cached
    content, _ = await download_bytes(url)
    seccion = _CONTENT_RE.search(content.decode("utf-8", errors="replace"))
    html = seccion.group(0) if seccion else ""
    documentos: list[dict[str, Any]] = []
    for bloque in _ROW_RE.findall(html) if url == HISTORICO_URL else [html]:
        anio = _YEAR_RE.search(bloque)
        for href, texto in _LINK_RE.findall(bloque):
            titulo = " ".join(unescape(_TAG_RE.sub("", texto)).split())
            destino = urljoin(url, unescape(href))
            if url == VIGENTES_URL:
                if destino.lower().endswith(".pdf"):
                    documentos.append({"documento": titulo, "url": destino})
            elif anio and (mes := month_number(titulo.split("(")[0])):
                documentos.append(
                    {
                        "documento": f"{titulo} {anio[1]}",
                        "url": destino,
                        "anio": int(anio[1]),
                        "mes": mes,
                    }
                )
    if not documentos:
        raise unrecognised_page(f"La página de precios de Petroecuador ({url}) no trae sus PDF")
    _cache.set(url, documentos)
    return documentos


async def _read(url: str) -> dict[str, Any]:
    cached = _cache.get(url)
    if cached is not None:
        return cached
    raw, truncated = await download_bytes(url)
    if truncated:
        raise ValueError("el archivo superó el límite de descarga")
    leido = await run_parser_off_loop(parse_precios, raw)
    if not leido["precios"]:
        raise ValueError("el PDF no trae precios legibles")
    _cache.set(url, leido)
    return leido


async def _seleccion(anio: int | None, mes: int | None) -> list[dict[str, Any]]:
    historico = await _links(HISTORICO_URL)
    if anio is None:
        if mes is not None:
            raise ValueError("mes requiere anio.")
        ultimo = max((d["anio"], d["mes"]) for d in historico)
        return [
            *await _links(VIGENTES_URL),
            *(d for d in historico if (d["anio"], d["mes"]) == ultimo),
        ]
    elegidos = [d for d in historico if d["anio"] == anio and mes in (None, d["mes"])]
    if not elegidos:
        inicio = min((d["anio"], d["mes"]) for d in historico)
        fin = max((d["anio"], d["mes"]) for d in historico)
        raise ValueError(
            f"Petroecuador no publica precios de {anio}{f'-{mes:02d}' if mes else ''}. "
            f"Disponibles: {inicio[0]}-{inicio[1]:02d} a {fin[0]}-{fin[1]:02d}."
        )
    return sorted(elegidos, key=lambda d: d["mes"])


async def get_precios(
    anio: int | None = None, mes: int | None = None, query: str = ""
) -> dict[str, Any]:
    """Prices in force, or those of a year or month of the history."""
    if anio is not None and mes is None and not query.strip():
        raise ValueError("Un año entero son unas 800 filas: indica mes o query.")
    documentos = await _seleccion(anio, mes)
    limite = asyncio.Semaphore(_MAX_PARALLEL)

    async def leer(doc: dict[str, Any]) -> dict[str, Any] | Exception:
        async with limite:
            try:
                return await _read(doc["url"])
            except (httpx.HTTPError, ValueError) as e:
                return e

    leidos = await asyncio.gather(*(leer(d) for d in documentos))

    precios: list[dict[str, Any]] = []
    avisos: list[str] = []
    sin_filas: list[str] = []
    vistos: set[tuple[Any, ...]] = set()
    for doc, leido in zip(documentos, leidos, strict=True):
        if isinstance(leido, Exception):
            motivo = str(leido) or type(leido).__name__
            avisos.append(f"Falta {doc['documento']}: {motivo}. Ver {doc['url']}")
            continue
        if leido["no_leidas"]:
            avisos.append(
                f"{doc['documento']}: {len(leido['no_leidas'])} fila(s) con precio sin leer. "
                f"Ver {doc['url']}"
            )
        filas = [
            p for p in leido["precios"] if matches_all_words(query, p["producto"], p["sector"])
        ]
        if not filas:
            sin_filas.append(doc["documento"])
        # The segment PDFs and the monthly one repeat each other's prices.
        claves = [(p["producto"], p["unidad"], p["precio"], p["vigencia"]) for p in filas]
        precios += [
            {**p, "documento": doc["documento"]}
            for p, clave in zip(filas, claves, strict=True)
            if clave not in vistos
        ]
        vistos.update(claves)
    if all(isinstance(leido, Exception) for leido in leidos):
        raise ValueError("No se pudo leer ningún documento de precios. " + " ".join(avisos))

    # Some monthly PDFs leave a product out (September 2026 has no automotive
    # extra or diesel): a gap in the source, not a price that did not change.
    if anio is not None and precios and sin_filas:
        avisos.append(f"Sin filas para esa búsqueda en el documento de: {', '.join(sin_filas)}.")

    result: dict[str, Any] = {
        "total": len(precios),
        "source": _SOURCE,
        "url_fuente": VIGENTES_URL if anio is None else HISTORICO_URL,
        "nota": _NOTA,
        "precios": precios,
        "documentos": [{"documento": d["documento"], "url": d["url"]} for d in documentos],
    }
    if avisos:
        result["aviso"] = "Resultado parcial. " + " ".join(avisos)
    return result
