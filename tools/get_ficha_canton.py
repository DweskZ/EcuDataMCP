import asyncio
import json
from collections.abc import Awaitable, Callable
from functools import partial
from typing import Annotated, Any, Literal

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import CallToolResult
from pydantic import Field

from helpers.format_out import render_structured
from helpers.geo_data import find_parroquias, list_parroquias
from helpers.logging import log_tool
from helpers.result_types import ResultadoFicha
from helpers.sources import ficha_canton, luces_nocturnas, luces_parroquias
from helpers.text_utils import strip_accents
from helpers.tool_errors import tool_errors
from helpers.tool_meta import READ_ONLY
from tools.get_clima_nasa_power import _resolve_canton

# Under the ~60 s that MCP clients allow a call: one slow source must not hold
# back the ones that already answered.
_SECTION_TIMEOUT_SECONDS = 45.0

_Section = Callable[[dict[str, Any]], Awaitable[dict[str, Any]]]
# Section -> (title, function that reads its source).
_SECTIONS: dict[str, tuple[str, _Section]] = {
    "poblacion": ("Población", ficha_canton.poblacion),
    "empleo_formal": ("Empleo formal (IESS)", ficha_canton.empleo_formal),
    "recaudacion": ("Recaudación de impuestos", ficha_canton.recaudacion),
    "homicidios": ("Homicidios intencionales", ficha_canton.homicidios),
    "robos": ("Denuncias de robo", ficha_canton.robos),
    "clima": ("Clima", ficha_canton.clima),
    "luces_nocturnas": ("Luces nocturnas", luces_nocturnas.luces_nocturnas),
}
_STATUS_LABELS = {"sin_dato": "Sin dato", "error": "No disponible"}


def _find_canton(canton: str, provincia: str) -> dict[str, Any]:
    """The canton by name, INEC code or a name a source uses ("Francisco de Orellana")."""
    exact = [
        c
        for c in ficha_canton.cantones_llamados(canton)
        if strip_accents(provincia.strip()) in strip_accents(c["provincia"])
    ]
    return exact[0] if len(exact) == 1 else _resolve_canton(canton, provincia)


def _find_parroquia(parroquia: str, canton: str, provincia: str) -> dict[str, Any]:
    """A parish by its 6-digit INEC code, or by name within a canton."""
    buscada = strip_accents(parroquia.strip())
    if buscada.isdigit():
        halladas = [p for p in list_parroquias() if p["codigo"] == buscada]
    elif canton.strip():
        codigo = _find_canton(canton, provincia)["codigo"]
        halladas = [
            p for p in find_parroquias(canton=codigo) if strip_accents(p["nombre"]) == buscada
        ]
    else:
        raise ValueError("Da el código de 6 dígitos de la parroquia, o su nombre y `canton`.")
    if len(halladas) != 1:
        raise ValueError(
            f"No hay una parroquia '{parroquia}' única; búscala con "
            "lookup_ubicacion(nivel='parroquia'). Las urbanas no tienen polígono: usa la "
            "cabecera cantonal."
        )
    return halladas[0]


def _parroquia_text(data: dict[str, Any]) -> str:
    p = data["parroquia"]
    lines = [f"Luces nocturnas de {p['nombre']} ({p['codigo']}), {p['canton']}, {p['provincia']}"]
    if data["estado"] != "ok":
        return "\n".join([*lines, f"Sin dato: {data['detalle']}"])
    lines += [
        f"{data['pixeles']} píxeles. Unidad: {data['unidad']}",
        *(
            f"{f['anio']}: {f['suma']:,.0f}; puesto {f['puesto']} de "
            f"{data['parroquias_comparadas']} parroquias; {f['pct_del_canton']} % de su cantón"
            + (f". {f['parcial']}" if "parcial" in f else "")
            + (f". {f['aviso']}" if "aviso" in f else "")
            for f in data["por_anio"]
        ),
        *(
            f"{f['mes']}: sin dato ({f['motivo']})"
            if f["suma"] is None
            else f"{f['mes']}: {f['suma']:,.0f}; {f['cobertura_pct']} % observado"
            for f in data.get("mensual", {}).get("por_mes", [])
        ),
        *([data["mensual"]["nota"]] if "mensual" in data else []),
        data["metodo"],
        f"Nota: {data['nota']}",
        f"Fuente: {data['fuente']}, {data['url_fuente']}",
    ]
    return "\n".join(lines)


async def _read_section(read: _Section, canton: dict[str, Any]) -> dict[str, Any]:
    try:
        async with asyncio.timeout(_SECTION_TIMEOUT_SECONDS):
            return await read(canton)
    except TimeoutError:
        detail = f"No respondió en {_SECTION_TIMEOUT_SECONDS:.0f} segundos."
    except Exception as exc:
        # httpx timeouts have no message: name the exception too.
        detail = f"{type(exc).__name__}: {exc}".strip(": ")
    return {"estado": "error", "detalle": detail}


def _figures(section: str, data: dict[str, Any]) -> list[str]:
    if section == "poblacion":
        return [f"{data['habitantes']:,} habitantes y {data['viviendas']:,} viviendas"]
    if section == "empleo_formal":
        line = f"{data['con_relacion_de_dependencia']:,} trabajadores en relación de dependencia"
        if before := data.get("un_anio_antes"):
            line += (
                f" ({data['variacion_anual_pct']:+.1f} % frente a "
                f"{before['con_relacion_de_dependencia']:,} en {before['periodo']})"
            )
        return [line, f"{data['afiliados_activos']:,} afiliados activos en total"]
    if section == "recaudacion":
        last = data["ultimo_mes"]
        return [
            f"USD {data['recaudacion_usd']:,.0f} en el período",
            f"USD {last['recaudacion_usd']:,.0f} en {last['periodo']}",
        ]
    if section == "homicidios":
        lines = []
        for row in data["por_anio"][-4:]:
            partial = "" if row["meses"] == 12 else f" ({row['meses']} meses)"
            lines.append(f"{row['anio']}{partial}: {row['homicidios']:,}")
        return lines
    if section == "robos":
        lines = []
        for row in data["por_anio"][-4:]:
            partial = "" if row["meses"] == 12 else f" ({row['meses']} meses)"
            lines.append(
                f"{row['anio']}{partial}: {row['total']:,} ({row['personas']:,} a personas, "
                f"{row['domicilios']:,} a domicilios, {row['carros']:,} de carros, "
                f"{row['motos']:,} de motos)"
            )
        return lines
    if section == "luces_nocturnas":
        return (
            [
                f"{row['anio']}: {row['suma']:,.0f} (sin quema de gas a 5 km: "
                f"{row['sin_quema_5km']:,.0f}), puesto {row['puesto']} de {data['cantones_comparados']}"
                for row in [data["por_anio"][0], *data["por_anio"][-4:]]
            ]
            + [
                f"{row['mes']}: {row['suma']:,.0f} (sin quema de gas a 5 km: "
                f"{row['sin_quema_5km']:,.0f}), {row['pct_pixeles_rellenados']} % de píxeles rellenados"
                for row in data.get("mensual", {}).get("por_mes", [])
            ]
            + [f"Unidad: {data['unidad']}"]
        )
    return [
        f"{data['lluvia_mm']:,.0f} mm de lluvia en {data['meses']} meses",
        f"{data['temperatura_media_c']} °C de temperatura media, a "
        + f"{data['punto']['elevacion_m']} m de altitud",
    ]


def _to_text(payload: dict[str, Any]) -> str:
    canton = payload["canton"]
    place = f"{canton['provincia']}, {canton['region']}"
    parts = [f"Ficha del cantón {canton['nombre']} ({canton['codigo']}), {place}"]
    for section, (title, _) in _SECTIONS.items():
        data = payload["secciones"][section]
        if data["estado"] != "ok":
            parts += ["", title, f"  {_STATUS_LABELS[data['estado']]}: {data['detalle']}"]
        else:
            parts += ["", f"{title}, {data['periodo']}"]
            parts += [f"  {line}" for line in _figures(section, data)]
            parts.append(f"  Nota: {data['nota']}")
        if data.get("fuente"):
            parts.append(f"  Fuente: {data['fuente']}, {data['url_fuente']}")
    return "\n".join(parts)


def _ranking_text(data: dict[str, Any]) -> str:
    rows = data["ranking"]
    lines = [f"Luces nocturnas por cantón, {data['periodo']} ({data['unidad']})", ""]
    # With every column there is no shorter faithful form than the rows themselves.
    if "quema" in rows[0]:
        lines += [data["columnas"], *(json.dumps(f, ensure_ascii=False) for f in rows)]
        end = data["offset"] + len(rows)
        more = f"; sigue con offset={end}" if end < data["total"] else ""
        lines.append(f"Puestos {data['offset'] + 1} a {end} de {data['total']}{more}.")
    else:
        lines += [
            f"{f['puesto']}. {f['nombre']} ({f['provincia']}): {f['suma']:,.0f}; "
            f"sin quema de gas a 5 km: {f['sin_quema_5km']:,.0f}"
            for f in rows[:25]
        ]
        lines.append(
            f"Muestra {len(rows[:25])} de {data['total']} cantones; con format=json vienen "
            f"los {len(rows)} desde el puesto {data['offset'] + 1}."
        )
    lines += [f"Nota: {data['nota']}", f"Fuente: {data['fuente']}, {data['url_fuente']}"]
    return "\n".join(lines)


def register_get_ficha_canton_tool(mcp: MCPServer) -> None:
    @mcp.tool(
        title="Ver la ficha de un cantón",
        description=(
            "One canton across sources in a single call: population (2022 census), "
            "formal jobs (IESS), SRI taxes, homicides, robbery complaints, climate and night lights, each with its "
            "period and source. anio_mensual adds monthly night lights; parroquia gives a "
            "parish's estimated night lights. Without canton, ranks cantons by night lights."
        ),
        annotations=READ_ONLY,
    )
    @log_tool
    async def get_ficha_canton(
        canton: str = "",
        provincia: str = "",
        anio_ranking: int | None = None,
        anio_mensual: int | None = None,
        mes: Annotated[int | None, Field(ge=1, le=12)] = None,
        todas_columnas: bool = False,
        offset: int = 0,
        parroquia: str = "",
        format: Literal["text", "json"] = "text",
    ) -> Annotated[CallToolResult, ResultadoFicha]:
        """
        Join what seven sources publish about one Ecuadorian canton.

        Returns `canton` and, under `secciones`:

        - `poblacion`: inhabitants and dwellings, 2022 census (INEC).
        - `empleo_formal`: employees affiliated to the IESS in the latest month
          and a year before (`con_relacion_de_dependencia`), and all active
          affiliates, which add self-employed, voluntary and unpaid home work.
          Counted where the employer's branch is, not where people live.
        - `recaudacion`: taxes collected by the SRI since January of the latest
          year it publishes (`periodo`), and in its latest month. Assigned to the taxpayer's fiscal
          address, so cantons with large head offices stand out.
        - `homicidios`: intentional homicides by year since 2014, by canton of
          occurrence (INEC's table of the Ministry of the Interior's registry).
          It is published months late: `meses` says how many the last year has.
        - `robos`: complaints (noticias del delito) filed with the Fiscalía for
          six kinds of robbery, by year since 2014, from the same INEC file:
          people, car parts, motorcycles, cars, homes and businesses. Complaints,
          not crimes; no extortion or fraud.
        - `clima`: rain and mean temperature of the last 12 months published by
          NASA POWER, for a grid cell of tens of kilometres, not a station.
        - `luces_nocturnas`: annual night lights since 2012 (World Bank
          Space2Stats, NASA Black Marble, CC BY 4.0): sum of radiance of the
          canton's pixels, also excluding what lies within 5 and 10 km of a gas
          flare, and its rank each year. A proxy for activity, not GDP. Each year
          also has the mean, median, maximum and 5th and 95th percentiles per
          pixel, the same figures near and away from flares (`quema`) and the
          quality of the composite (`pct_pixeles_*`); `columnas` explains them.
          `sitios_quema_pais` is the source's flare count, the same in every
          canton.

        With `anio_mensual`, `luces_nocturnas` also has `mensual`: the twelve
        months of that year (2012-2025), with the same columns and no rank.

        With `canton` empty it returns instead `ranking`: every canton's night
        lights in `anio_ranking`, brightest first, or in one month (`mes`, the
        latest by default) of `anio_mensual`. The default rows are a summary;
        `todas_columnas` gives every column in pages of 50 (`offset`).

        With `parroquia` it returns only that parish's annual night lights
        2012-2025 (2025 partial, see `parcial`), and with `anio_mensual` its months, a derived figure: median of the monthly VIIRS composites (Light
        Every Night, ~460 m pixels, values under 0.5 set to zero) summed over the
        pixels of the parish polygon (INEC, OCHA COD-AB 2017), with its rank among
        parishes and share of its canton. Precomputed. Not comparable with the
        canton series; from 2023 on the source reads higher (`aviso`), and
        one-year changes are unreliable.

        Each section has `estado`: `ok` (with its figures, `periodo`, `fuente`,
        `url_fuente` and a `nota` on how to read it), `sin_dato` (the source
        answered and does not list that canton) or `error` (it could not be
        read; `detalle` says why, and it does not mean there is no figure).

        The periods differ between sections: give each figure with its own. No
        rates per inhabitant are calculated. For more detail use
        query_sut_indicador(fuente="iess"), get_clima_nasa_power,
        lookup_ubicacion or search_archivos(fuente="sri_recaudacion").

        Args:
            canton: Canton name or 4-digit INEC code (e.g. "Pedernales", "1317").
                Empty returns the night-lights ranking.
            provincia: Optional province, for the names two cantons share (Bolívar, Olmedo).
            anio_ranking: Year of the night-lights ranking; latest by default.
            anio_mensual: Year of monthly night lights (2012-2025): canton, parish or ranking.
            mes: Month (1-12) of the monthly ranking.
            todas_columnas: Every column in the ranking, 50 rows a page.
            offset: Rows of the ranking to skip.
            parroquia: Parish INEC code (6 digits), or its name with `canton`.
            format: text | json
        """
        ranking_only = (anio_ranking, mes, todas_columnas or None, offset or None)
        if parroquia.strip():
            if any(v is not None for v in ranking_only):
                raise ToolError("La parroquia solo admite anio_mensual: quita los demás filtros.")
            with tool_errors("Error al estimar las luces de la parroquia", raw=(ValueError,)):
                found = _find_parroquia(parroquia, canton, provincia)
                estimate = luces_parroquias.luces_parroquia(found, anio_mensual)
            return render_structured(estimate, format, text_builder=_parroquia_text)
        if not canton.strip():
            with tool_errors("Error al leer las luces nocturnas", raw=(ValueError,)):
                ranking = await luces_nocturnas.ranking_luces(
                    anio_ranking, anio_mensual, mes, todas_columnas, offset
                )
            return render_structured(ranking, format, text_builder=_ranking_text)
        if any(v is not None for v in ranking_only):
            raise ToolError(
                "anio_ranking, mes, todas_columnas y offset son del ranking, sin canton."
            )
        with tool_errors(raw=(ValueError,)):
            found = _find_canton(canton, provincia)
        readers = {name: read for name, (_, read) in _SECTIONS.items()}
        if anio_mensual is not None:
            readers["luces_nocturnas"] = partial(
                luces_nocturnas.luces_nocturnas, anio_mensual=anio_mensual
            )
        sections = await asyncio.gather(*(_read_section(read, found) for read in readers.values()))
        payload = {
            "canton": {key: found[key] for key in ("codigo", "nombre", "provincia", "region")},
            "secciones": dict(zip(_SECTIONS, sections, strict=True)),
        }
        return render_structured(payload, format, text_builder=_to_text)
