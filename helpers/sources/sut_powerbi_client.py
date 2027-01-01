"""Client for the Ministerio del Trabajo/SUT's public Power BI "Indicadores"
dashboards (linked from sut.trabajo.gob.ec/mrl/contenido/indicadores/*.xhtml).

These are NOT static files -- each dashboard is a live semantic model
(Power BI's "Analysis Services" query engine) queried through a public,
unauthenticated JSON API. Reverse-engineered 2026-08-30/31 after an earlier
pass wrongly concluded these dashboards "just visualize the same data
already exported to CKAN" (refuted live: the "Contratos MDT v1" dashboard
has a daily series since 2016 by industry/province/gender/contract
status that has no CKAN equivalent -- the only CKAN resource for contratos
is a single current-month stock snapshot with no time dimension at all).

## How this works

Each dashboard's `app.powerbi.com/view?r=<token>` embed URL is public; the
token base64-decodes to `{"k": resource_key, "t": tenant_id, "c": 4}`. The
resource_key alone is sufficient -- no login, no cookies, no session:

1. `GET  {_BASE}/public/reports/{resource_key}/modelsAndExploration`
   (header `X-PowerBI-ResourceKey: {resource_key}`) returns the report's
   `reportId`/`modelId`/`dataset id (models[0].dbName)` plus a full
   `exploration.sections[].visualContainers[]` layout -- each visual's
   `config` JSON embeds its own `prototypeQuery` (exact Select/From it
   runs), which is how every field in every dashboard was catalogued
   here (_collect_fields) without ever clicking through the UI.
2. `POST {_BASE}/public/reports/querydata?synchronous=true` (same header)
   with a `SemanticQueryDataShapeCommand` body runs an arbitrary query
   against the model -- any combination of the columns/measures found in
   step 1, not just what a specific visual already shows. This is what
   makes month x industry (or any other combination) possible even though
   no single visual in the dashboard displays it that way.

A request to querydata WITHOUT the `X-PowerBI-ResourceKey` header can
still return 200 for a query some real session already ran (served from
an edge/CDN cache keyed by request body) -- this is a trap: it looks like
open access but a genuinely new query 401s without the header. Always
send it.

## Decoding the response (DSR format)

The response's `dsr` field is Power BI's compact "Data Shape Result"
encoding, not a plain row array: the first entry in a `DM0` list carries
`"S"` (the column schema, with a `"DN"` pointing into `ValueDicts` for
any dictionary-encoded/categorical column); every entry after that is one
row, giving only the values that changed since the previous row -- `"C"`
holds those changed values in schema-column order, `"R"` is a bitmask
(bit i set => column i repeats the previous row's value, contributes
nothing to "C"), and `"Ø"` is the equivalent bitmask for a null value.
`_decode_dsr` implements this and was validated against ground truth read
directly off the live "Contratos MDT v1" dashboard's own "Show as a
table" export (enero 2015 = 92,306 contratos) before being trusted here.

## Scope

Read-only, metadata/data only -- no visual rendering, no write access
(there isn't any). Query field/row caps exist to keep responses agent-
sized; this is not a general Power BI client.
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
from datetime import UTC, datetime
from typing import Any

import httpx

from helpers.cache import TtlCache
from helpers.http_client import base_client, retry
from helpers.logging import MAIN_LOGGER_NAME

logger = logging.getLogger(MAIN_LOGGER_NAME)

_BASE = "https://wabi-south-central-us-c-primary-api.analysis.windows.net"
_TIMEOUT = 30.0
_QUERY_RETRIES = 1  # Two read-only attempts stay under the MCP's 90 s call timeout.
_DEFAULT_ROW_LIMIT = 20000
# Hard cap on the DataReduction window: a wider request would never fit the
# client's context anyway and gives Power BI a reason to answer with an
# error body rather than rows.
_MAX_ROW_LIMIT = 20000

# Consejo de la Judicatura's Portal de Estadística Judicial
# (fsweb.funcionjudicial.gob.ec/estadisticas/*.html) embeds Power BI
# "publish to web" reports that live on a different cluster than the SUT
# ones. The resource key only resolves on its own cluster (wrong cluster =>
# 401 UnableToFindKeyInDBorCacheException), so each registry entry may carry
# its own `base`; entries without one use _BASE.
_JUDICATURA_BASE = "https://wabi-paas-1-scus-api.analysis.windows.net"
# Corporación Financiera Nacional's statistics page (cfn.fin.ec/estadisticas/)
# embeds one "publish to web" report on yet another cluster: the tenant's
# routing (/public/routing/cluster/{tenant}) answers wabi-south-central-us
# (checked 2026-11-07); the other two bases return 401 for its key.
_CFN_BASE = "https://wabi-south-central-us-api.analysis.windows.net"
# The IESS "visores" (iess.gob.ec/visor-afiliados-activos/ and
# /visor-cantonal-afiliados-activos/) sit on the same cluster as the Judicatura
# reports (checked 2026-12-23).
_IESS_BASE = _JUDICATURA_BASE
# The Secretaría Nacional de Planificación's PND viewer
# (sni.gob.ec/visor-de-indicadores-del-plan-nacional-de-desarrollo/) is also on
# the Judicatura cluster (checked 2027-01-01).
_FUENTES = ("sut", "judicatura", "cfn", "iess", "pnd")

# Power BI AggregateFunction codes seen live on the Judicatura dashboards and
# worth exposing as fields; other codes (min/max/count) are skipped.
_AGG_LABELS = {0: "suma", 1: "promedio"}

_INDICADORES: list[dict[str, str]] = [
    {
        "indicador": "contratos",
        "nombre": "Contratos MDT v1 — contratos registrados en el SUT",
        "resource_key": "19718e1d-8f2d-4aa5-9528-80af28eaacfa",
        "nota": (
            "'public contratos.fecha_inicio_new' es diaria (periodo='mes' o 'anio' la suma) y empieza el 2015-12-31, fecha que "
            "acumula 3,45 millones de contratos (parece reunir los anteriores): no la leas como "
            "un solo día. 'Calendario_.Mes' junta el mismo mes de todos los años. Las actas de "
            "finiquito solo se desagregan por campos de 'public acta_finiquito'."
        ),
    },
    {
        "indicador": "denuncias_publico",
        "nombre": "Denuncias del Servicio Público",
        "resource_key": "7e03a6bc-ba85-46e4-845d-cc3db796866c",
    },
    {
        "indicador": "estrategias_empleabilidad",
        "nombre": "Estrategias EMPRENDE EC y FORTALECE EMPLEO",
        "resource_key": "f379e098-fd5e-4cd3-b3dc-d9aa697e9ca7",
    },
    {
        "indicador": "capacitacion_certificacion",
        "nombre": "Capacitaciones y Certificaciones del MDT (SETEC)",
        "resource_key": "14f8a945-dc82-4f7c-8abc-4793b3032093",
    },
    {
        "indicador": "encuentra_empleo",
        "nombre": "Encuentra Empleo",
        "resource_key": "b8e5e644-7c64-49d6-9c78-9a011c495d98",
    },
    {
        "indicador": "encuesta_demanda_laboral",
        "nombre": "Encuesta de Demanda Laboral y Habilidades (empleadores)",
        "resource_key": "37e00bcb-7bf1-41e3-8b1a-5a925038b638",
    },
    {
        "indicador": "plan_nacional_desarrollo",
        "nombre": "Plan Nacional de Desarrollo — metas laborales",
        "resource_key": "9abd3389-634b-4122-b781-c19f5cff32d6",
    },
    {
        "indicador": "sentencia_genero",
        "nombre": (
            "Sentencia — género, ambientes laborales y política pública "
            "(PEA, brechas salariales, lactarios, cuidado infantil, teletrabajo)"
        ),
        "resource_key": "5b212c21-2363-4f5b-84c6-bb4f5a439c77",
    },
]
_JUDICATURA_INDICADORES: list[dict[str, str]] = [
    {
        "indicador": "audiencias",
        "nombre": "Audiencias judiciales (programadas, realizadas, fallidas)",
        "resource_key": "fe27a4d9-983c-45b1-8e89-2d212b47b0ce",
    },
    {
        "indicador": "boletas",
        "nombre": "Boletas de apremio y de encarcelamiento",
        "resource_key": "e2884a27-b6d0-42eb-ab3f-7ffc2a0a230f",
    },
    {
        "indicador": "capacitaciones",
        "nombre": "Capacitaciones de la Escuela de la Función Judicial",
        "resource_key": "bfa7ccf9-5dfe-4deb-9d54-89a359a47367",
    },
    {
        "indicador": "destituciones",
        "nombre": "Destituciones de servidores judiciales",
        "resource_key": "09d997b3-c75b-40fb-b818-039cc624750b",
    },
    {
        "indicador": "escritos",
        "nombre": "Escritos y trámites ingresados",
        "resource_key": "753fcfb9-057d-4707-b52d-5ceeb9784c07",
    },
    {
        "indicador": "mediacion",
        "nombre": "Mediación (actas, mediadores, tiempos)",
        "resource_key": "9d6e0ecf-6776-471c-9d97-9cb56e749927",
    },
    {
        "indicador": "notarial",
        "nombre": "Servicio notarial (actos, notarías, recaudación, sorteos)",
        "resource_key": "23dd94b9-e402-4a8a-8c8a-72cf6b1088ae",
    },
    {
        "indicador": "productividad_jueces",
        "nombre": "Productividad de jueces (trámites, tasa de resolución)",
        "resource_key": "789ae560-e736-437e-9aef-85564a353257",
    },
    {
        "indicador": "remates_judiciales",
        "nombre": "Remates judiciales",
        "resource_key": "979b6b41-4fa3-492a-a463-03d2d307e377",
    },
    {
        "indicador": "supa",
        "nombre": "SUPA — pensiones alimenticias (recaudación, incidentes, boletas de apremio)",
        "resource_key": "6a820389-fb8b-44c1-b93d-d1d29bbe58af",
    },
]
_CFN_INDICADORES: list[dict[str, str]] = [
    {
        "indicador": "estadisticas",
        "nombre": (
            "CFN — estadísticas institucionales: líneas de crédito, operaciones y monto "
            "por provincia, inclusión financiera, estados financieros, inversiones y "
            "garantías del Fondo Nacional de Garantías (FNG)"
        ),
        "resource_key": "bd2e40e9-243f-4d44-94b9-720388d3a408",
    },
]
# The IESS measures add up every month in the model when the query names no
# month (81 million "afiliados" for 23 months), so each entry carries a `nota`
# that travels with the catalog, the schema and every query result.
_IESS_INDICADORES: list[dict[str, str]] = [
    {
        "indicador": "afiliados_activos",
        "nombre": (
            "IESS — afiliados activos por mes: relación de trabajo, tipo de empleador, "
            "sexo, edad, provincia y cantón"
        ),
        "resource_key": "7c11d7c3-8329-480b-87c8-6e4cd95ac7f7",
        "url_fuente": "https://www.iess.gob.ec/visor-afiliados-activos/",
        "nota": (
            "Incluye siempre 'CALENDARIO.Fecha' (primer día de cada mes; serie desde "
            "enero de 2025) en campos: sin él, 'Medidas.Número Afiliados [medida]' suma "
            "todos los meses. Cubre el Seguro General Obligatorio y el Régimen Especial del "
            "Seguro Voluntario, sin afiliaciones simultáneas. El Seguro Social Campesino va "
            "aparte: 'Medidas.Número Afiliados SSC [medida]' con 'FiltroFecha.Fecha [Año]' y "
            "'FiltroFecha.Mes' (p. ej. 'Noviembre'); 'Medidas.Número Afiliados [medida]' no "
            "responde a FiltroFecha. Provincia y cantón son los de la sucursal del empleador. "
            "Para filtrar por 'CALENDARIO.Fecha' usa el primer día del mes como texto "
            "(p. ej. '2025-11-01')."
        ),
    },
    {
        "indicador": "afiliados_activos_cantonal",
        "nombre": (
            "IESS — afiliados activos por cantón y mes desde 2018: régimen, sexo, edad y provincia"
        ),
        "resource_key": "ce99e27c-02ce-4594-83d3-934c17da585f",
        "url_fuente": "https://www.iess.gob.ec/visor-cantonal-afiliados-activos/",
        "nota": (
            "Incluye siempre 'CALENDARIO.Fecha [Año]' en campos y 'CALENDARIO.Mes' en campos "
            "o filtros (en mayúsculas, p. ej. 'NOVIEMBRE'): sin ellos, "
            "'Medidas.Número Afiiados [medida]' (así se llama en la fuente) suma todos los "
            "meses. No incluye el Seguro Social Campesino. Provincia y cantón son los de la "
            "sucursal del empleador."
        ),
    },
]
_PND_INDICADORES: list[dict[str, str]] = [
    {
        "indicador": "metas_2024_2025",
        "nombre": (
            "Plan Nacional de Desarrollo 2024-2025 — indicadores de las metas: cifras "
            "nacionales, unidad, entidad responsable, ODS y fichas"
        ),
        "resource_key": "c5c2b876-aa7d-4ef3-ab04-fe1e68b856ac",
        "url_fuente": (
            "https://www.sni.gob.ec/visor-de-indicadores-del-plan-nacional-de-desarrollo/"
        ),
        "nota": (
            "Solo cifras nacionales del PND 2024-2025, actualizadas en abril de 2025. Las "
            "desagregaciones, cifras revisadas y el PND 2025-2029 están en los datasets CKAN "
            "'matriz-de-indicadores-del-plan-nacional-de-desarrollo-2024-2025' y '…-2025-2029'. "
            "'PND2024-2025.Valor' viene en la unidad de 'eje_objetivo.UNIDAD' (3,48 = 3,48 %)."
        ),
    },
    {
        "indicador": "ods",
        "nombre": (
            "Indicadores ODS (Agenda 2030): 146 indicadores 2018-2025 con desagregaciones, "
            "unidad y fuente"
        ),
        # The report on the SDG 1 page; all the goal pages carry the same data.
        "resource_key": "f6494c7b-d6ca-4448-b7e2-598f00f0ee99",
        "url_fuente": "https://www.odsecuador.ec/?p=252",
        "nota": (
            "Campos usuales: 'Visualizador_ODS.ODS alineado' (filtro, p. ej. 'ODS1'), "
            "'…Indicador', '…Grupo de desagregación', '…Nivel de desagregación' (p. ej. "
            "'Nacional'), '…Año', '…Unidad de medida' y '…Valor [suma]'. Llega a 2025; el CSV "
            "de CKAN 'matriz-de-indicadores-ods' llega a 2024."
        ),
    },
]
for _entry in _INDICADORES:
    _entry["fuente"] = "sut"
for _entry in _JUDICATURA_INDICADORES:
    _entry["fuente"] = "judicatura"
    _entry["base"] = _JUDICATURA_BASE
for _entry in _CFN_INDICADORES:
    _entry["fuente"] = "cfn"
    _entry["base"] = _CFN_BASE
for _entry in _IESS_INDICADORES:
    _entry["fuente"] = "iess"
    _entry["base"] = _IESS_BASE
for _entry in _PND_INDICADORES:
    _entry["fuente"] = "pnd"
    _entry["base"] = _JUDICATURA_BASE
_INDICADORES.extend(_JUDICATURA_INDICADORES)
_INDICADORES.extend(_CFN_INDICADORES)
_INDICADORES.extend(_IESS_INDICADORES)
_INDICADORES.extend(_PND_INDICADORES)
# Measures whose figure is wrong unless the query names these fields:
# (fuente, indicador, medida) -> (what goes wrong, fields that must be in campos
# or filtros). The result reads like a normal figure: 81 million affiliates
# instead of 3.6, 95% unemployment instead of 3.9% (checked 2026-12-24/25).
_SUMA_MESES = "suma todos los meses"
_SUMA_BALANCES = "suma los saldos de todos los meses"
_CANTONAL_FECHA = ("CALENDARIO.Fecha [Año]", "CALENDARIO.Mes")
# Every row is one indicator x period x breakdown, and the breakdowns
# (national, area, sex, province) overlap.
_PLAN_FILA = ("Hoja1.indicador", "Hoja1.Periodo", "Hoja1.Desagregación")
_CFN_EEFF = "Estados Financieros BI"
_CAMPOS_OBLIGATORIOS: dict[tuple[str, str, str], tuple[str, tuple[str, ...]]] = {
    ("iess", "afiliados_activos", "Medidas.Número Afiliados [medida]"): (
        _SUMA_MESES,
        ("CALENDARIO.Fecha",),
    ),
    ("iess", "afiliados_activos", "Medidas.TOTAL_AFILIADOS [medida]"): (
        "devuelve un solo mes fijo, aunque se pida otro con FiltroFecha,",
        ("CALENDARIO.Fecha",),
    ),
    ("iess", "afiliados_activos_cantonal", "Medidas.Número Afiiados [medida]"): (
        _SUMA_MESES,
        _CANTONAL_FECHA,
    ),
    ("iess", "afiliados_activos_cantonal", "Medidas.TOTAL_AFILIADOS [medida]"): (
        _SUMA_MESES,
        _CANTONAL_FECHA,
    ),
    **{
        ("sut", "plan_nacional_desarrollo", f"Hoja1.{medida}"): (
            "suma indicadores, periodos y desagregaciones (nacional, área, sexo, provincia)",
            _PLAN_FILA,
        )
        for medida in ("Porcentaje [medida]", "Porcentaje1 [medida]", "Valor [suma]")
    },
    ("pnd", "metas_2024_2025", "PND2024-2025.Valor [suma]"): (
        "suma indicadores y años",
        ("PND2024-2025.INDICADOR", "PND2024-2025.Periodo"),
    ),
    # Monthly statements: balances, and results accumulated within the year.
    **{
        ("cfn", "estadisticas", f"{_CFN_EEFF}.{medida} [medida]"): (
            _SUMA_BALANCES,
            (f"{_CFN_EEFF}.Periodo",),
        )
        for medida in (
            "Activo Total (USD)",
            "Aportes Patrimoniales",
            "Comisiones Causadas",
            "Cuentas por Pagar",
            "Cuentas por cobrar",
            "Fondos Disponibles",
            "Gastos de operación",
            "Ingresos por Servicios",
            "Intereses y Descuentos Ganados",
            "Inversiones",
            "Otros Activos",
            "Otros Ingresos",
            "Otros Ingresos Operacionales",
            "Otros Pasivos",
            "Pasivo (USD)",
            "Patrimonio Neto (USD)",
            "Provisiones",
            "Resultados Acumulados",
            "Total Saldo",
            "Utilidad",
        )
    },
    # Without the month these came back as 0.17 for a liquidity of 0.11.
    **{
        ("cfn", "estadisticas", f"Medidas EF.{medida} [medida]"): (
            "mezcla los balances de todos los meses",
            (f"{_CFN_EEFF}.Periodo",),
        )
        for medida in ("Liquidez", "Morosidad", "ROA", "ROE", "Siniestralidad SB2", "Solvencia")
    },
    # The investment portfolio is also one snapshot per month.
    **{
        ("cfn", "estadisticas", f"Inversiones.{medida}"): (_SUMA_BALANCES, ("Inversiones.Mes-Año",))
        for medida in (
            "CAPITAL INICIAL Y RENOV. [suma]",
            "N° Certificados de deposito a plazo [medida]",
        )
    },
}
_CAMPOS_OBLIGATORIOS[("pnd", "ods", "Visualizador_ODS.Valor [suma]")] = (
    "suma indicadores, años y desagregaciones",
    tuple(
        f"Visualizador_ODS.{campo}"
        for campo in ("Indicador", "Año", "Grupo de desagregación", "Nivel de desagregación")
    ),
)
_INDICADORES_BY_KEY = {i["indicador"]: i for i in _INDICADORES if i["fuente"] == "sut"}
_INDICADORES_BY_FUENTE_KEY = {(i["fuente"], i["indicador"]): i for i in _INDICADORES}

# denuncias_publico and encuentra_empleo ship an older/compressed report
# layout: modelsAndExploration still returns reportId/modelId/dataset id
# fine, but each visualContainer is just {id,x,y,z,width,height,objectName}
# -- no "config" JSON, so _collect_fields legitimately finds nothing (not
# a bug in the parser). Their real fields were recovered 2026-08-31 the
# same way indiContratos' month x industry combination was found in the
# first place: driving the live dashboard in a browser with window.fetch/
# XMLHttpRequest hooked, changing a filter to force a fresh query, and
# reading the exact Select/Where shape Power BI's own frontend sent.
# Kept as a manual override merged on top of whatever _collect_fields
# finds (currently nothing for these two) rather than a special case in
# the query path, so query_indicador/get_indicador_schema don't need to
# know these are "different" -- they just see a fuller campos dict.
_MANUAL_CAMPOS: dict[str, dict[str, dict[str, Any]]] = {
    "denuncias_publico": {
        spec["label"]: spec
        for spec in [
            {
                "label": "REGISTROS.1.-Fecha de Ingreso al MDT [Año]",
                "entity": "REGISTROS",
                "property": "1.-Fecha de Ingreso al MDT",
                "kind": "hierarchy",
                "level": "Año",
                "hierarchy_name": "Jerarquía de fechas",
                "variation_name": "Variación",
                "query_name": "REGISTROS.1.-Fecha de Ingreso al MDT.Variación.Jerarquía de fechas.Año",
            },
            {
                "label": "REGISTROS.1.-Fecha de Ingreso al MDT [Mes]",
                "entity": "REGISTROS",
                "property": "1.-Fecha de Ingreso al MDT",
                "kind": "hierarchy",
                "level": "Mes",
                "hierarchy_name": "Jerarquía de fechas",
                "variation_name": "Variación",
                "query_name": "REGISTROS.1.-Fecha de Ingreso al MDT.Variación.Jerarquía de fechas.Mes",
            },
            {
                "label": "REGISTROS.5.-Motivo de la Denuncia",
                "entity": "REGISTROS",
                "property": "5.-Motivo de la Denuncia",
                "kind": "column",
                "query_name": "REGISTROS.5.-Motivo de la Denuncia",
            },
            {
                "label": "REGISTROS.0.-Regional Asignada",
                "entity": "REGISTROS",
                "property": "0.-Regional Asignada",
                "kind": "column",
                "query_name": "REGISTROS.0.-Regional Asignada",
            },
            {
                "label": "REGISTROS.Estado",
                "entity": "REGISTROS",
                "property": "Estado",
                "kind": "column",
                "query_name": "REGISTROS.Estado",
            },
            {
                "label": "REGISTROS.Año ingreso al MDT",
                "entity": "REGISTROS",
                "property": "Año ingreso al MDT",
                "kind": "column",
                "query_name": "REGISTROS.Año ingreso al MDT",
            },
            {
                "label": "REGISTROS.Fecha de Carga",
                "entity": "REGISTROS",
                "property": "Fecha de Carga",
                "kind": "column",
                "query_name": "REGISTROS.Fecha de Carga",
            },
            {
                "label": "REGISTROS.Cantidad denuncias [medida]",
                "entity": "REGISTROS",
                "property": "Cantidad denuncias",
                "kind": "measure",
                "query_name": "REGISTROS.Cantidad denuncias",
            },
        ]
    },
    "encuentra_empleo": {
        spec["label"]: spec
        for spec in [
            {
                "label": "CONSOLIDADO.Fecha de Corte [Año]",
                "entity": "CONSOLIDADO",
                "property": "Fecha de Corte",
                "kind": "hierarchy",
                "level": "Año",
                "hierarchy_name": "Jerarquía de fechas",
                "variation_name": "Variación",
                "query_name": "CONSOLIDADO.Fecha de Corte.Variación.Jerarquía de fechas.Año",
            },
            {
                "label": "CONSOLIDADO.Fecha de Corte [Mes]",
                "entity": "CONSOLIDADO",
                "property": "Fecha de Corte",
                "kind": "hierarchy",
                "level": "Mes",
                "hierarchy_name": "Jerarquía de fechas",
                "variation_name": "Variación",
                "query_name": "CONSOLIDADO.Fecha de Corte.Variación.Jerarquía de fechas.Mes",
            },
            {
                "label": "CONSOLIDADO.Fecha de Corte [Día]",
                "entity": "CONSOLIDADO",
                "property": "Fecha de Corte",
                "kind": "hierarchy",
                "level": "Día",
                "hierarchy_name": "Jerarquía de fechas",
                "variation_name": "Variación",
                "query_name": "CONSOLIDADO.Fecha de Corte.Variación.Jerarquía de fechas.Día",
            },
            {
                "label": "CONSOLIDADO.Encuentra Empleo",
                "entity": "CONSOLIDADO",
                "property": "Encuentra Empleo",
                "kind": "column",
                "query_name": "CONSOLIDADO.Encuentra Empleo",
            },
            {
                "label": "CONSOLIDADO.Provincia",
                "entity": "CONSOLIDADO",
                "property": "Provincia",
                "kind": "column",
                "query_name": "CONSOLIDADO.Provincia",
            },
            {
                "label": "CONSOLIDADO.Año",
                "entity": "CONSOLIDADO",
                "property": "Año",
                "kind": "column",
                "query_name": "CONSOLIDADO.Año",
            },
            {
                "label": "CONSOLIDADO.Fecha de Carga",
                "entity": "CONSOLIDADO",
                "property": "Fecha de Carga",
                "kind": "column",
                "query_name": "CONSOLIDADO.Fecha de Carga",
            },
            {
                "label": "CONSOLIDADO.Número de Personas [medida]",
                "entity": "CONSOLIDADO",
                "property": "Número de Personas",
                "kind": "aggregated_sum",
                "query_name": "Sum(CONSOLIDADO.Número de Personas)",
            },
        ]
    },
}

# The PND viewer's visuals use four fields; the rest of its public model
# (conceptualschema) that answered live queries on 2027-01-01.
_MANUAL_CAMPOS["metas_2024_2025"] = {
    f"{entity}.{prop}": {
        "entity": entity,
        "property": prop,
        "kind": "column",
        "query_name": f"{entity}.{prop}",
        **(
            {"data_type": "decimal"}
            if prop in ("Valor", "ERROR_ESTANDAR", "LIMITE_INFERIOR", "LIMITE_SUPERIOR")
            else {}
        ),
    }
    for entity, props in {
        "PND2024-2025": (
            "CODIGO",
            "INDICADOR",
            "EJE",
            "NOMBRE_DEL_OBJETIVO",
            "MES_ANIO",
            "FUENTE_DE_INFORMACION",
            "Valor",
            "ERROR_ESTANDAR",
            "LIMITE_INFERIOR",
            "LIMITE_SUPERIOR",
        ),
        "eje_objetivo": (
            "CODIGO",
            "INDICADOR",
            "META",
            "UNIDAD",
            "ENTIDAD RESPONSABLE",
            "Objetivo ODS",
            "Meta ODS",
            "ficha_indicador",
            "ficha_meta",
        ),
    }.items()
    for prop in props
}

# Exploration schemas change rarely (a report redesign); query results are
# NOT cached here -- always live, since the whole point is fresh data.
_schema_cache = TtlCache(ttl_seconds=21600.0, max_entries=len(_INDICADORES))
_fetch_lock = asyncio.Lock()


def list_indicadores(fuente: str = "sut") -> list[dict[str, str]]:
    """The fixed Power BI dashboards of one fuente (default: the eight SUT ones)."""
    _check_fuente(fuente)
    return [dict(i) for i in _INDICADORES if i["fuente"] == fuente]


def _check_fuente(fuente: str) -> None:
    if fuente not in _FUENTES:
        raise ValueError(f"Fuente '{fuente}' no reconocida. Válidas: {', '.join(_FUENTES)}")


def _lookup(indicador: str, fuente: str) -> dict[str, str]:
    _check_fuente(fuente)
    info = _INDICADORES_BY_FUENTE_KEY.get((fuente, indicador))
    if info is None:
        valid = ", ".join(sorted(k for f, k in _INDICADORES_BY_FUENTE_KEY if f == fuente))
        raise ValueError(
            f"Indicador '{indicador}' no reconocido en la fuente '{fuente}'. Válidos: {valid}"
        )
    return info


_TYPE_NAMES = {
    "int": "int",
    "int32": "int",
    "int64": "int",
    "integer": "int",
    "whole": "int",
    "long": "int",
    "double": "decimal",
    "decimal": "decimal",
    "float": "decimal",
    "number": "decimal",
    "currency": "decimal",
    "boolean": "bool",
    "bool": "bool",
    "logical": "bool",
    "datetime": "datetime",
    "date": "datetime",
    "time": "datetime",
    "text": "string",
    "string": "string",
}


def _normalize_data_type(raw: Any) -> str | None:
    """Map a Power BI type name (DataType / ConceptualDataType, when the
    response spells it out) to int|decimal|bool|datetime|string, else None.
    Bare numeric codes are deliberately ignored: their meaning differs
    between the conceptual schema and the DSR and was never verified."""
    if isinstance(raw, str):
        return _TYPE_NAMES.get(raw.strip().lower())
    return None


def _type_from_node(body: dict[str, Any]) -> str | None:
    for key in ("DataType", "ConceptualDataType", "dataType"):
        found = _normalize_data_type(body.get(key))
        if found:
            return found
    return None


def _looks_numeric(valor: Any) -> bool:
    try:
        float(str(valor).strip())
    except ValueError:
        return False
    return True


def _field_label(
    entity: str, prop: str, kind: str, level: str | None = None, func: int | None = None
) -> str:
    if kind == "measure":
        return f"{entity}.{prop} [medida]"
    if kind == "hierarchy":
        return f"{entity}.{prop} [{level}]"
    if kind == "aggregation":
        return f"{entity}.{prop} [{_AGG_LABELS[func]}]"
    return f"{entity}.{prop}"


def _spec_from_select_item(
    item: dict[str, Any], alias_to_entity: dict[str, str]
) -> dict[str, Any] | None:
    """Turn one prototypeQuery Select entry into a field spec, or None if
    its shape isn't one of the three kinds seen live (Column/Measure/
    HierarchyLevel-with-PropertyVariationSource) -- callers must treat
    None as "skip, don't crash the whole schema fetch"."""
    if "Column" in item:
        c = item["Column"]
        entity = alias_to_entity.get(c["Expression"]["SourceRef"]["Source"])
        if entity is None:
            return None
        prop = c["Property"]
        spec = {
            "entity": entity,
            "property": prop,
            "kind": "column",
            "query_name": f"{entity}.{prop}",
        }
        dtype = _type_from_node(c) or _type_from_node(item)
        if dtype:
            spec["data_type"] = dtype
        return spec
    if "Measure" in item:
        m = item["Measure"]
        entity = alias_to_entity.get(m["Expression"]["SourceRef"]["Source"])
        if entity is None:
            return None
        prop = m["Property"]
        return {
            "entity": entity,
            "property": prop,
            "kind": "measure",
            "query_name": f"{entity}.{prop}",
        }
    if "Aggregation" in item:
        a = item["Aggregation"]
        func = a.get("Function")
        column = (a.get("Expression") or {}).get("Column") or {}
        entity = alias_to_entity.get(column["Expression"]["SourceRef"]["Source"])
        if entity is None or func not in _AGG_LABELS:
            return None
        prop = column["Property"]
        return {
            "entity": entity,
            "property": prop,
            "kind": "aggregation",
            "function": func,
            "query_name": f"{_AGG_LABELS[func]}({entity}.{prop})",
        }
    if "HierarchyLevel" in item:
        hl = item["HierarchyLevel"]
        h = hl["Expression"]["Hierarchy"]
        pvs = h["Expression"].get("PropertyVariationSource")
        if pvs is None:
            # A handful of visuals build hierarchies a different way
            # (confirmed live on indiEstrategiasEmpleabilidad) -- not
            # worth chasing every shape, just skip this field.
            return None
        entity = alias_to_entity.get(pvs["Expression"]["SourceRef"]["Source"])
        if entity is None:
            return None
        prop = pvs["Property"]
        level = hl.get("Level", "?")
        return {
            "entity": entity,
            "property": prop,
            "kind": "hierarchy",
            "level": level,
            "hierarchy_name": h["Hierarchy"],
            "variation_name": pvs["Name"],
            "query_name": f"{entity}.{prop}.{pvs['Name']}.{h['Hierarchy']}.{level}",
        }
    return None


def _collect_fields(exploration: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """campo label -> field spec, scanning every visual's prototypeQuery
    across every section (page) of the report. Sections/visuals with no
    parseable query (text boxes, images, slicer-only containers) simply
    contribute nothing -- not an error."""
    campos: dict[str, dict[str, Any]] = {}
    for section in exploration.get("sections") or []:
        for vc in section.get("visualContainers") or []:
            cfg_raw = vc.get("config")
            if not cfg_raw:
                continue
            try:
                cfg = json.loads(cfg_raw)
            except Exception:
                logger.debug(
                    "Config de visualContainer no es JSON válido, se omite.", exc_info=True
                )
                continue
            query = (cfg.get("singleVisual") or {}).get("prototypeQuery") or {}
            alias_to_entity = {f["Name"]: f["Entity"] for f in query.get("From") or []}
            for sel in query.get("Select") or []:
                try:
                    spec = _spec_from_select_item(sel, alias_to_entity)
                except (KeyError, TypeError):
                    spec = None
                if spec is None:
                    continue
                label = _field_label(
                    spec["entity"],
                    spec["property"],
                    spec["kind"],
                    spec.get("level"),
                    spec.get("function"),
                )
                campos.setdefault(label, spec)
    return campos


def _walk_entity_fields(node: Any, found: dict[str, dict[str, Any]]) -> None:
    """Recursively collect Entity/Property references (Column, Measure,
    Aggregation) anywhere in a report layout, descending into JSON strings.

    Newer reports (confirmed live on the Judicatura dashboards) ship their
    visuals as a PBIR document under exploration.explorationContent -- or as
    configs whose prototypeQuery has no usable From/Select -- so
    _collect_fields finds nothing. The Entity/Property pairs are still there
    in plain JSON, which is all a query needs."""
    if isinstance(node, dict):
        for kind in ("Column", "Measure"):
            body = node.get(kind)
            if isinstance(body, dict) and "Property" in body:
                entity = ((body.get("Expression") or {}).get("SourceRef") or {}).get("Entity")
                if entity and not entity.startswith("LocalDateTable_"):
                    prop = body["Property"]
                    spec_kind = "measure" if kind == "Measure" else "column"
                    label = _field_label(entity, prop, spec_kind)
                    spec = {
                        "entity": entity,
                        "property": prop,
                        "kind": spec_kind,
                        "query_name": f"{entity}.{prop}",
                    }
                    dtype = _type_from_node(body)
                    if dtype and spec_kind == "column":
                        spec["data_type"] = dtype
                    found.setdefault(label, spec)
        agg = node.get("Aggregation")
        if isinstance(agg, dict):
            column = (agg.get("Expression") or {}).get("Column") or {}
            entity = ((column.get("Expression") or {}).get("SourceRef") or {}).get("Entity")
            func = agg.get("Function")
            if (
                entity
                and column.get("Property")
                and func in _AGG_LABELS
                and not entity.startswith("LocalDateTable_")
            ):
                prop = column["Property"]
                label = f"{entity}.{prop} [{_AGG_LABELS[func]}]"
                found.setdefault(
                    label,
                    {
                        "entity": entity,
                        "property": prop,
                        "kind": "aggregation",
                        "function": func,
                        "query_name": f"{_AGG_LABELS[func]}({entity}.{prop})",
                    },
                )
        for value in node.values():
            _walk_entity_fields(value, found)
    elif isinstance(node, list):
        for value in node:
            _walk_entity_fields(value, found)
    elif isinstance(node, str) and node[:1] in ("{", "["):
        try:
            _walk_entity_fields(json.loads(node), found)
        except ValueError:
            pass


async def _get_bootstrap(resource_key: str, indicador: str, base: str = _BASE) -> dict[str, Any]:
    cached = _schema_cache.get(resource_key)
    if cached is not None:
        return cached

    async with _fetch_lock:
        cached = _schema_cache.get(resource_key)
        if cached is not None:
            return cached

        logger.info("Descargando esquema (modelsAndExploration) SUT Power BI: %s", resource_key)
        url = f"{base}/public/reports/{resource_key}/modelsAndExploration"
        async with base_client(base, headers={"X-PowerBI-ResourceKey": resource_key}) as session:
            resp = await session.get(url, timeout=_TIMEOUT)
            resp.raise_for_status()
            data = resp.json()

        models = data.get("models") or []
        model = models[0] if models else {}
        exploration = data.get("exploration") or {}
        campos = _collect_fields(exploration)
        if not campos:
            _walk_entity_fields(exploration, campos)
        campos.update(_MANUAL_CAMPOS.get(indicador, {}))
        result = {
            "report_id": exploration.get("reportId"),
            "model_id": model.get("id"),
            "dataset_id": model.get("dbName"),
            "campos": campos,
        }
        _schema_cache.set(resource_key, result)
        return result


async def get_indicador_schema(indicador: str, fuente: str = "sut") -> dict[str, Any]:
    """
    List every column/measure/date-level findable in one SUT dashboard's
    visuals, discovered from the report's own layout definition (not by
    guessing or clicking through the UI) -- plus a small manually-captured
    set for the two dashboards whose report layout doesn't expose visual
    queries this way (see _MANUAL_CAMPOS).

    Args:
        indicador: A key from list_indicadores(fuente).
        fuente: "sut" (default), "judicatura", "cfn", "iess" or "pnd".
    """
    info = _lookup(indicador, fuente)

    bootstrap = await _get_bootstrap(info["resource_key"], indicador, info.get("base", _BASE))
    out: dict[str, Any] = {
        "indicador": indicador,
        "fuente": fuente,
        "nombre": info["nombre"],
        "campos": sorted(bootstrap["campos"]),
    }
    if "nota" in info:
        out["nota"] = info["nota"]
    return out


def _build_select_item(spec: dict[str, Any], alias: str) -> dict[str, Any]:
    if spec["kind"] == "measure":
        return {
            "Measure": {
                "Expression": {"SourceRef": {"Source": alias}},
                "Property": spec["property"],
            },
            "Name": spec["query_name"],
            "NativeReferenceName": spec["property"],
        }
    if spec["kind"] in ("aggregated_sum", "aggregation"):
        # A plain column that visuals aggregate with SUM() at query time,
        # rather than a pre-built DAX measure -- e.g. encuentra_empleo's
        # "Número de Personas". Function 0 is Sum in Power BI's
        # AggregateFunction enum (confirmed live: Function 4 was Min, seen
        # on a "Fecha de Carga" min-date query on the same report).
        return {
            "Aggregation": {
                "Expression": {
                    "Column": {
                        "Expression": {"SourceRef": {"Source": alias}},
                        "Property": spec["property"],
                    }
                },
                "Function": spec.get("function", 0),
            },
            "Name": spec["query_name"],
            "NativeReferenceName": spec["property"],
        }
    if spec["kind"] == "hierarchy":
        return {
            "HierarchyLevel": {
                "Expression": {
                    "Hierarchy": {
                        "Expression": {
                            "PropertyVariationSource": {
                                "Expression": {"SourceRef": {"Source": alias}},
                                "Name": spec["variation_name"],
                                "Property": spec["property"],
                            }
                        },
                        "Hierarchy": spec["hierarchy_name"],
                    }
                },
                "Level": spec["level"],
            },
            "Name": spec["query_name"],
            "NativeReferenceName": f"{spec['property']} {spec['level']}",
        }
    return {
        "Column": {"Expression": {"SourceRef": {"Source": alias}}, "Property": spec["property"]},
        "Name": spec["query_name"],
        "NativeReferenceName": spec["property"],
    }


def _literal_value(spec: dict[str, Any], valor: Any) -> str:
    """Power BI literal text for a filter value.

    Strings are single-quoted with embedded quotes doubled. When the column's
    discovered `data_type` is numeric/boolean (int/integer/long -> 123L,
    decimal/double/float -> 1.5D, bool/boolean -> true/false) the value is
    emitted as a typed literal; if the type is unknown or the value does not
    parse, the string behavior is kept."""
    kind = str(spec.get("data_type") or "").lower()
    text = str(valor).strip()
    try:
        if kind in ("int", "integer", "int64", "long"):
            return f"{int(text)}L"
        if kind in ("decimal", "double", "float", "number", "numeric"):
            return f"{float(text)!r}D"
        if kind in ("bool", "boolean") and text.lower() in ("true", "false"):
            return text.lower()
    except ValueError:
        pass
    return "'" + str(valor).replace("'", "''") + "'"


def _decode_dsr(data: dict[str, Any]) -> list[dict[str, Any]]:
    """Decode a querydata response's data['dsr'] into full rows, keyed by
    the query_name each Select item was sent with (see module docstring
    for the R/Ø repeat/null-bitmask format)."""
    descriptor_name_by_value = {sel["Value"]: sel["Name"] for sel in data["descriptor"]["Select"]}
    ds0 = data["dsr"]["DS"][0]
    value_dicts = ds0.get("ValueDicts", {})
    dm0 = ((ds0.get("PH") or [{}])[0]).get("DM0") or []

    rows: list[dict[str, Any]] = []
    schema: list[dict[str, Any]] = []
    prev: list[Any] = []
    for entry in dm0:
        if "S" in entry:
            schema = entry["S"]
            prev = [None] * len(schema)
        if "C" not in entry and schema and "R" not in entry and "Ø" not in entry:
            # A one-column result is sent as {"G0": value} (key = the schema
            # column's own name) instead of the C/R/Ø packing; a repeated value
            # simply omits the key (confirmed live on the Judicatura reports).
            cur = list(prev)
            for i, col in enumerate(schema):
                if col["N"] in entry:
                    cur[i] = entry[col["N"]]
            prev = cur
            row = {}
            for col, val in zip(schema, cur):
                if val is not None and "DN" in col and isinstance(val, int):
                    val = value_dicts[col["DN"]][val]
                row[descriptor_name_by_value.get(col["N"], col["N"])] = val
            rows.append(row)
            continue
        c_vals = entry.get("C", [])
        r_mask = entry.get("R", 0)
        o_mask = entry.get("Ø", 0)
        cur = list(prev)
        ci = 0
        for i in range(len(schema)):
            bit = 1 << i
            if r_mask & bit:
                continue
            if o_mask & bit:
                cur[i] = None
                continue
            cur[i] = c_vals[ci]
            ci += 1
        prev = cur

        row: dict[str, Any] = {}
        for col, val in zip(schema, cur):
            if val is not None and "DN" in col and isinstance(val, int):
                val = value_dicts[col["DN"]][val]
            name = descriptor_name_by_value.get(col["N"], col["N"])
            row[name] = val
        rows.append(row)
    return rows


async def _post_querydata_with_retry(
    session: httpx.AsyncClient, url: str, body: dict[str, Any]
) -> dict[str, Any]:
    """Retry transient transport/5xx failures of a read-only Power BI query.

    Querydata is read-only, so a timeout may safely be retried with exactly
    the same body and resource-key header. Do not retry 4xx responses or
    HTTP-200 semantic query errors, which indicate invalid queries.
    """

    async def post() -> dict[str, Any]:
        resp = await session.post(url, json=body, timeout=_TIMEOUT)
        resp.raise_for_status()
        return resp.json()

    return await retry(
        post,
        attempts=_QUERY_RETRIES + 1,
        retry_on=(
            httpx.TimeoutException,
            httpx.NetworkError,
            httpx.RemoteProtocolError,
            httpx.HTTPStatusError,
        ),
        retry_if=lambda exc: (
            not isinstance(exc, httpx.HTTPStatusError)
            or exc.response.status_code in {502, 503, 504}
        ),
        backoff=lambda attempt: 1.0,
        label="Power BI querydata",
    )


def _require_campos(
    fuente: str, indicador: str, campos: list[str], filtros: dict[str, str]
) -> None:
    """Reject a query whose measure would mix periods or categories."""
    for medida in campos:
        motivo, requeridos = _CAMPOS_OBLIGATORIOS.get((fuente, indicador, medida), ("", ()))
        faltan = [f"'{c}'" for c in requeridos if c not in campos and c not in filtros]
        if faltan:
            raise ValueError(
                f"'{medida}' {motivo} si la consulta no lleva esos campos: "
                f"agrega {' y '.join(faltan)} a 'campos'."
            )


def _repeated_totals(specs: list[dict[str, Any]], filas: list[dict[str, Any]]) -> list[str]:
    """Properties of the measures that carry one same value on every row.

    Power BI repeats the grand total when a measure's table is not related to
    the fields it is broken down by (12.9 million severance records for men and
    the same 12.9 million for women)."""
    if len(filas) < 2:
        return []
    repetidas = []
    for spec in specs:
        if spec["kind"] not in ("measure", "aggregation", "aggregated_sum"):
            continue
        valores = {fila.get(spec["query_name"]) for fila in filas}
        if len(valores) != 1 or None in valores:
            continue
        try:
            numero = float(valores.pop())
        except (TypeError, ValueError):
            continue
        # Two provinces can both have 1 or 12 cases; equal large counts or ratios can't.
        if not (numero.is_integer() and abs(numero) < 100):
            repetidas.append(spec["property"])
    return repetidas


def _repeated_within_groups(
    specs: list[dict[str, Any]], filas: list[dict[str, Any]]
) -> list[tuple[str, str]]:
    """(measure, field) pairs where the measure repeats one total per group.

    By year and sex, a measure unrelated to sex gives each year's total for men
    and again for women. It counts only when the rows are the full cross of the
    field with the other fields, no value changes with the field, and at least
    two groups have different values of 100 or more: smaller counts and ratios
    can match by chance."""
    kinds = ("measure", "aggregation", "aggregated_sum")
    dims = [s for s in specs if s["kind"] not in kinds]
    repetidas = []
    for dim in dims:
        otros = [d["query_name"] for d in dims if d["query_name"] != dim["query_name"]]
        categorias = {fila.get(dim["query_name"]) for fila in filas}
        grupos: dict[tuple[Any, ...], list[dict[str, Any]]] = {}
        for fila in filas:
            grupos.setdefault(tuple(fila.get(o) for o in otros), []).append(fila)
        if len(categorias) < 2 or any(len(g) != len(categorias) for g in grupos.values()):
            continue
        nivel = f" [{dim['level']}]" if dim.get("level") else ""
        for spec in specs:
            if spec["kind"] not in kinds:
                continue
            por_grupo = [{fila.get(spec["query_name"]) for fila in g} for g in grupos.values()]
            if any(len(valores) != 1 or None in valores for valores in por_grupo):
                continue
            try:
                numeros = {float(valores.pop()) for valores in por_grupo}
            except (TypeError, ValueError):
                continue
            if sum(abs(n) >= 100 for n in numeros) >= 2:
                repetidas.append((spec["property"], f"{dim['property']}{nivel}"))
    return repetidas


_NUMBER_RE = re.compile(r"-?\d+(\.\d+)?([eE][+-]?\d+)?")


def _rows_by_campo(
    campos: list[str], specs: list[dict[str, Any]], filas: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """Rows keyed by the campos asked for, with the figures as numbers.

    Power BI names its columns another way ("suma(T.Valor)" for "T.Valor
    [suma]") and sends some decimals as text ("2558409.9799999995") next to
    others as numbers. Plain columns stay as sent: a code such as "0801" is text.
    """
    figures = ("measure", "aggregation", "aggregated_sum")
    label = {spec["query_name"]: campo for campo, spec in zip(campos, specs, strict=True)}
    numeric = {
        spec["query_name"]
        for spec in specs
        if spec["kind"] in figures or spec.get("data_type") == "decimal"
    }

    def value(name: str, raw: Any) -> Any:
        campo = label.get(name, name)
        # Power BI sends dates as epoch milliseconds.
        es_fecha = campo.rsplit(".", 1)[-1].lower().startswith("fecha")
        if es_fecha and isinstance(raw, int | float) and abs(raw) >= 1e11:
            return datetime.fromtimestamp(raw / 1000, UTC).date().isoformat()
        if name in numeric and isinstance(raw, str) and _NUMBER_RE.fullmatch(raw):
            return int(raw) if raw.lstrip("-").isdigit() else float(raw)
        return raw

    return [{label.get(name, name): value(name, raw) for name, raw in f.items()} for f in filas]


_PERIODOS = {"mes": 7, "anio": 4}
_FECHA_CONTRATOS = "public contratos.fecha_inicio_new"


def _sumar_por_periodo(
    filas: list[dict[str, Any]], medidas: list[str], largo: int
) -> list[dict[str, Any]]:
    """Add the daily rows up by month (largo=7) or year (largo=4)."""
    totales: dict[tuple, dict[str, Any]] = {}
    for fila in filas:
        fecha = fila.get(_FECHA_CONTRATOS)
        llave = {k: v for k, v in fila.items() if k not in medidas}
        llave[_FECHA_CONTRATOS] = fecha[:largo] if isinstance(fecha, str) else fecha
        total = totales.setdefault(tuple(llave.items()), {**llave, **{m: 0 for m in medidas}})
        for medida in medidas:
            total[medida] += fila.get(medida) or 0
    return sorted(totales.values(), key=lambda f: str(f[_FECHA_CONTRATOS]))


async def query_indicador_por_periodo(
    indicador: str,
    campos: list[str],
    periodo: str,
    filtros: dict[str, str] | None = None,
    limite: int = _DEFAULT_ROW_LIMIT,
    fuente: str = "sut",
) -> dict[str, Any]:
    """query_indicador for "contratos", with its daily dates added up by period."""
    medidas = [c for c in campos if c.endswith(("[medida]", "[suma]"))]
    if (fuente, indicador) != ("sut", "contratos") or _FECHA_CONTRATOS not in campos:
        raise ValueError(
            f'periodo solo aplica a indicador="contratos" con "{_FECHA_CONTRATOS}" en campos.'
        )
    if not medidas or any("promedio" in m.lower() or "%" in m for m in medidas):
        raise ValueError("periodo necesita una medida que se pueda sumar, como una cantidad.")
    result = await query_indicador(
        indicador, campos, filtros=filtros, limite=_MAX_ROW_LIMIT, fuente=fuente
    )
    if result["truncado"]:
        raise ValueError(
            f"Hay más de {_MAX_ROW_LIMIT} filas diarias y sumarlas incompletas daría totales "
            "falsos: acota con filtros (p. ej. un cantón)."
        )
    filas = _sumar_por_periodo(result["filas"], medidas, _PERIODOS[periodo])
    result.update(
        {
            "filas": filas[:limite],
            "periodo": periodo,
            "limite": limite,
            "truncado": len(filas) > limite,
        }
    )
    return result


async def query_indicador(
    indicador: str,
    campos: list[str],
    filtros: dict[str, str] | None = None,
    limite: int = _DEFAULT_ROW_LIMIT,
    fuente: str = "sut",
) -> dict[str, Any]:
    """
    Run a live query against one SUT dashboard's semantic model -- any
    combination of the columns/measures/date-levels from
    get_indicador_schema, not just what one specific visual displays
    (this is what makes e.g. month x industry possible even though no
    single chart in the dashboard shows it broken down that way).

    Args:
        indicador: A key from list_indicadores(fuente).
        campos: Field labels exactly as returned by get_indicador_schema
            (e.g. "public contratos.nombre_padre_activ_econ_empresa",
            "Medidas.Cantidad de Contratos [medida]").
        filtros: Optional {campo: valor} equality filters (a plain-column
            campo, not a measure/hierarchy). Values are matched as text.
        limite: Row cap (server-side, via the query's own DataReduction
            window) -- keep well under the platform's context budget.
        fuente: "sut" (default), "judicatura", "cfn", "iess" or "pnd".
    """
    info = _lookup(indicador, fuente)
    base = info.get("base", _BASE)
    if not campos:
        raise ValueError("Se requiere al menos un campo en 'campos'.")
    _require_campos(fuente, indicador, campos, filtros or {})
    limite = max(1, min(int(limite), _MAX_ROW_LIMIT))

    bootstrap = await _get_bootstrap(info["resource_key"], indicador, base)
    campos_by_label = bootstrap["campos"]

    def resolve(label: str) -> dict[str, Any]:
        spec = campos_by_label.get(label)
        if spec is None:
            raise ValueError(
                f"Campo '{label}' no existe en '{indicador}'. "
                "Usa get_sut_indicador_schema para ver los campos válidos."
            )
        return spec

    select_specs = [resolve(c) for c in campos]

    alias_by_entity: dict[str, str] = {}
    entities: list[dict[str, Any]] = []

    def alias_for(entity: str) -> str:
        alias = alias_by_entity.get(entity)
        if alias is None:
            alias = chr(ord("a") + len(alias_by_entity))
            alias_by_entity[entity] = alias
            entities.append({"Name": alias, "Entity": entity, "Type": 0})
        return alias

    select_items = [_build_select_item(spec, alias_for(spec["entity"])) for spec in select_specs]

    where: list[dict[str, Any]] = []
    untyped_numeric: list[str] = []
    for label, valor in (filtros or {}).items():
        fspec = resolve(label)
        if fspec["kind"] != "column":
            raise ValueError(f"El filtro '{label}' debe ser una columna, no una medida/jerarquía.")
        if not fspec.get("data_type") and _looks_numeric(valor):
            untyped_numeric.append(label)
        alias = alias_for(fspec["entity"])
        where.append(
            {
                "Condition": {
                    "In": {
                        "Expressions": [
                            {
                                "Column": {
                                    "Expression": {"SourceRef": {"Source": alias}},
                                    "Property": fspec["property"],
                                }
                            }
                        ],
                        "Values": [[{"Literal": {"Value": _literal_value(fspec, valor)}}]],
                    }
                }
            }
        )

    query: dict[str, Any] = {"Version": 2, "From": entities, "Select": select_items}
    if where:
        query["Where"] = where

    body = {
        "version": "1.0.0",
        "queries": [
            {
                "Query": {
                    "Commands": [
                        {
                            "SemanticQueryDataShapeCommand": {
                                "Query": query,
                                "Binding": {
                                    "Primary": {
                                        "Groupings": [
                                            {"Projections": list(range(len(select_items)))}
                                        ]
                                    },
                                    "DataReduction": {
                                        "DataVolume": 4,
                                        "Primary": {"Window": {"Count": limite}},
                                    },
                                    "Version": 1,
                                },
                                "ExecutionMetricsKind": 1,
                            }
                        }
                    ]
                },
                "QueryId": "",
                "ApplicationContext": {
                    "DatasetId": bootstrap["dataset_id"],
                    "Sources": [
                        {"ReportId": str(bootstrap["report_id"]), "VisualId": "ecuador-datos-mcp"}
                    ],
                },
            }
        ],
        "cancelQueries": [],
        "modelId": bootstrap["model_id"],
    }

    async with base_client(
        base,
        headers={
            "Content-Type": "application/json;charset=UTF-8",
            "X-PowerBI-ResourceKey": info["resource_key"],
        },
    ) as session:
        payload = await _post_querydata_with_retry(
            session, f"{base}/public/reports/querydata?synchronous=true", body
        )

    _raise_on_query_error(payload)
    result = payload["results"][0]["result"]
    if "data" not in result or "dsr" not in result.get("data", {}):
        filas: list[dict[str, Any]] = []
    elif "descriptor" not in result["data"]:
        # Seen on the CFN report (2026-11-07): some field combinations (e.g. a
        # column with a [suma] of a table the visuals never aggregate) come
        # back with rows but no descriptor to name them. Say so instead of a
        # KeyError deep in the decoder.
        raise ValueError(
            "Power BI no devolvió la descripción de columnas para esa combinación de "
            "campos. Prueba con campos de la misma tabla o con una [medida] en lugar "
            "de un [suma] (ver get_sut_indicador_schema)."
        )
    else:
        filas = _decode_dsr(result["data"])

    out: dict[str, Any] = {
        "indicador": indicador,
        "fuente": fuente,
        "nombre": info["nombre"],
        "campos": campos,
        "filas": _rows_by_campo(campos, select_specs, filas),
        "limite": limite,
        # The window cap filled up: Power BI reports no "more rows" signal,
        # so hitting the cap exactly is the only hint the result is partial.
        "truncado": len(filas) >= limite,
    }
    if "nota" in info:
        out["nota"] = info["nota"]
    repetidas = _repeated_totals(select_specs, filas)
    if repetidas:
        out["aviso"] = (
            ", ".join(f"'{p}'" for p in repetidas)
            + f" trae el mismo valor en las {len(filas)} filas: probablemente es el total "
            "general repetido, porque esa medida no se desagrega por los campos pedidos. No lo "
            "uses como cifra de cada fila; prueba con campos de la misma tabla que la medida."
        )
    por_grupo = _repeated_within_groups(select_specs, filas)
    if por_grupo:
        out["aviso"] = " ".join(
            [
                *([out["aviso"]] if repetidas else []),
                *(
                    f"'{medida}' no cambia con '{campo}': cada total se repite en todas sus "
                    "categorías, probablemente porque esa medida no se desagrega por ese campo. "
                    f"No sumes esas filas ni las uses como cifra por '{campo}'."
                    for medida, campo in por_grupo
                ),
            ]
        )
    if not filas and untyped_numeric:
        out["aviso"] = (
            "Sin filas: el filtro numérico sobre "
            + ", ".join(f"'{c}'" for c in untyped_numeric)
            + " se envió como texto porque no se pudo determinar el tipo de la columna; "
            "si la columna es numérica (p. ej. un año) no coincidirá con ningún valor."
        )
    return out


def _data_shape_error(result: dict[str, Any]) -> str | None:
    """The error of a query the model accepted but could not run. It comes in
    dsr.DataShapes[]["odata.error"], in place of the usual dsr.DS."""
    for shape in ((result.get("data") or {}).get("dsr") or {}).get("DataShapes") or []:
        error = shape.get("odata.error")
        if not error:
            continue
        message = error.get("message")
        texto = message.get("value") if isinstance(message, dict) else message
        # "Failed to execute the DAX query." says nothing; the cause is here.
        detalles = [v["details"] for v in error.get("azure:values") or [] if v.get("details")]
        partes = [p for p in (texto, *detalles) if p]
        return re.sub(r"</?oii>", "", " ".join(partes)) or error.get("code") or "error sin detalle"
    return None


def _raise_on_query_error(payload: Any) -> None:
    """Power BI answers HTTP 200 to a rejected query, with an error object
    where the rows would be. Surface it instead of reporting zero rows."""
    # The tool layer maps ValueError to a user-facing error, so a non-object
    # body is reported the same way as a rejected query, not as a TypeError.
    error = payload.get("error") if isinstance(payload, dict) else "respuesta no es un objeto JSON"
    results = payload.get("results") if isinstance(payload, dict) else None
    if error is None and isinstance(results, list) and results:
        first = results[0] if isinstance(results[0], dict) else {}
        result = first.get("result") or {}
        error = first.get("error") or result.get("error") or _data_shape_error(result)
    if error is not None:
        if isinstance(error, dict):
            detail = (
                error.get("message") or error.get("code") or json.dumps(error, ensure_ascii=False)
            )
        else:
            detail = str(error)
        raise ValueError(f"Power BI rechazó la consulta: {detail}")
    if not isinstance(results, list) or not results or not isinstance(results[0], dict):
        raise ValueError("Power BI devolvió una respuesta sin 'results'.")
