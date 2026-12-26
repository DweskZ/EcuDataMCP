from typing import Annotated, Literal

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import CallToolResult

from helpers.env_config import get_base_url
from helpers.format_out import render_structured
from helpers.logging import log_tool
from helpers.result_types import ResultadoFicha
from helpers.sources import sercop_client
from helpers.tool_errors import tool_errors
from helpers.tool_meta import READ_ONLY


def _money(amount: object, currency: str = "") -> str:
    try:
        val = float(amount)  # type: ignore[arg-type]
        text = f"{val:,.2f}"
    except (TypeError, ValueError):
        text = str(amount)
    return f"{text} {currency}".strip()


_MAX_ITEMS = 10  # awards and contracts in the payload
_MAX_SUPPLIERS = 5
_TEXT_ITEMS = 5
_TEXT_SUPPLIERS = 3

# Measured on the 2026 bulk file: see helpers/sources/sercop_bulk_build.py.
_NOTA_CONTRATOS = (
    "El monto de los contratos (`contracts[].value`) no es confiable: la fuente trae errores de "
    "digitación (en el archivo anual de 2026 hay una adjudicación de USD 15.000 con un contrato "
    "de 180.000.000). Usa el monto adjudicado (`awards[].value`) y verifica el del contrato en "
    "el expediente del portal."
)


def _conteo(shown: int, total: int) -> str:
    return str(total) if shown >= total else f"mostrando {shown} de {total}"


def register_get_contrato_info_tool(mcp: MCPServer) -> None:
    @mcp.tool(
        title="Ver el expediente OCDS de un contrato SERCOP",
        description=(
            "Full OCDS record of one SERCOP procurement process (ocid from "
            "search_contratos): buyer, tender, awards, contracts."
        ),
        annotations=READ_ONLY,
    )
    @log_tool
    async def get_contrato_info(
        ocid: str, format: Literal["text", "json"] = "text"
    ) -> Annotated[CallToolResult, ResultadoFicha]:
        """
        Get the full OCDS record for a public procurement procedure (SERCOP).

        Returns buyer, tender, awards, contracts and useful links when available.
        Get the ocid from search_contratos. Lists at most 10 awards, 10
        contracts and 5 suppliers per award (5, 5 and 3 in text);
        `total_adjudicaciones`, `total_contratos` and each award's
        `total_proveedores` give the full counts, so do not add up a cut list.
        Contract amounts (`contracts[].value`) have known typing errors in the
        source: quote the award amount and check the contract in the file.

        Args:
            ocid: Open Contracting ID, e.g. "ocds-5wno2w-001-LICO-GPLR-2020-2805"
            format: text | json
        """
        ocid = (ocid or "").strip()
        if not ocid:
            raise ToolError("Error: ocid es obligatorio.")

        with tool_errors(
            f"Error al obtener contrato '{ocid}'", suffix=". Si es 429, reintenta en unos segundos."
        ):
            package = await sercop_client.get_contract_record(ocid)

        records = package.get("records") or []

        # Some OCDS endpoints answer with a release package (top-level
        # `releases`) instead of a record package; wrap it so both shapes read
        # the same way.
        if not records and package.get("releases"):
            records = [{"ocid": ocid, "releases": package["releases"]}]
        if not records:
            keys = ", ".join(sorted(package)) or "respuesta vacía"
            raise ToolError(
                f"No se encontró el proceso con OCID '{ocid}' "
                f"(la API de SERCOP respondió sin 'records'; claves: {keys})."
            )

        record = records[0]
        releases = record.get("releases") or []
        release = releases[-1] if releases else {}
        site = get_base_url("sercop_site").rstrip("/")

        buyer = release.get("buyer") or {}
        tender = release.get("tender") or {}
        awards = release.get("awards") or []
        contracts = release.get("contracts") or []
        tags = release.get("tag") or []

        payload = {
            "ocid": record.get("ocid", ocid),
            "portal": f"{site}/procedimientos",
            "license": package.get("license"),
            "buyer": {"name": buyer.get("name"), "id": buyer.get("id")} if buyer else None,
            "tender": {
                "id": tender.get("id"),
                "title": tender.get("title"),
                "status": tender.get("status"),
                "method": tender.get("procurementMethodDetails") or tender.get("procurementMethod"),
                "value": tender.get("value"),
                "description": (tender.get("description") or "").strip() or None,
            }
            if tender
            else None,
            "total_adjudicaciones": len(awards),
            "total_contratos": len(contracts),
            "awards": [
                {
                    "id": a.get("id"),
                    "title": a.get("title"),
                    "status": a.get("status"),
                    "value": a.get("value"),
                    "total_proveedores": len(a.get("suppliers") or []),
                    "suppliers": [
                        {"name": s.get("name"), "id": s.get("id")}
                        for s in (a.get("suppliers") or [])[:_MAX_SUPPLIERS]
                    ],
                }
                for a in awards[:_MAX_ITEMS]
            ],
            "contracts": [
                {
                    "id": c.get("id"),
                    "title": c.get("title"),
                    "status": c.get("status"),
                    "value": c.get("value"),
                }
                for c in contracts[:_MAX_ITEMS]
            ],
            "tags": tags,
            "date": release.get("date"),
        }
        if any((c["value"] or {}).get("amount") is not None for c in payload["contracts"]):
            payload["nota"] = _NOTA_CONTRATOS

        def to_text(data: dict) -> str:
            parts = [
                "Proceso de contratación (OCDS)",
                f"OCID: {data['ocid']}",
                f"Portal: {data['portal']}",
            ]
            if data.get("license"):
                parts.append(f"Licencia: {data['license']}")
            buyer_d = data.get("buyer") or {}
            if buyer_d:
                parts.append("")
                parts.append(f"Comprador: {buyer_d.get('name', '?')}")
                if buyer_d.get("id"):
                    parts.append(f"Buyer ID: {buyer_d['id']}")
            tender_d = data.get("tender") or {}
            if tender_d:
                parts.append("")
                parts.append(f"Licitación: {tender_d.get('title') or tender_d.get('id', '')}")
                if tender_d.get("status"):
                    parts.append(f"Estado: {tender_d['status']}")
                if tender_d.get("method"):
                    parts.append(f"Método: {tender_d['method']}")
                value = tender_d.get("value") or {}
                if value.get("amount") is not None:
                    parts.append(
                        f"Valor estimado: {_money(value.get('amount'), value.get('currency', 'USD'))}"
                    )
                if tender_d.get("description"):
                    parts.append(f"Descripción: {str(tender_d['description'])[:600]}")
            if data.get("awards"):
                parts.append("")
                shown = data["awards"][:_TEXT_ITEMS]
                parts.append(
                    f"Adjudicaciones ({_conteo(len(shown), data['total_adjudicaciones'])}):"
                )
                for i, award in enumerate(shown, 1):
                    parts.append(f"{i}. {award.get('title') or award.get('id', 'Adjudicación')}")
                    if award.get("status"):
                        parts.append(f"   Estado: {award['status']}")
                    aval = award.get("value") or {}
                    if aval.get("amount") is not None:
                        parts.append(
                            f"   Monto: {_money(aval.get('amount'), aval.get('currency', 'USD'))}"
                        )
                    proveedores = (award.get("suppliers") or [])[:_TEXT_SUPPLIERS]
                    for s in proveedores:
                        parts.append(f"   Proveedor: {s.get('name', '?')}")
                    if award["total_proveedores"] > len(proveedores):
                        parts.append(
                            f"   Proveedores: {_conteo(len(proveedores), award['total_proveedores'])}"
                        )
            if data.get("contracts"):
                parts.append("")
                shown = data["contracts"][:_TEXT_ITEMS]
                parts.append(f"Contratos ({_conteo(len(shown), data['total_contratos'])}):")
                for i, contract in enumerate(shown, 1):
                    parts.append(f"{i}. {contract.get('title') or contract.get('id', 'Contrato')}")
                    if contract.get("status"):
                        parts.append(f"   Estado: {contract['status']}")
                    cval = contract.get("value") or {}
                    if cval.get("amount") is not None:
                        parts.append(
                            f"   Monto: {_money(cval.get('amount'), cval.get('currency', 'USD'))}"
                        )
                if data.get("nota"):
                    parts.append(f"Nota: {data['nota']}")
            if data.get("tags"):
                parts.append("")
                parts.append(f"Etapas OCDS: {', '.join(data['tags'])}")
            if data.get("date"):
                parts.append(f"Fecha release: {data['date']}")
            return "\n".join(parts)

        return render_structured(payload, format, text_builder=to_text)
