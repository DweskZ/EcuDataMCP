from functools import partial
from typing import Annotated, Literal

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import CallToolResult

from helpers.format_out import render_structured
from helpers.logging import log_tool
from helpers.result_types import ResultadoBusqueda
from helpers.sources import anda_client
from helpers.text_utils import strip_accents
from helpers.tool_errors import tool_errors
from helpers.tool_meta import READ_ONLY

# ANDA's own full-text search (`sk`) is loose — it ranks by relevance across
# a broad blob of fields rather than requiring every query word to match, so
# a search for "ENESEM" also surfaces REEM, price indices, etc. Page through
# every candidate and filter locally so results actually contain the query.

_strip_accents = partial(strip_accents, lower=False)

# Every study matches these, so they say nothing about a match.
_STOPWORDS = {"de", "del", "la", "las", "el", "los", "en", "por", "para", "con"}


def _matched_words(row: dict, words: list[str]) -> int:
    blob = _strip_accents(
        f"{row.get('title', '')} {row.get('subtitle', '')} "
        f"{row.get('idno', '')} {row.get('authoring_entity', '')}"
    ).lower()
    return sum(w in blob for w in words)


_UNVERIFIED_HINT = (
    "No verificado (verificar_acceso=auto): usa get_anda_survey_info(idno) o "
    "repite con verificar_acceso=true"
)


def register_search_anda_tool(mcp: MCPServer) -> None:
    @mcp.tool(
        title="Buscar encuestas y censos en ANDA",
        description=(
            "Search INEC's ANDA catalog of 437+ surveys and censuses; the broadest "
            "INEC index. Entries without microdata point to "
            "search_inec_estadisticas. Next: get_anda_survey_info."
        ),
        annotations=READ_ONLY,
    )
    @log_tool
    async def search_anda(
        query: str = "",
        limit: int = 10,
        page: int = 1,
        verificar_acceso: bool | Literal["auto"] = "auto",
        format: Literal["text", "json"] = "text",
    ) -> Annotated[CallToolResult, ResultadoBusqueda]:
        """
        Search INEC's ANDA catalog (anda.inec.gob.ec) of surveys and censuses.

        ANDA runs on NADA (World Bank/IHSN), separate from datosabiertos.gob.ec.
        It catalogs 437+ INEC surveys/censuses with metadata (title, year,
        authoring entity). Not every entry has downloadable microdata — many are
        aggregate-only publications (e.g. price indices); each result says so.
        Start any INEC search here — it's the broadest index. When a result
        shows microdatos_disponibles=false, the operation exists but its actual
        published data lives on ecuadorencifras.gob.ec instead: try
        search_inec_estadisticas with the same query.

        microdatos_disponibles is checked against each study's real download
        page (verificar_acceso), and tipo_acceso says how: directo (files
        in ANDA), enlace_externo (ANDA only links to another site, e.g. the
        2022 Census to censoecuador.gob.ec), registro (ANDA login), solicitud
        or ninguno. ANDA shows that page only after its one-click usage-terms
        form (statistical/research use, no re-identification, cite the source),
        so the check submits the form for each study it verifies; no data is
        downloaded, and verificar_acceso=false skips it. The catalog flag alone is unreliable: it marks the 2022
        Census "direct" although no file is attached. If a check fails the
        result falls back to the catalog flag with tipo_acceso "desconocido".
        verificar_acceso="auto" (default) checks only the first 10 results of the
        page that have microdata and marks the rest "desconocido" (with a hint); true checks them
        all (slower on a long page: up to 2 requests per result, 8 at a time);
        false trusts the catalog flag. Verified answers are cached per study
        on disk, so repeated searches get faster.
        Studies hosted elsewhere: get_inec_estadistica_files or
        search_archivos(fuente="censo").

        A study must carry every word of the query in its title, id or entity.
        When none does, the ones with some of the words come back, best first,
        with an `aviso`.

        Follow up with get_anda_survey_info(idno) for full metadata on one survey.
        The numeric "id" also works as the identifier in the follow-up tools.

        Args:
            query: Search keywords (e.g. "empleo", "REEM", "censo agropecuario")
            limit: Results per page (default: 10, max: 50)
            page: Page of results, 1-based (default: 1); see total/total_pages
            verificar_acceso: auto (default) = check the real download page of
                the first 10 results with microdata; true = check all of them (2 extra
                requests each, 8 in parallel); false = trust the catalog flag
                (fastest). Checks are cached per study (6 h memory, 7 days disk)
            format: text | json
        """
        limit = min(max(limit, 1), 50)
        page = max(page, 1)
        words = [
            _strip_accents(w) for w in query.lower().split() if len(w) >= 2 and w not in _STOPWORDS
        ]
        partial = False
        with tool_errors("Error al buscar en ANDA"):
            if query:
                candidates = await anda_client.search_catalog_all(query=query)
                matched = [r for r in candidates if _matched_words(r, words) == len(words)]
                if not matched:
                    # "ENEMDU anual 2023": one word that no title has must not
                    # hide the studies ANDA did find. Most words first.
                    ranked = sorted(candidates, key=lambda r: -_matched_words(r, words))
                    matched = [r for r in ranked if _matched_words(r, words)]
                    partial = bool(matched)
                total_scanned = len(candidates)
                total_catalog = len(matched)
            else:
                result = await anda_client.search_catalog(limit=limit, page=page)
                matched = result.get("rows", [])
                total_scanned = len(matched)
                total_catalog = int(result.get("found") or 0)

        # With a query the match list is already complete, so slice it locally;
        # without one the server paged it for us.
        total = total_catalog
        shown = matched[(page - 1) * limit : page * limit] if query else matched
        if isinstance(verificar_acceso, str):
            lowered = verificar_acceso.strip().lower()
            if lowered not in ("auto", "true", "false"):
                raise ToolError('verificar_acceso debe ser "auto", true o false')
            modo = lowered if lowered == "auto" else ("si" if lowered == "true" else "no")
        else:
            modo = "si" if verificar_acceso else "no"
        top = anda_client.AUTO_VERIFY_TOP if modo == "auto" else None
        accesses: dict = {}
        if modo != "no" and shown:
            try:
                accesses = await anda_client.verify_access(shown, top=top)
            except Exception:
                accesses = {}
        unverified = {
            str(r.get("id"))
            for r in shown
            if top is not None and anda_client.has_microdata(r) and str(r.get("id")) not in accesses
        }
        payload = {
            "query": query,
            "total": total,
            "page": page,
            "total_pages": max(-(-total // limit), 1),
            "total_scanned": total_scanned,
            "results": [
                {
                    "id": r.get("id"),
                    "idno": r.get("idno"),
                    "titulo": r.get("title"),
                    "anio": r.get("year_start"),
                    "entidad": r.get("authoring_entity"),
                    **anda_client.access_summary(
                        r, accesses.get(str(r.get("id"))) if modo != "no" else None
                    ),
                    **({"nota_acceso": _UNVERIFIED_HINT} if str(r.get("id")) in unverified else {}),
                    "url": r.get("url"),
                }
                for r in shown
            ],
        }
        if partial:
            payload["aviso"] = (
                "Ningún estudio trae todas las palabras de la búsqueda. Estos traen solo "
                "algunas, primero los que más: revisa el título y el año antes de usarlos."
            )
        if unverified:
            verified = sum(a is not None for a in accesses.values())
            payload["aviso_verificacion"] = (
                f"Se verificó el acceso real de {verified} resultado(s) con microdatos "
                f"(verificar_acceso=auto comprueba los primeros {anda_client.AUTO_VERIFY_TOP}); "
                f"{len(unverified)} más figuran como tipo_acceso 'desconocido'. "
                "Usa verificar_acceso=true para verificarlos todos."
            )

        def to_text(data: dict) -> str:
            rows = data.get("results") or []
            if not rows:
                return f"No se encontraron encuestas en ANDA para: '{data['query']}'"
            parts = [
                f"Se encontraron {data['total']} encuesta(s) en ANDA para: '{data['query']}'",
                f"Página {data['page']} de {data['total_pages']} ({len(rows)} resultados):\n",
            ]
            if data.get("aviso"):
                parts.insert(1, f"⚠ {data['aviso']}")
            for i, r in enumerate(rows, 1):
                parts.append(f"{i}. {r.get('titulo', 'Sin título')} ({r.get('anio', '?')})")
                parts.append(f"   ID: {r.get('id')} · idno: {r.get('idno')}")
                parts.append(f"   Entidad: {r.get('entidad')}")
                microdatos = "sí" if r.get("microdatos_disponibles") else "no (solo agregados)"
                parts.append(
                    f"   Microdatos disponibles: {microdatos} (tipo_acceso: {r.get('tipo_acceso')})"
                )
                parts.append(f"   URL: {r.get('url')}")
                parts.append("")
            if data.get("aviso_verificacion"):
                parts.append(data["aviso_verificacion"])
            return "\n".join(parts)

        return render_structured(payload, format, text_builder=to_text)
