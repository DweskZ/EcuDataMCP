from typing import Annotated, Any, Literal

from mcp.server.mcpserver import MCPServer
from mcp.types import CallToolResult

from helpers.format_out import render_structured
from helpers.logging import log_tool
from helpers.result_types import ResultadoFicha
from helpers.sources import inamhi_tiempo_client
from helpers.tool_errors import tool_errors
from helpers.tool_meta import READ_ONLY
from tools.get_clima_nasa_power import _locate

_MAX_TEXT_STATIONS = 25


def _station(r: dict[str, Any]) -> str:
    return (
        f"- {r['codigo']} {r['nombre']} ({r['distancia_km']} km): "
        f"15 min {r['lluvia_15min_mm']} mm, intensidad {r['intensidad_mm_h']} mm/h, "
        f"acumulado {r['precipitacion_mm']} mm; {r['observado']}"
    )


def _text(data: dict[str, Any]) -> str:
    point = data["punto"]
    place = data.get("canton")
    referencia = (
        "localidad del INAMHI" if point["referencia"] == "localidad" else "centroide del cantón"
    )
    where = (
        f"{place['nombre']} ({place['provincia']}), {referencia} "
        f"{point['latitud']}, {point['longitud']}"
        if place
        else f"{point['latitud']}, {point['longitud']}"
    )
    lines = [f"INAMHI — tiempo en {where}", ""]
    rt = data["tiempo_real"]
    if rt is not None:
        lines.append(
            f"Estaciones a menos de {rt['radio_km']} km: {len(rt['estaciones'])} con dato reciente "
            f"(≤ {rt['antiguedad_maxima_minutos']} min), {rt['estaciones_lloviendo']} con lluvia "
            f"en 15 min, {len(rt['estaciones_sin_dato'])} sin dato reciente; estado "
            f"{rt['estado']}, temperatura {rt['temperatura_c']} °C"
            + (
                f" (aproximada, de una estación a {rt['temperatura_km']} km)"
                if rt["temperatura_aproximada"]
                else ""
            )
        )
        lines += [_station(r) for r in rt["estaciones"][:_MAX_TEXT_STATIONS]]
        if rt["estaciones_sin_dato"]:
            names = ", ".join(
                f"{r['codigo']} {r['nombre']}"
                for r in rt["estaciones_sin_dato"][:_MAX_TEXT_STATIONS]
            )
            lines.append(f"Sin dato reciente: {names}")
        if not rt["estaciones"] and not rt["estaciones_sin_dato"]:
            lines.append("Ninguna estación del INAMHI a esa distancia.")
        lines.append("")
    fc = data["pronostico"]
    if fc is not None:
        periods = "; ".join(f"{p['periodo']}: {p['condicion']}" for p in fc["periodos"])
        lines += [
            (
                f"Pronóstico oficial {fc['fecha']} para {fc['localidad']} ({fc['provincia']}), "
                f"a {fc['distancia_km']} km: mín {fc['temp_min_c']} °C, máx {fc['temp_max_c']} °C"
            ),
            f"  {periods}",
            *(
                ["  ⚠ El INAMHI publica una mínima mayor que la máxima: no uses esas temperaturas."]
                if None not in (fc["temp_min_c"], fc["temp_max_c"])
                and fc["temp_min_c"] > fc["temp_max_c"]
                else []
            ),
            "",
        ]
    adv = data["advertencias"]
    if adv is not None:
        if adv.get("aviso"):
            lines.append(f"⚠ {adv['aviso']}")
        if adv["activas"]:
            lines.append(f"Advertencias activas ({len(adv['activas'])}):")
            lines += [f"- {a}" for a in adv["activas"]]
        elif not adv.get("aviso"):
            lectura = "; ".join(f"{x['fuente']}: {x['resultado']}" for x in adv["lectura"])
            lines.append(f"Sin advertencias en la lista (lectura del servidor: {lectura or 's/d'})")
        lines.append("")
    for name, err in data["errores"].items():
        lines.append(f"No se pudo leer {name}: {err}")
    lines += [data["nota"], f"Fuente: {data['url_fuente']}"]
    return "\n".join(lines)


def register_get_tiempo_inamhi_tool(mcp: MCPServer) -> None:
    @mcp.tool(
        title="Tiempo actual por cantón o coordenada (estaciones, pronóstico y advertencias del INAMHI)",
        description=(
            "Current rain at INAMHI automatic stations near an Ecuadorian canton "
            "(its city or centroid) or a latitude/longitude, the official INAMHI forecast for the "
            "nearest locality, and active warnings. Now only, no history."
        ),
        annotations=READ_ONLY,
    )
    @log_tool
    async def get_tiempo_inamhi(
        canton: str = "",
        provincia: str = "",
        latitud: float | None = None,
        longitud: float | None = None,
        format: Literal["text", "json"] = "text",
    ) -> Annotated[CallToolResult, ResultadoFicha]:
        """
        Weather now near a canton or a point, from INAMHI's own website API.

        - `tiempo_real.estaciones`: automatic stations within `radio_km` (15, or 50
          where the API widens it) with a
          reading from the last ~20 minutes: rain in the last 15 minutes,
          rate (mm/h) and an accumulated rain whose period the API does not
          document, plus the observation time. Stations that are near but
          have no current reading are listed in `estaciones_sin_dato`.
          Coverage is dense in Quito (19 stations) and thinner elsewhere
          (Guayaquil 5, Loja 14 on 2026-11-29); a rural point may have none.
        - `pronostico`: INAMHI's official daily forecast for the nearest of
          its 30 localities (min/max temperature, sky by period of the day),
          with `distancia_km` to the point: it can be far.
        - `advertencias`: active INAMHI warnings. The server reads them from
          PDFs that are often images it can't read; `aviso` then says so
          and links them, and an empty list is not proof there is no
          warning. `lectura` has the result per PDF.

        No history: for past rain use get_clima_nasa_power (a satellite and
        model grid). The API is undocumented and the station data is not
        validated. If one part fails, the others are returned and `errores`
        names the failure. A canton is queried at INAMHI's forecast locality
        of the same name, else at its centroid, which can be far from the
        city (`punto.referencia` says which); pass `latitud`/`longitud` for a
        precise place.

        Args:
            canton: Canton name or 4-digit INEC code (e.g. "Quito", "1701"). Use this or latitud/longitud.
            provincia: Optional province to tell apart cantons that share a name (Bolívar, Sucre...).
            latitud: Latitude in decimal degrees (south is negative), with longitud, instead of canton.
            longitud: Longitude in decimal degrees (west is negative), with latitud, instead of canton.
            format: text | json
        """
        with tool_errors("Error al consultar el INAMHI"):
            lat, lon, place = _locate(canton, provincia, latitud, longitud)
            result = await inamhi_tiempo_client.get_tiempo(
                lat, lon, canton=place["nombre"] if place else ""
            )
        if place:
            result = {"canton": place, **result}
        return render_structured(result, format, text_builder=_text)
