import json
from typing import Annotated, Literal

import httpx
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import CallToolResult

from helpers.csv_reader import format_table
from helpers.format_out import cap_table, render_structured
from helpers.logging import log_tool
from helpers.result_types import ResultadoTabla
from helpers.sources import ckan_client
from helpers.tool_errors import tool_errors
from helpers.tool_meta import READ_ONLY


def register_query_resource_data_tool(mcp: MCPServer) -> None:
    @mcp.tool(
        title="Consultar los datos de un recurso (DataStore)",
        description=(
            "Query a tabular CKAN resource through the DataStore without "
            "downloading it: full-text query, exact filters (filters_json), sort "
            "and pagination."
        ),
        annotations=READ_ONLY,
    )
    @log_tool
    async def query_resource_data(
        resource_id: str,
        query: str = "",
        filters_json: str = "",
        rows: int = 20,
        offset: int = 0,
        sort: str = "",
        source: ckan_client.CkanSource = "nacional",
        format: Literal["text", "json"] = "text",
    ) -> Annotated[CallToolResult, ResultadoTabla]:
        """
        Query a tabular resource via CKAN DataStore without downloading the full file.

        Prefer this over preview_resource_data when the resource is in the DataStore
        (most CSV resources on the portal). Supports full-text query, JSON filters,
        sorting and pagination.

        Args:
            resource_id: Resource UUID (from list_dataset_resources)
            query: Optional full-text search across datastore fields
            filters_json: Optional JSON object of exact field filters,
                          e.g. '{"provincia":"Pichincha"}'
            rows: Number of records to return (default 20, max 100)
            offset: Pagination offset (default 0). A page too big to send whole is
                    cut and says the offset to go on from.
            sort: Optional sort expression, e.g. "anio desc"
            source: "nacional" (default), "cuenca" (Cuenca municipal portal),
                    "latacunga" (Latacunga municipal portal), or "iadb" (IADB's
                    open-data portal, data.iadb.org — NOT Ecuador-only, a
                    regional/global catalog)
            format: text | json
        """
        rows = min(max(rows, 1), 100)
        offset = max(offset, 0)

        filters = None
        if filters_json.strip():
            with tool_errors(
                labels={json.JSONDecodeError: "Error: filters_json no es JSON válido"}
            ):
                parsed = json.loads(filters_json)
            if not isinstance(parsed, dict):
                raise ToolError("Error: filters_json debe ser un objeto JSON (diccionario).")
            filters = parsed

        try:
            result = await ckan_client.datastore_search(
                resource_id=resource_id,
                filters=filters,
                q=query,
                limit=rows,
                offset=offset,
                sort=sort,
                source=source,
            )
        except httpx.HTTPStatusError as e:
            if e.response.status_code == 404:
                raise ToolError(
                    f"Error: recurso '{resource_id}' no encontrado o sin DataStore. "
                    "Prueba preview_resource_data para descargar el archivo."
                ) from e
            if e.response.status_code >= 500:
                raise ToolError(
                    f"Error: el DataStore respondió HTTP {e.response.status_code} para "
                    f"'{resource_id}'; suele pasar cuando el archivo no está cargado en el "
                    "DataStore. Toma su URL con get_resource_info y léela con "
                    "read_zip_member(url=..., member='') o aggregate_csv."
                ) from e
            raise ToolError(f"Error: HTTP {e.response.status_code} - {e}") from e
        except ValueError as e:
            raise ToolError(
                f"Error de DataStore: {e}. "
                "Si el recurso no está indexado, usa preview_resource_data."
            ) from e
        except Exception as e:
            raise ToolError(f"Error al consultar DataStore: {e}") from e

        records = result.get("records") or []
        fields = result.get("fields") or []
        total = result.get("total", len(records))
        headers = [f.get("id") for f in fields if f.get("id") and f.get("id") != "_id"]
        if not headers and records:
            headers = [k for k in records[0] if k != "_id"]

        payload = {
            "resource_id": resource_id,
            "total": total,
            "offset": offset,
            "rows": len(records),
            "query": query or None,
            "filters": filters,
            "sort": sort or None,
            "headers": headers,
            "records": [{h: rec.get(h) for h in headers} for rec in records],
        }

        capped = cap_table(payload, "records", offset=offset)
        if capped is not payload:
            payload = {**capped, "rows": len(capped["records"])}

        if not records:
            # Legitimate empty result (query matched zero rows), not a failure.
            return render_structured(
                payload,
                format,
                text_builder=lambda d: (
                    f"DataStore vacío o sin coincidencias para resource_id={d['resource_id']}. "
                    f"Total reportado: {d['total']}."
                ),
            )

        def to_text(data: dict) -> str:
            table_rows = [
                # A null is an empty cell, not the word "None".
                ["" if rec.get(h) is None else str(rec[h])[:80] for h in data["headers"]]
                for rec in data["records"]
            ]
            parts = [
                f"DataStore query — resource_id: {data['resource_id']}",
                f"Total registros: {data['total']}",
                f"Mostrando: {data['rows']} (offset={data['offset']})",
            ]
            if data.get("query"):
                parts.append(f"Query: {data['query']}")
            if data.get("filters"):
                parts.append(f"Filters: {json.dumps(data['filters'], ensure_ascii=False)}")
            if data.get("sort"):
                parts.append(f"Sort: {data['sort']}")
            parts.append("")
            parts.append(format_table(data["headers"], table_rows))
            parts.append("")
            parts.append(
                "Tip: ajusta offset/rows para paginar, o usa filters_json para filtros exactos."
            )
            return "\n".join(parts)

        return render_structured(payload, format, text_builder=to_text)
