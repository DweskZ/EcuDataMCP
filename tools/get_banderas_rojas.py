from typing import Annotated, Literal

from mcp.server.mcpserver import MCPServer
from mcp.types import CallToolResult

from helpers.format_out import render_structured
from helpers.logging import log_tool
from helpers.result_types import ResultadoBusqueda
from helpers.sources import banderas_rojas_client
from helpers.tool_errors import tool_errors
from helpers.tool_meta import READ_ONLY


def register_get_banderas_rojas_tool(mcp: MCPServer) -> None:
    @mcp.tool(
        title="Banderas rojas en contratación pública (contratostransparentes.ec, FCD)",
        description=(
            "FCD's red-flag scores for SERCOP procedures, 2015 to March 2024 (civil society): "
            "0-1 scores for competitiveness, traceability, transparency and timeliness plus ~20 "
            "indicators. Without `anio`, the yearly files; 2024 is filterable here."
        ),
        annotations=READ_ONLY,
    )
    @log_tool
    async def get_banderas_rojas(
        anio: int | None = None,
        entidad: str = "",
        proveedor: str = "",
        ocid: str = "",
        bandera: str = "",
        puntaje_max: float | None = None,
        limit: int = 20,
        offset: int = 0,
        format: Literal["text", "json"] = "text",
    ) -> Annotated[CallToolResult, ResultadoBusqueda]:
        """
        Red flags in public procurement from the Fundación Ciudadanía y
        Desarrollo's Observatorio de Contratación Pública
        (contratostransparentes.ec), computed on SERCOP's OCDS data with the
        Flagfetti rules engine. Each procedure gets four category scores,
        `comp` (competitiveness), `traz` (traceability), `trans`
        (transparency) and `temp` (timeliness), and ~20 indicators (single
        bidder, round-number winning bid, tax-haven companies, suspicious
        dates...). Scores run 0-1 and 1 is best: a low value is a flag that
        calls for checking, not proof of wrongdoing. Civil-society data,
        frozen since August 2024.

        Without `anio`: the yearly CSV files (2015-2024) with URL and size,
        the categories, the indicators and the data dictionary. With
        `anio=2024` (only 2024-01-02 to 2024-03-06, 1,563 procedures): the
        procedures, worst score first, filtered by `entidad`, `proveedor`,
        `ocid`, one `bandera` (indicator column) or `puntaje_max` (lowest
        category score at or below it), with counts by indicator. With
        another year (104-232 MB files): a sample of the first rows only;
        to filter or total a whole year, pass its URL to get_download_script.
        For the procedure's full OCDS record, use get_contrato_info with the
        `ocid`.

        Args:
            anio: Year of the file, 2015-2024. Empty lists the files.
            entidad: Buyer name or RUC id, e.g. "Hospital Eugenio Espejo".
            proveedor: Supplier name or RUC id.
            ocid: OCDS id, e.g. "ocds-5wno2w-CE-20240002563993-2711".
            bandera: Indicator column flagged (value below 1), e.g. "tender_single_bidder_only".
            puntaje_max: Keep procedures whose lowest category score is at or below this, e.g. 0.5.
            limit: Procedures per page (max 100).
            offset: Procedures to skip.
            format: text | json
        """
        with tool_errors("Error al consultar las banderas rojas", labels={ValueError: "Error"}):
            result = await banderas_rojas_client.get_banderas(
                anio, entidad, proveedor, ocid, bandera, puntaje_max, limit, offset
            )

        def to_text(data: dict) -> str:
            if "archivos" in data:
                lines = ["Banderas rojas (FCD): archivos anuales", ""]
                for a in data["archivos"]:
                    aqui = " (filtrable aquí)" if a["consultable_aqui"] else ""
                    lines.append(f"- {a['anio']}: {a['tamano_mb']} MB{aqui} {a['url']}")
                lines += ["", "Categorías (0 a 1, 1 es mejor):"]
                lines += [f"- {k}: {v}" for k, v in data["categorias"].items()]
                lines += ["", "Indicadores: " + ", ".join(data["indicadores"])]
                lines += ["", f"Diccionario: {data['diccionario_url']}"]
                lines.extend(f"Nota: {n}" for n in data["notas"])
                return "\n".join(lines)
            if data["muestra"]:
                head = f"Banderas rojas {data['anio']}: muestra de {data['total']} filas del inicio del archivo"
            else:
                head = (
                    f"Banderas rojas {data['anio']}: {data['total']} de "
                    f"{data['procedimientos_en_el_archivo']} procedimientos"
                )
            lines = [head, ""]
            if data.get("banderas_por_indicador"):
                lines.append(
                    "Banderas por indicador: "
                    + ", ".join(f"{k} {v}" for k, v in data["banderas_por_indicador"].items())
                )
                lines.append("")
            for p in data["procedimientos"]:
                pts = " ".join(f"{k}={v:.2f}" for k, v in p["puntajes"].items() if v is not None)
                monto = f"USD {p['monto']:,.2f}" if p["monto"] is not None else "s/m"
                lines.append(
                    f"- {p['ocid']} ({p['fecha']}) {p['entidad'] or 'entidad s/d'} -> "
                    f"{p['proveedor'] or 'proveedor s/d'}, {monto}. {pts}"
                )
                if p["banderas"]:
                    lines.append(f"  banderas: {', '.join(p['banderas'])}")
            lines += ["", f"Archivo: {data['url_archivo']}"]
            lines.extend(f"Nota: {n}" for n in data["notas"])
            return "\n".join(lines)

        return render_structured(result, format, text_builder=to_text)
