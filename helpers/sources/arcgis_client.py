"""ArcGIS REST client: the electricity-sector layers of ARCONEL and CELEC, the
Ministry of Health's and those of four municipalities. Documented in docs/RESEARCH.md § ARCONEL — servicios ArcGIS REST públicos
and § CELEC EP — sin niveles de embalse, pero ArcGIS abierto (Trigésimo
quinta pasada, re-checked 2026-10-26).

Both publish anonymous FeatureServer `/query` endpoints (maxRecordCount
2000). The layer list is curated rather than discovered:

- ARCONEL's Esri-cloud copies on `services3.arcgis.com` (org
  5Gdbxgyani9QGxyU): the distributor energy balance (1999-2024),
  billing/collection/subsidies/customers (1999-2025), 355 plants,
  transmission lines, substations and service areas.
- ARCONEL's own server (`geoportal.arconel.gob.ec:6443/.../ServDashboards`),
  down on 2026-10-26 and back on 2026-11-04: per-plant monthly production
  and fuel consumption (220k rows each, 1999-Aug 2026, May-Dec 2024
  missing at the source), public-lighting luminaires, the 730-plant SISDAT
  register, distribution substations and subtransmission lines. The
  HISTORICO tables (FeatureServer/1) are used: layer 0 has the same schema
  with fewer pre-2018 plants. Its billing and loss layers
  (DISTRIBUCION_TRANSACCIONES, RESUMEN_FACTURACION) answer every /query
  with 400, so the cloud copies above stay. Text there is clean UTF-8.
- CELEC's portal (`portalarcgis.celec.gob.ec/server/rest/services/Hosted`)
  lists ~55 services, most of them Survey123 forms and their `_results`
  (personal data), land parcels and orthophotos. Only the generation plants
  and the transmission network (SNT_03_2025) are listed, on purpose.
- The Municipality of Guayaquil's ArcGIS Online organisation
  (`services7.arcgis.com`, org NWWHhu45fOJtCgG3) lists 331 public services
  (checked 2026-11-29). Only 15 layers are listed here: parish boundaries,
  land use and land classification, landslide, flood, wildfire and seismic
  hazard, health and education facilities, fire stations, municipal markets
  and the urban road network, each read after checking its fields. A layer is
  reachable only by its key in this list, so the rest of the organisation is
  not: on purpose that includes `PROPIETARIOS_PREDIOS_URBANOS` (owners of urban
  plots), `Deudas_Predios_gdb` (plot debts), the camera layers
  (`PARQUES_VIDEO_VIGILANCIA` and others), the Survey123 forms and their
  results, and `PUNTOS_WIFI`, whose `LOGIN` field looks like an editor's user
  name. Text is clean UTF-8 there.
- Quito, Ambato and Riobamba: see helpers/sources/arcgis_municipios.py.

Text attributes on the ARCONEL cloud layers are double-encoded in places
("CNEL-BolÃ­var"); they are repaired when the latin-1 round trip yields
valid UTF-8, and a filter on them matches both spellings
(_expand_filter). Date fields (epoch milliseconds) come back as ISO dates.
"""

from __future__ import annotations

import json
import logging
import re
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import urlencode, urlsplit

import httpx

from helpers.cache import TtlCache
from helpers.csv_reader import download_bytes
from helpers.format_out import cap_rows
from helpers.logging import MAIN_LOGGER_NAME
from helpers.sources import arcgis_municipios
from helpers.text_match import matches_all_words
from helpers.text_utils import strip_accents as _strip
from helpers.zona_geo import Zona

logger = logging.getLogger(MAIN_LOGGER_NAME)

MAX_FEATURE_COUNT = 500
_DEFAULT_FEATURE_COUNT = 5
# Half the ceiling of any response: a full-resolution service area can weigh over 4 MB.
MAX_GEOMETRIA_BYTES = 100_000
_METROS_POR_GRADO = 111_320

_ARCONEL = "https://services3.arcgis.com/5Gdbxgyani9QGxyU/arcgis/rest/services"
_ARCONEL_GEO = "https://geoportal.arconel.gob.ec:6443/arcgis/rest/services/ServDashboards"
_CELEC = "https://portalarcgis.celec.gob.ec/server/rest/services/Hosted"

_MSP = "https://services7.arcgis.com/mrexCE3lvn5U08zq/arcgis/rest/services"
_GYE = "https://services7.arcgis.com/NWWHhu45fOJtCgG3/arcgis/rest/services"

_CATALOGO: dict[str, list[dict[str, str]]] = {
    "arconel": [
        {
            "capa": "balance_energia",
            "titulo": "Balance de energía por distribuidora y mes (ene 1999-abr 2024)",
            "descripcion": (
                "Energía disponible, pérdidas técnicas y no técnicas, energía facturada "
                "(regulados/no regulados) y demanda máxima, en MWh, por empresa y mes "
                "(Anio, IdMes 1-12). Los campos *MV son el total móvil de 12 meses."
            ),
            "url": f"{_ARCONEL}/resumen_balance_energia/FeatureServer/0",
        },
        {
            "capa": "facturacion",
            "titulo": "Facturación, recaudación, subsidios y clientes (1999-2025)",
            "descripcion": (
                "Por distribuidora, mes, grupo de consumo (residencial, comercial, "
                "industrial...) y tipo de cliente: clientes, MWh y USD facturados, "
                "recaudación, subsidios y consumo promedio (Anio, IdMes 1-12). Los "
                "campos *MV son el total móvil de 12 meses."
            ),
            "url": f"{_ARCONEL}/resumen_facturacion/FeatureServer/0",
        },
        {
            "capa": "centrales",
            "titulo": "Centrales de generación (355)",
            "descripcion": (
                "Empresa, tipo de central y de energía, sistema (SNI/aislado), "
                "provincia/cantón/parroquia, potencia nominal y efectiva, inicio."
            ),
            "url": f"{_ARCONEL}/CENTRALES/FeatureServer/0",
        },
        {
            "capa": "lineas_transmision",
            "titulo": "Líneas de transmisión (604)",
            "descripcion": "Empresa, subestaciones de origen/destino, voltaje, longitud, capacidad.",
            "url": f"{_ARCONEL}/LINEAS1/FeatureServer/0",
        },
        {
            "capa": "subestaciones",
            "titulo": "Subestaciones (1.381)",
            "descripcion": "Empresa, tipo, voltajes, potencia de transformación, ubicación.",
            "url": f"{_ARCONEL}/SUBESTACIONES/FeatureServer/0",
        },
        {
            "capa": "areas_servicio",
            "titulo": "Áreas de prestación del servicio eléctrico (20)",
            "descripcion": "Área de concesión de cada distribuidora (polígonos).",
            "url": (
                f"{_ARCONEL}/%C3%81reas_de_Prestaci%C3%B3n_de_Servicio_El%C3%A9ctrico"
                "/FeatureServer/0"
            ),
        },
        {
            "capa": "produccion_centrales",
            "titulo": (
                "Producción mensual de energía por central (220.121 filas, "
                "ene 1999-ago 2026; la fuente no tiene may-dic 2024)"
            ),
            "descripcion": (
                "IdCentral, NombreCentral, AnioProduccion (no Anio), IdMes 1-12, "
                "EnergiaBruta y EnergiaNeta (MWh), Provincia, TipoEnergia "
                "(Renovable/No Renovable), TipoCentral (Hidráulica, Térmica...). "
                "Muchas filas en cero. Para totales usa sumar/agrupar."
            ),
            "url": f"{_ARCONEL_GEO}/CENTRALES_PRODUCCION/FeatureServer/1",
        },
        {
            "capa": "combustibles_centrales",
            "titulo": (
                "Consumo mensual de combustibles por central (220.121 filas, "
                "ene 1999-ago 2026; la fuente no tiene may-dic 2024)"
            ),
            "descripcion": (
                "IdCentral, NombreCentral, Anio, IdMes 1-12; cantidad y TEP "
                "(toneladas equivalentes de petróleo) por combustible: FuelOil, "
                "Diesel2, Nafta, GasNatural, Crudo, Residuo, Bagazo, GLP, Biogas; "
                "TotalTEP; Provincia, TipoEnergia, TipoCentral."
            ),
            "url": f"{_ARCONEL_GEO}/CENTRALES_COMBUSTIBLES/FeatureServer/1",
        },
        {
            "capa": "alumbrado_publico",
            "titulo": (
                "Alumbrado público: luminarias por empresa, provincia y tipo "
                "(52.837 filas, 1999-2026)"
            ),
            "descripcion": (
                "IdEmpresa e IdProvincia (códigos, sin nombres), Anio, IdMes 1-12, "
                "Tipo (Na, Hg, Led, Refl, Incan, Fl, Hm, Sem, Mixta, Orn, In, "
                "Otras), NumeroLuminarias, PotenciaLuminarias (kW). Denso desde "
                "2009; antes, pocas filas por año."
            ),
            "url": f"{_ARCONEL_GEO}/LUMINARIAS/FeatureServer/2",
        },
        {
            "capa": "centrales_sisdat",
            "titulo": "Catastro de centrales de generación del SISDAT (730)",
            "descripcion": (
                "IdCentral, NombreCentral, NombreEmpresa, TipoEmpresa, TipoCentral, "
                "Sistema (S.N.I./aislado), TipoEnergia, provincia/cantón/parroquia, "
                "FechaInicioOperacion, potencia nominal y efectiva (MW). Tabla de "
                "referencia de IdCentral para produccion_centrales."
            ),
            "url": f"{_ARCONEL_GEO}/CENTRALES/FeatureServer/0",
        },
        {
            "capa": "subestaciones_distribucion",
            "titulo": "Subestaciones de distribución (568)",
            "descripcion": (
                "Nombre, TipoSubestacion, Provincia, capacidadMaxima (MVA), NombreEmpresa."
            ),
            "url": f"{_ARCONEL_GEO}/DISTRIBUCION_INFRAESTRUCTURA/FeatureServer/0",
        },
        {
            "capa": "lineas_subtransmision",
            "titulo": "Líneas de subtransmisión de las distribuidoras (428)",
            "descripcion": (
                "Descripcion, SubestacionSalida/Llegada, Topologia, Voltaje (kV), "
                "Longitud_km, NumeroCircuitos, NombreEmpresa."
            ),
            "url": f"{_ARCONEL_GEO}/DISTRIBUCION_INFRAESTRUCTURA/FeatureServer/1",
        },
    ],
    "celec": [
        {
            "capa": "centrales",
            "titulo": "Centrales de generación de CELEC EP (40)",
            "descripcion": (
                "Unidad de negocio, tipo de generación, capacidad instalada, potencia "
                "efectiva, unidades, nivel de tensión y códigos DPA de ubicación."
            ),
            "url": f"{_CELEC}/CENTRAL_GENERACION/FeatureServer/0",
        },
        *(
            {
                "capa": f"snt_{nombre.lower()}",
                "titulo": f"Red de transmisión SNT (marzo 2025): {titulo}",
                "descripcion": "Capa del Sistema Nacional de Transmisión de CELEC Transelectric.",
                "url": f"{_CELEC}/SNT_03_2025/FeatureServer/{layer_id}",
            }
            for layer_id, nombre, titulo in (
                (0, "ESTRUCTURA", "estructuras"),
                (5, "LINEA_TRANSMISION", "líneas de transmisión"),
                (7, "SUBESTACION", "subestaciones"),
                (8, "ZONA_OPERATIVA", "zonas operativas"),
            )
        ),
    ],
    # MSP's own ArcGIS Online organization (owner mps_unfpa, 204 public
    # items, checked 2026-11-07): the health-network register and the
    # indicator layers behind its dashboards. All answer group-by statistics.
    "msp": [
        {
            "capa": "establecimientos_rpis",
            "titulo": "Red Pública Integral de Salud: establecimientos (6.411)",
            "descripcion": (
                "Establecimientos del MSP, IESS, Fuerzas Armadas, Policía y GAD con nivel, "
                "tipología, servicios, conectividad y tiempo al hospital de referencia "
                "(71 campos, edición 2026)."
            ),
            "url": f"{_MSP}/rpis_202501_p/FeatureServer/0",
        },
        {
            "capa": "establecimientos_msp",
            "titulo": "Establecimientos del MSP al 16-09-2026 (2.077)",
            "descripcion": "Código, nombre, dirección, provincia/cantón/parroquia, nivel, tipología y estado.",
            "url": f"{_MSP}/est_msp_16092026/FeatureServer/0",
        },
        {
            "capa": "indicadores_ssr",
            "titulo": "Indicadores de salud sexual y reproductiva por cantón (71.617 filas)",
            "descripcion": (
                "18 indicadores por cantón, año (2018-2026) y rango etario: control prenatal, "
                "partos en adolescentes, planificación familiar, abortos, violencia sexual. "
                "Campos: prov, canton, año, rango_etar, indicador1, valor."
            ),
            "url": f"{_MSP}/capa_indicadores_p/FeatureServer/6",
        },
        {
            "capa": "atenciones",
            "titulo": "Atenciones por establecimiento y año (2019 en adelante)",
            "descripcion": "Campos: PRV_DESCRI, CAN_DESCRI, UNI_NOMBRE, NIVEL_DESC, aten, AÑO.",
            "url": f"{_MSP}/ATENCIONES_COMPLETO_F/FeatureServer/0",
        },
        {
            "capa": "egresos_hospitalarios",
            "titulo": "Egresos hospitalarios por establecimiento y año (2019 en adelante)",
            "descripcion": "Campos: UNICÓDIGO, PROV, AÑO, EGRESOS.",
            "url": f"{_MSP}/EGRESOS_COMPLETA_F/FeatureServer/0",
        },
        {
            "capa": "fecundidad",
            "titulo": "Fecundidad: mujeres en edad fértil y nacidos vivos por provincia",
            "descripcion": "Campos: PROVINCIA, AÑO, RANGO_ETARIO, MEF, NV.",
            "url": f"{_MSP}/FEC_indicadoresv2/FeatureServer/0",
        },
        {
            "capa": "vacunacion_covid_cantonal",
            "titulo": "Vacunación COVID-19 por cantón (diciembre 2022)",
            "descripcion": "Cobertura por cantón y dosis; corte único.",
            "url": f"{_MSP}/VACUNACION_CANT_061222/FeatureServer/0",
        },
        {
            "capa": "areas_eais",
            "titulo": "Áreas de cobertura de los Equipos de Atención Integral en Salud (1.918)",
            "descripcion": "Polígonos de cobertura por establecimiento.",
            "url": f"{_MSP}/es_area_eais/FeatureServer/0",
        },
        {
            "capa": "categorizacion_distritos",
            "titulo": "Categorización de distritos de salud (129)",
            "descripcion": "Polígonos distritales con su categoría.",
            "url": f"{_MSP}/categorizacion115_gdb/FeatureServer/0",
        },
    ],
    "guayaquil": [
        {
            "capa": "parroquias_urbanas",
            "titulo": "Límites de las parroquias urbanas de Guayaquil (16)",
            "descripcion": "Polígono y nombre (`Nam`) de cada parroquia urbana.",
            "url": f"{_GYE}/LIMITE_PARROQUIAS_URBANAS/FeatureServer/0",
        },
        {
            "capa": "uso_suelo_urbano",
            "titulo": "Uso de suelo de la cabecera cantonal (2.666 polígonos)",
            "descripcion": "Zona (`ZONAS`), uso (`USO`) y área en ha y m² de cada polígono.",
            "url": f"{_GYE}/Usos_de_suelo_cant%C3%B3n_Guayaquil/FeatureServer/0",
        },
        {
            "capa": "uso_suelo_rural",
            "titulo": "Uso de suelo rural del cantón (3.037 polígonos)",
            "descripcion": (
                "Zona, subzona, parroquia, uso general y específico, norma y área de cada polígono."
            ),
            "url": f"{_GYE}/Usos_de_suelo_cant%C3%B3n_Guayaquil/FeatureServer/1",
        },
        {
            "capa": "uso_suelo_cabeceras_parroquiales",
            "titulo": "Uso de suelo de las cabeceras parroquiales rurales (214 polígonos)",
            "descripcion": "Zona, subzona, parroquia, uso de suelo, norma y área.",
            "url": f"{_GYE}/Usos_de_suelo_cant%C3%B3n_Guayaquil/FeatureServer/2",
        },
        {
            "capa": "clasificacion_suelo_urbano",
            "titulo": "Clasificación y subclasificación del suelo urbano (2021, 18 polígonos)",
            "descripcion": "Clasificación, subclasificación, parroquia y área en ha y m².",
            "url": f"{_GYE}/CLASIFICACION_DEL_SUELO_URBANO_TOTAL_22_7_2021/FeatureServer/0",
        },
        {
            "capa": "susceptibilidad_deslizamientos",
            "titulo": "Susceptibilidad a deslizamientos (25.100 polígonos)",
            "descripcion": "Clase de susceptibilidad (`Susceptibi`), fuente y área.",
            "url": f"{_GYE}/Deslizamientos_GYE/FeatureServer/20",
        },
        {
            "capa": "eventos_inundacion",
            "titulo": "Eventos de inundación registrados (291 puntos)",
            "descripcion": (
                "Provincia, cantón, parroquia y comunidad con códigos, evento, causa, "
                "categoría, fecha y coordenadas."
            ),
            "url": f"{_GYE}/Eventos_de_Inundacines/FeatureServer/0",
        },
        {
            "capa": "puntos_inundacion_basura",
            "titulo": "Puntos vulnerables a inundación por acumulación de basura (2025, 101)",
            "descripcion": "Nombre, descripción, dirección y coordenadas de cada punto.",
            "url": (
                f"{_GYE}/Puntos_vulnerables_a_inundaciones_por_acumulacion_de_basura_2025"
                "/FeatureServer/1"
            ),
        },
        {
            "capa": "amenaza_incendios_forestales",
            "titulo": "Amenaza de incendios forestales (511 polígonos)",
            "descripcion": "Clase de amenaza (`Clase`, `gridcode`) por polígono.",
            "url": f"{_GYE}/Amenazas_Incendios_Forestales/FeatureServer/0",
        },
        {
            "capa": "aceleracion_suelo_pga",
            "titulo": "Aceleración máxima del suelo (PGA) y zonas geotécnicas (31 polígonos)",
            "descripcion": (
                "PGA, aceleración espectral media, peligrosidad, zona geotécnica, isoperíodo "
                "y parámetros del espectro (Te, To, Ts)."
            ),
            "url": f"{_GYE}/Aceleraci%C3%B3n_M%C3%A1xima_del_Suelo_PGA/FeatureServer/0",
        },
        {
            "capa": "equipamientos_salud",
            "titulo": "Equipamientos de salud del plan de uso de suelo (18 puntos)",
            "descripcion": (
                "Denominación, categoría, tipología, camas, gestor, sector, cooperativa y "
                "parroquia."
            ),
            "url": f"{_GYE}/Equipamientos_Salud/FeatureServer/0",
        },
        {
            "capa": "equipamientos_educativos",
            "titulo": "Equipamientos educativos (1.582 puntos)",
            "descripcion": (
                "Denominación, sostenimiento, jornada, nivel, categoría, tipología, "
                "dirección, sector y parroquia."
            ),
            "url": f"{_GYE}/Equipamientos_Educativos/FeatureServer/0",
        },
        {
            "capa": "cuarteles_bomberos",
            "titulo": "Cuarteles de bomberos (46)",
            "descripcion": (
                "Nombre, dirección, capacidad, tenencia y equipamiento: carros, tanqueros, "
                "botes, unidades de rescate, escaleras, motobombas."
            ),
            "url": f"{_GYE}/Cuarteles_de_Bomberos/FeatureServer/0",
        },
        {
            "capa": "mercados_municipales",
            "titulo": "Red de mercados municipales (40)",
            "descripcion": "Denominación, tipo, gestor, sector, cooperativa y parroquia.",
            "url": f"{_GYE}/RedMercadosMunicipales/FeatureServer/0",
        },
        {
            "capa": "estructura_vial_urbana",
            "titulo": "Estructura vial del área urbana (441 tramos, editada en 2018)",
            "descripcion": "Tipo de vía (`TIPO_VIA`) y longitud de cada tramo.",
            "url": f"{_GYE}/Estructura_vial_%C3%A1rea_urbana/FeatureServer/0",
        },
    ],
    **arcgis_municipios.CATALOGO,
}

_SOURCES = {
    "arconel": (
        "ARCONEL — servicios ArcGIS del SISDAT (services3.arcgis.com y geoportal.arconel.gob.ec)"
    ),
    "celec": "CELEC EP — portal ArcGIS (portalarcgis.celec.gob.ec)",
    "msp": "Ministerio de Salud Pública — ArcGIS Online (services7.arcgis.com)",
    "guayaquil": "Municipio de Guayaquil — ArcGIS Online (services7.arcgis.com)",
    **arcgis_municipios.SOURCES,
}

# Layer metadata (fields, geometry type) only changes with a republish.
_meta_cache = TtlCache(ttl_seconds=86400.0, max_entries=128)


def _fix_text(value: Any) -> Any:
    """Undo UTF-8 read as latin-1 ("BolÃ­var" -> "Bolívar") when the round
    trip is clean; anything else is returned unchanged."""
    if not isinstance(value, str) or ("Ã" not in value and "Â" not in value):
        return value
    try:
        return value.encode("latin-1").decode("utf-8")
    except (UnicodeEncodeError, UnicodeDecodeError):
        return value


# A SQL text literal ('' is a quote inside it), taken whole or not at all.
_LITERAL = r"(?>N?'(?:[^']|'')*')"
_TEXT_TEST_RE = re.compile(
    rf"\bIN\s*\((?P<lista>\s*{_LITERAL}(?:\s*,\s*{_LITERAL})*)\s*\)"
    rf"|(?P<op><>|!=|(?<![<>!])=)\s*(?P<valor>{_LITERAL})"
    rf"|(?<![\w.])(?P<campo>(?!NOT\b)[\w.]+)\s+(?P<no>NOT\s+)?LIKE\s*(?P<patron>{_LITERAL})(?!\s*ESCAPE)"
    rf"|(?P<otro>{_LITERAL})",
    re.IGNORECASE,
)


def _double_encoded(literal: str) -> str:
    """The literal as the ARCONEL cloud stores it: UTF-8 read as latin-1."""
    return literal.encode("utf-8").decode("latin-1")


def _expand_filter(where: str) -> tuple[str, bool]:
    """Make each accented literal of a filter match its double-encoded form too.

    Rows are shown repaired, so without this a name copied from a result
    matches nothing. Returns the filter and whether some accented literal is
    in an expression this does not rewrite (BETWEEN, `>`, functions in LIKE).
    """
    sin_ampliar = False

    def ampliar(m: re.Match[str]) -> str:
        nonlocal sin_ampliar
        texto = m.group(0)
        if texto.isascii():
            return texto
        if m["lista"]:
            valores = re.findall(_LITERAL, m["lista"])
            extra = [_double_encoded(v) for v in valores if not v.isascii()]
            return f"IN ({', '.join([*valores, *extra])})"
        if m["valor"]:
            negado = "" if m["op"] == "=" else "NOT "
            return f" {negado}IN ({m['valor']}, {_double_encoded(m['valor'])})"
        if m["patron"] and m["patron"].isascii():
            return texto
        if m["patron"]:
            no, union = ("NOT ", "AND") if m["no"] else ("", "OR")
            pruebas = [
                f"{m['campo']} {no}LIKE {p}" for p in (m["patron"], _double_encoded(m["patron"]))
            ]
            return f"({f' {union} '.join(pruebas)})"
        sin_ampliar = True
        return texto

    return _TEXT_TEST_RE.sub(ampliar, where), sin_ampliar


_AVISO_FILTRO = (
    "Esta capa guarda parte de sus textos con la codificación dañada y aquí se muestran "
    "reparados. El filtro compara un texto con tildes de una forma que no se pudo adaptar y "
    "puede dejar filas fuera: usa =, IN o LIKE sobre el campo, o un patrón sin la letra con "
    "tilde (CNEL-Bol%)."
)


def _fix_date(value: Any) -> Any:
    """Epoch milliseconds to an ISO date; plants opened before 1970 are negative."""
    if isinstance(value, bool) or not isinstance(value, int | float):
        return value
    try:
        # Added to the epoch because fromtimestamp rejects negatives on some systems.
        return (datetime(1970, 1, 1, tzinfo=UTC) + timedelta(milliseconds=value)).date().isoformat()
    except OverflowError:
        return value


def _entry(fuente: str, capa: str) -> dict[str, str]:
    catalogo = _CATALOGO.get(fuente)
    if catalogo is None:
        raise ValueError(f"Fuente '{fuente}' sin capas ArcGIS. Válidas: {', '.join(_CATALOGO)}")
    entry = next((e for e in catalogo if e["capa"] == capa), None)
    if entry is None:
        raise ValueError(
            f"Capa '{capa}' no reconocida en {fuente}. Válidas: "
            f"{', '.join(e['capa'] for e in catalogo)}"
        )
    return entry


async def _get_json(url: str) -> dict[str, Any]:
    try:
        raw, truncated = await download_bytes(url)
    except httpx.HTTPError as e:
        # A connect timeout stringifies to "", which left the tool error
        # empty. ARCONEL's own server (port 6443) goes down for days at a
        # time (2026-10-26, 2026-11-04 afternoon).
        host = urlsplit(url).netloc
        raise ValueError(
            f"{host} no respondió ({type(e).__name__}); el servidor puede estar caído, "
            "reintenta luego."
        ) from e
    if truncated:
        raise ValueError(
            "La respuesta de ArcGIS superó el límite de descarga; reduce count o, con "
            "geometria, usa simplificar_m."
        )
    payload = json.loads(raw.decode("utf-8", errors="replace"))

    # ArcGIS reports errors as HTTP 200 with an "error" object.
    if isinstance(payload, dict) and payload.get("error"):
        error = payload["error"]
        detalle = "; ".join(error.get("details") or [])
        raise ValueError(f"ArcGIS respondió {error.get('code')}: {error.get('message')} {detalle}")
    return payload


async def _layer_meta(url: str) -> dict[str, Any]:
    cached = _meta_cache.get(url)
    if cached is not None:
        return cached
    meta = await _get_json(f"{url}?f=json")
    _meta_cache.set(url, meta)
    return meta


async def search_capas(fuente: str, query: str = "") -> dict[str, Any]:
    """List one source's curated layers, optionally filtered by free text."""
    catalogo = _CATALOGO.get(fuente)
    if catalogo is None:
        raise ValueError(f"Fuente '{fuente}' sin capas ArcGIS. Válidas: {', '.join(_CATALOGO)}")
    q = _strip(query)
    matched = [
        {**e, "tipo_servicio": "ArcGIS REST"}
        for e in catalogo
        if not q
        or q in _strip(f"{e['capa']} {e['titulo']} {e['descripcion']}")
        or matches_all_words(query, e["capa"], e["titulo"], e["descripcion"])
    ]
    return {
        "total": len(matched),
        "total_en_catalogo": len(catalogo),
        "source": _SOURCES[fuente],
        "capas": matched,
    }


def _field_list(value: str, campos: dict[str, dict[str, Any]], what: str) -> list[str]:
    """Split a comma list of field names and check each against the layer
    (case-insensitive), so only real field names reach the query."""
    by_lower = {name.lower(): name for name in campos}
    names = []
    for raw in value.split(","):
        raw = raw.strip()
        if not raw:
            continue
        name = by_lower.get(raw.lower())
        if name is None:
            raise ValueError(
                f"Campo '{raw}' en {what} no existe en la capa. Campos: {', '.join(campos)}"
            )
        names.append(name)
    return names


_NOTA_ZONA = (
    "La suma cuenta completo cada elemento que toca la zona, sin recortarlo: una superficie "
    "o longitud puede exceder la de la zona."
)

_NUMERIC_TYPES = {
    "esriFieldTypeInteger",
    "esriFieldTypeSmallInteger",
    "esriFieldTypeBigInteger",
    "esriFieldTypeDouble",
    "esriFieldTypeSingle",
}


# ArcGIS Online answers 404 to a URL over about 2,000 characters.
_IDS_PER_URL = 200


def _date_fields(meta: dict[str, Any]) -> set[str]:
    return {f["name"] for f in meta.get("fields") or [] if f.get("type") == "esriFieldTypeDate"}


async def _get_statistics(
    entry: dict[str, str],
    meta: dict[str, Any],
    filtro: str,
    where: str,
    aviso_filtro: str,
    agrupar: str,
    sumar: str,
    capped: int,
    offset: int,
    zona: Zona | None,
) -> dict[str, Any]:
    """Server-side sums grouped by fields (outStatistics), so a total over
    220k rows is one request instead of hundreds of pages.

    The server returns at most maxRecordCount groups (2,000) and flags the
    rest with exceededTransferLimit. The number of groups is then unknown:
    `total_grupos` is None and later groups are asked for by offset.
    """
    campos = {f["name"]: f for f in meta.get("fields") or []}
    sumas = _field_list(sumar, campos, "sumar")
    grupos = _field_list(agrupar, campos, "agrupar")
    if not sumas and not grupos:
        raise ValueError("Indica al menos un campo en `sumar` o en `agrupar`.")
    no_numericos = [c for c in sumas if campos[c].get("type") not in _NUMERIC_TYPES]
    if no_numericos:
        raise ValueError(f"Campos no numéricos en sumar: {', '.join(no_numericos)}")

    estadisticas = [
        {"statisticType": "sum", "onStatisticField": c, "outStatisticFieldName": f"suma_{c}"}
        for c in sumas
    ]
    # COUNT skips nulls, so rows are counted on the object id, never null.
    oid = next((c for c, f in campos.items() if f.get("type") == "esriFieldTypeOID"), None)
    estadisticas.append(
        {
            "statisticType": "count",
            "onStatisticField": oid or (sumas or grupos)[0],
            "outStatisticFieldName": "filas",
        }
    )
    params: dict[str, Any] = {
        "where": where,
        "f": "json",
        "outStatistics": json.dumps(estadisticas),
        **(zona.arcgis_params() if zona else {}),
    }
    if grupos:
        params["groupByFieldsForStatistics"] = ",".join(grupos)
        params["orderByFields"] = ",".join(grupos)
    url = f"{entry['url']}/query?{urlencode(params)}"
    payload = await _get_json(url)
    cortado = bool(payload.get("exceededTransferLimit"))
    recibidos = len(payload.get("features") or [])
    atributos = [f.get("attributes") or {} for f in payload.get("features") or []]
    if not cortado or offset + capped <= recibidos:
        pagina = atributos[offset : offset + capped]
        hay_mas = cortado or offset + len(pagina) < recibidos
    else:
        avanzadas = meta.get("advancedQueryCapabilities") or {}
        if not avanzadas.get("supportsPaginationOnAggregatedQueries"):
            raise ValueError(
                f"La consulta da más de {recibidos} grupos y este servidor no entrega el resto; "
                "acota con `filtro` o agrupa por menos campos."
            )
        params.update({"resultOffset": offset, "resultRecordCount": capped})
        url = f"{entry['url']}/query?{urlencode(params)}"
        payload = await _get_json(url)
        pagina = [f.get("attributes") or {} for f in payload.get("features") or []]
        hay_mas = bool(payload.get("exceededTransferLimit"))
    fechas = _date_fields(meta)
    pagina = [
        {k: _fix_date(v) if k in fechas else _fix_text(v) for k, v in fila.items()}
        for fila in pagina
    ]
    avisos = [aviso_filtro] if aviso_filtro else []
    if cortado:
        avisos.append(
            f"La fuente entrega {recibidos} grupos por consulta y hay más: el total de "
            "grupos no se conoce y sumar solo los devueltos no da el total general. "
            "Sigue con `offset` mientras `hay_mas` sea true, o agrupa por menos campos."
        )
    return {
        "capa": entry["capa"],
        "titulo": entry["titulo"],
        "filtro": filtro,
        **({"zona": zona.describe(), "nota_zona": _NOTA_ZONA} if zona else {}),
        "agrupar": grupos,
        "sumar": sumas,
        "offset": offset,
        "total_grupos": None if cortado else recibidos,
        "grupos_devueltos": len(pagina),
        "hay_mas": hay_mas,
        "grupos": pagina,
        **({"aviso": " ".join(avisos)} if avisos else {}),
        "url_consulta": url,
    }


def _geojson_params(meta: dict[str, Any], capa: str, simplificar_m: float) -> dict[str, Any]:
    """Query parameters for shapes in WGS84; the server does the simplifying."""
    if not meta.get("geometryType"):
        raise ValueError(f"La capa '{capa}' es una tabla sin geometría: `geometria` no aplica.")
    if "geojson" not in (meta.get("supportedQueryFormats") or "").lower():
        raise ValueError(f"El servidor de la capa '{capa}' no entrega GeoJSON.")
    params: dict[str, Any] = {"f": "geojson", "outSR": "4326", "geometryPrecision": 6}
    if simplificar_m:
        # The tolerance is in the units of outSR, degrees here.
        params["maxAllowableOffset"] = f"{simplificar_m / _METROS_POR_GRADO:.8f}"
    return params


def _feature_collection(
    result: dict[str, Any], simplificar_m: float, zona: Zona | None
) -> dict[str, Any]:
    """The result as a GeoJSON FeatureCollection, cut to MAX_GEOMETRIA_BYTES."""
    features = result["features"]
    peso = len(json.dumps(features[0], ensure_ascii=False).encode()) if features else 0
    if peso > MAX_GEOMETRIA_BYTES:
        raise ValueError(
            f"El elemento {features[0]['id']} pesa {peso // 1000} KB y el tope por respuesta es "
            f"{MAX_GEOMETRIA_BYTES // 1000} KB; pide las figuras con una tolerancia mayor en "
            "simplificar_m (metros, ej. 100 o 1000)."
        )
    capped = cap_rows({"type": "FeatureCollection", **result}, "features", MAX_GEOMETRIA_BYTES)
    n = len(capped["features"])
    if n < len(features):
        capped |= {"features_devueltas": n, "hay_mas": True}
        capped["metadatos"]["truncado"]["como_pedir_el_resto"] = (
            f"seguir con offset={result['offset'] + n}, o usar simplificar_m para que quepan más"
        )
    nota = "GeoJSON en WGS84 (longitud, latitud), con 6 decimales. " + (
        f"Figuras simplificadas por el servidor con tolerancia de unos {simplificar_m:g} m: no "
        "sirven para medir áreas ni longitudes."
        if simplificar_m
        else "Figuras sin simplificar."
    )
    if zona:
        nota += " Van completas, sin recortar a la zona."
    sin_figura = sum(1 for f in capped["features"] if not f["geometry"])
    if sin_figura:
        nota += f" {sin_figura} elemento(s) vinieron sin figura (geometry null)."
    return {**capped, "nota_geometria": nota}


async def get_layer_features(
    fuente: str,
    capa: str,
    count: int = _DEFAULT_FEATURE_COUNT,
    filtro: str = "",
    offset: int = 0,
    agrupar: str = "",
    sumar: str = "",
    zona: Zona | None = None,
    geometria: bool = False,
    simplificar_m: float = 0,
) -> dict[str, Any]:
    """
    Query one curated layer's attributes, and its shapes with `geometria`.

    Args:
        fuente: A key of the catalog (arconel, celec, msp or a municipality).
        capa: A `capa` id from search_capas.
        count: Rows to return (1-500).
        filtro: An ArcGIS SQL where clause (e.g. "Anio = 2024 AND Empresa LIKE
            'CNEL%'"); empty means all rows. On ARCONEL's cloud layers an
            accented text also matches its damaged spelling (_expand_filter).
        offset: Rows to skip, for paging through a filtered result.
        agrupar: Comma-separated fields to group by; without `sumar`, each
            group is just counted (`filas`).
        sumar: Comma-separated numeric fields to sum server-side; the result
            then holds one row per group (`grupos`) instead of features.
        zona: Only features that intersect this box or circle.
        geometria: Return a GeoJSON FeatureCollection in WGS84 instead of
            attribute rows.
        simplificar_m: Tolerance in metres for the server to simplify shapes.
    """
    if simplificar_m < 0 or (simplificar_m and not geometria):
        raise ValueError("simplificar_m va en metros, mayor que 0 y junto con geometria=true.")
    if geometria and (agrupar or sumar):
        raise ValueError(
            "geometria no se combina con agrupar ni sumar: los grupos no traen figura."
        )
    entry = _entry(fuente, capa)
    meta = await _layer_meta(entry["url"])
    # On a table the server ignores the geometry and returns every row.
    if zona and not meta.get("geometryType"):
        raise ValueError(
            f"La capa '{capa}' es una tabla sin geometría: `zona` no aplica; usa `filtro`."
        )
    filtro = filtro.strip() or "1=1"
    where, sin_ampliar = (
        _expand_filter(filtro) if entry["url"].startswith(_ARCONEL) else (filtro, False)
    )
    aviso_filtro = _AVISO_FILTRO if sin_ampliar else ""
    if sumar or agrupar:
        return await _get_statistics(
            entry,
            meta,
            filtro,
            where,
            aviso_filtro,
            agrupar,
            sumar,
            max(1, min(count, MAX_FEATURE_COUNT)),
            max(0, offset),
            zona,
        )
    fechas = _date_fields(meta)
    capped = max(1, min(count, MAX_FEATURE_COUNT))

    base = {"where": where, "f": "json", **(zona.arcgis_params() if zona else {})}
    params: dict[str, Any] = {"outFields": "*", "f": "json"} | (
        _geojson_params(meta, capa, simplificar_m) if geometria else {"returnGeometry": "false"}
    )
    if zona:
        # Quito's server pages before it applies the radius: one row at a time
        # gave none of 8 stations, two at a time repeated one. The ids come
        # whole, so the page is cut here and asked for by id.
        found = await _get_json(
            f"{entry['url']}/query?{urlencode({**base, 'returnIdsOnly': 'true'})}"
        )
        if found.get("exceededTransferLimit"):
            raise ValueError("La zona tiene más objetos de los que el servidor lista; redúcela.")
        ids = sorted(found.get("objectIds") or [])
        total = len(ids)
        page = ids[max(0, offset) : max(0, offset) + capped]
        oid = found.get("objectIdFieldName") or meta.get("objectIdField") or "OBJECTID"
        params["orderByFields"] = oid
        # No URL for an empty page: an empty objectIds would return the whole layer.
        urls = [
            f"{entry['url']}/query?objectIds={','.join(map(str, page[i : i + _IDS_PER_URL]))}"
            f"&{urlencode(params)}"
            for i in range(0, len(page), _IDS_PER_URL)
        ]
    else:
        total = (
            await _get_json(
                f"{entry['url']}/query?{urlencode({**base, 'returnCountOnly': 'true'})}"
            )
        )["count"]
        params = {
            **base,
            **params,
            "resultOffset": max(0, offset),
            "resultRecordCount": capped,
        }
        urls = [f"{entry['url']}/query?{urlencode(params)}"]
    payloads = [await _get_json(url) for url in urls]

    features = []
    for feature in (f for payload in payloads for f in payload.get("features") or []):
        propiedades = {}
        atributos = feature.get("properties" if geometria else "attributes") or {}
        for key, value in atributos.items():
            if key in fechas:
                value = _fix_date(value)
            propiedades[key] = _fix_text(value)
        if geometria:
            features.append(
                {
                    "type": "Feature",
                    "id": feature.get("id"),
                    "geometry": feature.get("geometry"),
                    "properties": propiedades,
                }
            )
            continue
        features.append(
            {
                "id": propiedades.get(meta.get("objectIdField") or "OBJECTID"),
                "tipo_geometria": meta.get("geometryType"),
                "propiedades": propiedades,
            }
        )

    result = {
        "capa": capa,
        "titulo": entry["titulo"],
        "filtro": filtro,
        **({"aviso": aviso_filtro} if aviso_filtro else {}),
        **({"zona": zona.describe()} if zona else {}),
        "offset": max(0, offset),
        "total_features_en_capa": total,
        "features_devueltas": len(features),
        "hay_mas": any(p.get("exceededTransferLimit") for p in payloads)
        or max(0, offset) + len(features) < total,
        "campos": [f["name"] for f in meta.get("fields") or []],
        "features": features,
        "url_consulta": urls[0] if urls else f"{entry['url']}/query?{urlencode(base)}",
    }
    return _feature_collection(result, simplificar_m, zona) if geometria else result
