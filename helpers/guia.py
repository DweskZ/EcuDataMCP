"""Which tool holds which figure: a hand-kept guide for search_ecuador.

With a hundred tools, a question fails more often because the right one is never
called than because the data is missing (benchmarks/README.md). Each entry names
a topic in the words a person uses, the call that answers it and what to know
before quoting the number. Entries are ranked by the query words that start with
one of their keys (the whole word, for a key ending in a dot); a key shared by
several entries counts for less.
"""

from __future__ import annotations

import re
from collections import Counter

from helpers.geo_proxy import hidden_tools
from helpers.text_utils import strip_accents

# (topic, keys, call, note). Keys are accent-free word starts.
_GUIA: tuple[tuple[str, str, str, str], ...] = (
    (
        "Compras públicas de una institución: total, proveedores y procesos mayores",
        "compra contrat adjudic proveedor sercop licitacion proceso presupuest comprador",
        'get_resumen_compras(comprador="...", year=...)',
        (
            "Con desde/hasta acota las fechas. No hay un total nacional: lo publica el SERCOP en su "
            "rendición de cuentas (portal.compraspublicas.gob.ec), que ninguna herramienta lee."
        ),
    ),
    (
        "Buscar contratos públicos por objeto, comprador o proveedor",
        "contrat licitacion sercop adjudic objeto",
        'search_contratos(query="...", buyer="...")',
        "Lista procesos; no sirve para sumar.",
    ),
    (
        "Umbrales de contratación pública (ínfima y menor cuantía)",
        "infima cuantia umbral contratacion",
        'search_regulaciones(query="contratación pública")',
        (
            "Ninguna herramienta da el monto vigente. El SERCOP lo publica cada año en "
            "portal.compraspublicas.gob.ec, «Montos de contratación pública»."
        ),
    ),
    (
        "Desempleo, empleo adecuado y subempleo (ENEMDU)",
        "desemple emple subemple enemdu ocupa laboral",
        'search_inec_publicaciones(query="empleo ENEMDU")',
        "Abre la más reciente con get_inec_publicacion_archivos y lee el boletín con read_pdf.",
    ),
    (
        "Inflación, IPC y canasta básica",
        "inflacion ipc precio consumidor canasta",
        'search_inec_publicaciones(query="IPC")',
        "El boletín del mes trae la inflación mensual, anual y acumulada.",
    ),
    (
        "Pobreza, pobreza extrema y desigualdad (Gini)",
        "pobreza pobre gini desigualdad",
        'search_inec_publicaciones(query="pobreza")',
        "Se publica por semestre: si el periodo pedido no está, dilo y da el último publicado.",
    ),
    (
        "Población y viviendas por cantón, Censo 2022",
        "poblacion habitante censo canton vivienda",
        'lookup_ubicacion(query="...", nivel="canton")',
        (
            "Cifras del Censo 2022. Para parroquia, sexo, edad o área: "
            'search_archivos(fuente="censo", query="población").'
        ),
    ),
    (
        "Hogares, vivienda, servicios básicos y otros temas del Censo 2022",
        "censo hogar vivienda agua alcantarillado autoidentificacion etnia",
        'search_archivos(fuente="censo", query="...")',
        "Lee la hoja con read_zip_member (member='', sheet=...).",
    ),
    (
        "Nacimientos, defunciones, matrimonios y divorcios",
        "nacimiento nacid adolescente defuncion muert mortalidad matrimonio divorcio",
        'search_inec_publicaciones(query="...")',
        "",
    ),
    (
        "Encuestas y microdatos del INEC",
        "encuesta microdato enighur ensanut anda",
        'search_anda(query="...")',
        "",
    ),
    (
        "PIB, crecimiento económico y cuentas nacionales",
        "pib producto crecimiento economi nacionales valor agregado",
        'search_indicadores_bce(query="PIB")',
        "Usa el valor encadenado para el crecimiento real y el corriente para el tamaño.",
    ),
    (
        "Riesgo país (EMBI), precio del petróleo, oro y tasas del día",
        "riesgo pais. embi petroleo wti brent oro. barril diario",
        'list_catalogo(fuente="bce_diarios")',
        "Luego get_bce_indicador_diario(archivo, codigo, desde, hasta).",
    ),
    (
        "Remesas recibidas, por país de origen y por provincia",
        "remesa migrante giro",
        'search_archivos(fuente="bce_remesas")',
        "El boletín anual trae el total y el desglose por país; la balanza de pagos solo el total.",
    ),
    (
        "Exportaciones, importaciones y balanza comercial",
        "export import balanza comercial comercio exterior petrolera fob",
        'search_indicadores_bce(query="balanza comercial")',
        "Por mes también en search_bce_iem. Los meses se suman; no mezcles FOB con CIF.",
    ),
    (
        "Tasas de interés, crédito, depósitos y liquidez",
        "interes credito deposito liquidez reserva",
        'search_indicadores_bce(query="...")',
        "",
    ),
    (
        "Deuda externa, inversión extranjera y reservas (series largas)",
        "deuda externa inversion extranjera ied reserva historic",
        'search_bce_paginas(catalogo="series", query="...")',
        "",
    ),
    (
        "Deuda pública y presupuesto ejecutado del Estado",
        "deuda publica fiscal ingreso gasto ejecucion presupuest estado",
        'search_archivos(fuente="mef_deuda")',
        'Operaciones fiscales: search_archivos(fuente="mef").',
    ),
    (
        "Proforma del Presupuesto General del Estado",
        "proforma presupuest estado pge",
        "get_proforma_pge(anio=...)",
        "Es la propuesta enviada a la Asamblea, no el presupuesto aprobado.",
    ),
    (
        "Salario básico unificado (SBU)",
        "salario sbu basico. unificado sueldo minimo",
        "get_salario_basico(anio=...)",
        'Mínimos por sector: search_archivos(fuente="salarios").',
    ),
    (
        "Precios de combustibles (gasolina extra, ecopaís, súper, diésel)",
        "combustible gasolina extra. ecopais super. diesel gas. glp",
        "get_precios_combustibles()",
        "Son precios en terminal, no los de la gasolinera.",
    ),
    (
        "Compañía: RUC, estado legal, constitución, capital y representante legal",
        "compania empresa constitu capital representante legal supercias",
        'search_companias(query="...")',
        "Luego get_compania_info.",
    ),
    (
        "Estados financieros de una compañía: ingresos, utilidad, activos",
        "utilidad ingreso financier activo patrimonio compania empresa venta balance",
        'get_financials(expediente_or_ruc="...")',
        "Busca antes el RUC con search_companias.",
    ),
    (
        "Ranking de compañías por ingresos, utilidad o empleados",
        "ranking mayor companias empresas ingreso sector tamano",
        'search_ranking(anio=..., order_by="...")',
        "",
    ),
    (
        "Contribuyente en el SRI: actividad, estado, contribuyente especial, agente de retención",
        "ruc sri contribuyente retencion actividad tributari",
        'get_sri_ruc_info(ruc="...")',
        "La actividad del SRI puede diferir de la de Supercías: cita la del SRI si la piden de ahí.",
    ),
    (
        "Recaudación de impuestos (IVA, renta, ISD, ICE)",
        "recaudacion impuesto iva. renta. isd ice. tribut recaudo",
        'search_archivos(fuente="sri_recaudacion")',
        "",
    ),
    (
        "Afiliados activos del IESS, por mes",
        "afiliad iess seguro social seguridad cotizante",
        'get_sut_indicador_schema(fuente="iess", indicador="afiliados_activos")',
        "Luego query_sut_indicador con la fecha: cada mes es un corte, no se suman.",
    ),
    (
        "Pensionistas, jubilados y estudios actuariales del IESS",
        "pension jubila actuarial iess seguro",
        'get_iess_archivos(coleccion="boletines")',
        "",
    ),
    (
        "Sismos recientes del Instituto Geofísico",
        "sismo temblor terremoto magnitud epicentro",
        "search_sismos(magnitud_minima=...)",
        (
            "Solo cubre cerca del último mes: no sirve para «el mayor del año». La lista incluye "
            "sismos de países vecinos."
        ),
    ),
    (
        "Actividad de volcanes e informes del Instituto Geofísico",
        "volcan erupcion sangay cotopaxi reventador tungurahua ceniza",
        'search_informes_igepn(query="Sangay", grupo="volcanico")',
        "Lee el más reciente con get_informe_igepn.",
    ),
    (
        "Lluvias, inundaciones y afectados (informes de situación)",
        "lluvia inundacion afectad damnificad emergencia sitrep evento desliza nino",
        'search_sgr_sitreps(query="...")',
        "Usa el informe de mayor número y fecha; eventos en vivo: search_eventos_riesgo.",
    ),
    (
        "Estado de las vías",
        "via. vias. carretera vial cerrada",
        'search_archivos(fuente="mit_vias")',
        "",
    ),
    (
        "Pronóstico, lluvia y advertencias del INAMHI",
        "clima pronostico temperatura tiempo inamhi",
        'get_tiempo_inamhi(canton="...")',
        "Clima histórico: get_clima_nasa_power.",
    ),
    (
        "Generación eléctrica por fuente y demanda",
        "energia electric hidroelectric termoelectric generacion cenace demanda",
        "get_cenace_boletin(anio=..., mes=...)",
        "En vivo: get_cenace_tablero.",
    ),
    (
        "Cortes de luz programados",
        "corte apagon suspension luz racionamiento",
        'search_cortes(distribuidora="eeq")',
        "",
    ),
    (
        "Siniestros de tránsito, fallecidos y lesionados",
        "transito siniestro accidente fallecid lesionad",
        "search_siniestros_ant(anio=...)",
        "El informe del cuarto trimestre trae el año completo.",
    ),
    (
        "Trámites: requisitos, costo y pasos",
        "tramite requisito costo licencia pasaporte cedula matricula renov visa",
        'search_tramites(query="...")',
        (
            "Luego get_tramite_info. Si la ficha solo dice «Sí» en costo, el monto está en el "
            "tarifario de la institución."
        ),
    ),
    (
        "Leyes en trámite en la Asamblea",
        "ley. leyes proyecto asamblea debate reforma",
        'search_proyectos_ley(query="...")',
        "",
    ),
    (
        "Votaciones y asambleístas",
        "votacion voto asambleista bancada pleno",
        'search_votaciones_asamblea(query="...")',
        "",
    ),
    (
        "Reglamentos, resoluciones y normativa vigente",
        "reglamento resolucion regulacion normativa acuerdo decreto",
        'search_regulaciones(query="...")',
        "",
    ),
    (
        "Resultados electorales y registro electoral",
        "eleccion electoral cne candidato consulta popular",
        'list_archivo_secciones(fuente="cne")',
        "",
    ),
    (
        "Educación: matrícula, instituciones y evaluaciones",
        "educacion escolar matricula estudiante escuela colegio amie ineval bachiller",
        'search_archivos(fuente="minedec")',
        'Pruebas Ser Estudiante: list_archivo_secciones(fuente="ineval").',
    ),
    (
        "Universidades, carreras y becas",
        "universidad carrera beca senescyt superior",
        'search_archivos(fuente="senescyt")',
        "",
    ),
    (
        "Salud: gacetas epidemiológicas, dengue, vacunas",
        "salud dengue enfermedad epidemi vacuna hospital gaceta",
        'search_archivos(fuente="msp")',
        'Vacunas, laboratorio y cirugías: search_archivos(fuente="msp_datos").',
    ),
    (
        "Femicidios y violencia de género",
        "femicidio violencia genero mujer",
        'search_archivos(fuente="cnig")',
        "",
    ),
    (
        "Homicidios, delitos y otros registros del Ministerio del Interior",
        "homicidio delito robo policia crimen seguridad muertes violentas",
        'search_datasets(query="homicidios")',
        "",
    ),
    (
        "Bancos: depósitos, créditos y cartera por cantón; boletines, morosidad y solvencia",
        (
            "banco bancari morosidad solvencia superbancos cartera "
            "deposito credito captacion colocacion canton"
        ),
        'get_archivo_seccion(fuente="superbancos", seccion="cartera_depositos")',
        (
            "Depósitos y cartera de bancos por cantón y mes. Morosidad y solvencia: "
            'seccion="indicadores_solidez". Otras secciones: '
            'list_archivo_secciones(fuente="superbancos").'
        ),
    ),
    (
        "Cooperativas de ahorro y crédito: depósitos, créditos y cartera por cantón",
        "cooperativa seps popular solidaria deposito credito captacion colocacion canton",
        'get_archivo_seccion(fuente="seps", seccion="sfps_datos_captaciones_mensuales")',
        (
            "Captaciones (depósitos) de cooperativas por cantón y mes. Colocaciones (créditos): "
            'seccion="sfps_datos_colocaciones_mensuales". Otras secciones: '
            'list_archivo_secciones(fuente="seps").'
        ),
    ),
    (
        "Agricultura: producción, precios y superficie",
        "agricol agropecuari cosecha arroz maiz cacao banano sipa cultivo",
        "get_sipa_resumen_indicadores()",
        'Archivos: list_archivo_secciones(fuente="sipa").',
    ),
    (
        "Producción de petróleo y minería",
        "petroleo crudo barril produccion mineria oro. hidrocarburo petroecuador",
        'list_archivo_secciones(fuente="energia")',
        "",
    ),
    (
        "Turismo: visitantes, llegadas y ocupación hotelera",
        "turis visitante llegada hotel galapagos",
        'search_archivos(fuente="turismo")',
        "",
    ),
    (
        "Telecomunicaciones: internet y telefonía móvil",
        "internet telefon celular movil arcotel",
        'search_archivos(fuente="arcotel_series")',
        "",
    ),
    (
        "Vehículos vendidos",
        "vehiculo auto. autos. carro venta aeade",
        'search_archivos(fuente="aeade")',
        "",
    ),
    (
        "Informes de auditoría de la Contraloría",
        "contraloria auditoria glosa informe",
        'list_catalogo(fuente="contraloria")',
        "",
    ),
    (
        "Presupuesto, contratos y gestión de las empresas públicas de Quito",
        "quito epmmop eeq electrica empresa rendicion cuentas transparencia obras",
        'search_archivos(fuente="eeq", query="...")',
        'Movilidad y obras: fuente="epmmop".',
    ),
    (
        "Comparar Ecuador con otros países",
        "paises mundial internacional compar frente latinoamerica esperanza vida.",
        'get_serie_internacional(fuente="wdi", query="...")',
        "También search_cepalstat_indicadores.",
    ),
)

_DF = Counter(key for _, keys, _, _ in _GUIA for key in keys.split())


def sugerir(query: str, limit: int = 3) -> list[dict[str, str]]:
    """Guide entries for a query, best first; empty when no key matches."""
    words = set(re.findall(r"[a-z]+", strip_accents(query)))
    ocultas = hidden_tools()
    ranked = []
    for topic, keys, call, note in _GUIA:
        if call.split("(")[0] in ocultas:
            continue
        # The longest key a word starts with, so "contratacion" is not counted twice.
        found = {
            max(hits, key=len)
            for w in words
            if (hits := [k for k in keys.split() if f"{w}.".startswith(k)])
        }
        if found:
            ranked.append((sum(1 / _DF[k] for k in found), topic, call, note))
    ranked.sort(key=lambda r: -r[0])
    # A lone generic word next to a clear match is noise.
    return [
        {"tema": topic, "llamada": call, **({"nota": note} if note else {})}
        for score, topic, call, note in ranked[:limit]
        if score * 3 >= ranked[0][0]
    ]
