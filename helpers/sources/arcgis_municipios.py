"""Curated ArcGIS layers of the municipalities of Quito, Ambato and Riobamba.

Read by helpers/sources/arcgis_client.py; every service and its fields were
checked live on 2026-12-25. As with Guayaquil, only the layers listed here are
reachable.

- Quito: `geoquito.quito.gob.ec/server` (ArcGIS Enterprise 11.5), the server
  behind the municipality's "Tu Ciudad en Línea" viewers. Folders not meant for
  the public answer "Token Required". Left out although open: cadastre and
  parcel layers, CCTV boxes, municipal property, surveys, archaeological sites
  (exact points) and hazardous facilities (chlorine plants, pipelines).
- Ambato: ArcGIS Online org KATPZHwySt7LDkzQ (owner GAD_AMBATO, "Geoportal
  Ambato"). Left out: `Edificaciones_Patrimoniales` (owners' names),
  `CentrosAbasto`, `DonacionesService` and `AMBATO_SOLIDARIO` (people's ID
  numbers and phones), `Puntos_de_pgo_SIMERT` (mobile numbers),
  `Tabla_Resumen_Ambato_OP` (contractors and supervisors by name) and forms.
- Riobamba: ArcGIS Online org WR0heBS35BiLFAuA ("Geovisor Riobamba"), 774
  services, most of them Survey123 forms. Left out: forms and results, the
  cadastre, municipal parcels, impounded vehicles,
  `ACCIDENTES_TRANSITO_RIOBAMBA` (names and licence plates) and the health
  posts of the ENOS plan (mobile numbers).

Portoviejo's viewer host (sig.portoviejo.gob.ec) no longer resolves and
Cuenca's (ide.cuenca.gob.ec) answered 503.
"""

from __future__ import annotations

_UIO = "https://geoquito.quito.gob.ec/server/rest/services"
_UIO_REF = f"{_UIO}/web_reference_dmot"
_PUGS = f"{_UIO_REF}/plan_de_uso_y_gestion_del_suelo_2024/MapServer"
_AMB = "https://services9.arcgis.com/KATPZHwySt7LDkzQ/arcgis/rest/services"
_RIO = "https://services9.arcgis.com/WR0heBS35BiLFAuA/arcgis/rest/services"
_RIO_ENOS = f"{_RIO}/Zonas_Expuestas_Plan_ENOS_2026_WFL1/FeatureServer"


def _capa(capa: str, titulo: str, descripcion: str, url: str) -> dict[str, str]:
    return {"capa": capa, "titulo": titulo, "descripcion": descripcion, "url": url}


CATALOGO: dict[str, list[dict[str, str]]] = {
    "quito": [
        _capa(
            "administraciones_zonales",
            "Administraciones zonales del Distrito Metropolitano (10)",
            "Código (`cod_adm_zo`) y nombre (`adm_zonal`).",
            f"{_UIO_REF}/division_politica_administrativa/MapServer/1",
        ),
        _capa(
            "parroquias_rurales",
            "Parroquias rurales, límites del CONALI (33)",
            "Código DPA (`dpa_parroq`), nombre (`dpa_despar`) y administración zonal.",
            f"{_UIO_REF}/division_politica_administrativa/MapServer/0",
        ),
        _capa(
            "subclasificacion_suelo",
            "Subclasificación del suelo del PUGS 2024 (9 polígonos)",
            "Clase (`cod_clasif`, `clasifica`), subclase (`subclasif`) y hectáreas.",
            f"{_PUGS}/56",
        ),
        _capa(
            "uso_suelo",
            "Uso de suelo y edificabilidad del PUGS 2024 (8.218 polígonos)",
            (
                "Uso general y principal (`uso_gral`, `uso_prin`), tratamiento, edificabilidad "
                "básica y máxima (pisos, COS, lote mínimo) y hectáreas (`superf_ha`)."
            ),
            f"{_PUGS}/60",
        ),
        _capa(
            "susceptibilidad_movimientos_masa",
            "Susceptibilidad a movimientos en masa, PUGS 2024 (362.799 polígonos)",
            "Nivel (`nvl_dazmm`) y hectáreas (`superf_ha`). Usa sumar/agrupar o `zona`.",
            f"{_PUGS}/18",
        ),
        _capa(
            "susceptibilidad_inundaciones",
            "Susceptibilidad a inundaciones, PUGS 2024 (15.008 polígonos)",
            "Nivel (`nvl_dazin`), pendiente, suelo, eventos previos y hectáreas (`superf_ha`).",
            f"{_PUGS}/19",
        ),
        _capa(
            "amenaza_flujos_volcanicos",
            "Amenaza por flujos volcánicos, PUGS 2024 (14 polígonos)",
            "Tipo de flujo (`taz`), volcán (`nam`), escenario (`esc`), VEI y nivel (`nvl_dazvo`).",
            f"{_PUGS}/22",
        ),
        _capa(
            "amenaza_caida_ceniza",
            "Amenaza por caída de ceniza, PUGS 2024 (10 polígonos)",
            (
                "Volcán (`nam`), escenario (`esc`), VEI, rango de ceniza en mm (`cza_mm`), "
                "período de retorno y nivel (`nvl_az`)."
            ),
            f"{_PUGS}/23",
        ),
        _capa(
            "quebradas",
            "Quebradas vivas protegidas, PUGS 2024 (685 polígonos)",
            "Superficie en hectáreas (`superf_ha`) de cada quebrada; la fuente no da nombres.",
            f"{_PUGS}/14",
        ),
        _capa(
            "estaciones_metro",
            "Estaciones del Metro de Quito (15)",
            "Nombre (`nam`) y ubicación (`loc`).",
            f"{_PUGS}/46",
        ),
        _capa(
            "ciclovias",
            "Cicloinfraestructura (2023, 295 tramos)",
            "Vía, zona, tipología, sentido, estado y longitud en km (`long_km`).",
            f"{_UIO}/Hosted/Ciclov%C3%ADas/FeatureServer/15",
        ),
        _capa(
            "incendios_forestales",
            "Incendios forestales atendidos (4 jul-24 sep 2024, 304 puntos)",
            "Fecha (`fechaparte`), zona, parroquia, barrio, nivel y coordenadas.",
            f"{_UIO}/Hosted/incendios_forestales_dmq/FeatureServer/0",
        ),
        _capa(
            "cobertura_suelo",
            "Cobertura del suelo (2025, 16.452 polígonos)",
            "Clase de cobertura (`clase`) y año.",
            f"{_UIO}/Hosted/cobertura_suelo_a_2025/FeatureServer/0",
        ),
        _capa(
            "indicadores_censales_parroquia",
            "Indicadores del Censo 2022 por parroquia (65)",
            (
                "Población (`pobT`), viviendas (`num_v`), hogares (`total_hog`); pobreza por NBI: "
                "personas (`p_nbi`) y % (`pc_pnbi`), extrema (`pc_pxnbi`), hogares (`pc_hnbi`); "
                "% de 14-24 años que no estudia ni trabaja (`NINI`); % de 14 y más ocupada, "
                "desocupada y fuera de la fuerza de trabajo (`PCA_2`, `PCA_3`, `PCA_4`)."
            ),
            f"{_UIO}/web_service/s_nbi_porcentaje_personas_con_pobreza_por_nbi_2022/MapServer/2",
        ),
        _capa(
            "densidad_poblacion_sector",
            "Densidad de población por sector censal, Censo 2022 (7.221)",
            (
                "Parroquia, administración zonal, población (`pobT`), viviendas, hogares, "
                "área en km² y densidad en hab/km² (`DP`)."
            ),
            f"{_UIO_REF}/dimension_socioeconomica/MapServer/0",
        ),
        _capa(
            "unidades_educativas_municipales",
            "Unidades educativas municipales (20)",
            "Nombre (`nom_establ`), parroquia y administración zonal.",
            f"{_UIO_REF}/establecimientos_educativos/MapServer/2",
        ),
    ],
    "ambato": [
        _capa(
            "uso_suelo_urbano",
            "Uso de suelo urbano y normativa (5.175 polígonos, editada en 2021)",
            (
                "Plataforma, tratamiento, uso general (`USO_GENERA`) y específico (`USO_SUELO`), "
                "parroquia, altura, pisos, COS, lote mínimo y hectáreas (`Hectares`)."
            ),
            f"{_AMB}/_3_Usos_Suelo_Urbanos/FeatureServer/0",
        ),
        _capa(
            "vias",
            "Red vial (2.423 tramos)",
            "Nombre, tipo de vía y longitud.",
            f"{_AMB}/Ambato_vial/FeatureServer/0",
        ),
        _capa(
            "lineas_buses",
            "Líneas de buses urbanos (42 recorridos, editada en 2023)",
            "Línea, nombre del recorrido y orientación (ida o retorno).",
            f"{_AMB}/LINEAS_BUSES/FeatureServer/0",
        ),
        _capa(
            "paradas_buses",
            "Paradas de buses por línea (1.902, editada en 2022)",
            "Línea, parada y ubicación; una parada se repite por cada línea que la usa.",
            f"{_AMB}/DATOS_PARADAS/FeatureServer/0",
        ),
        _capa(
            "obras_publicas",
            "Obras y contratación pública por zona de intervención (874, editada en oct 2026)",
            (
                "Proyecto, obra, categoría, etapa, estado, parroquia, año, beneficiarios y montos. "
                "`ASIG_PRESU` y `MONT_EJECUTA` son del proyecto y se repiten en cada obra: para "
                "sumar usa `Asignación_presupuestaria` y `Monto_ejecutado`, que son por obra."
            ),
            f"{_AMB}/Zonas_Obras_Contratacion_Publica/FeatureServer/0",
        ),
        _capa(
            "monumentos",
            "Monumentos (81, editada en 2021)",
            "Nombre, tipo, ubicación, parroquia y estado de conservación.",
            f"{_AMB}/wmap_monumentos/FeatureServer/0",
        ),
        _capa(
            "proteccion_patrimonial",
            "Zonas de protección patrimonial (5, editada en 2021)",
            "Zona y tipo.",
            f"{_AMB}/Proteccion_Patrimonica/FeatureServer/0",
        ),
        _capa(
            "contenedores_especiales",
            "Contenedores para desechos especiales (33, editada en 2022)",
            "Lugar, ubicación, horario y tipo de desecho.",
            f"{_AMB}/CONTENEDORES_ESPECIALES/FeatureServer/0",
        ),
    ],
    "riobamba": [
        _capa(
            "parroquias",
            "Parroquias del cantón con población y viviendas (12)",
            "Nombre (`DPA_DESPAR`), `Población` y `Viviendas`; la fuente no dice de qué año.",
            f"{_RIO_ENOS}/42",
        ),
        _capa(
            "parroquias_urbanas",
            "Parroquias urbanas (5)",
            "Nombre y área.",
            f"{_RIO}/parroquias_urbanas/FeatureServer/0",
        ),
        _capa(
            "barrios",
            "Barrios urbanos con población y viviendas aproximadas (202)",
            "Barrio, uso general, `N_pobla` y `N_vivienda` (estimaciones con decimales).",
            f"{_RIO_ENOS}/22",
        ),
        _capa(
            "usos_suelo",
            "Usos del suelo por manzana (3.432 polígonos, editada en 2022)",
            "Uso (`Uso_suelo`), macrozona, zona de planeamiento y código de manzana.",
            f"{_RIO}/usos_suelo/FeatureServer/0",
        ),
        _capa(
            "equipamientos",
            "Normativa y equipamientos por manzana (3.355 polígonos, editada en 2022)",
            (
                "Uso, altura, tipo de vivienda y lote permitidos; `Equipamien` y `Nom_equi` solo "
                "en las manzanas con equipamiento."
            ),
            f"{_RIO}/equipamientos/FeatureServer/0",
        ),
        _capa(
            "tratamientos_urbanisticos",
            "Tratamientos urbanísticos por manzana (2.906 polígonos, editada en 2022)",
            "Barrio y tratamiento (`TRATA_URBA`).",
            f"{_RIO}/tratamientos_urbanisticos/FeatureServer/0",
        ),
        _capa(
            "valor_suelo_urbano",
            "Valor del suelo urbano por zona (2.956 polígonos, 2022)",
            "Valor mínimo y máximo (`Min_22`, `Max_22`; la capa no indica la unidad) y parroquia.",
            f"{_RIO}/VSUrbano/FeatureServer/1",
        ),
        _capa(
            "vialidad_urbana",
            "Vialidad urbana (342 tramos, editada en 2022)",
            "Jerarquía, transporte y longitud en metros.",
            f"{_RIO}/vialidad_urbana/FeatureServer/0",
        ),
        _capa(
            "riesgo_volcanico",
            "Riesgo volcánico (7 polígonos, editada en 2024)",
            "Nivel de riesgo (`RIESGO`).",
            f"{_RIO}/Riesgo_Volcanico/FeatureServer/0",
        ),
        _capa(
            "riesgo_sismico",
            "Riesgo sísmico (8 polígonos, editada en 2022)",
            "Nivel de riesgo (`RIESGO`).",
            f"{_RIO}/RasterT_SISMICO1/FeatureServer/0",
        ),
        _capa(
            "estaciones_aire",
            "Estaciones de monitoreo de calidad del aire (12)",
            "Nombre, dirección, parroquia, contaminantes que mide y tipo de muestreo; sin mediciones.",
            f"{_RIO}/Estaciones_de_Monitoreo_de_Aire/FeatureServer/0",
        ),
    ],
}

SOURCES = {
    "quito": "Municipio de Quito — ArcGIS de Tu Ciudad en Línea (geoquito.quito.gob.ec)",
    "ambato": "Municipalidad de Ambato — ArcGIS Online (services9.arcgis.com)",
    "riobamba": "Municipio de Riobamba — ArcGIS Online (services9.arcgis.com)",
}
