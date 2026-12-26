"""Bills of the Asamblea Nacional, from its public search site.

leyes.asambleanacional.gob.ec reads an open JSON API (no key). It joins two
filing systems, and each project says which one holds it (checked 2026-12-26):

- PPLESS_1: 2,740 bills filed 2009-05-21 to 2024-08-02. Files come from
  `getFilesListPpless1?parProcessInstanceId=<idTracking>` and are served by the
  Asamblea's Alfresco at publico.asambleanacional.gob.ec.
- PPLESS_2: 899 bills filed 2015-12-15 on. Files come from
  `getFilesListPpless2?parIdProject=<idProject>` and are served by `/api-download/`.

`idProject` repeats across the two systems for different bills, so ids here
carry the system: "ppless2-1155".

The API takes as long for one bill as for all of them (2.5 s, 1.6 MB), so the
whole list is read once and filtered here. That also avoids two gaps in the
site's own filters: the name must be typed in the exact word order, and the
phase "Publicado" leaves out the PPLESS_2 bills, whose phase is "REGISTRO OFICIAL".
"""

from __future__ import annotations

from datetime import date
from typing import Any
from urllib.parse import quote, urlencode

from helpers.cache import TtlCache
from helpers.http_client import get_with_retry, new_client
from helpers.text_match import matches_all_words
from helpers.tool_errors import unrecognised_page

SITE = "https://leyes.asambleanacional.gob.ec"
_API = f"{SITE}/apiconsulta/api"
_ALFRESCO = "https://publico.asambleanacional.gob.ec/alfresco/d/d/workspace/SpacesStore"
FUENTE = "Asamblea Nacional del Ecuador, Consulta de Proyectos de Ley"

NOTA_TEXTO = (
    "El informe para segundo debate es el texto que la comisión propone: no es el texto "
    "aprobado por el Pleno ni el publicado en el Registro Oficial, que son documentos aparte."
)
_PUBLICADO = {"Publicado", "REGISTRO OFICIAL"}

_cache = TtlCache(ttl_seconds=3600.0, max_entries=1)


async def _get_list(endpoint: str, params: dict[str, Any]) -> list[dict[str, Any]]:
    url = f"{_API}/{endpoint}"
    async with new_client(url, timeout=60.0) as client:
        response = await get_with_retry(client, url, params=params)
    response.raise_for_status()
    try:
        data = response.json()
    except ValueError:
        data = None
    if not isinstance(data, list):
        raise unrecognised_page(f"{url} no devolvió una lista")
    return data


def _proyecto(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "id_proyecto": f"{row['system'].replace('_', '').lower()}-{row['idProject']}",
        "nombre": " ".join(row["description"].split()),
        "fecha_presentacion": row["datePresentation"][:10],
        "tramite": row["procedure"],
        "proponente": row["proposer"] or None,
        "comision": row["meetingGroupName"],
        "fase": row["phaseName"],
        "retirado": row["retired"],
        "id_seguimiento": row["idTracking"],
    }


async def _proyectos() -> list[dict[str, Any]]:
    """Every bill of both systems, newest filing first."""
    cached = _cache.get("proyectos")
    if cached is not None:
        return cached
    try:
        rows = await _get_list(
            "getProjectsByFilter",
            {
                "parPresentationDateFrom": "1979-01-01",
                "parPresentationDateTo": "2100-12-31",
                "parProcedure": "",
                "parDescription": "",
                "parFase": "Todas",
                "parCommission": "0",
                "parProposer": "",
                "parUnified": "false",
            },
        )
        if not rows:
            raise unrecognised_page("La lista de proyectos de ley de la Asamblea llegó vacía")
        proyectos = sorted(
            (_proyecto(r) for r in rows), key=lambda p: p["fecha_presentacion"], reverse=True
        )
    except Exception as exc:
        stale = _cache.serve_stale("proyectos", exc)
        if stale is None:
            raise
        return stale
    _cache.set("proyectos", proyectos)
    return proyectos


def _fase_buscable(proyecto: dict[str, Any]) -> str:
    fase = "Publicado Registro Oficial" if proyecto["fase"] in _PUBLICADO else proyecto["fase"]
    return f"{fase} retirado" if proyecto["retirado"] else fase


def _fecha(valor: str, nombre: str) -> str:
    try:
        return date.fromisoformat(valor).isoformat()
    except ValueError:
        raise ValueError(f"{nombre}='{valor}' no es una fecha AAAA-MM-DD.") from None


async def search_proyectos(
    query: str = "",
    desde: str = "",
    hasta: str = "",
    fase: str = "",
    tramite: str = "",
    limit: int = 20,
) -> dict[str, Any]:
    """Bills by words in the name or proposer, filing dates, phase and procedure number."""
    desde = _fecha(desde, "desde") if desde else ""
    hasta = _fecha(hasta, "hasta") if hasta else ""
    proyectos = await _proyectos()
    hits = [
        p
        for p in proyectos
        if matches_all_words(query, p["nombre"], p["proponente"])
        and matches_all_words(fase, _fase_buscable(p))
        and matches_all_words(tramite, p["tramite"])
        and (not desde or p["fecha_presentacion"] >= desde)
        and (not hasta or p["fecha_presentacion"] <= hasta)
    ]
    return {
        "source": FUENTE,
        "url_fuente": f"{SITE}/",
        "total": len(hits),
        "proyectos_en_el_archivo": len(proyectos),
        "cobertura": {
            "desde": proyectos[-1]["fecha_presentacion"],
            "hasta": proyectos[0]["fecha_presentacion"],
        },
        "proyectos": [
            {k: v for k, v in p.items() if k != "id_seguimiento"}
            for p in hits[: max(1, min(limit, 100))]
        ],
        "notas": [
            "`fase` es la última que registró la Asamblea en su sistema; puede ir atrasada.",
            NOTA_TEXTO,
        ],
    }


def _formato(nombre: str) -> str | None:
    _, punto, extension = nombre.rpartition(".")
    return extension.lower() if punto and extension.isalnum() else None


async def get_documentos(id_proyecto: str) -> dict[str, Any]:
    """The files of one bill, in the order the Asamblea lists them."""
    pedido = id_proyecto.strip().lower()
    hits = [
        p
        for p in await _proyectos()
        if p["id_proyecto"] == pedido or p["id_proyecto"].endswith(f"-{pedido}")
    ]
    if not hits:
        raise ValueError(
            f"No hay un proyecto con id_proyecto='{id_proyecto}'. Usa el id que da "
            "search_proyectos_ley, p. ej. 'ppless2-1155'."
        )
    if len(hits) > 1:
        opciones = "; ".join(f"{p['id_proyecto']}: {p['nombre']}" for p in hits)
        raise ValueError(f"El número {pedido} corresponde a más de un proyecto. Elige: {opciones}")

    proyecto = dict(hits[0])
    seguimiento = proyecto.pop("id_seguimiento")
    sistema, numero = proyecto["id_proyecto"].split("-")
    if sistema == "ppless1":
        rows = await _get_list("getFilesListPpless1", {"parProcessInstanceId": seguimiento})
        archivos = [
            {
                "fase": r["estado"],
                "tipo": None,
                "fecha": None,
                "nombre": r["nombreArchivo"],
                "formato": _formato(r["nombreArchivo"]),
                "url": f"{_ALFRESCO}/{r['url']}/{quote(r['nombreArchivo'], safe='')}",
            }
            for r in rows
        ]
    else:
        rows = await _get_list("getFilesListPpless2", {"parIdProject": numero})
        archivos = [
            {
                "fase": r["phaseName"],
                "tipo": r["documentType"],
                "fecha": (r["filePresentationDate"] or "")[:10] or None,
                "nombre": r["fileName"],
                "formato": _formato(r["fileName"]),
                "url": f"{SITE}/api-download/?"
                + urlencode(
                    {
                        "parFileName": r["fileName"],
                        "parSystem": "ppless",
                        "parSubDirectory": r["url"],
                    }
                ),
            }
            for r in rows
        ]
    return {
        "source": FUENTE,
        "url_fuente": f"{SITE}/",
        "proyecto": proyecto,
        "total": len(archivos),
        "archivos": archivos,
        "notas": [NOTA_TEXTO],
    }
