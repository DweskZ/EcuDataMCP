"""EEASA's (Tungurahua, Pastaza and Morona Santiago, Napo) scheduled cuts: the
2024 crisis schedules as PDFs, next to its current maintenance notices.

EEASA offers no way to list the crisis PDFs: its WordPress API needs
authorization, and the pages that linked them (`/tungurahua-2/`, `/napo/`,
`/pastaza-y-morona-santiago/`) no longer do. `_SEED_ARCHIVOS` was recovered
from search-engine results; every file answered 200 and was parsed on
2026-12-25. The periods come from each PDF, not from its file name.

Left out: `Desconexiones-23-al-29-de-septiembre-Napo-modificacion-3.pdf`,
whose rows are identical to the `-3-1` version listed here.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any

import httpx

from helpers.cache import TtlCache
from helpers.csv_reader import download_bytes
from helpers.logging import MAIN_LOGGER_NAME
from helpers.sources import cortes_programados_client
from helpers.sources.bolsas_common import KeyedLocks
from helpers.sources.eeasa_cortes_pdf import parse_pdf, sin_guion
from helpers.text_utils import strip_accents as _strip

logger = logging.getLogger(MAIN_LOGGER_NAME)

_UPLOADS = "https://www.eeasa.com.ec/content/uploads"
_TUN, _PAS, _NAPO = "Tungurahua", "Pastaza y Morona Santiago", "Napo"

# (path under uploads, first day covered, period, area)
_SEED_ARCHIVOS: tuple[tuple[str, str, str, str], ...] = (
    ("2024/04/16-de-abril-Tungurahua-2", "2024-04-16", "16 de abril de 2024", _TUN),
    (
        "2024/04/18-de-abril-Pastaza-y-Morona-Santiago",
        "2024-04-17",
        "17 (desde las 23:00) y 18 de abril de 2024",
        _PAS,
    ),
    ("2024/04/Cortes-30-de-abril-Tungurahua", "2024-04-30", "30 de abril de 2024", _TUN),
    (
        "2024/04/Corte-Pastaza-y-Morona-Santiago-martes-30",
        "2024-04-30",
        "30 de abril de 2024",
        _PAS,
    ),
    (
        "2024/09/Pastaza-y-Morona-Santiago-corte-22-de-septiembre",
        "2024-09-22",
        "22 de septiembre de 2024",
        _PAS,
    ),
    (
        "2024/09/Desconexiones-23-al-29-de-septiembre-tungurahua-modificacion-3",
        "2024-09-23",
        "23 al 29 de septiembre de 2024",
        _TUN,
    ),
    (
        "2024/09/Desconexiones-23-al-29-de-septiembre-Pastaza-y-Morona-Santiago-modificacion",
        "2024-09-23",
        "23 al 29 de septiembre de 2024",
        _PAS,
    ),
    (
        "2024/09/Desconexiones-23-al-29-de-septiembre-Napo-modificacion-3-1",
        "2024-09-23",
        "23 al 29 de septiembre de 2024",
        _NAPO,
    ),
    (
        "2024/09/Desconexiones-del-30-de-septiembre-al-06-de-octubre-Tungurahua-Actualizada",
        "2024-09-30",
        "30 de septiembre al 6 de octubre de 2024",
        _TUN,
    ),
    (
        (
            "2024/09/Desconexiones-del-30-de-septiembre-al-06-de-octubre-"
            "pastaza-y-morona-santiago-Actualizada-1"
        ),
        "2024-09-30",
        "30 de septiembre al 6 de octubre de 2024",
        _PAS,
    ),
    (
        "2024/10/Desconexiones-del-09-al-13-de-octubre-Tungurahua",
        "2024-10-09",
        "9 al 13 de octubre de 2024",
        _TUN,
    ),
    (
        "2024/10/Tungurahua-desconexiones-del-28-al-30-de-octubre",
        "2024-10-28",
        "28 al 30 de octubre de 2024",
        _TUN,
    ),
    (
        "2024/10/Pastaza-y-Morona-Santiago-42-Desconexiones-del-28-al-30-de-oct",
        "2024-10-28",
        "28 al 30 de octubre de 2024",
        _PAS,
    ),
    (
        "2024/10/Napo-42-Desconexiones-del-28-al-30-de-oct-",
        "2024-10-28",
        "28 al 30 de octubre de 2024",
        _NAPO,
    ),
    (
        "2024/11/Tungurahua-Desconexion-12H-del-11-al-12-de-nov",
        "2024-11-11",
        "11 y 12 de noviembre de 2024",
        _TUN,
    ),
    (
        "2024/11/Desconexiones-del-13-al-14-de-noviembre-Tungurahua",
        "2024-11-13",
        "13 y 14 de noviembre de 2024",
        _TUN,
    ),
    (
        "2024/11/Tungurahua-Desconexiones-del-18-al-21-de-nov-8-Horas",
        "2024-11-18",
        "18 al 21 de noviembre de 2024",
        _TUN,
    ),
    (
        "2024/11/Pastaza-y-Morona-Santiago-Desconexiones-del-18-al-21-de-nov-8-horas",
        "2024-11-18",
        "18 al 21 de noviembre de 2024",
        _PAS,
    ),
    (
        "2024/11/Napo-Desconexiones-del-18-al-21-de-nov-8-Horas",
        "2024-11-18",
        "18 al 21 de noviembre de 2024",
        _NAPO,
    ),
    (
        "2024/11/Desconexiones-del-22-al-24-de-noviembre-Tungurahua",
        "2024-11-22",
        "22 al 24 de noviembre de 2024",
        _TUN,
    ),
    (
        "2024/11/Napo-Desconexiones-del-22-al-24-de-nov-8-horas",
        "2024-11-22",
        "22 al 24 de noviembre de 2024",
        _NAPO,
    ),
)
COBERTURA = (
    "Los PDF de la crisis de 2024 son una lista fija, incompleta y sin actualización: hay de "
    "abril (16 al 18 y 30), del 22 de septiembre al 6 de octubre, del 9 al 13 y del 28 al 30 de "
    "octubre, y del 11 al 14 y del 18 al 24 de noviembre, no siempre para las tres zonas. No se "
    "encontró nada de 2023, de mayo a agosto de 2024 ni de diciembre de 2024. Que falte un día "
    "no significa que no hubo cortes."
)

_ARCHIVOS = {
    path.rsplit("/", 1)[1]: {
        "archivo": path.rsplit("/", 1)[1],
        "titulo": f"{area}: cortes del {periodo}",
        "fecha": fecha,
        "zona": area,
        "url": f"{_UPLOADS}/{path}.pdf",
    }
    for path, fecha, periodo, area in _SEED_ARCHIVOS
}

# pypdf is CPU-bound and runs off the event loop, like the other schedules.
_PARSE_TIMEOUT = 60.0
_horarios_cache = TtlCache(ttl_seconds=86400.0, max_entries=len(_ARCHIVOS))
_locks = KeyedLocks()


async def search(query: str = "") -> dict[str, Any]:
    """Current notices (one `vigentes` entry) followed by the 2024 PDFs."""
    nota = COBERTURA
    try:
        result = await cortes_programados_client.search("eeasa", query=query)
    except (httpx.HTTPError, ValueError) as exc:
        # The fixed list does not depend on the notices page being up.
        logger.warning("EEASA: sin avisos vigentes (%s)", exc)
        result = {"total": 0, "total_en_archivo": 0, "archivos": []}
        result["source"] = "EEASA — cortes programados"
        result["url_fuente"] = "https://www.eeasa.com.ec/trabajos-programados/"
        nota = (
            "No se pudo leer la página de avisos vigentes de EEASA; la lista trae solo los "
            f"archivos de 2024. {COBERTURA}"
        )
    q = _strip(query)
    crisis = [
        a
        for a in reversed(_ARCHIVOS.values())
        if not q or q in _strip(f"{a['titulo']} {a['fecha']} {a['archivo']}")
    ]
    if q and not crisis:
        nota = (
            "Los PDF de 2024 se buscan aquí solo por fecha y zona (Tungurahua, Pastaza y Morona "
            "Santiago, Napo). Para un cantón, parroquia o sector, usa query en "
            f"get_cortes_horarios con el archivo de su zona. {nota}"
        )
    return {
        **result,
        "total": result["total"] + len(crisis),
        "total_en_archivo": result["total_en_archivo"] + len(_ARCHIVOS),
        "nota": nota,
        "archivos": [*result["archivos"], *crisis],
    }


async def _load(slug: str) -> dict[str, Any]:
    async with _locks[slug]:
        parsed = _horarios_cache.get(slug)
        if parsed is None:
            url = _ARCHIVOS[slug]["url"]
            logger.info("Descargando y procesando horario de cortes de EEASA: %s", url)
            raw, truncated = await download_bytes(url)
            if truncated:
                raise ValueError(f"{url} supera el límite de descarga")
            if not raw.startswith(b"%PDF"):
                raise ValueError(f"{url} no devolvió un PDF")
            parsed = await asyncio.wait_for(
                asyncio.to_thread(parse_pdf, raw), timeout=_PARSE_TIMEOUT
            )
            _horarios_cache.set(slug, parsed)
        return parsed


async def get_horarios(archivo: str, query: str = "") -> dict[str, Any]:
    """Rows of the current notices (`vigentes`) or of one 2024 PDF."""
    slug = archivo.strip().rsplit("/", 1)[-1].removesuffix(".pdf")
    if slug in ("vigentes", "trabajos-programados", ""):
        return await cortes_programados_client.get_horarios("eeasa", "vigentes", query=query)
    if slug not in _ARCHIVOS:
        raise ValueError(
            f"'{archivo}' no está en la lista de EEASA; usa un archivo de "
            "search_cortes(distribuidora='eeasa')"
        )
    parsed = await _load(slug)
    q = _strip(query)

    def texto(fila: dict[str, Any]) -> str:
        lugar = " ".join(
            fila.get(k) or "" for k in ("canton", "parroquia", "alimentador", "sectores")
        )
        # Both forms, so a name hyphenated across lines is still found.
        return _strip(f"{lugar} {sin_guion(lugar)}")

    filas = [f for f in parsed["filas"] if not q or q in texto(f)]
    return {
        "url": _ARCHIVOS[slug]["url"],
        "titulo": _ARCHIVOS[slug]["titulo"],
        "paginas": parsed["paginas"],
        "nota": parsed["nota"],
        "total": len(filas),
        "total_en_archivo": len(parsed["filas"]),
        "filas_sin_horario": parsed["filas_sin_horario"],
        "filas": filas,
    }
