# Research — Fuentes externas y temas transversales

Parte de [RESEARCH.md](../RESEARCH.md), el índice de las notas de investigación.

## Fuentes externas de sociedad civil (no gubernamentales)

**Investigado 2026-08-29, corregido y profundizado 2026-08-29** (misma
fecha, segunda pasada) tras pedido explícito de Daniel: Observatorio
Legislativo, Observatorio de los GADs, Observatorio de Gasto Público "y
otros observatorios de la misma organización/fundación".

**Nota de alcance:** este proyecto se describe (CONTRIBUTING.md) como datos *del
gobierno* ecuatoriano vía CKAN/gob.ec/SRI/BCE/etc. — estas fuentes son de
una fundación de sociedad civil, no del Estado. Investigado igual porque se
pidió explícitamente, pero decidir si integrarlas es una decisión de
alcance del proyecto, no solo técnica.

**Corrección importante:** la primera pasada de esta investigación
concluyó "no hay datasets tabulares, solo análisis narrativo" a partir de
revisar únicamente `gastopublico.org/indicadores`. Esa conclusión era
incorrecta como generalización — se aplicaba a `gastopublico.org`, pero no
se había visitado ninguno de los otros ocho dominios de la red FCD. Daniel
señaló directamente que el Observatorio Legislativo sí tabula las
votaciones de la Asamblea, lo cual llevó a una segunda pasada visitando
cada dominio de la red y probando en vivo cada botón de descarga/API
encontrado (no solo mirando el HTML).

### Fundación Ciudadanía y Desarrollo (FCD) — mapa completo de la red

FCD mantiene **nueve dominios propios**, todos enlazados desde
`ciudadaniaydesarrollo.org/iniciativas/`:

| Dominio | Tema | Datos tabulares reales |
|---|---|---|
| `observatoriolegislativo.ec` | Asamblea Nacional | **Sí — verificado en vivo** |
| `observatoriojudicial.ec` | Función Judicial | Sí, pero congelado desde 2019 |
| `radiografiapolitica.org` | Declaraciones patrimoniales de funcionarios | **Sí — verificado en vivo** |
| `judicial.radiografiapolitica.org` | Ídem, alcance judicial | Sí (misma plataforma) |
| `ojoalconcejo.org` | Concejos de Quito/Guayaquil/Cuenca | **Sí — verificado en vivo** |
| `contratostransparentes.ec` | Contratación pública (banderas rojas) | Parcial — app Shiny, no HTTP simple |
| `observatorioanticorrupcion.ec` | Casos de corrupción | Botón real, endpoint roto (500) |
| `gastopublico.org` | Gasto público / fiscal | No — solo cifras puntuales |
| `cuentasclaras.org` | Financiamiento político | **⚠️ sitio comprometido, ver abajo** |
| `libertadesciudadanas.org` | Alertas de derechos civiles | No — solo notas narrativas |

**Patrón técnico común:** varios de estos sitios (Legislativo, Judicial,
Radiografía Política, Ojo al Concejo) comparten el mismo desarrollador y
la misma arquitectura WordPress: un plugin custom que expone descargas via
`wp-admin/admin-ajax.php?action=<nombre>` (CSV/XLS generados
server-side) y, en dos casos, una página "Datos Abiertos" dedicada con
endpoints REST bajo `/api/<formato>-<dataset>`. Vale la pena tenerlo en
cuenta: si se encuentra un dataset interesante en un dominio de este grupo
que aún no se ha revisado a fondo, buscar primero un botón "Descargar
Excel/CSV" o una página "Datos Abiertos" antes de asumir que no hay nada
— el HTML estático a veces ni siquiera contiene el link correcto (ver bug
de dominio truncado abajo), hay que mirar el JS.

**Observatorio Legislativo (`observatoriolegislativo.ec`) — hallazgo
grande, corrige la conclusión anterior.**
`/analisis-de-voto/` es un registro voto-por-voto del pleno de la Asamblea
Nacional: **408 votaciones** (a la fecha de verificación) con texto de la
moción/proyecto, sesión, fecha, resultado (Aprobado/Rechazado), filtrable
por año, ~90 etiquetas temáticas y tipo de votación (aprobación de leyes,
resoluciones, fiscalización, etc.). Tiene botones CSV/XLS reales:
verificado en vivo contra
`wp-admin/admin-ajax.php?action=ol_generate_csv_general_votaciones` → 200,
`text/csv;charset=UTF-8`, ~143 KB (UTF-16). Columnas: Fecha, Sesión,
Votación, Nombre corto, Tema, Subtema, Categorías Generales. Además,
`/perfil/` (nav "Asambleístas") lista los 151 legisladores actuales,
filtrable por provincia/distrito, género, bancada y comisión, con su
propio export CSV/XLS verificado
(`action=ol_generate_csv_legisladores` → 200, ~42 KB). **No confirmado:**
un desglose de voto individual por asambleísta (quién votó sí/no/abstención
por moción) — se revisó el perfil de una asambleísta y la pestaña "Análisis
del voto" ahí está vacía (solo un título, sin contenido cargado); el
mecanismo real para comparar votos parece ser seleccionar 2+ votaciones en
el archivo y enviarlas a un formulario de análisis, no una descarga directa
por persona. Si se persigue integración, el registro agregado de
votaciones ya es un dataset sólido por sí solo.

**Radiografía Política (`radiografiapolitica.org` +
`judicial.radiografiapolitica.org`) — hallazgo nuevo, no estaba en el mapa
de "Iniciativas" leído la primera vez.** Base de datos de **381+
funcionarios públicos** (Ejecutivo, Legislativo, Judicial, Electoral,
Transparencia y Control Social, otras instituciones) con perfil individual:
patrimonio declarado, activos/pasivos, número de casas/carros/compañías,
formación académica, declaración de impuesto a la renta (SRI), género.
Tiene una página `/datos-abiertos` con API REST real, **verificada en
vivo:** `GET /api/json-patrimonio` → 200, `application/json`, ~119 KB,
estructura `{metaDatos, datosPatrimonioPersona: [{patrimonio, activos,
pasivos, numero_casas, numero_carros, numero_companias,
fecha_declaracion, nombres_persona, apellidos_persona, cargo, ...}]}`.
También expone `/api/json-genero`, `/api/json-sri`, `/api/json-estudio`.
**Bug de UI:** el HTML de la página `/datos-abiertos` muestra los links
como texto plano con el dominio truncado
(`https://radiografiapolitica/api/...`, sin `.org` ni `www`) — hay que
construir la URL real (`https://www.radiografiapolitica.org/api/...`) a
mano o extraerla del DOM (`<a href>`), no copiar el texto visible. El
subdominio `judicial.radiografiapolitica.org/datos-abiertos` replica
exactamente la misma estructura de API, con alcance acotado a funcionarios
del sector justicia — mismo bug de dominio truncado en el texto visible.
Licencia declarada: CC-BY-SA-4.0. Sin fecha de última actualización visible
en los metadatos (a diferencia de Judicial, que si la declara). Este es
probablemente el hallazgo más valioso de toda la red FCD para este
proyecto: no hay ninguna otra fuente ya integrada con declaraciones
patrimoniales de funcionarios públicos.

**Ojo al Concejo (`ojoalconcejo.org`) — confirma la hipótesis de "GADs".**
Monitorea los concejos municipales de **Quito, Guayaquil y Cuenca**
(Cuenca ya cubierto vía CKAN `source="cuenca"`, pero con datos distintos
— aquí es seguimiento legislativo municipal, no datasets generales del
GAD). Cada ciudad tiene páginas de "Proyectos de ordenanza" y "Proyectos
de resolución", filtrables por tema/organización política/comisión/estado
del trámite/fecha, con el mismo patrón de exportación
`admin-ajax.php?action=oda_generate_csv_listado_ordenanzas&city={id}` —
**verificado en vivo:** 200, `text/csv;charset=UTF-8` (con `city=1`
devolvió CSV vacío de 157 bytes, así que falta identificar el `city id`
correcto por ciudad — probablemente 1/2/3 o un slug, no se determinó cuál
mapea a Quito). La página "Tu Concejo en cifras" de Quito devolvió un
error crítico de WordPress al visitarla (sitio parcialmente roto, no solo
esa página — riesgo de que otras secciones también fallen intermitente).
Empezar por Quito si se integra, dado que Guayaquil es el otro grande sin
cobertura y Cuenca ya tiene una vía alterna.

**Observatorio Judicial (`observatoriojudicial.ec`) — real pero
congelado.** Tiene una página "Datos Abiertos"
(`/datos-abiertos-observatorio-judicial`) con 6 datasets vía API REST:
movimiento de causas en la Corte Nacional de Justicia, destituciones de
jueces/servidores judiciales, estándares de accesibilidad en edificios,
consultorios jurídicos gratuitos, número de funcionarios/establecimientos
de acceso a la justicia. **Verificado en vivo:**
`GET /api/json-movimientos-causas-consolidado` → 200, `application/json`,
6.2 KB, con metadatos embebidos (`fecha_modificacion: "2019-10-23"`). Solo
los endpoints `json-*` están vivos — los `excel-*` correspondientes
devuelven 404 (el HTML los muestra como texto, no como links reales,
mismo patrón de "domain truncado" que Radiografía Política). **La fecha de
modificación de 2019 es real y coincide con lo que se ve**: esto es un
dataset histórico congelado, no una fuente que se actualice — útil como
snapshot puntual, no como serie viva.

**Contratación pública (`contratostransparentes.ec`) — dato derivado
valioso, pero difícil de extraer.** Observatorio de Contratación Pública:
calcula un score de "banderas rojas" (transparencia, temporalidad,
trazabilidad, competitividad, confiabilidad) por entidad contratante a
partir de datos OCDS de SERCOP, usando una herramienta propia llamada
"Flagfetti" (código en
`github.com/datasketch/banderas-ecuador-back` — es el pipeline/motor de
reglas, no un dataset; requiere ElasticSearch y un feed de contratos OCDS
para correr, no sirve como fuente de datos en sí). La página de inicio
incrusta un ranking top-10 estático por año (2022/2023/2024) en el HTML
— visible sin fricción. El explorador completo ("Ver todas las
entidades") es un **iframe de una app R Shiny**
(`services.datasketch.co/banderas-app/`, confirmado por el patrón SockJS
+ Highcharts + Selectize en las peticiones de red) — mismo problema que
ASOBANCA Datalab en el roadmap: sin API REST limpia, solo websocket de
Shiny, extracción no trivial. Si el interés es solo el ranking anual
top-10, ya está en el HTML estático de la home; para el dataset completo
habría que replicar la lógica de Flagfetti sobre datos de SERCOP
directamente (que este proyecto ya tiene vía `search_contratos`) en vez de
depender del sitio de FCD.

**Observatorio Anticorrupción (`observatorioanticorrupcion.ec`) — botón
real, backend roto.** Rastrea 42 casos de corrupción con desglose por
función del Estado (Ejecutiva: 22, IESS: 7, Legislativa: 5, GAD: 4,
Judicial: 3, mixta: 1) y etapa procesal (sentencia, archivo, sobreseimiento,
etc.), con un botón "Descargar Excel" apuntando a
`/estadisticas/excel`. **Verificado en vivo: devuelve HTTP 500** —
el mecanismo existe en el frontend pero el backend está caído. No hay
fallback (no se probó JSON directo, no existe una página "Datos Abiertos"
separada en este dominio).

**⚠️ Cuentas Claras (`cuentasclaras.org`) — sitio comprometido, no
integrar sin antes verificar con Daniel.** Observatorio de financiamiento
político (Fondo Partidario Permanente, Fondo de Promoción Electoral,
patrimonio de candidatos). Al extraer el texto de la página de inicio
aparecen, mezclados con el contenido real, varios párrafos de **spam de
casinos/apuestas en línea en holandés, ruso, árabe, eslovaco, húngaro y
español** (ej. "casino zonder cruks", "hondubet liga", enlaces a dominios
de apuestas) — patrón clásico de inyección SEO en un WordPress
comprometido. No se navegó más allá de la portada para evitar interactuar
con contenido inyectado. **Recomendación: reportarle esto a FCD si se
tiene contacto, y no construir ningún tool sobre este dominio hasta que se
confirme que está limpio.**

**Observatorio a las Libertades Ciudadanas (`libertadesciudadanas.org`) —
sin datos tabulares.** Feed de alertas narrativas sobre amenazas a
derechos civiles y políticos (prensa, libertad de expresión, presos
políticos, etc.) más informes en PDF. Confirmado: no tiene sección de
datos abiertos ni exports, mismo perfil que Gasto Público.

**Gasto Público (`gastopublico.org`) — conclusión original confirmada,
esta vez revisando también `/visualizaciones` y tráfico de red.** Las
tarjetas de `/indicadores` (Deuda Pública, PIB Nominal, saldo de deuda
interna/externa, etc.) son cifras puntuales sin click-through ni archivo
asociado — confirmado que ninguna tarjeta tiene `href` ni `onclick`. La
página `/visualizaciones` promete un "set de visualizaciones interactivas"
pero no renderiza ninguna (contenido vacío/roto). El sitio es server-side
render tradicional (no SPA), sin llamadas a una API JSON detectables en
las peticiones de red — a diferencia de otros dominios FCD, aquí no había
un mecanismo oculto por encontrar.

### Grupo FARO

`grupofaro.org` — confirmado de nuevo: sin nav de datos/estadísticas, solo
"Quiénes somos / Áreas de acción / Publicaciones / Equipo / Contacto".
Calcula el Índice de Presupuesto Abierto de Ecuador (Open Budget Survey),
pero no aloja un portal de datos propio — es la fuente primaria detrás del
índice (International Budget Partnership) la que tendría los
microdatos, no FARO directamente. Mismo perfil que la primera pasada:
análisis e investigación, no catálogo de datos crudos. No se investigó a
fondo la iniciativa "Ecuador Decide" mencionada en su home (posible
proyecto de datos electorales) — queda pendiente si se retoma esta línea.

**"Gobierno Abierto Ecuador"** (`gobiernoabierto.ec`) — portal multi-actor
(aparece firmando compromisos junto a CNE y FCD) — mencionado en la
búsqueda pero no visitado en ninguna de las dos pasadas.

### Conclusión revisada

A diferencia de la primera pasada, **sí existen datasets tabulares reales
y descargables sin fricción** dentro de la red FCD — la generalización
"todo es análisis narrativo" era incorrecta. Los tres candidatos sólidos
son: **votaciones de la Asamblea** (Observatorio Legislativo),
**declaraciones patrimoniales de funcionarios** (Radiografía Política, sin
comparable en ninguna otra fuente ya integrada) y **ordenanzas/resoluciones
municipales de Quito/Guayaquil** (Ojo al Concejo). Judicial aporta un
snapshot histórico útil pero congelado en 2019. Contratación pública y
Anticorrupción tienen mecanismos reales pero rotos o de difícil extracción
(Shiny, 500). Gasto Público, Libertades Ciudadanas y FARO siguen sin
datasets tabulares — ahí sí se sostiene la conclusión original. Cuentas
Claras necesita atención de seguridad antes de cualquier otra cosa. Sigue
pendiente la decisión de alcance: son fuentes de sociedad civil, no de
gobierno, así que integrarlas implica ampliar lo que CONTRIBUTING.md define como
el alcance del proyecto — pero técnicamente, a diferencia de lo que se
pensó inicialmente, sí hay con qué construir tools reales aquí.

---

## Datos legislativos/normativos para uso legal profesional

**Investigado 2026-08-29,** pedido de Daniel desde la perspectiva de un
profesional del derecho: regulaciones, circulares y similares. **Nota
explícita de Daniel el mismo día: posible que este dominio completo
(legislación/normativa/Registro Oficial/jurisprudencia) termine no siendo
relevante para el proyecto.** Todo lo de abajo quedó investigado porque se
pidió explícitamente, no porque haya una decisión de construir nada.

**`search_regulaciones`/`get_regulacion_info` ya cubren mucho más de lo
documentado hasta ahora.** Conteo real de `tipo` sobre ~2000 regulaciones
del endpoint gob.ec (confirmado en vivo): Resolución (575), Acuerdo
ministerial (442), Ordenanza municipal (394), Decreto ejecutivo (169), Ley
orgánica (164), Ley ordinaria (73), Norma internacional (69), Reglamento
de ley (58), Código Orgánico (52), Carta Suprema (4). Es decir, la
legislación primaria (leyes) ya está cubierta, no solo normativa del
ejecutivo — confirmado descargando una Ley Orgánica real (Ley Orgánica de
Eficiencia Económica y Generación de Empleo, R.O. 461, PDF real). `read_pdf`
ya puede leer estos archivos. Lo único que falta: "Circular" no aparece
como `tipo` — no está en este endpoint.

**Hallazgo grande: el Registro Oficial real y completo, gratis, sin
paywall.** `registroficial.gob.ec` es el sitio oficial de la Corte
Constitucional que edita la Gaceta Oficial de Ecuador. Publica una edición
diaria (confirmado: Nº 357, viernes 28 de agosto de 2026, 43 páginas — el
día hábil más reciente), archivo completo por año desde 2001, cada edición
con botón de descarga real. Confirmado descargando una edición real: PDF
gratis, sin ningún paywall (a pesar de que fuentes de terceros mencionan
una "suscripción anual" para la edición digital fuera de Quito/Guayaquil —
no aplicó en la prueba real). El sitio mismo describe su contenido como
"leyes, decretos, resoluciones, acuerdos, **circulares**, comunicados,
proclamas y despachos de los ministerios" — esto sí incluye circulares, a
diferencia del endpoint de regulaciones de gob.ec. Es la fuente más
completa y canónica posible: todo lo que se publica oficialmente en
Ecuador pasa por aquí. También tiene Suplemento, Edición Especial, Edición
Constitucional, Edición Jurídica, e Índice Mensual — sin explorar cada una
todavía. Candidato de altísima prioridad: un tool
`search_registro_oficial(fecha)` o similar, ligado a `read_pdf`, cubriría
de punta a punta el caso de uso "¿qué se publicó/qué circular/qué
resolución salió tal día", algo que ningún tool actual resuelve bien (la
búsqueda de `search_regulaciones` es por palabra clave sobre un índice
curado, no por fecha de gaceta).

**Circulares por institución** — no investigado a fondo más allá de
confirmar que el Registro Oficial las incluye. Si se necesitan indexadas
por institución emisora (ej. circulares tributarias del SRI, circulares de
Superbancos/SEPS/BCE) en vez de solo por fecha de gaceta, haría falta
revisar la sección de "Normativa" propia de cada regulador.

**Jurisprudencia** — categoría real y separada de "normativa", confirmada.
La Corte Constitucional tiene un buscador de sentencias real
(`buscador.corteconstitucional.gob.ec`, más de 91,406 sentencias, cada una
con URL propia por número de causa, ej.
`.../fichaSentencia?numero=001-14-PJO-CC`). La Corte Nacional de Justicia
(justicia ordinaria, distinta de la Constitucional) tiene su propio
buscador separado (`busquedasentencias.cortenacional.gob.ec`). Ninguno de
los dos se exploró a fondo (estructura de resultados, si hay API o solo
HTML) — confirmado que existen y son reales, no más.

**Proyectos de ley (proceso legislativo en curso)** — confirmado real y
separado de las leyes ya aprobadas. La Asamblea Nacional tiene "Consulta
de Proyectos de Ley" (`proyectosdeley.asambleanacional.gob.ec/report`,
sistema propio con su subdominio) y una página aparte de "Leyes aprobadas
(publicadas en el Registro Oficial)" — el matiz correcto es que
`search_regulaciones` (y el Registro Oficial) cubren leyes *ya aprobadas y
publicadas*, no el trámite legislativo en curso (primer/segundo debate,
comisiones). Sin explorar la estructura del sistema de proyectos de ley.

**Gremios/asociaciones privadas** — ver sección propia más abajo.

---

## Gremios/asociaciones privadas con datos sectoriales

Pedido de Daniel ("car salesmen", bancos, "cualquier otro que valga la
pena"), en tres rondas el 2026-08-29.

**AEADE** (Asociación de Empresas Automotrices del Ecuador, `aeade.net`) —
**confirmado real con archivo real:** "Boletines de prensa: venta de
vehículos" tiene un boletín mensual real y vigente (Julio 2026, el mes más
reciente al momento de revisar, PDF de 9.76 MB, descargado y confirmado,
patrón de URL `aeade.net/?sdm_process_download=1&download_id={id}`, plugin
WordPress "Simple Download Monitor"). El sitio tiene además: **Anuarios**
(informes anuales reales desde 2016), **Boletín de facturación del sector
automotor**, **Informe Macroeconómico Ecuador**, **Aranceles vigentes**,
homologación vehicular, mapa de puntos de carga para vehículos eléctricos —
un archivo genuinamente rico, mismo patrón de descarga en todos (sin
verificar cada uno individualmente, pero con alta confianza dado el
mecanismo ya confirmado).

**ASOBANCA** (Asociación de Bancos Privados del Ecuador) — **Datalab**
(`datalab.asobanca.org.ec/datalab/home.html`) es una SPA real y extensa:
categorías completas para Bancos, Cooperativas, Tasas de Interés,
Servicios Financieros, Sistema Internacional, Sector Real — con
sub-secciones explícitamente llamadas "Base de datos - Cuentas", "Base de
datos - Indicadores", "Base de datos - Tasas de Interés", "Base de Datos -
Sistema Financiero" (PIB por componentes/industrias, inflación por
ciudad/división de consumo/histórica, tarjetas de crédito/débito, cajeros,
puntos de venta). Navegación 100% vía JS (anchors `#`, sin URLs propias
por sección) — no se llegó a rastrear el endpoint de datos real detrás de
la SPA (se revisaron network requests tras un clic y solo se vieron assets
estáticos, no una llamada a API/JSON identificable en el tiempo
disponible). Contenido real y rico confirmado, mecanismo de extracción
todavía sin resolver.

**FEDEXPOR (Federación Ecuatoriana de Exportadores) — hallazgo real y
directamente relevante:** "Reporte Estadístico Expordata"
(`fedexpor.com/inteligencia-comercial/reporte-expordata/`) es un reporte
mensual de comercio exterior, real y vigente — la edición de agosto 2026
(el mes actual al momento de revisar) ya está publicada, con histórico
completo mes a mes desde al menos 2022. Alojado en Google Drive (links
`drive.google.com/file/d/.../view`, no en el propio dominio), sin login ni
suscripción para ver/descargar — confirmado navegando directo al link de
agosto 2026. Esto llena exactamente el hueco que dejó Aduana/SENAE
(comercio exterior no publicado en portal abierto, solo por oficio) — el
sector privado sí lo publica, mensualmente, gratis. Candidato real fuerte
si el interés en comercio exterior sigue en pie.

**CAMICON** (Cámara de la Industria de la Construcción) — revisado, sin
hallazgo propio. La búsqueda web indica que el índice de
confianza/expectativas del sector construcción que se le suele atribuir en
prensa en realidad lo publica el BCE (Índice de Expectativas Económicas) y
el INEC (Índice de Precios de la Construcción, ya visto vía
`datosabiertos.gob.ec` e IPCO de INEC) — CAMICON aparece citando/analizando
esos datos, no publicándolos como fuente primaria propia. No se encontró
una sección de estadísticas/descargas en su sitio.

Todos privados/gremiales, no gobierno — mismo matiz de alcance que los
observatorios de FCD.

---

## INEVAL (Instituto Nacional de Evaluación Educativa)

**Hallazgo grande, 2026-08-29,** a partir de un link que Daniel dio
directamente (`evaluaciones.evaluacion.gob.ec/BI/historico-ser-bachiller/`)
preguntando si ya se había encontrado la data del examen ENES de SENESCYT —
no se había encontrado; es una institución totalmente distinta de
SENESCYT/MINEDEC. INEVAL administra "Ser Bachiller" (examen de grado, se
fusionó con el ENES en 2017 para el proceso de admisión a educación
superior, corrió 2013-2020) y toda una familia de evaluaciones nacionales:
Ser Estudiante (+ variantes "en la Infancia", "en la Mitad del Mundo",
"Galápagos"), Ser Maestro (+ Recategorización), Ser Profesional, más la
evaluación internacional LLECE. Cada evaluación tiene una página con
acordeón por año lectivo (mismo patrón Bootstrap ya confirmado scrapeable
en otros sitios — contenido ya en el DOM, solo colapsado por CSS) con
múltiples archivos reales por año
(`evaluaciones.evaluacion.gob.ec/BI/download/{id}/`, confirmado descargando
uno: ZIP real de 79.5 KB para el año lectivo 2018-2019 de Ser Bachiller —
10 archivos solo para ese año). Sin login, sin captcha. Candidato real y
directo para responder exactamente el tipo de pregunta que motivó esta
búsqueda ("¿dónde están los resultados históricos del examen de admisión a
la universidad?") — mucho más específico y rico que cualquier cosa
encontrada hasta ahora en SENESCYT/Educación Superior para ese propósito
puntual.

**Páginas extra confirmadas en el mismo dominio:** `evaluacion.gob.ec` (el
sitio institucional, distinto del subdominio
`evaluaciones.evaluacion.gob.ec` del Banco de Información) tiene su propia
sección "Resoluciones del Ineval" — mismo patrón de archivo real, vigente
hasta 2026 — pero es normativa/administrativa, no datos de exámenes.

**Construido 2026-09-02/03.** `evaluaciones.evaluacion.gob.ec/BI/` — 9
familias reales con datos descargables (Ser Bachiller, Ser Estudiante +3
variantes, Ser Maestro +Recategorización, Ser Profesional, Llece/ERCE-
SERCE-TERCE), cada una un acordeón Bootstrap estático (sin JS) con paneles
por año lectivo/calendario y tablas de enlaces por dataset×formato — 557
enlaces de descarga confirmados en total, sin login/CAPTCHA.

**Corrección a la investigación previa:** el slug de navegación
`historico-ser-bachiller` (el mismo que motivó el hallazgo original de
arriba) es una página informativa señuelo sin descargas; la página real de
datos usa un slug distinto (`ser-bachiller-2`), solo descubrible desde el
hub "Categoría Bases de Datos" del sitio — cada familia se verificó
independientemente así. Gotcha real: `ser-maestro-2` esconde una fila
`<tr>` obsoleta dentro de un comentario HTML, idéntica a la fila vigente —
el parser descarta comentarios antes de procesar. Construido como
`list_ineval_familias`/`get_ineval_familia_archivos` (`helpers/sources/ineval_client.py`).

---

## Recaudación arancelaria / tributos aduaneros

**Investigado a fondo 2026-08-29,** pedido explícito de Daniel de
profundizar en Aduana específicamente para ingresos por aranceles. Dos
fuentes reales, con un matiz importante entre ellas:

**`aduana.gob.ec/de-interes/tributos-recaudados/`** — página propia de
SENAE, acordeón con el mismo patrón WordPress `download-monitor` ya
confirmado en otros sitios. Desglosa por **ADVALOREM** (el arancel
propiamente dicho), **FODINFA**, IVA, ICE, OTROS, y TOTALES — 60 archivos
Excel reales confirmados (descargado uno: ADVALOREM 2020, 67 KB real).
Pero está desactualizada: solo cubre 2012-2021, nada más reciente (mismo
patrón de abandono ya visto en la página de boletines de comercio exterior
de Producción). La página propia de "Rendición de Cuentas 2024" de SENAE
existe pero está vacía, sin informe adjunto.

**Ministerio de Economía y Finanzas (ahora bajo MDEP) — la fuente
realmente vigente.** `finanzas.gob.ec/estadistica-nueva-metodologia-
2017-2022/` (URL vieja, contenido real dice "2013 – 2026") tiene un
archivo Excel real y actualizado mensualmente hasta mayo 2026 ("Operaciones
de Ingresos y Gastos SPNF 2013-2026", descargado y confirmado real, 2.4
MB), con la metodología GFSM del FMI (misma que usa el BCE en su IEM). En
la hoja "GC" (Gobierno Central), fila `1214 Arancelarios` (dentro de `121
Ingresos tributarios`), serie anual completa 2013-2025 más desglose
trimestral: **2023 = USD 1,180.4M, 2024 = USD 1,117.3M, 2025 = USD
1,231.4M.**

**Ojo con la diferencia de alcance:** esta cifra ("Arancelarios") es
*solo* el arancel/derecho aduanero propiamente dicho — más chica que los
~USD 3,776M que cita la prensa para "recaudación aduanera" 2024, porque
esa cifra de prensa (y la de SENAE) suma también IVA e ICE cobrados en
frontera, no solo el arancel. Para "ingresos por aranceles" en sentido
estricto, la cifra de Finanzas es la correcta; para "todo lo que recauda
Aduana" (arancel + IVA + ICE + FODINFA + otros), la serie histórica de
SENAE (aunque desactualizada) tiene el desglose completo por tipo.

---

## Registro Civil y datos demográficos/salud

**Revisado 2026-08-29, cobertura ya sólida, sin gaps encontrados.**
`organization=registro-civil` en CKAN, 6 datasets reales (transacciones de
cedulación, pasaportes electrónicos, copias de actas registrales, catálogo
de agencias, certificado de firma electrónica). INEC aparte publica
registros estadísticos anuales de matrimonios y divorcios (2022-2024,
confirmados). Sumado a lo ya encontrado en pasadas anteriores (ENSANUT,
MSP_Nutrición, ECV, desnutrición vía `stecsdi`), la cobertura
demográfica/salud vía CKAN es ya bastante completa — no se encontró ningún
portal propio con datos que falten ahí.

---

## Vivienda (MIDUVI)

Confirmado que el dominio está caído: `miduvi.gob.ec` falla a nivel TLS
tanto con `httpx` como con el browser real — no es un problema de
geografía ni de WAF, el sitio simplemente no responde bien. Los datos ya
alcanzables sin código nuevo: `organization=miduvi` en CKAN, 5 datasets
reales (proyectos de vivienda financiados por BID, Banco de Desarrollo de
China, Banco de Desarrollo del Ecuador). No se encontró un dominio
alternativo vigente en la búsqueda web — a diferencia de otros casos
(SENESCYT→MINEDEC, Finanzas→MDEP), no hay evidencia de que MIDUVI se haya
renombrado, solo de que su sitio está caído.

---

## Prensa

Dos fuentes reales, sin profundizar. Del lado gubernamental, SECOM
(Secretaría Nacional de Comunicación) fue eliminada en 2018 y sus
funciones pasaron a la Secretaría General de Comunicación de la
Presidencia (`comunicacion.gob.ec`), que publica boletines de prensa
descargables. Del lado de sociedad civil, Fundamedios
(`fundamedios.org.ec`) lleva 17 años monitoreando agresiones a la libertad
de prensa/expresión en Ecuador, con reportes anuales reales (231
agresiones y 6 periodistas asesinados en 2025, según su reporte). Ninguno
de los dos visitado a fondo para confirmar si hay datasets descargables o
solo boletines/reportes narrativos — mismo patrón que se vio en los
observatorios de FCD.

---

## Permisos y portales municipales

Sin investigar, alcance grande. Pedido de Daniel, no resuelto en esta
sesión. Cuenca (vía `source="cuenca"`) es el único GAD municipal integrado
hoy; permisos de construcción/uso de suelo y portales de otros municipios
grandes (Quito, Guayaquil, y los ~221 GADs municipales restantes) no se
investigaron — cada uno probablemente tiene su propio sitio y formato, así
que esto es una investigación (y posible integración) bastante más grande
que cualquier ítem individual de este documento. Empezar por Quito y
Guayaquil si se decide perseguir esto, dado su tamaño relativo.

