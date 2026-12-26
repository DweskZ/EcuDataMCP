import re
from functools import partial
from typing import Annotated, Literal

import httpx
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import CallToolResult

from helpers.csv_reader import sniff_content_type
from helpers.format_out import render_structured
from helpers.geo_proxy import proxy_for
from helpers.logging import log_tool
from helpers.preview_dispatch import preview_by_kind
from helpers.result_types import ResultadoFicha
from helpers.sources import ckan_client
from helpers.text_utils import strip_accents
from helpers.tool_errors import tool_errors
from helpers.tool_meta import READ_ONLY
from helpers.user_agent import USER_AGENT
from tools.list_dataset_resources import detect_periodic_series, period_sort_key
from tools.preview_resource_data import (
    classify_from_content_type,
    classify_resource_format,
)

_ANALYZE_MAX_ROWS = 500

# A header names a period when one of its words is one of these (or several run
# together: "AnioMes", "fechacorte"). Whole words, because "ano" also ends
# "urbano" and "Tamaño", and such a column in the key hides the overlap.
_PERIOD_WORD_RE = re.compile(
    r"(?:fechas?|dates?|periodos?|anos?|anios?|years?|mes(?:es)?|months?|semanas?|weeks?"
    r"|bimestres?|trimestres?|cuatrimestres?|semestres?|quarters?|corte)+\d*"
)
_CAMEL_RE = re.compile(r"(?<=[a-z])(?=[A-Z])")
_YEAR_RE = re.compile(r"(?<!\d)(?:19|20)\d\d(?!\d)")
_ONLY_YEAR_RE = re.compile(r"(?:19|20)\d\d(?:\.0)?")
# Also the year of "202506" and "20250630" in a file name.
_NAME_YEAR_RE = re.compile(
    r"(?<!\d)((?:19|20)\d\d)(?:(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01])?)?(?!\d)"
)

# Coverage thresholds for classifying the newer file's period set against the
# older file's: how much of the older file's periods reappear in the newer
# one. High overlap -> the newer file already carries the older one's data
# (cumulative). Near-zero overlap -> the files cover distinct periods
# (incremental, must be combined). Anything in between is genuinely
# ambiguous and left for a human/model to inspect.
_CUMULATIVE_COVERAGE = 0.8
_INCREMENTAL_COVERAGE = 0.2


_strip_accents = partial(strip_accents, lower=False)


def _find_period_columns(headers: list[str]) -> list[int]:
    idxs = []
    for i, header in enumerate(headers):
        words = re.split(r"[^a-z0-9]+", _CAMEL_RE.sub(" ", _strip_accents(header)).lower())
        if any(w != "corte" and _PERIOD_WORD_RE.fullmatch(w) for w in words):
            idxs.append(i)
    return idxs


_MAX_BANNER_ROWS = 5


def _locate_header_row(
    headers: list[str], rows: list[list[str]]
) -> tuple[list[str], list[list[str]]]:
    """Find the real header row when row 0 doesn't have a period column.

    Confirmed live against IESS's Seguro de Desempleo resources: several
    lead with 1-3 title/banner rows ("Monto pagado y numero de beneficiarios
    2026", blank rows) before the actual column headers. preview_csv/_xlsx
    always treat row 0 as the header, so a period column further down would
    otherwise be invisible to _period_keys. Scans the next few rows for one
    that both looks like a header (2+ non-empty cells) and contains a period
    keyword; if found, that row becomes the header and everything after it
    the data. Falls back to (headers, rows) unchanged if row 0 already
    matches or nothing better turns up within the scan window.
    """
    if _find_period_columns(headers):
        return headers, rows
    for i, candidate in enumerate(rows[:_MAX_BANNER_ROWS]):
        non_empty = sum(1 for c in candidate if c.strip())
        if non_empty >= 2 and _find_period_columns(candidate):
            return candidate, rows[i + 1 :]
    return headers, rows


def _normalize_header_set(headers: list[str]) -> set[str]:
    return {_strip_accents(h).strip().lower() for h in headers if h and h.strip()}


def _schema_mismatch(headers_old: list[str], headers_new: list[str]) -> bool:
    """Whether the two files look like genuinely different report formats.

    Confirmed live against IESS's Seguro de Desempleo dataset: resources
    matching the exact same name template across consecutive months can
    silently switch schema (a monthly cumulative-totals table one month --
    "Mes, Monto pagado, ..." with month names -- a per-province/gender
    detail table the next -- "Mes, Tipo Pago, Provincia, Genero, ..." with
    numeric month codes). Both had a period-like "Mes" column, so period
    overlap alone came back a confident-looking 0% ("incremental") for a
    comparison that was never valid to begin with. Less than half the
    non-empty header names in common is a strong enough signal that this
    isn't the same report shape, regardless of what the period overlap says.
    """
    old_set = _normalize_header_set(headers_old)
    new_set = _normalize_header_set(headers_new)
    if not old_set or not new_set:
        return False
    overlap = old_set & new_set
    return (len(overlap) / min(len(old_set), len(new_set))) < 0.5


def _period_keys(headers: list[str], rows: list[list[str]]) -> tuple[set[str], list[str]] | None:
    """Distinct period values found across the period-like column(s).

    Returns (keys, column_names), or None if no period-like column exists.
    A row with values in more than one matched column (e.g. separate "mes"
    and "ano" columns) gets a composite key so year/month pairs aren't
    confused with each other.
    """
    idxs = _find_period_columns(headers)
    if not idxs:
        return None
    keys: set[str] = set()
    for row in rows:
        parts = [row[i].strip() for i in idxs if i < len(row) and row[i]]
        if parts:
            keys.add("|".join(parts))
    if not keys:
        return None
    return keys, [headers[i] for i in idxs]


def _different_years_in_names(
    name_old: str, name_new: str, keys_old: set[str], keys_new: set[str]
) -> tuple[str, str] | None:
    """(old year, new year) when only the file names tell the years apart.

    "Ventas 2024" and "Ventas 2025" with a lone "Mes" column share all twelve
    values without sharing a single period, so the overlap means nothing.
    """
    if any(_YEAR_RE.search(k) for k in keys_old) and any(_YEAR_RE.search(k) for k in keys_new):
        return None
    years_old = _NAME_YEAR_RE.findall(name_old)
    years_new = _NAME_YEAR_RE.findall(name_new)
    if not years_old or not years_new or max(years_old) == max(years_new):
        return None
    return max(years_old), max(years_new)


def _within_year(name: str) -> tuple[int, tuple[int, ...]]:
    """What a file name says about its period besides the year: month, week, day."""
    _, month, digits = period_sort_key(name)
    return month, tuple(d for d in digits if not 1900 <= d <= 2099)


def _periods_too_coarse(
    name_old: str, name_new: str, keys_old: set[str], keys_new: set[str]
) -> bool:
    """Whether shared period values cannot tell the two files apart.

    "Bono enero 2025" and "Bono febrero 2025" with a lone "Año" column both hold
    just "2025": a full overlap that says nothing about the months. The same goes
    for two files that hold one identical period each.
    """
    if len(keys_old) == 1 and keys_old == keys_new:
        return True
    only_years = all(
        _ONLY_YEAR_RE.fullmatch(part) for key in keys_old | keys_new for part in key.split("|")
    )
    return only_years and _within_year(name_old) != _within_year(name_new)


async def _fetch_table(res: dict) -> dict:
    """Download and parse a resource the same way preview_resource_data does.

    No shared session is passed down: download_bytes/sniff_content_type
    build their own per URL, which is what applies the project User-Agent
    and the geo proxy (proxy_for) to the file host.

    Raises ValueError with a message safe to surface to the caller when the
    resource can't be read as a table (unsupported/unknown format, download
    failure, etc).
    """
    url = res.get("url")
    if not url:
        raise ValueError("este recurso no tiene URL de descarga")

    fmt = (res.get("format") or "").upper()
    kind = classify_resource_format(fmt, url)
    if kind == "UNKNOWN":
        content_type = await sniff_content_type(url)
        kind = classify_from_content_type(content_type)

    if kind == "RAR":
        raise ValueError("es un .rar, no previsualizable como tabla todavía")
    if kind == "UNKNOWN":
        raise ValueError(f"formato no soportado ('{fmt or 'desconocido'}')")

    return await preview_by_kind(kind, url, _ANALYZE_MAX_ROWS)


def _pick_pair(resources: list[dict]) -> tuple[dict, dict] | None:
    """Pick the two most recent resources from the largest periodic-name group."""
    names = detect_periodic_series(resources)
    if len(names) < 2:
        return None
    group = [r for r in resources if r.get("name") in names]

    def sort_key(r: dict) -> tuple:
        # period_sort_key (year/month parsed from the name) comes first --
        # confirmed live that CKAN's last_modified/created can't be trusted
        # to track the period a resource covers. Only falls back to the
        # timestamp to break ties within the same extracted period.
        return (
            period_sort_key(r.get("name") or ""),
            r.get("last_modified") or r.get("created") or "",
        )

    group.sort(key=sort_key, reverse=True)
    return group[0], group[1]


def register_detect_series_pattern_tool(mcp: MCPServer) -> None:
    @mcp.tool(
        title="Detectar patrón de series periódicas en un dataset",
        description=(
            "Tell whether a dataset's periodic files are cumulative (newest file "
            "suffices) or incremental (combine all) by comparing period values in "
            "the two newest files. Heuristic over up to 500 rows each."
        ),
        annotations=READ_ONLY,
    )
    @log_tool
    async def detect_series_pattern(
        dataset_id: str,
        resource_id_new: str | None = None,
        resource_id_old: str | None = None,
        source: ckan_client.CkanSource = "nacional",
        format: Literal["text", "json"] = "text",
    ) -> Annotated[CallToolResult, ResultadoFicha]:
        """
        Tell whether a dataset's periodic files (one per week/month/etc) replace
        each other (cumulative -- only the newest file matters) or complement
        each other (incremental -- every file must be combined) before you
        aggregate or sum values across them.

        Downloads the two most recent files from the dataset's periodic-name
        group (see list_dataset_resources's possible_periodic_series), finds a
        date/period-like column in each (matched by header name: fecha, mes,
        ano, periodo, semana, ...), and compares which period values appear in
        both. High overlap means the newer file already contains the older
        file's periods (cumulative); near-zero overlap means each file covers
        its own distinct period (incremental). When the period column has no
        year (only "Mes" or "Semana") and the two file names carry different
        years, the overlap proves nothing and the answer is indeterminado. The
        same happens when the files are monthly or weekly by name but the period
        column has only the year, or when both hold one identical period. This is
        a heuristic over a sample of up to 500 rows per file -- confirm with preview_resource_data
        if the result is close to the threshold or comes back indeterminado.

        Args:
            dataset_id: The dataset ID or slug
            resource_id_new: Optional -- newer resource ID to compare (auto-detected
                from the dataset's periodic-name group if omitted)
            resource_id_old: Optional -- older resource ID to compare (auto-detected
                if omitted). Both resource_id_new/resource_id_old must be given
                together, or neither.
            source: "nacional" (default), "cuenca" (Cuenca municipal portal),
                    "latacunga" (Latacunga municipal portal), or "iadb" (IADB's
                    open-data portal, data.iadb.org — NOT Ecuador-only, a
                    regional/global catalog)
            format: text | json
        """
        if bool(resource_id_new) != bool(resource_id_old):
            raise ToolError(
                "Error: pasa resource_id_new y resource_id_old juntos, o "
                "ninguno de los dos (para autodetectar el par)."
            )

        # The shared session only serves CKAN metadata calls; resource files
        # live on other hosts, so sniffing and previews build their own
        # per-URL clients (User-Agent + geo proxy for that host).
        session = httpx.AsyncClient(
            headers={"User-Agent": USER_AGENT},
            proxy=proxy_for(ckan_client.site_url(source)),
        )
        try:
            if resource_id_new and resource_id_old:
                with tool_errors("Error al obtener los recursos"):
                    res_new = await ckan_client.get_resource(
                        resource_id_new, source=source, session=session
                    )
                    res_old = await ckan_client.get_resource(
                        resource_id_old, source=source, session=session
                    )
            else:
                with tool_errors("Error al obtener el dataset"):
                    dataset = await ckan_client.get_dataset(
                        dataset_id, source=source, session=session
                    )
                pair = _pick_pair(dataset.get("resources", []))
                if pair is None:
                    # Legitimate result: the dataset genuinely has no
                    # detectable periodic-name group, not an execution
                    # failure.
                    return render_structured(
                        {"error": "sin_serie_detectada", "dataset_id": dataset_id},
                        format,
                        text_builder=lambda d: (
                            "No se detectó un grupo de 3+ recursos con nombres de serie "
                            "periódica en este dataset. Usa list_dataset_resources para "
                            "revisar los recursos, o pasa resource_id_new/resource_id_old "
                            "explícitamente."
                        ),
                    )
                res_new, res_old = pair

            try:
                table_new = await _fetch_table(res_new)
            except (ValueError, httpx.HTTPError) as e:
                raise ToolError(f"Error: recurso más reciente recurso_nuevo_no_legible: {e}") from e
            try:
                table_old = await _fetch_table(res_old)
            except (ValueError, httpx.HTTPError) as e:
                raise ToolError(f"Error: recurso más antiguo recurso_viejo_no_legible: {e}") from e
        finally:
            await session.aclose()

        headers_new, rows_new = _locate_header_row(table_new["headers"], table_new["rows"])
        headers_old, rows_old = _locate_header_row(table_old["headers"], table_old["rows"])
        periods_new = _period_keys(headers_new, rows_new)
        periods_old = _period_keys(headers_old, rows_old)

        payload = {
            "dataset_id": dataset_id,
            "resource_new": {"id": res_new.get("id"), "name": res_new.get("name")},
            "resource_old": {"id": res_old.get("id"), "name": res_old.get("name")},
            "truncated_new": table_new.get("truncated", False),
            "truncated_old": table_old.get("truncated", False),
        }

        payload["schema_mismatch"] = _schema_mismatch(headers_old, headers_new)

        if periods_new is None or periods_old is None:
            payload["classification"] = "indeterminado"
            payload["reason"] = "sin_columna_periodo_detectada"
        elif payload["schema_mismatch"]:
            payload["classification"] = "indeterminado"
            payload["reason"] = "esquema_distinto_entre_archivos"
            payload["headers_old"] = headers_old
            payload["headers_new"] = headers_new
        else:
            keys_new, cols_new = periods_new
            keys_old, cols_old = periods_old
            overlap = keys_old & keys_new
            coverage = len(overlap) / len(keys_old) if keys_old else 0.0

            distintos = _different_years_in_names(
                res_old.get("name") or "", res_new.get("name") or "", keys_old, keys_new
            )

            if distintos:
                classification = "indeterminado"
                payload["reason"] = "periodo_sin_anio"
                payload["anio_en_nombre_old"], payload["anio_en_nombre_new"] = distintos
            elif coverage >= _CUMULATIVE_COVERAGE and len(keys_new) >= len(keys_old):
                if _periods_too_coarse(
                    res_old.get("name") or "", res_new.get("name") or "", keys_old, keys_new
                ):
                    classification = "indeterminado"
                    payload["reason"] = "periodo_no_distingue_archivos"
                else:
                    classification = "acumulado"
            elif coverage <= _INCREMENTAL_COVERAGE:
                classification = "incremental"
            else:
                classification = "indeterminado"

            payload["classification"] = classification
            payload["period_columns_new"] = cols_new
            payload["period_columns_old"] = cols_old
            payload["periods_new_count"] = len(keys_new)
            payload["periods_old_count"] = len(keys_old)
            payload["overlap_count"] = len(overlap)
            payload["coverage"] = round(coverage, 2)

        def to_text(data: dict) -> str:
            parts = [
                f"Comparando serie periódica del dataset {data['dataset_id']}:",
                f"  Más reciente: {data['resource_new']['name']} ({data['resource_new']['id']})",
                f"  Más antiguo:  {data['resource_old']['name']} ({data['resource_old']['id']})",
                "",
            ]
            classification = data["classification"]
            if (
                classification == "indeterminado"
                and data.get("reason") == "sin_columna_periodo_detectada"
            ):
                parts.append(
                    "Clasificación: INDETERMINADO -- no se encontró una columna de "
                    "fecha/período reconocible en alguno de los dos archivos. Revisa "
                    "manualmente con preview_resource_data."
                )
            elif (
                classification == "indeterminado"
                and data.get("reason") == "esquema_distinto_entre_archivos"
            ):
                parts.append(
                    "Clasificación: INDETERMINADO -- estos dos archivos no parecen tener "
                    "el mismo formato interno (columnas muy distintas), aunque ambos "
                    "tengan un nombre casi idéntico. Compararlos por período no es válido; "
                    "puede que el dataset haya cambiado de formato entre estas fechas. "
                    f"Columnas archivo antiguo: {', '.join(data['headers_old']) or '(vacío)'}. "
                    f"Columnas archivo nuevo: {', '.join(data['headers_new']) or '(vacío)'}. "
                    "Revisa manualmente con preview_resource_data."
                )
            else:
                parts.append(f"Columna(s) de período: {', '.join(data['period_columns_new'])}")
                parts.append(f"Períodos en el archivo más antiguo: {data['periods_old_count']}")
                parts.append(f"Períodos en el archivo más reciente: {data['periods_new_count']}")
                parts.append(
                    f"Solapamiento: {data['overlap_count']} "
                    f"({data['coverage'] * 100:.0f}% de los períodos del archivo antiguo "
                    "también están en el nuevo)"
                )
                parts.append("")
                if data.get("reason") == "periodo_sin_anio":
                    parts.append(
                        "Clasificación: INDETERMINADO -- la columna de período no trae el año y "
                        f"los archivos son de años distintos ({data['anio_en_nombre_old']} y "
                        f"{data['anio_en_nombre_new']}): que coincidan los meses o semanas no "
                        "significa que sean los mismos períodos. No descartes el archivo antiguo "
                        "ni sumes sin revisar ambos con preview_resource_data."
                    )
                elif data.get("reason") == "periodo_no_distingue_archivos":
                    parts.append(
                        "Clasificación: INDETERMINADO -- la columna de período trae los mismos "
                        "valores en los dos archivos y es menos detallada que la serie (por "
                        "ejemplo, solo el año en archivos mensuales): no permite saber si el más "
                        "reciente incluye al anterior o si cada uno cubre un mes o semana "
                        "distinta. No descartes el archivo antiguo ni sumes sin revisar ambos "
                        "con preview_resource_data."
                    )
                elif classification == "acumulado":
                    parts.append(
                        "Clasificación: ACUMULADO -- el archivo más reciente ya incluye "
                        "los períodos del anterior. Probablemente basta con leer el más "
                        "reciente, no hace falta sumar entre archivos."
                    )
                elif classification == "incremental":
                    parts.append(
                        "Clasificación: INCREMENTAL -- los períodos casi no se solapan. "
                        "Cada archivo probablemente cubre un período distinto; hay que "
                        "combinarlos todos para tener la serie completa."
                    )
                else:
                    parts.append(
                        "Clasificación: INDETERMINADO -- el solapamiento no es lo "
                        "bastante alto ni bajo para decidir con confianza. Revisa "
                        "manualmente con preview_resource_data."
                    )
            if data.get("truncated_new") or data.get("truncated_old"):
                parts.append(
                    "\n⚠ Al menos uno de los dos archivos se truncó en la descarga, "
                    f"supera las {_ANALYZE_MAX_ROWS} filas analizadas o trae textos recortados -- la clasificación "
                    "puede estar incompleta."
                )
            return "\n".join(parts)

        return render_structured(payload, format, text_builder=to_text)
