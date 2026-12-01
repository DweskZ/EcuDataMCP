# Research — Fuentes de datos investigadas

Parte de [RESEARCH.md](../RESEARCH.md), el índice de las notas de investigación.

## Fuentes de datos investigadas

### SRI — página de datasets

Hecho: tool `search_sri_datasets` + `helpers/sources/sri_client.py`. Verificado en
vivo (2026-08-16, con acceso real al portal): 130 enlaces directos (71 CSV,
46 ZIP, 13 XLSX — el desglose por formato cambió un poco vs. la cifra
original de este ítem, pero el total ronda igual ~130; el portal se
actualiza con nuevos años). La página es un CMS Liferay sin API — cada
archivo vive en un `<p>` con una etiqueta corta junto al link de descarga;
**ojo:** el agrupamiento por sección (`data-analytics-asset-title`) no es
confiable — la sección de Recaudación real está mal titulada "Prueba" en el
HTML — así que el parser indexa cada archivo por su propia etiqueta/URL en
vez de confiar en el título de la sección que lo contiene. Caché de 6h.

**Cobertura vía CKAN (2026-08-29):** `organization=sri-servicio-de-rentas-
internas` tiene **127 datasets** (recaudación de impuestos por año
2017-2024, prestadores de servicios digitales, catastro de agregadores de
pago, autorizados para facturación electrónica...) — aparte del scraper
propio arriba. Puede haber traslape, pero el catálogo CKAN es rico por sí
solo y ya reachable con los tools genéricos.

### Banco Central del Ecuador (BCE)

Hecho: tools `search_indicadores_bce`/`get_indicador_bce` +
`helpers/sources/bce_client.py` sobre la API pública sin autenticación de BCEData
(`contenido.bce.fin.ec/wp-json/bcedata/v1/`), no documentada oficialmente
pero confirmada con `curl` plano.

**Remesas de trabajadores — `search_bce_remesas`
(`helpers/sources/bce_remesas_client.py`).** Cubre resultados agregados, serie
histórica y bases mensuales de remesas, incluida la desagregación por
entidad remisora/receptora disponible desde julio de 2025
(`https://contenido.bce.fin.ec/series-de-datos-remesas-de-trabajadores/`).
Ojo con el corte metodológico: la serie "Histórica" (pre-cambio de
metodología) y la serie "BDD" (post-cambio) no son directamente
comparables — son dos series distintas, no una continuación simple una de
la otra.

**Hallazgo grande (2026-08-29): la "Información Estadística Mensual"
(IEM/IEEM)**, el boletín insignia del Banco Central, mucho más allá de lo
que cubre la API BCEData ya integrada.
`contenido.bce.fin.ec/documentos/informacioneconomica/PublicacionesGenerales/IndiceIEM.html`
lista los boletines desde hace décadas (numerados; No. 2087-2092 =
enero-junio 2026, uno por mes, confirmado en vivo — es exactamente el
"catálogo con publicaciones mensuales" que motivó esta búsqueda). Cada
boletín (`.../IEMensual/m{n}/IEM{n}.zip`, patrón de URL predecible por
número) es un ZIP real y descargable — confirmado el de junio 2026 (No.
2092): **11.5 MB**, contiene docenas de cuadros: estadísticas monetarias y
financieras (M1/M2, tasas de interés, reservas internacionales, balance
sectorial por tipo de entidad), finanzas públicas (operaciones del SPNF,
base devengado, % del PIB), y más secciones no leídas todavía (sector
externo, cuentas nacionales, precios, sector real). Mucho más rico que los
indicadores curados de BCEData. También hay un PDF de la publicación
completa por boletín (`IEM{n}.pdf`). Candidato real y fuerte para una
integración nueva (`helpers/sources/bce_iem_client.py` o similar) — el volumen de
cuadros por boletín es grande, no trivial, pero el acceso en sí no tiene
fricción (sin registro, sin captcha).

### Superintendencia de Compañías (Supercías)

Hecho: directorio de compañías (`search_companias`/`get_compania_info`,
226k+ compañías, actualizado a diario, parseado desde el export Excel
estático del portal), ranking financiero (`search_ranking`/`get_financials`,
~38 ratios financieros por compañía y año fiscal, años fiscales 2008-2025 sin
huecos, ratios desde 2018, sobre un SQLite local construido en segundo plano
por `helpers/sources/supercias_financials_build.py`; ver § Supercías — cobertura por
año del Ranking de Compañías) y registro de auditores externos
(`search_auditores`/`get_auditor_info`).

### Instituto Geofísico (IG-EPN)

Hecho: tool `search_sismos` sobre el catálogo sísmico público, con caché TTL
y parseo tolerante del CSV.

**Sin enlace por evento (verificado 2026-11-18).** El export estático de
páginas de evento (`/portal/eventos/www/events/<id>/overview.html`, y las
variantes `/events/<id>/`, `/index.html` y `/overview`) está congelado desde
el 13 de junio de 2026: el índice `/portal/eventos/www/` solo lista eventos
hasta `igepn2026lmib`, cuya página sí responde 200, mientras `events.csv`
sigue actualizándose (última modificación 15 de noviembre). Todo id posterior
(`igepn2026wjlq`, `igepn2026wgpo`, `igepn2026wbtt`) da 404, así que
`search_sismos` ya no devuelve `url` por evento y apunta al feed
(`url_fuente`). Si el IG-EPN reactiva el export, basta con volver a armar la
URL con el id.

**Hora del feed: UTC (verificado 2026-11-19).** La columna `time` de
`events.csv` no dice su zona, y el cliente la leía como hora continental de
Ecuador (UTC-05:00), con lo que toda hora salía cinco horas corrida. Contra el
catálogo del USGS, cuatro eventos aparecen en ambos con la hora de origen a
menos de 9 segundos del valor crudo del feed (el de Guayaquil: feed
`2026/11/19 05:49:27`, USGS `05:49:26 UTC`; en Ecuador eran las 00:49), así que
la columna es UTC. Con la consulta del USGS (`fdsnws/event/1/query`, caja
lat -8..3, lon -84..-74) se puede repetir la comprobación.

**Solución automática vs. revisada.** El feed trae primero una solución
automática (`status` vacío) y la revisa después (`confirmed` o `reviewed`), y
los valores cambian: el sismo de Tena del 15 de noviembre pasó de 3,55 a 3,20
al confirmarse, y el de Guayaquil del 19 de noviembre figuraba como 5,47
automático mientras el USGS lo daba en 4,8 (mww, revisado) a 69 km de
profundidad. Una respuesta guardada que cite un evento sin revisar debe
decirlo.

### Ecuador en Cifras / portal BI del INEC

**Construido 2026-08-29:** `helpers/sources/inec_client.py` +
`search_inec_estadisticas`/`get_inec_estadistica_files`. Confirmado en vivo
que cada página de tema (~75 en total) es HTML plano de WordPress, sin JS —
los links a boletín/metodología/series históricas están directamente en el
HTML servido (`<a href=".../documentos/web-inec/.../archivo.pdf">`, a veces
envolviendo solo un `<img>` de ícono, sin texto — por eso las etiquetas se
derivan del nombre de archivo, no del texto del link).

**Sin API ni sitemap de temas — se usa el menú de navegación en su lugar.**
Cada página de tema trae embebido el mismo menú "mega-menu" de ~75 links
(`<a class="mega-menu-link" href="...">Nombre</a>`), así que basta con
descargar *cualquier* página de tema para extraer la lista completa; se
usó la del IPC (`indice-de-precios-al-consumidor`) como semilla por ser un
tema insignia poco probable de renombrarse. **Importante — ni la raíz del
dominio ni `/estadisticas/` sirven para esto, confirmado en vivo:**
- `https://www.ecuadorencifras.gob.ec/` sirve un shell de meta-refresh
  (`<meta http-equiv="Refresh" content="0; url=.../institucional/home/">`)
  cacheado por W3 Total Cache **desde 2021-06-16** — un `GET` plano (sin
  navegador) nunca ve el sitio real, solo ese shell viejo.
- `https://www.ecuadorencifras.gob.ec/estadisticas/` sirve una vista
  Liferay completamente distinta y no relacionada (`generator 2018.1.1.386`,
  clase `nojs`) — un navegador real termina mostrando el home moderno ahí
  (probablemente por JS del lado del cliente), pero un `GET` plano solo ve
  el shell viejo, igual que la raíz.
- Las páginas de tema individuales (`/actividades-y-recursos-de-salud/`,
  `/indice-de-precios-al-consumidor/`, etc.) sí son 100% reales y frescas
  vía `GET` plano — el problema es específico de esas dos URLs "índice",
  no del sitio en general.

**Comparado contra ANDA, 2026-08-29 (pedido de Daniel: "analiza contra
ANDA").** `/estadisticas/` no es redundante con ANDA (`helpers/sources/anda_client.py`,
ya construido) — son capas distintas de lo que publica el INEC:

- **IPC** está catalogado en ANDA para cada año 2020-2026, pero cada entrada
  dice explícitamente `microdatos disponibles: no (solo agregados)` — es un
  registro de metadata sin nada descargable detrás. Lo que sí existe —
  boletín técnico, metodología, y sobre todo la serie histórica completa en
  Excel/CSV — vive únicamente en `/estadisticas/`. Confirmado en vivo vía
  `search_anda(query="indice precios consumidor")` contra el servidor MCP en
  producción.
- Esto generaliza a cualquier operación de tipo índice/agregado (comercio
  exterior, cuentas nacionales, construcción...): ANDA cataloga la operación
  como referencia bibliográfica pero no carga microdatos porque no los hay
  por diseño — el agregado publicado es el dato en sí, y ese agregado solo
  está en `/estadisticas/`.
- **Conclusión: `/estadisticas/` sigue siendo el objetivo correcto y de
  mayor prioridad** para `helpers/sources/inec_client.py` — es la única fuente para
  el tipo de contenido que ANDA estructuralmente no puede tener (series
  agregadas publicadas + boletines/metodología), no algo que se pueda cubrir
  ampliando ANDA.

**Banco de Datos Abiertos (BIINEC), aportado por Daniel 2026-08-29:**
`aplicaciones3.ecuadorencifras.gob.ec/BIINEC-war/index.xhtml` — una
aplicación JSF/PrimeFaces separada de las páginas `/estadisticas/` de abajo,
con su propio catálogo categorizado: tres ramas (Sociodemográficas y
Sociales, Económicas, Ambiente y Otras Estadísticas), cada una con un árbol
de temas (Población y Migración, Pobreza, Trabajo, Educación, Salud,
Ingresos y Consumo, Protección Social, Asentamientos Humanos y Viviendas,
Justicia y Crimen, Condiciones de Vida y Problemas Sociales, Uso del
Tiempo...). Cada tema lista sus "operaciones estadísticas" (p. ej. bajo
Salud: ENSANUT, ENDI, Camas Hospitalarias, Egresos Hospitalarios, Registro
de Recursos y Actividades de Salud); cada operación tiene un selector de
año y luego de período (ANUAL en los casos probados), y al fijar ambos
aparece la lista de archivos descargables (Base de Datos STATA, Datos
Abiertos CSV, a veces XLSX/ZIP/PDF según el ícono de tipo) con su peso en
MB, un rating en estrellas y un contador de descargas acumuladas por año
(confirmado en vivo: ENSANUT 2019 con 3,420 descargas, "Datos Abiertos CSV"
de 30.8 MB). La barra lateral "Top Descargas" del home ya adelanta los
datasets más pedidos (ENEMDU 2018/2019, ECV 2014...).

**Fricción real:** a diferencia de los links planos `<a href>` de
`/estadisticas/`, el botón "Descargar" aquí es un `p:commandButton
ajax="false"` de PrimeFaces (`PrimeFaces.monitorDownload` +
`PrimeFaces.bcn`) — el clic hace un POST a `index.xhtml` que arrastra el
`javax.faces.ViewState` de la sesión y el árbol de selección acumulado
(rama → tema → operación → año → período), no una URL fija reusable.
Replicar esto sin browser requeriría reconstruir esa secuencia de POSTs con
`httpx` (cookie de sesión + ViewState re-leído en cada paso), no un simple
`GET` a una URL de archivo — bastante más fricción que el resto del
catálogo de `ecuadorencifras.gob.ec`. Sin confirmar todavía si el
ViewState es estable entre pasos o cambia por cada postback (lo normal en
JSF es que cambie), lo cual determinaría si vale la pena automatizarlo.
Candidato interesante por el volumen y la organización taxonómica, pero
requiere una investigación de sesión aparte antes de decidir construir
`helpers/sources/inec_client.py` contra este endpoint en vez de (o además de)
`/estadisticas/`.

**BIINEC contra ANDA, 2026-08-29:** en su mayoría es redundante. Probado en
vivo contra el servidor MCP en producción:

- "Camas Hospitalarias" + "Egresos Hospitalarios" (dos temas separados en
  BIINEC) ya están en ANDA como una sola serie combinada "Estadísticas
  Hospitalarias Camas y Egresos", con microdatos sí disponibles, 2015-2024
  completo.
- ENDI (desnutrición infantil) ya está en ANDA, 2022 y 2023-2024.
- ENSANUT solo está en ANDA para 2018; el desplegable de año en BIINEC solo
  ofrecía 2014 y 2019 — mismo censo/encuesta, cero años en común entre las
  dos fuentes. Ninguna es superconjunto de la otra.
- Donde el contenido se solapa, ANDA se descarga con un link directo sin
  sesión; BIINEC exige repetir la secuencia de POSTs con ViewState de JSF
  (ver fricción arriba) para llegar al mismo archivo.

**Veredicto:** no vale la pena construir contra BIINEC para las operaciones
que se solapan con ANDA. Lo único potencialmente útil sería perseguir casos
puntuales de años faltantes (como ENSANUT 2014/2019) uno por uno, no una
integración completa del catálogo BIINEC.

**Análisis a fondo, 2026-08-29 (pedido explícito de Daniel: "analiza a
fondo si el otro sitio de banco de datos abiertos es útil").** Se revisó
en vivo la sesión JSF real (no solo se asumió), y se recorrieron a fondo
las tres ramas (Sociodemográficas, Económicas, Ambiente) para buscar
contenido genuinamente exclusivo, no solo repetir la comparación de la
pasada anterior.

1. **El flujo JSF resultó más simple de lo asumido — corrección a la nota
   de fricción de arriba.** Inspeccionando la respuesta real del POST del
   selector de año: no es un ajax parcial de PrimeFaces (XML
   `<partial-response>`), es un **postback completo clásico de JSF** — cada
   cambio de dropdown reenvía el formulario entero y el servidor devuelve
   la página HTML completa de nuevo, con un `javax.faces.ViewState` nuevo
   embebido (formato `-652696757013912769:-2931437765435945654`, sesión
   server-side vía `JSESSIONID`). Esto es mecánicamente idéntico al patrón
   ya implementado para ANDA (`list_microdata_files`: GET por el token,
   POST para aceptar) salvo que en vez de 1 paso son ~4 (rama → tema →
   año → período → botón "Descargar"), cada uno reanalizando el HTML
   completo (~70-80 KB) para extraer los campos ocultos y el ViewState del
   siguiente paso. Es más código que ANDA o `/estadisticas/`, pero no es
   un problema exótico — es un "JSF form walker" genérico, factible en una
   sesión de trabajo si algún día se justifica por el contenido.

2. **Rama Sociodemográficas (Salud) y Económicas (Cuentas Económicas):
   solapamiento casi total confirmado, cero contenido nuevo.** Las
   operaciones bajo "Cuentas Económicas" en BIINEC (Cuentas Satélite de
   Trabajo No Remunerado, de Educación, de Salud) son exactamente las
   mismas 3 páginas ya cubiertas por `/estadisticas/`. La taxonomía de
   BIINEC es, en la práctica, un espejo de la de `/estadisticas/` — mismo
   INEC, mismas operaciones, dos apps distintas exponiendo el mismo
   catálogo.

3. **Rama Ambiente y Otras Estadísticas — aquí sí aparece contenido que no
   está ni en ANDA ni en `/estadisticas/`.** De 10 operaciones listadas
   bajo "Ambiente", la mayoría vuelve a solaparse (Encuesta de Información
   Ambiental Económica en Empresas → "Módulo de Información Económica
   Ambiental en Empresas" en ANDA; GAD Municipales/Provinciales, ESPAC,
   Censo Agropecuario → ya cubiertos). Pero dos no aparecieron en ninguna
   búsqueda de ANDA ni en los 74 temas de `/estadisticas/` ya scrapeados:
   - **"Módulo de Desechos Peligrosos en Establecimientos de Salud –
     Registro Administrativo de Salud"** — confirmado real y vivo:
     seleccionando 2020 aparecen archivos reales (Base de Datos SPSS 703
     KB, Tabulados y series históricas 185 KB, Formularios 685 KB) y "119
     descargas para el año seleccionado". Es un registro chico y de nicho
     (bajo volumen de descargas), pero es un dataset real que no vive en
     ningún otro lado ya integrado.
   - **"Información Ambiental en Hogares"** — dos variantes, una atada a
     ENEMDU (años 2010-2025) y otra a ECV (solo 2014); son módulos
     ambientales anexos a esas encuestas, no encontrados como entidad
     propia en ANDA ni en `/estadisticas/`. No se confirmó el contenido de
     archivos (no se llegó a expandir el período), pero el patrón de años
     disponibles sugiere que es real, igual que el caso anterior.

4. **Diferenciadores de metadata que ningún otro tool expone:** BIINEC
   muestra un contador de descargas por año-operación (útil como señal de
   popularidad — ej. ENEMDU 2018 lidera con 15,160 descargas de un total
   sitewide de 365,374) y clasifica cada archivo con el esquema
   internacional de "5 estrellas de datos abiertos" (Tim Berners-Lee: 1★
   PDF/DOC/JPG con licencia abierta, 2★ XLS, 3★ CSV/XML no propietario...).
   Ninguna de las dos cosas es contenido de datos en sí, pero son señales
   que ni ANDA ni `/estadisticas/` exponen.

**Veredicto final:** BIINEC como integración *completa* sigue sin
justificarse — el grueso de su contenido duplica ANDA o `/estadisticas/`
tras una capa de scraping más cara. Pero no es "inútil" sin matices: la
rama Ambiente tiene un puñado de registros administrativos genuinamente
exclusivos (desechos peligrosos en salud, módulos ambientales de
ENEMDU/ECV). Si en algún momento hay interés específico en datos
ambientales/de residuos, vale la pena un scraper puntual y chico para esas
2-3 operaciones (no un cliente genérico de todo BIINEC) — el costo de
construirlo ya no es "requiere investigación de sesión aparte" como se dijo
antes, es conocido y acotado (~4 pasos de postback JSF por archivo).

**Construido 2026-08-29 (pedido de Daniel: versión "targeted", con aviso de
búsqueda manual si no se encuentra):** en vez de ese scraper de sesión,
`helpers/sources/biinec_extras.py` + `helpers/data/biinec_extras.json` +
`search_biinec_extras` — una lista pequeña y verificada a mano (sin llamada
HTTP, mismo patrón que `lookup_ubicacion`/`geo_data.py`) con los 3 registros
confirmados como exclusivos. Costo real de la alternativa completa vs. esto:
la versión JSF completa hubiera sido varios días de trabajo frágil (IDs de
componente PrimeFaces generados por fila, sesión con cookies, 5 POSTs
encadenados por archivo) para desbloquear ~3 datasets de bajo tráfico (119
descargas/año el más grande) que nadie ha pedido todavía — la versión
curada cuesta una fracción de eso y dice explícitamente "no encontrado en
este conjunto pequeño, busca manualmente" en vez de fingir cobertura
completa. `buscar_inec` (prompt) ahora llama a este tool en su paso 3 en vez
de solo mencionar BIINEC en prosa.

**Corrección 2026-08-28:** una conclusión anterior el mismo día ("callejón
sin salida") era falsa. El primer pase entró por
`ecuadorencifras.gob.ec/institucional/home/` (un subsitio institucional
viejo con navegación de ~2017) y por `inec.gob.ec` sin `www` (dominio
distinto, nunca fue el sitio real) — ninguno de los dos es el portal real,
y de ahí salió la conclusión errónea de que el dominio estaba abandonado.

**Re-investigado con más cuidado:** `www.ecuadorencifras.gob.ec` es el sitio
oficial del INEC, activo y publicando en 2026 (confirmado con búsqueda web y
en vivo — última publicación al momento de revisar: "IPCO - julio 2026",
21/08/2026). La página `/estadisticas/` es un catálogo enorme y
genuinamente vivo: decenas de temas (IPC, ENEMDU, ENSANUT, pobreza,
comercio exterior, cuentas nacionales, construcción, REBPE...), cada uno
con su propia página. Por ejemplo, la del IPC
(`/indice-de-precios-al-consumidor-ipc/`) linkea, para julio 2026, boletín
técnico en PDF, presentación de resultados en PDF, metodología en PDF, y
series históricas completas en Excel y CSV
(`Tabulados_y_series_historicas_CSV.zip`) — todos son links HTML planos,
sin JS de por medio, confirmado bajando el PDF y el ZIP directo con `httpx`
sin browser. Candidato fuerte para una integración real
(`helpers/sources/inec_client.py` + tools de búsqueda/descarga), simplemente no se
construyó nada todavía porque el alcance (decenas de categorías × años de
histórico) es más grande que una sesión de investigación.

### LOTAIP como fuente transversal

**Candidato, 2026-08-28,** encontrado investigando IESS (ver nota de
Transparencia más abajo). Ley Orgánica de Transparencia y Acceso a la
Información Pública: obligatoria para toda institución pública
ecuatoriana, cada una publica su propio portal LOTAIP (resoluciones,
contratación, balances, exámenes de Contraloría...). Si la estructura
resulta suficientemente uniforme entre instituciones, podría ser una fuente
transversal reutilizable en vez de una integración por institución. Sin
investigar más allá de confirmar que existe en IESS — falta revisar si el
formato/URL se repite en otras instituciones antes de decidir si vale la
pena.

### IESS (Instituto Ecuatoriano de Seguridad Social)

**Agregado 2026-08-16, pedido por Daniel: tienen boletines/reportes en PDF
en su propio portal.** Ya reachable hoy vía CKAN genérico
(`organization="instituto-ecuatoriano-de-seguridad-social"`) — 3 datasets:
afiliados activos del Seguro General Obligatorio y Régimen Especial
Voluntario, pagos y beneficiarios del Seguro de Desempleo (verificado en la
sección de verificación e2e de abajo), encuesta familiar del Seguro Social
Campesino.

**PDFs confirmados 2026-08-28:** una revisión anterior con HTTP plano no
encontró links `.pdf` porque el navegador real primero renderiza JS; con el
browser real se encontró la sección "Boletines Estadísticos"
(`iess.gob.ec/es/estadisticas`), con boletines anuales desde 2006 hasta
2024 (el más reciente: 142 páginas, 4.16 MB). Cada entrada es una vista
Liferay `document_library_display` (HTML, no el PDF en sí); el PDF real
vive en `iess.gob.ec/documents/10162/<id>/<nombre>.pdf`, extraído del
`href` en esa página. `read_pdf` lo lee correctamente — 40 caracteres de
texto en la portada, confirmado en vivo.

**Investigación más a fondo del portal, 2026-08-28** (pedido explícito de
Daniel: "investigar boletines del IESS y otro material más allá de los
portales que tenemos"):

- **Estudios Actuariales** (`iess.gob.ec/estudios-actuariales/`) — mismo
  patrón Liferay que los boletines (vista `guest/estudios-actuariales-
  {año}`, PDF real en `iess.gob.ec/documents/10162/...`). Confirmados sets
  completos para 2010, 2013, 2018 y 2020 — el de 2020 solo trae 14 PDFs
  reales (valuación actuarial y su aprobación por fondo: IVM, Salud,
  Riesgos del Trabajo, Seguro Social Campesino, Cesantía, Desempleo, más
  tablas de mortalidad). **Bug real encontrado y corregido en el mismo
  pase:** el PDF de valuación del fondo IVM pesa 14.6 MB, casi 3× el tope
  de 5 MB de `read_pdf` — la descarga truncada producía un mensaje
  engañoso ("está corrupto") en vez de explicar que se cortó a la mitad.
  Corregido: `read_pdf` ahora detecta la descarga truncada *antes* de
  intentar parsear (mismo patrón que `.zip`/`.tar.gz` truncados) y da un
  mensaje accionable. El resto de PDFs del set 2020 (0.29–1.7 MB) están
  dentro del tope y se leen bien — verificado en vivo.
- **Informes de Auditoría** (`iess.gob.ec/es/informes-de-auditoria`) —
  archivo real y grande: carpetas por año 2007–2025, entre 1 y 42
  documentos por año (~344 documentos en total). El listado de carpetas,
  el listado de documentos dentro de cada carpeta, y la página de detalle
  de cada documento son HTML servido por el servidor — confirmado con
  `httpx` plano, sin browser, en los tres niveles. **Corrección 2026-08-28
  (mismo día):** una nota anterior decía que el link al PDF real "solo
  aparece después de JS" y que haría falta un browser headless — eso era
  un falso negativo: el primer intento buscaba únicamente URLs que
  terminan en `.pdf`, pero el link real no tiene extensión en la URL
  (`iess.gob.ec/documents/10162/25751514/DNA7-SySS-0001-2024?version=1.0`,
  `Content-Type: application/pdf` confirmado por header, 9.2 MB). Con un
  regex que no exige extensión, el link aparece directo en el HTML plano
  de la página de detalle. Conclusión correcta: los 344 documentos son
  enumerables y descargables sin ningún browser, headless o no —
  candidato real para un tool de búsqueda/lectura
  (`search_iess_auditorias` o similar) encadenado con `read_pdf`. No
  construido todavía; ya no hay ninguna barrera técnica identificada.
- **Transparencia / LOTAIP** (`iess.gob.ec/transparencia/`) — confirmado:
  IESS publica su portal LOTAIP (resoluciones, exámenes de Contraloría,
  contratación pública, balance financiero del BIESS, etc.). LOTAIP es
  obligatorio por ley para *toda* institución pública ecuatoriana, no solo
  IESS — si este patrón resulta automatizable en algún portal,
  probablemente se repite en decenas de instituciones.

**Construido 2026-09-04** (`helpers/sources/iess_client.py`,
`tools/list_iess_colecciones.py`, `tools/get_iess_archivos.py`): las tres
colecciones documentadas arriba (Boletines Estadísticos, Estudios
Actuariales, Informes de Auditoría) quedaron cubiertas por dos tools —
`list_iess_colecciones` (catálogo: qué años/conteos tiene cada colección) y
`get_iess_archivos(coleccion, anio=None, query="")` (documentos resueltos a
URL directa, filtrables por colección/año/texto). Antes de escribir el
parser se re-verificó en vivo la estructura exacta de las tres páginas con
`httpx`/`curl` plano (sin browser) — varias correcciones reales a las notas
de arriba:

- **Boletines: 26 confirmados, no ~19.** La nota de 2026-08-28 sólo revisó
  la primera página de la lista (20 filas) y concluyó "2006-2024". La lista
  está paginada (`cur2`/`delta2`, requiere además los parámetros de ruteo
  de portlet Liferay `p_p_id=110_INSTANCE_zIm8&p_p_lifecycle=0&...` — un
  `cur2` "pelado" sin esos parámetros re-sirve la página 1 en silencio, un
  bug real que se encontró y corrigió en el mismo pase). La página 2 trae 6
  boletines más, hasta "BOLETIN ESTADISTICO 01" de **1978** — el archivo
  real cubre 1978-2024, no solo 2006-2024.
- **Estudios Actuariales: 4 años confirmados en vivo, no solo mencionados.**
  El índice (`iess.gob.ec/estudios-actuariales/`) enlaza hoy exactamente
  2010, 2013, 2018 y 2020 (confirmado además que `-2007` a `-2025` dan 404
  salvo esos tres años con sufijo; el "2013" es un caso especial: su enlace
  visible dice "Estudios Actuariales 2013" pero apunta a la URL *base* sin
  sufijo de año, `estudios-actuariales` sin `-2013` — no es un typo, es
  como está publicado). El scraper descubre estos años leyendo el índice en
  vivo (no están hardcodeados), así que un año nuevo que IESS agregue
  aparece sin cambio de código. 47 documentos totales resueltos (7 en el
  set base/2013, 8 en 2010, 13 en 2018, 14 en 2020 — coincide con el conteo
  de 14 ya documentado arriba). Dos formas de página confirmadas: 2018/2020
  (y el set base) enlazan directo a `documents/10162/<carpeta>/<archivo>`;
  2010 usa una ruta estática completamente distinta,
  `iess.gob.ec/informacion/Estudios_Actuariales_2010/<archivo>.pdf` — no es
  el patrón Liferay en absoluto, hay que soportar ambas formas.
- **Informes de Auditoría: 325 documentos confirmados en 20 carpetas
  (2007-2026), no ~344 en 2007-2025.** La cifra de "~344" de la nota
  anterior venía de una revisión parcial; la tabla de carpetas por año
  (columna "Número de documentos" de la página índice) suma exactamente
  325 en vivo. Además ya existe una carpeta 2026 (vacía, 0 documentos) que
  no existía cuando se escribió la nota original. El bug de "el link real
  no tiene extensión `.pdf`" que la nota de arriba ya había corregido se
  resolvió aquí de forma distinta a lo sugerido (`Content-Type` por
  request): la página de detalle de cada documento (patrón Liferay
  `document_library_display`, compartido con Boletines) trae un enlace
  "Descargar" cuyo ícono (`file_system/large/<ext>.png`) declara el
  formato real sin necesidad de una petición `HEAD`/`Content-Type` por
  documento — confirmado en vivo con el ejemplo exacto de la nota
  (`DNA7-SySS-0001-2024`, ícono `large/pdf.png`, URL sin `.pdf`). El mismo
  patrón de ícono resuelve Boletines y (donde aplica) los enlaces sin
  extensión de Estudios Actuariales 2018 ("Seguro Riesgos del Trabajo",
  "Seguro Desempleo" — confirmado antes con `Content-Type: application/pdf`
  vía header, y ahora también coherente con el ícono).
- **Paginación dentro de un año**: un año con más de 20 documentos (ej.
  2009, 42 documentos, el máximo confirmado) pagina con
  `_110_INSTANCE_vu7F_cur2=N&_110_INSTANCE_vu7F_delta2=20` sobre la misma
  URL amigable `.../document_library_display/vu7F/view/<carpeta>` — sin
  necesitar los parámetros `p_p_id` completos que sí hacen falta en la
  página raíz de Boletines/Informes (esas son rutas Liferay "amigables"
  con el portlet ya codificado en el path, a diferencia de la página
  índice que se sirve por query string). Verificado en vivo: 2009 pagina a
  3 páginas (20+20+2) y las 42 URLs distintas coinciden con el conteo de
  la tabla de carpetas.
- **Caché**: las tres colecciones son archivos históricos/append-only (un
  boletín o año de auditoría nuevo aparece a lo sumo unas pocas veces al
  año), TTL de 6 horas (21600s) igual que `helpers/sources/sgr_publicaciones_client.py`.
  `get_iess_archivos(coleccion="informes_auditoria")` exige `anio` (a
  diferencia de las otras dos colecciones, que siempre se resuelven
  completas): un año puede traer hasta 42 documentos, cada uno con su
  propia petición a la página de detalle para resolver la URL real, así
  que no hay una llamada barata de "todos los años" — `list_iess_colecciones`
  expone el catálogo de años/conteos primero para que el llamador elija.
- Verificado en vivo con las funciones reales del MCP (no solo con
  `httpx`/`curl` sueltos): `list_iess_colecciones`,
  `get_iess_archivos(coleccion="boletines", anio=2024)`,
  `get_iess_archivos(coleccion="estudios_actuariales", anio=2020)`,
  `get_iess_archivos(coleccion="informes_auditoria", anio=2025)` (carpeta
  de 1 solo documento) y el caso de error cuando falta `anio` para
  `informes_auditoria` — todos devuelven datos reales y URLs que resuelven
  a `documents/10162/...`.

**Actualización 2026-12-01 (Estudios Actuariales):** el índice enlaza ahora
**6 años** (2010, 2013, 2018, 2020, 2022 y 2024), no 4. El tool los recogió
solo, porque los años se leen del índice. Pero la revisión encontró un bug
real: las páginas de 2022 y 2024 enlazan la valuación del fondo IVM con URL
absoluta (`https://www.iess.gob.ec/documents/10162/45787561/IESS_IVM_estudio_actuarial_2022.pdf`
y `https://www.iess.gob.ec/informacion/Estudios_Actuariales/IESS_IVM_estudio_actuarial_2024.pdf`),
y el regex solo aceptaba enlaces relativos. El tool listaba el informe de
aprobación de IVM pero no la valuación misma. Corregido: ahora acepta ambos.
Total en vivo: 71 documentos (8 en 2010, 12 en 2013, 13 en 2018, 14 en 2020,
12 en 2022, 12 en 2024). Las dos valuaciones IVM pesan 12 MB (2022) y 21 MB
(2024), ambas `Content-Type: application/pdf`, por encima del tope de 5 MB
de `read_pdf`.

### SENESCYT / Educación Superior / MINEDEC

Pedido explícitamente por Daniel. Datos de educación superior, becas,
registro de títulos. **Revisado 2026-08-16: ya reachable hoy, sin código
nuevo,** vía los tools CKAN genéricos
(`organization="secretaria-de-educacion-superior-ciencia-tecnologia-e-innovacion-senescyt"`
en `datosabiertos.gob.ec`) — 13 datasets: matrícula de universidades
particulares (UEP) 2015-2023, docentes de UEP 2015-2022, oferta académica
de las IES, artículos en revistas indexadas, y varias versiones fechadas de
la base de becarios (agosto 2024, marzo 2024, diciembre 2023, agosto 2023,
sin fecha ×2) — esta última con versiones repetidas sugiere que conviene
usar solo la más reciente o investigar si son acumulativas. Ojo, no cubre
registro de títulos (lo pedido explícitamente por Daniel) — ese dato no
aparece en el CKAN.

Portal propio también encontrado, "Portal de Indicadores de Educación
Superior" (SIAU,
`https://siau.senescyt.gob.ec/portal-de-indicadores-de-educacion-superior/`)
— WordPress con 5 secciones temáticas (Estudiantes, Oferta Académica,
Docentes, Títulos, Becas), pero cada sección es un dashboard de Power BI
embebido, no una API ni archivos descargables — mismo problema visual-only
ya visto en varios portales de este repo (nota: la comparación original con
Superbancos ya no aplica — Superbancos sí tiene boletines reales
descargables, ver más abajo).

**Corrección 2026-08-28 (mismo día):** una nota anterior decía "sigue sin
haber una fuente para registro de títulos" después de solo mirar de nuevo
la página principal del SIAU — conclusión apresurada, no una investigación
real. **Investigado a fondo con búsqueda web:** SENESCYT como marca
prácticamente desapareció — `senescyt.gob.ec/web/guest/consultas` redirige
hoy a `titulos-edusuperior.minedec.gob.ec` (Ministerio de Educación,
Deporte y Cultura — MINEDEC), lo que sugiere una fusión o renombramiento
institucional. Esa URL sí es el portal oficial de "Consulta de Títulos
Registrados": busca por apellidos + cédula/pasaporte, cita el Reglamento
General a la LOES (Art. 56) como único medio oficial de verificación.
Confirmado en vivo que es real y funcional. **Por qué sigue sin ser
candidato a tool:** el formulario exige un captcha ("Ingrese los
caracteres") antes de buscar — completar o evadir captchas está
explícitamente prohibido para este asistente (no es una limitación técnica
de scraping, es una regla operativa). La conclusión de fondo cambia de "no
existe" a "existe, es real, pero está detrás de un captcha por diseño
(verificación de identidad uno-a-uno, no un dataset masivo)" — no
automatizable bajo ninguna circunstancia. El dato de la organización CKAN
sigue funcionando sin cambios pese al renombramiento.

**Investigación adicional, mismo día** (Daniel: "investigate elsewhere, and
see what other senescyt data we can find"): la Educación Superior pasó a
ser un **Viceministerio dentro de `educacion.gob.ec`**
(`educacionsuperior.gob.ec` redirige a `educacion.gob.ec/edusuperior/`) —
confirma la fusión institucional apuntada arriba. Su página "Biblioteca"
(`educacion.gob.ec/edusuperior/biblioteca/`) es un archivo real y enorme:
**1,259 documentos descargables**, en un árbol de categorías anidadas por
año/tema desde 2013 hasta 2025 (PAC, Exámenes Especiales/auditoría,
Normativa, LOES, SNNA, Acuerdos, Indicadores ACTI, y una sección completa
"Dirección de Registro de Títulos" con manuales de proceso para títulos
nacionales/extranjeros y codificación SNIESE). Todo servido por el
servidor, sin JS — el acordeón visual está colapsado por CSS
(`display:none`), pero el HTML completo con los 1,259 links reales (plugin
WordPress `download-monitor`) ya está en la respuesta de `httpx` plano;
confirmado descargando uno (Indicadores de Ciencia, Tecnología e Innovación
del Ecuador (ACTI), PDF real). Mismo patrón que la Transparencia/LOTAIP de
IESS (PAC, exámenes de auditoría, normativa) pero en una plataforma
totalmente distinta (WordPress vs. Liferay de IESS) — refuerza la
hipótesis de que estas categorías se repiten entre instituciones no por
compartir tecnología sino porque las exige la ley (LOTAIP, PAC), así que un
scraper genérico "categorías legales comunes" podría generalizar mejor que
uno por-institución.

Sobre el registro de títulos específicamente: la carpeta correspondiente
contiene manuales/instructivos/acuerdos sobre *cómo funciona* el proceso de
registro, no una base descargable de títulos individuales — coherente con
que ese dato es personal/sensible y por eso solo se expone vía la consulta
captcha uno-a-uno de arriba, no como dataset masivo. Sin explorar:
`eod-prett.senescyt.gob.ec` (linkeado desde la página del Viceministerio,
propósito no investigado).

**Segundo archivo real, 2026-08-29, aparte de la "Biblioteca" ya
documentada:**
`siau.senescyt.gob.ec/estadisticas-de-educacion-superior-ciencia-tecnologia-e-innovacion/`
tiene su propio archivo de reportes reales (mismo patrón WordPress
`download-monitor`): Reporte PND, indicadores de educación superior/CTI,
índice de competitividad del Ecuador, inventario de indicadores CTI y
saberes ancestrales, caracterización de la demanda laboral — algunos
enlazan a instancias Nextcloud propias (`cloud-00.senescyt.gob.ec`,
`cloud-pro.senescyt.gob.ec`), igual que el manual del Geoportal del IGM. No
se encontró una sección específica de resultados del examen ENES/SNNA por
nombre en este archivo — ver INEVAL más abajo, que sí resultó ser la fuente
real para eso.

**Construido, 2026-09-10:** el archivo de reportes de SIAU descrito arriba
se confirmó en vivo otra vez y se construyó como `search_senescyt_estadisticas`
(`helpers/sources/senescyt_client.py`). La página mezcla dos mecanismos de descarga
reales en el mismo acordeón WPBakery ("w-tabs", 10 pestañas): 8 paquetes
WordPress Download Manager (título propio + badges Size/Last Updated + un
link `data-downloadurl=".../download/<slug>/?wpdmdl=ID&refresh=..."`, real
pero sin extensión visible en el HTML — `formato` queda "DESCONOCIDO", igual
que la Biblioteca de SGR) y 4 botones "Descargar" directos en 3 pestañas más
(un `.zip` propio con extensión real, y 3 enlaces a instancias Nextcloud del
propio SENESCYT — `cloud-00`/`cloud-pro.senescyt.gob.ec` — también sin
extensión visible). Total 12 archivos confirmados en vivo, no los 557/1260
de otras fuentes de este proyecto — es un archivo curado, no una base masiva.
Una pestaña ("Reporte de indicadores año 2021") anida dos paquetes WPDM
distintos bajo un solo título de acordeón ("Productos intermedios", "Reporte
de indicadores"); otra ("Reporte de indicadores año 2024") anida dos links
directos ("Primera parte", "Segunda parte") — ambos casos reales, confirmados
leyendo el markup crudo, no duplicados del parser.

**Bloqueado y luego resuelto el mismo día, 2026-09-10:** `educacion.gob.ec`
(el dominio de la Biblioteca y de `search_minedec_matricula`) estuvo
inalcanzable en la primera pasada de hoy (`SSL: UNEXPECTED_EOF_WHILE_READING`
con `httpx`, y timeout de conexión en un segundo intento) — mismo síntoma
documentado para MIDUVI, y consistente con una caída temporal del lado del
servidor (no bloqueo geográfico ni WAF: no hubo redirect ni challenge, la
conexión TLS simplemente no completó). Daniel confirmó estar conectado por
VPN; un reintento bajo esa VPN conectó sin problema (`educacion.gob.ec/` y
`search_minedec_matricula` ambos funcionando de nuevo) — sugiere que el corte
era específico de la ruta de red usada en el primer intento, no del
servidor. **Construido en el mismo pase, ya con el dominio alcanzable:**
`list_senescyt_biblioteca_categorias`/`get_senescyt_biblioteca_categoria_archivos`
(`helpers/sources/senescyt_biblioteca_client.py`), reutilizando exactamente el
mismo parser de `helpers/sources/sgr_publicaciones_client.py`/
`helpers/sources/arcsa_client.py` (`ul.ul-downloads`, `li.li-gray1` con `id="cat-N"`,
pares "ver"/"Descargar" `download.php?id=N&force=0/1`), retargeteado a
`educacion.gob.ec/edusuperior/biblioteca/`. Confirmado en vivo: 17 categorías
de primer nivel, 1.259 entradas en el documento completo (coincide
exactamente con la cifra de la pasada del 2026-08-28), 1.258 tras deduplicar
por categoría (2 ids se repiten — una vez dentro de la misma categoría,
correctamente deduplicada; otra vez across dos categorías distintas,
mantenida en ambas a propósito, igual que SGR/ARCSA). Categorías de primer
nivel confirmadas: Insumos Construcción Diagnóstico PND-ETN 2025-2029,
Consejo Ciudadano Sectorial del SNES y SNCTI, PAC SENESCYT 2023/2024/2025
(una categoría por año, no anidadas bajo un "PAC" compartido), El Concurso
de Méritos y Oposición, Indicadores ACTI, Mecanismo de Participación
Ciudadana, Dirección Administrativa, Consejo de Participación Ciudadana,
Participación Ciudadana, Exámenes Especiales, Publicaciones, Normativa,
LOES, SNNA, y Acuerdos (694 de las 1.259 entradas por sí sola). **Nesting
más profundo que cualquier instancia previa del patrón:** confirmado en vivo
hasta 3 niveles bajo Normativa (Normativa > "Reglamento de Servicios de
Registro de Títulos" > "a. Documento inicial" > archivo real) — la sección
"Dirección de Registro de Títulos" que la pasada del 2026-08-28 describió
como aparentemente propia vive en realidad anidada ahí, no como categoría de
primer nivel. `get_biblioteca_categoria_archivos` sigue sin construir un
breadcrumb completo (mismo diseño deliberado de SGR/ARCSA): para una ruta de
3 niveles, "subgrupo" queda como el encabezado más cercano únicamente.

**IEPI/SENADI (2026-08-29):** IEPI se convirtió en SENADI en 2018 (bajo el
paraguas de SENESCYT). Su dominio real y vivo es
`derechosintelectuales.gob.ec` (`propiedadintelectual.gob.ec` redirige
ahí). **Corrección el mismo día, a raíz de que Daniel preguntó
específicamente por patentes:** una nota anterior decía que el único
dataset de SENADI estaba mal catalogado bajo el instituto geológico —
resultó ser una búsqueda incompleta. `search_datasets(query="patentes")`
encuentra 4 resultados: 2 sí están mal catalogados bajo
`instituto-de-investigacion-geologico-y-energetico-iige` (el instituto
geológico), pero los otros 2 ("Número de solicitudes de Patentes de
Invención", con una versión con corte a jun-2022) están correctamente bajo
su propia organización, `servicio-nacional-de-derechos-intelectuales-
senadi`, con 8 datasets en total — ya alcanzable con los tools genéricos.
Patentes de invención específicamente ya cubiertas. La página de
estadísticas propia de SENADI encontrada antes es un artículo de noticia de
2017, no un portal de datos vivo — sin confirmar si existe uno más actual,
pero ya no hace falta para patentes.

### Cuenca en Datos

**Hecho 2026-08-28.** Verificado en vivo: CKAN 2.9.6, 92 datasets, 13
categorías temáticas, un solo publicador (GAD Municipal del cantón Cuenca).
Mismo shape de API que el portal nacional
(`package_search`/`package_show`/`resource_show`/...), así que en vez de un
cliente/tools nuevos y paralelos, los ~10 tools CKAN genéricos
(`search_datasets`, `list_recent_datasets`, `get_dataset_info`,
`list_dataset_resources`, `get_resource_info`, `preview_resource_data`,
`download_resource`, `query_resource_data`, `search_organizations`,
`get_organization_info`, `list_categories`, `get_category_info`, y
`detect_series_pattern`) ahora aceptan `source="nacional"|"cuenca"`.
`helpers/sources/ckan_client.py` resuelve la URL base según `source`
(`_resolve_source`/`_ckan_url`/`site_url`, nuevos), con caché de categorías
separada por fuente (`group_list:{source}`) para no mezclar las categorías
de ambos portales. Nuevas variables de entorno opcionales
`CUENCA_API_URL`/`CUENCA_SITE_URL`.

Verificado en vivo end-to-end: `search_datasets`, `list_categories`,
`search_organizations`, `get_dataset_info`, `list_dataset_resources`,
`get_resource_info` y `preview_resource_data` (CSV real: actas de sesiones
del Concejo Cantonal) devuelven datos correctos contra `source="cuenca"`;
confirmado también que una búsqueda `source` nacional no encuentra
contenido específico de Cuenca (los catálogos están genuinamente separados,
no es un fallback silencioso). Gap encontrado y cerrado 2026-08-28: varios
recursos de Cuenca son `.ods` — ver ítem `.ods` en "Formatos y tipos de
recursos" en ROADMAP.md.

Cuenca (el cantón) tiene además un portal propio de transparencia,
`transparencia.cuenca.gob.ec/es/datos-abiertos`, **distinto** del CKAN
"Cuenca en Datos" ya integrado — sin visitar, podría complementar o
solapar con lo que ya se tiene.

