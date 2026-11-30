from typing import Annotated, Literal

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import CallToolResult

from helpers.format_out import render_structured
from helpers.logging import log_tool
from helpers.result_types import ResultadoFicha
from helpers.sources import gobec_client
from helpers.sources.gobec_client import _clean_html
from helpers.tool_errors import tool_errors
from helpers.tool_meta import READ_ONLY


def register_get_tramite_info_tool(mcp: MCPServer) -> None:
    @mcp.tool(
        title="Ver detalle de un trámite gubernamental",
        description=(
            "One gob.ec trámite's requirements, beneficiaries, cost and responsible "
            "institution (tramite_id from search_tramites)."
        ),
        annotations=READ_ONLY,
    )
    @log_tool
    async def get_tramite_info(
        tramite_id: str, format: Literal["text", "json"] = "text"
    ) -> Annotated[CallToolResult, ResultadoFicha]:
        """
        Get detailed information about a specific government procedure (trámite).

        Returns the procedure name, description, requirements, beneficiaries,
        cost, and the institution responsible. Get the tramite_id from search_tramites.

        Args:
            tramite_id: The procedure ID (e.g. "18009")
            format: text | json
        """
        if not tramite_id.isdigit():
            raise ToolError(
                f"ID de trámite inválido: '{tramite_id}'. Usa el ID numérico "
                "que devuelve search_tramites."
            )

        with tool_errors("Error al obtener trámite"):
            t = await gobec_client.get_tramite(tramite_id)

        if not t:
            raise ToolError(f"No se encontró el trámite con ID '{tramite_id}'.")

        try:
            regs = await gobec_client.get_tramite_regulaciones(tramite_id)
        except Exception:
            regs = []

        payload = {
            "tramite_id": t.get("tramite_id", tramite_id),
            "nombre": t.get("nombre"),
            "codigo": t.get("codigo"),
            "url": t.get("url"),
            "institucion_id": t.get("institucion_id"),
            "descripcion": _clean_html(t.get("descripcion", "")),
            "beneficiarios": _clean_html(t.get("beneficiarios", "")),
            "requisitos_obligatorios": _clean_html(t.get("requisitos_obligatorios", "")),
            "requisitos_opcionales": _clean_html(t.get("requisitos_opcionales", "")),
            "procedimiento": _clean_html(t.get("procedimiento", "")),
            "costo": _clean_html(t.get("costo", "")),
            "tiempo_estimado": _clean_html(t.get("tiempo_estimado", t.get("tiempo", ""))),
            "canales_atencion": _clean_html(t.get("canales_atencion", "")),
            "regulaciones": [
                {
                    "regulacion_id": r.get("regulacion_id"),
                    "regulacion": _clean_html(r.get("regulacion") or r.get("nombre") or "").strip(
                        '"'
                    ),
                    "registro_oficial_numero": r.get("registro_oficial_numero"),
                }
                for r in regs[:8]
            ],
        }

        def to_text(data: dict) -> str:
            parts = [f"Trámite: {data.get('nombre') or 'Desconocido'}", ""]
            parts.append(f"ID: {data.get('tramite_id')}")
            if data.get("codigo"):
                parts.append(f"Código: {data['codigo']}")
            if data.get("url"):
                parts.append(f"URL: {data['url']}")
            if data.get("institucion_id"):
                parts.append(f"Institución ID: {data['institucion_id']}")
            for label, key in (
                ("Descripción", "descripcion"),
                ("Beneficiarios", "beneficiarios"),
                ("Requisitos obligatorios", "requisitos_obligatorios"),
                ("Requisitos opcionales", "requisitos_opcionales"),
                ("Procedimiento", "procedimiento"),
                ("Costo", "costo"),
                ("Tiempo estimado", "tiempo_estimado"),
                ("Canales de atención", "canales_atencion"),
            ):
                val = data.get(key) or ""
                if val:
                    parts.append("")
                    parts.append(
                        f"{label}:\n{val}" if "\n" in val or len(val) > 80 else f"{label}: {val}"
                    )
            regs_list = data.get("regulaciones") or []
            if regs_list:
                parts.append("")
                parts.append(f"Regulaciones relacionadas ({len(regs_list)}):")
                for i, reg in enumerate(regs_list, 1):
                    parts.append(
                        f"{i}. {reg.get('regulacion') or 'Regulación'} "
                        f"(ID: {reg.get('regulacion_id', '?')})"
                    )
                    if reg.get("registro_oficial_numero"):
                        parts.append(f"   R.O.: {reg['registro_oficial_numero']}")
                parts.append(
                    "Tip: Usa get_regulacion_info(regulacion_id='...') para el detalle/PDF."
                )
            return "\n".join(parts)

        return render_structured(payload, format, text_builder=to_text)
