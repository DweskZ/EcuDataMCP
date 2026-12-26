"""The geoportals (INAMHI, MAG, IGM, ARCONEL, CELEC, MSP, municipalities) behind one search/query pair.

INAMHI's hydrometeorology geoportal and the Ministry of Agriculture's
"Geoportal del Agro" each had a layer-catalog search and a WFS feature
sampler with identical result shapes. `fuente` now picks the geoportal;
each layer carries `capa`, the id get_capa_geo_datos takes (INAMHI's
workspace-qualified name, MAG's categoria/store/name triple, a short curated
id for the ArcGIS sources). ARCONEL and CELEC are ArcGIS REST services
(helpers/sources/arcgis_client.py) whose layers are mostly tables, so for them
get_capa_geo_datos also takes a `filtro` and an `offset` and returns up to
500 rows, their shapes as GeoJSON with `geometria`, or server-side sums with
`sumar`/`agrupar`. `zona` filters by place in all
of them (helpers/zona_geo.py).
"""

import json
from typing import Annotated, Any, Literal

from mcp.server.mcpserver import MCPServer
from mcp.types import CallToolResult

from helpers.format_out import render_structured
from helpers.logging import log_tool
from helpers.result_types import ResultadoBusqueda, ResultadoTabla
from helpers.sources import (
    arcgis_client,
    igm_client,
    inamhi_client,
    sipa_geoportal_client,
)
from helpers.tool_errors import tool_errors
from helpers.tool_meta import READ_ONLY
from helpers.zona_geo import parse_zona

Fuente = Literal[
    "inamhi",
    "mag",
    "igm",
    "arconel",
    "celec",
    "msp",
    "guayaquil",
    "quito",
    "ambato",
    "riobamba",
]

_NOMBRES = {
    "inamhi": "Geoportal INAMHI",
    "mag": "Geoportal MAG (agro)",
    "igm": "Geoportal IGM (cartografía oficial)",
    "arconel": "ARCONEL (ArcGIS, SISDAT)",
    "celec": "CELEC EP (ArcGIS)",
    "msp": "Ministerio de Salud Pública (ArcGIS)",
    "guayaquil": "Municipio de Guayaquil (ArcGIS)",
    "quito": "Municipio de Quito (ArcGIS)",
    "ambato": "Municipalidad de Ambato (ArcGIS)",
    "riobamba": "Municipio de Riobamba (ArcGIS)",
}
_ARCGIS = ("arconel", "celec", "msp", "guayaquil", "quito", "ambato", "riobamba")


async def _search(fuente: str, query: str, solo_wfs: bool, categoria: str) -> dict[str, Any]:
    if fuente in _ARCGIS:
        result = await arcgis_client.search_capas(fuente, query=query)
        return {**result, "fuente": fuente}
    if fuente == "inamhi":
        result = await inamhi_client.search_capas(query=query, solo_wfs=solo_wfs)
        id_key = "name"
    elif fuente == "igm":
        result = await igm_client.search_capas(query=query, servicio=categoria)
        id_key = "name"
    else:
        result = await sipa_geoportal_client.search_capas(
            query=query, solo_wfs=solo_wfs, categoria=categoria
        )
        id_key = "id"
    capas = [{"capa": c[id_key], **c} for c in result.get("capas") or []]
    return {**result, "fuente": fuente, "capas": capas}


async def _sample(
    fuente: str,
    capa: str,
    count: int,
    filtro: str,
    offset: int,
    agrupar: str = "",
    sumar: str = "",
    zona: str = "",
    geometria: bool = False,
    simplificar_m: float = 0,
) -> dict[str, Any]:
    area = parse_zona(zona)
    if fuente in _ARCGIS:
        result = await arcgis_client.get_layer_features(
            fuente,
            capa,
            count=count,
            filtro=filtro,
            offset=offset,
            agrupar=agrupar,
            sumar=sumar,
            zona=area,
            geometria=geometria,
            simplificar_m=simplificar_m,
        )
        return {**result, "fuente": fuente}
    if geometria or simplificar_m:
        raise ValueError(
            "geometria y simplificar_m solo aplican a las fuentes ArcGIS "
            f"({', '.join(_ARCGIS)}). El WFS de inamhi, mag e igm no simplifica y un polígono "
            "puede pesar más de 1 MB: descarga la capa con la url_consulta que da este tool sin "
            "geometria (en igm, quitando propertyName)."
        )
    if filtro or offset or agrupar or sumar:
        raise ValueError(
            "filtro, offset, agrupar y sumar solo aplican a las fuentes ArcGIS "
            f"({', '.join(_ARCGIS)})."
        )
    client = {"inamhi": inamhi_client, "igm": igm_client}.get(fuente, sipa_geoportal_client)
    result = await client.get_layer_features(capa, count=count, zona=area)
    return {**result, "fuente": fuente}


def register_geoportal_tools(mcp: MCPServer) -> None:
    @mcp.tool(
        title="Buscar capas de un geoportal (INAMHI, MAG, IGM, ARCONEL, CELEC, MSP o municipios)",
        description=(
            "Search layers of a geoportal: inamhi (rainfall, watersheds), mag (agro "
            "zoning, rural cadastre), igm (base cartography 1:1M to 1:25k), arconel (energy "
            "balance, billing, plants, grid), celec (plants, transmission), msp "
            "(health facilities, indicators), or a city: guayaquil, quito, ambato, riobamba "
            "(land use, hazards)."
        ),
        annotations=READ_ONLY,
    )
    @log_tool
    async def search_capas_geo(
        fuente: Fuente,
        query: str = "",
        solo_wfs: bool = False,
        categoria: str = "",
        format: Literal["text", "json"] = "text",
    ) -> Annotated[CallToolResult, ResultadoBusqueda]:
        """
        Search one geoportal's layer catalog (WMS/WFS).

        - inamhi: geoservicios.inamhi.gob.ec, 222 layers: monthly/annual
          precipitation normals (1985-2015), ~180 dated daily rainfall
          anomaly composites, WRF model grids, watersheds and boundaries.
          Polygon-aggregated, not per-station series: raw INAMHI station
          data isn't exposed there. 199 layers have WFS.
        - mag: geoportal.agricultura.gob.ec, 277 layers in 8 categorias
          (registros, demarcacion, infraestructura, tematicas, cobertura,
          fisiografia, sigtierras, agroestadistica). 257 have WFS; the rural
          cadastre (sigtierras/catastro_rural) and
          agroestadistica/tipologias_territorio_hih have WFS disabled.
        - igm: Instituto Geográfico Militar, www.geoportaligm.gob.ec, 737
          open WFS layers of official base cartography: 68 national 1:1M
          (nacional_2024: boundaries, settlements, roads, rivers, contours,
          EEZ), 505 at 1:50,000 and 164 at 1:25,000. The reserved
          igm_reservada workspace is left out. `categoria` picks the scale:
          nacional, 50k or 25k.
        - arconel: ARCONEL's SISDAT layers on ArcGIS (12 curated):
          balance_energia (energy available, technical/non-technical losses
          and billed energy by distributor and month, Jan 1999-Apr 2024),
          facturacion (customers, billed MWh/USD, collection and subsidies
          by distributor, month and consumption group, 1999-2025),
          produccion_centrales and combustibles_centrales (gross/net MWh and
          fuel use by plant and month, Jan 1999-Aug 2026; May-Dec 2024 is
          missing at the source), alumbrado_publico (luminaires by
          distributor, province and lamp type), centrales (355 plants),
          centrales_sisdat (730-plant register), lineas_transmision,
          subestaciones, subestaciones_distribucion, lineas_subtransmision,
          areas_servicio.
        - msp: Ministerio de Salud Pública's ArcGIS Online layers (9 curated):
          establecimientos_rpis (6,411 public-network facilities, 71 fields),
          establecimientos_msp, indicadores_ssr (18 sexual and reproductive
          health indicators by canton, year and age band, 2018-2026),
          atenciones and egresos_hospitalarios by facility and year (2019
          on), fecundidad, vacunacion_covid_cantonal (Dec 2022), areas_eais,
          categorizacion_distritos. Same filtro/sumar/agrupar as arconel.
        - celec: CELEC EP's ArcGIS portal, curated to its 40 generation plants
          and the March 2025 transmission network (snt_*). Its Survey123
          forms and results are excluded on purpose.
        - guayaquil: the Municipality of Guayaquil's ArcGIS Online layers (15
          curated of its 331 services): parroquias_urbanas, uso_suelo_urbano,
          uso_suelo_rural, uso_suelo_cabeceras_parroquiales,
          clasificacion_suelo_urbano, susceptibilidad_deslizamientos,
          eventos_inundacion, puntos_inundacion_basura,
          amenaza_incendios_forestales, aceleracion_suelo_pga,
          equipamientos_salud, equipamientos_educativos, cuarteles_bomberos,
          mercados_municipales, estructura_vial_urbana. Layers with personal
          data (plot owners and debts, cameras, Survey123 forms) are not
          reachable. Same filtro/sumar/agrupar as arconel.
        - quito: the municipal ArcGIS server behind "Tu Ciudad en Línea" (16
          curated): the 2024 land-use plan (uso_suelo, subclasificacion_suelo,
          susceptibilidad_movimientos_masa, susceptibilidad_inundaciones,
          amenaza_flujos_volcanicos, amenaza_caida_ceniza, quebradas,
          estaciones_metro), administraciones_zonales, parroquias_rurales,
          ciclovias, incendios_forestales (Jul-Sep 2024), cobertura_suelo
          (2025), indicadores_censales_parroquia and
          densidad_poblacion_sector (2022 census),
          unidades_educativas_municipales.
        - ambato: the Municipality of Ambato's ArcGIS Online layers (8
          curated): uso_suelo_urbano, vias, lineas_buses, paradas_buses,
          obras_publicas (works with budget and progress), monumentos,
          proteccion_patrimonial, contenedores_especiales.
        - riobamba: the Municipality of Riobamba's ArcGIS Online layers (11
          curated): parroquias and barrios (with population),
          parroquias_urbanas, usos_suelo, equipamientos,
          tratamientos_urbanisticos, valor_suelo_urbano, vialidad_urbana,
          riesgo_volcanico, riesgo_sismico, estaciones_aire.
          In these three cities too, cadastre, forms and any layer with
          people's names, ID numbers or personal phones are not reachable.

        Each layer carries `capa`, the id to pass to get_capa_geo_datos.
        GeoServer layers carry `wfs_disponible` (raster/WMS-only layers have
        no attribute data); every ArcGIS layer is queryable.

        Args:
            fuente: inamhi, mag, igm, arconel, celec, msp, guayaquil, quito, ambato or riobamba.
            query: Words (accent-insensitive), all of which must appear in the
                layer's id, name, title or abstract. Empty returns all layers.
            solo_wfs: Only return layers with WFS (attribute data). Ignored
                for the ArcGIS sources.
            categoria: mag: one of its 8 categories. igm: scale (nacional, 50k
                or 25k). Ignored for the other sources.
            format: text | json
        """
        with tool_errors(f"Error al consultar el catálogo de capas de {fuente}"):
            result = await _search(fuente, query, solo_wfs, categoria)

        def to_text(data: dict) -> str:
            capas = data["capas"]
            resumen = (
                f"{_NOMBRES[data['fuente']]} — {data['total']} capa(s) de "
                f"{data['total_en_catalogo']} en el catálogo"
            )
            if "total_con_wfs" in data:
                resumen += f" ({data['total_con_wfs']} con WFS/atributos)"
            parts = [resumen]
            if data.get("categorias"):
                parts.append(f"Categorías: {', '.join(data['categorias'])}")
            if data.get("aviso"):
                parts.append(f"⚠ {data['aviso']}")
            parts.append("")
            if not capas:
                parts.append("Sin resultados. Con `query` vacío se listan todas las capas.")
            for c in capas:
                if c.get("tipo_servicio"):
                    tag = c["tipo_servicio"]
                else:
                    tag = "WFS" if c.get("wfs_disponible") else "solo WMS"
                parts.append(f"- {c['capa']} [{tag}]")
                title = c.get("title") or c.get("titulo")
                if title and title != c.get("name"):
                    parts.append(f"  {title}")
                if c.get("abstract") or c.get("descripcion"):
                    parts.append(f"  {c.get('abstract') or c.get('descripcion')}")
            parts += ["", f"Fuente: {data.get('url_wms_capabilities') or data.get('source')}"]
            return "\n".join(parts)

        return render_structured(result, format, text_builder=to_text)

    @mcp.tool(
        title="Ver datos de una capa de geoportal",
        description=(
            "Attributes of a layer from search_capas_geo. "
            "GeoServer (inamhi, mag, igm): a sample of up to 20 features. ArcGIS (the "
            "rest): up to 500 rows with a SQL filtro and offset, or server-side sums by "
            "group (sumar, agrupar), or shapes as GeoJSON (geometria). zona keeps "
            "only a box or a radius around a point."
        ),
        annotations=READ_ONLY,
    )
    @log_tool
    async def get_capa_geo_datos(
        fuente: Fuente,
        capa: str,
        count: int = 5,
        filtro: str = "",
        offset: int = 0,
        agrupar: str = "",
        sumar: str = "",
        zona: str = "",
        geometria: bool = False,
        simplificar_m: float = 0,
        format: Literal["text", "json"] = "text",
    ) -> Annotated[CallToolResult, ResultadoTabla]:
        """
        Fetch one geoportal layer's feature attributes.

        inamhi, mag, igm: WFS GetFeature (JSON), a small sample to confirm what a
        vector layer contains; only `zona` filters it. Layers without WFS (rasters such
        as INAMHI's wrf_tiempo_* grids, or MAG stores with WFS disabled)
        raise an error.

        The other sources: an ArcGIS REST query. `filtro` is a SQL where clause
        on the layer's fields (listed in `campos`), e.g. "Anio = 2024 AND
        IdMes = 4" or "Empresa LIKE 'CNEL%'"; `total_features_en_capa` is
        the count matching it and `hay_mas` says whether to page on with
        `offset`. Dates come back as ISO dates. With `sumar` the server
        adds up those numeric fields per `agrupar` group instead of
        returning rows, e.g. capa="produccion_centrales",
        sumar="EnergiaNeta", agrupar="AnioProduccion,TipoCentral" gives
        yearly net MWh by plant type in one call; `filas` is the rows per
        group (all you get with `agrupar` alone, e.g. facilities per
        province) and `grupos` is paged with count/offset. The server hands
        out 2,000 groups per query: past that `total_grupos` is null, `aviso`
        says so, and `hay_mas` is the only sign of whether groups remain.

        `zona` keeps the features that touch a place, in WGS84 degrees with
        longitude first: a box "lon_min,lat_min,lon_max,lat_max" (e.g.
        "-78.6,-0.35,-78.4,0.0") or, for ArcGIS sources, a point and radius
        "lon,lat,radio_km" (e.g. "-78.5,-0.2,5", up to 200 km). It combines
        with filtro, sumar and agrupar; sums are over whole features, not
        clipped to the zone. Swapped, inverted or out-of-Ecuador
        coordinates, and tables without geometry, raise an error. In WFS a
        box may also return shapes whose bounding rectangle touches it.

        Without `geometria` only the geometry type is kept. With it (ArcGIS
        sources only, not with sumar/agrupar) the result is a GeoJSON
        FeatureCollection in WGS84, longitude first, with the result's other
        fields as extra members. Shapes are whole, not clipped to `zona`, and a
        response holds up to 100 KB of them: past that it is cut,
        `metadatos.truncado` and `hay_mas` say so, and `offset` continues.
        Shapes come at full resolution unless `simplificar_m` is given; a
        single feature over the cap raises an error asking for it.

        Args:
            fuente: inamhi, mag, igm, arconel, celec, msp, guayaquil, quito, ambato or riobamba.
            capa: The layer's `capa` from search_capas_geo (INAMHI:
                "geonode:..." name; IGM: "workspace:name", e.g.
                nacional_2024:poblado_p_2024; MAG: "categoria/store/name"; ArcGIS: the
                short id, e.g. balance_energia).
            count: Features to fetch: 1-20 for inamhi/mag/igm, 1-500 for
                the ArcGIS sources (default 5).
            filtro: ArcGIS sources only: SQL where clause; empty for all rows.
                Names can be copied from a result with their accents.
            offset: ArcGIS sources only: rows (or groups) to skip when paging.
            agrupar: ArcGIS sources only: comma-separated fields to group by;
                without `sumar` each group is only counted.
            sumar: ArcGIS sources only: comma-separated numeric fields to sum.
            zona: "lon_min,lat_min,lon_max,lat_max", or "lon,lat,radio_km" (ArcGIS sources only).
            geometria: ArcGIS sources only: return the shapes as GeoJSON.
            simplificar_m: With geometria: tolerance in metres (e.g. 100) for
                the server to simplify shapes; 0 leaves them as published.
            format: text | json
        """
        with tool_errors(f"Error al consultar la capa '{capa}' de {fuente}"):
            result = await _sample(
                fuente,
                capa,
                count,
                filtro,
                offset,
                agrupar,
                sumar,
                zona,
                geometria,
                simplificar_m,
            )

        def to_text(data: dict) -> str:
            if "grupos" in data:
                parts = [
                    f"{data['capa']} ({data.get('titulo')}) — "
                    + (f"suma de {', '.join(data['sumar'])}" if data["sumar"] else "filas")
                    + (f" por {', '.join(data['agrupar'])}" if data["agrupar"] else "")
                    + f": {data['grupos_devueltos']} de "
                    + (
                        "un total desconocido de grupos"
                        if data["total_grupos"] is None
                        else f"{data['total_grupos']} grupo(s)"
                    )
                ]
                if data.get("aviso"):
                    parts.append(f"⚠ {data['aviso']}")
                if data.get("filtro") and data["filtro"] != "1=1":
                    parts.append(f"Filtro: {data['filtro']}")
                if data.get("zona"):
                    parts.append(f"Zona: {data['zona']}")
                    parts.append(f"⚠ {data['nota_zona']}")
                if data.get("hay_mas"):
                    siguiente = data["offset"] + data["grupos_devueltos"]
                    parts.append(f"Hay más grupos: repite con offset={siguiente}.")
                parts.append("")
                for g in data["grupos"]:
                    parts.append("- " + ", ".join(f"{k}: {v}" for k, v in g.items()))
                parts += ["", f"Consulta: {data.get('url_consulta')}"]
                return "\n".join(parts)
            features = data.get("features") or []
            parts = [
                (
                    f"{data['capa']} ({data.get('titulo')}) — {data['features_devueltas']} "
                    f"feature(s) de {data.get('total_features_en_capa')} en "
                    + ("la zona" if data.get("zona") else "la capa")
                ),
            ]
            if data.get("filtro") and data["filtro"] != "1=1":
                parts.append(f"Filtro: {data['filtro']}")
            if data.get("zona"):
                parts.append(f"Zona: {data['zona']}")
            if data.get("nota_geometria"):
                parts.append(data["nota_geometria"])
            if data.get("aviso"):
                parts.append(f"⚠ {data['aviso']}")
            if data.get("hay_mas"):
                siguiente = data["offset"] + data["features_devueltas"]
                parts.append(f"Hay más filas: repite con offset={siguiente}.")
            parts.append("")
            if not features:
                parts.append("Sin features devueltas.")
            for f in features:
                figura = f.get("geometry")
                tipo = figura["type"] if figura else f.get("tipo_geometria")
                parts.append(f"- {f.get('id')} [{tipo}]")
                for k, v in (f.get("propiedades") or f.get("properties") or {}).items():
                    parts.append(f"    {k}: {v}")
                if figura:
                    parts.append(f"    geometry: {json.dumps(figura, separators=(',', ':'))}")
            parts += ["", f"Consulta: {data.get('url_consulta')}"]
            return "\n".join(parts)

        return render_structured(result, format, text_builder=to_text)
