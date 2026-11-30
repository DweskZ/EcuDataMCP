# Research — Vigésimo tercera a trigésima pasada

Parte de [RESEARCH.md](../RESEARCH.md), el índice de las notas de investigación.

## Vigésimo tercera pasada — barrido del catálogo CKAN nacional (98+ organizaciones) buscando fuentes de alto valor sin explorar (2026-09-09)

**Pedido de Daniel:** "un scan de datos ecuatorianos útiles o importantes, ¿qué hay por ahí?" — no un pedido de construir nada todavía, sino de mapear el terreno. Método: `search_organizations` (herramienta genérica CKAN ya construida) con página vacía y `page_size=100` para listar organizaciones por número de paquetes, más `search_datasets`/`list_dataset_resources` y `WebFetch`/`WebSearch` dirigidos para verificar en vivo (no solo el conteo de paquetes) los candidatos más prometedores. La lista de organizaciones devolvió `"posiblemente_hay_mas": true` con 100 resultados — el portal declara "más de 98 instituciones" en su propia página de bienvenida, así que este barrido cubrió la primera página completa pero no está confirmado que sea exhaustivo; una pasada futura debería paginar hasta agotar el listado.

### Hallazgo principal: ya hay contenido rico y sin explorar dentro del catálogo CKAN genérico, no fuera de él

El patrón repetido en este proyecto (INEC, BCE, Superbancos) es que CKAN es solo "la punta" y el valor real vive en el portal propio de cada institución. Este barrido encontró el caso inverso en varios casos: organizaciones con **decenas o cientos de paquetes CKAN genuinos, actualizados, y nunca antes buscados por este proyecto** porque nadie había preguntado por ellas específicamente. Ya son accesibles hoy con las tools genéricas existentes (`search_datasets`, `list_dataset_resources`, `preview_resource_data`, `download_resource`) — no hace falta ningún cliente nuevo, solo saber que existen.

**Autoridad Portuaria de Puerto Bolívar (APPB) — 246 paquetes, el conteo más alto de todo el barrido.** Verificado en vivo (`WebFetch` sobre la página de la organización): reportes mensuales reales de tráfico de buques (internacional, nacional, cruceros), carga de importación/exportación (general y contenedorizada), productos principales importados/exportados con país de origen/destino y tonelaje métrico, y obras de inversión de operadores privados — patrón de ~6 reportes estandarizados por mes, en ODS/CSV/XLSX, con fechas de actualización progresando cronológicamente hasta agosto de 2026. Es información de comercio exterior/logística portuaria que ninguna otra fuente de este proyecto cubre (BCE cubre comercio exterior agregado a nivel de país, no tráfico portuario). No mencionado en ningún lugar del roadmap hasta ahora.

**Ministerio del Interior — Homicidios Intencionales, ya reachable hoy, verificado con la tool real.** `search_datasets(query="homicidios intencionales")` (la tool MCP de producción, no una simulación) devuelve el dataset completo: 4 archivos XLSX — el acumulado mensual 2026 (enero-julio), la serie histórica 2014-2025, y dos diccionarios de variables (uno de ellos de 93 MB, microdatos 2014-2024) — `metadata_modified` 2026-08-19, organización `ministerio-del-interior`. Actualizado mensualmente y con historial real. Dato de seguridad ciudadana genuinamente valioso, cero código nuevo necesario.

**Otras organizaciones con conteo de paquetes alto y sin buscar antes en este proyecto** (conteo de paquetes vía `search_organizations`, contenido no verificado archivo por archivo todavía — candidatos para una pasada futura, no confirmados como valiosos más allá del conteo):
- SRI-Servicio de Rentas Internas (CKAN genérico): 127 — separado del scraper dedicado `search_sri_datasets`/`search_sri_estadisticas_recaudacion`; podría tener contenido no cubierto por esos dos.
- Ministerio de Economía y Finanzas (CKAN genérico): 97 — separado del scraper dedicado `search_mef_fiscal` (76 XLSX); mismo caso.
- Instituto Nacional de Economía Popular y Solidaria (IEPS): 106 — nunca buscado.
- Corporación del Seguro de Depósitos, Fondo de Liquidez y Fondo de Seguros Privados (COSEDE): 88 — estabilidad financiera, ángulo que ninguna otra fuente del proyecto cubre.
- Instituto Público de Investigación Acuicultura y Pesca (IPAIP): 70 — investigación pesquera/acuícola, nunca buscado.
- Ministerio de Agricultura y Ganadería (CKAN genérico): 69 — separado de SIPA (el portal propio de MAG ya cubierto); podría tener contenido no cubierto por SIPA.
- CENACE (45) y CNEL EP (40) — ya cubiertos vía datasets CKAN genéricos, confirmado en el roadmap existente (Hecho, sector eléctrico).

### Instituciones con portal propio más rico que su presencia en CKAN — candidatos reales a construir

**Consejo de la Judicatura — solo 1 paquete en CKAN, pero un portal de estadística judicial real y sin explorar.** Verificado en vivo (`WebFetch` sobre `fsweb.funcionjudicial.gob.ec/estadisticas/datoscj/portalestadistica.html`): un dashboard público, sin login visible, con actualización mensual, cubriendo causas, audiencias, productividad de jueces, violencia/femicidio, medidas de protección, mediación, servicios notariales, remates judiciales, causas laborales por juez. No se confirmaron formatos de descarga (CSV/XLSX) desde el texto extraído — parece ser un dashboard interactivo (posible Power BI o visor propio), así que antes de construir haría falta una pasada con browser real para encontrar el mecanismo de exportación real, mismo patrón que se usó para desencriptar los widgets Power BI de `search_sut_indicadores` (Ministerio del Trabajo). No mencionado en el roadmap hasta ahora — dato de justicia/gobernanza genuinamente valioso.

**Ministerio de Salud Pública — 8 paquetes en CKAN, portal propio con más detalle.** `salud.gob.ec/datos-abiertos/` (plataforma de datos COVID-19 con casos por semana epidemiológica) y `salud.gob.ec/direccion-nacional-de-vigilancia-epidemiologica-gaceta-epidemiologica/` (Gacetas de Indicadores, archivo 2012-2026) y `salud.gob.ec/geosalud-en-cifras/`. Ya estaba en el roadmap como "sin pasada de contenido completa" (Séptima pasada); este barrido confirma sub-objetivos concretos (gacetas epidemiológicas con archivo histórico) en vez de solo "dominio vivo".

**Ministerio de Turismo — 5 paquetes en CKAN (catastro turístico), portal "Turismo en Cifras" con más detalle.** `servicios.turismo.gob.ec/turismo-en-cifras/` — entradas/salidas internacionales de turistas por nacionalidad, actualización mensual, cuatro segmentos (indicadores económicos OMT, inteligencia de mercado, oferta turística, boletines estadísticos). Nunca mencionado en el roadmap.

### Candidatos de menor prioridad, evaluados y descartados de este barrido (no del proyecto)

- **SENAGUA/agua.gob.ec** — solo 1 dataset real en CKAN ("Autorizaciones del Recurso Hídrico"); la organización CKAN antigua `senagua-insteliminada` tiene 0 paquetes (eliminada/fusionada en ARCA, la Agencia de Regulación y Control del Agua). Bajo volumen, nicho.
- **MPCEIP (Ministerio de Producción, Comercio Exterior, Inversiones y Pesca)** — 8 paquetes CKAN (registro de artesanos/emprendedores) más boletines PDF de comercio exterior que ya reutilizan cifras del BCE. Solapamiento alto con lo que el proyecto ya cubre (BCE precios comex, SENAE recaudación aduanera); bajo valor incremental.

Ninguno de los hallazgos de esta pasada se construyó todavía — es un mapeo, no una implementación. Ver ROADMAP.md § Otras fuentes por explorar para las filas nuevas.

---

## Vigésimo cuarta pasada — revisión en vivo de todos los ítems pendientes de "Otras fuentes por explorar" (2026-09-09)

**Pedido explícito de Daniel: "investiga los ítems de investigación pendientes en los documentos, no omitas nada."** Esta pasada recorre uno por uno los ítems de la tabla "Otras fuentes por explorar" y "Otros ítems parciales" de ROADMAP.md, con verificación en vivo (`WebSearch`/`WebFetch`, y las tools CKAN genéricas de producción donde aplica) — no solo relectura de las notas existentes. Se documenta cada ítem, incluidos los que no cambiaron de estado, para que quede explícito qué se revisó y qué no.

### Correcciones reales a notas existentes

**IGM Geoportal — la nota "gated tras registro/login" está desactualizada o era parcial.** Verificado en vivo (`WebFetch` sobre `geoportaligm.gob.ec/portal/index.php/descargas/cartografia-de-libre-acceso/registro/`): la Cartografía Base Continua a escala 1:1'000.000 (2024) es de **acceso libre y gratuito, sin mención de registro obligatorio para la descarga**, en GeoPackage y Shapefile, con archivos de simbología (.qml/.lyr) y catálogo de objetos. El geoportal también expone **geoservicios WMS/WFS/WMTS** — el mismo patrón ya usado para INAMHI/SIPA en este proyecto. Limitación real que sí se confirma: la escala 1:1.000.000 es de nivel país, no catastral/detallada — puede que la cartografía de mayor resolución (la que originalmente motivó la nota de "gated") sí requiera registro, no se confirmó por separado. Antes de construir, verificar en vivo el endpoint WMS/WFS real (GetCapabilities) para confirmar que es tan directo como INAMHI.

**Cancillería — ya reachable hoy, no es un dominio sin explorar.** `search_organizations` (tool de producción) confirma la organización CKAN `ministerio-de-relaciones-exteriores-y-movilidad-humana` con **13 paquetes reales**: Apostillas y Legalizaciones, Visas, estadísticas de movilidad humana (anonimizadas por ley de protección de datos). Accesible hoy con las tools CKAN genéricas — la nota anterior ("sin pasada de contenido dedicada") ya no aplica; lo que falta, si acaso, es documentarlo como fuente conocida, no investigarlo.

**Calidad del aire de Quito — encontrado el archivo histórico real, pero bloqueado por la decisión ya tomada contra `.rar`.** La página `ambiente.quito.gob.ec/red-metropolitana-de-monitoreo-de-la-calidad-del-aire/` es solo un hub que enlaza a tres apps separadas: `aireambiente.quito.gob.ec` (el dashboard en tiempo real, probablemente SPA, sin confirmar), `iuv.quito.gob.ec` (índice UV) y **`datosambiente.quito.gob.ec`** — este último resultó ser el hallazgo real: un **archivo histórico de descarga directa** (no un dashboard ni un catálogo CKAN) con CO, NO2, O3, PM2.5, PM10, SO2 y datos meteorológicos (viento, humedad, presión, temperatura, radiación solar/UV, precipitación) **2004-2025**, más un documento de marco QA/QC. El obstáculo real no es técnico (no hace falta browser para esta parte) sino que **los archivos están en formato `.rar`** — exactamente el formato que este proyecto ya descartó explícitamente por riesgo de subprocess/CVE (ver Descartado). El dashboard en tiempo real (`aireambiente.quito.gob.ec`) sigue sin confirmar si necesita browser real.

**Vivienda MIDUVI — el dominio nuevo también falla, mismo patrón que el viejo.** El ministerio parece haberse renombrado a "Ministerio del Hábitat y Vivienda" con dominio `habitatyvivienda.gob.ec`; verificado en vivo que **también falla a nivel TLS**, pero de una forma reveladora: el certificado presentado es uno compartido que cubre otros ~25 dominios `.gob.ec` (agricultura, ambienteyenergia, defensa, salud, etc.) pero **no incluye `habitatyvivienda.gob.ec` en su lista de nombres alternativos** — un dominio mal configurado en la infraestructura TLS compartida del gobierno, no un servidor caído. Confirma que el problema documentado en la Séptima pasada no era específico del dominio viejo `miduvi.gob.ec`, sino algo más amplio en cómo este ministerio gestiona su TLS. Entidad relacionada `viviendaydesarrollourbano.gob.ec` ("Vivienda y Desarrollo Urbano EP") mencionada en las búsquedas pero no verificada en vivo todavía.

### Sub-objetivos concretos encontrados dentro de ítems ya conocidos

**SENESCYT — portal de estadísticas de educación superior no mencionado antes.** Además del registro de títulos bloqueado por captcha (ya documentado), `siau.senescyt.gob.ec/estadisticas-de-educacion-superior-ciencia-tecnologia-e-innovacion/` tiene contenido real descargable: fichas metodológicas, reportes de indicadores 2021/2022/2024, índice de competitividad, inventario de indicadores de ciencia/tecnología/innovación/saberes ancestrales, análisis de demanda laboral, y un estudio de impacto COVID-19 en educación superior — todos con fecha y tamaño de archivo visibles. Candidato real para ampliar la cobertura de SENESCYT más allá de CKAN + biblioteca.

**Superbancos — ubicado el área correcta para Balances/Solidez Financiera, mecanismo de extracción aún sin confirmar.** La búsqueda anterior (Séptima pasada) no tenía la URL exacta; esta pasada la ubica: `superbancos.gob.ec/estadisticas/portalestudios/` tiene una sección "Indicadores de Solidez Financiera" (`volumen-de-credito-2/` y páginas hermanas) con **series históricas desde enero de 2003**, catálogo financiero estandarizado desde 2015. Todavía no confirmado si es una lista de archivos estáticos (como Boletines Financieros Mensuales, ya cubierto) o una herramienta de consulta que exige parámetros de institución/fecha (como se sospechaba) — hace falta una pasada con browser real sobre esa URL específica antes de decidir.

**Datos legislativos — FCD tiene dos portales dedicados, no solo un interés temático.** `observatoriolegislativo.ec` (monitoreo de la Asamblea Nacional) y `ojoalconcejo.org` (monitoreo de concejos municipales) son propiedad y operación de la Fundación Ciudadanía y Desarrollo — plataformas reales, no solo informes PDF. No cambia la decisión de alcance de Daniel (sigue "puede no ser relevante"), pero si el alcance cambiara, estos dos son el punto de entrada concreto, no la Asamblea Nacional directamente.

**Fuentes internacionales — dos APIs concretas confirmadas, no solo nombres de instituciones.** CEPALSTAT tiene un **Open Data API** documentado en `estadisticas.cepal.org/cepalstat/web_cepalstat/openDataAPI.asp`. El FMI tiene una API SDMX 2.1/3.0 moderna y bien documentada en `data.imf.org` (Swagger, `datahelp@imf.org` como soporte) cubriendo International Financial Statistics (194 países, incluido Ecuador) — tipo de cambio, balanza de pagos, liquidez internacional, dinero y banca, tasas de interés, precios. Ambas mucho más concretas que la mención genérica "CEPALSTAT/FMI" que tenía el roadmap antes.

**Gremios privados — ASOBANCA Datalab confirmado como app Qlik, no una SPA genérica.** La URL real trae un parámetro `QlikTicket=` — es una aplicación **QlikView/QlikSense embebida** ("Clicstat"), con más de 30 indicadores internacionales y datos de 24 bancos privados/74 cooperativas, fuentes primarias declaradas (Superbancos, BCE, SEPS, INEC, FELABAN). Extraerla exigiría o bien la API del motor Qlik (WebSocket) o encontrar un endpoint de exportación — no confirmado en esta pasada, pero ahora se sabe exactamente qué tecnología hay que vencer.

### Confirmado sin cambios de fondo (revisado, sin hallazgo nuevo que amerite actualizar la nota existente)

- **CNE** — sin evidencia de que el bloqueo Incapsula haya cambiado; decisión sigue pendiente de Daniel (Playwright sí o no).
- **CORDES** — confirmado que es un think tank privado (fundado 1984) que publica libros/PDFs, sin evidencia de una base de datos pública o API. Bajo valor confirmado, no solo sospechado.
- **Nowcast / Encuesta de Expertos (BCE)** — confirmado que el BCE solo publica PIB trimestral con ~3 meses de rezago; no se encontró un producto de datos de "nowcast" oficial y en vivo (existen papers académicos de modelos de nowcasting para Ecuador, pero no son un dato que el BCE publique). El EMOE (`indice-de-expectativas-de-la-economia-indice`, ya cubierto vía `search_bce_indices`) es lo más cercano a una "encuesta de expectativas" real que existe hoy.
- **Prensa** — Fundamedios es real y activo (informe semestral 2026: 100 agresiones enero-junio, histórico desde 2007), pero su contenido es informes narrativos en PDF, no datasets estructurados descargables — encaja mejor con `read_pdf` puntual que con un tool de datos dedicado. SECOM parece ser una oficina de comunicación/relaciones con prensa, no un publicador de datos.
- **Permisos y portales municipales / Geoportales municipales** — `municipiosabiertos.gob.ec` confirma el marco de 221 GADs y que Cuenca, Quito y Riobamba son los más avanzados (Cuenca ya cubierto); no se encontró ninguna URL de GeoServer/ArcGIS nueva para Quito/Riobamba/Portoviejo/Ambato más allá de lo ya documentado en la Decimosexta pasada.
- **Registro Oficial** — confirmada la estructura del sitio (`registroficial.gob.ec`: ediciones ordinarias, suplementos, ediciones especiales, edición constitucional, edición jurídica, índice mensual, buscador visible), pero no se confirmó el mecanismo exacto de descarga por fecha ni si requiere login — sigue necesitando una pasada con browser real antes de decidir.
- **Sector eléctrico (`reportes.arconel.gob.ec`) y AIP GEN/ENR/AMDT** — no se revisaron de nuevo en esta pasada: ya están completamente mapeados y lo único pendiente es construir, no investigar (ver Vigésima y Vigésimo primera pasadas).
- **Archivo histórico de cortes de luz, SENESCYT registro de títulos, INEC preview de archivos grandes, CEPAL geoportal del censo** — no se encontró información nueva más allá de lo ya documentado; notas existentes se mantienen sin cambios.

---

## Vigésimo quinta pasada — CEPALSTAT, IADB Latin Macro Watch y World Bank/IADB DPI verificados en vivo (2026-09-09)

**Contexto:** Daniel citó un extracto de un paper que usa IFS (FMI), Latin Macro Watch (IADB) y la Database of Political Institutions (Banco Mundial/IADB) — preguntando si son fuentes reales y viables. Verificación en vivo de las tres, más CEPALSTAT (ya mencionado como pendiente de verificar en la Vigésimo cuarta pasada).

**CEPALSTAT — API REST pública real, confirmada con una llamada de datos completa.** `api-cepalstat.cepal.org/apispec_1.json` es un spec OpenAPI 3 real (`CEPALSTAT API - Public`, sin `securityDefinitions` — confirmado sin autenticación). Endpoints bajo `/cepalstat/api/v1/`: `thematic-tree` (árbol completo de áreas/indicadores, 375 KB), e `indicator/{id}/{areas,data,dimensions,footnotes,metadata,publications,records,sources}`. Probado en vivo contra el indicador 4788 ("Total population, by sex"): `/areas` devuelve las áreas temáticas donde vive el indicador; `/data` devuelve un payload real de 2.5 MB con metadata completa (unidad, definición, metodología de cálculo) y los datos 1950-2100 para todos los países de la región. El endpoint `/data` acepta `lang` (en/es), `format` (json/xml/yaml/csv/excel) y `members` (para acotar por dimensión/país) — confirmado en el spec, no probado con un `indicator_id` de Ecuador específico todavía. Necesita un cliente dedicado (no es CKAN).

**IADB Latin Macro Watch — confirmado que vive en un portal CKAN estándar, no en una herramienta propietaria.** `data.iadb.org` responde a `/api/3/action/package_search` exactamente igual que `datosabiertos.gob.ec` (692 datasets totales en el portal, confirmado con una llamada real). El paquete `latin-macro-watch-dataset` tiene **665 recursos CSV**: desempleo, IPC, tipo de cambio nominal bilateral con USD, precios de importación/exportación, y (según los resultados de búsqueda) ingresos/gastos/balance fiscal por nivel de gobierno (gobierno central, gobierno general, sector público no financiero), en moneda local y USD, mensual/trimestral/anual desde 1990, para 26 países prestatarios del BID incluido Ecuador — exactamente el tipo de panel fiscal trimestral que cita el paper de Daniel.

**World Bank/IADB Database of Political Institutions (DPI) — mismo portal CKAN, dataset pequeño y manejable.** El paquete `the-database-of-political-institutions-dpi-2023` tiene solo 3 recursos: el codebook en PDF, y los datos completos en XLSX y CSV — ~180 países, 1975-2023, con fechas de elecciones, medidas de pesos y contrapesos, afiliación/ideología partidaria, y fragmentación de oposición y gobierno en el legislativo. Originalmente compilado por el Banco Mundial (2000), ahora alojado y mantenido por el BID en el mismo portal que Latin Macro Watch.

**Implicación de arquitectura:** como ambos datasets de IADB viven en un CKAN genuino, se podrían exponer agregando `source="iadb"` al cliente CKAN ya existente en este proyecto (mismo patrón que `source="cuenca"`/`"latacunga"` para los portales municipales) — sin necesidad de ningún scraper nuevo, solo apuntar el cliente genérico a una base URL distinta. CEPALSTAT, al ser una API REST propia (no CKAN), sí necesitaría un cliente dedicado nuevo, aunque más simple que la mayoría de los ya construidos en este proyecto (JSON limpio, sin autenticación, sin HTML que parsear).

Nada de esto se construyó todavía — verificación de viabilidad solicitada explícitamente por Daniel, no una implementación.

**Construido, 2026-09-10:** los dos candidatos IADB y CEPALSTAT, siguiendo
exactamente la implicación de arquitectura de arriba.

- **IADB (`source="iadb"`):** agregado a `_SOURCES` en
  `helpers/sources/ckan_client.py` junto con `helpers/env_config.py`
  (`https://data.iadb.org/api/3/action/`) — los 15 tools CKAN genéricos
  existentes (`search_datasets`, `get_dataset_info`,
  `list_dataset_resources`, etc.) funcionan contra este source sin ningún
  código nuevo por tool, solo el docstring de cada uno actualizado para
  mencionarlo. **Hallazgo nuevo no anticipado en la pasada anterior:** el
  perfil CKAN de `data.iadb.org` (esquema IDB DataCatalog) devuelve
  `title`/`notes`/`description` a nivel de paquete como un dict
  multilingüe (`{"es": ..., "en": ..., "fr": ..., "pt_BR": ...}`) en vez de
  un string plano — confirmado en vivo contra `package_show` del dataset
  `latin-macro-watch-dataset`. Los campos a nivel de recurso (`name`,
  `format`, `url`) siguen siendo strings planos. Sin normalizar, todas las
  tools existentes habrían impreso el dict crudo de Python donde esperaban
  un título. Resuelto con `_localize()`/`_localize_result()` en
  `ckan_client.py`, aplicado dentro de `_fetch_json` — colapsa a
  es→en→primer valor disponible, no-op para cualquier otro source donde el
  campo ya es un string. Verificado en vivo: `latin-macro-watch-dataset`
  (665 recursos) y el dataset DPI 2023 (3 recursos) ambos confirmados con
  el título en español correctamente resuelto.
- **CEPALSTAT (`search_cepalstat_indicadores`, `get_cepalstat_indicador`,
  `helpers/sources/cepalstat_client.py`):** confirmado en vivo el endpoint
  `/thematic-tree` (2.059 indicadores, no 2.059 de memoria — contado en
  vivo) y, contra el indicador 4788, que `members=<id>` acepta un solo id
  (no exige uno por dimensión) — pasar solo el id de país filtra
  correctamente sin restringir año/sexo, bajando el payload de 2.5 MB a
  ~85 KB. Cada fila de datos cruda llega como pares opacos
  `dim_<dimension_id>: <member_id>`; decodificados a etiquetas legibles
  (`"Sexo": "Mujeres"`) usando el bloque `dimensions` de esa misma
  respuesta, que lista todos los miembros de cada dimensión del indicador,
  no solo los que coinciden con el filtro. El nombre de dimensión trae un
  sufijo interno de esquema de clasificación ("País__ESTANDAR") que se
  recorta para mostrar solo "País". `download_bytes` (mismo límite de 5 MB
  que el resto del proyecto) en vez de un `httpx.get` sin límite, porque
  CEPALSTAT no tiene su propio mecanismo de límite de tamaño y un indicador
  sin filtrar puede superar unos pocos MB.

---

## Vigésimo sexta pasada — verificación de duplicados antes de documentar Homicidios/Puerto Bolívar/Cancillería como "ya reachable" (2026-09-10)

**Contexto:** Daniel preguntó explícitamente si estas tres ya tenían cobertura por otro portal del proyecto antes de marcarlas como Hecho — verificación de duplicados, no investigación desde cero.

**Homicidios Intencionales vs. `search_cnig_femicidios` — no es duplicado.** El docstring de `search_cnig_femicidios` ya advertía que el PDF de CNIG "states its figures are compiled from ... Ministerio del Interior source data" — señal real de posible superposición. Confirmado que no lo es: CNIG publica un snapshot PDF fechado (contenido cortado en abril 2023) de un subconjunto específico, "Femicidios y Homicidios Intencionales **de Mujeres**" — solo víctimas mujeres. El dataset de Interior (`ministerio-del-interior`, organización CKAN con 6 paquetes confirmados en vivo) es el total nacional por todas las víctimas, en XLSX nativo, con mensual 2026 + histórico 2014-2025 + microdatos 2014-2024 (93 MB) — más amplio, más actual, y en mejor formato. Complementario, no redundante.

**Puerto Bolívar vs. cualquier otra fuente — no hay superposición, pero sí una fuente nueva encontrada sin buscarla.** `list_organizations(query="puerto")`/`query="bolivar")` solo devuelve `autoridad-portuaria-de-puerto-bolivar-appb`. Pero `query="portuaria"` reveló dos organizaciones más, nunca documentadas: `autoridad-portuaria-de-guayaquil-apg` (6 paquetes: distributivo de personal, remuneración mensual, buques por muelle, tonelaje y contenedores de importación/exportación) y `apm` (11 paquetes) — que resultó ser la **Autoridad Portuaria de Manta**, no APM Terminals como sugiere el slug (confirmado por el campo `title` real de la organización): buques arribados, TEUs, carga, vehículos, turistas. Las tres autoridades portuarias principales del país tienen organización CKAN real, no solo Puerto Bolívar.

**Cancillería vs. `search_tramites`/`get_tramite_estadisticas` — adyacente, no duplicado.** `tools/search_tramites.py` ya mapea la institución "6" (Ministerio de Relaciones Exteriores) para pasaporte/apostilla/visa — señal real de posible superposición. Confirmado que no lo es: esas tools dan tiempos de atención y quejas por trámite individual (métricas de servicio de gob.ec), no los registros administrativos en sí. La organización CKAN (`ministerio-de-relaciones-exteriores-y-movilidad-humana`, 13 paquetes confirmados en vivo) es más rica de lo documentado en la Vigésimo cuarta pasada: 9 paquetes de "Registro Movilidad Humana" desagregados (Visas, Apostillas y Legalizaciones, Órdenes de Cedulación, Actos Notariales, Pasaportes de Emergencia, Certificado de Migrante Retornado, Naturalizaciones, Solicitantes de Refugio, Histórico Refugiados Anuales), más Autorización de salida de menores, Presupuesto de Misiones Diplomáticas y Ayuda y financiamiento internacional — datos administrativos reales, no estadísticas de servicio.

**Conclusión:** las tres fuentes quedan confirmadas como Hecho sin cliente dedicado (ver ROADMAP.md), con la adyacencia a tools existentes documentada explícitamente para que no se confunda con duplicación en una lectura futura. Bono: dos organizaciones portuarias nuevas (APG, APM/Manta) encontradas sin haber sido buscadas explícitamente.

**SRI genérico y MEF genérico — mismo chequeo, confirmados no duplicados.** `sri-servicio-de-rentas-internas` (127 paquetes) no se superpone con `search_sri_datasets`/`search_sri_estadisticas_recaudacion` (RUC por provincia, catastro de contribuyentes, comprobantes CEL, vehículos, índice de actividad empresarial — contenido distinto); único solape posible sin confirmar es el nivel de agregación de "Recaudación de Impuestos - YYYY" (anual) contra el mensual ya cubierto. `ministerio-de-economia-y-finanzas` (97 paquetes) no se superpone con `search_mef_fiscal` (metodología GFSM) — cubre ejecución de nóminas/PGE/distributivo de remuneraciones, un ángulo de nómina que `search_mef_fiscal` no toca; aparenta desactualizado desde mediados de 2025.

**IEPS, COSEDE, IPAIP — confirmados no duplicados, mismo chequeo.** IEPS (106 paquetes) es una institución distinta de SEPS (fomento vs. regulación). COSEDE (88 paquetes, seguro de depósitos) no se superpone con Superbancos ni SEPS. IPAIP (70 paquetes) es un índice de publicaciones científicas por especie — no hay ninguna otra fuente de pesca/acuicultura en el proyecto.

**MAG genérico — las dos preguntas abiertas, resueltas con evidencia directa (2026-09-10, mismo día).** Descargado el contenido completo de dos paquetes representativos:

- **Precios de agroindustrias — NO contradice la decisión "Descartado" de la Duodécima pasada.** Esa decisión evaluó específicamente "precios mayoristas" de SIPA (Mercado Mayorista Quito/Guayaquil/Cuenca, documentos regulatorios de piso/techo sin historia, sobreescritos cada vez). El paquete `mag` "Precios promedio mensuales de agroindustrias correspondientes a extractoras de aceite" es un producto completamente distinto: precios pagados por plantas procesadoras a productores (aceite, cacao, café, granos, azúcar), con nota explícita "Datos desde el año 2012" y recursos reales por mes confirmados desde 2022 hasta agosto 2026 (16-22 recursos por paquete, no una sola instantánea). Los dos conceptos de precio (mayorista/minorista vs. productor/planta) no son la misma serie — la decisión anterior queda intacta porque nunca evaluó esta.
- **Los mapas SÍ duplican el Geoportal de SIPA — confirmado con coincidencias de título exactas, no solo con un host compartido.** Verificación inicial (un solo recurso de "Zonificación Agroecológica del cultivo de Aguacate Hass" apuntando a `geoportal.agricultura.gob.ec/geonetwork/...`) extendida a los 54 paquetes tipo "mapa" del catálogo `mag`: 49 de 54 (91%) tienen al menos un recurso cuya URL apunta a ese mismo geoportal. Un primer intento de cruce por coincidencia de substring exacto contra las 277 capas reales de `search_sipa_geoportal_capas` dio 0 coincidencias — **resultó ser un bug en la lógica de comparación (substring demasiado estricto), no evidencia de que no haya solape.** Repetido con búsquedas por palabra clave directamente contra el catálogo real de SIPA, aparecen coincidencias exactas de título: "Mapa de Susceptibilidad a Inundaciones Ecuador Continental, escala 1:25.000, 2024" (idéntico palabra por palabra en ambos catálogos), "Zonificación agroecológica del Aguacate Hass", "Capacidad de uso de las tierras", "Conflictos de uso de las tierras", "Cobertura y uso de la tierra", "Aptitud biofísica para el uso de maquinaria agrícola" — y toda la familia "Zonificación agroecológica del [cultivo]" existe en ambos catálogos, cultivo por cultivo (confirmado para banano, aguacate, y más). Construir un scraper separado para estos paquetes CKAN duplicaría contenido ya servido en vivo por el geoportal; los XLSX/CSV descargables de estos paquetes son, en el mejor caso, un export estático de la misma capa, no dato nuevo.

Con esto, MAG genérico queda documentado en ROADMAP.md con ambas respuestas resueltas, no como pregunta abierta.

**`get_organization_info` ganó un parámetro `query` (2026-09-10).** Pedido explícito de Daniel ("include them in the MCP") tras verificar SRI/MEF/IEPS/COSEDE genéricos: el tool ya existía y ya los cubría técnicamente, pero truncaba a 25 datasets incluso en `format=json` — insuficiente para navegar una organización de 97-127 paquetes sin adivinar. Ahora filtra por texto (accent-insensitive) contra el título de cada dataset, y `format=json` devuelve el total real sin truncar; `format=text` sigue capado (60) con aviso de cuántos más hay. No se construyeron tools dedicados por-ministerio para SRI/MEF genéricos — habría duplicado este mismo tool con un `organization_id` fijo, contra el objetivo explícito del proyecto de reducir duplicación en la superficie pública (ver MCP_ARCHITECTURE.md).

**Gacetas de Inmunoprevenibles del MSP — construido (2026-09-10).** Investigación inicial disparada por Daniel preguntando específicamente por "gacetas inmunoprevenibles". Confirmado en vivo: `salud.gob.ec` expone la API REST estándar de WordPress (`/wp-json/wp/v2/posts`, sin auth) — buscar "inmunoprevenibles" devuelve los 28 resultados reales en una sola página (`X-WP-Total: 28`, `X-WP-TotalPages: 1` con `per_page=100`), de los cuales filtrar por slug con prefijo `gacetas-inmunoprevenibles` da exactamente las páginas de archivo reales: 9 páginas (2019, 2021, "2022-2", 2023, 2024, 2025, 2026, la página sin sufijo ≈2020-2021, y una página "-2" vacía sin PDFs). Cada página de archivo es una tabla Gutenberg plana con links `<a href="...pdf">` — más simple que el patrón download-monitor usado en otras fuentes de este proyecto. Confirmado en vivo: 362 PDFs tras deduplicar por URL (las páginas se solapan en los bordes de año, p. ej. SE-52/53 aparecen en la página saliente y en la entrante bajo nombres de archivo distintos). **El nombre de archivo cambió al menos 5 veces** a lo largo del archivo (`INMUNO_NN_YYYY.pdf` → `INMUNO-SE-NN.pdf` → `Inmunoprevenibles-SE-NN.pdf` → `GACETA-GENERAL-INMUNOPREVENIBLES-SE-NN.pdf` → `Eventos-Inmunoprevenibles-CT_-DNVE-SE-NN.pdf` → `Gaceta-EPV-SE-NN.pdf`) — `semana` se extrae con una regex "SE" tolerante a todos estos; `anio`/`mes` vienen de la ruta `/uploads/YYYY/MM/`, que se mantuvo estable aunque el nombre de archivo no. Desde 2024 algunas semanas traen un reporte complementario por enfermedad específica (confirmado: "tosferina"), detectado por palabra clave en el nombre de archivo, no asumido como el único caso posible. Construido como `search_gacetas_inmunoprevenibles` (`helpers/msp_gacetas_inmunoprevenibles_client.py`), con descubrimiento de páginas dinámico (vía la API REST, no una lista de años hardcodeada) para que los años futuros aparezcan solos. **Descubrimiento colateral, no perseguido:** el MSP publica otras series de gacetas semanales en paralelo bajo el mismo patrón — "gacetas-vectoriales-2026", "gacetas-de-enfermedades-de-la-piel-o-reemergentes-2026", "gaceta-indicadores-2026", y una serie más amplia "Gacetas Epidemiológicas" (`gacetas-epidemiologicas-2`) distinta de inmunoprevenibles — ninguna construida todavía, documentadas como pendiente en ROADMAP.md.

**Mapeo completo de la familia de gacetas del MSP (2026-09-10, mismo día).** Búsquedas dirigidas contra `/wp-json/wp/v2/posts` por término confirmaron 6 series adicionales reales, cada una con al menos una página de archivo funcional (verificado con conteo real de PDFs en la página `2026` de cada una):

- **Vectoriales** (dengue/malaria/chikungunya): `gacetas-vectoriales-2017` a `-2026`, la serie con más historia (10 años); página 2026 confirmada con 35 PDFs (`ETV_Gaceta_35.pdf`).
- **Enfermedades de la Piel o Reemergentes** (incluye Hansen/lepra, confirmado por nombre de archivo): `informacion-de-enfermedades-de-la-piel-o-reemergentes-2025`, `gacetas-de-enfermedades-de-la-piel-o-reemergentes-2026`; página 2026 con 31 PDFs (`Hansen-SE-34.pdf`).
- **Gaceta Indicadores**: `gaceta-indicadores-2012`, `-2024`, `-2025`, `-2026`; página 2026 con 35 PDFs (`Indicadores-gaceta-2026-SE-35.pdf`).
- **Gaceta General** (parte de "Gacetas Epidemiológicas"): `gacetas-epidemiologicas-gaceta-general-2019` a `-2025`.
- **ETAS** (enfermedades transmitidas por alimentos/agua): `gacetas-epidemiologicas-etas-2024` a `-2026`.
- **IRAG** (infecciones respiratorias agudas graves): `gacetas-epidemiologicas-infecciones-respiratorias-agudas-gravesirag-2024` a `-2026`.
- **Brotes**: `gacetas-epidemiologicas-brotes-2021`, `-2023`, `-2023-2`.

Todas confirmadas con el mismo patrón de tabla Gutenberg que `helpers/msp_gacetas_inmunoprevenibles_client.py` ya sabe parsear — ninguna requeriría descubrir un mecanismo de scraping nuevo, solo generalizar el cliente existente (parametrizado por prefijo de slug/serie) en vez de duplicarlo 6 veces. Daniel decidió no construir esto ahora (2026-09-10); queda documentado en ROADMAP.md como el próximo candidato obvio si se retoma.

---

## Vigésimo séptima pasada — archivo histórico de cortes de luz (crisis 2024), segunda vuelta a fondo (2026-09-20)

**Pedido explícito de Daniel:** re-investigar a fondo el archivo histórico
de los cortes de luz programados de la crisis eléctrica de 2024 (ya tocado
de forma más superficial en la Octava pasada, § "Archivo histórico de
cortes de luz programados") y documentar. Todo lo de abajo se verificó en
vivo el 2026-09-20 con `curl`, el navegador del proyecto y búsquedas web —
no es una relectura de la Octava pasada, cambia la conclusión sobre CNEL y
agrega dos distribuidoras nuevas (Centrosur, EEASA) más un mecanismo de
enumeración real que la Octava pasada no había encontrado.

### EEQ (Quito) — confirmado vivo de nuevo, y el CMS identificado como Liferay

El PDF de referencia de la Octava pasada
(`eeq.com.ec/documents/d/empresa-electrica-quito/04-al-06-oct`) sigue
respondiendo `200`/`Content-Type: application/pdf` hoy. Inspeccionando las
cabeceras (`JSESSIONID`, redirect de `/documents/` a `/c/portal/login`) y
la home (`Server: nginx`, tema `classic-theme`, imports de
`frontend-js-react-web`) se confirma que el CMS es **Liferay DXP 7.x**, el
mismo motor ya identificado para SRI (`search_sri_datasets`) e IESS
(`document_library_display`) — un patrón que se repite un tercera vez en
el proyecto. **Nuevo intento de enumeración programática, sin éxito:**

- `/api/jsonws/*` (el módulo JSON Web Services clásico de Liferay 6/7) devuelve
  `500`/`{}` o redirige a la home — deshabilitado o no expuesto en esta
  instancia (normal en Liferay DXP moderno, que empuja hacia Headless APIs).
- `/o/headless-delivery/v1.0/sites` devuelve `404` — el módulo Headless
  Delivery no está desplegado públicamente en este sitio.
- `sitemap.xml` sí es real y público (`groupId=8361921`, varios `p_l_id`
  por layout), pero solo indexa **páginas** (Web Content, ej.
  `/w/hablemos-de-phishing`), no entradas de la Document Library — los PDFs
  de cortes no aparecen ahí.

**Enumeración real: motores de búsqueda, no la API del CMS.** Con
`site:eeq.com.ec/documents` (vía búsqueda web) aparecen decenas de slugs
adicionales a los ya conocidos de la Octava pasada — confirma que Google
indexó estas páginas cuando eran nuevas y ese índice es, hoy, la única vía
de enumeración viable (el listado real del CMS exige login). Slugs nuevos
confirmados en esta pasada: `21-06-2024`, `25-04-2024`, `30_04_2024`,
`26-04-2024`, `29_04_2024`, `nov-05-10`, `viernes-10-a-jueves-16`,
`lunes-20-martes-21`, `18-21-nov`, `09-a-13-2024`, `18-y-19-09-2024`,
`20-abril`, `17-04-2024`, `23-04-2024`, `24-27-28-30`, `6h-25-28` — sin
contar los ya conocidos (`04-al-06-oct`, `23-al-29-09-24`, `26-04-2024`,
`mf-09-10-nov`). El naming sigue sin patrón predecible (mezcla
`DD-MM-YYYY`, `DD_MM_YYYY`, rangos en prosa, abreviaturas de mes) —
confirma que construir esto exige indexar por búsqueda repetida
(variaciones de query por mes/quincena) en vez de adivinar URLs o listar
via API.

### Centrosur (Azuay/Cuenca) — hallazgo nuevo no visto en la Octava pasada, con enumeración real vía WordPress REST

La Octava pasada solo conocía 2 PDFs sueltos de Centrosur
(`Estadistica-2023.pdf`, `Informacion_pagina_web_2025_3T.pdf`). Esta pasada
encontró que Centrosur corre **WordPress** para su sitio institucional
(`www.centrosur.gob.ec`) y publicó ahí mismo el archivo real de la crisis:

- **Carpeta dedicada `wp-content/uploads/documentospdf/CortesEstiaje/`**
  ("estiaje" = temporada seca/de bajo caudal, el término técnico correcto
  que usa el sector para la causa hidrológica de la crisis) — confirmado
  en vivo que un archivo real ahí (`Cortes_19_20_ABRIL_2024_consolidado.pdf`)
  responde `200`. El listado de directorio da `403` (bloqueado, como es de
  esperar en cualquier Apache/nginx bien configurado), y estos archivos
  **no** están en el `wp_posts`/media library de WordPress — fueron
  subidos directo al filesystem, así que no aparecen en la API REST. Solo
  enumerables vía búsqueda web dirigida a esa carpeta.
- **PDFs sí registrados en la media library, enumerables por API real:**
  `www.centrosur.gob.ec/wp-json/wp/v2/media?search=<término>` funciona sin
  autenticación y devuelve `source_url` + fecha de subida. Confirmado en
  vivo: `search=Cortes` → 12 resultados (`X-WP-Total: 12`, incluye
  `Cortes_18_19_ABRIL_2024.pdf`, `Cortes-23-al-29-septiembre-2024.pdf`,
  más los PDFs "trabajos programados" de 2023 que no son de la crisis);
  `search=desconexion` → confirma además el patrón `DESCONEXION-*.pdf` como
  sinónimo real que hay que buscar aparte de "Cortes". **Esta es la primera
  distribuidora del proyecto con un mecanismo de enumeración
  verdaderamente programático (paginado, sin login, sin adivinar slugs)
  para al menos una parte de su archivo** — mejor que EEQ (Google-only) y
  mejor que CNEL (nada).
- **`nest.centrosur.gob.ec/cortes`** es una aplicación Angular
  ("Programación de cortes", bundles `main.*.js`/`runtime.*.js` con
  `xlsx.js`/`jszip.js`/`html2pdf.bundle.min.js` para exportar) — es la
  **herramienta de consulta vigente hoy**, no un archivo histórico; el
  link específico de sep-2024 encontrado por búsqueda web
  (`nest.centrosur.gob.ec/programacion-cortes/assets/pdfs/Cortes-23-al-29-septiembre-2024.pdf`)
  ya no existe como archivo estático — redirige (`301`) de vuelta a
  `/cortes`, la SPA reemplazó esa ruta. El dato real de sep-2024 sigue
  vivo, pero solo bajo el dominio principal (`www.centrosur.gob.ec/wp-content/...`),
  no bajo `nest.*`.

### EEASA (Ambato/Tungurahua) — dominio nuevo confirmado, pero hoy inalcanzable

Búsqueda web confirma PDFs reales de la crisis bajo
`eeasa.com.ec/content/uploads/2024/{mes}/...` (ej.
`Cortes-30-de-abril-Tungurahua.pdf`,
`Desconexiones-del-30-de-septiembre-al-06-de-octubre-Tungurahua-Actualizada.pdf`),
mismo patrón de carpeta por año/mes que EEQ/Centrosur/CNEL. **Pero
`www.eeasa.com.ec` no conecta en absoluto hoy** (`curl` con timeout de 25s:
"Failed to connect... Could not connect to server") — no es un bloqueo
TLS ni un 403, es que el host no acepta la conexión TCP en este momento.
Dato real y con URLs conocidas, pendiente de reintentar cuando el sitio
vuelva a responder.

### EERSSA (Loja) — 403 confirmado con tres métodos distintos, bloqueo real

La Octava pasada ya sospechaba un filtro de User-Agent sin confirmar. Esta
pasada lo descarta: `curl` simple, `curl` con User-Agent de Chrome real +
`Referer`, y el navegador del proyecto (IP y stack TLS distintos en cada
caso) dan los tres el mismo `403 Forbidden` de Apache sobre
`eerssa.gob.ec/eerssa/cortes/cortes_eerssa_2024.pdf` — un PDF real,
indexado y con URL conocida (`www.eerssa.gob.ec/eerssa/cortes/cortes_eerssa_2024.pdf`),
pero bloqueado a nivel de servidor para tráfico fuera de Ecuador (o alguna
otra regla de Apache) de forma consistente, no una casualidad de una sola
petición. Igual que `sisdatbi.arconel.gob.ec`, este es un bloqueo
confirmado, no falta de esfuerzo.

### CNEL (costa/Guayaquil) — la Octava pasada decía "página sobrescrita"; esta pasada confirma que el contenido no existe en absoluto, con la API REST propia de CNEL como evidencia

Corrección de dominio primero: `cnel.gob.ec` (sin más) falla TLS
(`SEC_E_WRONG_PRINCIPAL`, mismo patrón de certificado compartido de
`.gob.ec` ya documentado para `recursosyenergia.gob.ec` y
`habitatyvivienda.gob.ec`) — el dominio real y correcto es
**`cnelep.gob.ec`**. Con el dominio correcto:

- `www.cnelep.gob.ec/tag/corte-de-energia/` sí carga (`200`, aunque de
  forma intermitente — un segundo intento con User-Agent distinto dio
  timeout, y un tercer intento sin cambios volvió a dar `200`; hosting
  inestable, no un bloqueo). Confirma lo de la Octava pasada: solo
  muestra noticias de 2026, nada de 2024, sin paginación hacia atrás.
- **CNEL corre WordPress y su API REST está viva** — a diferencia de EEQ
  (Liferay, sin API pública) esto permitió una verificación mucho más
  fuerte que en la Octava pasada. El tag "CORTE DE ENERGÍA" existe como
  `tag_id=337`, pero `wp-json/wp/v2/posts?tags=337&after=2024-01-01&before=2024-12-31`
  devuelve **0 resultados** — ningún post de 2024 tiene ese tag hoy.
  Ampliando a **todos** los posts publicados entre 2024-09-15 y
  2024-12-25 (la ventana completa de la crisis), sin filtrar por tag:
  `X-WP-Total: 59`, y **ninguno de los 59 títulos** menciona corte,
  apagón, racionamiento, suspensión o programación. Búsquedas de texto
  completo (`?search=racionamiento`, `?search=cortes+de+energía`) sobre
  todo el histórico del sitio tampoco encuentran los anuncios de la
  crisis. **Conclusión más fuerte que la Octava pasada:** no es que la
  página de tag se sobrescribiera visualmente — los posts de los anuncios
  de la crisis 2024 no existen en la base de datos de WordPress de CNEL
  hoy, ni con tag, ni sin tag, ni por búsqueda. Consistente con el hallazgo
  ya documentado de que CNEL comunicó los cronogramas por "Unidad de
  Negocio" (provincia) vía links cortos de X (Twitter), no vía su propio
  CMS — y esos posts, si existieron, fueron borrados o nunca se crearon
  como entradas indexables.
- Único hallazgo real de archivo: `cnelep.gob.ec/wp-content/uploads/2024/04/Anexo-Corte-Marzo-24-signed-signed-1.pdf`
  es un anexo de un **proceso de contratación** (servicio técnico de
  cortes/reconexiones), no un cronograma de cortes programados — dato
  administrativo, no operativo, descartar para este propósito.

### Ministerio de Energía y Minas / Ambiente y Energía — aparece un sitio de agregación nacional, ya desaparecido, y el WAF bloquea su propia API

Búsqueda web reveló que el ministerio lanzó durante la crisis un **sitio
dedicado de consulta nacional de horarios de cortes**,
`energia-ecuador.com` ("Nuevo sitio web para revisar los horarios de
cortes de energía", anuncio archivado en `ambienteyenergia.gob.ec`) — esto
habría sido, de seguir vivo, la fuente agregada ideal (todas las
distribuidoras en un solo lugar). **Confirmado muerto:** el dominio ya no
resuelve en DNS (`Could not resolve host`) — infraestructura de crisis
desmontada después, como era de esperar. El propio dominio del ministerio
(`www.ambienteyenergia.gob.ec`) sí tiene varios posts de prensa sobre
anuncios de cortes (ej. "Condiciones hidrológicas permiten suspender
cortes de energía el 18 y 19 de diciembre"), pero **su `/wp-json/` está
bloqueado a nivel de conexión** *(ya no al 2026-09-29: responde con UA de
navegador, ver Trigésimo quinta pasada)* (`Recv failure: Connection was reset`, de
forma consistente en 3 intentos distintos, incluyendo una prueba mínima a
la raíz `/wp-json/`) — un WAF bloqueando el path completo, no solo
queries específicas. Los posts individuales sí son alcanzables por URL
directa (ya indexados por búsqueda web), solo no hay forma de enumerar el
catálogo completo vía su propia API.

### CENACE — el informe de rendición de cuentas 2024 está protegido y no es legible

`cenace.gob.ec/wp-content/uploads/downloads/2025/06/Informe-de-rendicion-de-cuentas-2024_CENACE_preliminar.pdf`
se descargó completo (1.8 MB) pero **es un PDF con protección de
permisos** — tanto `WebFetch` como el extractor de texto del proyecto
(`Read` sobre PDF) fallan con "PDF is password-protected". Si este informe
contiene una tabla de cumplimiento diario del plan de cortes por empresa
(mencionado como posible en resultados de búsqueda), queda bloqueado por
esta protección — no confirmado ni descartado, pendiente de una
herramienta que remueva la protección de permisos (`qpdf --decrypt` o
similar) antes de poder leerlo.

### Wayback Machine — disponibilidad intermitente confirmada hoy, ya no es "caído sin más"

La Octava pasada lo encontró con "Temporarily Offline" y no insistió. Hoy
se confirmó **inestabilidad real, no una caída fija**: una consulta al CDX
API dio `429 Too Many Requests` (el servicio respondiendo, solo
limitando), y ocho segundos después otra consulta dio `503` con la misma
página "Internet Archive services are temporarily offline" de la Octava
pasada. Es decir, Internet Archive sigue teniendo cortes de servicio
recurrentes en 2026 (consistente con problemas de infraestructura
públicamente reportados) — no es un bloqueo hacia este proyecto ni hacia
Ecuador. Reintentar con backoff/reintentos espaciados en vez de un solo
intento sería la única forma de aprovecharlo, especialmente para CNEL
(único caso donde de verdad hace falta, dado que EEQ/Centrosur ya tienen
archivo en vivo).

### Ranking actualizado de fuentes para este ítem

1. **Centrosur** — la mejor fuente después de esta pasada: parte de su
   archivo (`Cortes`, `desconexion`) es enumerable por API REST sin login,
   sin adivinar URLs; el resto (`CortesEstiaje/`) exige búsqueda dirigida
   pero está confirmado vivo.
2. **EEQ** — archivo completo confirmado vivo, pero sin API real; requiere
   iterar `site:eeq.com.ec/documents` con variaciones de query por
   mes/quincena para maximizar cobertura, aceptando que el índice de
   Google es el techo real de lo enumerable.
3. **EEASA** — URLs reales conocidas, dominio caído hoy; reintentar más
   adelante.
4. **CNEL** — confirmado sin archivo propio recuperable (ni WordPress ni
   tag ni búsqueda de texto encuentran los posts de la crisis); la única
   vía que queda es Wayback Machine con reintentos, tratado como
   experimento de baja probabilidad, no una fuente confiable.
5. **EERSSA** — bloqueado a nivel de servidor, confirmado con tres métodos
   distintos; sin ruta de acceso conocida desde fuera de Ecuador.
6. **CENACE/ARCONEL/Ministerio** — sin cronogramas granulares (ya sabido);
   el informe de rendición de cuentas de CENACE queda como pendiente
   aparte por estar protegido, no por falta de contenido confirmado.

**Conclusión:** el panorama es mejor de lo que documentó la Octava pasada
— además de EEQ, hay al menos dos distribuidoras más (Centrosur, EEASA)
con archivo real, y Centrosur aporta el primer mecanismo de enumeración
programática del proyecto para este ítem. CNEL, en cambio, queda más
categóricamente descartado que antes: no es una página sobrescrita, es
contenido que no existe en su base de datos actual.

**Construido 2026-09-21:** `search_centrosur_cortes`
(`helpers/sources/centrosur_cortes_client.py`), cubriendo la parte de este hallazgo
con enumeración real (Centrosur, vía `wp-json/wp/v2/media?search=...`) —
verificado en vivo contra la fuente real (8 PDFs en el archivo completo, 4
de la ventana sep-dic 2024). EEQ (sin API, requiere búsqueda web dirigida),
EEASA (dominio caído al momento de esta pasada) y CNEL (sin archivo
recuperable) quedan fuera de esta primera entrega — ver ROADMAP.md para el
resto pendiente.

---

## Vigésimo octava pasada — recuperado `energia-ecuador.com` (portal agregador nacional del Ministerio) vía Wayback Machine (2026-09-21)

**Pedido explícito de Daniel:** el agregador nacional del Ministerio de
Energía y Minas (`energia-ecuador.com`) mencionado en la Vigésimo séptima
pasada como "ya desaparecido" — "quiero ese agregador, buscalo de alguna
manera, es importante". Se insistió con Wayback Machine (que en la pasada
anterior estaba intermitente, 429/503) hasta obtener resultados reales.

**Encontrado y parcialmente recuperado.** El dominio en sí sigue muerto
(no resuelve en DNS), pero **sí existe un snapshot real y completo del
sitio en Wayback Machine**, del día de su lanzamiento:

- Título real: *"Ecuador Energia – Portal para actualización de
  racionamiento energético"* — confirma que era, efectivamente, el
  agregador nacional que el Ministerio anunció.
- Sitio WordPress + Elementor + **TablePress** (el plugin que renderiza
  tablas de datos directamente en el HTML servido, no vía API separada —
  a diferencia de la mayoría de fricciones JS de este proyecto, aquí el
  dato real está en la página misma, solo hay que parsear la tabla).
- El propio `wp-sitemap-posts-page-1.xml` archivado confirma **9 páginas,
  una por distribuidora**, todas con `lastmod` agrupado en 2024-04-23: EEQ,
  Centrosur, CNEL, Emelnorte, EEASA (bajo el slug
  `empresa-electrica-ambato-regional-centro-norte`), Empresa Eléctrica
  Azogues, Empresa Eléctrica Provincial Cotopaxi, Empresa Eléctrica
  Riobamba, y EERSSA (bajo el slug `empresa-electrica-regional-del-sur`) —
  la lista completa y exacta de qué cubría el portal, algo que no se sabía
  antes de esta pasada.

**Por qué solo una distribuidora es recuperable.** El rastreador de
Wayback Machine solo tuvo una ventana de ~48 horas (2024-04-23 22:57 a
2024-04-26) antes de que el sitio quedara detrás de un bloqueo Cloudflare
(`cdn-cgi/challenge-platform`) — confirmado con una consulta CDX a todo el
dominio filtrada a `statuscode:200`: de las 9 páginas de distribuidora,
**únicamente `empresa-electrica-quito/` fue capturada completa** (200,
2024-04-24). Las otras 8 no tienen ninguna captura 200 en ningún momento
(verificado con la API `wayback/available`, que solo devuelve capturas
exitosas: `archived_snapshots: {}` para las 9 páginas restantes probadas,
o solo `403` en la CDX cruda para las que sí tienen alguna captura). No
hay una versión posterior tampoco: la única captura posterior encontrada
(2025-04-30) es una página parking de 114 bytes que redirige a `/lander` —
el dominio expiró y fue absorbido por un parking service, confirmando que
el Ministerio desmontó la infraestructura después de la crisis en vez de
solo re-habilitar el rastreo.

**El dato recuperado (EEQ, 40 filas, Pichincha)** tiene el mismo nivel de
detalle pedido originalmente por Daniel — provincia, cantón, sectores, y
franja horaria (`PROGRAMACIÓN INICIO/FIN`, `REPROGRAMACIÓN INICIO/FIN`) —
pero es un **snapshot congelado de un solo día** (2024-04-24), no una
serie continua; no hay "página siguiente" que descubrir, a diferencia de
cualquier otro cliente de este proyecto.

**Falsa alarma de encoding, descartada.** Una inspección inicial en
terminal mostró texto corrupto ("RUMI�AHUI"). Verificado contra los bytes
crudos del archivo: la secuencia real es `RUMI` + `\xc3\x91` (UTF-8 válido
para "Ñ") + `AHUI` — el archivo está correctamente codificado en UTF-8 de
principio a fin; el corte era un artefacto de la consola de esta sesión al
imprimir, no un defecto de la fuente ni del parseo.

**Construido el mismo día:** `get_energia_ecuador_snapshot`
(`helpers/energia_ecuador_snapshot_client.py`) — resuelve el snapshot vía
`archive.org/wayback/available` (no una URL con timestamp fijo hardcodeado,
para no romperse si Wayback reconsolida capturas cercanas bajo otro
timestamp exacto) y parsea la tabla TablePress. Verificado en vivo contra
la Wayback Machine real: 40 filas recuperadas. Las otras 8 páginas quedan
documentadas arriba como confirmadas-pero-no-recuperables — no hay ruta de
recuperación conocida para ellas desde ninguna fuente encontrada hasta
ahora.

---

## Vigésimo novena pasada — bug real en `search_sri_ruc`, y certificado patronal del IESS descubierto mientras se investigaba si existe un número público de empleados por empresa (2026-09-21)

**Contexto:** Daniel reportó, citando un chat externo, que `search_sri_ruc`
fallaba con `Expecting value: line 1 column 1` al buscar "ACQUADOR" (la
empresa real detrás de Agua Splendor, según La Hora, es
`ACQUAD'OR C.A.`, RUC 0992216735001, La Maná/Cotopaxi). Después preguntó
si el MCP podía dar el número de empleados de esa empresa vía Supercías/
IESS.

### Bug confirmado y corregido: `numerosRucPorRazonSocialToken` devuelve `204` con cuerpo vacío en cero coincidencias

Reproducido en vivo: buscar `"ACQUADOR"` (sin apóstrofe) o `"ACQUAD OR"`
(con espacio) da cero coincidencias reales — la razón social real lleva
apóstrofe, `ACQUAD'OR`. El endpoint `cantidadObtenidaPorRazonSocial`
maneja bien el caso de cero resultados (responde `200` con cuerpo `"0"`),
pero **`numerosRucPorRazonSocialToken` responde `204 No Content` con
cuerpo completamente vacío** en el mismo caso, en vez de `"[]"`. El código
existente llamaba `response.json()` sin comprobar el cuerpo antes,
así que `json.loads("")` lanzaba exactamente el error reportado. No es un
problema de disponibilidad temporal del SRI, como sugería el mensaje del
otro chat — es un caso de esquina real y reproducible del propio backend.
Corregido en `helpers/sources/sri_ruc_client.py::_fetch_catastro_json`: si el
cuerpo de la respuesta está vacío, devuelve `[]` en vez de intentar
parsearlo como JSON. Verificado en vivo tras el fix: las mismas tres
consultas (`ACQUADOR`, `ACQUAD OR`, `ACQUADOR C.A.`) ahora devuelven
`total_reportado=0` limpio; `"ACQUAD'OR"` (con apóstrofe) sigue
encontrando la empresa real.

### Empleados por empresa: confirmado que no hay ninguna fuente pública, ni en Supercías ni en IESS

Verificado en vivo contra el RUC real de ACQUAD'OR
(`obtenerPorNumerosRuc`): el JSON completo del catastro del SRI no tiene
ningún campo de número de empleados — solo régimen, obligación de llevar
contabilidad, representantes legales, fechas y estado. Supercías (ya
cubierto por `get_compania_info`/`search_companias`) tampoco publica
plantilla/número de trabajadores en su registro. El único ángulo que
faltaba explorar era el IESS, dado que es la entidad que administra la
nómina de aportantes por empleador.

**Encontrado: un servicio público real del IESS, pero no da la cifra
pedida.** `iess.gob.ec/empleador-web/pages/morapatronal/
certificadoCumplimientoPublico.jsf` — "Certificado Cumplimiento
Obligaciones Patronales", la propia página dice "Este certificado no
requiere validación del IESS" (sin login). Es una app **JSF legado**
(Mojarra/RichFaces, no REST) — el mismo patrón de estado que
`reportes.arconel.gob.ec` (Vigésima pasada): hay que hacer un GET para
sembrar un `javax.faces.ViewState` fresco atado a la sesión/nodo del
cluster, y un POST inmediato en la misma sesión reenviando ese
`ViewState` exacto junto al campo del formulario (`frmCertificadoCumplimiento:j_id9`)
y el botón (`frmCertificadoCumplimiento:j_id11=CONSULTAR`). La página
tiene **dos formularios JSF**, cada uno con su propio
`javax.faces.ViewState` — el del certificado es el último en el
documento, no el primero (confirmado con la reproducción exacta vía
`curl`/`httpx`, replicando el POST real que el navegador dispara).

La respuesta es un **PDF generado al vuelo** (`Content-Type:
application/pdf`), con una sola oración de contenido real: *"el señor(a)
X, representante legal de la empresa Y con RUC Nro. Z y dirección W, NO
registra obligaciones patronales en mora"* — confirmado en vivo contra
el RUC real de ACQUAD'OR (representante legal: BASANTES FREIRE FERNANDO
ALEXANDER, vía LEXORA DPO SERVICES S.A.S. como apoderado; **NO** registra
mora). **Esto es un estado de mora sí/no, no una cifra de empleados** —
la pregunta original de Daniel sigue sin respuesta pública en ninguna
fuente encontrada, y así se documenta en la nota de alcance del tool, no
como una limitación silenciosa.

**Dos formas de "no encontrado", ninguna con error HTTP limpio, ambas
confirmadas en vivo:**

1. Una identificación con formato inválido (probado con un RUC que falla
   el checksum) devuelve `200` pero con una **página de reto anti-bot de
   F5 BIG-IP** (`f5_cspm`, JS ofuscado) en vez de un PDF — no es "no
   encontrado", es que el backend probablemente lanza una excepción con
   ese dato malformado y F5 intercepta la respuesta de error.
2. Una identificación bien formada pero inexistente (probado con una
   cédula sintética) devuelve `200 application/pdf` con un **PDF real
   pero sin texto extraíble** (página en blanco) — `pypdf` lo procesa sin
   error, simplemente no hay nada escrito en la página.

`helpers/sources/iess_certificado_patronal_client.py` distingue ambos casos
(`encontrado=False` con un `motivo` distinto cada uno) en vez de dejar
que cualquiera de los dos se propague como excepción de Python — ninguno
de los dos es un bug de este cliente, son dos formas distintas que la
propia fuente usa para decir "nada que mostrar".

**Construido el mismo día:** `get_certificado_cumplimiento_patronal`,
reutilizando `helpers/pdf_reader.extract_text_from_bytes` (ya existente
en el proyecto) para el paso PDF→texto en vez de duplicar el manejo de
`pypdf`. Verificado en vivo de punta a punta contra el RUC real de
ACQUAD'OR.

---

## Trigésima pasada — corrección: `n_empleados` SÍ existía en el dataset de Ranking de Supercías, bug de conversión lo dejaba en NULL para el 100% de las filas (2026-09-21)

**Daniel corrigió la conclusión de la Vigésimo novena pasada:** "i'm sure
we have employee count on the bi dataset" — tenía razón. La Vigésimo
novena pasada solo revisó el registro básico de Supercías
(`get_compania_info`) y el catastro del SRI, sin revisar el dataset de
Ranking financiero (`search_ranking`/`get_financials`,
`scripts/build_supercias_financials_db.py`), que sí declara una columna
`n_empleados` desde el inicio (confirmado en el propio código,
`_RANKING_COLUMNS`).

**Verificado en vivo contra la base local:** consultando
`data/supercias_financials.sqlite3` directamente, `n_empleados` es
`NULL` para las 660.482 filas de las 5 cosechas de años que retiene la
base (2021-2025) — el 100 % sin excepción, para cualquier empresa
probada (ACQUAD'OR, Corporación Favorita). Antes de asumir que la fuente
simplemente no publica el dato (que hubiera sido la conclusión honesta
pero incorrecta), se verificó contra el **CSV real y en vivo**
(`bi_ranking.csv`, streaming directo del portal, sin pasar por el build
local): confirmado que la fuente **sí tiene el dato, poblado y con
historia reciente** — Corporación Favorita (expediente 384), año 2024:
`"11547.00"`; ACQUAD'OR (expediente 105787), año 2024: `"2.00"`.

**Causa raíz confirmada:** `scripts/build_supercias_financials_db.py`
declara `n_empleados` en `_RANKING_INT_COLUMNS` (tipo `INTEGER` en la
base), pero la fuente lo formatea como cadena decimal
(`"2.00"`, `"11547.00"`) — igual que las columnas `REAL` vecinas, no como
las demás columnas realmente enteras (`anio`, `expediente`, que sí vienen
sin decimales). `_convert()` intentaba `int("2.00")` directamente, lo cual
lanza `ValueError` en Python (a diferencia de `int(2.00)` sobre un float
real, que sí funcionaría) — el `except ValueError: return None` existente
silenciaba el error convirtiendo cada valor real en `NULL`, sin ningún
aviso ni fila afectada de forma parcial: el bug era determinístico y
afectaba el 100 % de las filas porque el formato de la fuente es
consistente.

**Corregido:** `_convert()` ahora intenta `int(value)` primero y, si falla
por tener parte decimal, reintenta con `int(float(value))` antes de
rendirse a `None` — mismo patrón que ya usa `_convert_eu_decimal` para el
separador decimal europeo, aplicado aquí al caso "entero conceptual,
formateado como decimal por la fuente". Verificado con `_convert("2.00",
"INTEGER") == 2` y `_convert("11547.00", "INTEGER") == 11547`. Rebuild
completo de la base local lanzado en background para confirmar el fix de
punta a punta contra los ~9M de filas reales.

**Alcance correcto tras este fix:** `n_empleados` es número de empleados
**reportado por la propia empresa a Supercías** en su balance anual —
mismo nivel de confiabilidad que cualquier otro campo del Ranking
(auto-reportado, no auditado por Supercías más allá de la validación de
formato). El certificado del IESS de la Vigésimo novena pasada sigue
siendo la única fuente de *cumplimiento* patronal (mora sí/no); este
campo del Ranking es la fuente correcta para la *cifra* de empleados que
Daniel pedía originalmente.

