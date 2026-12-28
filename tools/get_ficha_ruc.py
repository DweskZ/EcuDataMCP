import asyncio
import re
from typing import Annotated, Any, Literal

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import CallToolResult

from helpers.format_out import render_structured
from helpers.geo_proxy import hidden_tools
from helpers.logging import log_tool
from helpers.result_types import ResultadoFicha
from helpers.sources import supercias_financials, supercias_financials_calidad
from helpers.tool_meta import READ_ONLY
from tools.get_financials import _DISPLAY_FIELDS

# One slow source must not hold back the ones that already answered.
# Under the ~60 s that MCP clients allow a call, over the 30 s that
# supercias_client waits for its directory.
_SECTION_TIMEOUT_SECONDS = 45.0

# Section -> (title, tool that answers it, its arguments besides format).
_SECTIONS: dict[str, tuple[str, str, Any]] = {
    "sri": (
        "Registro tributario (SRI)",
        "get_sri_ruc_info",
        lambda ruc: {"ruc": ruc, "include_establecimientos": False},
    ),
    "supercias": (
        "Registro societario (Supercías)",
        "get_compania_info",
        lambda ruc: {"ruc": ruc},
    ),
    "financieros": (
        "Balances (Supercías)",
        "get_financials",
        lambda ruc: {"expediente_or_ruc": ruc},
    ),
}
# What the three tools say when the source did answer. Any other failure is an
# `error`, including a parser's own "No se encontró la fila de encabezado".
_ANSWERS = {
    "sin_registro": re.compile(
        r"no se encontró (ninguna compañía|información pública)", re.IGNORECASE
    ),
    "ambiguo": re.compile(r"corresponde a varias compañías"),
}
_STATUS_LABELS = {
    "sin_registro": "Sin registro",
    "ambiguo": "Varias compañías",
    "error": "No disponible",
}
_SRI_FIELDS = (
    ("razon_social", "Razón social"),
    ("nombre_comercial", "Nombre comercial"),
    ("estado", "Estado"),
    ("tipo_contribuyente", "Tipo de contribuyente"),
    ("actividad_economica_principal", "Actividad principal"),
    ("fecha_inicio_actividades", "Inicio de actividades"),
    ("fecha_cese_actividades", "Cese de actividades"),
)
_SUPERCIAS_FIELDS = (
    ("nombre", "Nombre"),
    ("expediente", "Expediente"),
    ("situacion_legal", "Situación legal"),
    ("tipo", "Tipo"),
    ("fecha_constitucion", "Fecha de constitución"),
    ("representante", "Representante"),
    ("capital_suscrito", "Capital suscrito"),
    ("ciiu_nivel_6", "CIIU"),
    ("ultimo_balance", "Último balance presentado"),
    ("directorio_descargado_en", "Directorio descargado"),
    ("aviso", "Aviso"),
)


async def _read_section(mcp: MCPServer, section: str, ruc: str) -> dict[str, Any]:
    """Run the section's own tool and say how it went.

    Going through the registered tool, and not its client, keeps the routing
    between hosted copies (helpers/routing.py): each source is asked from the
    copy that reaches it.
    """
    _, tool, arguments = _SECTIONS[section]
    try:
        async with asyncio.timeout(_SECTION_TIMEOUT_SECONDS):
            result = await mcp.call_tool(tool, {**arguments(ruc), "format": "json"})
        # None of the three tools asks the caller for more input.
        assert isinstance(result, CallToolResult)
    except TimeoutError:
        detail = f"No respondió en {_SECTION_TIMEOUT_SECONDS:.0f} segundos."
    except ToolError as exc:
        detail = str(exc)
    else:
        # A forwarded call comes back marked as an error instead of raising.
        if not result.is_error:
            return {"estado": "ok", "tool": tool, "datos": result.structured_content}
        detail = " ".join(getattr(block, "text", "") for block in result.content)
    detail = detail.removeprefix(f"Error executing tool {tool}: ").removeprefix("Error: ")
    if detail.startswith("Unknown tool"):  # hidden here, see helpers/geo_proxy.py
        detail = "Este servidor no llega a la fuente."
    status = next((name for name, text in _ANSWERS.items() if text.search(detail)), "error")
    return {"estado": status, "tool": tool, "detalle": detail}


def _field_lines(data: dict[str, Any], fields: tuple[tuple[str, str], ...]) -> list[str]:
    return [f"  {label}: {data[key]}" for key, label in fields if data.get(key) not in (None, "")]


def _financial_lines(data: dict[str, Any]) -> list[str]:
    lines = [
        f"  {line}"
        for line in (
            *supercias_financials.bulk_copy_lines(data),
            *supercias_financials.stale_warning_lines(data),
            *(f"Nota: {note}" for note in data.get("notas") or []),
        )
    ]
    for year in data["years"]:
        # Unranked rows have no figures (see get_financials).
        if year.get("id_estado_financiero") is None:
            lines.append(f"  Año fiscal {year['anio']}: sin estado financiero presentado.")
            continue
        lines.append(f"  Año fiscal {year['anio']}:")
        lines += [f"  {line}" for line in _field_lines(year, _DISPLAY_FIELDS)]
        lines += supercias_financials_calidad.row_lines(year, "    ")
    return lines if data["years"] else [*lines, "  Sin balances en la base."]


def _to_text(payload: dict[str, Any]) -> str:
    parts = [f"Ficha del RUC {payload['ruc']}: {payload['nombre']}"]
    for section, (title, _, _) in _SECTIONS.items():
        result = payload["secciones"][section]
        parts += ["", title]
        if result["estado"] != "ok":
            parts.append(f"  {_STATUS_LABELS[result['estado']]}: {result['detalle']}")
        elif section == "financieros":
            parts += _financial_lines(result["datos"])
        else:
            fields = _SRI_FIELDS if section == "sri" else _SUPERCIAS_FIELDS
            parts += _field_lines(result["datos"], fields)
    return "\n".join([*parts, "", payload["contratos"]])


def register_get_ficha_ruc_tool(mcp: MCPServer) -> None:
    @mcp.tool(
        title="Ver la ficha completa de un RUC",
        description=(
            "One 13-digit RUC across sources in a single call: SRI record, Supercías "
            "registry and latest balance sheets. Each section reports "
            "its own status, so one source being down does not hide the others."
        ),
        annotations=READ_ONLY,
    )
    @log_tool
    async def get_ficha_ruc(
        ruc: str,
        anios: int = 3,
        format: Literal["text", "json"] = "text",
    ) -> Annotated[CallToolResult, ResultadoFicha]:
        """
        Join what the SRI and Supercías publish about one RUC.

        Runs get_sri_ruc_info, get_compania_info and get_financials at the
        same time and returns their results under `secciones`: `sri`,
        `supercias` and `financieros`. Each has `estado`: `ok` (with `datos`),
        `sin_registro` (the source answered and does not have that RUC; normal
        in Supercías for people, public bodies and some closed companies),
        `ambiguo` (several companies share the RUC: call get_financials with
        one of the expedientes in `detalle`) or `error` (the source could not
        be read; `detalle` says why, and it does not mean there is no record).
        Fails only when no section is `ok`. SRI establishments are left out:
        get_sri_ruc_info has them.

        Public contracts are not joined: SERCOP's search takes names, not RUCs,
        so a match would not prove it is the same supplier. Use
        search_contratos with the name instead.

        Args:
            ruc: 13-digit RUC. By name, use search_sri_ruc or search_companias
            anios: Latest fiscal years of balance sheets to include (1-20)
            format: text | json
        """
        ruc = ruc.strip()
        if not re.fullmatch(r"[0-9]{13}", ruc):
            raise ToolError("Error: el RUC debe contener exactamente 13 dígitos.")
        results = await asyncio.gather(*(_read_section(mcp, name, ruc) for name in _SECTIONS))
        sections = dict(zip(_SECTIONS, results, strict=True))
        if all(section["estado"] != "ok" for section in results):
            reasons = "; ".join(
                f"{_SECTIONS[name][0]}: {section['detalle']}" for name, section in sections.items()
            )
            raise ToolError(f"Ninguna fuente devolvió datos del RUC {ruc}. {reasons}")

        if sections["financieros"]["estado"] == "ok":
            data = sections["financieros"]["datos"]
            data["years"] = data["years"][: min(max(anios, 1), 20)]
        name = next(
            (
                section["datos"][key]
                for section, key in zip(results, ("razon_social", "nombre", "nombre"), strict=True)
                if section["estado"] == "ok" and section["datos"].get(key)
            ),
            "sin nombre",
        )
        payload = {
            "ruc": ruc,
            "nombre": name,
            "secciones": sections,
            "contratos": (
                "Contratos públicos: no se incluyen porque SERCOP busca por nombre y no por RUC."
                + (
                    ""
                    if "search_contratos" in hidden_tools()
                    else " Prueba search_contratos con la razón social en query y supplier."
                )
            ),
        }
        return render_structured(payload, format, text_builder=_to_text)
