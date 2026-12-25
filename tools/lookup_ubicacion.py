from typing import Annotated, Literal

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import CallToolResult

from helpers.format_out import render_structured
from helpers.geo_data import (
    CLASIFICADOR_ANIO,
    POBLACION_NOTA,
    find_cantones,
    find_parroquias,
    find_parroquias_urbanas,
    find_provincias,
    list_cantones,
    list_provincias,
    poblacion_etiqueta,
)
from helpers.logging import log_tool
from helpers.result_types import ResultadoFicha
from helpers.tool_errors import tool_errors
from helpers.tool_meta import READ_ONLY


def register_lookup_ubicacion_tool(mcp: MCPServer) -> None:
    @mcp.tool(
        title="Buscar división político-administrativa del Ecuador",
        description=(
            "Look up Ecuador's provinces, cantons and parroquias (rural and urban) "
            "with INEC codes, region and population. For parroquias, filter by "
            "canton and/or provincia."
        ),
        annotations=READ_ONLY,
    )
    @log_tool
    async def lookup_ubicacion(
        query: str = "",
        region: str = "",
        provincia: str = "",
        canton: str = "",
        nivel: Literal["auto", "provincia", "canton", "parroquia"] = "auto",
        format: Literal["text", "json"] = "text",
    ) -> Annotated[CallToolResult, ResultadoFicha]:
        """
        Look up Ecuador DPA geography: provinces, cantons and parroquias (INEC codes).

        - nivel='provincia' | 'canton' | 'parroquia' | 'auto'
        - For parroquias, filter with canton= and/or provincia= (recommended)
        - Parroquias also come back as parroquias_urbanas: the urban parishes
          (e.g. Tarqui 090112) with codigo_parroquia_urbana, each mapped to its
          head parish in `codigo` (090150). Source: INEC classifier
          clasificador_anio (CODIFICACIÓN, sheet PARROQUIAS).
        - region, provincia and canton apply at every level
        - Canton `poblacion` is not an INEC census count: see `poblacion_nota`

        Args:
            query: Name or code (e.g. "Pichincha", "Cuenca", "Tumbaco", "170150")
            region: Optional natural region (Costa, Sierra, Amazonía, Insular)
            provincia: Optional province filter
            canton: Optional canton filter; at nivel='provincia' it gives its province
            nivel: auto | provincia | canton | parroquia
            format: text | json
        """
        nivel_norm = (nivel or "auto").strip().lower()
        if nivel_norm not in {"auto", "provincia", "canton", "parroquia"}:
            nivel_norm = "auto"

        with tool_errors("Error al consultar la geografía DPA"):
            provs: list[dict] = []
            cants: list[dict] = []
            parrs: list[dict] = []
            urbanas: list[dict] = []

            if nivel_norm in {"auto", "provincia"}:
                if (
                    query.strip()
                    or region.strip()
                    or provincia.strip()
                    or (canton.strip() and nivel_norm == "provincia")
                ):
                    provs = find_provincias(
                        query=query.strip(),
                        region=region.strip(),
                        provincia=provincia.strip(),
                        canton=canton.strip(),
                    )
                elif nivel_norm == "provincia":
                    provs = list_provincias()

            if nivel_norm in {"auto", "canton"}:
                if query.strip() or provincia.strip() or region.strip() or canton.strip():
                    cants = find_cantones(
                        query=query.strip(),
                        provincia=provincia.strip(),
                        region=region.strip(),
                        canton=canton.strip(),
                    )
                elif nivel_norm == "canton":
                    cants = list_cantones()

            # Avoid dumping all 1000+ parroquias unless filtered.
            wants_parroquias = nivel_norm in {"auto", "parroquia"} and (
                query.strip() or canton.strip() or provincia.strip() or nivel_norm == "parroquia"
            )
            if wants_parroquias:
                if nivel_norm == "parroquia" and not (
                    query.strip() or canton.strip() or provincia.strip()
                ):
                    raise ToolError(
                        "Para parroquias indica query, canton= o provincia=. "
                        "Ej: query='Tumbaco', canton='Quito', provincia='Pichincha'."
                    )
                parrs = find_parroquias(
                    query=query.strip(),
                    canton=canton.strip(),
                    provincia=provincia.strip(),
                )
                urbanas = find_parroquias_urbanas(
                    query=query.strip(),
                    canton=canton.strip(),
                    provincia=provincia.strip(),
                )
                if region.strip():
                    # Parish rows carry no region; it is their canton's.
                    en_region = {c["codigo"] for c in find_cantones(region=region.strip())}
                    parrs = [x for x in parrs if x["canton_codigo"] in en_region]
                    urbanas = [x for x in urbanas if x["canton_codigo"] in en_region]

        if (
            nivel_norm == "auto"
            and not query.strip()
            and not provincia.strip()
            and not canton.strip()
            and not region.strip()
        ):
            provs = list_provincias()
            cants = []
            parrs = []

        payload = {
            "nivel": nivel_norm,
            "provincias": provs,
            "cantones": cants[:50],
            "cantones_total": len(cants),
            "parroquias": parrs[:50],
            "parroquias_total": len(parrs),
            "parroquias_urbanas": urbanas[:100],
            "parroquias_urbanas_total": len(urbanas),
            "clasificador_anio": CLASIFICADOR_ANIO,
        }
        if any(c.get("poblacion") for c in payload["cantones"]):
            payload["poblacion_nota"] = POBLACION_NOTA

        if not provs and not cants and not parrs and not urbanas:
            empty = {
                "error": "sin_resultados",
                "query": query,
                "region": region,
                "provincia": provincia,
                "canton": canton,
                "nivel": nivel_norm,
            }
            return render_structured(
                empty,
                format,
                text_builder=lambda _: (
                    f"No se encontraron ubicaciones para query='{query}' "
                    f"provincia='{provincia}' canton='{canton}' region='{region}'. "
                    "Ejemplos: Pichincha, Cuenca, Tumbaco, 170150, nivel='parroquia'."
                ),
            )

        def to_text(data: dict) -> str:
            parts = [
                "División Político-Administrativa del Ecuador (códigos INEC)",
                f"Nivel: {data['nivel']}",
            ]
            if data["provincias"]:
                parts.append("")
                parts.append(f"Provincias ({len(data['provincias'])}):")
                for p in data["provincias"]:
                    parts.append(
                        f"- {p['codigo']} {p['nombre']} — capital: {p['capital']} ({p['region']})"
                    )
            if data["cantones"]:
                parts.append("")
                shown = data["cantones"]
                parts.append(
                    f"Cantones ({data['cantones_total']}"
                    + (f", mostrando {len(shown)}" if data["cantones_total"] > len(shown) else "")
                    + "):"
                )
                for c in shown:
                    pop = c.get("poblacion")
                    pop_txt = (
                        f", pob≈{int(pop):,} ({poblacion_etiqueta(c['codigo'])})"
                        if isinstance(pop, (int, float))
                        else ""
                    )
                    parts.append(
                        f"- {c['codigo']} {c['nombre']} ({c['provincia']}"
                        f", {c.get('region', '')}{pop_txt})"
                    )
            if data["parroquias"]:
                parts.append("")
                shown_p = data["parroquias"]
                parts.append(
                    f"Parroquias ({data['parroquias_total']}"
                    + (
                        f", mostrando {len(shown_p)}"
                        if data["parroquias_total"] > len(shown_p)
                        else ""
                    )
                    + "):"
                )
                for row in shown_p:
                    parts.append(
                        f"- {row['codigo']} {row['nombre']} "
                        f"({row.get('canton', '')}, {row.get('provincia', '')})"
                    )
            if data["parroquias_urbanas"]:
                parts.append("")
                parts.append(
                    f"Parroquias urbanas ({data['parroquias_urbanas_total']}"
                    f"; clasificador {data['clasificador_anio']}):"
                )
                for u in data["parroquias_urbanas"]:
                    parts.append(
                        f"- {u['codigo_parroquia_urbana']} {u['nombre']} "
                        f"(parroquia {u['codigo']} {u['parroquia']}, {u['canton']}, "
                        f"{u['provincia']})"
                    )
            if data.get("poblacion_nota"):
                parts += ["", f"Nota: {data['poblacion_nota']}"]
            parts.append("")
            parts.append(
                "Tip: usa estos nombres/códigos en search_datasets, search_contratos "
                "o search_eventos_riesgo."
            )
            return "\n".join(parts)

        return render_structured(payload, format, text_builder=to_text)
