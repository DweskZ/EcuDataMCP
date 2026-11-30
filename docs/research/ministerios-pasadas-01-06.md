# Research — Sitios de ministerios: primera a sexta pasada

Parte de [RESEARCH.md](../RESEARCH.md), el índice de las notas de investigación.

## Sitios de ministerios individuales — barrido completo

**Investigado 2026-08-29** en seis pasadas el mismo día, pedido de Daniel:
justicia/seguridad (Fiscalía, Judicatura, Ministerio de Gobierno, Policía,
ECU911) → SEPS, Defensa/cartografía, ambiente, salud → insistir en
Fiscalía, agregar Superbancos, revisar si las organizaciones CKAN ya
confirmadas tienen además sitios propios → Educación, Aduana, Ministerio de
Gobierno, Ministerio del Interior (dominio real), BCE más allá de BCEData →
Industria/Producción, Ambiente, Agricultura → Contraloría a fondo,
desnutrición, PGE, CNE, SRI, ENES, IEPI, cultura, mujeres.

**Resultado principal:** la gran mayoría ya está cubierta por el portal
CKAN nacional que este proyecto ya integra — no hacía falta ninguna
conexión nueva para confirmarlo, solo verificar que la organización CKAN
existe y tiene contenido real. Ver también nota de alcance: a partir de la
tercera pasada, Daniel pidió explícitamente enfocarse en portales/páginas
propias más allá de CKAN, no en confirmar membresía CKAN.

### Primera y segunda pasada — cobertura CKAN confirmada

- **Consejo de la Judicatura** (`organization=cj`) — causas
  ingresadas/resueltas/en trámite por materia, provincia, cantón, desde
  2017, en ODS/XLSX, actualizado dic. 2025. También tiene su propio "Portal
  de Estadística Judicial"
  (`fsweb.funcionjudicial.gob.ec/estadisticas/datoscj/portalestadistica.html`)
  — revisado y parece roto o mal configurado (página casi en blanco, sin
  iframe ni contenido visible). El dataset CKAN sigue siendo el camino
  real.
- **Ministerio del Interior / Ministerio de Gobierno**
  (`organization=ministerio-del-interior`) — homicidios intencionales,
  personas desaparecidas, detenidos/aprehendidas, armas incautadas, trata
  de personas.
- **ECU911** (`organization=ecu-911`) — bases de emergencias mensuales
  (CSV/ODS), con recursos hasta al menos febrero 2025.
- **IGM / Ministerio de Defensa** (`organization=igm`) — 25 datasets.
  Además tiene su propio Geoportal (`geoportaligm.gob.ec`) con cartografía
  descargable — ver detalle de fricción de acceso más abajo.
- **MAATE** (`organization=ministerio-del-ambiente-agua-y-transicion-ecologica`)
  — indicadores ambientales y de recurso hídrico (SINIAS), CSV/ODS,
  actualizado jul. 2025.
- **Ministerio de Salud Pública** (`organization=ministerio-de-salud-publica`)
  — 8 datasets (defunciones generales, matrimonios, divorcios y más vía
  Registro Civil).
- **SEPS** (Superintendencia de Economía Popular y Solidaria) — el sitio
  principal `seps.gob.ec` bloquea activamente las conexiones automatizadas
  (título "Blocked" al navegar, 404 vía `httpx` plano — distinto del 403
  "fuera de Latinoamérica" ya documentado para `datosabiertos.gob.ec`,
  posiblemente por huella de bot). Pero el subdominio
  `estadisticas.seps.gob.ec` sí es alcanzable (200 vía `httpx` plano) y
  tiene boletines reales (calificadoras de riesgo de cooperativas, PDF,
  hasta dic. 2025).
- **Fiscalía General del Estado** — revisado de nuevo (pedido explícito de
  Daniel de incluirla igual). No tiene organización CKAN propia —
  confirmado con `search_datasets` directo (0 resultados relevantes). Su
  sección "Estadísticas FGE" (violencia de género, robos) está abandonada
  desde 2021 (última entrada: "Cifras femicidio corte 07 de noviembre
  2021"); su "Analítica cifras de robo" es un dashboard Power BI embebido,
  visual-only. Su "Consulta de Noticias del Delito"
  (`gestiondefiscalias.gob.ec/siaf/...`) es real y funcional, pero es una
  búsqueda de un caso a la vez por nombre/placa/número de denuncia —
  aunque no tiene captcha, no encaja como tool de este proyecto: es una
  herramienta de consulta de expedientes personales, no un dataset
  agregado, y automatizarla como búsqueda de personas se sale del
  propósito de este servidor. Sí se encontró algo real y útil, adyacente a
  Fiscalía: el organismo forense que trabaja con ella tiene su propia
  organización CKAN, `servicio-nacional-de-medicina-legal-y-ciencias-
  forenses` (10 datasets, incl. "Pericias realizadas en Ciencias Forenses
  y Medicina Legal 2024") — ya alcanzable.
- **Policía Nacional** — tiene una página "Conjunto de datos"
  (`policia.gob.ec/wpfd_file/conjunto-de-datos/`) pero el único archivo
  real ahí es un CSV de contactos LOTAIP, no datos operativos. Los datos
  de seguridad reales de Policía viven en el CKAN de Ministerio del
  Interior, no en el sitio propio de la Policía.
- **Superintendencia de Bancos** — corrección a una nota anterior que la
  comparaba con SENESCYT como "visual-only": eso era cierto solo para sus
  "Visualizadores" (Power BI), pero el sitio tiene un Portal Estadístico
  separado (`superbancos.gob.ec/estadisticas/portalestudios/`) con
  boletines financieros mensuales reales en `.zip`, con histórico completo
  desde 1997 (`BOL_FIN_BCOS_{año}.zip`, confirmado descargando el de 2003,
  2.8 MB real). Sin organización CKAN propia. El boletín del mes/año
  actual se sirve vía un widget OneDrive embebido (requiere JS), pero el
  archivo histórico completo (1997 en adelante) son links estáticos. Ojo:
  este subdominio necesita `verify=False` en la descarga — certificado TLS
  mal configurado.
- **Trabajo, Turismo, Producción/Comercio Exterior/Pesca** — las tres
  tienen organización CKAN propia y ya alcanzable: `ministerio-del-trabajo`
  (5 datasets), `ministerio-de-turismo` (5 datasets),
  `ministerio-de-produccion-comercio-exterior-inversiones-y-pesca-mpceip`
  (8 datasets — el mismo MPCEIP que ya motivó `detect_series_pattern` con
  los precios de cacao).

### Tercera pasada — portales propios más allá de CKAN

Daniel pidió explícitamente enfocarse en portales/páginas de estadísticas
propias, no en cobertura CKAN.

- **MAATE — hallazgo real e inesperado:** su dominio histórico
  `ambiente.gob.ec` ya no le pertenece — redirige a `atencionintegral.gob.ec`,
  el sitio del **SNAI** (Servicio Nacional de Atención Integral a Personas
  Privadas de la Libertad, el sistema penitenciario), una institución
  totalmente distinta. El sitio real actual del ministerio es
  `ambienteyenergia.gob.ec` — confirma que el ministerio se renombró (o se
  fusionó con Energía). Su Transparencia/LOTAIP (mismo patrón WordPress
  `download-monitor`) reveló algo nuevo: Minería está ahora bajo el mismo
  ministerio ("Viceministerio de Minas"), con "Reportes Semanales Sector
  Minero" — datos reales, de periodicidad semanal, sin explorar más a
  fondo. `sinias.ambiente.gob.ec` (el sistema de indicadores ambientales)
  resultó ser una página de bienvenida por defecto de JBoss sin aplicación
  desplegada — infraestructura muerta.
- **`turismo.gob.ec` tiene el mismo problema de redirección** — también
  termina en `atencionintegral.gob.ec`. Probablemente un vhost por defecto
  mal configurado en hosting compartido (mismo tipo de bug ya documentado
  para `datosabiertos.gob.ec`), no una fuente de datos real; no se
  encontró el dominio actual real de Turismo.
- **ECU911** (`ecu911.gob.ec/Datos/`, sin `www`) — solo un dashboard Power
  BI embebido. Curiosamente la página expone en HTML plano un
  usuario/contraseña de acceso compartido al reporte — irrelevante de
  todos modos, porque incluso con acceso solo es un visor de reporte, no
  una API. Nada más allá de CKAN.
- **Ministerio de Salud** — `datos-abiertos-2/` es solo un texto
  promocional que apunta de vuelta a `datosabiertos.gob.ec`;
  `salud-en-cifras/` resultó ser una categoría de noticias/boletines de
  prensa, no un repositorio de datos, pese al nombre; `geosalud-en-cifras/`
  ya no existe (redirige al inicio). Nada más allá de CKAN.
- **Ministerio de Gobierno** y **Ministerio de Defensa** — revisados, sin
  páginas de estadísticas/datos propias más allá de lo que ya enlazan
  directo a `datosabiertos.gob.ec`. Defensa además ofrece un formulario de
  "Transparencia Colaborativa" para pedir información puntual
  (`servicios.midena.gob.ec/Transparencia/`), no un dataset descargable.
- **Geoportal del IGM** — investigado más a fondo: la cartografía de libre
  acceso está detrás de un formulario de registro
  (`geoportaligm.gob.ec/formulario3/...`), y los datos GNSS/red
  gravimétrica requieren crear una cuenta gratuita para poder descargar
  (login real, no solo un captcha). Ambos caen en la misma categoría que
  el registro de títulos: no son gratuitos en el sentido de "sin
  fricción", y crear cuentas no es algo que este asistente haga — pendiente
  real (arquitectura geoespacial), no algo bloqueado por falta de
  esfuerzo, pero tampoco automatizable tal cual está.
- **Producción** (`produccion.gob.ec`) — nada de estadísticas propias en
  la navegación principal, pero enlaza a `aduana.gob.ec`/ECUAPASS — ver
  hallazgo de comercio exterior más abajo.

### Cuarta pasada — BCE/IEM, Interior vs. Gobierno, MINEDEC, Aduana

Daniel pidió específicamente: Educación, Aduana, Ministerio de Gobierno,
Ministerio del Interior (investigar su dominio real), y más de BCE más allá
de BCEData; mencionó interés en un catálogo con publicaciones mensuales
(resultó ser la IEM del BCE, ver arriba).

- **Ministerio del Interior vs. Ministerio de Gobierno — son dos sitios
  reales y distintos, no un simple renombramiento** (a diferencia de
  SENESCYT→MINEDEC). `ministeriodelinterior.gob.ec` y
  `ministeriodegobierno.gob.ec` ambos resuelven, ambos responden 200, con
  títulos y contenido distintos. Interior tiene su propio "Micrositio de
  Estadísticas de Seguridad" (`cifras.ministeriodelinterior.gob.ec`) — una
  app Angular real (necesita JS, `httpx` plano solo devuelve el shell
  vacío) protegida por **Incapsula** (WAF anti-bot). Una vez renderizada
  muestra "Visualizadores" para homicidios, armas ilícitas, desaparecidos,
  trata de personas, detenidos — exactamente las mismas categorías que ya
  están en el CKAN de `ministerio-del-interior`, sin links de descarga
  visibles (solo visualizadores) — duplicado del dato ya cubierto, no una
  fuente nueva. Ministerio de Gobierno: su página de "Indicador PND
  2025-2029 MAPIs" (violencia de género) solo tiene documentos
  metodológicos/normativos — no la serie de datos en sí. Ninguno de los
  dos aporta algo descargable más allá de CKAN.
- **Educación básica / MINEDEC — hallazgo real:**
  `educacion.gob.ec/datos-abiertos-minedec/` tiene un registro
  administrativo histórico de matrícula 2009-2025 en Excel real
  (`Registro-Administrativo-Historico_2009-202X-{Inicio,Fin}.xlsx`, más
  diccionario de datos y metadatos, actualizado abril 2026, confirmado con
  `HEAD` real). Esto es más rico que los 2 datasets que ya tiene
  `organization=ministerio-de-educacion` en CKAN — candidato real a mirar
  más de cerca si se decide un tool de educación básica.
- **Aduana/comercio exterior — dead end confirmado, no solo supuesto.**
  Tanto `aduana.gob.ec/estadisticas/` como `produccion.gob.ec/boletines-
  mensuales-de-comercio-exterior/` son páginas reales pero vacías (la de
  Producción muestra pestañas por año 2021-2026 sin ningún archivo real
  detrás, confirmado buscando enlaces `.pdf/.xlsx/.zip` en el HTML plano:
  cero). La búsqueda web confirma por qué: las estadísticas de comercio
  exterior de SENAE se piden por oficio o correo al Service Desk, no se
  publican en un portal abierto. No es una limitación técnica de
  scraping — el dato simplemente no está publicado así. (Ver más abajo:
  el sector privado, FEDEXPOR, sí publica esto.)

### Quinta pasada — SIPA, MDEP, Contraloría (primer contacto)

Daniel: "investigar aún más profundo, no queremos perdernos nada" —
Ministerio de Industria/Producción, Ambiente, Agricultura, y lo que
aparezca.

**SIPA (Sistema de Información Pública Agropecuaria) — el hallazgo más
grande de toda esta investigación.** `sipa.agricultura.gob.ec`, del
**Ministerio de Agricultura, Ganadería y Pesca** (`agricultura.gob.ec`,
real, vivo, **distinto de MPCEIP** — Agricultura y Comercio
Exterior/Producción son dos ministerios separados, no uno solo pese al
traslape de "Pesca" en ambos nombres). Solo el módulo económico
(`sipa-estadisticas/estadisticas-descargas/estadisticas-economicas`) tiene
**12 archivos Excel reales y de descarga directa, sin registro ni login**:
valor agregado bruto agropecuario, comercio exterior agropecuario/
agroindustrial, crédito público y privado agropecuario, sector silvícola,
precios productor ponderado, precios mercados mayoristas, precios
agroindustria, precios pecuarios, precios internacionales, precios
agroquímicos/fertilizantes, IPC alimentos/inflación, índices de sector.
Confirmado descargando uno real: `precios-productor-ponderado.xlsx`, **41.4
MB** — muy por encima del tope de 5 MB que usan los tools de preview de
este proyecto (mismo problema de escala que el PDF actuarial de 14.6 MB de
IESS). Y eso es solo un módulo — el sitio además tiene "Cifras
Agroproductivas" y "Cifras Territoriales" (tableros dinámicos,
probablemente Power BI, sin confirmar), boletines nacionales (Panorama
Agroestadístico, Precios Mayoristas, Precios Internacionales, Precios
Productor), boletines situacionales por cultivo (ej. papa), un Panorama
Agroeconómico anual, y un geoportal propio de ortofotos
(`geoportal.agricultura.gob.ec`) — más geoespacial, sin explorar. Esto
reemplaza por completo la cobertura actual de `detect_series_pattern`/
cacao vía MPCEIP: es la fuente real y mucho más rica para todo lo
agropecuario.

**Integrado 2026-08-29** (`helpers/sources/sipa_client.py`,
`tools/list_sipa_modulos.py`, `tools/get_sipa_modulo_archivos.py`). No solo
el módulo económico tiene descargas directas — los otros tres
("estadisticas-productivas", "estadisticas-social",
"censos-y-registros-administrativos") comparten exactamente la misma
página Joomla + acordeón UIKit, así que se cubrieron los 4 de una vez: **30
archivos reales verificados en vivo** (13 económico, 9 productivo, 4
social, 4 censos). Cada módulo es una página fija (no hay que buscarla,
son 4 URLs hardcodeadas) con items `<div class="el-item">` — título
numerado, descripción opcional, link de descarga directo — confirmado por
scraping en vivo, no solo mirando el HTML. **Gotcha real encontrado
recién al verificar los 4 módulos en vivo (no solo el económico que ya
estaba documentado arriba):** el módulo de censos tiene items sin párrafo
de descripción — un regex que asumía la descripción como obligatoria
matcheaba 0 archivos ahí silenciosamente. Corregido parseando cada item
por separado (split en `el-item`) con descripción opcional en vez de un
regex secuencial estricto; cubierto por test. Los archivos no se
descargan a través de este MCP (varios superan los 41 MB) — los tools
solo devuelven metadata + URL directa, igual que
`get_inec_estadistica_files`.

**Ministerio de Finanzas se fusionó/renombró** — otro caso como
SENESCYT→MINEDEC. `finanzas.gob.ec` redirige a `economicoproductivo.gob.ec`,
el "Ministerio de Desarrollo Económico y Productivo" (MDEP) — sugiere que
Finanzas, Producción/Industrias (`industrias.gob.ec` ya no resuelve por
DNS, consistente con que se fusionó para acá) y quizás más quedaron bajo un
solo ministerio nuevo. Tiene una página real "Estadísticas Fiscales"
(`finanzas.gob.ec/estadisticas-fiscales/`, las URLs internas siguen con el
dominio viejo) con calendario de publicación de estadísticas de finanzas
públicas 2026 y documentos de deuda pública. (Resuelto más a fondo en la
investigación de recaudación arancelaria, ver más abajo — esta es la misma
fuente que tiene la serie fiscal completa 2013-2026.)

**Contraloría General del Estado — primer contacto, resuelto luego en la
sexta pasada.** Su página "Datos Abiertos" (`contraloria.gob.ec/Portal/24287`)
aloja "Informes aprobados", un archivo trimestral de *todos* los informes
de auditoría aprobados a *cualquier* institución pública del país
(enero-marzo 2023 en adelante) — mucho más amplio que el archivo de
auditorías que ya se encontró solo para IESS. También hay "Consulta de
declaraciones patrimoniales" y "Plan anual de control".

**Patrón sistémico confirmado de dominios `.gob.ec` viejos redirigiendo al
mismo lugar equivocado:** además de `ambiente.gob.ec` y `turismo.gob.ec`,
`arcsa.gob.ec` (regulador de medicamentos/alimentos) también redirige a
`atencionintegral.gob.ec` (SNAI) — tercer caso confirmado. Fuerte indicio
de un vhost por defecto mal configurado en infraestructura de hosting
compartida del Estado, no una serie de coincidencias. No vale la pena
seguir intentando adivinar el dominio real de cada uno uno por uno — mejor
buscar el dominio correcto por separado cuando haga falta una institución
específica.

**Dos sitios más protegidos por Incapsula**, además del micrositio de
Interior: **CNE** (Consejo Nacional Electoral, `cne.gob.ec`, 403 directo a
`httpx` con firma Incapsula en el body — confirmado con un segundo método
en la sexta pasada, `cne.gob.ec/estadisticas/bases-de-datos/` da página en
blanco también vía el browser real, no solo `httpx`) — datos electorales
quedan fuera de alcance sin resolver el WAF. **MIDUVI**
(`miduvi.gob.ec`) falla directo a nivel TLS
(`SSL: UNEXPECTED_EOF_WHILE_READING`) tanto con `httpx` como con el
browser real — no es un problema de geografía ni de WAF, el sitio
simplemente no responde bien. No se encontró un dominio alternativo
vigente en la búsqueda web — a diferencia de SENESCYT→MINEDEC y
Finanzas→MDEP, no hay evidencia de que MIDUVI se haya renombrado, solo de
que su sitio está caído.

### Sexta pasada — Contraloría resuelto, desnutrición, PGE, SRI, SENADI, cultura, género

Daniel: profundizar Contraloría "no queremos perdernos nada", más
desnutrición/INEC/Presupuesto General del Estado/CNE, luego
SRI/ENES/IEPI/cultura/mujeres.

**Contraloría — resuelto de punta a punta.** El botón de descarga de
"Informes aprobados" llama a una función JS (`down('pesdoc', 67)`) que
arma la URL `contraloria.gob.ec/WFDescarga.aspx?id={id}&tipo=pesdoc&op=d` —
confirmado real, sin necesidad de browser: descargué el de enero-marzo 2023
y es un **CSV real de 155 KB**, no un PDF — columnas `Unidad de Control;
Entidad; Diligencia; Periodo Desde; Periodo Hasta; Tipo de informe; N°
Informe; Fecha Aprobación`, una fila por informe de auditoría aprobado a
*cualquier* institución pública del país. Totalmente scrapeable con
`httpx` una vez que se conoce el patrón de URL (falta solo mapear los `id`
de cada trimestre, visibles en el HTML de la página). Probablemente el
hallazgo más *inmediatamente accionable* de toda la investigación — sin
JS, sin login, sin captcha, datos estructurados de verdad.

**Integrado 2026-08-29** (`helpers/sources/contraloria_client.py`,
`tools/list_contraloria_informes.py`, `tools/get_contraloria_informe.py`).
El `id`/`tipo` de cada trimestre se scrapea en vivo desde
`contraloria.gob.ec/Portal/24287` (no hardcodeado, a diferencia de SIPA —
aquí sí se agrega un trimestre nuevo cada ~3 meses, confirmado por el
propio historial: 9 documentos disponibles a la fecha, del rango
ene-mar-2023 a abr-jun-2024). La descarga+parseo reutiliza
`helpers/csv_reader.preview_csv` en vez de reimplementar el manejo de CSV.

**Bug real encontrado y corregido de paso, en infraestructura
compartida:** `helpers/csv_reader.py`'s `_parse_csv_bytes` adivinaba el
delimitador contando ocurrencias de `,`/`;`/tab/`|` en los primeros 2000
caracteres del archivo — funciona para la mayoría de CSVs, pero **falla
en vivo contra los CSV reales de Contraloría**: sus columnas `Diligencia`
son prosa en español ("Examen sobre procesos, contratos, convenios...")
con varias comas por fila, y en una muestra de ~5 filas el conteo de comas
(30) superó por poco al de punto y coma (29, el delimitador real),
partiendo cada fila en un solo campo gigante en vez de 9 columnas. Se
reemplazó por `csv.Sniffer` (que pondera consistencia entre filas, no solo
conteo bruto) con fallback a contar solo en la primera línea (encabezado)
si Sniffer no logra decidir. Corregido y verificado en vivo — este bug
afecta a `preview_csv`/`preview_resource_data` en general, no solo a
Contraloría, así que cualquier CSV de otra fuente con texto libre
comma-heavy en las primeras filas se beneficia de la corrección.

**Desnutrición — ya cubierta, confirmado que no hay gap.** La Secretaría
Técnica "Ecuador Crece Sin Desnutrición Infantil" (`organization=stecsdi`
en CKAN, 3 datasets de alertas cantonales en tiempo real) no tiene sitio
propio (opera vía redes sociales y páginas de MSP/MEF) — su organización
CKAN es el único punto de acceso real. `search_datasets(query="desnutricion")`
además encuentra ENSANUT 2012/2018, ECV, y "MSP_Nutrición" — 8 datasets en
total, todos ya reachable.

**Presupuesto General del Estado — ya cubierto, muy a fondo.**
`organization=ministerio-de-economia-y-finanzas` en CKAN tiene **97
datasets**, incluyendo ejecución presupuestaria mensual a nivel de Unidad
de Administración Financiera. El slug CKAN conserva el nombre viejo del
ministerio pese a la fusión a "Desarrollo Económico y Productivo" —
mismo patrón de rezago que otros casos.

**SRI** — ver sección propia arriba (127 datasets CKAN).

**Cultura** — `organization=mcyp` (Ministerio de Cultura y Patrimonio) ya
tiene 6 datasets reales en CKAN (visitantes de museos, usuarios de
bibliotecas/archivos históricos, beneficiarios de fondos de patrimonio
cultural, Registro Único de Artistas y Gestores Culturales - RUAC). Ya
reachable, sin gap identificado.

**Mujeres/Género — hallazgo real.** El **Consejo Nacional para la
Igualdad de Género (CNIG)**, `igualdadgenero.gob.ec`, tiene una sección
"Violencia" con el mismo patrón de acordeón `download-monitor` ya
confirmado scrapeable en otros sitios: "Femicidios y Homicidios
Intencionales de Mujeres" (según búsqueda web, una "Matriz de Femicidios"
actualizada **semanalmente** desde agosto 2014 — la periodicidad más alta
encontrada en toda esta investigación) y series de violencia de género
desagregadas por provincia, etnia, discapacidad, edad y quintil de
ingreso. También coordina con INEC la encuesta ENVIGMU (2019, ya en CKAN)
y publica la serie "Mujeres y Hombres en Cifras". No se confirmó el link
de descarga exacto de la matriz de femicidios (no se llegó a expandir el
acordeón), pero el patrón ya probado en otros sitios da alta confianza de
que es real y accesible sin fricción.

