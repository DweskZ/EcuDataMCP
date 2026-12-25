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
        cost, validity, opening hours, contact and the institution responsible.
        Get the tramite_id from search_tramites.

        `costo` is gob.ec's yes/no flag and `costo_detalle` its text with the
        amounts; the two sometimes disagree in the source. `tiempo_atencion` is
        the number gob.ec stores, which declares no unit: do not report it as
        minutes, hours or days.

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

        regulaciones_error = None
        try:
            regs = await gobec_client.get_tramite_regulaciones(tramite_id)
        except Exception as e:
            regs = []
            regulaciones_error = str(e) or type(e).__name__

        payload = {
            "tramite_id": t.get("tramite_id", tramite_id),
            "nombre": t.get("nombre"),
            "codigo": t.get("codigo"),
            "url": t.get("url"),
            "institucion_id": t.get("institucion_id"),
            "descripcion": _clean_html(t.get("descripcion", "")),
            "beneficiarios": _clean_html(t.get("beneficiarios", "")),
            "requisitos_obligatorios": _clean_html(t.get("requisitos_obligatorios", "")),
            "requisitos_especiales": _clean_html(t.get("requisitos_especiales", "")),
            "procedimiento": _clean_html(t.get("procedimiento", "")),
            "costo": _clean_html(t.get("costo", "")),
            "costo_detalle": _clean_html(t.get("costo_detalle", "")),
            "vigencia": _clean_html(t.get("vigencia", "")),
            "vigencia_detalle": _clean_html(t.get("vigencia_detalle", "")),
            "tiempo_atencion": t.get("tiempo_atencion") or None,
            "horario": _clean_html(t.get("horario", "")),
            "tramite_enlinea_url": t.get("tramite_enlinea_url") or None,
            "contacto": {
                "nombre": t.get("contacto_nombre") or None,
                "telefono": t.get("contacto_telefono") or None,
                "correo": t.get("contacto_correo") or None,
            },
            "total_regulaciones": len(regs),
            "regulaciones_error": regulaciones_error,
            "regulaciones": [
                {
                    "regulacion_id": r.get("regulacion_id"),
                    "regulacion": _clean_html(r.get("regulacion_nombre") or "").strip('"'),
                    "articulo": _clean_html(r.get("articulo") or "") or None,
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
                ("Requisitos especiales", "requisitos_especiales"),
                ("Procedimiento", "procedimiento"),
                ("Tiene costo", "costo"),
                ("Detalle del costo", "costo_detalle"),
                ("Tiene vigencia", "vigencia"),
                ("Detalle de la vigencia", "vigencia_detalle"),
                ("Horario de atención", "horario"),
                ("Trámite en línea", "tramite_enlinea_url"),
            ):
                val = data.get(key) or ""
                if val:
                    parts.append("")
                    parts.append(
                        f"{label}:\n{val}" if "\n" in val or len(val) > 80 else f"{label}: {val}"
                    )
            if data["tiempo_atencion"]:
                parts.append("")
                parts.append(
                    f"Tiempo de atención: {data['tiempo_atencion']} (gob.ec no declara la unidad)"
                )
            contacto = [v for v in data["contacto"].values() if v]
            if contacto:
                parts.append("")
                parts.append(f"Contacto: {' · '.join(contacto)}")
            if data["regulaciones_error"]:
                parts.append("")
                parts.append(
                    f"No se pudieron leer las regulaciones relacionadas: "
                    f"{data['regulaciones_error']}"
                )
            regs_list = data.get("regulaciones") or []
            if regs_list:
                parts.append("")
                parts.append(
                    f"Regulaciones relacionadas ({len(regs_list)} de {data['total_regulaciones']}):"
                )
                for i, reg in enumerate(regs_list, 1):
                    parts.append(
                        f"{i}. {reg.get('regulacion') or 'Regulación'} "
                        f"(ID: {reg.get('regulacion_id', '?')})"
                    )
                    if reg.get("articulo"):
                        parts.append(f"   Artículo: {reg['articulo']}")
                parts.append(
                    "Tip: Usa get_regulacion_info(regulacion_id='...') para el detalle/PDF."
                )
            return "\n".join(parts)

        return render_structured(payload, format, text_builder=to_text)
