from typing import Annotated, Literal

from mcp.server.mcpserver import MCPServer
from mcp.types import CallToolResult

from helpers.format_out import render_structured
from helpers.logging import log_tool
from helpers.result_types import ResultadoFicha
from helpers.sources import anda_client
from helpers.tool_errors import tool_errors
from helpers.tool_meta import READ_ONLY

_MAX_TEXT_CHARS = 800


def _trim(text: str, n: int = _MAX_TEXT_CHARS) -> str | None:
    clean = " ".join((text or "").split())
    if not clean:
        return None
    return clean[:n] + "..." if len(clean) > n else clean


def register_get_anda_survey_info_tool(mcp: MCPServer) -> None:
    @mcp.tool(
        title="Ver metadata de una encuesta ANDA",
        description=(
            "Full metadata for one ANDA survey (string idno from search_anda): "
            "scope, variables, microdata availability and access terms."
        ),
        annotations=READ_ONLY,
    )
    @log_tool
    async def get_anda_survey_info(
        idno: str, format: Literal["text", "json"] = "text"
    ) -> Annotated[CallToolResult, ResultadoFicha]:
        """
        Get full metadata for one ANDA (INEC) survey/census by its idno or numeric id.

        Get it from search_anda results: the string idno (e.g.
        "IDD-ECU-INEC-CGTPE-DECON-ENESEM-2023-v1.3") or the numeric id. Prefer the
        numeric id when idnos repeat across years or contain spaces.

        Returns scope/abstract, variable count, whether microdata is actually
        obtainable and how (tipo_acceso, checked on the real download page, with
        any external links; see download_anda_microdata), confidentiality terms,
        and a contact email for requesting restricted data when it isn't. ANDA
        shows that page only after its one-click usage-terms form, so the check
        submits the form; no data is downloaded.

        Args:
            idno: Survey idno or numeric id from search_anda ("idno" or "id" field)
            format: text | json
        """
        with tool_errors("Error al obtener la encuesta"):
            dataset = await anda_client.get_survey(idno)

        access = None
        if dataset.get("id") and anda_client.has_microdata(dataset):
            try:
                access = await anda_client.get_microdata_access(str(dataset["id"]))
            except Exception:
                access = None
        acceso = anda_client.access_summary(dataset, access)

        metadata = dataset.get("metadata") or {}
        study_desc = metadata.get("study_desc") or {}
        study_info = study_desc.get("study_info") or {}
        dataset_use = (study_desc.get("data_access") or {}).get("dataset_use") or {}

        conf_dec = dataset_use.get("conf_dec") or []
        contacts = dataset_use.get("contact") or []

        payload = {
            "id": dataset.get("id"),
            "idno": dataset.get("idno"),
            "titulo": dataset.get("title"),
            "anio_inicio": dataset.get("year_start"),
            "anio_fin": dataset.get("year_end"),
            "entidad": dataset.get("authoring_entity"),
            **acceso,
            "enlaces_externos": access["enlaces_externos"] if access else [],
            "variables": dataset.get("varcount"),
            "vistas": dataset.get("total_views"),
            "descargas": dataset.get("total_downloads"),
            "resumen": _trim(study_info.get("abstract", "")),
            "confidencialidad": _trim(conf_dec[0].get("txt", "")) if conf_dec else None,
            "contacto_email": contacts[0].get("email") if contacts else None,
            "url": (
                f"https://anda.inec.gob.ec/anda5/index.php/catalog/{dataset['id']}"
                if dataset.get("id")
                else None
            ),
        }

        def to_text(data: dict) -> str:
            parts = [
                f"Encuesta: {data.get('titulo', 'Sin título')}",
                f"idno: {data['idno']}",
                f"ID: {data.get('id')}",
            ]
            anio_inicio, anio_fin = data.get("anio_inicio"), data.get("anio_fin")
            if anio_inicio:
                rango = (
                    f"{anio_inicio} - {anio_fin}"
                    if anio_fin and anio_fin != anio_inicio
                    else str(anio_inicio)
                )
                parts.append(f"Año: {rango}")
            if data.get("entidad"):
                parts.append(f"Entidad: {data['entidad']}")

            microdatos = "sí" if data["microdatos_disponibles"] else "no (solo agregados)"
            parts.append(
                f"Microdatos disponibles: {microdatos} (tipo_acceso: {data['tipo_acceso']})"
            )
            for link in data.get("enlaces_externos") or []:
                parts.append(f"Enlace externo: {link['nombre']} — {link['url']}")
            if data.get("variables"):
                parts.append(f"Variables documentadas: {data['variables']}")
            if data.get("vistas") or data.get("descargas"):
                parts.append(
                    f"Vistas: {data.get('vistas', 0)} · Descargas: {data.get('descargas', 0)}"
                )

            if data.get("resumen"):
                parts.append("")
                parts.append(f"Resumen: {data['resumen']}")
            if data.get("confidencialidad"):
                parts.append("")
                parts.append(f"Confidencialidad: {data['confidencialidad']}")
            if data.get("contacto_email"):
                parts.append("")
                parts.append(f"Contacto para solicitar datos: {data['contacto_email']}")
            if data.get("url"):
                parts.append("")
                parts.append(f"URL: {data['url']}")
            return "\n".join(parts)

        return render_structured(payload, format, text_builder=to_text)
