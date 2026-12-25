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
    "pasaporte": "23",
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


# The Registro Civil issues passports in Ecuador; Cancillería, abroad and the
# diplomatic ones.
_CANCILLERIA = "6"

# Words of a question that no trámite's name has to contain.
_VACIAS = frozenset(
    re.findall(
        r"\w+",
        "a al como con cual cuales cuando cuanto cuesta de del donde el en es la las lo los mi "
        "necesito o para por puedo que quiero saca sacar saco se si su tramitar tramite tramites "
        "un una y",
    )
)


def _query_words(query: str) -> list[str]:
    """The words to match, without punctuation or the filler of a question."""
    words = [w for w in re.findall(r"\w+", strip_accents(query)) if len(w) >= 2]
    return [w for w in words if w not in _VACIAS] or words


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
    # The keyword appearing first in the query wins, so "visa con cédula" goes
    # to Cancillería; dict order only breaks ties.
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


def _count_matches(tramite: dict, words: list[str]) -> int:
    """How many query words a trámite has in its name, code or description.

    Each word must start a word in the text ("ruc" matches "RUC" and
    "rucs" but not "construcción").
    """
    nombre = tramite.get("nombre", "").lower()
    codigo = tramite.get("codigo", "").lower()
    desc = _clean_html(tramite.get("descripcion", "")).lower()
    searchable = _strip_accents(f"{nombre} {codigo} {desc}")
    return sum(bool(re.search(r"(?<!\w)" + re.escape(w), searchable)) for w in words)


def _matches_query(tramite: dict, words: list[str]) -> bool:
    """Whether a trámite matches ALL query words."""
    return _count_matches(tramite, words) == len(words)


def _full_matches(tramites: list[dict], words: list[str]) -> list[dict]:
    """Trámites with every word, those that have them in the name first: many
    ANT descriptions mention the licence, few names do."""
    return sorted(
        (t for t in tramites if _matches_query(t, words)),
        key=lambda t: -_count_matches({"nombre": t.get("nombre", "")}, words),
    )


def _partial_matches(tramites: list[dict], words: list[str]) -> list[dict]:
    """Trámites with at least half the words (and two), best first.

    For "renovar licencia de conducir": the ANT writes "renovación".
    """
    minimo = max(2, -(-len(words) // 2))
    scored = [(n, t) for t in tramites if (n := _count_matches(t, words)) >= minimo]
    scored.sort(key=lambda x: (-x[0], -_count_matches({"nombre": x[1].get("nombre", "")}, words)))
    return [t for _, t in scored]


_PAGE_SIZE = 20
# gob.ec pages (250 trámites each) read when filtering by text.
_MAX_PAGINAS_INSTITUCION = 10
_MAX_PAGINAS_GLOBAL = 5


async def _scan(institution_id: str) -> tuple[list[dict], bool]:
    """(trámites read, whether unread pages may hold more)."""
    leidos: list[dict] = []
    for api_page in range(_MAX_PAGINAS_INSTITUCION if institution_id else _MAX_PAGINAS_GLOBAL):
        batch = await gobec_client.search_tramites(institution_id=institution_id, page=api_page)
        if not batch:
            incompleta = False
            break
        leidos.extend(batch)
    else:
        incompleta = True
    return leidos, incompleta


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
        `coincidencia_parcial` is true when no trámite has every word and the
        closest ones are returned instead.
        `busqueda_incompleta` is true when unread trámites may hold more matches.

        Common institution IDs (checked against gob.ec's /instituciones
        2026-10-07):
        - "8" = SRI (Servicio de Rentas Internas) — impuestos, RUC, facturación
        - "23" = Registro Civil — cédula, pasaporte, partidas de nacimiento
        - "48" = ANT — licencias de conducir, matriculación vehicular
        - "6" = Ministerio de Relaciones Exteriores — visas, apostilla, pasaporte
          en el exterior
        - "163" = IESS — seguro social, pensiones, fondos de reserva

        Use list_instituciones to find more institution IDs.

        Args:
            query: Keywords to filter results (e.g. "RUC", "inscripción RUC persona natural").
                   Each word must appear in the trámite name or description;
                   articles and question words are ignored.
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

        query_words = _query_words(query)
        pide_pasaporte = any(w.startswith("pasaporte") for w in query_words)

        with tool_errors("Error al buscar trámites"):
            total: int | None = None
            total_scanned = None
            busqueda_incompleta = False
            coincidencia_parcial = False
            if query:
                candidatas = [institution_id]
                if institucion_deducida:
                    if pide_pasaporte and institution_id != _CANCILLERIA:
                        candidatas.append(_CANCILLERIA)
                    # "licencia ambiental" is not the ANT's: a wrong guess must
                    # not read as "no such trámite".
                    candidatas.append("")
                leidos = {}
                matches: list[dict] = []
                for candidata in candidatas:
                    leidos[candidata] = await _scan(candidata)
                    matches = _full_matches(leidos[candidata][0], query_words)
                    if matches:
                        break
                else:
                    # No trámite has every word: the closest ones, marked as such.
                    for candidata in candidatas:
                        matches = _partial_matches(leidos[candidata][0], query_words)
                        if matches:
                            coincidencia_parcial = True
                            break
                if candidata != institution_id:
                    institucion_descartada, institution_id = institution_id, candidata
                    institucion_deducida = bool(candidata)
                total_scanned = len(leidos[candidata][0])
                busqueda_incompleta = leidos[candidata][1]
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
            "coincidencia_parcial": coincidencia_parcial,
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
            if data["coincidencia_parcial"]:
                parts.append(
                    "Ningún trámite tiene todas las palabras; estos son los más parecidos "
                    "y pueden no ser el que buscas."
                )
            if data["institucion_deducida"] and pide_pasaporte:
                parts.append(
                    "El pasaporte ordinario lo emite el Registro Civil (institution_id=23) dentro "
                    "del país y Cancillería (institution_id=6) en el exterior."
                )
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
