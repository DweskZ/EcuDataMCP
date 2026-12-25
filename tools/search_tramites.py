import re
from functools import partial
from typing import Annotated, Literal

from mcp.server.mcpserver import MCPServer
from mcp.types import CallToolResult

from helpers.format_out import render_structured
from helpers.logging import log_tool
from helpers.result_types import ResultadoBusqueda
from helpers.sources import gobec_client
from helpers.sources.gobec_client import _clean_html
from helpers.text_utils import strip_accents
from helpers.tool_errors import tool_errors
from helpers.tool_meta import READ_ONLY

_strip_accents = partial(strip_accents, lower=False)


_KEYWORD_TO_INSTITUTION = {
    "ruc": "8",
    "sri": "8",
    "impuesto": "8",
    "factura": "8",
    "tributar": "8",
    "retención": "8",
    "retenciones": "8",
    "declaracion": "8",
    "declaración": "8",
    "rimpe": "8",
    "cedula": "23",
    "cédula": "23",
    "partida": "23",
    "nacimiento": "23",
    "registro civil": "23",
    "defunción": "23",
    "matrimonio": "23",
    "identidad": "23",
    "licencia": "48",
    "conducir": "48",
    "matricula": "48",
    "vehicul": "48",
    "ant": "48",
    "revision tecnica": "48",
    "pasaporte": "6",
    "apostilla": "6",
    "visa": "6",
    "consulado": "6",
    "legalizacion": "6",
    "iess": "163",
    "seguro social": "163",
    "pensión": "163",
    "fondo de reserva": "163",
    "fondos de reserva": "163",
    "afiliacion": "163",
    "cesantia": "163",
}


# Keywords are matched as word prefixes ("vehicul" covers "vehículo"), and the
# short ones as whole words with the plural/derivation suffix listed here: a
# plain substring test sent "instrucciones" to the SRI ("ruc"), "importante" to
# the ANT ("ant") and "revisar" to Cancillería ("visa").
_WHOLE_WORD_SUFFIX = {
    "ruc": "s?",
    "sri": "s?",
    "visa": "(?:s|do)?",
    "ant": "",
    "iess": "",
}


def _guess_institution(query: str) -> str:
    """Return the institution ID whose keyword appears in the query, or ""."""
    q_plain = " ".join(_strip_accents(query.lower()).split())
    # The keyword appearing first in the query wins, so "pasaporte con cédula"
    # goes to Cancillería; dict order only breaks ties.
    best_start, best_id = len(q_plain) + 1, ""
    for keyword, inst_id in _KEYWORD_TO_INSTITUTION.items():
        words = _strip_accents(keyword).split()
        pattern = r"\b" + r"\s+".join(re.escape(w) for w in words)
        if keyword in _WHOLE_WORD_SUFFIX:
            pattern += _WHOLE_WORD_SUFFIX[keyword] + r"\b"
        match = re.search(pattern, q_plain)
        if match and match.start() < best_start:
            best_start, best_id = match.start(), inst_id
    return best_id


def _matches_query(tramite: dict, words: list[str]) -> bool:
    """Check if a trámite matches ALL query words in its name or description.

    Each word must start a word in the text ("ruc" matches "RUC" and
    "rucs" but not "construcción").
    """
    nombre = tramite.get("nombre", "").lower()
    codigo = tramite.get("codigo", "").lower()
    desc = _clean_html(tramite.get("descripcion", "")).lower()
    searchable = _strip_accents(f"{nombre} {codigo} {desc}")
    return all(re.search(r"(?<!\w)" + re.escape(w), searchable) for w in words)


_PAGE_SIZE = 20
# gob.ec pages (250 trámites each) read when filtering by text.
_MAX_PAGINAS_INSTITUCION = 10
_MAX_PAGINAS_GLOBAL = 5


async def _scan(institution_id: str, words: list[str]) -> tuple[list[dict], int, bool]:
    """(matches, trámites read, whether unread pages may hold more)."""
    leidos: list[dict] = []
    for api_page in range(_MAX_PAGINAS_INSTITUCION if institution_id else _MAX_PAGINAS_GLOBAL):
        batch = await gobec_client.search_tramites(institution_id=institution_id, page=api_page)
        if not batch:
            incompleta = False
            break
        leidos.extend(batch)
    else:
        incompleta = True
    return [t for t in leidos if _matches_query(t, words)], len(leidos), incompleta


def register_search_tramites_tool(mcp: MCPServer) -> None:
    @mcp.tool(
        title="Buscar trámites gubernamentales en gob.ec",
        description=(
            "Search gob.ec government procedures (trámites). Pass institution_id "
            "(SRI=8, IESS=163, Registro Civil=23, ANT=48, Cancillería=6; others via "
            "list_instituciones) for relevant results."
        ),
        annotations=READ_ONLY,
    )
    @log_tool
    async def search_tramites(
        query: str = "",
        institution_id: str = "",
        page: int = 1,
        format: Literal["text", "json"] = "text",
    ) -> Annotated[CallToolResult, ResultadoBusqueda]:
        """
        Search for government procedures (trámites) on Ecuador's official portal gob.ec.

        Best approach: provide an institution_id to get that institution's trámites.
        Add a query to filter results by keyword (filters by name and description).

        When query is provided with institution_id, ALL pages of that institution's
        trámites are fetched and filtered. Without an institution_id, it is
        guessed from the query when a keyword names one ("RUC" -> SRI):
        `institucion_deducida` is then true, and if that institution has no match
        the search is repeated over the first trámites of the whole portal.
        `busqueda_incompleta` is true when unread trámites may hold more matches.

        Common institution IDs (checked against gob.ec's /instituciones
        2026-10-07):
        - "8" = SRI (Servicio de Rentas Internas) — impuestos, RUC, facturación
        - "23" = Registro Civil — cédula, partidas de nacimiento
        - "48" = ANT — licencias de conducir, matriculación vehicular
        - "6" = Ministerio de Relaciones Exteriores — pasaportes, apostilla
        - "163" = IESS — seguro social, pensiones, fondos de reserva

        Use list_instituciones to find more institution IDs.

        Args:
            query: Keywords to filter results (e.g. "RUC", "inscripción RUC persona natural").
                   Each word must appear in the trámite name or description.
            institution_id: Institution ID (strongly recommended for relevant results)
            page: Page number (1-based, 20 results per page)
            format: text | json
        """
        page = max(page, 1)
        start = (page - 1) * _PAGE_SIZE
        institucion_deducida = False
        institucion_descartada = None
        if query and not institution_id:
            institution_id = _guess_institution(query)
            institucion_deducida = bool(institution_id)

        query_words = (
            [_strip_accents(w.lower()) for w in query.split() if len(w) >= 2] if query else []
        )

        with tool_errors("Error al buscar trámites"):
            total: int | None = None
            total_scanned = None
            busqueda_incompleta = False
            if query:
                matches, total_scanned, busqueda_incompleta = await _scan(
                    institution_id, query_words
                )
                if institucion_deducida and not matches:
                    # "licencia ambiental" is not the ANT's: a wrong guess must
                    # not read as "no such trámite".
                    institucion_descartada, institution_id = institution_id, ""
                    institucion_deducida = False
                    matches, total_scanned, busqueda_incompleta = await _scan("", query_words)
                total = len(matches)
                tramites = matches[start : start + _PAGE_SIZE]
                hay_mas = total > start + _PAGE_SIZE
            else:
                tramites, hay_mas = await gobec_client.fetch_window(
                    lambda p: gobec_client.search_tramites(institution_id=institution_id, page=p),
                    gobec_client.TRAMITES_POR_PAGINA,
                    start,
                    _PAGE_SIZE,
                )

        payload = {
            "query": query,
            "institution_id": institution_id,
            "page": page,
            "institucion_deducida": institucion_deducida,
            "institucion_descartada": institucion_descartada,
            "total_scanned": total_scanned,
            # Null without a query: gob.ec does not say how many there are.
            "total": total,
            "hay_mas": hay_mas,
            "busqueda_incompleta": busqueda_incompleta,
            "results": [
                {
                    "tramite_id": t.get("tramite_id"),
                    "nombre": t.get("nombre"),
                    "codigo": t.get("codigo"),
                    "url": t.get("url"),
                    "descripcion": _clean_html(t.get("descripcion", ""))[:300],
                }
                for t in tramites
            ],
        }

        def to_text(data: dict) -> str:
            rows = data.get("results") or []
            if not rows:
                msg_parts = ["No se encontraron trámites"]
                if data.get("query"):
                    msg_parts.append(f"que coincidan con '{data['query']}'")
                if data.get("institution_id"):
                    msg_parts.append(f"en la institución ID {data['institution_id']}")
                if data["page"] > 1:
                    msg_parts.append(f"en la página {data['page']}")
                if data["total"]:
                    msg_parts.append(f"(hay {data['total']} en total)")
                elif data["total_scanned"]:
                    msg_parts.append(f"(se revisaron {data['total_scanned']} trámites)")
                msg = " ".join(msg_parts) + "."
                if data["busqueda_incompleta"]:
                    msg += (
                        " Quedaron trámites sin revisar: indica institution_id "
                        "(list_instituciones) antes de concluir que no existe."
                    )
                return msg

            parts: list[str] = []
            if data.get("query") and data.get("institution_id"):
                parts.append(
                    f"Trámites que coinciden con '{data['query']}' "
                    f"en institución ID {data['institution_id']}:"
                )
                if data["institucion_deducida"]:
                    parts.append(
                        "La institución se dedujo de la consulta; indica institution_id "
                        "para buscar en otra."
                    )
                parts.append(
                    f"Encontrados: {data['total']} de {data['total_scanned']} trámites revisados"
                    + (" (quedaron páginas sin revisar)" if data["busqueda_incompleta"] else "")
                    + "\n"
                )
            elif data.get("institution_id"):
                parts.append(
                    f"Trámites de la institución (ID: {data['institution_id']}), "
                    f"página {data['page']}:"
                )
                parts.append(f"Mostrando {len(rows)} resultados\n")
            elif data.get("query"):
                parts.append(f"Trámites que coinciden con '{data['query']}':")
                alcance = (
                    f"búsqueda limitada a los primeros {data['total_scanned']} trámites; indica "
                    "institution_id para cubrir una institución completa"
                    if data["busqueda_incompleta"]
                    else f"se revisaron los {data['total_scanned']} trámites"
                )
                parts.append(f"Encontrados: {data['total']} ({alcance})\n")
            else:
                parts.append(f"Trámites (página {data['page']}):")
                parts.append(f"Mostrando {len(rows)} resultados\n")

            for i, t in enumerate(rows, start + 1):
                parts.append(f"{i}. {t.get('nombre', 'Sin nombre')}")
                parts.append(f"   ID: {t.get('tramite_id', '?')}")
                if t.get("codigo"):
                    parts.append(f"   Código: {t['codigo']}")
                if t.get("url"):
                    parts.append(f"   URL: {t['url']}")
                if t.get("descripcion"):
                    parts.append(f"   Descripción: {t['descripcion']}...")
                parts.append("")
            if data["hay_mas"]:
                parts.append(f"Hay más trámites: pide page={data['page'] + 1}.")
            return "\n".join(parts)

        return render_structured(payload, format, text_builder=to_text)
