"""Scheduled power cuts behind one list/parse pair.

EEQ (Quito) and Centrosur (Azuay, Cañar, Morona Santiago) each had a
search tool (list the published schedule PDFs) and a parse tool (one PDF
into rows). Same two steps, and the rows share a core -- page, date text,
time blocks, sectors -- plus location fields (EEQ: substation; Centrosur:
province/canton/zone). `distribuidora` now picks the utility. Emelnorte,
ElecGalápagos and EEASA joined with their routine maintenance notices
(helpers/sources/cortes_programados_client.py): one notice is one `archivo`, and
its rows add `motivo`. EEASA also has its 2024 crisis PDFs
(helpers/sources/eeasa_cortes_client.py), by canton, parish and feeder.
"""

from typing import Annotated, Any, Literal

from mcp.server.mcpserver import MCPServer
from mcp.types import CallToolResult

from helpers.format_out import render_structured
from helpers.logging import log_tool
from helpers.result_types import ResultadoBusqueda, ResultadoTabla
from helpers.sources import (
    centrosur_cortes_client,
    cortes_programados_client,
    eeasa_cortes_client,
    eeq_cortes_client,
)
from helpers.tool_errors import tool_errors
from helpers.tool_meta import READ_ONLY

Distribuidora = Literal["eeq", "centrosur", "emelnorte", "elecgalapagos", "eeasa"]

_NOMBRES = {
    "eeq": "EEQ (Quito)",
    "centrosur": "Centrosur (Azuay, Cañar, Morona Santiago)",
    "emelnorte": "Emelnorte (Imbabura, Carchi, norte de Pichincha)",
    "elecgalapagos": "ElecGalápagos",
    "eeasa": "EEASA (Tungurahua, Pastaza, Napo, Morona Santiago)",
}
_PROGRAMADOS = ("emelnorte", "elecgalapagos", "eeasa")
_TEXT_ROWS = 40
_TEXT_SECTORES = 220


async def _search(distribuidora: str, query: str) -> dict[str, Any]:
    if distribuidora == "eeasa":
        return {**await eeasa_cortes_client.search(query), "distribuidora": distribuidora}
    if distribuidora in _PROGRAMADOS:
        result = await cortes_programados_client.search(distribuidora, query=query)
        return {**result, "distribuidora": distribuidora}
    if distribuidora == "eeq":
        result = await eeq_cortes_client.search_eeq_cortes(query=query)
        archivo_key = "slug"
    else:
        result = await centrosur_cortes_client.search_centrosur_cortes(query=query)
        archivo_key = "url"
    # `archivo` is what get_cortes_horarios takes, whichever key the
    # utility's client identifies files by.
    archivos = [{"archivo": a[archivo_key], **a} for a in result.get("archivos") or []]
    return {**result, "distribuidora": distribuidora, "archivos": archivos}


async def _get_horarios(distribuidora: str, archivo: str, query: str) -> dict[str, Any]:
    if distribuidora == "eeasa":
        result = await eeasa_cortes_client.get_horarios(archivo, query=query)
    elif distribuidora in _PROGRAMADOS:
        result = await cortes_programados_client.get_horarios(distribuidora, archivo, query=query)
    elif distribuidora == "eeq":
        result = await eeq_cortes_client.get_eeq_cortes_horarios(slug=archivo, query=query)
    else:
        result = await centrosur_cortes_client.get_centrosur_cortes_horarios(
            url=archivo, query=query
        )
    return {**result, "distribuidora": distribuidora}


def register_cortes_tools(mcp: MCPServer) -> None:
    @mcp.tool(
        title="Buscar cronogramas de cortes de luz",
        description=(
            "Scheduled power cuts of one utility: 2023-2024 crisis schedule PDFs "
            "from eeq (Quito), centrosur and eeasa (2024), or current maintenance "
            "notices from emelnorte, elecgalapagos and eeasa. Next: "
            "get_cortes_horarios with an archivo."
        ),
        annotations=READ_ONLY,
    )
    @log_tool
    async def search_cortes(
        distribuidora: Distribuidora,
        query: str = "",
        format: Literal["text", "json"] = "text",
    ) -> Annotated[CallToolResult, ResultadoBusqueda]:
        """
        List one electricity distributor's scheduled power cuts.

        Regional, not national: each archive covers one concession area.
        Every file or notice carries `archivo`, the id get_cortes_horarios
        takes.

        - eeq: Empresa Eléctrica Quito, 2023 and 2024 blackout crises.
          Mid-October to December 2024 is enumerated live from EEQ's site
          search; earlier files (Oct-Dec 2023, April/June 2024, 23 Sep to
          3 Nov 2024) come from a fixed list recovered via search-engine
          indexing, so that period has gaps (`origen` says which). Some weeks
          have two files: the later `elaborado` is the revision.
        - centrosur: Empresa Eléctrica Regional Centro Sur, 2023 onward,
          including the 2024 estiaje blackouts, enumerated from WordPress's
          media library API, plus a fixed list of 18 PDFs from its
          `CortesEstiaje/` folder (Oct-Dec 2023, 16-23 April 2024 except 21). Nothing
          from October to December 2024.
        - emelnorte: Emelnorte (Imbabura, Carchi, north of Pichincha), its
          100 latest "Trabajos Programados" notices (one post per job,
          April 2024 onward). `archivo` is the post id.
        - elecgalapagos: ElecGalápagos, its 100 latest maintenance notices
          for San Cristóbal, Santa Cruz and Isabela (almost daily).
          `archivo` is the post id.
        - eeasa: EEASA (Tungurahua, Pastaza, Napo, Morona Santiago), the
          notices for the coming days on its "Trabajos Programados" page, as
          one archivo (`vigentes`; past notices are not kept), and a fixed
          list of 21 crisis PDFs (April and 22 Sep to 24 Nov 2024, with gaps).

        The crisis archives are frozen and incomplete: `nota` says which
        periods are missing. CNEL has no recoverable archive.

        Args:
            distribuidora: eeq, centrosur, emelnorte, elecgalapagos or eeasa.
            query: Free text matched (accent-insensitive) against the file's
                period, date, title or URL, e.g. "noviembre", "2024-10"
                (emelnorte/elecgalapagos: title and body, e.g. "Otavalo";
                eeasa: current notices by date and sectors, 2024 PDFs only
                by date and area -- Tungurahua, Pastaza y Morona Santiago or
                Napo; for a canton or parish use the query of
                get_cortes_horarios). Empty returns all files.
            format: text | json
        """
        with tool_errors(f"Error al consultar el archivo de cortes de {distribuidora}"):
            result = await _search(distribuidora, query)

        def to_text(data: dict) -> str:
            archivos = data["archivos"]
            parts = [
                (
                    f"{_NOMBRES[data['distribuidora']]} — cortes de luz programados — "
                    f"{data['total']} resultado(s) de {data['total_en_archivo']} archivos"
                ),
                "",
            ]
            if not archivos:
                parts.append("Sin resultados.")
            for i, a in enumerate(archivos[:100], 1):
                cuando = a.get("periodo") or a.get("titulo")
                fecha = a.get("fecha") or (
                    f"{a['anio']}-{a['mes']}" if a.get("anio") else "fecha desconocida"
                )
                elaborado = f" (elaborado {a['elaborado']})" if a.get("elaborado") else ""
                parts.append(f"{i}. {cuando} [{fecha}]{elaborado} archivo={a['archivo']}")
                if a["archivo"] != a.get("url"):
                    parts.append(f"   {a['url']}")
            if len(archivos) > 100:
                parts.append(
                    f"... y {len(archivos) - 100} más (usa query para acotar, o format=json)"
                )
            if data.get("nota"):
                parts += ["", f"Nota: {data['nota']}"]
            parts += ["", f"Fuente: {data.get('url_fuente')}"]
            return "\n".join(parts)

        return render_structured(result, format, text_builder=to_text)

    @mcp.tool(
        title="Horarios de cortes de luz por sector",
        description=(
            "Parse one power-cut schedule or notice (archivo from search_cortes) "
            "into rows: date, time blocks without power, location and sectors, "
            "plus the motive for maintenance notices. query filters by place."
        ),
        annotations=READ_ONLY,
    )
    @log_tool
    async def get_cortes_horarios(
        distribuidora: Distribuidora,
        archivo: str,
        query: str = "",
        format: Literal["text", "json"] = "text",
    ) -> Annotated[CallToolResult, ResultadoTabla]:
        """
        Parse one scheduled power-cut PDF into rows.

        Every row has `pagina`, `fecha_texto` (as published), `horario` (time
        blocks without power, e.g. ["07:30-10:30"]) and `sectores`, plus
        the utility's location fields.

        - eeq: rows by substation (`subestacion`), with `sector_industrial`
          marking industrial-customer pages. Parsed from the slide layout
          and validated on all 38 archived PDFs; the result
          counts rows without a recognized substation or time block.
        - centrosur: rows by `provincia`, `canton` (two when the PDF's cell
          names two), `zona`, read from the table's borders. A canton cell
          that is not a known canton gives null and a `nota` quoting it
          (query matches it too). `aviso` is set when the file as a whole is
          unreliable: any row may be misplaced, also those without a `nota`.
          `formato` "ilegible" means no rows are returned because they would
          come out mixed; `nota` says why. The Sep 2024
          file is a scan with no text
          (returned with a note, no rows); one file is an EEQ schedule and
          is parsed as such (`nota` says so).
        - eeasa crisis PDFs: rows by `canton`, `parroquia` and `alimentador`
          (feeder; null in April's oldest files), as printed: one cell can
          name several cantons. Days with the same blocks share a row, listed
          in `fecha_texto`; days left blank in the PDF are not listed.
          `sector_industrial` marks the industrial section.
        - emelnorte, elecgalapagos, eeasa `vigentes`: one row per job with `motivo`
          (elecgalapagos adds `zona`, the island, `instituciones` and, for
          overnight jobs, `fecha_fin`). Emelnorte's large jobs publish the
          schedule only as images: no rows, `imagenes` holds the links and
          `nota` says so (`formato` "imagen"; "ilegible" when no schedule was
          recognized). `horario` is empty when the notice's time has a
          typo ("11h0"); elecgalapagos quotes it in the row's `nota`.

        Args:
            distribuidora: eeq, centrosur, emelnorte, elecgalapagos or eeasa.
            archivo: The file's `archivo` from search_cortes (EEQ: slug or
                URL; Centrosur: PDF URL; emelnorte/elecgalapagos: post id;
                eeasa: vigentes or a PDF's archivo).
            query: Free text matched (accent-insensitive) against location
                and sectors, e.g. "La Floresta", "Gualaceo". Empty returns
                every row.
            format: text | json
        """
        with tool_errors(
            f"Error al procesar el horario de cortes de {distribuidora}", raw=(ValueError,)
        ):
            result = await _get_horarios(distribuidora, archivo, query)

        def to_text(data: dict) -> str:
            filas = data["filas"]
            parts = [f"AVISO: {data['aviso']}", ""] if data.get("aviso") else []
            parts += [
                (
                    f"{_NOMBRES[data['distribuidora']]} — horario de cortes — {data['total']} "
                    f"fila(s) de {data['total_en_archivo']} ({data['paginas']} páginas)"
                ),
                "",
            ]
            if data.get("nota"):
                parts += [f"Nota: {data['nota']}", ""]
            avisos = []
            # Only EEQ's schedules are by substation.
            if data.get("filas_sin_horario") and "filas_sin_subestacion" not in data:
                avisos.append(f"{data['filas_sin_horario']} fila(s) sin horario en el archivo")
            elif data.get("filas_sin_subestacion") or data.get("filas_sin_horario"):
                avisos.append(
                    f"{data.get('filas_sin_subestacion', 0)} fila(s) sin subestación y "
                    f"{data.get('filas_sin_horario', 0)} sin horario reconocidos"
                )
            if avisos:
                parts += ["Aviso: " + "; ".join(avisos) + ".", ""]
            # A file that could not be read is not a search without matches.
            if not filas and data.get("formato") not in ("ilegible", "imagen"):
                parts.append("Sin resultados.")
            for f in filas[:_TEXT_ROWS]:
                horario = " / ".join(f["horario"]) or "horario no reconocido"
                industrial = " [sector industrial]" if f.get("sector_industrial") else ""
                lugar = f.get("subestacion") or " / ".join(
                    x
                    for x in (
                        f.get("provincia"),
                        f.get("canton"),
                        f.get("parroquia"),
                        f.get("alimentador"),
                        f.get("zona"),
                    )
                    if x
                )
                sectores = f["sectores"]
                if len(sectores) > _TEXT_SECTORES:
                    sectores = sectores[:_TEXT_SECTORES] + "…"
                # Maintenance notices carry the place inside `sectores`.
                if not lugar and data["distribuidora"] not in _PROGRAMADOS:
                    lugar = "ubicación no reconocida"
                encabezado = f"p{f['pagina']} · {f['fecha_texto']} · {horario}{industrial}"
                parts.append(f"{encabezado} · {lugar}" if lugar else encabezado)
                parts.append(f"   {sectores}")
                if f.get("motivo"):
                    parts.append(f"   Motivo: {f['motivo']}")
                if f.get("nota"):
                    parts.append(f"   Nota: {f['nota']}")
            for imagen in data.get("imagenes") or []:
                parts.append(f"Imagen: {imagen}")
            if len(filas) > _TEXT_ROWS:
                parts.append(
                    f"... y {len(filas) - _TEXT_ROWS} filas más (usa query para acotar, o format=json)"
                )
            parts += ["", f"Fuente: {data['url']}"]
            return "\n".join(parts)

        return render_structured(result, format, text_builder=to_text)
