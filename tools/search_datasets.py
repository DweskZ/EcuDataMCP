from typing import Annotated, Any, Literal

from mcp.server.mcpserver import MCPServer
from mcp.types import CallToolResult

from helpers.format_out import cap_rows, render_structured
from helpers.logging import log_tool
from helpers.result_types import ResultadoBusqueda
from helpers.sources import ckan_client
from helpers.tool_errors import tool_errors
from helpers.tool_meta import READ_ONLY

MAX_RESPONSE_BYTES = 60_000
_COMPACT_RESOURCE_KEYS = ("id", "name", "format", "size", "url")


def _compact_dataset(ds: dict[str, Any]) -> dict[str, Any]:
    """Keep what's needed to pick a dataset and its files, dropping the bulk
    (descriptions, organisation blocks, per-resource metadata)."""
    org = ds.get("organization")
    return {
        "id": ds.get("id"),
        "name": ds.get("name"),
        "title": ds.get("title"),
        "metadata_modified": ds.get("metadata_modified"),
        "organization": org.get("title") if isinstance(org, dict) else None,
        "resources": [
            {k: r.get(k) for k in _COMPACT_RESOURCE_KEYS} for r in ds.get("resources") or []
        ],
    }


def register_search_datasets_tool(mcp: MCPServer) -> None:
    @mcp.tool(
        title="Buscar datasets en el portal de datos abiertos",
        description=(
            "Search CKAN open-data datasets (national portal by default; see "
            'source). Use sort="recent" without a query to browse new or updated '
            "datasets. Next: list_dataset_resources. For trámites, regulations or "
            "contracts use search_ecuador."
        ),
        annotations=READ_ONLY,
    )
    @log_tool
    async def search_datasets(
        query: str = "",
        page: int = 1,
        page_size: int = 20,
        category: str = "",
        sort: Literal["relevance", "recent"] = "relevance",
        source: ckan_client.CkanSource = "nacional",
        compact: bool = False,
        fields: str = "",
        format: Literal["text", "json"] = "text",
    ) -> Annotated[CallToolResult, ResultadoBusqueda]:
        """
        Search for datasets on Ecuador's open data portal (www.datosabiertos.gob.ec).

        This is the starting point for exploring government data from 98+ public institutions.
        Use short, specific queries in Spanish for best results.

        Typical workflow: search_datasets → list_dataset_resources → preview_resource_data

        Args:
            query: Search keywords (e.g. "empleo", "salud", "presupuesto", "SRI recaudación").
                   Optional when sort="recent" — omit it to browse newly
                   published/updated datasets without a keyword.
            page: Page number (1-based, default: 1)
            page_size: Results per page (default: 20, max: 100)
            category: Optional category filter (e.g. "sal" for Salud, "edu" for Educación).
                      Use list_categories to see all available categories.
            sort: "relevance" (default, CKAN's own ranking) or "recent"
                  (sort by metadata_modified descending, to discover newly
                  added or freshly refreshed datasets)
            source: "nacional" (www.datosabiertos.gob.ec, default), "cuenca"
                    (cuencaendatos.cuenca.gob.ec, the Cuenca municipal open-data
                    portal), "latacunga" (datosabiertos.latacunga.gob.ec,
                    the Latacunga municipal open-data portal) — separate,
                    smaller CKAN catalogs — or "iadb" (data.iadb.org, the
                    Inter-American Development Bank's open-data portal — NOT
                    Ecuador-only, a regional/global catalog: Latin Macro Watch
                    macro/financial indicators for 26 LAC countries, the
                    World Bank/IADB Database of Political Institutions for
                    ~180 countries)
            compact: Shrink each dataset in the JSON output to id, name, title,
                     metadata_modified, organization and its resources (id,
                     name, format, size, url). Full results can reach 100+ KB
                     per page; the JSON is capped at ~60 KB and cut-off pages
                     say so in metadatos.truncado.
            fields: Comma-separated dataset keys to keep in the JSON output
                    (e.g. "name,title,metadata_modified"); applied after compact.
            format: text | json
        """
        page_size = min(max(page_size, 1), 100)
        start = (max(page, 1) - 1) * page_size
        recent = sort == "recent"
        effective_query = query or ("*:*" if recent else "")
        sort_param = "metadata_modified desc" if recent else ""
        with tool_errors("Error al buscar datasets"):
            result = await ckan_client.search_datasets(
                query=effective_query,
                rows=page_size,
                start=start,
                category=category,
                sort=sort_param,
                source=source,
            )

        datasets = result.get("results", [])
        total = result.get("count", 0)
        site = ckan_client.site_url(source).rstrip("/")
        text_datasets = datasets
        if compact:
            datasets = [_compact_dataset(ds) for ds in datasets]
        keep = [f.strip() for f in fields.split(",") if f.strip()]
        if keep:
            datasets = [{k: ds[k] for k in keep if k in ds} for ds in datasets]
        payload = {
            "query": query,
            "recent": recent,
            "total": total,
            "page": page,
            "results": datasets,
            "site": site,
        }
        # Full CKAN objects can reach hundreds of KB per page; cap what is
        # sent and say so in metadatos instead of relying on the client.
        payload = cap_rows(
            payload,
            "results",
            MAX_RESPONSE_BYTES,
            hint="repetir la misma página con compact=true o un page_size menor",
        )
        # The text view reads description, tags and organisation, which compact
        # and fields may have dropped from the JSON payload.
        text_payload = {**payload, "results": text_datasets[: len(payload["results"])]}

        def to_text(data: dict) -> str:
            rows = data.get("results") or []
            if not rows:
                if data["total"] > 0:
                    tema = f" para: '{data['query']}'" if data["query"] else ""
                    return (
                        f"No hay datasets en la página {data['page']}{tema} "
                        f"(hay {data['total']} en total)."
                    )
                if data["recent"] and not data["query"]:
                    return "No se encontraron datasets recientes."
                return f"No se encontraron datasets para: '{data['query']}'"
            header = (
                "Datasets actualizados recientemente (CKAN)"
                if data["recent"] and not data["query"]
                else f"Se encontraron {data['total']} dataset(s) para: '{data['query']}'"
            )
            parts = [
                header,
                f"Página {data['page']} (mostrando {len(rows)} resultados):\n",
            ]
            for i, ds in enumerate(rows, 1):
                parts.append(f"{i}. {ds.get('title', 'Sin título')}")
                parts.append(f"   ID: {ds.get('name') or ds.get('id')}")
                notes = ds.get("notes", "")
                if notes:
                    parts.append(f"   Descripción: {notes[:200]}...")
                org = ds.get("organization")
                if org and isinstance(org, dict):
                    parts.append(f"   Organización: {org.get('title', '')}")
                tags = ds.get("tags", [])
                if tags:
                    tag_names = [t.get("display_name", t.get("name", "")) for t in tags[:5]]
                    parts.append(f"   Tags: {', '.join(tag_names)}")
                num_res = ds.get("num_resources", len(ds.get("resources", [])))
                parts.append(f"   Recursos: {num_res}")
                slug = ds.get("name", ds.get("id", ""))
                parts.append(f"   URL: {data['site']}/dataset/{slug}")
                parts.append("")
            truncado = (data.get("metadatos") or {}).get("truncado")
            if truncado:
                parts.append(
                    f"Respuesta recortada: se omitieron {truncado['filas_omitidas']} "
                    f"resultado(s) por tamaño; {truncado['como_pedir_el_resto']}."
                )
            return "\n".join(parts)

        return render_structured(payload, format, text_builder=lambda _: to_text(text_payload))
