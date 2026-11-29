# Research Notes

Investigation trail behind [ROADMAP.md](ROADMAP.md): live verifications, dead
ends, corrections, and the reasoning behind each open item. ROADMAP.md is the
tight checklist — read it first for current status. Come here for the "why"
and the evidence. Organized by topic, most-recent findings first within each
topic where the investigation happened over multiple passes.

---

## Fuentes de datos investigadas

### SRI — página de datasets

Hecho: tool `search_sri_datasets` + `helpers/sri_client.py`. Verificado en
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
`helpers/bce_client.py` sobre la API pública sin autenticación de BCEData
(`contenido.bce.fin.ec/wp-json/bcedata/v1/`), no documentada oficialmente
pero confirmada con `curl` plano.

**Remesas de trabajadores — `search_bce_remesas`
(`helpers/bce_remesas_client.py`).** Cubre resultados agregados, serie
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
integración nueva (`helpers/bce_iem_client.py` o similar) — el volumen de
cuadros por boletín es grande, no trivial, pero el acceso en sí no tiene
fricción (sin registro, sin captcha).

### Superintendencia de Compañías (Supercías)

Hecho: directorio de compañías (`search_companias`/`get_compania_info`,
226k+ compañías, actualizado a diario, parseado desde el export Excel
estático del portal), ranking financiero (`search_ranking`/`get_financials`,
~38 ratios financieros por compañía y año fiscal, años fiscales 2008-2025 sin
huecos, ratios desde 2018, sobre un SQLite local construido en segundo plano
por `helpers/supercias_financials_build.py`; ver § Supercías — cobertura por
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

**Construido 2026-08-29:** `helpers/inec_client.py` +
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
ANDA").** `/estadisticas/` no es redundante con ANDA (`helpers/anda_client.py`,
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
  mayor prioridad** para `helpers/inec_client.py` — es la única fuente para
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
`helpers/inec_client.py` contra este endpoint en vez de (o además de)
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
`helpers/biinec_extras.py` + `helpers/data/biinec_extras.json` +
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
(`helpers/inec_client.py` + tools de búsqueda/descarga), simplemente no se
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

**Construido 2026-09-04** (`helpers/iess_client.py`,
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
  año), TTL de 6 horas (21600s) igual que `helpers/sgr_publicaciones_client.py`.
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
(`helpers/senescyt_client.py`). La página mezcla dos mecanismos de descarga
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
(`helpers/senescyt_biblioteca_client.py`), reutilizando exactamente el
mismo parser de `helpers/sgr_publicaciones_client.py`/
`helpers/arcsa_client.py` (`ul.ul-downloads`, `li.li-gray1` con `id="cat-N"`,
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
`helpers/ckan_client.py` resuelve la URL base según `source`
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

---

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

**Integrado 2026-08-29** (`helpers/sipa_client.py`,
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

**Integrado 2026-08-29** (`helpers/contraloria_client.py`,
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

---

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
`list_ineval_familias`/`get_ineval_familia_archivos` (`helpers/ineval_client.py`).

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

---

## Verificaciones técnicas de calidad

### Búsqueda semántica

`search_datasets` pasa directo a búsqueda por palabra clave de CKAN, que
en general es débil frente al catálogo completo (consultas de una sola
palabra sin sinónimos ni relación semántica con el contenido real).
**Corrección 2026-08-27:** el ejemplo original de este ítem ("cacao"
devuelve muy pocos resultados) no se reprodujo verificando de nuevo contra
el portal real — `search_datasets(query="cacao")` y
`search_datasets(query="MPCEIP")` devuelven correctamente los 3 y 8
datasets relevantes respectivamente, incluyendo el dataset de precios FOB
de cacao del MPCEIP. La afirmación de que esta consulta específica fallaba
había quedado desactualizada (o nunca se verificó correctamente) y de paso
se repitió sin verificar en las notas de `detect_series_pattern` — corregido
ahí también. El problema de fondo (búsqueda por palabra clave sin
comprensión semántica) sigue siendo real y motiva el ítem en ROADMAP.md,
solo que sin este ejemplo concreto.

### `detect_series_pattern` — verificación end-to-end

Agregado 2026-08-27: nuevo tool `detect_series_pattern`. Toma el grupo de
recursos con nombre de serie periódica que ya detecta
`list_dataset_resources` (`possible_periodic_series`), descarga los dos
más recientes (hasta 500 filas c/u), busca una columna de fecha/período
por nombre de encabezado (`fecha`, `mes`, `año`, `periodo`, `semana`, ...)
y compara qué valores de período aparecen en ambos archivos. Solapamiento
alto → `acumulado` (el archivo nuevo ya incluye los períodos del anterior,
basta con leer el más reciente); solapamiento casi nulo → `incremental`
(cada archivo cubre un período distinto, hay que combinarlos); si no hay
solapamiento claro o no se detecta ninguna columna de período, devuelve
`indeterminado` en vez de adivinar.

**Verificado 2026-08-27 contra el portal real**
(`base-de-datos-seguro-desempleo` de IESS) — encontrados y corregidos dos
bugs reales durante la verificación, no solo confirmación:

1. Los CSV de IESS traen 1-3 filas de título/banner antes del encabezado
   real (ej. `Monto pagado y numero de beneficiarios 2026` en la fila 1,
   encabezado real `Mes,Monto pagado,...` en la fila 2). `preview_csv`
   siempre trata la fila 0 como encabezado, así que la columna de período
   quedaba invisible. Nueva función `_locate_header_row` escanea las
   primeras filas buscando una que luzca a encabezado real y contenga una
   palabra clave de período.
2. **Hallazgo más serio:** recursos con nombre casi idéntico (`Pagos
   Desempleo Marzo/Abril/Mayo/Junio 2026`) cambian de formato interno
   entre meses sin aviso — unos meses traen el detalle por
   provincia/género (`Mes,Tipo Pago,Provincia,Genero,...`, mes como código
   numérico `"5"`), otros el resumen mensual acumulado
   (`Mes,Monto pagado,...`, mes como palabra `"junio"`). Comparar
   períodos entre dos archivos así da 0% de solapamiento — la heurística
   original lo hubiera reportado como `incremental` con confianza, una
   conclusión técnicamente calculada pero engañosa (el problema real es
   que no son el mismo tipo de reporte, no que cubran períodos
   distintos). Nueva función `_schema_mismatch` compara el conjunto de
   encabezados de ambos archivos antes de confiar en el solapamiento de
   períodos; si comparten menos de la mitad de sus columnas, la
   clasificación se fuerza a `indeterminado` con motivo
   `esquema_distinto_entre_archivos` en vez de adivinar.

**Verificado también contra MPCEIP cacao** (el otro caso motivador),
dataset `96f97d5c-394f-4be6-8046-3266d0cd5711` ("Precios referenciales FOB
para la exportación de cacao en grano"). **Nota de corrección:** durante
esta verificación se afirmó por error que `search_datasets` no encontraba
este dataset ni con "cacao" ni con "MPCEIP" — resultó ser un bug en el
script de diagnóstico usado (indexaba un `result` extra que no existe en
lo que ya devuelve `ckan_client.search_datasets`), no un problema real del
tool. Re-verificado: `search_datasets(query="cacao")` y
`search_datasets(query="MPCEIP")` encuentran este dataset correctamente
entre sus resultados. Comparando los recursos reales `MPCEIP_PRECIO
FOB_EXPORTACIONES CACAO_2023_AGOSTO.csv` vs `..._2023_SEPTIEMBRE.csv`:
`detect_series_pattern` encontró la columna de período compuesta (AÑO,
MES, SEMANA, FECHAS) y clasificó correctamente como `acumulado` (34/34
períodos de agosto = 100% también en septiembre) — coincide exactamente
con la nota de verificación e2e (el archivo de junio 2026 ya trae las 4
semanas de junio *y* los meses previos del año). Primera confirmación real
de que la clasificación en sí (no solo el rechazo seguro a adivinar)
acierta contra el portal real.

**Dos limitaciones reales de auto-detección, encontradas y corregidas en
la misma sesión de verificación:**

1. `detect_periodic_series` agrupaba solo por plantilla de dígitos, así
   que no agrupaba `..._AGOSTO.csv`/`..._SEPTIEMBRE.csv` (difieren en una
   palabra, no en un número) — hubo que pasar
   `resource_id_new`/`resource_id_old` explícitos en la primera
   verificación. Corregido: los nombres de mes en español ahora se
   normalizan al mismo placeholder que los dígitos antes de agrupar.
2. Con el agrupamiento ya corregido, `_pick_pair` (para elegir "los dos
   más recientes" del grupo) ordenaba por `last_modified` de CKAN, que
   resultó no ser confiable: el recurso de enero 2023 tenía un
   `last_modified` *posterior* al de septiembre 2023 (probable
   corrección/re-subida), así que el auto-pick elegía enero como "más
   reciente" — 8 meses al revés. Corregido: nueva función
   `period_sort_key` (en `list_dataset_resources.py`, pública para
   reutilizarse) extrae año/mes del propio nombre del recurso y ordena
   por eso primero, usando el timestamp de CKAN solo como desempate.

Con ambos fixes, `detect_series_pattern(dataset_id=...)` sin argumentos
adicionales ya funciona de punta a punta contra los dos datasets reales
que motivaron este tool: MPCEIP cacao (AGOSTO→SEPTIEMBRE 2023, `acumulado`,
34/34 períodos) e IESS desempleo (Junio→Julio 2026, `acumulado`, 13/13
períodos) — ambos auto-detectados y clasificados correctamente sin pasar
IDs a mano.

Sigue siendo una heurística de nombre de columna + solapamiento de
valores; no garantiza acierto en datasets con columnas de período con
nombres atípicos (ej. meses abreviados como "JUN"/"ABR" en vez de
"junio"/"abril", vistos en recursos MPCEIP más recientes y aún sin
cubrir), y no detecta cambios de esquema más sutiles que el umbral de 50%
de columnas en común.

---

## Verificación end-to-end de cifras (`www.datosabiertos.gob.ec`)

Cifras de referencia contra el portal, para confirmar que los tools
devuelven los números correctos, no solo que no truenan.

### SRI

`contribuyentes-activos-catastro-2025` → 2,904,355 contribuyentes en el
mes más reciente vía `sum(TOTAL)`, no `count(*)` (que da 405,794).
**Verificado 2026-08-16 contra el portal real (con VPN a LatAm, ver nota
de bloqueo geográfico):** cifras exactas — noviembre (mes más reciente)
`sum(TOTAL)` = 2,904,355, `count(*)` total = 405,794. **Hallazgo nuevo:**
el único recurso CSV del dataset (`sri_activos_2025.csv`) en realidad se
descarga como `sri_activos_2025.tar.gz` (5.4 MB comprimido) —
`preview_resource_data` ahora lo detecta correctamente (ver ítem `.tar.gz`
en ROADMAP.md), pero todavía no lo previsualiza como tabla, solo lo
ofrece vía `download_resource`.

### IESS

`base-de-datos-seguro-desempleo`, junio 2026 → 2,561 beneficiarios, USD
836,716.99, excluyendo la fila `TOTAL:` embebida en el archivo (incluirla
da exactamente el doble). **Verificado 2026-08-16:** cifras exactas.
**Hallazgo nuevo:** el dataset tiene *dos* recursos distintos con nombres
casi idénticos para el mismo mes ("Pagos Desempleo Junio 2026" y "Numero
de beneficiarios y montos pagados... a Junio 2026") — el primero es un
resumen mensual acumulado del año completo (una fila por mes desde enero),
el segundo es el detalle por provincia/género con la fila `TOTAL:` real.
Mismo tipo de ambigüedad de nombres que ya motivó el pendiente de
detección acumulado-vs-incremental — confirma que ese pendiente sigue
siendo necesario, no es un caso aislado.

### MPCEIP

Cacao → junio 2026, Grado 1 semanal: 174.77 / 168.15 / 166.28 / 188.07,
usando solo el archivo más reciente. **Verificado 2026-08-16:** cifras
exactas contra `6.-MPCEIP_PRECIO_FOB_EXPORTACIONES-CACAO_JUN_2026.xlsx`.
**Hallazgo nuevo:** ese recurso está declarado `format: CSV` en la
metadata de CKAN pero la URL real es `.xlsx`. **Corrección 2026-08-17:** a
pesar de lo que decía esta nota antes, `preview_resource_data` *no*
resolvía esto — el `format` declarado (`CSV`) se evaluaba antes que la
extensión de la URL, así que este recurso también terminaba en el parser
de CSV en vez del de XLSX. Mismo fix que el caso `.tar.gz` del SRI: ahora
la extensión de URL tiene prioridad. Confirma que confiar solo en el campo
`format` de CKAN no alcanza.

### `.xls`/`.zip` en vivo

**Verificado 2026-08-26 contra el portal real:** `.xls` funciona limpio —
`agrocalidad_centros-de-faenamiento-certificados-con-mabio_dd_2021.xls`
(resource `4d756998-8f91-4bf9-9edd-6395bac99dfe`) se previsualiza con
acentos correctamente decodificados (`ó` = `0xf3`, confirmado a nivel de
code point — lo que parecía verse mal era solo la consola de Windows, no
un bug de decodificación real). Tres hallazgos reales de `.zip` que
llevaron a fixes, no solo confirmación:

1. Un `.zip` real de 17 MB (`organizacion-territorial-cantonal.zip` y
   `mag_estimacionesprimerperiodo_2020.zip`) truncado a los 5 MB de
   descarga falla *por completo* al abrir (`zipfile.BadZipFile: File is
   not a zip file`), no de forma parcial — el directorio central de un
   `.zip` vive al final del archivo. Antes esto daba un genérico "está
   corrupto o incompleto"; ahora `preview_zip`/`preview_targz` detectan la
   verdad (`truncated=True` de la descarga) *antes* de intentar parsear y
   dan un mensaje específico apuntando a `download_resource`.
2. Un `.zip` real sin ningún archivo tabular
   (`mag_carbonoorganico_2021junio.zip`: solo `.lyr`/`.tif`/`.tif.aux.xml`,
   paquete GIS raster) hacía que `_pick_member` cayera de vuelta al primer
   archivo del `.zip` y lo forzara al parser de CSV, crasheando con un
   `csv.Error` crudo sin capturar. `_pick_member` ya no cae a "el primero
   que sea"; devuelve `None` cuando ningún miembro parece tabular, y ambos
   previews dan un mensaje claro listando los archivos reales
   encontrados.
3. `_parse_csv_bytes` no capturaba `csv.Error` en absoluto (repro real: un
   `\r` suelto sin comillas dentro de un campo) — ahora se captura y se
   traduce a un `ValueError` accionable en vez de una excepción cruda de
   Python.

### Degradación cuando el portal no responde

**Confirmado y corregido 2026-08-26:** un
`httpx.ConnectTimeout`/`ConnectError` real se puede stringificar como `""`
o `"timed out"`, sin mencionar el host — confirmado con
`str(httpx.ConnectTimeout(...))`. `helpers/ckan_client._fetch_json` ahora
distingue `HTTPStatusError` (ya trae URL+status vía `raise_for_status()`)
de `RequestError` (fallos de conexión/timeout), y en el segundo caso
levanta un `RuntimeError` que sí nombra el host y el tipo de fallo.

---

## Séptima pasada — Superbancos, electricidad, y revisión de fuentes ya integradas

**Investigado 2026-08-29,** pedido de Daniel: escaneo profundo de
Superbancos ("dep scan de todo el material que tienen") más una segunda
mirada a *todas* las fuentes ya integradas como cliente propio (excepto
INEC, ya investigado a fondo) para ver si hay más material del que se
capturó la primera vez — con Registro Civil como ejemplo explícito de algo
que se había dado por "sin gaps" sin mirar más allá de CKAN. Después
Daniel agregó CENACE y el sector eléctrico como dominio nuevo. Todo lo de
abajo se verificó en vivo (fetch real, no solo lectura de un menú).

### Superbancos — el hallazgo más grande de esta pasada

Dominio real y funcionando: `www.superbancos.gob.ec` (no hace falta
redirect, a diferencia de MAATE/SENESCYT/Finanzas). Dos sitios conviven
en el mismo dominio: el institucional (`/bancos/`) y un portal
estadístico separado (`/estadisticas/portalestudios/`, otra instancia
WordPress). Hay además un subdominio `catastrocompanias.superbancos.gob.ec`
(app JSF aparte).

**Boletines Financieros Mensuales — confirmado real, el ítem que ya
estaba en el roadmap.** `estadisticas/portalestudios/bancos/` lista un ZIP
por año desde 1997. Ojo: la URL no sigue una fórmula limpia — el path usa
la carpeta de *fecha de subida* del WordPress, no el año de los datos
(`BOL_FIN_BCOS_2007.zip` vive en `.../2018/03/`, no `.../2019/03/` como
sugeriría un patrón ingenuo) — hay que scrapear la página índice, no
adivinar la URL. Descargas confirmadas: 1997 (5.2 MB), 2007 (6.2 MB), 2008
(6.7 MB), todas `application/zip`, sin login. El boletín del mes/año
actual carga vía un widget AJAX aparte en la misma página (dinámico, no
en la lista estática) — revisar por separado si importa la actualidad.

**Servicios Financieros — hallazgo nuevo, mismo patrón.**
`estadisticas/portalestudios/servicios-financieros/` — ZIPs mensuales de
estadísticas de tarjetas de crédito/débito y de cajeros/oficinas/
corresponsales no bancarios, desde ~2011-2015 según la serie. Confirmado
en vivo: `tarjetas-mar-2021.zip` (1.47 MB). Mismo esquema de URL
(carpeta de fecha de subida) que los boletines financieros.

**Calendario Estadístico — hallazgo menor, útil como índice.** Los links
de "descarga" (`.../download/8970/`, `/9817/`) no son PDF como sugiere la
etiqueta — son XLSX reales (confirmado por `Content-Type`), 93.7 KB. Sirve
como índice legible de qué se publica y cuándo.

**Balances Generales / Patrimonio Técnico / Sistema Financiero Público y
Privado — probablemente el contenido más rico, pero no resuelto.** Estas
tres secciones (que cubren exactamente lo pedido: indicadores de
morosidad/liquidez/solvencia por institución) no son listas de archivos
estáticos — cada página apunta a una herramienta de consulta externa cuya
URL real no apareció en el HTML plano (probablemente cargada por JS o
requiere parámetros de formulario). Necesita una pasada con browser real
antes de saber si es extraíble.

**Resoluciones y Circulares — bloqueado por AJAX, no resuelto.** La
página muestra tres placeholders "Cargando…" que se llenan vía
`admin-ajax.php` (confirmado en el HTML crudo — tokens `ajax`/`iframe`
presentes, página Elementor) — la lista de documentos no está en el HTML
plano. Hace falta el nombre de la acción AJAX/nonce, o un browser, para
enumerar. Relacionado: las resoluciones de la Junta de Política y
Regulación Financiera y Monetaria viven en el sitio del BCE
(`bce.fin.ec/junta-de-politica-y-regulacion-financiera-y-monetaria/resoluciones/`).

**Visualizadores — sospecha de dashboard JS, sin confirmar.** Es un índice
de "reportes dinámicos" (inclusión/uso financiero, protección al
consumidor) — no se encontró iframe/Power BI en el HTML de esta pasada,
pero la etiqueta sugiere que el dashboard real está un click más adentro.
Tratar como sospechoso de SPA hasta verificar con browser.

**Catastro Público / Catastro de Compañías — mixto.** El catastro público
(`bancos/catastro-publico/`) lista bancos por categoría en HTML plano
(nombres solamente, sin metadata), y dice que el detalle completo
(oficinas, representantes legales, directorio, accionistas, auditores)
está en una herramienta interactiva no resuelta. El subdominio separado
`catastrocompanias.superbancos.gob.ec/catastro/` es una **app JSF con
login obligatorio** ("Usuario/Contraseña") — mismo patrón que el
Geoportal del IGM y el registro de títulos de SENESCYT ya documentados
como no automatizables.

**Entidades No Autorizadas — real pero de bajo valor.** Listas por año
(2017-2026, 44-90 nombres/año) de entidades advertidas — solo nombres, sin
fecha ni motivo por entrada, sin archivo descargable. Fácil de scrapear
como HTML si algún día vale la pena, pero poco valor como dato
estructurado.

**Sin datos abiertos ni API.** No hay sección "datos abiertos" en ningún
nav (sitio principal ni portal estadístico), y **Superbancos no tiene
organización en CKAN** (a diferencia de SRI/IESS/SENESCYT).

**Ranking de qué construir primero:** (1) Boletines Financieros Mensuales
+ (2) Servicios Financieros — mismo scraper de página-índice, mismo patrón
ya usado en SIPA; (3) Calendario Estadístico como añadido trivial; (4)
Entidades No Autorizadas / Catastro Público como HTML scrapes de bajo
esfuerzo y bajo valor; (5) Resoluciones y Circulares y (6) Balances
Generales/indicadores necesitan una pasada con browser antes de decidir
si son viables — probablemente lo más valioso del sitio, pero no
verificado; (7) Visualizadores, sospecha de Power BI/JS, despriorizar; (8)
Catastro de Compañías, bloqueado por login, no automatizable.

### Revisión de fuentes ya integradas — ¿qué más tienen?

**SRI — un gap real más allá de `/datasets`.**
`sri.gob.ec/estadisticas-generales-de-recaudacion-sri` es una página de
"Estadísticas de Recaudación" separada de `/datasets` (ya cubierta por
`helpers/sri_client.py`): reportes XLSX mensuales pre-agregados por
impuesto/provincia/cantón y por actividad económica, actualizados cada
mes (verificado con la edición de julio 2026), más una "Bitácora de
control y registro estadístico", un ZIP de indicadores históricos (2025),
boletín técnico anual en PDF, e infografías. Es un nivel de agregación
distinto (resumen geográfico/sectorial) al de los CSV de declaración cruda
por año que ya scrapea `/datasets` — no es un duplicado.
`sri.gob.ec/estudios-investigaciones-e-indicadores` es otro hub aparte,
pero todo en PDF (gasto tributario, presión fiscal, brechas tributarias,
radiografía económica) — necesitaría extracción de PDF, no CSV. Hay
también un portal OLAP en vivo (`srienlinea.sri.gob.ec/saiku-ui`) — no es
una fuente de datos para este proyecto, ver notas de la sesión
2026-08-31 fuera de este repositorio.

**BCE — el IEM es más rico de lo que decía el roadmap.** Confirmado en
vivo: cada boletín mensual del IEM (índice completo desde el No. 1727 de
enero 1996 hasta el No. 2092 de junio 2026 — 30 años de archivo) tiene, además
del ZIP/PDF completo, **~60+ archivos XLSX individuales por tabla**
(`IEM-XXX-e.xlsx`, ej. `IEM-431-e.xlsx` = PIB por enfoque del gasto,
confirmado descargando uno real de 100 KB). Cubre balanza de pagos,
posición de inversión internacional, deuda externa, PIB por los tres
enfoques, previsiones macroeconómicas — series mucho más granulares que
las ~78 que expone BCEData hoy. Candidato fuerte para scrapear tabla por
tabla en vez de solo el ZIP monolítico. Ojo: el índice del boletín de
junio 2026 apuntaba todavía a la carpeta de mayo — puede ser rezago de
publicación o plantilla desactualizada, revisar antes de construir sobre
ello. Aparte, BCE tiene una organización CKAN con solo 4 datasets
(espejo rezagado de un subconjunto del IEM) — ya alcanzable con los tools
genéricos existentes, sin valor agregado.

**Supercías — casi todo lo demás es un callejón sin salida.** El Anuario
Estadístico de Mercado de Valores dejó de publicarse en 2015 (no es una
fuente viva). Valores y Seguros (que esta superintendencia también
regula desde 2015) son dominios reales pero casi todo vive detrás de apps
ZK/JSF con login obligatorio (`appscvsmovil`, `seguros.supercias.gob.ec`).
Único archivo estático encontrado: un PDF de reaseguradores extranjeros
registrados, actualizado (junio 2026), sin poder enumerar archivos
hermanos (el listado de carpeta da 403). Sanciones/resoluciones existen
como sistema real pero vía apps ZK con ViewState — mismo tipo de fricción
que BIINEC, que este proyecto sí llegó a scrapear, pero no es un quick
win.

**SERCOP — nada nuevo aprovechable, con una pregunta abierta.** RUP es
solo FAQ. "Contratación Pública en Cifras" es un PDF estático + un
dashboard Power BI embebido. El catálogo electrónico es navegable pero
sin precios ni API. La consulta de órdenes de compra del catálogo está
bloqueada por **CAPTCHA** — descartado. La única pista real: un formulario
legado (`EmpReporteIncumplidos.cpe`, sistema SOCE viejo) para consultar
proveedores incumplidos/adjudicatarios fallidos — dato que no existe en
los registros OCDS ya integrados — pero no se probó si acepta POST sin
sesión/captcha; queda como pregunta abierta, no confirmado ni descartado.

**SGR — hay un archivo histórico real fuera del snapshot ArcGIS ya
integrado.** El sitio principal (`gestionderiesgos.gob.ec`, WordPress,
separado del backend ArcGIS que ya usa `helpers/sgr_client.py`) tiene un
archivo de "Informes de Situación" (SITREP) 2016-2026 — terremotos,
incendios forestales, temporada de lluvias, actividad volcánica — y una
"Biblioteca" con mapas de amenaza/vulnerabilidad, rutas de evacuación por
tsunami, y planes de contingencia volcánica por cantón. Contenido real,
multi-año, no tocado por el snapshot COE2 actual (que solo tiene eventos
recientes/en curso). Formato exacto por confirmar en una pasada
siguiente.

**IG-EPN — la data profunda está bloqueada, pero hay un buscador de
boletines que parece abierto.** `igepn.edu.ec/descarga-de-datos` (catálogos
sísmicos completos, registros acelerográficos, mecanismos focales, mapas
de amenaza volcánica por volcán) **requiere crear cuenta/login** — mismo
patrón que el Geoportal del IGM, descartado. Pero
`igepn.edu.ec/servicios/busqueda-informes` es un formulario de búsqueda
real (confirmado interactuando con él) para el archivo de informes
sísmicos y volcánicos, filtrable por tipo/volcán/fecha, **sin login
visible** — el candidato más prometedor de esta pasada para IG-EPN,
formato de resultado (PDF vs. página) sin confirmar todavía. También hay
un catálogo histórico "Sismicidad Tectónica de 1587 a 2021" bajo "Mapas
Interactivos", no explorado a fondo.

**gob.ec — un endpoint de transparencia real y sin explotar.**
`www.gob.ec/api/v1/tramites-transparencia/{tramite_id}` devuelve una
serie mensual real (atenciones/quejas por trámite) desde 2021, en vivo,
sin auth (confirmado con el trámite de Cédula de Identidad: 63 meses de
serie, mayo 2021 → julio 2026, con 253,729 atenciones / 6 quejas en el mes
más reciente). No es un dataset masivo — hay que
pedirlo trámite por trámite, no existe un endpoint masivo — pero es dato
de uso/satisfacción real que hoy no expone ningún tool. El resto de la
API (`tramites-canales`, `tramites-costo`, `tramites-categorias`,
`retroalimentacion`, `planificacion-estado`) o ya está embebido en lo que
`get_tramite_info` devuelve, o es de bajo valor. El "catálogo de datos
abiertos" en la home de gob.ec resulta ser solo un link directo a la
misma CKAN de `datosabiertos.gob.ec` que este proyecto ya integra por
separado — no hay catálogo propio escondido.

**ANDA — cobertura confirmada completa, sin gap.** El catálogo en vivo
tiene 437 entradas, coincide exacto con lo que ya documenta
`search_anda`. Hay facetas de UI (colección temática, rango de año) no
expuestas como parámetro de búsqueda hoy, pero es una limitación de UX
menor (no se puede filtrar por tema del lado del servidor), no un gap de
cobertura — nada es inalcanzable, solo no filtrable por tema.

**SIPA — más boletines reales, un geoportal más rico de lo pensado, y dos
dashboards confirmados rotos.** "Cifras Agroproductivas"/"Cifras
Territoriales" (los tableros dinámicos mencionados en la integración
original) están **confirmados rotos en producción** — cero peticiones de
red se disparan en 8+ segundos de observación, no es JS-renderizado-pero-
alcanzable, simplemente no cargan nada. Ídem se sospecha (no verificado
uno por uno) del resto de tableros bajo la misma sección (Indicadores
Sectoriales, Soberanía Alimentaria, Seguro Agropecuario, etc.). En
cambio, los "Boletines nacionales" (Panorama Agroestadístico, Precios
Mayoristas/Internacionales/Productor, Comercio Exterior,
Agroquímicos/Fertilizantes, Crédito Público/Privado) sí son PDFs
mensuales reales y directos (`sipa.agricultura.gob.ec/boletines/.../pdf`,
confirmado 2016-2026 para Panorama Agroestadístico), y los "Boletines
Situacionales" (por provincia/cultivo/sector) existen con el mismo
patrón de sitio. El "Panorama Agroeconómico" anual está atrapado en un
flipbook JS, sin link directo a PDF encontrado. El hallazgo más grande:
`geoportal.agricultura.gob.ec` (solo `http://`, `https://` no carga —
brecha real de protocolo) corre un **backend GeoServer WMS completo** con
workspaces reales (`registros`, `demarcacion`, `infraestructura`,
`tematicas`, `cobertura`, `fisiografia`, `sigtierras` — incluyendo
**catastro rural** —, `agroestadistica` con riesgos agroclimáticos) mucho
más allá de las ortofotos ya anotadas — pero falta confirmar si expone
WFS `GetFeature` (necesario para exportar datos vectoriales reales, no
solo teselas de mapa). RENAGRO-EC es solo una página informativa, sin
dato ni descarga.

**Contraloría — un ítem casi gratis, uno bloqueado por verificación de
identidad, uno inalcanzable por ahora.** "Plan anual de control" usa el
**mismo patrón `WFDescarga.aspx?id={id}&tipo=doc`** ya implementado en
`helpers/contraloria_client.py` (ahí con `tipo=pesdoc`) — IDs confirmados
para 2025 (`id=2812`) y 2024 (`id=2775`) — esfuerzo casi nulo, mismo
cliente ya sirve. "Consulta de declaraciones patrimoniales" es un lookup
real por funcionario, pero está detrás de verificación de identidad
(cédula + email + código enviado al correo) antes de mostrar resultados —
mismo tipo de brecha estructural que `radiografiapolitica.org` (que sí
tiene bulk export vía JSON, esta versión de Contraloría no). "Resoluciones
confirmadas" vive en un subdominio distinto
(`servicios.contraloria.gob.ec`) que falló las 3 veces que se intentó
alcanzar (mientras `www.contraloria.gob.ec` respondía sin problema) — falla
de conectividad/SSL real en ese subdominio específico, vale la pena
reintentar más adelante en vez de descartarlo. "Órdenes de trabajo" es
alcanzable pero es un formulario HTML con un dropdown de cientos de
unidades de control — más fricción que el CSV de un solo click ya
integrado, mecanismo de envío (GET simple vs. ASP.NET postback) sin
confirmar.

**Registro Civil — el "sin gaps" del roadmap era incorrecto.** La primera
conclusión ("cobertura sólida vía CKAN, sin gaps") se basaba solo en
revisar la organización CKAN (6 datasets: cedulación, pasaportes
electrónicos, copias de actas, certificados de agencia, catálogo de
agencias, certificados de firma electrónica) sin mirar el sitio propio de
la institución. `registrocivil.gob.ec/registro-civil-del-ecuador-cifras-
de-defunciones/` publica un dataset real a nivel de registro individual:
**"Defunciones Generales" 2020-05-2025, archivo `.xlsb` de 9.3 MB**
(confirmado por HEAD: `Content-Type:
application/vnd.ms-excel.sheet.binary.macroEnabled.12`,
`Last-Modified: 2025-05-12`), acompañado de un diccionario de variables y
una ficha de metadatos — tratado como una publicación de datos formal, no
un boletín de prensa. No está en ninguno de los 6 datasets CKAN
(confirmado consultando la API de CKAN en vivo). Distinto de lo que INEC
ya publica (matrimonios/divorcios anuales *agregados*, 2022-2024) — esto
es defunciones, a nivel de registro individual, publicado por el propio
Registro Civil. **Corrección pendiente en ROADMAP.md.** Nota técnica: el
formato `.xlsb` (Excel Binary Workbook) no está soportado hoy por
`helpers/csv_reader.py` (que maneja XLSX/XLS/ODS pero no XLSB) — haría
falta agregar soporte para ese formato antes de poder previsualizarlo
como tabla, o como mínimo exponerlo como descarga directa igual que SIPA
hace con archivos grandes.

### Sector eléctrico (CENACE, ARCONEL/ARCERNNR, Ministerio de
Ambiente y Energía) — dominio completamente nuevo para el proyecto

**Pedido explícito de Daniel** tras el escaneo de fuentes ya integradas.
Sin ninguna mención previa en este documento.

**CENACE** (Operador Nacional de Electricidad) — dominio real
`cenace.gob.ec` (no `.org.ec`). **Ya tiene organización en CKAN** (`cenace`,
**45 datasets**: producción del parque generador, potencia efectiva,
exportaciones de energía, potencia despachada, actualizado hasta agosto
2026) — alcanzable hoy con los tools genéricos, sin necesidad de cliente
nuevo para eso. Aparte, un dashboard en tiempo real
(`cenace.gob.ec/info-operativa/InformacionOperativa.htm`) con 5 pestañas
(producción/demanda en tiempo real, diaria, acumulada mensual/anual) —
confirmado que **los datos vienen embebidos como JSON de Plotly
(`Plotly.newPlot(...)`) directo en el HTML**, sin llamada a API separada,
extraíble con regex, sin login — pero "Acumulada Anual" solo muestra el
año en curso, el histórico profundo vive en los datasets CKAN. El
Boletín/Estadística Mensual de Transacciones Comerciales (costos
marginales, enero 2019 - junio 2026) está atrapado en un flipbook
FlipHTML5 de terceros — mismo tipo de fricción que otros embeds JS ya
documentados, sin archivo estático encontrado. *(Corregido en la
Trigésimo quinta pasada: el texto de cada página se lee con un GET plano
a `files/search/search_config.js`.)*

**ARCONEL/ARCERNNR** — el sitio en vivo sigue en `arconel.gob.ec` y
sigue branding "Agencia de Regulación y Control de Electricidad";
`arcernnr.gob.ec` no resuelve — la fusión/renombre a ARCERNNR (Energía y
Recursos Naturales No Renovables) existe a nivel legal/institucional pero
el dominio operativo no cambió. **Ya tiene organización CKAN** (slug largo
`agencia-de-regulacion-y-control-de-energia-y-recursos-naturales-no-
renovables`, 1 dataset: Balance Nacional de Energía Eléctrica en ODS/XLS/
CSV, actualizado agosto 2025) — alcanzable ya. Más allá de eso, archivos
estáticos reales confirmados en el patrón WordPress
`wp-content/uploads/downloads/YYYY/MM/` ya visto en otros ministerios:
BNEE mensual en XLS, "Cobertura 2015-2024" en un solo XLSX, anuarios
estadísticos del sector eléctrico 2011-2025 en PDF (detrás de un
acordeón por año). El hallazgo más profundo:
**`reportes.arconel.gob.ec`**, un sistema de reportes parametrizados (por
parroquia: medidores/facturación/subsidio Tarifa Dignidad; por
infraestructura: centrales/transformadores/líneas; transacciones: balance
de energía/pérdidas; indicadores: reclamos/calidad de servicio) con
**selector de año 1998-2026** — la fuente más profunda y granular
encontrada en todo el sector, pero es una app ASP.NET WebForms +
SSRS ReportViewer (`__VIEWSTATE`/`__EVENTVALIDATION`), necesita un flujo
de scraping por POST de formulario, no un GET simple — sin login, pero
con fricción técnica real. "Pérdidas de energía eléctrica por
distribuidora" está en un dashboard Power BI embebido — mismo patrón de
fricción visto en Contratación Pública/ASOBANCA. `sisdatbi.arconel.gob.ec`
existe (nombre sugiere otro dashboard BI) — no explorado a fondo, marcar
para una pasada futura. `arconel.gob.ec/tarifas-del-sector-electrico/`
dio 403 a un fetch simple pero cargó bien en browser real — probable
filtro de User-Agent, no un bloqueo real; un scraper necesitaría headers
realistas.

**Balance Energético Nacional (BEN)** — el antiguo Ministerio de
Electricidad y Energía Renovable ya no existe como sitio propio
(`historico.energia.gob.ec` es un remanente archivado, claramente
etiquetado como histórico); la competencia se fusionó al actual
Ministerio de Ambiente y Energía
(`ambienteyenergia.gob.ec`/`recursosyenergia.gob.ec`, ambos activos y
sirviendo el mismo ministerio fusionado — confirma y extiende el hallazgo
ya anotado sobre MAATE en la investigación de dominios perdidos). El BEN
(balance energético nacional, todas las fuentes de energía, no solo
electricidad) se publica como PDFs directos por capítulo
(`ambienteyenergia.gob.ec/wp-content/uploads/.../BEN_24-CAPITULO_N.pdf`),
con archivo histórico desde 2012 — mismo patrón WordPress ya visto en
otros ministerios, pero en PDF (necesitaría extracción de texto/tablas,
no CSV/XLSX directo).

**Ranking de qué construir primero en electricidad:** (1) archivos
estáticos sin fricción — BNEE mensual XLS de ARCONEL, Cobertura XLSX,
anuarios PDF, más los datasets CKAN de CENACE/ARCONEL que ya son
alcanzables hoy sin código nuevo; (2) dashboard en tiempo real de CENACE
(JSON de Plotly embebido, extraíble pero solo año en curso) y
`reportes.arconel.gob.ec` (1998-2026 de profundidad, pero formulario
ASP.NET postback, más esfuerzo); (3) boletín de transacciones de CENACE
(flipbook) y pérdidas de energía (Power BI) — baja prioridad, mismo tipo
de fricción JS ya visto repetidamente en este proyecto. Ningún bloqueo
por login/captcha se encontró en todo el sector — toda la fricción es de
renderizado JS o formularios ASP.NET, no de autenticación.

---

## Octava pasada — Trabajo/SUT, electricidad a fondo, CNT/ARCOTEL, archivo de cortes 2024, endpoints muertos

**Investigado 2026-08-29 (misma fecha, tercera pasada del día),** pedido
de Daniel: Ministerio del Trabajo/SUT, profundizar más el sector
eléctrico ("cenace arconel y similares"), CNT/telefonía, un archivo real
de los cortes de luz programados de la crisis de fines de 2024 (nivel
barrio/semana), y un barrido de endpoints "muertos" o renombrados sin
avisar entre ministerios/Presidencia/Vicepresidencia/Asamblea/Judicatura/
TCE. Todo verificado en vivo.

### Ministerio del Trabajo / SUT — sin gap, ya cubierto vía CKAN

El SUT (`sut.trabajo.gob.ec`, app JSF con dashboards públicos de
indicadores) es la **fuente declarada** de los 5 datasets que ya existen
bajo la organización CKAN `ministerio-del-trabajo` (verificado en vivo vía
`get_dataset_info`): Contratos Vigentes en el SUT (CSV, actualizado
2026-08-17), tres CSV de Red Socio Empleo (registrados/colocados/
capacitados), Estrategias para la Empleabilidad, Denuncias del Sector
Público, y Servidores Públicos Registrados (SIITH). Todo CSV/ODS
estático, ya alcanzable con `search_datasets`/`download_resource`. **No
hace falta ningún cliente nuevo.**

**Patrón nuevo de falla, distinto al de dominio renombrado:**
`www.trabajo.gob.ec` resuelve y acepta la conexión TCP, pero sus páginas
dinámicas (home, `/salario-basico/`, `/tablas-sectoriales/`) **nunca
responden** — timeout de 45s+ sin datos, confirmado repetidas veces con
WebFetch y curl crudo. En cambio, archivos estáticos bajo
`/wp-content/uploads/...` cargan rápido y confiable (1.2-1.8s). Conclusión
práctica: el sitio solo sirve para bajar un PDF específico ya conocido
(vía buscador), no para navegar/scrapear su propio menú.

**Dead ends confirmados:** registro de organizaciones sindicales (trámite
presencial/Quipux, sin registro público agregable), inspecciones
laborales/sanciones (notificación individual por caso, mismo patrón que
Fiscalía ya documentado como fuera de alcance), Consejo Nacional de
Salarios (`consejosalarios.gob.ec` no resuelve, NXDOMAIN), tablas
salariales sectoriales (PDFs sueltos con URLs impredecibles, sin tabla
2026 publicada según cobertura de prensa — el ministerio simplemente no
actualizó). Las cifras de empleo/desempleo que aparecen en PDFs del
ministerio son downstream de la ENEMDU de INEC, no una encuesta propia —
confirma que es un duplicado, no un gap.

**Pasada adicional 2026-08-30 (pedido explícito de Daniel: profundizar
más allá de CKAN sobre `sut.trabajo.gob.ec` mismo, no solo confirmar que
es "la fuente declarada").** Se navegó en vivo el propio portal SUT (app
JSF, `/mrl/contenido/...`) en vez de solo leer los metadatos de CKAN.
Las 8 páginas de "Indicadores" del menú
(`indiContratos`, `indiDenunciasPublico`, `indiEstrategiasEmpleabilidad`,
`indiCapacitacionCertificacion`, `indiEncuentraEmpleo`,
`indiEncuestaDemandaLaboral`, `indiPlanNacionalDesarrollo`,
`indiSentencia`) son, sin excepción, un iframe embebido de Power BI
público (`app.powerbi.com/view?r=...`) — visualización interactiva, no
tabla exportable ni CSV/API detrás del embed. Los tres nombres que
corresponden 1:1 a datasets CKAN existentes (Contratos, Denuncias del
Sector Público, Estrategias de Empleabilidad) confirman que el dashboard
visualiza el mismo dato que ya se exporta a CKAN, no uno adicional.
`indiEncuestaDemandaLaboral` e `indiPlanNacionalDesarrollo` son los únicos
nombres sin equivalente CKAN evidente, pero también son solo Power BI —
sin exportación posible sin las credenciales/API del propio Power BI
(mismo patrón ya descartado para Centrosur). Las páginas `mediacion.xhtml`
e `instituciones.xhtml` (sin nombre CKAN equivalente) no tienen iframe
pero tampoco contenido tabular estático — cascarón JS vacío en la
respuesta cruda. `desarrollohumano.gob.ec` (el dominio nuevo de
MIES-fusionado ya anotado en la Séptima pasada) sigue sin responder
—mismo timeout de hosting compartido confirmado de nuevo, no es un
problema transitorio—, así que su portal "InfoDH" sigue sin poder
auditarse.

**CORRECCIÓN el mismo 2026-08-30: la conclusión de arriba ("sin gap,
mismo dato que CKAN") era incorrecta — Daniel preguntó explícitamente
"do we have monthly level SUT contratos by industry" y la respuesta
correcta es no, no con lo ya integrado.** El error: solo se miró la URL
del iframe (`app.powerbi.com/view?r=...`) sin abrir el dashboard real. Al
abrirlo en un browser (`indiContratos` → "Contratos MDT v1"), la página 2
de 3 ("Evolución mensual y acumulada de contratos") tiene una serie
**mensual real desde enero 2015 hasta el mes vigente**, confirmada
extrayendo la tabla subyacente vía el menú contextual "Show as a table"
del propio Power BI (clic derecho sobre la visualización → grilla real
`Año, Mes | Cantidad de Contratos`, ej. 2015-ene: 92,306; 2015-feb:
55,571; ...). La página 1 tiene filtros compuestos: rango de fechas
(Desde/Hasta), grupo etario, Rama de actividad (CIIU), provincia y
cantón, género, estado del contrato (Vigente/Finalizado) y discapacidad
— es decir, la fuente real sí tiene profundidad mensual y por industria,
simplemente no está expuesta así en CKAN.

El recurso CKAN `mdt_contratosvigentessistemaunicotrabajo_2026Agosto`
(mismo resource_id desde 2021, sobreescrito cada mes) es solo una
**foto del stock de contratos "Vigentes" al momento de la consulta** —
sin columna de fecha ni historia — desagregada por género/provincia/tipo
de contrato/rama de actividad, pero de un solo corte temporal. El
dashboard Power BI, en cambio, cubre **Vigente + Finalizado** desde 2015,
es decir contratos históricos que el CSV de "vigentes" nunca mostró.

**No resuelto:** extraer esto como serie estructurada (mes × industria)
requeriría automatizar el propio embed de Power BI — aplicar el filtro
"Rama de actividad" por cada categoría y leer la tabla subyacente vía
"Show as a table" para cada una (o encontrar el endpoint `querydata`
interno que arma esas tablas; no capturado en esta pasada, la
inspección de red del browser solo registró la carga inicial del
reporte, no las llamadas posteriores a interacciones). Mismo nivel de
dificultad que el widget OneDrive de Superbancos — no es scraping HTML
estático, es automatizar un cliente de BI. Pendiente como ítem propio en
ROADMAP.md, no como "sin gap".

### Sector eléctrico — segunda pasada, mucho más profunda

**CNEL EP tiene 40 datasets en CKAN** (org `cnel-ep`, verificado vía la
API del propio MCP desplegado del proyecto) — no los 5 que mostraba una
vista filtrada. Cubre facturación/venta de energía (MWh+USD),
infraestructura eléctrica, reclamos, expansión de alumbrado público,
información financiera/contable, actas de directorio, trámites
ciudadanos. Es, con diferencia, la mejor fuente del lado distribución —
ya alcanzable hoy sin código nuevo.

**`reportes.arconel.gob.ec` — descifrado.** La pasada anterior lo dejó
como "necesita browser". Esta vez se llegó al mecanismo completo: es
ASP.NET WebForms con un control **Microsoft ReportViewer 11.0.3452.0**.
Cada dropdown (Tipo de Reporte / Año / Grupo Empresa) dispara su propio
`__doPostBack` → POST AJAX a un `UpdatePanel` con `__VIEWSTATE` fresco;
hay que enviarlos **secuencialmente** (uno invalida el estado del
siguiente, no se pueden mandar en paralelo). Después de fijar los tres,
"Generar Reporte" renderiza el reporte SSRS como una **tabla HTML real en
el DOM** — no hace falta tocar el export. Verificado de punta a punta en
vivo: Tipo=`Balance Energía`, Año=2023, Grupo=`Todos` → tabla mensual real
(Id Empresa, Empresa, Año, Mes, Energía Recibida MEM MWh, Recibida de
Terceros...) para cada distribuidora, paginada. El dropdown de exportar
(Excel/PDF/Word) existe pero sus links son `javascript:void(0)` — dispara
otro postback completo, no hay atajo de URL estática tipo
`&rs:Format=EXCEL`. Un scraper necesita: `requests.Session()`, GET para
sembrar `__VIEWSTATE`/`__EVENTVALIDATION`, tres POST secuenciales
imitando cada `onchange`, POST del botón generar, parsear la tabla HTML.
La matriz es grande (~30 tipos de reporte × 29 años × 3 filtros de grupo,
algunos también piden mes) pero cada celda es dato limpio, cero login/
captcha. **Sigue siendo la fuente más rica de todo el proyecto, y ahora
está resuelta técnicamente, solo falta construirla.**
`sisdatbi.arconel.gob.ec` resultó ser un sistema BI interno **con login**
(`sisdat.soporte@controlelectrico.gob.ec`) — sistema distinto, no una
puerta alterna a los reportes públicos, descartar.

**CENACE — Biblioteca revela documentos de planificación no
documentados antes:** Plan Maestro de Electricidad 2023-2032 (link roto
por mismatch de certificado TLS — el host `recursosyenergia.gob.ec` no
está en el SAN del certificado que sí cubre `ambienteyenergia.gob.ec` y
~25 ministerios más; reintentar bajo `www.ambienteyenergia.gob.ec`
directamente), Planes Operativos Anuales 2016-2026, Plan Estratégico
Institucional 2015-2029, factores de emisión CO₂ 2011-2024, informes
semestrales de indisponibilidad de transmisión 2018-2026. También un
índice pequeño y útil: `cenace.gob.ec/wp-content/plugins/ez-addons/
data/boletines.xlsx` (14 KB) mapea cada boletín mensual (ene-2019 a hoy)
a su link individual de `fliphtml5.com` — sirve para enumerar los ~90
boletines programáticamente, pero no resuelve la fricción del flipbook
por boletín *(corregido en la Trigésimo quinta pasada: sí la resuelve,
vía `files/search/search_config.js`)*. Confirmado de nuevo (esta vez inspeccionando la red del
browser durante la carga): el dashboard en tiempo real no dispara **ni
una sola petición XHR/JSON** — los datos están en el HTML servido por el
servidor, ni siquiera es "Plotly JSON embebido", es más directo que eso.

**Otras organizaciones CKAN nuevas encontradas en el sector:** ARCERNNR
(BNEE) es en realidad **1 dataset pero 54 recursos** — más rico de lo que
sugería "1 dataset". **IIGE** (Instituto de Investigación Geológico y
Energético), org `instituto-de-investigacion-geologico-y-energetico-iige`,
**19 datasets** — investigación geológica/energética y portafolios de
patentes, tangencial pero real, no catalogada antes. **Ministerio de
Energía y Minas** (org separada, `ministerio-de-energia`, 14 datasets) es
data **legacy de petróleo/minería** (precios de crudo, perforación de
pozos) — no confundir con el ministerio fusionado de Ambiente y Energía
que cubre electricidad hoy.

**Distribuidoras sin presencia CKAN propia:** EEQ, Centrosur, EERSA,
EEASA — cero. EEQ tiene "EEQ en Cifras" pero es solo prosa/HTML (99.30%
cobertura, 1.25M cuentas), sin archivo descargable. Centrosur
(`centrosur.gob.ec/estadisticas-centrosur/`) sí tiene 2 PDFs reales
(`Estadistica-2023.pdf`, `Informacion_pagina_web_2025_3T.pdf`) más un
Power BI de generación distribuida (mismo patrón de fricción ya visto en
ASOBANCA/SERCOP) y un geoportal ArcGIS. EERSA dio 403 a un fetch simple
(posible filtro de User-Agent, sin confirmar con browser real). EEASA sin
explorar más allá del redirect. **Tarifa de la Dignidad**: no hay dataset
estructurado en el ministerio fusionado — la fuente estructurada real es
el reporte "Subsidio Tarifa Dignidad" (por parroquia/año/mes) dentro de
`reportes.arconel.gob.ec`, no un archivo separado del MAE.

**Ranking actualizado:** (1) `reportes.arconel.gob.ec` — descifrado,
máxima profundidad histórica (1998-2026), necesita un scraper con replay
de ViewState; (2) los datasets CKAN ya vivos — CNEL EP (40), CENACE (45),
ARCONEL BNEE (54 recursos); (3) PDFs estáticos de Centrosur/CNEL y los
documentos de planificación de la Biblioteca de CENACE (Plan Maestro,
indisponibilidad, factores CO₂); (4) geoportales/Power BI de EEQ/
Centrosur, misma fricción JS de siempre, baja prioridad; (5)
`sisdatbi.arconel.gob.ec`, login-gated, descartar. Ningún bloqueo por
login/captcha en todo el sector excepto ese último — toda la fricción
sigue siendo renderizado JS o formularios ASP.NET postback, no
autenticación.

### CNT / ARCOTEL (telecomunicaciones) — dominio nuevo

**ARCOTEL** ya tiene organización CKAN (`arcotel`, 9 datasets CSV/ODS:
líneas activas por tecnología, densidad/participación de mercado,
portabilidad numérica, internet fijo/móvil, TV paga, cable submarino,
satélite) — pero **congelada desde nov-2021/nov-2022**, sin recursos
nuevos desde entonces (gap de frescura, no de existencia). El hallazgo
real está en el sitio institucional (`www.arcotel.gob.ec`, fuera de
CKAN): **Reportes Estadísticos Mensuales** (`/reportes-estadisticos-
mensuales/`), PDF, serie mensual completa 2023-2026 con ~4 meses de
rezago (el más actual y accionable), y **Boletines Estadísticos**
(anuales, hasta 2015). Ambos solo PDF, sin CSV/XLSX ni API, sin login/
captcha. **CNT EP** (dominio comercial real es `cnt.com.ec`, no
`cnt.gob.ec`) tiene su propia organización CKAN (`cntep`, solo 2 datasets
pero frescos, feb-2026: ubicaciones de centros de atención, cobertura
móvil por provincia) — como operador comercial (aunque estatal) publica
mucho menos que el regulador, como se esperaba. Portal LOTAIP de CNT no
se pudo verificar (parece SPA/JS, WebFetch devolvió vacío). Sin API
abierta en ninguno de los dos.

### Archivo histórico de cortes de luz programados (crisis sep-dic 2024)

**Pedido explícito de Daniel:** un registro estructurado real (barrio ×
semana × horas sin luz) de la crisis eléctrica de fines de 2024. Este es
un tipo de dato distinto a todo lo demás en este documento — no es una
fuente que se publique continuamente, es un incidente histórico que hay
que rescatar antes de que desaparezca.

**EEQ (Quito) — el hallazgo grande: el archivo sigue vivo, no hace falta
Wayback Machine.** El CMS documental de EEQ
(`eeq.com.ec/documents/d/empresa-electrica-quito/{slug}`) **todavía sirve
los PDFs de la crisis en vivo**, confirmado descargando uno real:
`.../04-al-06-oct` — PDF de 5 páginas, "Programación cortes del servicio
de energía eléctrica," viernes 4 a domingo 6 de octubre de 2024,
estructura exacta subestación → lista exhaustiva de calles/sectores →
bloque horario (ej. `04:00-08:00 / 18:00-19:00`). Exactamente la
granularidad barrio/hora pedida. Otros slugs confirmados existentes:
`23-al-29-09-24`, `26-04-2024`, `29_04_2024`, `mf-09-10-nov` (abril a
noviembre 2024). **Problema:** el naming de los slugs es manual e
inconsistente, no hay patrón de fecha predecible — hay que enumerarlos
vía búsqueda (Google `site:eeq.com.ec/documents`, o una API de búsqueda
del propio CMS si existe) en vez de adivinar URLs. Un espejo de tercero
(`ecuador221.com.ec`, un medio local) también aloja copias de al menos un
PDF (29 nov - 1 dic 2024) — útil como respaldo si algún slug de EEQ no es
descubrible. Los PDFs están además co-marcados "Ministerio de Energía y
Minas" — vale la pena revisar si el ministerio también los espeja en su
propio sitio.

**CNEL (Guayaquil/costa, el objetivo más grande y más difícil) —
probablemente perdido del sitio en vivo.** El archivo por tag
(`/tag/corte-de-energia/`) hoy solo muestra artículos de 2026, nada de
2024 — la página fue sobrescrita. CNEL usa el mismo patrón WordPress
`wp-content/uploads/{año}/{mes}/` que EEQ para otros documentos actuales,
así que los PDFs de sep-dic 2024 podrían seguir en rutas adivinables
`wp-content/uploads/2024/09-12/...` — no confirmado, vale una pasada
dirigida. CNEL también publicó links cortos (t.co) desde su cuenta
oficial de X con PDFs separados por "Unidad de Negocio" (provincia) —
no se pudieron resolver (X devolvió 402, paywall).

**CENACE/ARCONEL — como se esperaba, solo la capa regulatoria/de
coordinación, no horarios por barrio.** ARCONEL emitió la Resolución
006/2024 (8-sep-2024, marco técnico-comercial para generadores de
emergencia bajo racionamiento); CENACE determinó y comunicó los períodos
de déficit/racionamiento a nivel de sistema (vigente desde 16-oct-2023)
pero delegó a cada distribuidora decidir quién pierde luz cuándo. Nada
que rescatar aquí más allá de lo ya documentado.

**Wayback Machine — no disponible en esta sesión** (web.archive.org
devolvió "Temporarily Offline" tanto a fetch directo como a browser) —
una caída real del servicio, no un bloqueo. Baja prioridad reintentar
dado que el archivo de EEQ ya cubre el período sin necesidad de archive;
más relevante para CNEL una vez que el servicio vuelva.

**Prensa (Primicias, La República "Datos LR")** cubrió el período casi a
diario, pero republicando los mismos PDFs de CNEL/EEQ en prosa, sin
construir su propio tracker estructurado — confirma el formato de tabla
PDF pero no aporta dato independiente.

**Conclusión:** esto es más rescatable de lo esperado. EEQ es el caso
fuerte (archivo en vivo, sin arqueología necesaria); CNEL es el caso
difícil (probablemente hay que combinar reintento de Wayback + adivinar
rutas de upload + rescatar los links de X). Vale la pena tratarlo como un
ítem de roadmap distinto al del sector eléctrico general — es un registro
de un incidente histórico, no una fuente de datos continua.

### Barrido de endpoints muertos o renombrados sin avisar

**Pedido explícito de Daniel,** extendiendo el patrón ya documentado
varias veces (SENESCYT→MINEDEC, Finanzas→MDEP, MAATE hijackeado por
SNAI, MIDUVI muerto a nivel TLS, `industrias.gob.ec` sin DNS) a
instituciones no auditadas individualmente todavía: ministerios
restantes, Presidencia, Vicepresidencia, Asamblea Nacional (sitio propio),
Consejo de la Judicatura, TCE.

**Dos renombres nuevos confirmados, ambos vía falla TLS (no redirect):**

- **Transporte y Obras Públicas → MIT.** `obraspublicas.gob.ec` muere por
  mismatch de certificado (host no está en el SAN del servidor). Sucesor
  real: `mit.gob.ec`, "Ministerio de Infraestructura y Tecnología",
  confirmado vivo, referencia explícitamente su branding anterior de
  "Transporte y Obras Públicas".
- **MIES → fusionado en "Ministerio de Trabajo y Desarrollo Humano".**
  `inclusion.gob.ec` muere por certificado expirado; `mies.gob.ec` ni
  siquiera resuelve. Sucesor real: `www.desarrollohumano.gob.ec`,
  confirmado vivo, referencia a MIES directamente, y tiene un **"InfoDH"
  — Portal de Información Estadística** sin explorar todavía (pendiente
  de pasada de contenido).

**Un redirect nuevo, correcto (no es el bug de vhost por defecto):**
Planificación (`planificacion.gob.ec`) → 301 a
`planificacion.presidencia.gob.ec` ("Ex Secretaría Nacional de
Planificación"), portal LOTAIP real con matrices mensuales por año
(presupuestos, personal, contratos, auditorías).

**Confirmación directa del bug de hosting compartido, por primera vez
sin inferencia:** el error de certificado de `obraspublicas.gob.ec` filtró
la lista completa de SAN del certificado compartido. Dominios que
comparten ese certificado (todos bajo `www.<nombre>.gob.ec`):
agricultura, ambienteyenergia, atencionintegral (SNAI), codigopostal,
comunicacion, consejodiscapacidades, controlsanitario, defensa,
desarrollohumano, economiasolidaria, finanzas, geoenergia,
gestionderiesgos, gobiernoabierto, igualdad, igualdadgenero,
ministeriodegobierno, ministeriodelinterior, **mit**, presidencia,
produccion, salud, secretariadelamazonia, softwarepublico,
telecomunicaciones, vicepresidencia. Nota: `obraspublicas` y `mies`/
`inclusion` **no** están en esa lista aunque sus instituciones siguen
operando bajo otro nombre (`mit`, `desarrollohumano`) — es decir, los
dominios viejos simplemente se sacaron del certificado compartido en vez
de redirigirse, por eso fallan en el TLS handshake en lugar de servir
contenido equivocado como los casos de hijack de SNAI.

**Todo lo demás confirmado vivo con contenido real, sin dominio
muerto/hijackeado:** Salud Pública (`salud.gob.ec`), Cancillería
(`cancilleria.gob.ec`), Defensa (`defensa.gob.ec`), Telecomunicaciones
(`telecomunicaciones.gob.ec`), Presidencia (`presidencia.gob.ec`),
Vicepresidencia (`vicepresidencia.gob.ec`), Asamblea Nacional — sitio
propio (`asambleanacional.gob.ec`, distinto de observatoriolegislativo.ec),
Consejo de la Judicatura (`funcionjudicial.gob.ec`), TCE (`tce.gob.ec`,
alcanzable, a diferencia de CNE que sigue bloqueado por WAF Incapsula).

**Pistas nuevas marcadas para una pasada de contenido futura (dominio
confirmado vivo, contenido sin verificar todavía):** "Estadísticas de
proceso de regularización" en Cancillería (migración); "Observatorio
Ecuador Digital" en Telecomunicaciones; "InfoDH — Portal de Información
Estadística" en Desarrollo Humano/MIES; "VISOCIAL" (Sistema de
Visualización Social) en Vicepresidencia, que también menciona un
"Sistema Nacional de Información (SNI)"; "Sistema de Consulta de Datos
Parlamentarios" y sección "ESTADO ABIERTO"/"PARLAMENTO ABIERTO" en el
sitio propio de la Asamblea Nacional (contraparte oficial del dataset de
votaciones de FCD ya documentado); "Portal de Estadísticas Judiciales" en
Consejo de la Judicatura (podría ser el mismo `fsweb.funcionjudicial.
gob.ec/estadisticas/...` que RESEARCH.md ya encontró roto/en blanco, o
uno distinto — falta confirmar).

---

## Novena pasada — ENEMDU 2024-2026 y bug de paginación en `get_organization`

**Investigado 2026-08-30, pedido de Daniel:** un agente externo usando una
versión anterior de este servidor reportó que ANDA no tenía todavía la
ENEMDU anual 2025. Daniel dudó que el archivo hubiera llegado a CKAN;
verificado en vivo (con VPN a LatAm, ya que `datosabiertos.gob.ec` bloquea
IPs fuera de la región) que tenía razón, pero el hallazgo real es otro:
**INEC nunca dejó de publicar ENEMDU — dejó de actualizar la página
estática de tema que este proyecto scrapea, y ahora solo anuncia los
boletines nuevos vía su sección de Noticias.**

Verificado en vivo, en orden:

1. **ANDA** (`anda_client.search_catalog(query="ENEMDU")`): la edición más
   reciente es 2023 (`ECU-INEC-CGTPE-DIES-ENEMDU-2023-v1.3`). Nada de 2024
   o 2025.
2. **`ecuadorencifras.gob.ec/empleo-marzo-2018/`** (la página de tema que
   `search_inec_estadisticas`/`get_inec_estadistica_files` indexa vía el
   menú del sitio): su propio `<title>` dice "Estadísticas Laborales —
   abril 2023" y el archivo más nuevo listado es de abril 2023. Confirmado
   con un fetch independiente de la página (no solo vía nuestro scraper).
   Existe una segunda entrada del menú, "Trabajo" →
   `sistema-estadisticas-laborales-empresariales/`, que también cubre
   ENEMDU pero está más vieja todavía (julio 2022, y es un visualizador
   interactivo, no una página de archivos).
3. **CKAN** (`instituto-nacional-de-estadisticas-y-censos`, 94 datasets):
   buscar "ENEMDU"/"empleo"/"mercado laboral" solo devuelve datasets de
   2021 o antes. La organización sí tiene actividad reciente real (mayo
   2026: registros de entradas/salidas internacionales, defunciones,
   nacidos vivos), pero ninguna en la familia ENEMDU desde 2021 — INEC
   simplemente no alimenta ese dataset específico a CKAN.
4. **La sección de Noticias sí tiene el boletín vigente.**
   `ecuadorencifras.gob.ec/institucional/noticias/` (paginada, ~43 links
   por página) tiene un comunicado real: "Ecuador registra 86 mil personas
   menos en situación de desempleo en mayo de 2026 frente a mayo de 2025",
   que enlaza `documentos/web-inec/EMPLEO/2026/Mayo_2026/
   202605_MercadoLaboral.pdf` — mismo patrón de ruta
   (`EMPLEO/{año}/{Mes}_{año}/...`) que los boletines antiguos ya
   conocidos de la página de tema. El boletín de mayo 2026 es real y
   descargable; el problema es puramente de descubrimiento, no de que la
   fuente haya dejado de publicar.

**Implicación para el roadmap:** el patrón "página de tema estática +
menú del sitio" que `inec_client.py` usa para descubrir contenido puede
quedar desactualizado por tema sin que el sitio lo señale de ninguna
forma — la página de Empleo simplemente dejó de recibir enlaces nuevos
mientras el propio INEC seguía publicando el boletín mensual real, solo
que anunciado por otro canal.

**Auditadas las 74 páginas de tema completas (pedido explícito de Daniel:
"ayúdame a completar los scrapes del INEC"), no solo Empleo.** Script
puntual: para cada tema, `get_topic_files` + año más reciente mencionado
en cualquier label/URL de archivo. Resultado:

- **26 de 74 temas devuelven 0 archivos.** Leyendo el HTML crudo de varios
  (Estadísticas Macroeconómicas, Cuentas económicas, Comercio
  internacional y balanza de pagos, Finanzas públicas/fiscales, Precios,
  Estadísticas sectoriales, Estadísticas de las empresas, Ambiente y
  Agropecuario, Ciencia tecnología e innovación, Sociedad de la
  información - TIC, Eventos extremos y desastres, Anuarios Estadísticos,
  Censo Nacional Económico, Censo Nacional Agropecuario, Trabajo,
  Requerimiento de Información, entre otros): son páginas "hub" que
  **repiten exactamente el mismo menú de ~100 links del sitio entero**, sin
  ningún archivo propio — no es un fallo de nuestro regex, la página en sí
  no tiene contenido descargable. Cada una de estas categorías del menú
  superior parece ser solo un contenedor visual para sus subtemas reales
  (ej. "Precios" no tiene archivos propios, pero "Índice de Precios al
  Consumidor" — un tema separado en la misma lista — sí tiene 17 archivos
  actualizados a 2026).
- **De los 48 temas restantes que sí tienen archivos**, la mayoría está
  razonablemente al día (IPC/INPP/Precios de la Construcción: 2026;
  Ingresos y Gastos, ESPAC, Edificaciones, Entradas y Salidas
  Internacionales: 2025), pero varios llevan años sin tocarse mientras el
  sitio sigue vivo en general: Alquileres (2013), Educación y
  Asentamientos humanos y vivienda (2017), Protección social (2018),
  Trabajo Infantil/Encuesta Multipropósito/Uso del Tiempo/Violencia de
  Género/ACTI/Índice de Industria Manufacturera/Comercio
  Interno/Manufactura y Minería/Hoteles-Restaurantes-Servicios (todos
  2020), Empleo (2023, ver arriba).
- **`/institucional/noticias/` sí tiene boletines reales y recientes**
  fuera del caso de Empleo: inflación (IPC) de julio 2026, Índice Nacional
  de Precios Productor de julio 2026, resultados de la ENIGHUR 2024-2025,
  todos con PDF/XLSX adjuntos bajo el mismo patrón de ruta
  `documentos/web-inec/{TEMA}/{año}/{Mes}_{año}/...`. Confirma que el
  mecanismo de publicación real de INEC hoy es Noticias, no las páginas de
  tema — el gap de Empleo no es un caso aislado, es el mismo patrón que
  aplica (en menor o mayor grado) a buena parte del sitio.
- **Descartado un atajo:** existe también `/institucional/boletines/`,
  que suena como el índice general que necesitábamos, pero resultó ser
  exclusivamente la campaña de prensa del Censo de Población y Vivienda
  2022 (comunicados de socialización por provincia) — no sirve como fuente
  genérica de boletines mensuales.
- **Hipótesis sin confirmar sobre las 4 categorías "macro" vacías**
  (Estadísticas Macroeconómicas, Cuentas económicas, Comercio
  internacional y balanza de pagos, Finanzas públicas/fiscales): a
  diferencia de Empleo/Precios (que sí tienen contenido real, solo mal
  enlazado), estas 4 podrían estar vacías *por diseño* — Cuentas
  Nacionales y Balanza de Pagos son responsabilidad del BCE en el sistema
  estadístico ecuatoriano (ya cubierto por `search_indicadores_bce`/IEM en
  este mismo proyecto), así que es plausible que INEC nunca haya publicado
  nada propio ahí. No confirmado contra Noticias todavía — pendiente antes
  de asumir que es el mismo bug que Empleo.

**Bug real encontrado de pasada:** `helpers/ckan_client.get_organization`
usaba `organization_show?include_datasets=true`, cuyo campo `packages`
resultó estar *capado por el tamaño de página por defecto del portal* —
confirmado en vivo devolviendo solo 10 de 94 datasets reales para
`instituto-nacional-de-estadisticas-y-censos`, con `get_organization_info`
mostrando además un "Total de datasets: 94" contradictorio con
"Datasets publicados (10)" en el mismo texto. Corregido: ahora usa
`package_search?fq=organization:{id}&rows=1000&sort=metadata_modified
desc` para el listado real de paquetes, verificado devolviendo 94/94 en
vivo. Afecta a cualquier organización con más datasets que el tamaño de
página del portal, no solo a INEC.

**Corrección importante (mismo día, mismo pedido): la conclusión "INEC
solo anuncia ENEMDU vía Noticias" de arriba estaba mal — Daniel aportó
URLs reales que la refutaron.** `estadisticas-laborales-enemdu/`,
`enemdu-trimestral/` y `enemdu-anual/` son páginas reales y vigentes en
`ecuadorencifras.gob.ec` que **no estaban en la lista de 74 temas** que
usa `search_inec_estadisticas`, y tienen ENEMDU mensual hasta mayo 2026,
trimestral hasta 2026-I, y **el anual 2025 completo** (BDD SPSS/CSV,
boletín técnico, tabulados) — es decir, ENEMDU 2025 sí está publicado en
el sitio principal de INEC, sin necesidad de Noticias. El motivo de que
nuestro scraper no las encontrara: **el mega-menú del sitio no es el
mismo en cada página.** La página `estadisticas-laborales-enemdu/` tiene
su propio menú de ~109 links (incluye las 3 URLs de arriba más
`enemdu-telefonica/`, `empleo-y-condicion-de-actividad/`,
`trabajo-y-empleo/`, `matrices-de-transicion-laboral/`, ninguna
alcanzable desde la página semilla `indice-de-precios-al-consumidor/`
que usa `_fetch_topics()`). No hay `sitemap.xml`/`wp-sitemap.xml` en el
dominio (confirmado, 404 en los tres paths estándar), pero sí existe
`/wp-json/wp/v2/posts` — la **API REST pública de WordPress**, sin
autenticación: `X-WP-Total: 1707`, post más nuevo del 2026-08-25,
soporta `search`/`orderby`/paginación, y el HTML de cada post
(`content.rendered`) trae los enlaces a archivos directamente —
confirmado extrayendo 11 archivos reales del post `enemdu-anual-2024`
consultando solo `GET /wp-json/wp/v2/posts?slug=enemdu-anual-2024`, sin
tocar ninguna página HTML. `/institucional/noticias/` y
`/institucional/boletines/` son solo vistas filtradas por categoría de
esta misma colección de posts — la API es la fuente de verdad real, y
reemplaza la necesidad de un scraper de Noticias aparte. Ver el ítem
corregido en ROADMAP.md.

**`censoecuador.gob.ec`** (enlazado por Daniel el mismo día): micrositio
propio de INEC para el Censo 2022, WordPress, mismo patrón de certificado
TLS que otros `.gob.ec` (necesita `verify=False`). Su página
`/data-y-resultados/` devuelve HTTP 404 pero sirve 163 KB de contenido
real (bug de plugin/tema, no ausencia de contenido) con enlaces reales a
microdatos censales por sector/cantón/manzana en CSV/SPSS/REDATAM,
diccionarios de variables, y los censos 2010 y 2001 re-codificados a la
geografía 2022. Verificado con HEAD sobre 3 archivos de muestra (un XLSX
y dos ZIP): status 200, content-type correcto en los tres. Todos los
archivos reales viven en `ecuadorencifras.gob.ec/documentos/web-inec/
bd-censo/...` — mismo dominio principal, solo una ruta que ningún tema de
los 74 alcanza. Mucho más completo que el tema "Censo de Población y
Vivienda" ya indexado (16 archivos, 2024).

**Las 4 categorías "macro" vacías: confirmado que son BCE, no INEC
(2026-08-30).** Búsqueda dirigida vía `search_inec_publicaciones` con
"cuentas nacionales", "cuentas económicas", "PIB producto interno bruto",
"balanza de pagos", "comercio exterior", "finanzas públicas",
"estadísticas macroeconómicas" y "deuda pública": en cada caso los únicos
resultados relevantes son las páginas hub vacías mismas (fechadas
2016-09-15, categoría "Sin categoría") o contenido tangencial
(certificaciones de calidad, historia institucional, comisiones). El
único contenido económico real bajo la categoría "Estadísticas
Económicas" son las Cuentas Satélite (Salud 2007-2023, Educación
2007-2023, Trabajo No Remunerado 2016-2017, Energía) y el Registro
Estadístico de Empresas — nunca Cuentas Nacionales (PIB), Balanza de
Pagos ni deuda pública. Confirma la hipótesis: esa es responsabilidad del
BCE en el sistema estadístico ecuatoriano (ya cubierto por
`search_indicadores_bce`/IEM), no un gap de descubrimiento como ENEMDU.

**Verificación de varias encuestas específicas, pedido de Daniel
2026-08-30 (probando el tool nuevo con casos reales conocidos):**

- **ENEMDU histórico**: patrón de nomenclatura mapeado probando slugs
  directos — 2017-2020 usa `enemdu-YYYY` (`enemdu-2017/`: 52 archivos
  reales), 2021-2024 usa `enemdu-anual-YYYY` (`enemdu-anual-2021/` a
  `-2024/`: 11 archivos cada uno), 2025+ vive en la página evergreen
  `enemdu-anual/` sin sufijo de año. **No existe un anual 2020
  consolidado**: `enemdu-2020/` es en realidad una nota metodológica que
  explica el cambio de diseño muestral por COVID (desde 2020 hasta mayo
  2021) y remite a las ediciones mensuales (`enemdu-septiembre-2020/`,
  `empleo-dic-2020/`, ambas con 22 archivos reales) en vez de un
  consolidado anual.
- **Encuesta Nacional Multipropósito de Hogares**: sin ronda nueva
  confirmada — ni en `search_inec_publicaciones` (buscado "multiproposito
  2021/2023/2024", "ENM 2023/2024") ni en ANDA. El tema y la última
  ronda en ANDA siguen en diciembre 2020/2019.
- **SABE (Salud, Bienestar y Envejecimiento)**: **2 rondas, ambas de
  2009**, empaquetadas en un solo archivo (`SABE1_SABE2_2009.zip`, en la
  página de tema "Encuesta de Salud, Bienestar del Adulto Mayor"). ANDA
  la cataloga como `SABE I-2012` (año de catalogación 2012, año de
  encuesta 2009). Sin SABE III ni ronda posterior encontrada.
- **REESS (Registro Estadístico de Empleo en la Seguridad Social)**: bien
  cubierto, cadencia mensual real confirmada hasta abril 2026 (publicado
  2026-07-29), con archivos BDD en tres niveles de madurez
  (`PROVISIONALES`, `SEMIDEFINITIVAS`, y un histórico `DEFINITIVAS` que
  cubre 200901-202412, 15+ años). La página de tema estática va un mes
  detrás de la publicación más reciente encontrada vía
  `search_inec_publicaciones` — mismo patrón ya documentado arriba.
  El ZIP `DEFINITIVAS` es genuinamente grande: no terminó de descargar
  los primeros 100 MB en 60 segundos en una prueba en vivo, muy por
  encima del cap de 5 MB usado en el resto del proyecto — ver el ítem de
  ROADMAP.md sobre falta de preview para archivos grandes de INEC.
- **ENSANUT**: confirmado sin rondas nuevas desde 2018 (coincide con lo
  que Daniel ya sabía) — la página de tema solo tiene archivos
  `ENSANUT_2018`, y buscar "ensanut 2023/2024/ii" no encontró nada
  relevante más nuevo.

`search_censo_recursos` cataloga **36 archivos reales** de
`censoecuador.gob.ec` (metadata + URL directa, sin descarga a través de
este MCP, mismo patrón que `get_inec_estadistica_files`).

**Construido 2026-08-30: `search_censo_recursos` (censoecuador.gob.ec) y
descubrimiento del Clasificador Geográfico vía la infraestructura ya
existente.** El Clasificador no necesitó un cliente nuevo — solo dos
arreglos a `inec_client.py`: agregarlo a `_EXTRA_TOPICS` (no está en el
menú de ningún seed) y corregir `_FILE_LINK_RE` para tolerar el doble
slash real que usa el sitio (`.ec//documentos/...`), lo que llevó los
archivos encontrados en esa página de 19 a 115.

El censo sí necesitó cliente nuevo (`helpers/censo_client.py`) por dos
problemas reales de host, ambos resueltos en `helpers/tls.py`/
`helpers/csv_reader.py` en vez de en el cliente: el chain TLS de
`www.censoecuador.gob.ec` verifica contra el almacén del SO pero no
contra `certifi` (confirmado con un handshake `ssl.create_default_context()`
crudo que sí funciona) — nuevo nivel `should_retry_with_os_trust`/
`os_trust_context`, sin perder verificación real, a diferencia del
reintento inseguro existente; y `/data-y-resultados/` devuelve HTTP 404
con contenido real (bug de plugin) — `download_bytes` gana
`raise_for_status=False`, opt-in, default `True` sin tocar ningún otro
caller.

**Drift real encontrado y corregido en `helpers/data/{cantones,parroquias}.json`
comparando contra `CLASIFICADOR_GEOGRAFICO_2026.zip` (el oficial, recién
publicado):** La Concordia estaba con el código viejo `0808`/Esmeraldas;
el oficial la tiene como `2302`/Santo Domingo de los Tsáchilas desde hace
años (la reasignación de provincia es un hecho ya resuelto, no algo en
disputa). Faltaba por completo el cantón `1413` Sevilla Don Bosco
(Morona Santiago), creado por la Asamblea Nacional el 2024-11-05 — el
cantón más nuevo de Ecuador (área 2,246.35 km², población 18,647 según
censo 2022; fuentes: Asamblea Nacional, El Universo, Primicias). Antes
solo existía como parroquia de Morona (código `140157`), que el
clasificador oficial ya no lista — retirada correctamente al crear el
nuevo cantón. Total de cantones pasó de 224 a 225 (222 con provincia
real + 3 "zona en estudio"), coincidiendo con la cifra pública citada de
Sevilla Don Bosco como "cantón 222 de Ecuador".

**Zona 90 (zonas en disputa territorial), investigado a fondo 2026-08-30 —
no fue un simple reemplazo de códigos.** La discrepancia inicial
(`9001`/`9003`/`9004` nuestros vs `9006`/`9009` del clasificador 2026) se
investigó caso por caso en vez de asumir que "lo oficial reemplaza lo
nuestro":

- **`9006` Juval** (disputa real Cañar-Chimborazo, con código propio desde
  un decreto de 2017 según registro oficial): confirmado como zona
  legítima y activa, con su propia parroquia en el clasificador
  (`900651`). Agregado a nuestros datos — la única adición real.
- **`9009` "Morona"** en el clasificador: casi seguro un error de captura
  de la propia hoja de cálculo oficial — su columna de provincia dice
  "MORONA SANTIAGO", no "ZONA EN ESTUDIO" (inconsistente con su propio
  código 90), no tiene ninguna parroquia listada, y "Morona" ya existe
  como cantón real y consolidado (`1401`) en la misma provincia. No
  agregado.
- **`9001` Las Golondrinas**: búsqueda externa confirma que se resolvió a
  favor de Cotacachi/Imbabura por consulta popular en 2026 — pero el
  propio clasificador oficial 2026 todavía no le asigna ningún código de
  parroquia bajo Cotacachi (búsqueda de texto completo por "GOLONDRINA"
  en las hojas CANTONES y PARROQUIAS del clasificador: cero resultados).
  La resolución política es más reciente que la publicación estadística
  formal — no se puede inventar un código que INEC mismo no ha asignado
  todavía. Dejado sin cambios.
- **`9003` Manga Del Cura y `9004` El Piedrero**: búsqueda externa confirma
  que ambas siguen genuinamente en disputa/sin resolver a la fecha
  (fuentes de 2024: un decreto de 2017 que asignaba El Piedrero a Guayas
  "quedó en el papel", nunca se implementó). Su ausencia en la hoja
  CANTONES del clasificador no es evidencia de que se resolvieron —
  aparentemente nunca recibieron un código formal de cantón como sí lo
  tuvo Juval (una vía administrativa distinta, no necesariamente ligada
  al estado de la disputa). Dejadas sin cambios.

Lección: cuando una fuente "oficial" nueva no coincide con un dato
existente, la corrección correcta no siempre es "usar la fuente nueva" —
a veces la fuente nueva tiene sus propios errores de captura (Morona) o
simplemente no cubre casos que la fuente vieja sí cubre por una razón
administrativa distinta (Manga Del Cura, El Piedrero), o la realidad
política va más rápido que la codificación estadística formal
(Las Golondrinas).

---

## Décima pasada — SUT Power BI descifrado, MIES/Ministerio de Desarrollo Humano

### SUT — protocolo Power BI descifrado, gap real resuelto

**2026-08-30/31.** Continuación directa de la corrección de arriba
("do we have monthly level SUT contratos by industry" refutó el "sin
gap" anterior). En vez de quedarse en "esto necesita automatizar un
embed de BI, no es HTML estático" como límite, se llegó al protocolo
real conduciendo el dashboard en un browser real y capturando su
tráfico de red (`window.fetch`/`XMLHttpRequest` hookeados desde
`javascript_tool`):

1. **Descubrimiento del endpoint de esquema.** El HTML de
   `app.powerbi.com/view?r=<token>` referencia
   `getConceptualSchemaUrl` y variables de bootstrap; el endpoint real
   resultó ser `GET /public/reports/{resource_key}/modelsAndExploration`
   contra `wabi-south-central-us-c-primary-api.analysis.windows.net`,
   con el header `X-PowerBI-ResourceKey: {resource_key}` (el `resource_key`
   es el campo `k` del JSON que decodifica el parámetro `r=` del embed —
   público, no requiere login). Esta llamada devuelve, sin tocar ningún
   visual: `reportId`, `modelId`, el `datasetId` (`models[0].dbName`), y
   el layout completo del reporte (`exploration.sections[].visualContainers[]`),
   donde el `config` de cada visual trae su propio `prototypeQuery` — la
   query DAX exacta que ese gráfico ejecuta. Catalogar los campos de las 8
   dashboards de SUT se hizo leyendo estos `prototypeQuery`, sin abrir
   ninguno en el navegador.
2. **Descubrimiento del endpoint de consulta.** `POST
   /public/reports/querydata?synchronous=true` (mismo host, mismo header)
   acepta un `SemanticQueryDataShapeCommand` arbitrario — cualquier
   combinación de columnas/medidas del modelo, no solo lo que un visual
   ya muestra. Trampa real encontrada: una consulta SIN el header
   `X-PowerBI-ResourceKey` puede devolver 200 si por casualidad coincide
   byte-a-byte con una consulta que una sesión real ya ejecutó (una
   caché de borde/CDN keyed por cuerpo de la solicitud) — esto engañó la
   primera prueba dando una falsa sensación de "acceso abierto sin auth".
   Con el header presente, cualquier consulta nueva funciona (401 sin
   él). Confirmado con una consulta mes × industria × conteo que ningún
   visual del dashboard muestra combinada así.
3. **Formato de respuesta (DSR).** El campo `dsr` de la respuesta es la
   codificación compacta "Data Shape Result" de Power BI: la primera
   entrada de cada lista `DM0` trae `"S"` (el esquema de columnas, con
   `"DN"` apuntando a `ValueDicts` para columnas categóricas); cada
   entrada siguiente es una fila que solo declara los valores que
   cambiaron desde la fila anterior — `"C"` trae esos valores en el
   orden del esquema, `"R"` es una máscara de bits (bit i activo =
   columna i repite el valor de la fila anterior, no aporta nada a
   "C"), `"Ø"` es la máscara equivalente para valor nulo. Implementado
   en `helpers/sut_powerbi_client._decode_dsr` y **validado contra
   verdad de terreno**: se leyó manualmente "enero 2015 = 92,306
   contratos" directamente de la tabla que el propio Power BI genera
   vía su menú contextual "Show as a table", y el decoder reproduce
   exactamente ese número (y todos los meses siguientes) antes de
   confiar en él para nada más.

**Resultado:** `helpers/sut_powerbi_client.py` +
`list_sut_indicadores`/`get_sut_indicador_schema`/`query_sut_indicador`,
un cliente genérico (no 8 clientes por-dashboard) que aplica a las 8
dashboards por igual. Catálogo de campos por dashboard (descubierto en
vivo, sin adivinar):

- **contratos** (`Contratos MDT v1`) — contratos SUT: mensual desde
  2015, por rama de actividad (CIIU), cantón/provincia, género,
  discapacidad, tipo de contrato, estado (Vigente/Finalizado); además un
  hallazgo dentro del mismo modelo no visible en la navegación pública
  del embed (solo 3 páginas mostradas, el modelo tiene 6): **actas de
  finiquito legalizadas** (`public acta_finiquito`) — fecha de
  finiquito/legalización, cantón, rama de actividad, motivo de salida.
- **encuesta_demanda_laboral** — encuesta a EMPLEADORES (no a
  trabajadores): contrataciones, vacantes y brecha de habilidades
  (externa e interna), requisitos/canales de reclutamiento, capacitación
  por tamaño de empresa — por ciudad y categoría/industria. Único
  dataset de este grupo con la perspectiva de demanda laboral, no oferta.
- **sentencia_genero** (`SENTENCIA_V2`) — el más grande: PEA, tasas de
  desempleo/empleo adecuado, ingreso laboral, brecha salarial y de
  puestos directivos por género, denuncias, trabajo no remunerado,
  cuidado (MIES), presupuesto e inversión en política de género, más un
  "Manual de Ambientes Laborales" institucional (salas de lactancia,
  centros infantiles, teletrabajo) por período.
- **capacitacion_certificacion** — capacitaciones y certificaciones del
  MDT vía SETEC (Servicio Ecuatoriano de Capacitación Profesional):
  conteos CI/OCC/OEC por provincia, mensual/anual, con metas KPI 2025.
- **plan_nacional_desarrollo** — indicadores laborales del Plan Nacional
  de Desarrollo por provincia y año desde 2018: brecha de empleo
  adecuado y salarial por género, desempleo juvenil, tasa de desempleo,
  tasa de empleo adecuado.
- **estrategias_empleabilidad** — Emprende EC / Fortalece Empleo (7
  campos catalogados).
- **denuncias_publico**, **encuentra_empleo** — **resueltos 2026-08-31**
  (pedido explícito de Daniel, "do SUT now"). Confirmado por qué
  `modelsAndExploration` no devolvía campos: sus visualContainers son de
  verdad minimalistas (`{id,x,y,z,width,height,objectName}`, sin
  `config` en absoluto — no un bug del parser, el reporte no expone el
  layout así). Recuperados conduciendo cada dashboard en un browser real
  con `window.fetch`/`XMLHttpRequest` hookeados y forzando una query
  nueva (cambiando un filtro de año/provincia), igual que reveló mes ×
  industria en `contratos`. **denuncias_publico** (tabla `REGISTROS`):
  fecha de ingreso al MDT (jerarquía Año/Mes), motivo de la denuncia,
  regional asignada, estado, año de ingreso, fecha de carga, medida
  "Cantidad denuncias". **encuentra_empleo** (tabla `CONSOLIDADO`,
  Dirección de Servicio Público de Empleo): fecha de corte (jerarquía
  Año/Mes/**Día** — la única granularidad diaria vista en SUT), columna
  categórica "Encuentra Empleo" con valores REGISTRADOS/COLOCADOS/
  CAPACITADOS, provincia, año, fecha de carga, y un tipo de campo nuevo
  no visto en los otros 6 dashboards: "Número de Personas" es una
  columna agregada con `SUM()` en tiempo de consulta
  (`{"Aggregation":{...,"Function":0}}`), no una medida DAX prearmada —
  confirmado también `Function:4` = Min en la misma sesión (usado para
  "última fecha de carga"). Verificado en vivo con datos reales:
  REGISTRADOS enero-2023 = 26,033 personas. Ambos ahora en
  `_MANUAL_CAMPOS` (`helpers/sut_powerbi_client.py`), fusionados con el
  descubrimiento automático — **los 8 dashboards de SUT quedan
  completamente cubiertos.**

### BCE — familia de indicadores diarios/mensuales fuera de BCEData e IEM

**2026-08-31, pedido explícito de Daniel ("Riesgo Pais needs to be covered
specifically... investigate").** `search_indicadores_bce`/BCEData solo
tenía Riesgo País (EMBI) como agregado **mensual** (id_grupo 8, fin de
período) — para un indicador que el propio BCE, según cobertura de
prensa contemporánea (Infobae, El Universo, Bloomberg Línea, agosto
2026), publica **todos los días hábiles**. Ni el buscador interno de
`bce.fin.ec` ni el catálogo BCEData tienen una página o serie dedicada a
"riesgo país" — la búsqueda en el sitio solo encontró una licitación
para contratar Bloomberg/Moody's/PRS Group como proveedores de datos de
riesgo crediticio internacional, lo que sugiere (incorrectamente, ver
abajo) que el dato diario no se republica.

**Hallazgo real:** un agregador financiero de terceros
(tagline-soluciones.com) citaba como fuente
`https://contenido.bce.fin.ec/estadisticas-de-publicaciones-generales/`
— una página que el buscador del sitio principal (`bce.fin.ec`) nunca
superficia porque vive en el subdominio de contenido
(`contenido.bce.fin.ec`), el mismo que ya se usa para BCEData/IEM. Esa
página incrusta varios widgets Highcharts, uno por indicador
(`data-dd-title="Riesgo País"` etc.), cada uno cargando su HTML propio
desde `wp-content/uploads/ESTADISTICAS-ECONOMICAS/indicadores/{Nombre}.html`.
Cada página de widget declara una variable JS `archivo` (o
`ARCHIVO_JSON`) con el nombre de un archivo JSON plano — sin
autenticación, sin API key, confirmado descargándolo con `curl` puro.
Varios widgets comparten el mismo archivo (ej. Riesgo País y Precio del
Oro viven ambos en `datos_formulario.json`).

**Confirmado en vivo, con `Periodicidad` explícita en cada fila del
JSON** (no una suposición sobre la frecuencia real):

| Archivo | Indicador | Periodicidad | Rango | Filas |
|---|---|---|---|---|
| `datos_formulario.json` | Riesgo País (pb) | D | 2004-07-29 → hoy | 7369 |
| `datos_formulario.json` | Precio del Oro (USD/oz) | D | 1999-01-01 → hoy | 7213 |
| `datos_diarios.json` | Petróleo WTI (USD/barril) | D | 2015-01-02 → hoy | 3868 |
| `datos_diarios.json` | Índice Dow Jones | D | 2018-01-17 → hoy | 3087 |
| `datos_diarios.json` | Tasa LIBOR | D | 2013-09-26 → 2024-09-30 (discontinuada) | 3289 |
| `datos_diarios.json` | Tasa SOFR | D | 2022-01-01 → hoy | 1700 |
| `datos_bonos_soberanos.json` | Bonos Ecuador 2030/2035/2040 (% valor nominal) | D | 2020-09-02 → hoy | ~6300 |
| `datos_pagos.json` | SPI, SCI, SPL, CCC, Monto Recaudado | M | 2010-01-01 → hoy | 882 (agregado) |
| `datos_hid.json` | **Producción Petrolera Nacional (barriles)** | D | 2018-01-01 → hoy | 3154 |
| `datos_hid.json` | Precio Petróleo Crudo Ecuatoriano | M | 2000-01-01 → hoy | 318 |
| `datos_ipc.json`, `datos_tes.json`, `datos_icc.json`, `datos_cna.json` | Inflación, desempleo, confianza consumidor, PIB | M/T/A | varía | varía |

La página `estadisticas-del-sector-medios-y-sistemas-de-pagos/` resuelve
por sí sola el ítem del roadmap "medios y sistemas de pago" que llevaba
mucho tiempo marcado como "si el acceso automatizable se confirma" — sí
se confirma, mismo patrón. La página `estadisticas-del-sector-real/`
aportó el segundo hallazgo genuinamente diario más valioso
(Producción Petrolera Nacional, clave para la posición fiscal del país)
además de duplicados mensuales/anuales de series que probablemente ya
están en BCEData. La página `estadisticas-del-sector-externo-d/`
(nótese la "-d" en la URL, no la ruta "limpia" que se esperaría — un
detalle que hay que preservar al construir el cliente) repite Riesgo
País, Precio del Oro y WTI y añade balanza comercial/exportaciones/
importaciones/remesas/tipo de cambio efectivo real, probablemente
duplicados de BCEData también.

**No exhaustivo:** se probaron 4 páginas del patrón
`estadisticas-de-*`/`estadisticas-del-*` de las cuales 3 tenían
widgets; no se recorrió el mega-menú completo de "Estadísticas" del
sitio (bloqueado por un menú que solo se expande con JS, no con fetch
crudo) — es razonable esperar más páginas con el mismo patrón sin
descubrir todavía. Pendiente de construir: un cliente
(`helpers/bce_indicadores_diarios_client.py` o similar) que parsee estos
JSON directamente — sin necesidad de ningún truco de scraping, el mismo
nivel de esfuerzo que cualquier cliente basado en archivo estático de
este proyecto (SIPA, Superbancos estático).

### Ministerio del Trabajo — más allá de SUT y CKAN

**2026-08-31.** `trabajo.gob.ec` (dominio raíz, no `sut.` ni
`desarrollohumano.`) reconfirma el patrón ya documentado: páginas
dinámicas mueren en timeout (`/direccion-de-investigacion-y-estudios-laborales/`
probado explícitamente, timeout total), pero archivos estáticos bajo
`/wp-content/uploads/` cargan sin problema. Una búsqueda web (no
navegación directa, imposible por el timeout) encontró dos ediciones
reales del **"Boletín Estadístico Anual: El Mercado Laboral en el
Ecuador"** — No. 3 (2022) y una edición 2020 — ambas confirmadas vivas
con `curl -I` (PDF real, ~4 MB cada una, `Content-Type: application/pdf`).
El boletín 2022 declara explícitamente que sus cifras derivan de la
ENEMDU de INEC (referencia diciembre 2022) — es un producto derivado/
análisis, no una encuesta propia del ministerio, coherente con el
patrón ya documentado en la Octava pasada. Los nombres de archivo no
siguen un patrón adivinable (`Boletin-Anual-2022-1_compressed.pdf` vs.
`BoletinAnual2020ok.pdf`), así que no hay forma de listar ediciones de
otros años sin acceder al índice real — bloqueado por el mismo timeout
de siempre. Candidato para una pasada futura con Wayback Machine sobre
la página índice.

### SUT (`sut.trabajo.gob.ec`) — nav completo re-verificado, sin dashboards adicionales

**2026-08-31, tercera pasada sobre el mismo portal.** Navegado el resto
del árbol de navegación del portal (no solo la sección "Indicadores" ya
cubierta) con un browser real. El menú "Datos Abiertos" del propio
portal — la etiqueta más directa posible de "esto es un dataset" — solo
lista dos ítems: "Contratos registrados en el Sistema Único de Trabajo"
y "Sentencia Nro. 3-19-JP/20 y acumulados", ambos ya cubiertos por
`sut_powerbi_client` (indicadores `contratos` y `sentencia_genero`). No
hay un tercer dataset escondido bajo esa etiqueta. El resto del menú
("Mediación laboral" → nueva solicitud / seguimiento de una solicitud;
"Sustitutos"; "Capacitaciones" → catálogo de cursos de autoinscripción
para Seguridad y Salud, Encuentra Empleo y Capacitaciones Internas MDT)
son herramientas transaccionales de caso-por-caso o portales de
autoservicio, no fuentes de datos agregados — mismo patrón ya
descartado para trámites individuales en otras instituciones (Fiscalía,
inspecciones laborales). **Conclusión: no queda ningún dashboard o
sección de datos sin explorar en `sut.trabajo.gob.ec`** más allá de los
8 ya catalogados en `helpers/sut_powerbi_client.py`.

### ARCSA (Agencia Nacional de Regulación, Control y Vigilancia Sanitaria)

**Investigado 2026-08-31, pedido explícito de Daniel.** Organización CKAN
real (`agencia-nacional-de-regulacion-control-y-vigilancia-sanitaria-arcsa...`)
con solo 4 datasets, todos sobre registros sanitarios/permisos de
funcionamiento **suspendidos o cancelados** de medicamentos —
actualización semestral, ya alcanzable con
`search_organizations`/`list_dataset_resources` sin cliente nuevo.

El dato realmente valioso — el registro sanitario completo *vigente* (no
solo lo cancelado), confirmado por búsqueda web como "Base de Registros
Emitidos" en `controlsanitario.gob.ec/base-de-datos/` (productos
naturales, medicamentos homeopáticos, actualizado a junio 2026) — **no se
pudo verificar**: `www.controlsanitario.gob.ec` está caído (reset de
conexión TLS tras renegociación, confirmado con `curl` y con `httpx` en
Python — mismo patrón exacto que `inclusion.gob.ec`, no es un problema del
cliente). Un subdominio sí vive
(`permisosfuncionamiento.controlsanitario.gob.ec/consultorciudadano/`,
"ARCSA-Notificaciones") pero es un formulario de login real, sin acceso de
invitado visible — mismo patrón de bloqueo ya descartado para Superbancos
Catastro/SENESCYT. Pendiente: reintentar `controlsanitario.gob.ec` más
adelante (podría ser una caída transitoria, a diferencia de
`inclusion.gob.ec` que lleva meses muerto) antes de descartar la "Base de
Registros Emitidos" del todo.

### Superbancos — los 3 widgets OneDrive de `servicios_financieros`

**2026-08-31.** El tercer widget de la página (sin encabezado identificable
en la primera pasada) resultó tener uno real, "Estadísticas Generales" —
solo hacía falta ampliar la ventana de búsqueda hacia atrás de 3000 a
5000 caracteres. Su árbol es mucho más profundo que el de boletines: 9
categorías numeradas (A06 Servicios Financieros Reportados, A09
Adquirencia, A10 Avances en Efectivo, A12 Tarjetas, A13 POS, C71 Puntos
de Atención, Gestión de Cobranzas, Recaudación de Pagos a Terceros,
Retiros de Dinero), cada una con su propia carpeta "Otros Años" y, en
algunos casos, sub-subcarpetas por año o por tipo de canal (ej. "Puntos
de Atención" → "Otros Años" → Cajeros/Corresponsales/Oficinas). Es la
consolidación real "Estadísticas Puntos de Atención" que la página ya
mencionaba en su nota de mayo 2021.

Confirmado en vivo (no asumido): la llamada raíz del widget devuelve el
**árbol completo** con punteros a padre en una sola respuesta, no solo
los hijos inmediatos — se pudo construir el breadcrumb completo de cada
carpeta sin llamadas adicionales, solo con el campo `parent` de cada
nodo. El costo real está en listar los ARCHIVOS de cada carpeta, no en
descubrir la estructura: ~40 llamadas HTTP para los 3 widgets combinados
(ejecutadas en paralelo con `asyncio.gather`, no en serie).

**Bug real encontrado por discrepancia entre "archivos esperados" y
"archivos devueltos", no por un error explícito:** el primer intento
devolvió 111 archivos pero registró 172 advertencias de "no matcheó el
patrón esperado" — una proporción demasiado alta para ignorar. La causa:
el enlace que el parser usaba (`entry_link entry_action_download`) solo
existe con esa clase exacta para archivos que OneDrive NO puede
previsualizar (los ZIP de boletines). Para tipos previsualizables —la
mayoría de archivos en `servicios_financieros` son XLSX— esa misma
posición usa `entry_link ilightbox-group` en su lugar. La solución no fue
añadir una segunda variante de clase al regex, sino cambiar de ancla por
completo: cada entrada de archivo también tiene un botón de descarga
dedicado (`class='entry_action_download '`, sin el prefijo "entry_link"),
presente y con la misma forma para cualquier tipo de archivo, con su
propio atributo `download='...'` dando el nombre con extensión
directamente — más simple y más robusto que perseguir cada variante de
clase que OneDrive pueda usar. Total final: 312 archivos en
`servicios_financieros` (frente a 111 con el bug, y ~68 solo con las
tablas estáticas antes de conectar OneDrive). → ROADMAP.md

### MIES/Ministerio de Desarrollo Humano, portal `infoMIES`

**Investigado 2026-08-30, pedido explícito de Daniel** después de haber
perdido confianza en la pasada anterior de SUT ("I'm starting to doubt
you a little"). Verificado en vivo con fetches reales, no por inferencia
de nombres de dataset. **Conclusión: sí hay un gap real, y es grande —
distinto del caso SUT.**

**Dominios comprobados de nuevo, en vivo:**
- `mies.gob.ec` — NXDOMAIN, reconfirmado.
- `inclusion.gob.ec` — conecta en el puerto 443, negocia TLS, pero la
  conexión se resetea después de enviar el `GET` (`schannel: server
  closed abruptly` / `Connection was reset`) — peor que "certificado
  expirado" como decía la nota anterior, pero el efecto práctico es el
  mismo: inutilizable.
- `desarrollohumano.gob.ec` y `www.desarrollohumano.gob.ec` — timeout de
  60s+ reconfirmado en la raíz, mismo patrón de hosting compartido ya
  documentado para `trabajo.gob.ec`.

**El hallazgo real estaba en un subdominio que ninguna pasada anterior
probó: `info.desarrollohumano.gob.ec`** ("infoMIES — información
estadística y geográfica", sitio Joomla, HTTP 200 en <2s en cada
página probada). Se llegó a él leyendo el campo "Fuente original" de un
dataset CKAN real (`get_dataset_info` sobre
`mdt-datos-abiertos-segundo-trimestre-2026-usuarios-de-unidad-de-atencion`),
que apunta a `https://info.desarrollohumano.gob.ec/index.php/informacion`
— el mismo patrón que ya había funcionado para encontrar `sut.trabajo.gob.ec`
en la fuente declarada de un dataset. Confirma otra vez la lección de la
Séptima pasada: el campo "fuente original" de un dataset CKAN es más
confiable que adivinar subdominios.

**Organización CKAN existente (`ministerio-de-inclusion-economica-y-social`,
mostrada como "Ministerio de Desarrollo Humano", 27 datasets, activa,
última actualización 2026-07-17):** dos series **trimestrales** —
"Bonos y Pensiones" y "Usuarios de Unidad de Atención" — desde el
Cuarto Trimestre 2023 hasta el Segundo Trimestre 2026. Ya alcanzable
hoy con `search_organizations`/`get_organization_info`/
`list_dataset_resources`/`preview_resource_data`, sin cliente nuevo.

**Lo que el portal `info.desarrollohumano.gob.ec` tiene y CKAN NO
tiene — confirmado descargando cabeceras reales, no solo listando
enlaces:**

1. **Bases de datos MENSUALES, no trimestrales**, para las mismas dos
   series de arriba, bajo un sistema de descargas Joomla
   (`?download=ID:slug`), un año por página:
   - Aseguramiento No Contributivo (inclusión económica):
     `/index.php/usuarios-de-inclusion-economica/usuarios-externos-ie/{año}-bdd-anc`,
     años 2019-2026 confirmados, con enero-julio 2026 ya publicados.
   - Usuarios de Unidad de Atención del SIIMIES (inclusión social):
     `/index.php/usuarios-y-unidades-de-inclusion-social/usuarios-externos-is/{año}-externos-is`,
     años 2020-2026 confirmados, mismo patrón mensual.
   - Verificado con `curl -I` real sobre un enlace de julio 2026:
     `2026_BASES_ASEGURAMIENTO_NO_CONTRIBUTIVO_JULIO_EXTERNO.rar`,
     **109.8 MB**, `Content-Type: application/x-rar-compressed`. El
     formato `.rar` ya está descartado explícitamente en este proyecto
     (riesgo de subprocess/CVE, ver sección "Formatos y tipos de
     recursos") — pero eso solo bloquea la *lectura* del contenido, no
     el catalogar metadata + URL directa, igual que SIPA/Superbancos con
     archivos grandes.
2. **Boletines Zonales**, un archivo real y aparentemente discontinuado:
   9 zonas (`zona-1-bz` … `zona-9-bz`), cada una con años 2017-2021 (no
   más recientes, a diferencia de las BDD de arriba) y ~11-12 boletines
   mensuales por año-zona vía el mismo sistema `?download=ID:slug`
   (confirmado en `zona-1-bz/2021-bz1`: 11 meses, enero-noviembre).
   Con 9 zonas × 5 años × ~11 meses, un archivo potencial de várias
   centenas de reportes — sin confirmar el formato exacto de archivo
   (no se descargó ninguno, solo se contaron los enlaces).
3. **Dos dashboards Power BI embebidos, sin exportación directa** (mismo
   patrón ya documentado para SUT y Superbancos): uno en
   `/index.php/sinepidpam` (tenant Power BI `dbc77c07-...`, distinto del
   tenant de SUT) y otro enlazado desde `/index.php/informacion` bajo
   "reportes-dinamicos" (mismo tenant). No abiertos con browser en esta
   pasada — solo confirmada la presencia del iframe, no su contenido.
4. **Sin explorar todavía en esta pasada:** `geoportal.desarrollohumano.gob.ec`
   (geoportal propio, enlazado desde el nav — visualizador de mapas, sin
   confirmar si expone WFS/descarga de vectores como el geoportal de
   SIPA), `/index.php/biblioteca`, `/index.php/documentos-metodologicos`,
   `/index.php/estudios` (contenido no inspeccionado más allá de
   confirmar que las páginas cargan).

**Diferencia clave con el caso SUT:** en SUT, el "gap" resultó ser una
serie histórica real *pero solo visualizable* (Power BI, sin descarga
directa) — automatizarlo requiere reproducir el propio embed. Acá, la
serie mensual real *sí tiene un enlace de descarga directo* (Joomla
`?download=`, sin JS, sin AJAX) — mucho más parecido en dificultad a
SIPA/Superbancos que al caso SUT. Construir un cliente para esto es
factible con el mismo patrón ya usado en el proyecto (scraping de
páginas índice + metadata/URL, sin descargar los `.rar`).

Lección repetida una tercera vez en este proyecto (Registro Civil,
Superbancos, ahora MIES): un dominio institucional "caído" no significa
que el ministerio no tiene datos vivos — casi siempre hay un subdominio
o portal separado que sigue funcionando, y el campo "fuente original" de
un dataset CKAN real es la forma más confiable de encontrarlo, más que
adivinar patrones de URL.

### CENACE — `info-operativa`, confirmado snapshot-only, cliente construido

Continuación directa de la Octava pasada, que había dejado la URL
confirmada pero sin decidir si había una serie histórica detrás. Esta vez
se manejó el browser en vivo por las 5 pestañas (Producción/Demanda
Tiempo Real, Información Operativa Diaria, Acumulada Mensual, Acumulada
Anual) mirando `read_network_requests` en cada clic: cero llamadas
AJAX/JSON en todo el recorrido, solo la carga inicial del HTML y una
imagen de logo. Los 5 tableros están todos ya presentes en el DOM desde
la primera carga (confirmado viendo el heading "INFORMACIÓN OPERATIVA
DIARIA" en el árbol de accesibilidad antes de haber clicado esa pestaña)
— JS solo alterna visibilidad, no hace fetch.

Contenido real de cada tablero, confirmado con texto visible:
- **Producción Tiempo Real**: instante actual (ej. domingo 30-ago,
  Producción Total 97 995 MWh acumulados del día corriendo).
- **Demanda Tiempo Real**: instante actual, con mapa de Ecuador por
  empresa distribuidora (CNEL Guayaquil, E.E. Quito, etc.).
- **Información Operativa Diaria**: el día completo *anterior* (jueves
  27-ago cuando se probó un domingo 30), no el día en curso.
- **Acumulada Mensual**: mes a la fecha ("Agosto de 2026, hasta el día
  27").
- **Acumulada Anual**: año a la fecha ("2026, hasta el día 27 de
  agosto"), incluye "Demanda máxima histórica: miércoles 15 de julio de
  2026" como único dato que asoma algo más allá del año en curso, pero
  sigue sin ser una serie consultable.

Conclusión: **no hay serie histórica ni selector de fecha en ninguna
pestaña** — cada una es una vista "a este instante" distinta (ahora/
ayer/mes a la fecha/año a la fecha), no una base de datos con historia
consultable. Confirma la sospecha de la Octava pasada, ahora con
evidencia directa en vez de inferencia por ausencia de enlaces de
descarga.

Construido `helpers/cenace_client.py` (`get_cenace_tablero`) igual: el
snapshot en sí es información real y sin duplicado en el resto del MCP
(mezcla de generación eléctrica y demanda nacional en vivo). El HTML
descargado con un GET plano (~260 KB) contiene:
- Los 6 números de resumen por tablero en `<div class="resumen-box
  CLASE"><div>ETIQUETA</div><div>VALOR</div></div>` — separador de miles
  con U+00A0 (NBSP), no espacio normal (`"97\xa0995"`), hay que limpiar
  ambos o el `int()` revienta.
- El desglose por distribuidora (19 entidades CNEL/empresa eléctrica) en
  `demanda_tiempo_real` vive en dos sitios redundantes: un mapa SVG con
  `<title>NOMBRE&#10;NNN MW</title>` por región, y un gráfico de barras
  Plotly con los mismos datos en un array `"text"` de strings tipo
  "1011 MW (25.0%)". Se usó el SVG por ser trivial de regexear; el Plotly
  necesitaría decodificar un array `bdata` float64 en base64 para lo
  mismo, sin ganancia real.
- El desglose por planta/tipo de combustible (Coca Codo, Paute, Mazar,
  Gas Natural, etc.) y la curva de generación de 24h SÍ existen en la
  página, pero solo dentro de `Plotly.newPlot(...)` — cada gráfico trae
  su propio blob de +15 KB con el tema/colorscale completo de Plotly
  antes de llegar al array de datos real. Deliberadamente no se scrapeó
  esto: los 6 números de resumen ya cubren el valor real del tablero: si
  hace falta el desglose por planta en el futuro, hay que aislar el
  primer `[{...}]` después de cada `Plotly.newPlot("ID",` y antes de
  `,{"template"`.

`www.cenace.gob.ec` falló con `CERTIFICATE_VERIFY_FAILED` contra el
bundle certifi de httpx — mismo patrón exacto ya visto en
`censoecuador.gob.ec` y `superbancos.gob.ec` (falta una CA intermedia en
certifi, no un certificado roto/expirado). Añadido a
`_OS_TRUST_HOST_SUFFIXES` en `helpers/tls.py`, mismo fix, verificación
completa intacta.

### SRI — búsqueda de RUC por razón social, API moderna sin CAPTCHA

Pedido explícito de Daniel: agregar búsqueda por nombre de empresa/razón
social al lookup de RUC exacto ya construido (`get_sri_ruc_info`). El
formulario de búsqueda por nombre "clásico"
(`/facturacion-internet/consultas/publico/ruc_consulta.jsp`, el mismo
dominio legacy que sirve el lookup por RUC exacto) sí existe, pero trae un
widget `visualcaptcha` (`codigoCaptcha`/`j_captcha_response`) — completar
CAPTCHAs está fuera de los límites de este proyecto, así que esa ruta
quedó descartada sin construir nada sobre ella.

Manejando el browser sobre la app Angular actual de srienlinea.sri.gob.ec
(`/sri-en-linea/SriRucWeb/ConsultaRuc/Consultas/consultaRuc`, a la que la
página legacy redirige por JS) se encontró la ruta real: una API REST en
JSON completamente distinta, sin CAPTCHA, confirmada con `curl` plano:

1. `sri-catastro-sujeto-servicio-internet/rest/ConsolidadoContribuyente/cantidadObtenidaPorRazonSocial?razonSocial=X`
2. `.../numerosRucPorRazonSocialToken?razonSocial=X`
3. `.../obtenerPorNumerosRuc?ruc=A&ruc=B&...` (lote completo en una sola llamada)

Confirmado en vivo que el lookup por RUC exacto de la app moderna usa la
misma familia de API (`obtenerPorNumerosRuc` con un solo `ruc=`) — es
decir, la API moderna cubre ambos casos (RUC exacto y búsqueda por
nombre) con datos más ricos que el scrape HTML legacy (régimen,
representantes legales, agente de retención, contribuyente
especial/fantasma/con transacciones inexistentes). No se migró
`get_sri_ruc_info` a esta API porque ya estaba construido y probado sobre
el scrape legacy — `search_sri_ruc` (nuevo) usa la API moderna solo para
el caso de búsqueda por nombre, que es lo que realmente pedía el gap.

El servidor limita ambos pasos 1 y 2 a 100 coincidencias (confirmado en
vivo con "BANCO" y con "SA", dos términos deliberadamente amplios: ambos
devolvieron exactamente 100) — así que un conteo de 100 se reporta como
"al menos 100", nunca como un total exacto.

---

## Undécima pasada — IG-EPN Búsqueda de Informes

**Pedido de Daniel:** construir el ítem del roadmap marcado como "el más
simple" de la lista de pendientes. Resultó serlo mucho menos de lo que su
propia descripción sugería.

**Lo que se sabía antes de esta pasada** (Séptima pasada): que
`igepn.edu.ec/servicios/busqueda-informes` era "un formulario de búsqueda
real... filtrable por tipo/volcán/fecha, sin login visible", sin haber
confirmado el formato de resultado.

**Lo que se descubrió al construirlo:**

1. **No es la página que parece.** `www.igepn.edu.ec/servicios/busqueda-informes`
   solo incrusta un `<iframe>` — el formulario real vive en un subdominio y
   una app completamente distintos: `informes.igepn.edu.ec/igepn-registro-web/pages/public/Informes.jsf`,
   una app JSF/PrimeFaces con su propia sesión.
2. **Sin URL estable por documento**, a diferencia de cualquier otra fuente
   ya integrada en este proyecto. El flujo real: GET inicial (cookie de
   sesión + `javax.faces.ViewState`, un token opaco de estado guardado en
   el servidor) → POST AJAX del botón "Buscar" (`Faces-Request:
   partial/ajax`, responde con XML `partial-response` que re-renderiza
   todo el formulario, incluida la lista de resultados y un ViewState
   nuevo) → POST plano (sin AJAX; en el browser real esto se ve como
   `net::ERR_ABORTED` porque el navegador lo trata como descarga de
   archivo, no como navegación) del botón "Descargar Informe" de una fila
   específica, reusando la misma sesión y el ViewState de la búsqueda.
   Confirmado real de punta a punta: PDF de 137 KB descargado y con texto
   extraíble (el informe diario del volcán Sangay del 31-dic-2022).
3. **Los filtros "Tipo de informe" y "Volcán" del propio sitio no acotan
   resultados en el servidor — bug real de la aplicación, no error de
   scraping.** Se confirmó de la forma más rigurosa posible: se abrió la
   página en un browser real, se hizo un hook a `jQuery.ajax` para capturar
   el payload exacto que el propio widget envía al elegir un volcán y
   pulsar "Buscar", y se repitió ese payload byte-a-byte vía `httpx` —
   incluidos los campos de rango de fechas que el tab "AÑO" deja con
   valores por defecto ocultos (`fechaInicioId`/`fechaFinId`, últimos 365
   días desde hoy) que no eran obvios sin capturar el tráfico real. Aun así,
   `volcanId_input=83` (Tungurahua) devolvía una mezcla de Cotopaxi, El
   Reventador, Sangay, Cuicocha... Probado también con departamento +
   volcán sin tipo, con tipo + volcán, con año distinto — mismo resultado
   en todos los casos. Solo "Tipo" (`departamentoId`, Sísmico=78/Volcánico=79)
   y "Año" filtran de verdad.
4. **Decisión de diseño resultante:** `search_informes_igepn` solo envía
   Tipo y Año al servidor (los dos únicos filtros reales), pide la página
   más reciente (hasta 30 filas, orden descendente por fecha de
   publicación — confirmado, no asumido) y filtra "Volcán"/texto libre
   client-side sobre esa página, con el mismo enfoque de "reciente y no
   exhaustivo" que ya usa `search_sismos` sobre el feed CSV de sismos — no
   una promesa de cobertura completa del archivo histórico.
5. **Nombres de informe duplicados el mismo día.** Los informes diarios
   volcánicos de una misma fecha pueden compartir exactamente el mismo
   "Nombre" para volcanes distintos (ej. "Informe Diario 2022-365" para
   El Reventador y para Sangay el mismo día) — `get_informe_igepn` exige
   `volcan` para desambiguar cuando eso ocurre, en vez de descargar el
   primero que encuentre silenciosamente.
6. **Reutilización de código:** `helpers/pdf_reader.py` no tenía forma de
   extraer texto de bytes ya descargados (todo pasaba por `download_bytes`
   con una URL) — se separó `extract_text_from_bytes()` de `read_pdf()`
   para que `get_informe_igepn` reutilice el manejo de pypdf/rangos de
   página en vez de duplicarlo, ya que aquí no hay URL que descargar con
   `download_bytes`.

---

## Duodécima pasada — Superbancos boletines OneDrive, sistema de índices editoriales del BCE, catálogo BCEData y archivo IEM (2026-08-30/2026-09-01)

### SIPA/MAG — precios mayoristas descartados como fuente de alta frecuencia (2026-08-31)

Daniel trajo una tabla propia de candidatos de alta frecuencia; cruzada
contra el estado real del proyecto, "precios mayoristas" de SIPA/MAG no
calificó. Dos páginas revisadas, ninguna es diaria/quincenal: "Precios
Mayoristas" (boletines PDF mensuales, ya cubiertos como uno de los 12
archivos del módulo económico) y `precios-referenciales` — el "api"/"json"
que aparecía en su HTML era solo el token CSRF de Joomla, falso positivo.
`precios-referenciales` en realidad enlaza a "Mercado Mayorista Quito/
Guayaquil/Cuenca", cada uno un PDF embebido
(`descargas/mercados/precios_referenciales/{ciudad}_precios_referenciales_2026.pdf`)
con los rangos de precio del Decreto Nº1438 vigentes — un documento
regulatorio de piso/techo de precio, con fecha de emisión y vigencia
mensual (confirmado: "Fecha de emisión: 4 de agosto de 2026", vigente desde
el 4 de septiembre), no una serie de observaciones diarias de mercado. El
archivo se sobreescribe en el mismo nombre cada vez — sin historia. Bajo
valor como para priorizarlo (3 PDFs, una foto del mes, sin serie), pero
real y fácil si algún día se justifica. La app móvil "cgsin.precios" sigue
sin explorar — podría ser la fuente diaria real detrás de escena, no
confirmado.

### Superbancos — widget OneDrive de Boletines Financieros descifrado (2026-08-30, pedido explícito de Daniel: "fix!")

El diagnóstico inicial de la Séptima pasada ("URLs firmadas de corta
duración, no descifrable sin más") era incorrecto. Se resolvió conduciendo
el widget real en un browser (`mcp__Claude_Browser__*`), capturando el POST
que dispara (`wp-admin/admin-ajax.php`,
`action=shareonedrive-get-filelist`) con `listtoken`/`account_id`/
`drive_id` (atributos `data-*` del propio widget) y `_ajax_nonce`
(`ShareoneDrive_vars.refresh_nonce` inline en la página) — los cuatro
valores están en el HTML estático de la página, sin sesión ni cookies,
confirmado replicando la llamada con `httpx.post` puro. Las URLs de
descarga que devuelve son un proxy same-site
(`action=shareonedrive-download`) estable, no un token de Microsoft Graph
de corta duración — otra suposición incorrecta corregida.

`boletines_financieros` ahora trae **224 archivos verificados en vivo**:
1997-2008 desde la tabla estática + carpetas "Año 2009"…"Año 2026" (12
boletines/año, 2026 con los meses publicados hasta la fecha) desde
OneDrive, con nombre, tamaño y fecha de modificación reales. Un bug real de
extracción (el nombre se tomaba del `data-name` del `<div>` contenedor, que
no lleva extensión, en vez del `data-name` del propio `<a>` de descarga) se
detectó revisando la salida real end-to-end, no solo por los tests, y se
corrigió antes de cerrar el ítem.

### BCE — BCEData: auditoría viva de cobertura, resultado del primer barrido completo (2026-09-01)

`audit_bce_catalog` corrió por primera vez sobre el catálogo completo:
**78/78 grupos y 2.360 series cargaron correctamente**; de 154
combinaciones frecuencia/unidad probadas por `auditar_grid=true`, 108
devolvieron valores y **46 recibieron una página HTML de rechazo por la
propia política de seguridad del BCE, con HTTP 200** — no hay que tratar
esas 46 como datos ausentes ni como error JSON del servidor, es un
bloqueo explícito del origen disfrazado de éxito HTTP. La auditoría
también registra si existe algún marcador explícito de revisión
(campo de revisión/version, `ETag`/`Last-Modified`); comprobación en vivo
2026-08-31: BCEData responde 200 pero no publica ninguno, así que la
comparación por contenido sigue siendo la única evidencia disponible.

### BCE — sistema genérico de páginas "índice" editorial, descubierto 2026-09-01

Investigando el ítem de paquetes sectoriales, se encontró que BCE publica
~35 páginas cuyo slug termina en "-indice(s)" (localizadas vía su propio
`wp-sitemap-posts-page-1.xml`), cada una un archivo histórico completo (año
por año, algunas desde 2004-2010, o semana por semana) para una serie de
publicación con nombre propio: boletines sectoriales, índices de precios/
confianza, compra y venta de divisas, balanza de pagos, boletín monetario
semanal, remesas, etc. Dos formas de widget, ambas estáticas (sin AJAX,
todo presente en el HTML inicial — confirmado comparando bytes crudos vs.
DOM del navegador): `.bce-gi` (pestañas por año → tarjetas con período +
formato) y `.bce-gi-weekly` (tarjetas de año → meses → enlaces con número
de semana + fecha).

**Construido:** `search_bce_indices`/`get_bce_indice_archivo`
(`helpers/bce_indices_client.py`). El catálogo se construye descubriendo
las páginas candidatas en el sitemap y leyendo cada una una vez (cacheado
6h); `search_bce_indices` devuelve solo resúmenes (para no inflar la
respuesta), `get_bce_indice_archivo` lee los archivos ya cacheados de una
página, con filtro por año y tope de resultados.

Verificado en vivo extremo a extremo: 30 de 36 páginas candidatas exponen
realmente el widget (las otras 6, p. ej. `memoria-anual-indice`, solo
cargan el CSS del plugin pero no tienen contenido publicado con este
sistema — se omiten del catálogo, no son un bug). Dos bugs reales de
parseo corregidos durante la verificación en vivo: (1) el lookahead que
separa un panel de año del siguiente confundía `bce-gi-panel` con
`bce-gi-panelhead` (prefijo compartido) y devolvía cuerpos vacíos; (2) en
`.bce-gi-weekly`, todo panel de año que no es el activo lleva un atributo
`hidden` en vez de cerrar el tag con `>` a secas — el regex original solo
aceptaba la forma activa y silenciosamente perdía 7 de los 8 años de
boletín monetario semanal hasta corregirlo.

### BCE — paquetes sectoriales resueltos vía el sistema de índices (2026-09-01)

4 de 5 paquetes sectoriales quedaron resueltos por el sistema de índices de
arriba: petróleo (`boletin-analitico-del-sector-petrolero-indice`, 67
archivos, 2006-2026), minería (`boletin-analitico-del-sector-minero-indice`,
26, 2016-2026), cemento (`estadisticas-de-cemento-indice`, 11, 2025-2026) y
compra/venta de divisas (3 páginas índice distintas, mensual y trimestral,
2010-2026). Sigue pendiente agricultura — no se encontró ninguna página BCE
dedicada (ni en el sitemap de índices ni en el menú de "Estadísticas");
probablemente vive en otra institución (MAG/INEC), no en BCE.

### BCE — Estudio Mensual de Opinión Empresarial y coyuntura, resuelto parcialmente (2026-09-01)

Vía el sistema de índices de arriba: expectativas económicas
(`indice-de-expectativas-de-la-economia-indice`, 43 archivos, 2023-2026),
confianza del consumidor
(`indice-de-confianza-al-consumidor-icc-indice`, 198, 2009-2026), inflación
(`boletin-mensual-de-inflacion-indice`, 268, 2004-2026) y ciclo económico
(`reporte-de-indicadores-del-ciclo-economico-...-indice`). Sigue pendiente
mercado laboral y pobreza/desigualdad — ninguna página índice encontrada
para esos dos, no investigado más allá del sistema de índices.

### BCE — catálogo de "Últimas Publicaciones" (construido 2026-09-01)

`search_bce_publicaciones` (`helpers/bce_publicaciones_client.py`).
Confirmado en vivo: la página renderiza una sola tabla HTML estática vía un
shortcode (`bce-ultimas-publicaciones`) — sin AJAX, sin ruta `wp-json`
propia, sin paginación. Extrae fecha (texto español largo, parseado a
ISO), título, URL directa y formato — el formato se deriva de la extensión
de la URL, no del ícono decorativo de la fila (confirmado en vivo: dos
filas con el mismo formato real HTML usan íconos `file-web` distintos
según criterio editorial, uno de ellos genérico "gráfico"). Verificado en
vivo extremo a extremo contra la página real: 30/30 filas parseadas
correctamente, cero fechas o formatos sin reconocer. Límite real, no
solucionable desde esta página: solo expone su ventana rodante (~30
publicaciones más recientes), sin parámetro de fecha ni paginación — no es
un archivo histórico completo. Sigue pendiente: Cifras Económicas del
Ecuador y cualquier calendario de publicaciones futuras viven en páginas
distintas, no investigadas todavía.

### BCE — IEM: lectura de tablas, barrido en vivo sobre 78 tablas del boletín vigente y 4 boletines de la era ZIP (2026-09-01)

Sobre las 78 tablas del boletín vigente: 77 (98.7 %) se extraen ya como
`series_ancho`/`tabla_larga`/`series_matriz`; la única `vista`
(`iem-1111-e`, "Encaje Legal") es de periodicidad semanal con columnas
Año/Mes/Rango dispersas y una hoja de cálculo interna del BCE — un caso
genuinamente único, no una familia recurrente.

Repetido sobre 4 boletines de la era ZIP (No. 1854, 1900, 1950, 1975):
encontró un bug real, no una forma de tabla nueva — 4 miembros del ZIP del
boletín No. 1975 (`IEM-316b/312b/315a/322a.xls`) resultaban en `ValueError`
porque son en realidad XLSX modernos (contenedor ZIP OOXML) con extensión
`.xls` heredada; `xlrd.open_workbook` fallaba directo. Corregido con
sniffing de bytes (`raw.startswith(b"PK")`) en vez de confiar en la
extensión, igual que la regla ya documentada en `CONTRIBUTING.md` para el campo
`format` de CKAN — ver `_open_legacy_zip_member` en
`helpers/bce_iem_client.py`. Tras la corrección, cero errores en los 4
boletines muestreados; los 4-7 `vista` restantes por boletín son tablas
legadas con jerarquías de encabezado genuinamente irregulares (tasas por
semana, PIB por industria con encabezados fusionados a varios niveles), no
una familia repetible. No se identificó ninguna familia de formato
adicional que justifique un normalizador dedicado; la combinación actual
de extractores + vista honesta ya cubre el archivo.

### BCE — BCEData ↔ IEM, primer barrido de candidatos (2026-09-01)

`compare_bce_sources` corrió por primera vez sobre el boletín disponible:
77 candidatos, una tabla IEM sin traslape y 2.352 etiquetas solo BCEData;
72 son posibles componentes de tabla, cuatro posibles tabla/grupo y solo
una posible equivalencia directa. Ninguna se trató como duplicado
confirmado sin revisar valores y metodología primero — ver la revisión
manual del 2026-09-02 más abajo.

---

## Decimotercera pasada — fronteras exactas del archivo IEM, equivalencias BCEData↔IEM confirmadas, INAMHI, aviación civil, SEPS, CNIG, indicadores diarios ampliados (2026-09-02)

### BCE — IEM: las tres eras del archivo histórico 1996-2026, fronteras exactas por búsqueda binaria en vivo

El archivo completo del boletín IEM (No. 1727-2093, enero 1996 - hoy)
resulta ser **tres eras**, no dos, encontradas por búsqueda binaria en vivo
por boletín:

- **No. 1976-2093 (octubre 2016→hoy, ~118 boletines, ~32 %).** XLSX
  individuales por tabla. Ya cubierto antes de esta pasada.
- **No. 1854-1975 (agosto 2006 - septiembre 2016, ~122 boletines, ~33 %),
  construido 2026-09-02.** La página no linkea XLSX individuales, pero sí
  un ZIP de la publicación completa (`archivos_completos`, tipo `zip`) que
  ya trae un archivo por tabla con el mismo esquema `IEM-{numero}`, solo
  que en `.xls` legado (no `.xlsx`) — confirmado en vivo con
  `list_zip_contents` sobre `IEM1975.zip` antes de construir nada.
  `_fetch_legacy_zip_tables` lista los miembros del ZIP como tablas
  (`table_id` con prefijo `iem-legado-` porque la numeración 1:1 contra la
  era moderna no está confirmada — vistos `IEM-315a.xls`,
  `5_SectorPetrolero.xls`, `7_GraficosIDEAC.xls` sin equivalente obvio
  hoy); `get_table` lee el miembro con `xlrd` (`.xls` legado) a través de
  un adaptador (`_XlsSheetAdapter`) que reutiliza sin cambios los mismos
  `_extract_wide_series`/`_extract_long_table`/`_extract_matrix_series` ya
  probados contra XLSX moderno. Encontrado y corregido en el proceso: xlrd
  no distingue int de float (todo número es float), así que un encabezado
  de año como `2025.0` rompía la regex de 4 dígitos de `_period_key`
  (`"2025.0"` → `.replace(".", "")` → `"20250"`) — el adaptador ahora
  normaliza floats enteros a `int`, igual que openpyxl. Verificado en vivo
  extremo a extremo contra boletines reales (No. 1975, No. 1900, No. 1950),
  no solo con mocks. 8 tests nuevos.
- **No. 1727-1853 (enero 1996 - julio 2006, ~126 boletines, ~34 %),
  construido 2026-09-02.** Confirmado en vivo (No. 1800, No. 1780) que
  estas páginas usan HTML pre-moderno de framesets — `<A HREF = ...
  TARGET="_top">` en mayúsculas y sin comillas — que enlazan páginas `.htm`
  por sección (`m{boletin}_{k}.htm`, ~60 por boletín). El dato en sí no
  está en ningún archivo descargable — vive como una `<TABLE>` HTML cruda
  embebida directamente en cada página de sección, con encabezados
  multinivel de ROWSPAN/COLSPAN genuinamente irregulares y contenido en
  `cp1252`. `_TableGridParser` (subclase de `html.parser.HTMLParser`, sin
  dependencia nueva — el mismo patrón ya usado en `sri_ruc_client.py`,
  adaptado porque esta era no cierra `</TR>`/`</TH>`/`</TD>`, así que el
  cierre implícito se infiere por el siguiente tag de apertura, no por
  `handle_endtag`) captura las celdas con su rowspan/colspan reales;
  `_expand_table_grid` las resuelve al algoritmo estándar de grilla
  rectangular. `table_id` se deriva del texto de sección
  (`_legacy_frameset_table_id`, ej. "1.1 Principales Indicadores
  Monetarios"), no del índice `k`, que no está confirmado estable. Expuesto
  siempre como vista de grilla (`formato: "vista"`, mismo contrato que
  `_inspect_xlsx`/`_inspect_legacy_xls`) — nunca se intenta wide/long/matrix
  aquí: la jerarquía de encabezados es irregular a propósito de sección en
  sección, adivinar una forma semántica sería menos honesto que mostrar la
  grilla real. **Verificado en vivo extremo a extremo contra el boletín No.
  1800 real**: 63 tablas descubiertas, valores de una fila de datos real
  (diciembre 1999, tabla "1.1 Principales Indicadores Monetarios") coinciden
  exactamente con el HTML fuente, celda por celda. 6 tests nuevos.

Con estas tres fronteras, el archivo completo 1996-2026 (367 boletines) es
legible hoy — sin hashing masivo confirmado todavía para las porciones
ZIP/frameset, y sin garantía de que cada una de las 126 secciones del
tramo más viejo tenga exactamente esta forma (no se revisaron los 126
boletines uno por uno, solo una muestra).

### BCE — BCEData ↔ IEM, dos equivalencias confirmadas con datos en vivo (revisión manual 2026-09-02)

1. **Confirmada — equivalencia directa.** `id_grupo=101` (BCEData, "4.1.4
   Ingresos y egresos por comercialización interna de derivados
   importados") ↔ `iem-414-e` (misma sección/título). Las 8 series de
   BCEData (4 productos × precio importación/venta nacional) igualan los
   valores de `iem-414-e` mes a mes hasta ~13 cifras significativas
   (ene-2025 verificado en las 4 líneas de producto). Es la misma tabla,
   republicada por dos rutas.
2. **Confirmada parcial — tabla↔grupo.** `id_grupo=65` ↔ `iem-423-e`
   ("Salario Básico Unificado y Componentes Salariales"): la serie
   "SALARIO REAL PROMEDIO" de BCEData iguala exactamente la segunda fila de
   `iem-423-e` (ene-2025: 122.414726663655 en ambas). Pero `id_grupo=65`
   solo expone esa fila — el SBU nominal (fila 1 de la tabla IEM,
   548.2638888888889 constante) no aparece bajo ninguna unidad de ese
   id_grupo. Confirma que la clasificación
   "posible_correspondencia_tabla_grupo" del tool es correcta aquí:
   cobertura parcial, no equivalencia completa.

Los otros tres candidatos "tabla↔grupo" (riesgo país↔producción petrolera,
derivados↔IPC, salario↔IPP) son falsos positivos por similitud de
etiqueta — sin relación real, no revisados en detalle más allá de notar
que los títulos no corresponden.

### BCE — indicadores diarios: barrido completo del mega-menú, 4 archivos nuevos (2026-09-02)

Solo 4 de las 7 secciones de nivel superior de "Estadísticas" se habían
revisado en la Décima pasada. Las 2 no revisadas
(`estadisticas-del-sector-monetario-d-2`, `estadisticas-del-sector-fiscal`)
sí tenían el widget, y `estadisticas-del-sector-externo-d` — ya "revisada"
— tenía 7 widgets más que el barrido original no encontró por seguir solo
los que compartían archivo con indicadores ya conocidos. 4 archivos nuevos:

- `datos.json` (`view_ind_monetario`): Reservas Internacionales, Liquidez
  Total M2, Crédito al Sector Privado (empresas y hogares), Captaciones
  OSD (Total), Tasa Activa/Pasiva Referencial — mensual, 2000/2003/2015→hoy.
- `datos_fiscales.json` (`view_ind_fiscales`): Total Ingresos SPNF, Total
  Erogaciones SPNF, Resultado Global SPNF (% del PIB), Saldo Deuda Pública
  Interna — mensual, 2000→hoy.
- `datos_bpa.json` (`view_ind_externo_bpa`): Cuenta Corriente, Remesas de
  Trabajadores Recibidas (trimestral, 2016→hoy), Índice Tipo de Cambio
  Efectivo Real (mensual, 1995→hoy).
- `datos_cxt.json` (`view_ind_externo_cxt`): Saldo Balanza Comercial,
  Balanza Comercial no Petrolera, Exportaciones de Bienes, Importaciones
  de Bienes — mensual, 1990→hoy. Usa "Código Variable Dinámica" como los 9
  archivos originales, no "id_serie".

Los 3 archivos nuevos "id_serie" (`datos.json`/`datos_fiscales.json`/
`datos_bpa.json`) no tienen "Código Variable Dinámica" — el código de serie
es un int en `id_serie`, y añaden un campo "Grupo" que los 9 archivos
originales no tienen. `_codigo()` unifica ambos esquemas detrás de una
sola interfaz string. Catálogo total: 49 series (antes 29). Verificado
completo contra la página de inicio de `contenido.bce.fin.ec`, que agrega
los widgets de todas las secciones en un solo lugar (40 `data-dd-title`
distintos) — los 40 resuelven ahora a un archivo conocido.

### BCE — índices de precios de comercio exterior (IPX/IPM/ITI), resuelto 2026-09-02

BCEData (`id_grupo=134`, "3.5.3 Índices IPX - IPM - ITI") ya cubre las tres
series *agregadas* (1990-01→2026-06). De las tres páginas dedicadas (fuera
del sistema de índices porque su slug no termina en "-indice(s)"):
`serie-historica-indices-de-precios-...` resultó un duplicado exacto de esa
misma serie (cruzado en vivo, ITI jun-2026 = 90.2604172608485 en ambos) —
descartada. `indices-de-precios-de-importacion` e
`indices-de-precios-de-exportacion` sí aportan detalle real y ausente en
BCEData: precios/valor/volumen desagregados por categoría de uso económico
(importaciones — combustibles, materias primas, bienes de consumo/capital)
y por producto individual (exportaciones — petróleo, camarón, banano,
cacao, oro, rosas, etc.). Las tres páginas usan un widget distinto al
`.bce-gi`/`.bce-gi-weekly` de `bce_indices_client.py` (un solo archivo
vigente por página, sin archivo por año), así que se construyó
`search_bce_precios_comex` (`helpers/bce_precios_comex_client.py`), con las
dos páginas útiles hardcodeadas (mismo patrón que `_EXTRA_TOPICS` en
`helpers/inec_client.py`) y cada archivo real scrapeado en vivo.

### INAMHI — `geoservicios.inamhi.gob.ec` resuelto (2026-09-02)

WMS GetCapabilities expone 222 capas (workspace `geonode`): normales
climáticas de precipitación 1985-2015, ~180 composites diarios de
anomalías de lluvia, grillas del modelo WRF (precipitación/temperatura/
humedad/presión/viento), límites de cuencas/provincias/cantones/
parroquias. WFS confirma 199/222 con datos de atributos reales vía
GetFeature (JSON); las 23 restantes (grillas de normales y WRF) son solo
ráster, verificado con un GetFeature que devuelve error. TLS limpio con
httpx/certifi. Sin organización CKAN propia para INAMHI en ningún lugar
del proyecto — este cliente es la única cobertura automatizable hoy.
Limitación real: no existe una capa de estaciones con observaciones
puntuales de precipitación/temperatura/caudal — todo lo disponible vía WFS
son productos agregados por polígono (zonal stats, límites), no series de
estación cruda. Construido como `search_inamhi_capas`/
`get_inamhi_capa_datos` (`helpers/inamhi_client.py`).

### Aviación civil — IFIS (`www.ais.aviacioncivil.gob.ec`) resuelto (2026-09-02)

`/metar/{icao}`, `/notam?designador={icao}` y `/sigmet` son públicos sin
sesión — el link "Entrar" existe pero solo `/fpl/*` exige login; verificado
contra SEQM (Quito) y capturado en vivo un SIGMET activo de ceniza
volcánica del Reventador. El formato es HTML servidor (no texto de ancho
fijo ni JSON) — el texto crudo ICAO viene embebido en
`<div>`/`<td class="codificacion">` junto a una tabla de campos
decodificados en español, extraída de forma genérica campo→valor porque
cada campo lleva un sufijo numérico opaco que cambia por request. SIGMET
es a nivel de FIR completo (Ecuador tiene un solo FIR, SEFG) sin parámetro
de aeródromo. Un ICAO desconocido no da error: METAR devuelve "No existe
registro..." y NOTAM una tabla vacía. Construido como
`get_metar`/`get_notam`/`get_sigmet` (`helpers/aviacion_client.py`).

### SEPS — `estadisticas.seps.gob.ec` resuelto (2026-09-02)

Confirmado en vivo: sitio WordPress normal (200 vía httpx plano, sin
problema TLS), sin organización CKAN propia. 26 secciones reales entre
`estadisticas-sfps/` (22, cinco pestañas: Situación Financiera, Depósitos,
Cartera de crédito, Tasas de interés, Inclusión financiera) y
`estadisticas-eps/` (4) — cada una una lista de períodos con PDF/ZIP
directo o redirect `?sdm_process_download`/`?smd_process_download` (dos
grafías inconsistentes en la misma página, no un bug). Incluye
`sfps_reportes_calificacion_de_riesgos`, el objetivo original: boletines
PDF anuales 2020-2025 más corte a marzo 2026, 112 entidades calificadas.
Construido como `list_seps_secciones`/`get_seps_seccion_archivos`
(`helpers/seps_client.py`), mismo patrón que Superbancos. Al menos una
sección (Alivio Financiero) tiene un período listado sin archivo
todavía — manejado como 0 archivos, no como error.

### CNIG — matriz de femicidios resuelto (2026-09-02)

`igualdadgenero.gob.ec` es el Consejo Nacional para la Igualdad de
*Género* confirmado (no confundir con Fiscalía, que publica cifras de
femicidios por separado, ni con los otros Consejos Nacionales para la
Igualdad). Su página "Violencia" (`/violencia/`) tiene 20 tablas
estadísticas en PDF vía WordPress download-monitor, incluida "Femicidios y
Homicidios Intencionales de Mujeres" — confirmado vivo, sin login ni
CAPTCHA. Gotcha real: el dominio raíz cierra la conexión TLS a
`curl`/`httpx` sin un User-Agent identificable (parecía caído); responde
200 con el User-Agent propio del proyecto — mismo patrón de filtrado ya
visto en `seps.gob.ec`. El PDF dice actualizarse "semanalmente" con datos
de Judicatura, Fiscalía e Interior, pero el archivo publicado hoy tiene
corte real al 09-abr-2023 y los 20 archivos comparten el mismo
Last-Modified (22-feb-2025, timestamp de migración) — "semanal" es la
intención declarada del indicador, no la cadencia real de lo publicado
ahora mismo. Construido como `search_cnig_femicidios`
(`helpers/cnig_client.py`).

---

## Decimocuarta pasada — ARCOTEL, SGR, SIPA geoportal y resumen de indicadores, MEF/SENAE, MINEDEC, y correcciones a boletín laboral anual/infoMIES/salarios sectoriales (2026-09-03)

### ARCOTEL — reportes estadísticos mensuales y boletín estadístico resueltos

Confirmado en vivo: `www.arcotel.gob.ec` es HTML estático plano (tema
WordPress "Sitio-32", sin JS/acordeón). **Reportes Estadísticos
Mensuales** (`/reportes-estadisticos-mensuales/`): serie ene-2017 a
jun-2026, ~2 meses de rezago (mejor que el ~4 estimado en la Octava
pasada). **Boletín Estadístico** (`/boletines-estadisticos/`, URL no
confirmada en el pase anterior — `/boletin-estadistico/` redirige aquí):
serie anual/temática 2015-2024. Ambas solo PDF, sin login/captcha.
Construido como `search_arcotel_reportes_mensuales`/
`search_arcotel_boletines` (`helpers/arcotel_client.py`).

### SGR — Informes de Situación (SITREP) y Biblioteca resueltos

`gestionderiesgos.gob.ec` (sitio WordPress, distinto del backend ArcGIS de
`helpers/sgr_client.py`) tiene un índice plano de 54 eventos adversos
2016-2026 con estado (EN CURSO/CERRADO/EN OBSERVACIÓN) — cada evento
enlaza a su propia página con los PDFs SITREP reales, organizados por
encabezados Nacional/Provincial/Cantonal (el evento "Época Lluviosa 2026",
aún abierto, tiene 700+ PDFs). Biblioteca (`/biblioteca/`) es un acordeón
`download-monitor` (mismo patrón de `helpers/cnig_client.py`) con
anidamiento real: 19 categorías de primer nivel, varias con subcategorías
por provincia, ~1660 documentos — resoluciones, planes de contingencia,
mapas de amenaza y rutas de evacuación por tsunami. Hallazgo real: una
parte de los enlaces de Biblioteca da 404 en vivo, sin patrón claro por
rango de id ni categoría — se expone como catálogo candidato, no garantía
de descarga; el formato se reporta desconocido porque `download.php` no
lleva extensión. Construido como `search_sgr_sitreps`/
`get_sgr_sitrep_archivos`/`list_sgr_biblioteca_categorias`/
`get_sgr_biblioteca_categoria_archivos` (`helpers/sgr_publicaciones_client.py`).

### SIPA — geoportal GeoServer (WMS/WFS) resuelto

El GeoServer real no vive en `/geoserver/*` (eso da 404 genuino de
Apache) sino en 24 endpoints "virtuales" por workspace
(`/<categoria>/<store>/wms|wfs`), descubiertos leyendo la config del
propio visor oficial (`/geovisor/config/dataconfig.js`). 277 capas WMS
confirmadas en vivo, 257 con WFS `GetFeature` real (una consulta devolvió
724.971 features con 20+ atributos reales por polígono — zonificación
agroecológica). `https://` sigue fallando en el handshake TLS,
reconfirmado. 20 capas son solo-WMS en 4 stores, incluyendo
`sigtierras/catastro_rural` (predios/construcciones, la más valiosa según
investigación previa) — WFS está deshabilitado explícitamente en el
servidor ahí ("Service WFS is disabled"). Gotcha real: el `<Name>` WMS va
sin prefijo pero el `<Name>` WFS lleva el prefijo del *store*, no de la
categoría — el cliente empareja por nombre base. Construido como
`search_sipa_geoportal_capas`/`get_sipa_geoportal_capa_datos`
(`helpers/sipa_geoportal_client.py`), mismo patrón que
`helpers/inamhi_client.py`.

### SIPA — Resumen de Indicadores Sectoriales resuelto, los otros 6 ítems del tablero son callejones sin salida

De los siete ítems nombrados bajo "tablero-dinámico/indicadores-sectoriales"
(hallazgo de 2026-08-31), seis resultaron callejones sin salida:
"Indicador Agroeconómico", "Indicador Agrosocial" y el tablero de
"Rendimientos Objetivos" son embeds genuinos de **Tableau Server**
(`bi.mag.gob.ec`, vía `servicios.mag.gob.ec/tableros/...` con JWT firmado)
— reproducirlo exige decodificar el protocolo de Tableau, esfuerzo
comparable al de `helpers/sut_powerbi_client.py`, fuera de alcance.
"Panorama Agroeconómico", "Atlas Agroeconómico" y "Hoja de Balance de
Alimentos" están cada uno atrapados en un flipbook JS de `fliphtml5.com`
con `bookConfig` codificado — confirmado en vivo para los tres. *(Sin
reverificar: el `files/search/search_config.js` que destrabó el boletín de
CENACE en la Trigésimo quinta pasada probablemente sirva también aquí.)* Pero la
misma página tiene un séptimo ítem no nombrado originalmente, **"Resumen
de Indicadores"**, que sí es real: una página Joomla estática con PDFs
mensuales directos, 2018-2026 confirmado en vivo (convención de nombre de
archivo distinta en 2018 vs. 2019+, cada año en su propia URL). Construido
como `get_sipa_resumen_indicadores`
(`helpers/sipa_resumen_indicadores_client.py`).

### MEF/SENAE — archivo fiscal corriente y recaudación aduanera resueltos

`finanzas.gob.ec/estadistica-nueva-metodologia-2017-2022/` redirige a
`www.economicoproductivo.gob.ec/...` (el host viejo presenta un
certificado TLS para el dominio nuevo, mismatch real). No es un solo
workbook como asumía el pase de la Quinta pasada — es un archivo corriente
de 76 XLSX reales (Ingresos y Gastos, Activos y Pasivos, BLL, Financiamiento
SPNF), publicaciones 2025-01 a 2026-09, metodología GFSM. Se agregó también
SENAE (`www.aduana.gob.ec/de-interes/tributos-recaudados/` — sin `www` no
resuelve): 60 archivos confirmados, sin cambios desde el pase anterior
(2012-2021, ADVALOREM/FODINFA/IVA/ICE/OTROS TRIBUTOS/TOTALES) — incluido
pese a estar desactualizado porque es la única fuente con desglose por
tipo de gravamen. Ambos expuestos vía `search_mef_fiscal(fuente="mef"|"senae")`
(`helpers/mef_fiscal_client.py`). Ojo con el alcance:
"Arancelarios"/"ADVALOREM" son solo el arancel, más chico que la
"recaudación aduanera" total que cita la prensa.

### MINEDEC — registro histórico de matrícula resuelto

`educacion.gob.ec/datos-abiertos-minedec/` (WordPress/Elementor, no CKAN)
expone 5 archivos reales, no los 2 implicados por el patrón de nombre
asumido antes: dos registros XLSX grandes
(`...2009-202X-Inicio.xlsx` ~139 MB — "202X" es un placeholder literal en
el nombre real, no un año — y `...2009-2024-Fin.xlsx` ~31 MB), un metadato
por cada uno y un diccionario de datos compartido, todos con
`Last-Modified` 2026-04/05 — vigente. El archivo de metadato "Fin" tiene
dos inconsistencias reales en su propio nombre (dice "MINEDUC" en vez de
"MINEDEC", y el rango de años está truncado). Distinto de la cobertura
CKAN ya existente de SENESCYT/educación superior. Construido como
`search_minedec_matricula` (`helpers/minedec_client.py`).

### Ministerio del Trabajo — Boletín Estadístico Anual, corrección al diagnóstico de "timeout"

El diagnóstico previo de "timeout" era impreciso: la página índice
(`trabajo.gob.ec/direccion-de-investigacion-y-estudios-laborales/`) viola
HTTP/1.1 con cabeceras `Transfer-Encoding` duplicadas (httpx/h11 la
rechaza correctamente por seguridad; `curl` la tolera) — un bug real del
WAF del origen (Citrix NetScaler), no un timeout. El dominio raíz
`trabajo.gob.ec` además falla por certificado (`*.trabajo.gob.ec` no cubre
el apex; usar `www.`). Con la página en vivo inutilizable, un snapshot de
Wayback Machine de enero 2024 (accesible esta pasada) reveló una tercera
edición (2021) y reconfirmó el nombre exacto de 2020 — las tres
(2020/2021/2022) reverificadas en vivo hoy. La página índice actual solo
enlaza ya la edición 2022, aunque 2020/2021 siguen descargables. No se
halló ninguna edición 2023-2025 pese a búsqueda en la API REST del propio
sitio y variantes de nombre de archivo plausibles — cobertura marcada
explícitamente como incompleta (3 ediciones, no la serie completa).
Construido como `search_trabajo_boletin_anual`
(`helpers/trabajo_boletin_anual_client.py`, lista fija sin scraping en
vivo).

### MIES/infoMIES — correcciones a "bases mensuales" y nueva serie de boletines zonales consolidados

"Bases mensuales" solo aplica al año en curso — todo año cerrado
(2019-2025) tiene un único archivo (diciembre), no 12, confirmado
reverificando en vivo cada año de ambas series (Aseguramiento No
Contributivo, Usuarios del SIIMIES). Se encontró además una serie nueva no
vista antes, "Reporte Boletines Zonales"
(`reportes-boletines-zonales-{año}`), un XLSX consolidado por año,
2021-2026, **aún actualizándose** (a diferencia de los boletines zonales
por zona, descontinuados desde 2021 y confirmados `.rar` vía HEAD). La URL
real de los boletines zonales por zona difiere de la adivinada en el pase
anterior. Construido como `search_infomies_bases_mensuales`/
`search_infomies_boletines_zonales` (`helpers/infomies_client.py`).

### Salarios mínimos sectoriales — veredicto "débil" de la Octava pasada revertido

El hallazgo nuevo: `trabajo.gob.ec/biblioteca/` (a diferencia de
`/salario-basico/` y `/tablas-sectoriales/`, que siguen sin responder) sí
carga — una página estática de ~2.3 MB con toda la biblioteca legal del
ministerio, cada documento real con un enlace estable
`download.php?id=<N>`, lo que sí permite enumerar por texto del título.
Confirmado en vivo: una entrada por año 2020-2025 (la mayoría con
XLS/XLSX y PDF del anexo firmado), nada antes de 2020, y sin tabla 2026 —
el Acuerdo MDT-2025-195 (2025-12-15) solo fijó el SBU en USD 482, la tabla
sectorial de 2025 sigue vigente por inacción según prensa (El Universo, El
Diario). Construido como `search_salarios_sectoriales`
(`helpers/salarios_sectoriales_client.py`).

---

## Infraestructura operativa

### Smoke test diario end-to-end (`.github/workflows/smoke.yml`, construido 2026-08-31)

`.github/workflows/smoke.yml` ejecuta diariamente `scripts/smoke_e2e.py`
(~39 de 68 tools cubiertos, antes 13, más 3 cadenas dinámicas list→get que
descubren un ID real en vivo para SUT/Superbancos/IG-EPN en vez de fijar
uno que pueda quedar obsoleto) contra un servidor recién levantado,
separado de `ci.yml` (que solo corre tests unitarios con HTTP mockeado en
cada push). GitHub avisa por correo a quienes ven el repo cuando una
ejecución programada falla — sin infraestructura de alertas nueva. Desde
2026-08-31 reintenta fuentes externas conocidas y distingue `degraded`
(CKAN con bloqueo regional o TLS de CENACE) de un fallo duro del servidor;
el resumen de Actions muestra las fuentes afectadas. Pendiente: alertas
específicas de cambio de esquema.

### `helpers/tls.py` — fallback "OS trust store" reemplazado por CA intermedia embebida (2026-09-02)

El smoke test diario falló en vivo (`get_cenace_tablero`, ejecución del
2026-09-02T13:38 en GitHub Actions) con `CERTIFICATE_VERIFY_FAILED`.
Diagnóstico con `openssl s_client`: `cenace.gob.ec`/`censoecuador.gob.ec`
(Sectigo "Public Server Authentication CA DV R36") y `superbancos.gob.ec`
(mismo emisor, variante "OV R36") nunca envían su CA intermedia en el
handshake — un error real de configuración del servidor, no un
certificado roto. El fallback anterior (`ssl.create_default_context()` sin
`cafile`, "OS trust store") funcionaba en una máquina de desarrollo
(Windows/macOS completan la cadena automáticamente vía la extensión AIA)
pero fallaba igual en un runner Linux limpio de GitHub Actions, que no
hace ese fetch. Corregido: las dos CAs intermedias (confirmado que ambas
encadenan a la misma raíz ya confiable en certifi, "Sectigo Public Server
Authentication Root R46") se descargaron y se embebieron en
`helpers/certs/sectigo_public_server_auth_intermediates.pem`;
`os_trust_context()` ahora construye el contexto desde `certifi.where()` +
ese bundle, determinista en cualquier plataforma. Verificado en vivo
contra los tres hosts tras el cambio. `certifi` pasó a dependencia
explícita (antes solo transitiva vía `httpx`).

---

## Decimoquinta pasada — `sisdatbi.arconel.gob.ec` confirmado login-gated, CELEC EP evaluado y descartado

**Pedido de Daniel 2026-08-30/2026-09-04:** revisitar los dos ítems abiertos
del sector eléctrico marcados "sin profundizar" en la Octava pasada.

### `sisdatbi.arconel.gob.ec` — confirmado con VPN, sigue descartado

Desde la red normal de este entorno, el host da **timeout TCP puro** en los
puertos 80 y 443 (`curl` exit 28, sin handshake TLS, sin respuesta HTTP) —
parecía caído o renombrado. Con VPN activada (2026-09-04) el host responde
de inmediato: **es un bloqueo geográfico/por rango de IP del lado del
servidor, no una caída real ni un dominio movido.** `arconel.gob.ec/
estadistica-del-sector-electrico/` sigue enlazando `sisdatbi.arconel.gob.ec`
como "SisdatBI" bajo "Consultas de Infraestructura y Transacciones", junto a
`reportes.arconel.gob.ec` (ya descifrado, ítem separado) bajo "Bases de
datos" — confirma que es el mismo enlace vigente, no un dominio obsoleto.

Con VPN: HTTP responde 301 a HTTPS; HTTPS sirve `<title>SISDAT - BI</title>`,
`<body id="login">`, plantilla AdminLTE, con un único `<form
class="form-signin">` que pide solo un campo `<input type="password"
name="txtupass">` (sin campo de usuario visible, sin rol de invitado, sin
iframe/embed público en el HTML servido). Es una aplicación PHP propia con
login obligatorio de punta a punta, no un dashboard tipo Power BI con modo
`reportEmbed` público. **Confirmado, no solo sospechado: descartar
definitivamente**, sin contenido alcanzable sin credenciales.

### CELEC EP — transparencia/rendición de cuentas evaluado, no se recomienda construir

Las páginas genéricas de transparencia (`celec.gob.ec/lotaip/` y los
reportes de gestión/financieros/plan-anual a nivel corporativo) son solo
shells de navegación con 1-5 links cada una. Las páginas sector-específicas
("Balance Energético Nacional", "Plan Maestro de Electricidad") tienen 1-2
PDFs estáticos, aparentemente los mismos documentos que CENACE Biblioteca ya
expone (Plan Maestro de Electricidad 2023-2032 ya catalogado ahí, ver
Octava pasada) — probable duplicado, no contenido nuevo.

El contenido real y sustancial vive en las páginas LOTAIP **por unidad de
negocio** (13 unidades: celecsur, cocacodo, electroguayas, hidroagoyan,
gensur, hidroazogues, hidronacion, hidrotoapi, termoesmeraldas,
termogasmachala, termomanabi, termopichincha, transelectric), cada una con
subpáginas por año. Confirmado en vivo: `celec.gob.ec/celecsur/lotaip/
transparencia-2023/` sola tiene 227 links reales a archivos XLS/XLSX/PDF.
Pero sigue la estructura literal LOTAIP estándar (organigramas, escalas
salariales, contratos, auditorías, presupuestos) — la misma que publica
cualquier institución pública ecuatoriana bajo la Ley Orgánica de
Transparencia y Acceso a la Información Pública, no información específica
del sector eléctrico. La cobertura es además inconsistente entre unidades
(`transelectric/lotaip/` solo tenía 1 link vs. 227 de celecsur).

**Recomendación: no construir.** Un scraper aquí sería de alcance similar a
SGR Biblioteca (13 unidades × ~6 años × ~20 literales) pero catalogando
cumplimiento administrativo genérico, no datos del sector eléctrico —
inconsistente con el criterio del proyecto de integrar solo fuentes que
aportan detalle sectorial real, no repetir filings de cumplimiento LOTAIP
que ya existen en cualquier institución.

---

## Decimosexta pasada — otras instancias CKAN municipales, geoportales de "Municipios Abiertos"

**Pedido de Daniel 2026-09-04:** buscar otros portales CKAN ecuatorianos más
allá de `datosabiertos.gob.ec` (nacional) y `cuencaendatos.cuenca.gob.ec`
(municipal, ya integrado como `source="cuenca"`).

### `datosabiertos.latacunga.gob.ec` — "Data Mashca", CKAN real confirmado

Encontrado vía búsqueda web ("CKAN Ecuador datos abiertos municipio").
Confirmado en vivo con la API estándar de CKAN
(`/api/3/action/package_list`): **15 datasets** — atenciones médicas
(incluida la del Patronato), catastro predial rural/urbano, adopción y
esterilización de mascotas 2025, emprendimientos en ferias, graduados del
CIEDES, inventario de establecimientos turísticos, ordenanzas vigentes
(marzo 2026), puntos wifi gratuitos, rutas de recolección de desechos,
sitios patrimoniales arquitectónicos, sitios seguros de evacuación. Mismo
patrón exacto que Cuenca. **Construido el mismo día**: tercera entrada en
`helpers/ckan_client._SOURCES` (`source="latacunga"`) más las URLs
correspondientes en `helpers/env_config.py` — ningún cliente nuevo, los
tools genéricos (`search_datasets`, `list_dataset_resources`,
`preview_resource_data`, etc.) ya soportaban múltiples fuentes CKAN vía el
parámetro `source`, así que solo hizo falta extender el diccionario de
fuentes y las 13 docstrings que enumeran los valores válidos de `source`.
Verificado en vivo extremo a extremo (`search_datasets(query="catastro",
source="latacunga")` → 3 resultados reales).

### Municipios que NO tienen CKAN en el patrón `datosabiertos.<ciudad>.gob.ec`

Probado en vivo (`curl` contra `/api/3/action/package_list`, timeout 10s):
Riobamba, Portoviejo, Ambato, Guayaquil, Loja, Ibarra, Machala,
Esmeraldas — los ocho dieron timeout de conexión (sin servidor en ese
subdominio), no un error HTTP. No se puede descartar que tengan un CKAN
en otra URL, pero no siguen el patrón de Cuenca/Latacunga.

### `municipiosabiertos.gob.ec` — directorio de "buenas prácticas" de gobierno abierto municipal

Sitio WordPress (Fundación Datalat + AME + FCD + apoyo USAID/NED, parte
del 2do Plan de Acción de Gobierno Abierto Ecuador). Expone un custom post
type `buenas-practicas` vía su API REST
(`/wp-json/wp/v2/buenas-practicas?per_page=100`, confirmado `X-WP-Total:
20`, una sola página) — catálogo completo de 20 iniciativas municipales de
gobierno abierto/datos abiertos, útil como directorio para futuras pasadas
en vez de tener que descubrir cada portal por separado. Ninguna de las
entradas trae un link directo al portal en el HTML (`href` ausente en casi
todos los posts) — el nombre de cada práctica hay que resolverlo a mano a
una URL real. Relevantes, pero **ninguno es CKAN** — son geoportales
(GeoServer/ArcGIS, mismo patrón ya usado para INAMHI/SIPA) o páginas
WordPress descriptivas sin catálogo real detrás:

- **Geoportal Quito** — geovisualizador + descargas + ráster + mapoteca,
  cobertura política-administrativa/ambiente/riesgos/movilidad/turismo/
  cultura. `gobiernoabierto.quito.gob.ec` (el portal "Gobierno Abierto
  Quito" enlazado desde el directorio) es WordPress puro, sin catálogo
  CKAN ni API propia — solo páginas descriptivas del modelo de gobierno
  abierto y un enlace de salida al geoportal real. Quito declara haber
  tenido "la primera plataforma de datos abiertos del país" en 2014, pero
  no se encontró un catálogo vivo en la URL esperada
  (`datosabiertos.quito.gob.ec`/`datos.quito.gob.ec`: ambas sin DNS) —
  posible plataforma descontinuada o migrada a otra URL no descubierta
  todavía.
- **Geoportal Riobamba**, **Fénix Geoportal** (Portoviejo, ligado a la
  Ordenanza Plan Portoviejo 2035), **Geoportal Servicios Virtuales**
  (Ambato — catastro predial, POT/PUGS, contenedores, rutas de buses,
  gestión de riesgos, obras públicas) — mismo patrón: visor geoespacial
  municipal, sin más detalle de URL confirmado en esta pasada.
- **Visor georeferenciado de obras públicas** — sin institución identificada
  en el título, contenido describe búsqueda por zona/parroquia/barrio/
  estado de obra.
- Cuatro entradas de "Gobierno Abierto"/"Portal de Gobierno Abierto" (Quito
  x2, Riobamba, Cuenca) son solo páginas institucionales sobre el modelo de
  gestión (ordenanzas, comités, planes de acción), no fuentes de datos.

**Conclusión:** el único hallazgo CKAN nuevo y accionable de esta pasada es
Latacunga. Los geoportales municipales (Quito/Riobamba/Portoviejo/Ambato)
son candidatos reales pero de un tipo distinto (WMS/WFS, no CKAN) — cada
uno necesitaría su propia pasada de investigación (confirmar URL exacta del
GeoServer/ArcGIS REST, capas disponibles) antes de decidir si vale la pena
construirlos, siguiendo el mismo patrón que `helpers/inamhi_client.py`/
`helpers/sipa_geoportal_client.py`.

---

## Decimoséptima pasada — soporte de lectura `.xlsb`

**Pedido de Daniel 2026-09-04:** cerrar el pendiente técnico anotado en la
Séptima pasada — `.xlsb` (Excel Binary Workbook) no estaba soportado por
`helpers/csv_reader.py`.

**Construido:** `preview_xlsb()` (vía `pyxlsb`), siguiendo el mismo patrón
que `preview_xls`. Verificado en vivo extremo a extremo contra el archivo
real que motivó el pendiente
(`registrocivil.gob.ec/wp-content/uploads/downloads/2025/05/
Defunciones_Generales_act_11_MAY_2025.xlsb`, 9.3 MB, descargado y parseado
completo fuera del límite del preview para confirmar la lectura): hoja
única `DEFUNCIONES`, encabezados reales (`ZONA`, `PROVINCIA`, `CANTÓN`,
`PARROQUIA`, `FECHA DEFUNCIÓN`, `MES`, `DÍA`, ...), primera fila de datos
real (`ZONA 8`, `GUAYAS`, `PEDRO CARBO`, ...). Fechas llegan como número de
serie de Excel crudo (44114.0), sin convertir — mismo comportamiento que
`preview_xls` ya tiene para fechas, no una regresión nueva.

**Hallazgo real, no anticipado en la nota original:** `.xlsb` es en
realidad un contenedor ZIP (registros BIFF12 en vez de XML, pero mismo
formato de contenedor que XLSX) — así que hereda exactamente el mismo modo
de falla que un `.zip` truncado: el índice central del ZIP vive al final
del archivo, así que una descarga cortada en el límite de 5 MB no puede
abrirse en absoluto (`zipfile.BadZipFile: File is not a zip file`),
confirmado en vivo recortando el archivo real de 9.3 MB a 5 MB. Se agregó
el mismo chequeo de truncamiento *antes* de intentar parsear que ya existe
para `.zip` (`preview_zip`), con el mismo mensaje accionable.

**Resuelto el mismo día (segunda parte del pedido):** el dataset de
defunciones que motivó todo el pendiente seguía sin poder previsualizarse
—9.3 MB superaba el límite de descarga de 5 MB, que hasta ahora era único
para todo el proyecto. Como `.xlsx`/`.xlsb`/`.ods` son los tres contenedores
ZIP del proyecto (índice central al final del archivo), truncar su
descarga no es una degradación útil como en un CSV — es una falla total
garantizada. Se agregó un parámetro `max_bytes` explícito a
`download_bytes()`/`_download()` (por defecto sigue en `MAX_DOWNLOAD_BYTES`,
5 MB, para todo lo demás) y los tres previsualizadores de contenedor ZIP
ahora piden `_MAX_DECOMPRESSED_BYTES` (20 MB — el mismo techo que ya usaba
`_gunzip_capped` para límite de descompresión, reutilizado como techo de
descarga en vez de inventar un número nuevo). **Verificado en vivo
extremo a extremo contra el archivo real de 9.3 MB**: ahora se
previsualiza con datos reales (`DEFUNCIONES`, encabezados y primera fila
reales, 20 filas devueltas). `download_resource` sigue siendo la vía para
bajar el archivo completo si hiciera falta más de una previsualización.

Wired en los tres puntos de despliegue por formato que existen en el
proyecto (`tools/preview_resource_data.py`, `tools/investigate_dataset.py`,
`tools/detect_series_pattern.py`) — cada uno mantiene su propio dict de
despacho por `kind`. De paso se encontró que `detect_series_pattern.py`
nunca tuvo `ODS` en su propio dispatch (aunque `classify_resource_format`
sí lo reconoce) — un `KeyError` crudo pendiente desde antes, no introducido
en esta pasada; se corrigió con el mismo guard defensivo que ahora protege
cualquier formato reconocido-pero-no-despachado, en vez de agregar soporte
completo de ODS a ese archivo específico (fuera de alcance de este
pendiente).

---

## Decimoctava pasada — LDLE agregado a INEC, SRI Saiku removido (2026-09-05)

**LDLE.** Pedido de Daniel: investigar varias siglas de fuentes nuevas
(CEAACES/CES cierre y planes de contingencia, SNIESE, RAS, LDLE, y una
quinta pedida como "acess registration" que resultó ser el registro
sanitario de ARCSA). De las cinco:

- **RAS** = "Recursos y Actividades de Salud" de INEC — ya cubierto sin
  código nuevo: `search_inec_estadisticas(query="salud")` ya lo lista y
  `get_inec_estadistica_files` ya devuelve sus 15 archivos reales
  (SPSS/R/XLSX/ZIP, metodología, formulario).
- **LDLE** ("Laboratorio de Dinámica Laboral y Empresarial", INEC+IESS,
  `ecuadorencifras.gob.ec/laboratorio-de-dinamica-laboral-y-empresarial/`)
  **no** aparecía en `search_inec_estadisticas` (0 resultados para
  "laboratorio"/"dinamica") pese a que `get_inec_estadistica_files` ya
  parseaba su página correctamente al recibir la URL directa — el gap era
  puramente de descubrimiento (no está linkeada desde ninguno de los dos
  menús semilla de `_SEED_PAGE_URLS`), no de parsing. Agregada a
  `_EXTRA_TOPICS` en `helpers/inec_client.py`, mismo patrón que el
  Geoportal DPA ya existente ahí. El total de temas pasa de ~90 a ~91.
- **SNIESE** — sin dataset masivo propio (es un registro interno). El
  contenido real es `educacion.gob.ec/edusuperior/biblioteca/` (1,259
  documentos WordPress `download-monitor`, ya documentado en la sección
  SENESCYT/MINEDEC de este archivo). *Actualización 2026-10-21:* la
  Biblioteca se construyó días después como
  `list_archivo_secciones`/`get_archivo_seccion(fuente="senescyt")`, y lo
  que SNIESE publica como datos es el dataset CKAN
  `base-de-datos-de-oferta-academica-de-ies` (organización SENESCYT). Una
  búsqueda CKAN por "SNIESE" daba 0 resultados porque el nombre no aparece
  en los metadatos; `helpers/acronyms.py` ahora expande "sniese" a los
  términos de ese dataset.
- **CEAACES/CES cierre y contingencia** — resuelto a
  `ces.gob.ec/lotaip/AAAA/Mes/...` (resoluciones RPC-SO-XX-No.XXX,
  patrón LOTAIP-por-categoría-legal ya visto en IESS/Contraloría); queda
  pendiente.
- **"acess registration"** = registro sanitario de ARCSA. Confirmado en
  vivo: `controlsanitario.gob.ec/base-de-datos/` responde 200 (el ROADMAP
  lo tenía marcado "caído" desde la Décima pasada) — la falla anterior era
  un `curl`/`httpx` sin User-Agent identificable, no una caída real del
  dominio: con `helpers.user_agent.USER_AGENT` responde 200 sin problema.
  **Construido el mismo día:** `helpers/arcsa_client.py` +
  `list_arcsa_categorias`/`get_arcsa_categoria_archivos`, reutilizando
  literalmente la misma lógica de parsing que
  `helpers/sgr_publicaciones_client.py`'s Biblioteca (`ul-downloads`/
  `li-gray1`/`download-monitor`, confirmado byte a byte que es el mismo
  plugin WordPress) — solo cambia el dominio verificado
  (`controlsanitario.gob.ec`). Confirmado en vivo contra la página real:
  27 categorías top-level, 77 archivos, 9 sub-categorías anidadas un nivel
  (la mayoría por año, ej. "Inspecciones en Establecimientos
  Farmacéuticos Controlados" > 2016-2023), 2 categorías vacías (0
  archivos, listadas igual por ser parte genuina de la estructura de la
  página). Un nombre de categoría se reproduce tal cual viene en el HTML
  aunque parezca un typo: "+NotiAlertas - Farmacovigilancia" trae un "+"
  literal en el texto, aparte del ícono "+" que antecede a toda categoría
  — confirmado leyendo el markup crudo, no es un artefacto del parser.

**SRI Saiku removido.** Pedido de Daniel: reverificar en vivo el pendiente
de la Décima pasada ("falta verificación contra el endpoint vivo"). Falló
de forma consistente (2 intentos con horas de diferencia) desde **tres**
entornos independientes: el servidor MCP desplegado
(`list_sri_saiku_cubes` → "Server disconnected without sending a
response"), `curl` local contra `srienlinea.sri.gob.ec/saiku/rest/saiku/
session` (`schannel: server closed abruptly`), y navegación de browser
real contra el dominio raíz `srienlinea.sri.gob.ec/` (denegada/fallida).
No es el gap de conectividad puntual que se sospechaba antes — el dominio
completo parece inalcanzable en este momento, no solo la ruta de Saiku.
Por indicación explícita de Daniel ("try again, then if not, remove"), se
removieron `helpers/sri_saiku_client.py`, los tres tools
(`list_sri_saiku_cubes`, `describe_sri_saiku_cube`,
`query_sri_saiku_aggregate`), su registro en `tools/__init__.py`, sus
menciones en `resources/catalog.py`/`tools/list_capabilities.py`/
`docs/TOOLS.md`, y se actualizó el conteo de tools (103→100 en el perfil
público; 105→102 si se cuentan las 2 de mantenimiento) en
`docs/MCP_ARCHITECTURE.md` (con nota fechada en vez de reescribir los
conteos históricos de esa página — el mismo estilo que usa esa página
para todo el historial). Si el dominio vuelve a
responder más adelante, reconstruir desde este mismo punto — la lógica de
sesión anónima/discovery/query ya estaba resuelta, el bloqueo es
puramente de alcanzabilidad de red.

**Nota (2026-10-18):** el dominio volvió a responder. La re-verificación en
vivo de hoy —incluida la razón por la que el cliente removido no habría
funcionado aunque hubiera red— está en § SRI Saiku re-verificado, más abajo,
que cierra con la decisión de **no** reconstruir las tools.

## Decimonovena pasada — CNE reevaluado, WAF caracterizado a fondo (2026-09-06)

Pedido explícito de Daniel del 2026-09-04 (registrado en el ROADMAP):
reevaluar si el bloqueo de Incapsula en `cne.gob.ec` aplica a todo el
dominio o solo al micrositio de resultados marcado en la Sexta pasada, y
si hay datasets alcanzables fuera de la zona bloqueada.

**El bloqueo es de todo el dominio, a nivel de challenge JS de Incapsula —
no de un micrositio ni de un simple filtro de User-Agent.** Confirmado con
tres clientes:

- `curl` (build de Windows/schannel de este entorno) falla el *handshake*
  TLS contra `cne.gob.ec` con `SEC_E_ILLEGAL_MESSAGE`/
  `CRYPT_E_NO_REVOCATION_CHECK` — pero el segundo error también aparece
  contra `google.com` y `datosabiertos.gob.ec`, así que es una limitación
  de este entorno con OCSP, no evidencia de bloqueo específico de CNE.
- `httpx` (Python, sin necesidad de TLS especial) sí conecta, y recibe
  consistentemente un 403 con el cuerpo característico de Incapsula
  (`<script src="/_Incapsula_Resource?...">` + iframe "Request
  unsuccessful. Incapsula incident ID: ...") — probado contra `/`,
  `/estadisticas/bases-de-datos/`, y directamente contra un enlace de
  descarga real (`/download/segunda-vuelta-2/?wpdmdl=57399`). Se repitió
  con un User-Agent de Chrome completo y headers `Accept`/
  `Accept-Language` realistas — sin diferencia, sigue siendo 403. Es un
  challenge JS que un cliente sin motor de JavaScript no puede resolver,
  no una verificación de cabecera.
- El navegador real (`mcp__Claude_Browser`, Chromium con JS) sí logra
  pasar el challenge — pero de forma inconsistente: la primera navegación
  a `cne.gob.ec` devolvió el mismo iframe de Incapsula ("Request
  unsuccessful") que ve `httpx`; una segunda navegación a una URL interna
  (`/estadisticas/bases-de-datos/`) cargó la página completa sin
  problema. Consistente con un WAF que puntúa por reputación de IP/sesión
  en vez de bloquear de forma binaria — no hay una URL "segura" fija.

**Contenido real confirmado detrás del challenge, vía navegador.** La
página `/estadisticas/bases-de-datos/` es un WordPress con el plugin WP
Download Manager (WPDM), con un acordeón de un nivel superior por proceso
electoral (Elecciones Generales 2025, Referéndum 2024, ... hasta
Elecciones Generales 2002 — 19 procesos listados). Cada proceso es a su
vez una categoría WPDM con subcategorías; para "Elecciones Generales
2025" las subcategorías son Diccionarios, Organizaciones Políticas,
Registro Electoral y Resultados, y "Resultados" lista archivos reales
descargables (ej. "Segunda Vuelta", 703.80 KB, con contador de
1,245 descargas).

**El acordeón está roto para cualquier visitante, no solo para scraping —
hallazgo colateral.** El sitio se queda en "Loading…" indefinidamente
porque el propio parche JS de CNE (comentario inline "CNE WPDM FIX
v1.0.2") que dispara la carga AJAX solo se activa si la URL contiene
`/informacion-publica-lotaip` o `/secretaria/orden-del-dia`, o si el DOM
tiene los selectores `.accordion-groups .accord-handle`/
`.w3eden .accord-handle` — ninguna de esas condiciones se cumple en
`/estadisticas/bases-de-datos/`, así que el fix nunca corre ahí. El
endpoint WPDM nativo que ese parche llama sí funciona igual reproducido a
mano, sin el fix:

```
GET https://www.cne.gob.ec/?wpdmactask=listsub&orderby=date&order=DESC
    &acccount=1&sac=default&linktpl=link-template-default-wdc&showsub=1
    &__wpdmacn=<nonce>&parent=<id_categoria_wpdm>
```

El `<nonce>` (`__wpdmacn`) se extrae de un `<script>` inline de la página
ya cargada (patrón `__wpdmacn=([a-zA-Z0-9]+)`); `parent` es el `rel` del
enlace del acordeón (ej. `8325` para "Elecciones Generales 2025", que a su
vez devuelve subcategorías con sus propios `rel` como `8329` para
"Resultados"). Esta llamada solo se pudo ejecutar dentro de la sesión del
navegador real (mismo origen, cookies de Incapsula ya resueltas) — no se
probó ni se espera que funcione contra `httpx` sin pasar antes el
challenge.

**Veredicto: sigue fuera de alcance para un backend Python puro.** El
403/challenge de Incapsula cubre el dominio completo, incluyendo el
enlace de descarga final, no solo el HTML de listado — confirmado que
`httpx` recibe el mismo challenge contra `?wpdmdl=57399` directamente. Sin
un navegador real ejecutando JS (Playwright o similar) no hay forma de
obtener las cookies de sesión que el WAF exige, y este proyecto no tiene
esa dependencia en ningún otro helper (todos usan `httpx`, ver
`CONTRIBUTING.md`). Agregar Playwright solo para CNE es una dependencia pesada
y nueva para el proyecto — decisión pendiente de Daniel antes de
construir `helpers/cne_client.py`. Si se decide seguir, la estructura de
datos (procesos electorales 2002-2025 × subcategorías × archivos WPDM) y
el endpoint `wpdmactask=listsub` ya están mapeados en esta pasada, listos
para reutilizar.

## Vigésima pasada — `reportes.arconel.gob.ec` mapeado a nivel de protocolo, pendiente construir (2026-09-06)

Pedido de Daniel: avanzar el sector eléctrico, específicamente
`reportes.arconel.gob.ec` (marcado "descifrado, falta construir" desde la
Séptima pasada). Esta pasada fue solo de reconocimiento en vivo (browser
real, instrumentando `XMLHttpRequest.prototype.send` para capturar el
payload exacto de cada postback) — **no se escribió código todavía**, por
decisión explícita de Daniel al final de la pasada (ver "Decisión" al
final de esta sección).

**Flujo de sesión completo, confirmado byte a byte.** Es un ASP.NET
WebForms clásico con `ScriptManager`/`UpdatePanel` (MS AJAX, no JSF como
BIINEC/IG-EPN) más un control **Microsoft ReportViewer 11.0.3452.0**. Los
tres filtros (`ctl00$dpTipo`, `ctl00$dpAnio`, `ctl00$dpGrupoEmpresa`) y el
opcional `ctl00$dpMes` disparan `__doPostBack` en su `onchange`; cada uno
debe enviarse como un POST separado y secuencial a `https://reportes.
arconel.gob.ec/` (no hay atajo para fijar los cuatro de una sola vez) con
este cuerpo (URL-encoded):

```
ctl00$ScriptManager1=ctl00$UpdatePanel1|<campo_que_cambió>
ctl00$dpTipo=<texto exacto de la opción, ej. "Balance Energía">
ctl00$dpAnio=<año o "0">
ctl00$dpMes=<mes 1-12 o "0">
ctl00$dpGrupoEmpresa=<"0"|"1" Todos|"2" CNEL|"3" Empresas Eléctricas>
ctl00$txtObservacion=
ctl00$contenidoCentro$ReportViewer1$ctl03$ctl00=
ctl00$contenidoCentro$ReportViewer1$ctl03$ctl01=
ctl00$contenidoCentro$ReportViewer1$ctl10=
ctl00$contenidoCentro$ReportViewer1$ctl11=standards
ctl00$contenidoCentro$ReportViewer1$AsyncWait$HiddenCancelField=False
ctl00$contenidoCentro$ReportViewer1$ToggleParam$store=
ctl00$contenidoCentro$ReportViewer1$ToggleParam$collapse=false
ctl00$contenidoCentro$ReportViewer1$ctl08$ClientClickedId=
ctl00$contenidoCentro$ReportViewer1$ctl07$store=
ctl00$contenidoCentro$ReportViewer1$ctl07$collapse=false
ctl00$contenidoCentro$ReportViewer1$ctl09$VisibilityState$ctl00=None
ctl00$contenidoCentro$ReportViewer1$ctl09$ScrollPosition=
ctl00$contenidoCentro$ReportViewer1$ctl09$ReportControl$ctl02=
ctl00$contenidoCentro$ReportViewer1$ctl09$ReportControl$ctl03=
ctl00$contenidoCentro$ReportViewer1$ctl09$ReportControl$ctl04=100
__EVENTTARGET=ctl00$<campo_que_cambió>
__EVENTARGUMENT=
__LASTFOCUS=
__VIEWSTATE=<del paso anterior>
__VIEWSTATEGENERATOR=<constante de la sesión>
__EVENTVALIDATION=<del paso anterior>
__ASYNCPOST=true
```

Todos los campos deben reenviarse en cada POST (incluido `ctl00$dpMes`
aunque esté `disabled` — el control ReportViewer arma el body iterando
`form.elements` a mano, no vía `FormData` del navegador, así que sí lo
incluye incluso deshabilitado). El GET inicial a `/` siembra
`__VIEWSTATE`/`__VIEWSTATEGENERATOR`/`__EVENTVALIDATION` desde atributos
`value="..."` normales en el HTML; de ahí en adelante **cada respuesta
llega en el formato "delta" de MS AJAX**, no HTML de página completa:
bloques `<largoEnBytes>|<tipo>|<id>|<contenido>|` concatenados sin
separador fijo entre bloques (el largo es el delimitador real, no buscar
un cierre). Los bloques `hiddenField` traen como `id` el nombre exacto del
campo (`__VIEWSTATE`, `__EVENTVALIDATION`, etc.) y como contenido su valor
nuevo — alcanza con parsear estos bloques genéricamente para tener todo lo
necesario para el siguiente POST, sin tocar HTML para eso. Confirmado
parseable sin `BeautifulSoup`/`lxml` (que este proyecto no usa en ningún
helper, ver `igepn_informes_client.py`) con un parser de bloques por
longitud, no regex sobre el HTML.

**`dpMes` cambia de habilitado/deshabilitado según el tipo de reporte,
confirmado en vivo con dos casos reales:** deshabilitado para "Balance
Energía" (reporte ya anual/mensual embebido en la tabla vía columna "Mes",
no filtrable), habilitado para "Medidores Catastro". Un cliente tiene que
detectar esto leyendo el HTML del `UpdatePanel1` devuelto tras el postback
de `dpTipo` (buscar `disabled="disabled"` junto a `id="dpMes"`), no
asumirlo fijo por nombre de reporte.

**"Generar Reporte" es un botón `type="submit"` normal, sin `onclick`**
— dispara el mismo tipo de postback delta (sin `__EVENTTARGET`, en cambio
se incluye `ctl00$contenidoCentro$brtGenerar=Generar Reporte` en el body).
La respuesta a este POST trae varios bloques `updatePanel` a la vez,
incluido uno enorme (`ctl00_contenidoCentro_ReportViewer1_ctl09_
ReportArea`, ~220 KB en la prueba real) con la tabla del reporte ya
renderizada como HTML por el motor SSRS del lado servidor.

**La tabla real está enterrada bajo envoltorios 1×1, no es el primer
`<table>` del fragmento.** Estructura confirmada navegando el DOM real:
`table > tr > td > table` (envoltorio, 1 fila×1 celda) → recién en el
segundo nivel aparece la grilla real (50 filas × 37 celdas en la prueba de
"Balance Energía" 2023/Todos). La primera fila de la grilla real es un
separador vacío (todas las celdas ""), la segunda es el encabezado real
("Id Empresa", "Empresa", "Tipo Empresa", "Año", "Id Mes", "Mes", más ~30
columnas de energía/pérdidas), y de ahí en adelante los datos (ej. fila
real: `E.E. Ambato, Distribuidora, 2023, 1, Ene, 64769,242139, ...`). Los
valores numéricos usan coma decimal sin separador de miles (ej.
`5,1664676821650855`), igual que el resto de fuentes ecuatorianas ya
documentadas. Este anidamiento se puede recorrer de forma genérica sin
`BeautifulSoup`: extraer bloques de nivel superior de una etiqueta dada
(contando apertura/cierre de esa misma etiqueta, ignorando qué hay
adentro) y bajar un nivel mientras la fila tope tenga exactamente 1 celda
y esa celda tenga exactamente 1 tabla anidada adentro — el mismo truco
sirve para cualquier tipo de reporte, no es específico de "Balance
Energía".

**Hallazgo nuevo que la Séptima pasada no había marcado: el reporte está
paginado (SSRS ReportViewer, "página X de Y"), no todo llega en una sola
respuesta.** Confirmado en vivo: "Balance Energía" 2023/Todos mostró
"de 2 ?" páginas (el "?" es el propio ReportViewer indicando que todavía
no terminó de contar el total exacto). Pasar de página es otro postback
del mismo tipo, con un botón `<input type="image" name="ctl00$
contenidoCentro$ReportViewer1$ctl05$ctl00$Next$ctl00$ctl01">` (necesita
sufijos `.x`/`.y` como cualquier image-submit de ASP.NET) — mismo
mecanismo que "Generar Reporte", nada nuevo que aprender ahí. **Lo que
falta confirmar en vivo antes de construir:** el criterio de "última
página" (¿el botón Next aparece `disabled` en el HTML cuando ya no hay
más, o hay que comparar el número de página actual contra `TotalPages`
sabiendo que ese total puede llegar como "N ?" -- incierto -- en vez de un
número cerrado?). Sin esto confirmado, un cliente corre el riesgo real de
cortar el reporte a la mitad sin avisar, o de loopear de más; cualquier
implementación futura debe resolver esto primero, no asumirlo.

**Decisión de Daniel al cierre de esta pasada: documentar el mecanismo,
no construir el helper todavía.** Se ofrecieron tres alcances (build
completo con paginación, MVP de una sola página con límite documentado, o
solo documentar) y se eligió la tercera. Queda como el próximo paso
natural para `helpers/arconel_reportes_client.py`: toda la mecánica de
sesión/postback/delta/anidamiento de tabla ya está resuelta y verificada
en vivo arriba; lo único pendiente de verificar antes de escribir código
es el criterio de fin de paginación.

---

## Vigésimo primera pasada — AIP Ecuador (eAIP público en IFIS3), y "movimientos por aeropuerto" descartado (2026-09-06)

Pedido de Daniel: seguir buscando fuentes más allá de la integración CKAN
del sector eléctrico recién cerrada. Se exploró el dominio ya integrado
`ais.aviacioncivil.gob.ec` (base de `helpers/aviacion_client.py`,
METAR/NOTAM/SIGMET) más allá de las tres secciones ya cubiertas.

**"Movimientos/vuelos por aeropuerto" (el ítem que estaba en el
roadmap como "sin explorar") — descartado, no existe como sección
pública.** El menú principal del IFIS solo expone Aeródromos,
NOTAM/METAR/SIGMET, Cámaras y AIP sin sesión; cualquier estadística de
movimientos/vuelos vive detrás de "Planes de vuelo" (`/fpl/*`), que
`aviacion_client.py` ya documenta como la única sección que exige login.
No hay una sección de estadísticas de tráfico aéreo separada y pública en
este dominio.

**Hallazgo real: `/ifis3/` es un eAIP completo, público, servido como
HTML server-rendered (no SPA, no login) — dominio de datos nuevo y
sustancial dentro de un host ya confiable.** Confirmado en vivo con
`curl --ssl-no-revoke` (el intento inicial vía navegador con `navigate`
directo a la URL falló porque `/ifis3/` enruta client-side desde la
página raíz, pero una petición HTTP directa a cualquier ruta interna
sirve HTML completo sin necesitar la sesión del navegador):

```
GET https://www.ais.aviacioncivil.gob.ec/ifis3/aip/AD%202%20SEQM   -> 200, 172 846 bytes
GET https://www.ais.aviacioncivil.gob.ec/ifis3/aip/GEN%204.1       -> 200, 137 988 bytes
```

Estructura confirmada, generada por un motor tipo MediaWiki (anclas
`#SEQM_AD_2.1_...`, tabla de contenidos automática): tres partes AIP
estándar OACI —

- **GEN** (generalidades): autoridades, entrada/tránsito/salida de
  aeronaves y pasajeros, tablas de códigos/abreviaturas/símbolos,
  servicios (AIS, cartas, ATS, comunicaciones, MET, búsqueda y
  salvamento), derechos por uso de aeródromos (GEN 4.1).
- **ENR** (en ruta): reglas de vuelo VFR/IFR, clasificación del espacio
  aéreo ATS, procedimientos de espera/aproximación/salida, rutas ATS
  (inferiores/superiores/RNAV), radioayudas, zonas prohibidas/
  restringidas/peligrosas.
- **AD** (aeródromos): una página **AD 2.x por cada aeródromo/helipuerto
  del país** (confirmados: SEGU Guayaquil, SELT Latacunga, SEMT Manta,
  SEQM Quito como internacionales; más ~15 aeródromos nacionales — SEJD
  Ahuano, SEAM Ambato, SEGS Baltra, SECA Catamayo, SECO Coca, SECU
  Cuenca, SEBZ Cumbaratza, SEII Isabela, SEMC Macas, SENL Nueva Loja,
  SERB Riobamba, SESA Salinas, SEST San Cristóbal, SESV San Vicente,
  entre otros).

**Cada página AD 2.x trae datos estructurados en tablas numeradas
(formato ICAO Anexo 15 estándar), no solo prosa** — confirmado en el
contenido real de SEQM: AD 2.1 (indicador de lugar), AD 2.2 (coordenadas
ARP en grados/min/seg, dirección/distancia desde la ciudad, elevación/
temperatura de referencia, ondulación geoidal, variación magnética con
tasa de cambio anual, administración/teléfonos/AFS del aeródromo, tipos
de tránsito IFR/VFR permitido), AD 2.3 (horas de funcionamiento por
dependencia: aduanas, sanidad, AIS, MET, ATS, combustible), y continúa
hasta ~AD 2.20+ (instalaciones de pasajeros, servicio de salvamento y
extinción de incendios/categoría RFF, remoción de obstáculos estacional,
plataforma/calles de rodaje, señales, obstáculos, datos meteorológicos
suministrados, características físicas de pista, distancias declaradas,
luces de aproximación/pista, ayudas radioeléctricas de navegación y
aterrizaje, reglamentación local de tránsito, procedimientos de
atenuación de ruido, procedimientos de vuelo, información suplementaria).
Esto es, en esencia, la ficha técnica completa y oficial de cada
aeródromo ecuatoriano — coordenadas, pista, frecuencias, tarifas, horas
de operación — en un solo lugar público.

Pestañas adicionales del mismo sistema, sin explorar en detalle esta
pasada: **AMDT** (registro de enmiendas AIP), **SUP** (suplementos AIP),
**AIC** (circulares de información aeronáutica) — probablemente PDFs
descargables por edición/fecha, complementarios al contenido HTML de
AIP/GEN/ENR/AD.

**Por qué no se construyó ya:** el AIP completo es grande (GEN+ENR+AD
decenas de subsecciones × ~20 aeródromos) y cada subsección tiene su
propio layout de tabla; conviene decidir alcance (¿todo el árbol, o solo
AD 2.x por aeródromo, que es la parte con mayor valor inmediato para un
caller tipo LLM?) antes de escribir el parser. Candidato fuerte para
`helpers/aip_client.py` + `tools/get_aip_aerodromo.py` (y opcionalmente
`search_aip`/`get_aip_seccion` genérico para GEN/ENR), reutilizando
`download_bytes` y el mismo patrón de limpieza HTML que
`aviacion_client.py` ya tiene. Nada bloqueante encontrado: sin login, sin
JS, sin WAF, mismo dominio ya en la allowlist operativa del proyecto.

---

## Vigésimo segunda pasada — BCE Cuentas Nacionales construido; mercado laboral y pobreza/desigualdad aclarados; verificación en vivo del archivo IEM frameset; revisiones de BCEData descartadas (2026-09-09)

**Pedido de Daniel:** "implementemos mercado laboral, pobreza y cuentas
nacionales completas" — los tres ítems que EMOE y coyuntura (Duodécima
pasada) había dejado pendientes. Investigación en vivo de los tres, no
solo lectura de HTML.

### Mercado laboral — ya cubierto, sin código nuevo

`search_indicadores_bce("mercado laboral")` devuelve 4 grupos reales bajo
"4.2 Precios, Salarios y Mercado Laboral" del propio catálogo BCEData:
id_grupo 64 (salario unificado sector privado), 65 (SBU nominal/real), 68
("Indicadores del mercado laboral nacional, urbano y rural") y 102
("Indicadores del mercado laboral ecuatoriano: Cuenca, Guayaquil, Quito,
Machala y Ambato"). Verificado en vivo: id_grupo 102 trae series
trimestrales 2020-IV a 2026-I (empleo global, empleo adecuado/pleno, empleo
no clasificado, por nivel nacional/urbano/rural y por ciudad) — datos reales
y ricos, no un stub. La nota de la Duodécima pasada ("sin página índice
encontrada para mercado laboral") era correcta pero incompleta: se refería
solo al sistema de páginas "-indice(s)" (`bce_indices_client.py`), no a
BCEData, que sí lo tiene y ya es accesible con las tools existentes. **No
hay gap real aquí** — se documenta para cerrar el ítem del roadmap, sin
tocar código.

### Pobreza y desigualdad — confirmado que no es BCE, ya cubierto vía INEC

`search_indicadores_bce("pobreza")` y `("desigualdad")` devuelven 0
resultados — confirmado en vivo que BCE no publica nada de esto (coherente
con el hallazgo de la Novena pasada: pobreza es responsabilidad de INEC en
el sistema estadístico ecuatoriano, no del BCE). La página estática de INEC
para "Pobreza" (`search_inec_estadisticas("pobreza")` →
`ecuadorencifras.gob.ec/pobreza2/`) está vacía (0 archivos) — mismo patrón
de página de tema desactualizada ya documentado para Empleo en la Novena
pasada. La fuente viva real es `search_inec_publicaciones("pobreza y
desigualdad")`: página landing vigente
(`pobreza-y-desigualdad-2/`, 2026-06-19) más una serie completa de
boletines anuales "Pobreza por Ingresos – Resultados" 2019-2025. **Ya
accesible con la tool genérica existente** — no se construyó nada nuevo,
solo se verificó y documenta la ruta real.

### BCE Cuentas Nacionales — construido: `search_bce_cuentas_nacionales`/`get_bce_cuentas_nacionales_archivo`

Investigación del sitemap de `contenido.bce.fin.ec` (mismo
`wp-sitemap-posts-page-1.xml` que usa `bce_indices_client.py`) encontró 18
páginas bajo el árbol "Cuentas Nacionales": anuales, trimestrales,
regionales, base fija 2007=100, matrices especiales, TOU/CEI/MEI
independientes, MIP, MCS, cuentas temáticas (bioeconomía), documentos
metodológicos e IMAEC.

**Por qué no encajan en el sistema de índices existente.** Un barrido
inicial ingenuo (`t.includes("bce-gi")` sobre dos páginas) sugería
falsamente que usaban el mismo widget `.bce-gi` que `bce_indices_client.py`
ya sabe leer — la señal real era solo que el plugin carga su CSS/JS en la
página (`bce-gi-public-css`/`bce-gi-public-js`), no que el widget esté
presente en el HTML. Un barrido correcto (regex sobre `class="bce-gi..."`,
ejecutado vía `httpx` desde dentro del proyecto — un script en `scripts/`
en vez de un archivo suelto en `/tmp`, porque `uv run python /tmp/archivo.py`
resulta en un entorno "script mode" distinto al del proyecto que rompe la
importación de `httpcore`/`h11` con un `AttributeError` en `inspect.signature`
no relacionado con el código en sí) confirmó **0 páginas de Cuentas
Nacionales usan `.bce-gi`** — cada una renderiza su propio widget bespoke,
con su propio prefijo de clases CSS (`cna-`/`cnr-`/`cnt-` para las
tabuladas por año/vintage, o simples `<a>` sueltos dentro de `.card-body`
para las de serie única como MEI/TOU/CEI/FBKF/MIP). No hay una convención
de CSS compartida entre ellas — confirmado inspeccionando doce páginas una
por una.

**Lo que sí generaliza:** cada descarga real es un `<a href="...">` que
apunta a `/documentos/.../archivo.{xlsx,xls,pdf,csv,zip,docx}`, sin
excepción, en las 18 páginas verificadas (desde 3 enlaces en las páginas
simples hasta 80 en el boletín trimestral). `_extract_archivos` en
`helpers/bce_cuentas_nacionales_client.py` parsea sobre ese hecho
estructural (extensión + prefijo de ruta), no sobre las clases CSS
específicas de cada página — así una sola función cubre las 18 páginas
pese a que no comparten marcado. Igual que `_EXTRA_TOPICS` en
`inec_client.py` y `_PAGINAS` en `bce_precios_comex_client.py`, el conjunto
de 18 páginas está hardcodeado (no hay patrón de slug ni convención de
sitemap que las identifique como grupo) — se dejaron fuera deliberadamente
"cuentas-nacionales-anuales"/"cuentas-nacionales-trimestrales" y sus
"-definicion" (cáscaras de navegación sin enlaces `/documentos/` propios,
mismo caso que `memoria-anual-indice` en la Duodécima pasada).

**Verificado en vivo extremo a extremo:** 18/18 páginas responden 200,
244 archivos reales extraídos en total (22 a 80 por página según el
tamaño real de cada paquete). Contenido real confirmado: serie histórica
del PIB desde 1965 (`retropolacion_1965_2024p.xlsx`), cuentas trimestrales
hasta el IT 2026, cuentas regionales/provinciales 2007-2024, matrices
insumo-producto y de contabilidad social en base fija 2007 y base móvil,
la cuenta satélite temática de bioeconomía, y resultados IMAEC — este
último con una limitación real: solo expone el mes más reciente (mismo
patrón de ventana rodante ya documentado para
`search_bce_publicaciones`), no un archivo histórico. Bug de codificación
descartado en el proceso: un `print()` en consola de Windows mostraba
"Presentaci�n" en vez de "Presentación" — verificado que el dato real
(escrito a un archivo JSON con `ensure_ascii=False`) está correctamente en
UTF-8; era un artefacto de la consola, no del cliente.

6 tests nuevos (`tests/test_bce_cuentas_nacionales_client.py`), con
`_PAGINAS` reemplazado vía `monkeypatch` a un catálogo de 2 páginas de
prueba para no tener que mockear las 18 reales. Tool count: 106 → 108.

### BCEData — detección de cambios de revisión, descartada explícitamente

Pedido de Daniel: dejar este ítem fuera de alcance. Ya estaba documentado
que BCEData no expone ningún marcador de revisión (`ETag`/`Last-Modified`
ausentes, confirmado en la Duodécima pasada) — la única vía posible es
comparación de contenido bajo demanda, que ya existe vía
`audit_bce_catalog`. Movido de Pendiente a Descartado en ROADMAP.md; no
requiere código.

### IEM — verificación en vivo de los 127 boletines de la era frameset (1996-2006)

Pedido de Daniel: "iem, verify" — cerrar el ítem "confirmar que las
secciones más viejas siguen la misma forma (solo muestreado)" dejado
pendiente en la Decimotercera pasada, que solo había verificado 3
boletines (No. 1800, 1780, y el celda-larga de No. 1820) a mano.

**Método.** Un script puntual (`scripts/_scratch_iem_frameset_verify.py`,
descartado tras esta pasada — no es una tool ni un artefacto permanente)
llamó a `_fetch_bulletins()` + `_fetch_tables_for_bulletin()` — el mismo
código de producción que usa `get_bce_iem_table`, no un parser aparte —
sobre los 127 boletines descubiertos con `numero` entre 1727 y 1853
(confirmado: `_fetch_bulletins()` los descubre todos, sin huecos en el
índice), con concurrencia 10. Corrida completa: ~20 minutos (cada boletín
hace ~60 fetches secuenciales de página de sección, sin concurrencia
interna — ver `_fetch_legacy_frameset_tables`).

**Resultado: 122/127 boletines parsean con la misma forma** confirmada en
la Decimotercera pasada — 100 % `formato_origen: "html_frameset"`, entre
57 y 86 tablas por boletín (promedio 67.1), consistente con las 63 tablas
ya verificadas manualmente para el No. 1800. Sin ninguna tabla con 0 filas
ni con un `formato_origen` inesperado (que habría indicado una caída
silenciosa al parser equivocado).

**2 excepciones reales, no bugs de este proyecto:**

1. **No. 1727-1730 (enero-abril 1996, los 4 primeros boletines del archivo
   completo) están rotos en el propio servidor del BCE.** El índice del
   BCE los lista, pero la página del boletín en sí devuelve HTTP 404 —
   confirmado con una petición nueva e independiente (`m1727011996.htm` →
   404; el boletín inmediatamente siguiente, `m1731051996.htm`, mayo 1996,
   → 200 normal). No es un problema de rate-limit ni de user-agent: es un
   enlace muerto permanente del lado del BCE, en el extremo más viejo del
   archivo. `_fetch_tables_for_bulletin` ya falla con un mensaje claro
   (404 del propio `httpx`) en vez de devolver datos vacíos o incorrectos
   — no se necesita ningún cambio de código.
2. **No. 1853 (julio 2006, el último boletín antes de que empiece la era
   ZIP en el No. 1854/agosto 2006) es una tercera forma, genuinamente
   única, no antes documentada.** No es un frameset con enlaces a
   secciones ni un ZIP — es un export crudo de Microsoft Excel
   (`meta name=ProgId content=Excel.Sheet`, namespaces
   `urn:schemas-microsoft-com:office:excel`), la hoja completa embebida
   como un único documento HTML. `_fetch_legacy_frameset_tables` no
   encuentra enlaces de sección (porque no los hay) y falla con "no
   expuso tablas XLSX individuales" — confirmado que es un caso aislado
   exactamente en la frontera de era, no el inicio de una familia nueva:
   los boletines inmediatamente anteriores (No. 1851 mayo 2006, No. 1852
   junio 2006) sí son frameset normal (66 y 67 tablas respectivamente).
   Coherente con la filosofía ya aplicada a `iem-1111-e` ("Encaje Legal")
   en la Decimotercera pasada: un caso genuinamente único no justifica un
   normalizador dedicado.

**Conclusión:** la forma "frameset" está confirmada uniforme en 122 de 127
boletines (96 %); las 5 excepciones son reales, están documentadas, y ya
fallan de forma clara en vez de silenciosa — no se requiere ningún cambio
de código en `bce_iem_client.py`.

### IEM — bug real corregido en `hash_catalog_tables`; hashing masivo del histórico completo descartado

Al revisar la infraestructura de hashing existente (`hash_catalog_tables`,
ya expuesta vía `search_bce_iem(hash_archivos=true)` y
`scripts/audit_bce_iem.py --hash-xlsx`, pero nunca corrida a fondo ni
cubierta por tests) se encontró un bug real, no solo la falta de una
corrida: cada miembro de un ZIP legado (era 2006-2016) comparte la misma
URL — `_fetch_legacy_zip_tables` le asigna la URL del ZIP completo a cada
uno de sus ~60-90 archivos `.xls` — así que hashear "por tabla" en vez de
"por URL única" descargaba y hasheaba el mismo ZIP entre 60 y 90 veces por
boletín. Corregido: `hash_catalog_tables` ahora deduplica por URL antes de
descargar, hashea cada URL única una sola vez, y aplica el resultado a
todas las entradas de tabla que comparten esa URL — `max_files` ahora
acota descargas reales (URLs únicas), no el conteo de entradas de tabla,
que puede ser mucho mayor. 3 tests nuevos
(`test_hash_catalog_tables_downloads_shared_url_only_once`,
`..._reports_errors_without_failing_others`,
`..._caps_by_unique_url_not_table_count`).

Pedido explícito de Daniel: no ejecutar la corrida masiva real. Estimado
en vivo: ~17.000-18.000 URLs únicas en total entre las tres eras (era
frameset ~8.500 páginas de sección, era ZIP ~122 archivos tras la
corrección de deduplicación, era moderna ~9.200 XLSX), muy por encima del
límite de 5.000 archivos por llamada — requeriría varias corridas
encadenadas por rango de años y varias horas de carga sostenida contra el
servidor del BCE, sin que ninguna parte del proyecto dependa hoy de tener
ese manifiesto de hashes. La capacidad queda lista para usarse cuando se
necesite (ver ROADMAP.md § Descartado), sin necesidad de más código.

### Sistema de índices — 4 páginas nuevas encontradas fuera del filtro de slug, incluida Cifras Económicas del Ecuador

Barrido sitewide real (no un muestreo): se descargó cada una de las 221
URLs del sitemap de `contenido.bce.fin.ec` y se buscó la clase CSS propia
del widget (`class="bce-gi..."`) directamente en el HTML, en vez de confiar
en que el slug termine en "-indice(s)" como hace `_discover_paginas` hoy.
Resultado: 36 páginas totales con el widget real (30 ya cubiertas por el
filtro de slug — coincide exactamente con lo confirmado en la Duodécima
pasada — más 6 nuevas fuera de ese filtro).

De las 6, 2 son duplicados confirmados, no candidatos nuevos:
- `reporte-monetario-semanal` — mismo conteo de archivos y mismo rango de
  años (349, 2020-2026) que `reporte-monetario-semanal-indices`, ya en el
  catálogo. Mismo contenido, segunda URL.
- `iem-publicaciones` — es el propio archivo de boletines IEM (367,
  1996-2026) que `helpers/bce_iem_client.py` ya usa como
  `IEM_ARCHIVE_URL`; `search_bce_iem`/`get_bce_iem_table` ya exponen su
  contenido desglosado en tablas individuales, con más detalle que esta
  página (solo enlaces al boletín completo).

Las otras 4 son adiciones reales, verificadas en vivo, sin superposición
con ningún catálogo existente (confirmado buscando "coyuntural",
"interbancario", "tasas maximas", "cifras economicas" contra el catálogo
de índices ya construido — cero resultados antes de este cambio):

- **Mercado Interbancario** (`tasas-de-interes-menu-tab`): 264 archivos,
  2000-2026, mensual.
- **Entorno Macroeconómico** (`presentacion-coyuntural`): 201 archivos,
  2009-2026, mensual.
- **Cifras Económicas del Ecuador** (`cifras-economicas-del-ecuador`): 243
  archivos, 2005-2025, mensual — cierra el ítem puntual que ROADMAP.md
  dejaba pendiente bajo "Catálogo de publicaciones y calendario".
- **Información Histórica de Tasas Máximas y Referenciales**
  (`informacion-historica-de-tasas-maximas-y-referenciales`): 229
  archivos, 2007-2026, mensual.

Las 4 ya renderizan el mismo widget `.bce-gi` que `_parse_pagina` ya sabe
leer — no se necesitó ningún parser nuevo, solo agregar sus slugs a un
`_EXTRA_SLUGS` hardcodeado (mismo patrón que `_EXTRA_TOPICS` en
`inec_client.py`) y que `_discover_paginas` busque su entrada en el
sitemap junto a las que sí matchean por slug. Repetir el barrido completo
de 221 URLs en cada request sería demasiado costoso, así que no se
generaliza la detección — se deja como una lista chica, verificada a mano.
Catálogo total: 30 → 34 páginas. 2 tests nuevos.

### BCEData ↔ IEM — revisión manual de los 75 candidatos restantes, descartada

Pedido explícito de Daniel: no seguir revisando a mano. De los 77
candidatos que `compare_bce_sources` señala por similitud de etiqueta,
solo 2 fueron confirmados como equivalencia real con datos en vivo
(Decimotercera pasada) — de los primeros 5 revisados en esa misma pasada,
3 resultaron falsos positivos (riesgo país↔producción petrolera,
derivados↔IPC, salario↔IPP), así que la tasa de acierto real es baja y no
hay atajo: cada candidato exige comparar valores y metodología uno por
uno, sin garantía de que la mayoría termine siendo una equivalencia real.
Movido de Pendiente a Descartado en ROADMAP.md — `compare_bce_sources`
sigue exponiendo la cola completa de 77 candidatos tal cual, sin tratar
ninguno de los 75 restantes como duplicado confirmado.

### BCE — calendario de publicaciones futuras: construido (`search_bce_calendario`)

Cierra el ítem "falta el calendario de publicaciones futuras" que
`search_bce_publicaciones` (Duodécima pasada) había dejado pendiente.

**Hallazgo.** La página `calendario-estadistico/` del menú de BCE no es
en sí misma el dato — solo embebe un `<iframe>` apuntando a
`/documentos/CalendarioEstadistico/ConsultaCalendario.html`, una app de
una sola página (JS + CSS estáticos) que a su vez carga todo su contenido
desde un CSV plano:
`/documentos/CalendarioEstadistico/calendario_publicaciones.csv`. No hace
falta ejecutar JS ni simular la app — el CSV es la fuente de verdad
completa, verificada en vivo: 523 filas, fechas cubriendo el año
calendario 2026 completo (2026-01-05 a 2026-12-31), 162 de ellas
genuinamente futuras al momento de esta pasada (2026-09-09) — el
programa de publicación oficial del BCE para IEM, Cuentas Nacionales,
IMAEc, balanza de pagos, tasas de interés, reservas internacionales, y
más, con categoría/periodicidad/período de referencia y enlace directo a
la página de cada publicación.

**Detalles de parseo reales, no solo teóricos:**
- El CSV es UTF-8 con BOM — decodificarlo como `cp1252` (el fallback más
  común en este proyecto para archivos legados del BCE) produce texto
  corrompido tipo "PUBLICACIÃ“N"; `utf-8-sig` lo decodifica limpio.
  Confirmado comparando ambos decodificadores contra el mismo archivo.
- Las fechas vienen como `D/M/YYYY` sin cero a la izquierda (`"14/1/2026"`,
  no `"14/01/2026"`) — `datetime.strptime(..., "%d/%m/%Y")` las acepta
  igual, sin necesitar normalización previa.
- El archivo no lleva año en el nombre (`calendario_publicaciones.csv` a
  secas) — presumiblemente el BCE lo sobrescribe en el mismo lugar cuando
  arma el calendario del año siguiente, en vez de publicar un archivo
  nuevo por año. No confirmado todavía con un segundo año real.

**Decisión de privacidad, no solo de diseño.** El CSV real trae columnas
`RESPONSABLE`/`CORREO DEL RESPONSABLE` — nombre y correo institucional del
funcionario del BCE asignado a cada publicación. `helpers/bce_calendario_client.py`
las descarta explícitamente al parsear: son identificadores directos de
una persona real, sin ninguna relación con la pregunta que este tool
responde ("¿cuándo se publica X?"). El resto de columnas (fechas, nombre,
tipo, periodicidad, categoría, período de referencia, enlace,
observaciones) se exponen tal cual.

Construido `helpers/bce_calendario_client.py` + `search_bce_calendario`
(`query`, `categoria`, `periodicidad`, `desde`/`hasta`, `solo_proximas`).
5 tests nuevos. Tool count: 108 → 109.

---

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
  `helpers/ckan_client.py` junto con `helpers/env_config.py`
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
  `helpers/cepalstat_client.py`):** confirmado en vivo el endpoint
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
(`helpers/centrosur_cortes_client.py`), cubriendo la parte de este hallazgo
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
Corregido en `helpers/sri_ruc_client.py::_fetch_catastro_json`: si el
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

`helpers/iess_certificado_patronal_client.py` distingue ambos casos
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

---

## Trigésimo primera pasada — archivo de cortes de EEQ (Quito): APIs cerradas, pero la búsqueda del sitio enumera los "Horarios" (2026-09-25)

Primer ítem del alcance "módulos de luz" acordado con Daniel: EEQ, el caso
fuerte de la octava pasada (archivo en vivo, slugs manuales sin patrón).

**APIs de Liferay — cerradas a invitados, confirmado:**
`/o/headless-delivery/v1.0/sites/{id}/documents` responde `403
<Forbidden/>` tanto con el nombre del sitio como con el groupId real
(`8361921`, sacado de los `<loc>` del `sitemap.xml`). JSONWS
(`/api/jsonws`) sirve el explorador HTML, pero toda llamada de lectura
(`dlapp/get-folders`, `dlapp/get-file-entries-count`,
`dlfileentry/get-group-file-entries-count`) responde `{}` con el groupId
real — exige sesión sin decirlo. El sitemap solo lista páginas, no
documentos.

**La búsqueda del sitio sí sirve (`/search?q=horarios&delta=60`):**
desde mediados de octubre de 2024 EEQ publicó cada horario como artículo
de contenido web (estructura "Horarios", etiqueta `horarios`). La tarjeta
de resultado trae título ("Horarios del 15 al 17 de noviembre"), fecha
de publicación (`2024-11-14`) y el slug del PDF en la descripción
(`.../d/empresa-electrica-quito/vsd`). 57-61 resultados totales, 11-12
con documento; el resto son noticias que mencionan "horarios". `delta`
máximo 60, paginación con `start` = número de página.
Consultas probadas sin aportar más PDFs: `cortes` (36), `programación`
(5, solo `14-al-20-10-2024`), `racionamiento`, `septiembre`, `octubre`,
`noviembre`, `diciembre`, `abril`, `sector`, `subestacion`. El filtro
`type=...DLFileEntry` en la URL se ignora.

**Lo anterior a mediados de octubre no está indexado por el sitio.**
Recuperado vía buscador (`site:eeq.com.ec` + "Programación cortes del
servicio"), 14 slugs, todos confirmados en vivo (`200 application/pdf`) y
fechados desde la primera página de cada PDF: `desconexion-30-31-01-1-`,
`viernes-10-a-jueves-16`, `24-27-28-30` (oct-nov **2023** — la crisis
anterior, no 2024 como sugerían los slugs); `22-abril`, `23-04-2024`,
`25-04-2024`, `26-04-2024`, `29_04_2024`, `30_04_2024`, `21-06-2024`,
`23-al-29-09-24`, `04-al-06-oct`, `25-27`, `mf-09-10-nov`. Quedan como
lista semilla fija en `helpers/eeq_cortes_client.py`; probablemente hay
huecos (p. ej. 1-22 de septiembre y 7-13 de octubre de 2024).

**TLS:** `www.eeq.com.ec` no envía el intermedio Sectigo DV R36 — mismo
caso que CENACE; agregado a `_OS_TRUST_HOST_SUFFIXES` (verificación
completa se mantiene).

**Construido:** `search_eeq_cortes` (26 archivos al 2026-09-25, contando
`14-al-20-10-2024`, agregado a la semilla en la Trigésimo tercera pasada:
su artículo no aparece buscando "horarios", solo "programación"). Los PDFs
son legibles con `read_pdf`; parsearlos a filas (subestación × sector ×
bloque horario) queda pendiente.

## Trigésimo segunda pasada — `reportes.arconel.gob.ec`: criterio de fin de paginación confirmado (2026-09-25)

Cierra el único bloqueo que dejó la Vigésima pasada. Confirmado en vivo con
"Balance Energía" 2023 / Todos (`dpGrupoEmpresa=1`), capturando con un
browser real el body exacto de cada postback.

**El total nunca se conoce por adelantado.** SSRS solo cuenta una página
más allá de la actual: la etiqueta `..._ctl05_ctl00_TotalPages` va
`2 ?` → `3 ?` → `4 ?` → `5 ?` → `6 ?` → `6` al pasar de la página 1 a la
6. El `?` desaparece solo en la última página. No sirve para decidir
cuántas páginas pedir de antemano.

**Criterio de última página (tres señales que coinciden):**
1. la etiqueta `TotalPages` ya no termina en `?`;
2. `CurrentPage` (input `...$ctl05$ctl00$CurrentPage`) es igual a ese total;
3. el div envoltorio `ctl00_contenidoCentro_ReportViewer1_ctl05_ctl00_Next_ctl00`
   (botón habilitado) pasa a `display:none` y su gemelo `..._Next_ctl01`
   (botón deshabilitado) a `block`.
Un cliente debe usar (1)+(2) como condición de corte y (3) como
verificación cruzada, más un tope duro de páginas como red de seguridad.

**Postback de "Siguiente", capturado byte a byte — corrige lo supuesto en
la Vigésima pasada:** no es un image-submit con `.x/.y`. Es
`__doPostBack` sobre el **div envoltorio**, no sobre el `<input>`:
`__EVENTTARGET=ctl00$contenidoCentro$ReportViewer1$ctl05$ctl00$Next$ctl00`,
`ctl00$ScriptManager1=ctl00$ScriptManager1|<mismo target>` (prefijo
`ScriptManager1`, no un UpdatePanel), y en el body además
`...$ctl05$ctl00$CurrentPage=<página actual>`,
`...$ctl05$ctl03$ctl00=`, `...$ctl10=ltr` y
`...$ctl09$VisibilityState$ctl00=ReportPage` (no `None` una vez que hay
reporte). Un intento previo desde `httpx` con el target
`Next$ctl01`/`Next$ctl00$ctl00` + `.x/.y`, prefijo de UpdatePanel y
`VisibilityState=None` devolvía siempre la página 1 sin error — falla
silenciosa, de ahí la importancia de verificar `CurrentPage` tras cada
paso.

**Carga del reporte en dos tiempos (tampoco documentado antes):** el POST
de "Generar Reporte" devuelve solo el esqueleto del visor (`TotalPages`
0, `ReportArea` casi vacío). La tabla llega en un segundo postback que el
JS del visor dispara solo: `__EVENTTARGET=ctl00$contenidoCentro$ReportViewer1$ctl09$Reserved_AsyncLoadTarget`,
`ScriptManager1=ctl00$contenidoCentro$ReportViewer1$ctl09$ReportArea|<target>`;
esa respuesta trae el bloque `ReportArea` completo (~221 KB) con la página
1. Los UpdatePanels registrados son `UpdatePanel1`,
`ReportViewer1$ReportViewer`, `ReportViewer1$DocMap` y
`ReportViewer1$ctl09$ReportArea` (de `PageRequestManager._initialize`).

**Reproducido desde `httpx` sin browser (mismo día), y con una señal
mejor para el cliente:** las respuestas de "Siguiente" solo refrescan
`ReportArea` (no el toolbar, así que la etiqueta HTML de `TotalPages` no
viene), pero el `scriptStartupBlock` de cada respuesta trae
`"ToolBarUpdate":{'CurrentPage':6,'TotalPages':6,'IsEstimatePageCount':false,'TotalPagesString':'6',...}`
(comillas simples, no JSON estricto). **Condición de corte para el
cliente: `IsEstimatePageCount == false` y `CurrentPage == TotalPages`.**
Pedir una página más allá de la última devuelve `ReportArea` con
`VisibilityState=Error` (`NewContentType=...ReportAreaContent.Error`) —
segunda red de seguridad, nunca datos repetidos. Tamaños reales de
`ReportArea` por página (Balance Energía 2023/Todos): 221, 230, 229, 222,
203 KB y 1,9 KB la sexta.

**Latencia:** cada página tarda varios segundos, a veces más de 20; un
`ConnectTimeout` ocurrió durante la prueba. Un reporte de 6 páginas ronda
el minuto — el cliente necesita timeouts generosos y caché larga.

**Construido (mismo día):** `helpers/arconel_reportes_client.py` +
`list_arconel_reportes` / `get_arconel_reporte`. Probado en vivo:
"Balance Energía" 2023/Todos → 240 filas (20 distribuidoras × 12 meses),
6 páginas, `completo`, ~11 s; "Medidores Catastro" 2024/enero con
`max_paginas=2` → 97 filas, `3 ?`, `completo=False`. Tres hallazgos al
construirlo:
- **User-Agent:** con el UA del proyecto (`ecuador-mcp/...`) todo
  postback async responde `0|error|500||`; con cualquier token `Mozilla`
  funciona. La detección de navegador de ASP.NET trata un UA desconocido
  como "downlevel". El cliente usa un UA propio que empieza con
  `Mozilla/5.0 (compatible; ecuador-mcp; ...)`.
- **TLS:** el servidor no envía su intermedio (`GoGetSSL RSA DV CA`, raíz
  USERTrust RSA). Descargado desde la URL AIA del certificado hoja,
  empaquetado en `helpers/certs/gogetssl_rsa_dv_ca.pem` (vence
  2028-09-05); `arconel.gob.ec` agregado a `_OS_TRUST_HOST_SUFFIXES`.
- **Conexiones intermitentes:** varios `ConnectError`/`ConnectTimeout`
  entre pedidos exitosos; el cliente reintenta solo fallos de conexión (3
  intentos, backoff 2/4 s) — nunca un POST que llegó al servidor, porque
  ya avanzó el estado de la sesión.
- El año y el filtro de mes se validan contra lo que el servidor acaba
  de renderizar tras `dpTipo`, no contra una lista fija.

## Trigésimo tercera pasada — PDFs de cortes de EEQ convertidos a filas (2026-09-25)

Ítem A6 del alcance "módulos de luz": pasar de "lista de PDFs" a "¿cuándo
estuvo sin luz tal barrio?". Construido `helpers/eeq_cortes_pdf.py` +
`get_eeq_cortes_horarios`.

**Por qué no alcanza el texto plano:** los PDFs son láminas diseñadas, no
tablas. `pypdf.extract_text()` emite primero toda la columna de
subestaciones y después todos los sectores (o al revés), así que se pierde
qué subestación va con qué sectores. Se trabaja con los fragmentos de
texto posicionados (`visitor_text`: x, y, tamaño de fuente).

**Diseño medido en los 26 PDFs (página de 2000 pt de ancho):**
- cabecera en fuente ≥ 30 pt: fecha tal como se publicó (casi siempre un
  rango: "Viernes 04 al domingo 06 de octubre de 2024") y, desde abril de
  2024, el bloque horario de la página ("07:30 - 10:30", "10h30 - 14h00",
  "De 18:00 a 19:00", varios unidos por "/"). **Una página = un bloque
  horario**; los PDFs de varios días repiten las subestaciones bajo la
  fecha de cada día;
- columna de sectores: arranca en la x del encabezado "Sectores" (≈ 440;
  ≈ 330 en noviembre de 2023, por eso se lee por página), fuente < 20 pt;
- subestaciones: columna izquierda, **centradas verticalmente en su
  fila** — 23 pt en 2024, 17 pt (igual que los sectores) en 2023; a veces
  partidas en dos líneas ("SANTA" / "ROSA") o en minúsculas
  ("Barrionuevo");
- diseño de oct-nov de 2023: el horario va en una tercera columna a la
  izquierda, apilado ("08:00" / "a" / "10:00", 27-30 pt, justo en el
  corte de tamaño de cabecera según la página) y abarca varias filas;
- las filas se separan con una línea en blanco (el doble del
  interlineado); algunas páginas son una grilla compacta sin líneas en
  blanco, y ahí se corta entre dos etiquetas de subestación por el punto
  medio de sus centros;
- ruido a descartar: "IMPORTANTE", "NOTA IMPORTANTE", la marca del
  Ministerio, el encabezado "Hora", y en las páginas de clientes
  industriales el rótulo "SECTOR INDUSTRIAL" / "AV1" más la fecha repetida
  (queda como `sector_industrial: true`).

**Resultado:** los 26 PDFs del archivo → 2.150 filas, 0 sin subestación,
0 sin horario. Errores de origen que se conservan tal cual: "de junio d e
2024" (21-06-2024). Los tests usan PDFs sintéticos generados con `fpdf2`
con las mismas posiciones y tamaños medidos, no PDFs reales.

**Pendiente:** normalizar `fecha_texto` a fechas ISO (los rangos y listas
de días lo complican; hoy se entrega el texto publicado y la `fecha` de
publicación viene de `search_eeq_cortes`); aplicar lo mismo a los PDFs de
Centrosur (otro diseño, no revisado).

## Trigésimo cuarta pasada — PDFs de cortes de Centrosur convertidos a filas (2026-09-25)

Segundo paso de A6, tras EEQ. `helpers/centrosur_cortes_pdf.py` +
`get_centrosur_cortes_horarios`.

**El archivo real es chico y heterogéneo** (los 8 PDFs que lista
`search_centrosur_cortes`):
- `Cortes_18_19_ABRIL_2024.pdf` subido 3 veces (`-1`, `-2`, byte a byte
  iguales): una sola página altísima (1080 × 8096 pt) con varias secciones
  horarias apiladas ("00:00 a 05:00", "02:00 a 06:00", ...), cada una con
  su tabla CANTÓN / ZONA DE CORTE / SECTORES. Texto centrado en cada celda;
  las filas apenas se separan (salto de 20 pt contra interlineado de
  15-16), así que entre dos etiquetas de zona se corta por el salto más
  ancho, no por el punto medio. 125 filas.
- Tres tablas del 27 de octubre de 2023 (PROVINCIA / CANTÓN / ÁREA o ZONA
  DE CORTE / SECTORES), un bloque horario por archivo en la cabecera, con
  guion U+2010 ("08:00 ‐ 12:00"; `parse_horario` lo acepta ahora). Dos son
  páginas apaisadas guardadas en vertical con `/Rotate 90`: la matriz de
  texto es `[0, s, -s, 0, e, f]` y hay que leer X = f, Y = −e. Dos emiten
  una palabra por fragmento, así que se rearman las líneas (ancho estimado
  0,55 em por carácter; pypdf no da anchos de glifo en el visitor).
  Provincia y cantón a veces son celdas combinadas que abarcan varias
  filas y se imprimen una sola vez, centradas. 82 filas.
- `Cortes-23-al-29-septiembre-2024.pdf` (22 MB, 21 páginas): **solo
  imágenes, sin capa de texto** — requeriría OCR, que este proyecto no
  hace. Se devuelve con una nota y sin filas (tope de descarga subido a
  25 MB para poder decirlo en vez de fallar por truncado).
- `DESCONEXION-30-31-01-1.pdf`: **es un PDF de EEQ** (subestaciones de
  Quito, 30 oct - 1 nov 2023) subido por error a la biblioteca de
  Centrosur. Se detecta por el encabezado "Subestaciones" y se procesa con
  el parser de EEQ (36 filas), marcado en `nota`.

**Columnas:** el borde izquierdo de SECTORES es donde arranca la mayoría
de las líneas largas con comas (moda en cubetas de 20 pt), no la más a la
izquierda — una etiqueta de zona también puede tener comas. Provincia y
cantón salen de las etiquetas contra la lista nacional de cantones
(`helpers/data/cantones.json`), más los nombres de cabecera que usan los
PDFs (Méndez → Santiago, Limón → Limón Indanza, Macas → Morona); la
provincia se deriva del cantón. Solo se separa provincia/cantón en la
columna de etiquetas más a la izquierda: en la de zona, un nombre de
cantón al inicio es parte de la zona ("GUALACEO CENTRO").

**Celdas combinadas:** como van centradas sobre las filas que abarcan y
los tramos son contiguos, cada límite sale del anterior (centro = (arriba
+ abajo) / 2), por columna. Funciona dentro de una página pero falla
cuando la celda continúa en la página siguiente (p. 2 de
`CORTES-27-DE-OCT-DE-12-A-15.pdf`: zonas de Cuenca quedan como El Tambo).
Por eso el cantón tomado de una celda combinada se marca
`canton_inferido: true`; el leído de la etiqueta propia de la fila no.
Hacerlo exacto requeriría leer los bordes dibujados de la tabla (operadores
de trazado del content stream), no implementado.

**Límites conocidos:** algunos fragmentos de texto del PDF cruzan de la
columna de zona a la de sectores (texto justificado con espaciado interno
que la estimación de anchos no ve), así que la primera palabra de los
sectores puede quedar al final de la zona ("SANTA ANA SAN" / "PEDRO,
..."). Resultado en los 5 PDFs con texto propio de Centrosur: 207 filas, 0
sin horario, 2 sin cantón, 5 sin zona.

## Trigésimo quinta pasada — sector eléctrico: revisión completa del dominio y fuentes nuevas (2026-09-29)

Pedido de Daniel: revisar lo pendiente del sector eléctrico y buscar
fuentes nuevas. Cuatro frentes en paralelo (CENACE/CELEC, ARCONEL y
Ministerio, fuentes internacionales, distribuidoras), todo verificado en
vivo con curl y browser; nada construido todavía. Varias conclusiones de
pasadas anteriores cambian (ver "Correcciones" al final).

### Acceso y dominios (estado al 2026-09-29)

- `www.arconel.gob.ec`, `energia.gob.ec`, `recursosyenergia.gob.ec` e
  `historico.energia.gob.ec` **ya no resuelven en DNS**. Vivos:
  `arconel.gob.ec` sin `www` (detrás de Imperva), `www.ambienteyenergia.gob.ec`
  y `www.geoenergia.gob.ec` (IIGE).
- El Ministerio y el IIGE cortan la conexión a cualquier cliente sin
  User-Agent de navegador (el UA por defecto de httpx recibe "Server
  disconnected" o timeout; UA de Chrome → 200). Filtro de UA, no TLS ni
  geobloqueo.
- `controlrecursosyenergia.gob.ec` (aparece en los enlaces de compartir de
  ARCONEL) falla por certificado.
- Ningún host del sector resultó geobloqueado desde Canadá en esta pasada.

### ARCONEL — servicios ArcGIS REST públicos (hallazgo principal)

La página `arconel.gob.ec/geosisdat/` enlaza un ArcGIS Hub (org
`5Gdbxgyani9QGxyU`); la búsqueda de ArcGIS Online
`q=orgid:5Gdbxgyani9QGxyU AND access:public` lista 72 ítems públicos. Dos
grupos importan, ambos con `/query` anónimo y paginado
(`maxRecordCount` 2000):

- `https://geoportal.arconel.gob.ec:6443/arcgis/rest/services/ServDashboards`
  (8 FeatureServers):
  - `CENTRALES_PRODUCCION/1`: energía bruta y neta por central por mes,
    219.047 filas, con 2026 hasta el mes 7.
  - `CENTRALES_COMBUSTIBLES/1`: consumo de combustible por central,
    1999-2026.
  - `CENTRALES/0`: 730 centrales con potencia y ubicación.
  - `LUMINARIAS/2`: alumbrado público, 1999-2026.
  - Líneas y subestaciones de transmisión y distribución.
  - Las tablas de `DISTRIBUCION_TRANSACCIONES` (pérdidas, facturación)
    devuelven 400.
  - Certificado con la misma cadena GoGetSSL incompleta que
    `reportes.arconel.gob.ec`; el sufijo `arconel.gob.ec` y el intermedio
    empaquetado en `helpers/tls.py` deberían cubrirlo (no probado desde
    Python).
- `services3.arcgis.com/5Gdbxgyani9QGxyU/.../resumen_balance_energia`
  (6.078 filas, 1999-2024: balance y pérdidas técnicas/no técnicas por
  distribuidora por mes) y `resumen_facturacion` (35.546 filas,
  1999-2025: facturación, recaudación, subsidios y clientes por
  distribuidora, grupo de consumo y mes). Instantáneas estáticas, última
  edición julio 2025.

Es el mismo dato SISDAT que sirve `reportes.arconel.gob.ec`, pero como
JSON limpio y rápido: para varios tipos de reporte reemplazaría el
raspado SSRS (~50 filas y varios segundos por página). Construirlo como
cliente ArcGIS REST genérico, idealmente como otro backend de
`search_capas_geo`/`get_capa_geo_datos` (hoy solo GeoServer WFS) en vez
de tools nuevas; el mismo cliente serviría a CELEC, EEQ e IIGE (abajo).

### ARCONEL — archivos estáticos, tarifas, regulaciones, Power BI

- **La API de medios de WordPress no los lista**: Download Monitor los
  guarda fuera de la media library (0 de 1.233 ítems bajo
  `/uploads/downloads/`). Se enumeran raspando páginas:
  - `/publicaciones-estadistica-del-sector-electrico-2/`: 49 enlaces
    `download-monitor/download.php?id=N` (302 a PDF). Estadística anual
    1990-2025 y Atlas 2014-2025. **Sin XLSX acompañante**, los 49 son PDF.
  - `/mapas-del-sector-electrico/`: 38 PDFs de mapas.
  - Un XLS/XLSX vigente por página, formateado para presentación:
    `/balance-nacional-de-energia-electrica/` →
    `BNEE_junio_2026_revACH.xls` (12 meses móviles a junio 2026, más nuevo
    que el de CKAN, agosto 2025); `/balance-multianual-de-energia/`
    (2015-2024); `/cobertura-anual-del-servicio/` (por provincia,
    2015-2024); `/consumo-anual-per-capita/` (2024).
- **Tarifas**: `/tarifas-del-sector-electrico/` enlaza 4 subpáginas
  (servicio público de energía eléctrica, alumbrado público general, carga
  de vehículos eléctricos, proyección de subsidios) con ~39 PDFs directos:
  resoluciones, pliegos tarifarios, informes de costos. **Solo 2024-2026.**
  Tienen capa de texto (el pliego codificado 2025, 39 págs., sale limpio
  con pypdf), pero las tablas necesitan parseo.
- **Regulaciones**: `search_regulaciones` (gob.ec) devuelve solo 6 ítems
  de ARCONEL. El post `/regulaciones-vigentes-del-sector-electrico-ecuatoriano/`
  (post WP 3765) embebe un array JS `TEMAS`: 10 temas, 51 ítems (37
  regulaciones, 14 resoluciones) con código, título y PDF; se lee desde
  `/wp-json/wp/v2/posts/3765`. Otro post enlaza dos PDFs índice
  (regulaciones vigentes, 15 págs., e históricas).
  `/proyectos-de-regulacion-difusion-externa/` apunta a un libro de
  SharePoint personal, no usable.
- **Power BI "Pérdidas por distribuidora"**: embed público
  (`app.powerbi.com/view?r=...`), clúster `wabi-south-central-us-api` (sin
  el `-c-primary` del `_BASE` del cliente SUT). `modelsAndExploration` y
  `conceptualschema` responden 200; modelo refrescado 2026-09-29, entidades
  `%` y `GWh` (año, mes, empresa, pérdidas por distribuidora/CNEL/
  eléctricas/total). No se probó `querydata`. Duplica en buena parte los
  servicios ArcGIS y `reportes.arconel.gob.ec`; baja prioridad.

### CENACE — boletín mensual legible sin flipbook

- Índice: `cenace.gob.ec/wp-content/plugins/ez-addons/data/boletines.xlsx`,
  91 filas URL | NOMBRE, ENERO 2019 a JULIO 2026, todas a
  `online.fliphtml5.com/htwhr/<código>/`.
- **Cada libro sirve el texto de sus páginas en
  `<libro>/files/search/search_config.js`** (`var textForPages = [...]`,
  un string por página), GET plano sin JS. Julio 2026 (`kffn`): 13 páginas
  con tablas reales — producción por recurso, demanda comercial mensual
  por distribuidora (`CNEL - Guayaquil 610.75 556.53 …`), autoconsumo,
  precios medios en USD¢/kWh, transacciones internacionales con Colombia y
  Perú. No se vio sección de costos marginales en ese número.
- Libros viejos (2019, 2020) mandan el archivo con doble gzip y BOM UTF-8:
  hay que `gzip.decompress` otra vez después de la decodificación de
  httpx. 2022, 2025 y 2026 vienen planos.
- Sin PDF: `publication.pdf` da 404, `DownloadButtonVisible` es false, las
  páginas son imágenes webp.
- **No está en CKAN**: los 45 datasets de la org `cenace` son solo
  producción, exportaciones, potencia efectiva/despachada y capacidad
  instalada; nada de precios, demanda por distribuidora ni transacciones
  con Colombia/Perú.
- Propuesta: `list_cenace_boletines` + `get_cenace_boletin(mes)` que
  devuelva el texto por página. Esfuerzo S.

### CENACE — Biblioteca, tableros, despacho

- **Biblioteca** (`cenace.gob.ec/biblioteca/`): una sola página estática
  de ~2,2 MB con el mismo plugin de descargas que SGR/ARCSA/SENESCYT
  (acordeón `<li class="li-gray1" id="cat-N">`, `span.titulo`,
  `download.php?id=N&force=0` → `wp-content/uploads/downloads/YYYY/MM/*.pdf`).
  2.464 documentos en 11 categorías, mayoría administrativa (viáticos
  1.276, contrataciones 350, informes de gestión 249, información del
  sector eléctrico 57, resto 532). Lo útil: Informe Ejecutivo de Gestión
  Mensual 2016-01 a 2026-07 (PDF de 10 págs. exportado de PowerPoint;
  `pdftotext` recupera una tabla móvil de 13 meses de producción neta,
  importaciones, consumo y exportaciones en GWh), Informe Anual 2012-2025
  por partes, Informe Operativo Anual 2018-2023, Factor de Emisión de CO₂
  2011 y 2014-2024 (informes narrativos, no tabulares; 2024 = 0,1616 t
  CO₂-eq/MWh), Indisponibilidad del SNT semestral 2018-2026 S1, POA
  2016-2026, PEI, unifilares del SNI (abril 2026), convenios de
  interconexión con Colombia y Perú. Todo PDF. `wp-json` está abierto (405
  medios, 168 posts) pero no indexa el plugin de descargas; el HTML de la
  Biblioteca es el único índice. Encaja como `fuente="cenace"` de
  `list_archivo_secciones`/`get_archivo_seccion`. El Plan Maestro
  2023-2032 redirige a `ambienteyenergia.gob.ec/plan-maestro-de-electricidad/`;
  el PME 2016-2025 a mediafire.
- **Plotly de `info-operativa`**: 17 llamadas `Plotly.newPlot("uuid", …)`
  en la página de 266 KB, cada una parseable con
  `json.JSONDecoder().raw_decode(html, match.end())`. Por cada uno de los
  4 tableros de producción: torta de 5 fuentes, barras por central
  hidroeléctrica (Coca Codo, Paute, Sopladora, Delsitanisagua, Mazar, San
  Francisco, Agoyán, Minas San Francisco, "Otras Hidro"), barras Térmica/
  Gas Natural/Renovable, y curva semihoraria de 48 puntos con 7 series (y
  en `bdata` base64 f8). Tablero de demanda: torta CNEL vs. Eléctricas y
  barras de 19 distribuidoras. Los IDs de div parecen UUID aleatorios:
  mapear gráficos a tableros por orden en el documento. Extensión S de
  `get_cenace_tablero`.
- **Despacho diario**: la API de medios solo expone 5 XLSX huérfanos de
  feb-mar 2024 (`wp-content/uploads/2024/0X/R1_2024-03-09.xlsx`, hojas
  DESPACHO/REDESPACHO con mix, precios de bolsa y causas); fechas vecinas
  dan 404. No es serie. Nada público de posdespacho, costos marginales,
  pronóstico de demanda ni embalses; `info-operativa/` da 403 y los
  subdominios probados no resuelven.

### CELEC EP — sin niveles de embalse, pero ArcGIS abierto

- No hay publicación recurrente de cota/embalse/caudal (Mazar, Paute): la
  búsqueda en `wp-json` y la media library solo devuelven noticias y
  fotos; `/hidropaute/` da 404; `/celecsur/`, `/transelectric/` y
  `/informacion-tecnica/*` sin archivos de datos. Sin plan de expansión de
  transmisión; `/plan-maestro-de-electricidad/` tiene un solo PDF.
- **Nuevo:** `https://portalarcgis.celec.gob.ec/server/rest/services/Hosted`
  abierto sin login. `CENTRAL_GENERACION`: 40 centrales de CELEC con
  potencia instalada/efectiva, tipo, unidades y código de parroquia.
  `SNT_03_2025`: 9 capas de la red de transmisión (13.654 estructuras, 132
  subestaciones, 2.010 vías de acceso...). El mismo servidor expone capas
  `_results` de Survey123 que pueden contener datos personales: **no se
  consultaron y hay que excluirlas** de cualquier cliente.

### Ministerio de Ambiente y Energía e IIGE

- **BEN** (`/balanceenergetico/`): PDFs 2017-2025 (2025 en 9 capítulos).
  La media library (15.575 ítems, buscable) no tiene anexos XLSX del BEN;
  lo más cercano es `2025/05/7.1.2_insumo_rpconsolidadobalenergia_2024.xls`.
- **Plan Maestro de Electricidad** (`/plan-maestro-de-electricidad/`): 13
  enlaces de Google Drive a capítulos y anexos más el plan completo, y el
  ajuste de junio 2026 (`MAE-MAE-2026-0066-AM.pdf`,
  `Anexos-A-B-y-C_ajuste_pme_20260611.pdf`).
- El sistema "sieEcuador" (con OLADE) anunciado en 2019 no tiene URL viva.
- **IIGE**: `https://capas.geoenergia.gob.ec/arcgis/rest/services`
  (ArcGIS 11.5) anónimo, pero solo geología (`Geologia_General` 7.595
  entidades, cartas 1:100K, deslizamientos, zonificación climática, erosión
  del río Coca); la carpeta `GeologiaEconomica` pide token. **Sin capas de
  potencial solar, eólico ni geotérmico**; el único estudio de potencial
  fotovoltaico es una carpeta de Drive enlazada desde el Plan Maestro.
  `bioenergiaecuador.geoenergia.gob.ec` falla TLS.

### Fuentes internacionales

- **XM (operador de Colombia)**, `POST https://servapibi.xm.com.co/hourly`
  con `{"MetricId","StartDate","EndDate","Entity","Filter":[]}`; catálogo
  por `POST /lists` con `{"MetricId":"ListadoMetricas"}` (193 métricas).
  Sin key, JSON plano. Máximo 31 días por petición (3 meses → 400). Métricas
  útiles, horarias: `ExpoEner`/`ImpoEner` por `Enlace` en kWh (enlaces
  "ECUADOR 230" y "ECUADOR 138"; en 2003-2005 "POMASQUI-ECUADOR 230 KV") o
  por `Sistema`, `ExpoMoneda`/`ImpoMoneda` en COP, liquidación TIE
  (`SnTIEMerito`, `CompBolsaTIEEner`). Cobertura 2003-03 a 2026-09-26 (~3
  días de rezago). Exportaciones Colombia→Ecuador 2024 sumadas en vivo:
  marzo 129,1 GWh, agosto 282,9, **octubre 5,5** (suspensión colombiana),
  noviembre 140,5, diciembre 256,6; la semana del 4-10 nov casi cero. Ninguna
  fuente ecuatoriana da flujos transfronterizos horarios con 23 años de
  historia. Esfuerzo S-M.
- **IRENA** (PxWeb, `https://pxweb.irena.org/api/v1/en/IRENASTAT/...`), sin
  key, GET metadatos/POST datos en CSV o JSON. El ID de tabla lleva la
  edición (`Country_ELECSTAT_2026_H2_PX.px`): hay que descubrirlo desde el
  listado de carpeta. Ecuador 2000-2024, capacidad (MW) y generación (GWh)
  en 24 tecnologías, on/off-grid. 2024: hidro 5.419,17 MW y 22.614,43 GWh,
  solar FV 84,27 MW, eólica 71,15 MW. Esfuerzo S.
- **World Bank WDI** (`api.worldbank.org/v2/country/ECU/indicator/{id}?format=json`),
  sin key, **integrado el 2026-10-01** en `get_serie_internacional(fuente="wdi")` (sirve también fuera de energía). Acceso a electricidad `EG.ELC.ACCS.ZS` 1995-2024 (98,5%, rural
  95,9%), pérdidas T&D `EG.ELC.LOSS.ZS` 1990-2023 (17,0%), consumo per
  cápita `EG.USE.ELEC.KH.PC` (1.675,6 kWh en 2023), participación hidro
  `EG.ELC.HYRO.ZS` (71,7% en 2023). Esfuerzo S.
- **Ember**: API con key gratuita (registro por correo; sin key → 403).
  CSV masivos sin key pero de 70 MB (mensual) y 49 MB (anual), muy sobre el
  tope de 5 MB: haría falta un subconjunto cacheado o la API con key.
  CC-BY-4.0. Ecuador mensual 2019-01 a 2026-04 (generación por fuente,
  demanda, importaciones netas, emisiones, intensidad de CO₂) y anual
  2000-2025 con capacidad. Importaciones netas oct-dic 2024 (0,01/0,14/0,26
  TWh) cuadran con XM. Esfuerzo M.
- **Our World in Data**: por país vía
  `ourworldindata.org/grapher/<slug>.csv?country=~ECU&csvType=filtered`
  (con `~`; `country=ECU` no filtra); el CSV completo pesa 9,2 MB. Anual,
  reempaqueta Ember/EI. Opcional.
- **EIA**: 403 sin key, funciona con `DEMO_KEY` limitado; Ecuador solo
  anual. No agrega nada.
- **OLADE sieLAC**: `sielac.olade.org` redirige a `sielac.olacde.org`; la
  API (`sielacapi.olacde.org`) exige usuario y contraseña que OLACDE envía
  por correo, sin registro autoservicio (sin credenciales → 500). Rico
  pero anual (balances desde 1970, tarifas de referencia mensuales desde
  1988); términos restringen a visualización y análisis. Descartado salvo
  que se pidan credenciales.
- **COES (Perú)**: endpoint vivo
  (`POST coes.org.pe/Portal/Interconexiones/reportes/ListarIntercambioElectricidad`,
  `idPtomedicion=5020`, línea Zorritos-Machala L-2280) pero toda consulta
  devolvió tabla vacía (oct-dic 2024, sep 2026) o 500 (nov 2023, rangos de
  más de un mes); el endpoint JSON de gráfico trae series nulas.
  Descartado.

### Distribuidoras — cortes de mantenimiento vigentes y archivo de crisis

Feeds **vigentes** de mantenimiento programado (no de crisis):
- **Emelnorte**, WordPress REST abierto:
  `https://www.emelnorte.com/wp-json/wp/v2/posts?categories=7` ("Trabajos
  Programados", 298 posts desde 2024-04-23) y `categories=9`
  ("Suspensiones Emergentes", 46). 8-19 posts al mes, último 2026-09-29.
  Cuerpo en texto plano (`FECHAS: / HORA: DE 09:00 A 12:00 / SECTORES
  AFECTADOS: ...` + motivo), paginado con `page=`, parseable con regex.
  Esfuerzo S.
- **ElecGalápagos**, WordPress REST abierto:
  `https://www.elecgalapagos.com.ec/wp-json/wp/v2/posts?categories=77,78,79`
  (San Cristóbal 126, Santa Cruz 139, Isabela 64 posts, desde 2021-12).
  Cuerpo `Fecha: / De 14H00 a 18H00 / Sectores: ...`; casi diario (21
  posts en sep 2026). Esfuerzo S.
- **EEASA**: `https://www.eeasa.com.ec/suspensiones-programadas/`, HTML
  servidor con tarjetas `Fecha / Horario / Sector / Motivo` (6 ítems hoy,
  29 sep-2 oct, Tungurahua y Pastaza). Sin archivo (`wp-json` 401/403):
  historia solo si se guarda en cada llamada. Esfuerzo S.

Encajan como nuevos valores de `distribuidora` en `search_cortes`/
`get_cortes_horarios`.

Sin feed vigente: **EEQ** (`/consulte-suspensiones-programadas` dice
"Contenido pendiente"; la búsqueda del sitio no tiene horarios 2025-26),
**CNEL** (`/trabajos-programados/?unidad=<un>` dice "Por el momento no
contamos con Trabajos Programados" en las 11 unidades probadas; categorías
"Trabajos <unidad>" en 0 posts; tag 337 "corte-de-energia" ahora en 0),
**Centrosur** (imágenes de cortes más nuevas son de 2023), **ELEPCO**
(`/servicios/suspensiones/` vacío), **E.E. Riobamba** (`eersa.com.ec`, 403
a curl y challenge de Cloudflare), **E.E. Azogues** (`eea.gob.ec`, un 200 y
luego timeouts). No hay agregador nacional vivo.

Archivo de crisis, fuentes nuevas:
- **Centrosur, API JSON de la app de cortes**:
  `POST https://nest.centrosur.gob.ec/cortes/api/v2/database/findOne` con
  `{"library":"PUBLIC","table":"parame","conditions":[{"name":"desconexiones"}]}`,
  curl plano. JSON estructurado (provincia, día, horas, cantón/zona/
  sectores): hoy 61 bloques y 405 lugares, todos del 9-13 oct 2024
  (guardado 2025-08-27). Cada publicación sobrescribe la anterior, sin
  historia; sería feed vivo en el próximo racionamiento. Usar solo esa
  consulta; no tocar otros endpoints del bundle.
- **EEQ, ArcGIS de polígonos de corte**:
  `https://arcgis.eeq.com.ec/arcgis/rest/services/Hosted/Cortes_Escenario_22/FeatureServer/0/query`
  público: 217 polígonos de alimentador con `alimentadorid, se, corte1,
  corte2, bloque, fecha` ("Miercoles 09 a domingo 13", oct 2024). También
  `Escenario_27` y `Escenario_27_17_oct`; los lista
  `/portal/sharing/rest/search`. Histórico, esfuerzo S-M con el cliente
  ArcGIS.
- **CNEL, solo cronogramas de emergencia**: categoría 853 "Trabajos
  Emergentes" (18 posts, 4-21 mar 2026, autotransformador de Santa Elena),
  cada uno con un `CRONOGRAMA-DD.MM.YY.pdf`; página
  `trabajos-emergentes-esmeraldas` (14-19 may 2026);
  `interrupciones-controladas-por-el-cenace` con `Corte-1.pdf`. PDFs con
  capa de texto (cantón / sectores / bloque horario);
  `wp/v2/media?search=cronograma` los enumera con ruido (563 resultados).
  Episódico, esfuerzo M.
- **Ministerio**: páginas `programacion-racionamientos-de-energia-por-distribuidora-*`
  y `unidades-de-negocio-cnel-ep-*` son el hub de enlaces nacional de 2024
  (Drive por unidad de CNEL, la app ArcGIS de EEQ, un `suspension*.xhtml`
  de Emelnorte). `mantenimientoseedprogramados` (modificada 2026-06-05)
  cubre los fines de semana de mantenimiento por El Niño (30-31 may y 6-7
  jun 2026); su `30-y-31.pdf` es una infografía solo de EEQ. Agrega
  enlaces, no datos.
- **EEASA, PDFs de crisis**: dominio de vuelta;
  `Cortes-30-de-abril-Tungurahua.pdf` y
  `Desconexiones-del-30-de-septiembre-al-06-de-octubre-Tungurahua-Actualizada.pdf`
  dan 200, con capa de texto (cantón / parroquia / alimentador / sectores ×
  días). Sin enumeración (REST cerrado, sitemaps solo de posts/páginas):
  lista semilla por buscador. Esfuerzo M.
- **Centrosur `CortesEstiaje/`**: el listado de directorio sigue en 403.
  Una consulta CDX de Wayback por prefijo (en browser; curl recibe bloqueo
  anti-bot) lista 8 archivos: `20231214_4_14a16`, `20231215_3_15a18`,
  `20231218_5_16a18`, los tres `azuay_*_20231030`,
  `Cortes_18_19_ABRIL_2024` y `Cortes_manana_17_Abril_2024v2`. Esos 8 más
  el `_consolidado` conocido están vivos (200): lista semilla fija,
  esfuerzo S.

Estadísticas de distribuidoras fuera de CKAN:
- **EEASA `/estadisticas/`**: estadística anual 2008-2024, `.xls` para
  2008-2013 y PDFs con texto para 2014-2024 (ej. `Inf-Anual-2024.pdf`, 25
  págs.): tablas mensuales de energía por provincia y facturación vs.
  recaudación. Esfuerzo M.
- **CNEL `/intranet-indicadores/`**: tablas HTML de FMIK/TTIK (calidad de
  servicio) 2011 a abril 2024, % pérdidas, % recaudación, cobertura. Sin
  actualizar desde 2024-06. Esfuerzo S.
- **Centrosur `estadisticas-centrosur`**: sigue con solo dos PDFs, sin
  serie detrás.

### EP Petroecuador — Cifras Institucionales

- Verificado en vivo 2026-10-10: `https://www.eppetroecuador.ec/?p=3721`
  responde 200 con un User-Agent de navegador (HTML de ~80 KB, WordPress).
- No usa la biblioteca download-monitor categorizada de SGR/ARCSA: son 8
  bloques `div.Headerinfo` (Estados Financieros, Informes Estadísticos
  Mensuales y Anuales, Exploración y Producción, Comercialización,
  Refinación, Comercialización Internacional, Gestión de Riesgos y
  Oportunidades), cada uno con un `<ul>` en `div.paleta`. Los `<a name>` se
  repiten, así que el id de sección es el slug del título.
- Enlaces mixtos: PDFs directos en `wp-content/uploads`, `download.php?id=N`
  (302 al PDF vigente; absolutos y relativos, algunos con `&force=0`), una
  página interna (`?p=8062`, precios de venta en terminales) y un PDF en el
  subdominio `eppintranet`. Los datos son PDFs, no tablas.
- Hay `<li>` sin enlace (costo de producción por barril, provisional); no se
  listan. El título de "Producción de Campo BPPD" lleva la cifra del día y
  su fecha efectiva tal como la publica el sitio.
- Integrado como `fuente="petroecuador"`; no hay serie diaria
  estructurada: el histórico de producción está dentro de los PDFs.

### Ranking de qué construir

1. Cliente ArcGIS REST genérico con ARCONEL `ServDashboards` + resúmenes
   de balance/facturación (S-M); después CELEC, EEQ e IIGE con el mismo
   cliente.
2. Boletín mensual de CENACE vía `search_config.js` (S).
3. XM Colombia, flujos con Ecuador (S-M).
4. Biblioteca de CENACE como `fuente="cenace"` (S).
5. Cortes de mantenimiento vigentes: Emelnorte, ElecGalápagos, EEASA (S
   cada uno).
6. Raspador de páginas de ARCONEL: estadística anual/Atlas, BNEE vigente,
   tarifas 2024-2026, regulaciones `TEMAS` (S).
7. IRENA y World Bank WDI (S cada uno).
8. Desglose Plotly en `get_cenace_tablero` (S).

Menor prioridad: Ember (tamaño/key), `CortesEstiaje/` como semilla, EEASA
estadísticas y PDFs de crisis, CNEL emergencias e indicadores, Power BI de
pérdidas. Descartados: OLADE, COES, EIA, OWID (reempaqueta), despacho
diario de CENACE, niveles de embalse de CELEC, capas de potencial
energético del IIGE (no existen).

### Correcciones a pasadas anteriores

- **Boletín de CENACE** (Séptima y Octava pasada): no está "atrapado en el
  flipbook"; el texto por página es un GET plano.
- **`ambienteyenergia.gob.ec/wp-json/`** (Vigésimo séptima pasada): ya no
  está bloqueado por el WAF; responde con UA de navegador.
- **`arcernnr.gob.ec`/`recursosyenergia.gob.ec`**: además de no resolver
  el primero, ahora tampoco resuelven `recursosyenergia.gob.ec`,
  `energia.gob.ec` ni `www.arconel.gob.ec`.
- **EEASA** (Vigésimo séptima pasada): dominio de vuelta.
- **EERSSA** (Vigésimo séptima pasada): el 403 no es un bloqueo fijo. Las
  primeras peticiones obtuvieron la home y `cortes_eerssa_2024.pdf` (200,
  `application/pdf`, 109 KB); tras unas pocas más, todo 403 incluida la
  home. Parece límite de tasa o baneo de IP.
- **CNEL**: el tag 337 "corte-de-energia" bajó a 0 posts (antes solo 2026).
- **CELEC EP** (Decimoquinta pasada, descartado por LOTAIP): sigue sin dato
  sectorial en el sitio, pero su servidor ArcGIS sí tiene datos útiles.

## Trigésimo sexta pasada — hosts de ARCERNNR y del Ministerio de Energía y Minas, con VPN (2026-10-10)

Pedido: reintentar `controlrecursosyenergia.gob.ec` y `recursosyenergia.gob.ec`
(fallaban antes) para estadísticas de hidrocarburos, minería y electricidad,
ahora con VPN y cabeceras de navegador. Todo verificado en vivo con curl y
httpx.

### Estado de los hosts

- `recursosyenergia.gob.ec` (con y sin `www`, http y https): **NXDOMAIN**.
  Tampoco resuelve `arcernnr.gob.ec`. No es un problema de red ni de VPN: el
  dominio no existe en DNS.
- `controlrecursosyenergia.gob.ec` (y `www.`): resuelve (190.11.14.61).
  HTTPS rechaza la conexión; HTTP devuelve 200 con la página de prueba por
  defecto de CentOS-WebPanel (5.069 bytes), sin contenido. `/estadisticas/`
  da 404. No hay nada que integrar.
- **El sitio vivo es `www.ambienteyenergia.gob.ec`** (WordPress, 200, certificado
  válido). Corta la conexión a clientes sin User-Agent de navegador; con uno
  de Chrome responde normal. El mismo sitio ya estaba anotado en la
  Trigésimo quinta pasada para el BEN y el Plan Maestro.

### Qué hay y cómo se enumera

- No existe una página índice de estadísticas: `/estadisticas-hidrocarburiferas/`
  (página 1583) es un cascarón legado con contenido vacío, y las páginas
  `historico-*` solo enlazan sitios históricos muertos (`historico.mineria.gob.ec`).
- Todos los archivos estadísticos están en la biblioteca de medios, y
  `/wp-json/wp/v2/media?search=<término>&per_page=100` es público y
  paginable. La búsqueda recorre toda la biblioteca (contratos, hojas de
  vida, imágenes), así que cada sección del cliente combina varios términos
  con un filtro por nombre de archivo.
- Secciones construidas (`helpers/ministerio_energia_client.py`, expuestas
  como `fuente="energia"` de `list_archivo_secciones`):
  - `estadistica_hidrocarburos` (34 archivos): estadística hidrocarburífera
    de crudo y derivados, resúmenes, 2002-2024 con huecos (no aparecen 2012,
    2014 ni 2017; 2019 es primer semestre; 2024 es
    `ESTADISTICAS-DE-HIDROCARBUROS-2024_8.12.2025.pdf`) más
    `7.2.1-Matriz-Producción-Campo-Hidrocarburos-2024` en XLSX. Todo PDF,
    sin versión tabular salvo esa matriz.
  - `mineria_exportaciones_recaudacion` (9 documentos): informe y base XLS de
    exportaciones mineras 2024 y de recaudación tributaria minera 2024,
    fichas de indicadores, informes 2023. Las infografías PNG que comparten
    nombre se descartan.
  - `mineria_reportes_semanales` (43 PDF): "Semana N - Reporte Minería",
    julio 2020 a julio 2021 con huecos. No hay publicación posterior en
    medios.
  - `balance_energetico` (44 PDF): BEN 2018, 2019, 2023, 2024 y 2025,
    completo y por capítulos (el 2025 se presentó el 2026-09-23).
- Cada resultado trae `periodo`, tomado del primer año del nombre del
  archivo; queda vacío (p. ej. `BEN_24`, reportes semanales) en vez de
  inferirlo de la fecha de subida, que no coincide (el anuario 2024 se
  subió en diciembre de 2025).

### No cubierto (y por qué)

- Boletines estadísticos mensuales de hidrocarburos o minería del
  Ministerio: no existen en el sitio. Los de producción petrolera diaria
  son PNG de 2021-2022 (imágenes sin datos). La producción y precios
  actuales de crudo son de Petroecuador/BCE (ver Petroecuador y el
  paquete petrolero del BCE, arriba), no de este sitio.
- Catastro minero y datos de ARCERNNR (`catastro_regulatorio_*.pdf` es el
  catastro regulatorio de ARCERNNR por trimestre, no un boletín
  estadístico; no se integró). El Sistema de Gestión Minera es una IP
  (`181.211.37.232`), no verificado.
- Electricidad: la estadística sectorial y los balances siguen en
  `arconel.gob.ec` y `reportes.arconel.gob.ec` (ya integrados, ver
  `get_arconel_reporte`); CENACE tiene su propio cliente. No se duplicó.
- Archivos subidos directo al sistema de ficheros, sin pasar por la
  biblioteca de medios, no se pueden enumerar.
### ANT / siniestros de tránsito (2026-10-10)

Objetivo: datos abiertos de siniestros de la Agencia Nacional de Tránsito.

- **`www.ant.gob.ec` / `ant.gob.ec`: callejón sin salida.** DNS resuelve
  (200.107.61.30) pero el servidor corta el handshake TLS
  (`UNEXPECTED_EOF_WHILE_READING` en httpx; `schannel: failed to receive
  handshake` en curl; HTTP plano: "Empty reply"). Probado con cabeceras de
  navegador, TLS 1.2 máximo y `SECLEVEL=0`, también con el usuario en VPN.
  Mismo resultado para `www.ecu911.gob.ec`. No se inventó ninguna URL.
- **CKAN (`www.datosabiertos.gob.ec`)**: la org de la ANT es `antec` (4
  datasets: licencias de conducir emitidas, excesos de velocidad; ninguno
  de siniestros). Siniestros en CKAN: `anuario-estadisticas-transporte-siniestros-2019`
  (INEC, CSV/ODS) y `fallecidos-por-accidentes-de-transito-registradas-por-el-sppat`
  (SPPAT, 2016-2021, CSV + diccionario). Búsquedas "siniestralidad vial" y
  "causas siniestros" devuelven 0.
- **INEC / Ecuador en Cifras (ruta fiable)**: publica los siniestros con base
  en registros administrativos de la ANT, vía la API WordPress: "Siniestros
  de Tránsito" trimestral (I trim 2022 a IV trim 2025, el último publicado
  2026-05-28), "Información Histórica – Siniestros de Tránsito" y los
  anuarios "Estadísticas de Transporte" 2017-2023. Cada entrada trae
  resultados y nota técnica (PDF), tabulados (XLSX), CSV (ZIP), microdatos
  SPSS (ZIP), datos abiertos (ZIP), diccionario (XLSX) y sintaxis.
- Implementado en `helpers/ant_client.py` + `tools/search_siniestros_ant.py`:
  reutiliza `inec_client` y `ckan_client`, sin scraping nuevo. Si la ANT
  vuelve a ser accesible, valdría añadir su visor/estadísticas como tercera
  fuente.
## Trigésimo sexta pasada — CNE desbloqueado y construido (2026-10-10)

Pedido de Daniel: reintentar CNE (con VPN, headers de navegador) y, si hay
descarga masiva real, integrarlo. **Hay**, y el bloqueo de la Decimonovena
pasada ya no existe.

**Qué cambió.** Con `httpx` y el User-Agent propio del proyecto (sin
cookies ni headers especiales), `www.cne.gob.ec/` y
`/estadisticas/bases-de-datos/` responden 200 con el HTML completo, el
listado AJAX de WPDM responde 200 y las descargas también (un `.sav` de
703 KB, SPSS `$FL2 ... IBM SPSS STATISTICS`). Las páginas aún cargan un
script anti-bot (`/TSPD/`, ya no Incapsula), pero no bloquea. Puede
volver: el cliente falla con error explícito si la página no trae la lista
de procesos. `resultados.cne.gob.ec` sigue sin resolver
(`getaddrinfo failed`) y `cne.gob.ec` sin `www` da `TLSV1_UNRECOGNIZED_NAME`:
solo sirve `www.cne.gob.ec`. El CKAN nacional devolvió HTML (no JSON) a
`package_search` desde este entorno, así que no se pudo comprobar si hay
datasets del CNE ahí; no se usó.

**Estructura confirmada (19 procesos, 2002-2025).** El acordeón de nivel
superior se lee del HTML (`class="accord-handle" rel="<id>"`). Cada proceso
es una categoría WPDM con subcategorías Diccionarios, Organizaciones
Políticas (o "políticas"), Registro Electoral y Resultados. El listado es
`GET /?wpdmactask=listsub&parent=<id>&showsub=1&linktpl=link-template-default-wdc
&__wpdmacn=<nonce>`; el nonce está en un `<script>` de la página y un nonce
inválido responde `-1` (el cliente recarga la página una vez). Cada llamada
devuelve las subcategorías y los archivos de ese nivel; hacen falta 5
llamadas por proceso. Excepción: Elecciones Generales 2002 trae además una
"Resolución" (PDF) en el nivel raíz.

**Archivos.** Comprobado por `Content-Disposition`/cabecera en 5 archivos
de datos (registro electoral, resultados, diccionarios, de 2004, 2025 y
Sevilla Don Bosco 2025): todos `.sav` SPSS; el listado no dice el formato,
por eso `formato` es DESCONOCIDO. Tamaños: diccionarios 1-130 KB, registro
electoral 120-460 KB, resultados desde 4 KB (elecciones parroquiales) hasta
77 MB (constituyentes 2007), primera vuelta 2025 18 MB. El enlace de la
página trae un `&refresh=<token>`; `?wpdmdl=<id>` solo descarga igual, así
que el cliente lo quita. `HEAD` a la descarga corta la conexión: usar GET.

**Dónde encaja.** `fuente="cne"` en `list_archivo_secciones` /
`get_archivo_seccion` (mismo patrón que SGR/ARCSA: secciones = procesos,
archivos con `grupo`, `descargas`, `tamano`). No se hizo una tool de
búsqueda aparte: son 19 secciones fijas. No se parsean los `.sav`
(`preview_resource_data` no lee SPSS y el tope es 5 MB); queda como idea
abierta leerlos con `pyreadstat` si hay demanda, dependencia nueva.
## Bolsas de valores: Guayaquil (BVG) y Quito (BVQ) (2026-10-10)

Ambas publican sus estadísticas históricas como enlaces directos a XLS/XLSX,
sin login ni CAPTCHA, y responden con el User-Agent del proyecto. Código:
`helpers/bvg_client.py`, `helpers/bvq_client.py`, `helpers/bolsas_common.py`;
expuestas como `fuente="bvg"` y `fuente="bvq"` en `list_archivo_secciones` /
`get_archivo_seccion`.

### BVG (bolsadevaloresguayaquil.com)

- La home enlaza 11 archivos únicos: `/boletines/historicos/BVG_{Acciones,
  Obligaciones,PapelComercial,Titularizaciones,BonosDelEstado,NotasDeCredito,
  Cetes}.xlsx`, `dividendos-totales.xlsx`, `/boletines/valoracion/
  valores-permitidos.xlsx`, y dos `.xls` en `/ofertas-publicas/files/`
  (`vigente-en-circulacion`, `oferta-publica-saldos-vigentes`, datos de
  Decevale). Titularizaciones aparece dos veces (etiqueta "VTC").
- Estructura leída: los `BVG_*` son una hoja "Base" con una fila por
  negociación (Acciones: ~31.900 filas desde 2019, 1,4 MB; Bonos: ~40.800),
  fechas como serial de Excel. `dividendos-totales` tiene una hoja por emisor
  (la primera dice "Al 31 Julio 2026"); `valores-permitidos` dice "VIGENTE
  PARA OCTUBRE 2026"; los saldos dicen "AL 08/10/2026" y los vigentes en
  circulación "31-08-2026".
- Frescura (Last-Modified, 2026-10-10): los `BVG_*` 2026-10-08 20:35 UTC (la
  última fila de Acciones es del 2026-10-08, serial 46303); dividendos
  2026-08-05; valores permitidos 2026-10-01; saldos 2026-10-08; vigentes en
  circulación 2026-09-15.
- Problema: openpyxl rechaza la hoja de estilos de los `.xlsx` de BVG
  ("Colors must be aRGB hex values"), así que `preview_resource_data` falla
  sobre ellos. No se arregló aquí; se documenta en la tool.

### BVQ (bolsadequito.com)

- El 406 reportado para `curl` sin cabeceras no se reprodujo (2026-10-10:
  200 a curl simple, a UA de navegador y al del proyecto, en páginas y
  archivos; el sitio está tras Cloudflare). HEAD devuelve respuesta vacía, por
  eso la frescura se lee con un GET de rango de 1 byte.
- Sección Estadísticas (Joomla): ~45 archivos públicos bajo
  `/uploads/estadisticas/...` y `/uploads/mercados/emisores/...`. Los botones
  de descarga son iconos sin texto (las etiquetas son imágenes CSS), así que
  el título sale del nombre del archivo.
- Frescura: cotizaciones históricas, boletín diario, valoración diaria, sector
  público y Ecuindex 2026-10-08; boletines por valor 2026-09-10; emisiones
  renta fija 2026-10-05; `emisiones/facturas-comerciales.xls` 2024-09-10
  (hojas hasta 2023). El vector de precios diario trae fecha de valoración
  2026-10-08.
- Descartado: "Infolab BVQ" (boletín mensual, informe bursátil: las páginas no
  traen archivos; el contenido está en `bvqinfolab.com` con login) y las
  pantallas en vivo de ofertas/demandas y operaciones cerradas (no son
  descargas).

## Trigésimo séptima pasada — Comtrade, FMI, OMS, OIT y ACNUR sin key (2026-10-10)

Pedido: sumar cinco fuentes internacionales como `fuente` nuevas de
`get_serie_internacional` (sin tools nuevas), todas verificadas en vivo sin
clave, con VPN de Ecuador disponible y ritmo cuidadoso.

**UN Comtrade (`comtradeapi.un.org/public/v1/preview/C/{A|M}/HS`).**
`reporterCode=218` (Ecuador), `period`, `partnerCode`, `cmdCode`, `flowCode`
(`X`, `M` o `X,M`). Límites de la vista previa pública, todos observados:
**tope de 500 filas por llamada**; **un solo período** (`period=2022,2023` →
400 "Maximum number of periods for preview is 1"); una segunda llamada
inmediata da **429 "Rate limit is exceeded. Try again in 2 seconds."** (se
reintenta esperando los segundos del mensaje más uno); `reporterDesc`,
`partnerDesc` y `cmdDesc` vienen `null`, así que solo hay códigos. Sin
`partnerCode` devuelve todos los socios (31 filas para `cmdCode=27` en 2023).
Los códigos son M49, no ISO numérico: EE. UU. 842, India 699, Francia 251.
Prueba: Ecuador↔EE. UU. 2023, total: exportaciones USD 7.402.729.241,5 e
importaciones USD 8.286.838.550,3; mensual 202401 total exportaciones al
mundo USD 2.610.810.784.

**FMI (`api.imf.org/external/sdmx/2.1`).** `GET /dataflow/IMF.STA` lista 190
flujos (varias versiones "VINTAGE" por flujo). `GET
/data/IMF.STA,CPI/ECU.CPI._T.IX.M?lastNObservations=3` con `Accept:
application/json` devuelve SDMX-JSON 1.0 con el bloque `structure`. El orden
de dimensiones **cambia por flujo** (CPI: COUNTRY, INDEX_TYPE, COICOP_1999,
TYPE_OF_TRANSFORMATION, FREQUENCY; ER: COUNTRY, INDICATOR,
TYPE_OF_TRANSFORMATION, FREQUENCY), pero una **clave corta funciona como
prefijo** (`ECU` = todo Ecuador; CPI da 78 series), mientras que una clave con
más partes que dimensiones da 400 "has more than expected 5 dimension(s)". Por
eso el cliente usa `ECU` por defecto y devuelve el orden de dimensiones leído
de `structure` para que se pueda acotar la clave. Los `datastructure/...`
probados devuelven 204. No hay un flujo "IFS" único: tipo de cambio (`ER`),
balanza de pagos (`BOP`), dinero y banca (`MFS_*`), precios (`CPI`).

**OMS GHO (`ghoapi.azureedge.net/api`).** `/api/Indicator` (3.099
indicadores) se cachea y se busca localmente. `/api/WHOSIS_000001?$filter=
SpatialDim eq 'ECU'` devuelve una fila por año y sexo (esperanza de vida al
nacer, 2015: 78,2 total / 80,9 mujeres / 75,5 hombres). Filtros de año con
`TimeDim ge/le`. Un código inexistente da 404.

**OIT ILOSTAT (`sdmx.ilo.org/rest`).** `/dataflow/ILO?detail=allstubs` →
1.215 flujos (~560 KB; sin `detail` son 3,6 MB con descripciones HTML). El
dato `/data/ILO,DF_UNE_DEAP_SEX_AGE_RT/ECU.A...?lastNObservations=1&format=
jsondata` usa sdmx-json 2.0 (`data.structures[0]`, `data.dataSets[0]`). **La
clave debe tener exactamente tantas partes como dimensiones** (422 "Not
enough key values in query, expecting 5 got 1"); el cliente rellena con
comodines usando el número del mensaje de error y repite una vez. Desempleo
2025 (total 15+): 3,232 %.

**ACNUR (`api.unhcr.org/population/v1/population/`).** `coa=ECU` fija el país
de asilo; sin `coo` devuelve una fila de totales por año; `coo=VEN` el origen
Venezuela; `coo_all=true` una fila por origen (40 filas en 2024). Paginada
(`page`, `maxPages`, `limit` hasta 1000). **`year=2023,2024` solo devuelve el
primer año**; el rango correcto es `yearFrom`/`yearTo`. Los conteos llegan
mezclados (enteros, `"0"`, `"-"` = no disponible). 2024, origen Venezuela:
2.493 refugiados, 3.188 solicitantes de asilo, 439.097 otras personas que
necesitan protección internacional.

**Descartado/pendiente.** Ember sigue pendiente (ver ROADMAP). El FMI también
publica SDMX 3.0, no probado; Comtrade con clave de suscripción (sin tope de
500 filas ni de períodos) queda fuera por requerir key.

## Judicatura Power BI — Portal de Estadística Judicial (2026-10-10)

Se cierra el pendiente "Consejo de la Judicatura — Portal de Estadística Judicial"
(ver Vigésimo tercera pasada) reutilizando el protocolo Power BI del SUT
(`helpers/sut_powerbi_client.py`, Décima pasada).

- Cada página `fsweb.funcionjudicial.gob.ec/estadisticas/<nombre>.html` incrusta un
  `<iframe src="https://app.powerbi.com/view?r=<base64>">`; el base64 decodifica a
  `{"k": resource_key, "t": tenant}`. Las diez páginas con reporte comparten el
  tenant `a134599a-61d5-4dee-b39f-305311f215a9`: `audiencias`, `boletas`,
  `capacitaciones`, `destituciones`, `escritos`, `mediacion`, `notarial`,
  `productividadjueces`, `rematesjudiciales`, `supa`.
- **Clúster distinto al del SUT.** Estas llaves solo resuelven en
  `https://wabi-paas-1-scus-api.analysis.windows.net`; en el clúster del SUT
  (`wabi-south-central-us-c-primary-api`) devuelven 401
  `UnableToFindKeyInDBorCacheException`. Por eso el registro de indicadores
  admite un `base` opcional por entrada (default: el del SUT).
- `modelsAndExploration` y `querydata?synchronous=true` funcionan igual que en el
  SUT (sin login, cabecera `X-PowerBI-ResourceKey`). Verificado en vivo con los
  diez tableros: esquema y una consulta con filas reales en todos.
- **Layouts nuevos.** `productividadjueces` y `supa` entregan los visuales
  como documento PBIR (`exploration.explorationContent.explorationDocument`) y los
  contenedores solo traen `objectName`; el resto tiene `config` pero sus consultas
  incluyen `Aggregation` (sumas de `Contador`, etc.) que el parser original no
  leía. `get_indicador_schema` ahora lee `Aggregation` como campos
  `[suma]`/`[promedio]` y, si no encuentra nada, recorre el layout buscando
  `Entity`/`Property` (Column/Measure/Aggregation), ignorando las tablas ocultas
  `LocalDateTable_*`.
- **Resultado de una sola columna.** Con un único campo, `querydata` no usa el
  empaquetado `C`/`R`/`Ø` sino `{"G0": valor}` (el valor repetido omite la clave);
  `_decode_dsr` lo maneja.
- Campos útiles vistos: `CUB EST_CUB_AUDIENCIAS` (Provincia, Canton, Materia,
  Tipo, Estado, Periodo [Año], Contador [suma]; 2017-2026, Pichincha ~95 mil por
  año), `CUB EST_CUB_PRODUCTIVIDAD_NACIONAL_PORTAL` (Provincia, Canton, Materia,
  Juez, Tramite, `Promedio` y `Tasa de Resolucion` como medidas),
  `CUB EST_CUB_SUPA_*` (boletas, incidentes, recaudación, recaudación por IFI,
  usuarios).
- **Callejones sin salida.** `causas.html` es un stub vacío (8 KB, sin reporte ni
  enlaces). `medidasdeproteccion.html` no usa iframe sino botones que enlazan un
  reporte (`k=d740a133-…`) de **otro tenant** (`t=b720ecd0-…`, `c=4`); su llave
  da 401 `UnableToFindKeyInDBorCacheException` en los clústeres alcanzables
  (`wabi-south-central-us-c-primary`, `wabi-paas-1-scus`, `wabi-us-east2-b-primary`),
  otros hosts no resuelven o cortan la conexión. No se registra hasta hallar su
  clúster.
- Códigos de `Aggregation.Function` vistos: 0 (suma) y 1 (promedio) se exponen;
  3 y 5 aparecen sobre fechas/texto (`Corte`, `Entidad`) y se dejan como columna
  plana.

## SRI Saiku re-verificado en vivo — el servicio responde otra vez (2026-10-18)

**Qué pasó.** La Decimoctava pasada (2026-09-05) removió
`helpers/sri_saiku_client.py` y sus tres tools porque
`srienlinea.sri.gob.ec` cerraba la conexión TLS desde tres entornos
independientes. Re-verificación de hoy (pedido de Daniel: ver en vivo qué hay
en el servicio, sin asumir ninguna reconstrucción): **el dominio responde y el
OLAP está operativo**. El bloqueo de septiembre fue transitorio, no
estructural.

**Flujo real de esta instancia** (Saiku 2.6-SNAPSHOT, UI en `/saiku-ui/`):
con estado y form-encoded, no el endpoint JSON sin estado.

1. `GET /saiku/rest/saiku/session` → 200, sesión anónima
   (`{"language":"en","roles":["ROLE_ANONYMOUS"],"username":"anonymousUser"}`).
2. `GET /saiku/rest/saiku/proxy/discover` → 200, cinco cubos públicos (anidados
   en `catalogs → schemas → cubes`).
3. `GET /saiku/rest/saiku/{usuario}/discover/{connection}/{catalog}/{schema}/{cube}/{dimensions|hierarchies|measures|metadata}`
   → 200 con la metadata de cada cubo. (`/levels` no es una ruta: 404.)
4. `POST /saiku/rest/saiku/anonymousUser/query/{uuid}` con `connection`, `cube`,
   `catalog`, `schema` como **form params** → 200, `SaikuQuery` vacío
   (`mdx: "SELECT\nFROM [Boletin]"`, `type: "QM"`).
5. `POST /saiku/rest/saiku/anonymousUser/query/{uuid}/result/flattened` con
   `mdx` como form param → 200, cellset ya formateado
   (`{"cellset": …, "runtime": …, "height": …, "width": …}`). La UI de Saiku
   hace `POST …/query/{uuid}/mdx` y luego `GET …/query/{uuid}/result/flattened`.

**Por qué el cliente removido no habría funcionado ni con red** (tres bugs
independientes, ninguno relacionado con el bloqueo):

1. `query_sri_saiku_aggregate` enviaba el `ThinQuery` en JSON a
   `POST /rest/saiku/api/query/execute` → **500 siempre**. Ese endpoint sin
   estado no es el de esta instancia: cuerpo vacío → 204, cuerpo JSON → 500, y
   un cuerpo no-JSON lo rechaza el WAF (F5, `Request Rejected`) en vez de
   contestar Saiku.
2. `_normalise_cube()` buscaba `connectionName`/`catalogName`/`schemaName` en el
   primer nivel de cada ítem de `discover`; la respuesta real los anida en
   `catalogs → schemas → cubes`, así que los cinco cubos quedaban con
   `cube_id = None` y `describe`/`query` habrían fallado con "El cubo no tiene
   un identificador completo".
3. `_safe_identifier()` rechaza `(`, `)`, `'`, `;` y **73 de las 83 medidas de
   los cinco cubos llevan paréntesis** en el nombre (`TOTAL DEL ACTIVO (399)`,
   `IMPUESTO CAUSADO (601)`): D101 27/27, D104 23/23, D103 23/26. Solo los seis
   campos de recaudación, `TOTAL RUCS` y las tres medidas de doble tributación
   de D103 se libran. En la práctica el tool no habría podido consultar casi
   nada.

**Inventario de los cinco cubos** (verificado hoy):

| Cubo | Qué mide | Medidas | Dimensiones |
|---|---|---|---|
| `recaudacion/Recaudacion/Recaudacion/Boletin` | recaudación tributaria | 6 (`VALOR_RECAUDADO`, `VALOR_EFECTIVO`, `VALOR_NOTAS_CREDITO`, `VALOR_COMPENSACIONES`, `VALOR_SENAE`, `VALOR_TBC`) | actividad económica, clase / gran / tipo de contribuyente, impuesto (grupo → subgrupo → impuesto), fecha de recaudación (año/mes), fecha fiscal (año/mes), provincia/cantón |
| `declaracion101/Declaracion/Declaracion/D101` | declaración anual de renta de sociedades | 27 (activo, pasivo, patrimonio, ingresos, ventas 12 %/0 %, exportaciones, costos, gastos, utilidad/pérdida, 15 % trabajadores, deducciones, impuesto causado) | actividad económica, año fiscal, clase / gran / tipo / estado de contribuyente, provincia/cantón, pertenece a grupo económico |
| `declaracion104/Declaracion/Declaracion/D104` | IVA declarado | 23 (ventas gravadas, 0 % y de activos fijos, exportaciones de bienes y servicios, adquisiciones e importaciones gravadas y 0 %, impuesto causado, percepciones, retenciones, tarifa variable) | actividad económica, año fiscal (año/mes), clase / gran / tipo / estado, provincia/cantón, grupo económico |
| `declaracion103/Declaracion/Declaracion/D103` | retenciones en la fuente | 26 (códigos 270/320/500/…/1495, total retenido, total pagado, doble tributación, paraíso fiscal) | actividad económica, período fiscal (año/mes), clase, comercio exterior, estado, tipo/subtipo, provincia/cantón |
| `Contribuyentes/Contribuyentes/Contribuyentes/Contribuyentes` | registro de RUC | 1 (`TOTAL RUCS`) | actividad económica, clase, estado, tipo/subtipo, comercio exterior, fecha de inscripción (año), provincia/cantón |

Los cubos de declaración responden desde 2020 (hasta el año en curso);
`Contribuyentes` trae años sueltos desde 1900 y el nivel de fecha fiscal de
recaudación tiene residuos desde 1900 (2.103 USD en 1900), así que el corte
confiable de todo el servicio empieza en 2019.

**Cifras verificadas hoy** (muestras, no catálogo; todas en USD):

- Recaudación por año de recaudación: 2020 12.381.844.579 · 2021 13.976.164.008
  · 2022 17.161.895.891 · 2023 17.419.676.814 · 2024 20.131.290.048 ·
  2025 21.500.870.934 · 2026 18.771.814.243 (año en curso).
- Recaudación acumulada por grupo: IVA 59.357.973.945; renta global
  39.406.542.374; salida de divisas 8.175.323.907; consumos especiales
  5.332.185.596; contribuciones 3.764.500.211; mineras 1.683.240.435.
- Recaudación por provincia: Pichincha 60.199.956.676; Guayas 37.875.418.937;
  Azuay 5.791.324.281; Zamora Chinchipe 3.759.080.150 (por encima de Manabí,
  2.422.006.607, y de Tungurahua, 1.968.195.444: coincide con el grupo minero y
  con cuánto pesa la minería en esa provincia — hipótesis, no dato del cubo).
- RUC: 7.128.219 en total (personas naturales 6.557.162 + sociedades 571.057);
  por estado, activos 3.060.792, pasivos 663.523, suspendidos 3.403.904.
  Inscripciones: 2019 474.635; 2020 197.416 (caída pandémica); 2021 249.996;
  2022 294.743; 2023 267.895; 2024 253.832; 2025 290.918; 2026 236.497.
  Por provincia: Pichincha 1.760.853; Guayas 1.712.037; Manabí 563.057; Azuay
  361.300.
- D101 (sociedades, por año fiscal): activo 311.135.898.277 (2020) →
  438.082.865.179 (2025); ingresos 140.132.918.808 → 236.793.278.156;
  utilidad 11.679.152.144 → 22.620.778.449. El 2026 trae apenas 372.511.736 de
  activo: son las declaraciones ya presentadas, no un año completo.
- D104 (IVA): ventas y exportaciones 163.402.710.224 (2020) → 268.243.827.150
  (2025); impuesto causado 4.130.012.827 → 7.672.713.372.
- D103 (retenciones): total retenido 2.873.294.366 (2020) · 3.976.505.714 (2023)
  · 4.168.641.076 (2024) · 3.654.856.509 (2025). Total pagado 2.473.217.618
  (2020).

**Solapamiento con lo que el catálogo ya sirve (verificado hoy).** Casi todo lo
del cubo de recaudación y del de RUC ya está en archivos oficiales que el
proyecto alcanza: la biblioteca del SRI
(`search_archivos(fuente="sri_recaudacion")`) publica `Recaudación por impuesto
provincia y cantón` (XLSX con una hoja `BDD` de 59.000 filas: año, provincia,
cantón, mes, grupo de impuesto, impuesto, **gran contribuyente** y recaudación),
`Recaudación por actividad económica` (hoja `BDD` con año, mes, código de sección
y de grupo CIIU) y `Estadísticas de Recaudación` mensual; los 127 datasets del
SRI en CKAN (`Recaudación de Impuestos`, `Ventas_Compras`, `Contribuyentes
Activos Catastro`, `Inscripciones Catastro`, cada uno con recurso **CSV**)
cubren 2017-2026. O sea: el corte por provincia/cantón/impuesto/gran
contribuyente y el de actividad económica ya son oficiales, y con más historia
que el cubo (2017+ contra 2020+). Lo único que el cubo aporta y no apareció en
el catálogo es `D101` (balance y estado de resultados de sociedades por
actividad, provincia y año) y `D103` (retenciones), más los cortes por
`PERTENECE GRUPO ECONOMICO` y clase/tipo/subtipo de contribuyente y el detalle
CIIU de 6 dígitos.

**Límites reales del servicio, medidos hoy.** De ~20 ejecuciones POST, dos
cayeron con `Server disconnected without sending a response` (en una misma
corrida) y **la misma consulta respondió al reintentar** en 11-16 ms; las que
cayeron no eran más pesadas que las que pasaron (`SUBGRUPO` con 28 miembros,
provincia con 26, año fiscal con 43). El síntoma de septiembre reaparece de vez
en cuando pero **no correlaciona con el peso de la consulta**, así que
reconstruir exigiría reintentos, no consultas más chicas. Aparte: un `TOPCOUNT`
sobre el nivel `IMPUESTO` completo del boletín (miles de miembros) excedió los
35 s de timeout del cliente; el flujo con estado **crea un objeto de consulta
del lado del servidor en cada ejecución** (`GET /rest/saiku/anonymousUser/query`
lista los que dejó este mismo probe), así que un rebuild tendría que crearlos y
borrarlos; y todo va detrás de un WAF (F5) sobre un Saiku 2.6 sin contrato ni
documentación, que ya dejó el dominio entero inalcanzable una vez.

**No hay microdatos ni PII.** Los cinco cubos son agregados: ninguna dimensión
tiene un miembro identificador —sin RUC, cédula, nombre, dirección ni correo—
y el grano más fino es cantón (226), código CIIU de 6 dígitos (1.850), clase /
tipo / subtipo / estado de contribuyente, los «SI/NO» de gran contribuyente y
grupo económico, código de impuesto y año/mes. Las medidas son sumas o un
conteo (`TOTAL RUCS`), nunca filas de contribuyente; la celda más chica del
cubo de RUC tiene 3 contribuyentes (por cantón; mínimo 16 por provincia).
Matiz honesto: los cubos de declaración no traen medida de conteo ni supresión
visible de celdas chicas, así que un cruce deliberadamente fino (actividad ×
cantón × mes) podría quedar dominado por uno o pocos contribuyentes — el riesgo
de revelación de cualquier tabla agregada publicada, no microdatos, y no
verificable desde el propio cubo. Aparte, `GET /rest/saiku/api/repository`
responde 200 sin autenticar y devuelve las seis consultas guardadas del SRI
(`Declaracion104_Mensual`, `Recaudacion_*`, todas del 2024-11-14) como
definiciones XML: consultas publicadas, sin dueño, usuario ni datos.

**Decisión (2026-10-18): no se reconstruyen.** El valor real se reduce a los
agregados de declaración (`D101`/`D103`) y a un par de cortes que ya se
aproximan con archivos oficiales, a cambio de un servicio sin contrato que se
cayó una vez, que ensucia su propio repositorio de consultas en cada llamada y
que exigiría reintentos y limpieza. Si algún día pesa el hueco de `D101`/`D103`,
reconstruir **una** tool parametrizada (`query_sri_estadisticas` con cubo /
filas / medida), no las tres, con grano por defecto provincial o de sección.

## Supercías — cobertura por año del Ranking de Compañías (2026-10-22)

**Pregunta.** `search_ranking`/`get_financials` solo cubrían los últimos cinco
años fiscales porque el build borraba el resto. ¿Desde qué año publica
Supercías el ranking y los estados financieros, y con qué huecos?

**Fuentes revisadas en vivo** (desde Canadá, sin proxy; el portal respondió
200 en todas):

- `appscvsmovil.supercias.gob.ec/ranking/reporte.html` enlaza
  `recursos/bi_ranking.csv` (373.891.466 bytes, `Last-Modified` del 22-10-2026,
  se regenera a diario), las tablas auxiliares (`bi_compania.csv`,
  `bi_segmento.csv`, `bi_ciiu.csv`, `indicadores_sector.csv`), el PDF
  `referencia_indicadores.pdf`, un tablero Power BI embebido y un Excel por año
  en `recursos/archivos/ranking_<año>.xlsx`.
- Los Excel anuales existen para **2010-2025** (4,8 MB el de 2010, 18 MB el de
  2025); `ranking_2005` a `ranking_2009` y `ranking_2026` dan 404. El listado
  de `recursos/` y de `recursos/archivos/` da 403.
- El Excel de 2010 trae 51.962 filas: solo las compañías con posición, más
  nombre, tipo, región, provincia, ciudad, tamaño y la posición del año
  anterior. Es un subconjunto del CSV (51.893 filas con posición en 2010), no
  una fuente con más años ni más filas. No se usa.

**`bi_ranking.csv` es la fuente con la historia más larga: años fiscales
2008-2025, sin huecos.** 1.676.986 filas, una por compañía y año (ningún
`expediente` repetido dentro de un año), 54 columnas, 0 filas malformadas.

| Años | Filas | Qué columnas traen datos |
|---|---|---|
| 2008 | 136.048 | Solo tamaño: ingresos por ventas, activos, patrimonio, utilidad antes de impuestos, impuesto a la renta, empleados, posición. **Sin CIIU** (`ciiu_n1`/`ciiu_n6` vacías). |
| 2009 | 142.978 | Lo mismo que 2008 más CIIU. |
| 2010-2017 | 42.357-69.980 por año | Lo anterior más ingresos totales, utilidad del ejercicio, utilidad neta y segmento. **Sin ratios.** |
| 2018-2025 | 78.214-154.690 por año | Las 54 columnas, incluidos los ~38 ratios financieros. |

- **Filas sin posición.** Entre 2008 y 2018 hay compañías listadas sin
  `posicion_general` ni `id_estado_financiero` (82.821 en 2008, 88.156 en
  2009, 12.384 en 2010, 15.326 en 2011, unos cientos por año entre 2012 y 2017,
  4.965 en 2018; ninguna en 2019-2024 y 30 en 2025). Todas tienen ingresos y
  activos en cero, pero muchas sí traen `n_empleados`. Son compañías que no
  presentaron estado financiero ese año: se conservan (el dato de empleados es
  real), se ordenan al final del ranking y `get_financials` las marca como
  "sin estado financiero presentado".
- **Saltos de cobertura.** 2008-2009 tienen el doble de filas que 2010 por esas
  filas sin estado financiero. Las compañías con posición bajan en 2012
  (41.785, frente a 54.654 en 2011) y desde ahí crecen cada año hasta 154.660
  en 2025.
- **`indicadores_sector.csv`** (promedios sectoriales por CIIU nivel 1) solo
  cubre 2018-2023, 21 sectores por año.
- **Nada anterior a 2008.** Ni el CSV ni los Excel ni la página citan años
  previos; el tablero Power BI no se revisó (cubre el mismo ranking).

**Qué cambió en el proyecto.** El build conserva todos los años
(`ECUADOR_MCP_SUPERCIAS_YEARS=N` limita a los últimos N para hosts con poco
disco). Build completo medido: 222 s con buena conexión, base de 388,5 MB
(antes ~220 MB con cinco años); los topes de descarga (1 GB por archivo, plazo
total) y el mínimo de 2 GB libres siguen bastando. El build rechaza ahora una
base con un año faltante en medio del rango. `search_ranking` y
`get_financials` validan el año pedido y responden con la lista de años
disponibles (`2008-2025`); ordenar por un ratio antes de 2018 o filtrar por
CIIU en 2008 da un error que explica la falta de datos. `get_financials` suma
`desde`/`hasta`. Una base de la versión anterior (cinco años) se sigue
sirviendo mientras se reconstruye.

## Sector eléctrico — re-verificación al construir (2026-10-26)

Se construyeron los puntos 1, 5 y 6 del ranking de la Trigésimo quinta pasada
(ArcGIS de ARCONEL/CELEC, cortes de mantenimiento, páginas de ARCONEL). Lo que
cambió desde 2026-09-29, verificado desde una IP residencial de Canadá:

- **`geoportal.arconel.gob.ec:6443` no acepta conexiones** (timeout en TCP con
  curl y httpx; DNS resuelve a 190.11.14.51). `reportes.arconel.gob.ec` falló
  el handshake TLS ese mismo día, mientras `arconel.gob.ec` respondía 200. No
  se sabe si es caída o geobloqueo nuevo. Las copias en Esri
  (`services3.arcgis.com/5Gdbxgyani9QGxyU`) sí responden: `resumen_balance_energia`
  (6.078 filas, pero **2024 solo llega a abril**: 80 filas de ene-abr),
  `resumen_facturacion` (35.546), `CENTRALES` (355, no 730), `LINEAS1` (604),
  `SUBESTACIONES` (1.381) y `Áreas_de_Prestación_de_Servicio_Eléctrico` (20).
  Los campos `*MV` son el total móvil de 12 meses. Los textos vienen con
  doble codificación en partes ("CNEL-BolÃ­var").
- **CELEC**: `SNT_03_2025` tiene 9 capas; `PUNTOS_SE` (93) duplica
  `SUBESTACION` (93). El portal lista además ~25 servicios Survey123
  (`_form`/`_results`), `encuesta_percepcion_social` y `PREDIOS_shp`, que se
  dejaron fuera.
- **EEASA** movió los avisos a `/trabajos-programados/` (tarjetas `card-body`
  con `Fecha / Horario / Sector / Motivo`, agrupadas bajo un `h4` de motivo
  general); `/suspensiones-programadas/` devuelve 200 con "Page not found".
  `/cronograma-de-mantenimientos/` solo tiene un título de fecha, sin datos.
- **Emelnorte**: de los 100 posts más recientes de la categoría 7, 26 publican
  el horario solo como imágenes en una galería (mantenimientos de
  subestación); los otros 74 siguen el formato de texto. Algunos traen
  `FECHAS` y `: lunes …` en líneas separadas, y unos pocos dejan
  `SECTORES AFECTADOS:` vacío.
- **ElecGalápagos** usó tres formatos: `Fecha:` + `De 09H00 a 12H00` por
  trabajo (actual), `Hora:` / `Sector:` / `Actividades:` con guion largo
  (`01h00 – 05h00`), y uno sin etiquetas (`Viernes 14/08/2026`, `08H00 a
  12H00`), además de `Fecha de inicio`/`Hora de Fin` para trabajos nocturnos.
  Sobre los 100 posts más recientes, 117 filas y una sola sin horario (errata
  `11h0` en la fuente).
- **ARCONEL páginas**: el BNEE vigente ya es `BNEE_julio_2026.xls`; las
  páginas de tarifas suman 41 PDF bajo encabezados `AÑO 2026/2025/2024`; el
  arreglo `TEMAS` sigue con 51 ítems en 10 temas (uno sin `.pdf` en el
  enlace); los mapas se agrupan por tema (generación, transmisión,
  distribución), no por año.

## Supercías — promedios sectoriales, ratios en cero y escala (2026-10-27)

**Pregunta.** Un proyecto derivado reportó que los promedios sectoriales
guardados no sirven, que los ratios no calculados aparecen como 0 y que tres
ratios no tienen una escala coherente. Se verificó sobre la base local
(años 2021-2025, construida el 2026-10-05 desde `bi_ranking.csv`).

**Promedios sectoriales.** `indicadores_sector.csv` trae medias simples. En
manufactura (C) 2023: liquidez corriente 23,70 y margen bruto -1.245,28, contra
medianas de 1,48 y 0,41 entre las 8.863 compañías del sector con ratios (sin
contar los ceros). Unas pocas compañías con valores extremos dominan la media.
El build ya no descarga ese archivo y calcula p25/mediana/p75 de cada ratio
por sector CIIU nivel 1 y año (tabla `cuartiles_sector`, mínimo 5 compañías).
Con las reglas de abajo, C 2023 queda en liquidez corriente 0,96 / 1,48 / 3,23
(n = 6.396) y margen bruto 0,23 / 0,41 / 0,81 (n = 5.875).

**Ceros que significan "no calculado".** En comercio (G) 2023 el 85,5% de las
compañías tiene `margen_operacional` = 0; en C, el 81,2%. Entre las compañías de
2023 con ventas, activos y patrimonio mayores a 0 (72.991), la proporción de
ceros va del 0% (`apalancamiento`, siempre ≥ 1) al 85% (`per_med_cobranza`),
con `margen_operacional` en 80% y `margen_bruto` en 1,4%. Hay ceros reales:
`end_largo_plazo` es 0 en el 64% (compañías sin deuda de largo plazo) e
`impac_carga_finan` en el 78% (sin gastos financieros o redondeados a 0,00:
Supercías publica los ratios con dos decimales). Por eso no se anulan todos los
ceros. Un 0 pasa a NULL cuando:

- la fila no tiene ningún ratio (sin estado financiero, o todos los ratios en
  0: 1.736 filas en 2023);
- el denominador del ratio en la fila es 0 (ventas, activos o patrimonio);
- el ratio no puede valer 0 en una compañía en operación: liquidez corriente,
  prueba ácida, endeudamiento del activo fijo, cobertura de intereses,
  apalancamiento y apalancamiento financiero, las tres rotaciones, períodos
  medios de cobranza y pago, margen bruto y margen operacional.

Con eso, el 85,6% de `margen_operacional` de G 2023 queda en NULL. Las dos
pasadas (NULL y cuartiles) tardan 24 s y 12 s sobre cinco años.

**Escala de tres ratios.** Ni siquiera la mediana es coherente:

| Ratio (valores ≠ 0) | 2021 | 2022-2025 |
|---|---|---|
| `margen_operacional` | p25/mediana/p75 0,03 / 0,07 / 0,19 (fracción) | cerca de -25 / 2-3 / 70-90 |
| `per_med_cobranza` ("días") | mediana 18.607 | mediana 735-1.041 |
| `per_med_pago` ("días") | mediana 36.887 | mediana ~17.200-17.900 |

`margen_operacional` cambia de escala en 2022, pero no a porcentaje: el margen
recalculado con ventas, costo de ventas y gastos de administración y ventas da
un p75 de ~0,11 en 2023, no 0,70, y en grandes compañías de comercio valores
como -33,99 o -320,08 corresponden a márgenes operativos positivos de 6-7%. Los
dos períodos tampoco guardan un factor fijo con 365 / `rot_cartera` (la razón
entre ambos va de 2 a 56 entre el p25 y el p75). No hay conversión que los
recupere: se conservan como los publica Supercías y se marcan en la
descripción de los tools, en `get_sector_benchmark` y en las notas de
`search_ranking` al ordenar por ellos.

**Reconstrucción interrumpida.** El build se lanzaba con `subprocess.Popen`
sin desacoplar, así que cerrar un cliente stdio en Windows lo mataba junto al
servidor; el lock ya guardaba el PID, pero solo se miraba su antigüedad
(45 min). Ahora el build se lanza en su propia sesión (POSIX) o fuera del job
object del cliente (Windows, si el job lo permite; si no, solo desacoplado y
con aviso en el log), y un lock cuyo PID ya no corre se libera al instante.

**Certificado de mercadodevalores.** El "válido hasta 2026-11-05" de
`helpers/tls.py` es el de `datosabiertos.gob.ec` (2026-08-07 a
2026-11-05, correcto). `mercadodevalores.supercias.gob.ec` usa otro,
`*.supercias.gob.ec` de Sectigo, válido del 2026-08-19 al 2027-03-05; ambos
revisados en vivo.

## Trigésimo sexta pasada — ARCONEL ArcGIS, gacetas del MSP y Superbancos (2026-11-04)

**ARCONEL, servidor propio.** `geoportal.arconel.gob.ec:6443/arcgis/rest/services`
(ArcGIS 10.91) vuelve a responder, anónimo, maxRecordCount 1000, paginación y
estadísticas soportadas; texto en UTF-8 limpio. Falta el intermedio TLS (ya
cubierto por `arconel.gob.ec` en `_OS_TRUST_HOST_SUFFIXES`). En
`ServDashboards`: `CENTRALES_PRODUCCION` y `CENTRALES_COMBUSTIBLES` (capa 1,
HISTORICO, 220.121 filas, ene 1999-ago 2026; la capa 0 tiene el mismo
esquema con menos centrales antes de 2018). Mayo-diciembre de 2024 falta en
ambas copias. El año se llama `AnioProduccion` en producción y `Anio` en
combustibles y alumbrado. `LUMINARIAS/2` (52.837 filas, códigos de empresa y
provincia sin nombres), `CENTRALES/0` (730), `DISTRIBUCION_INFRAESTRUCTURA/0`
y `/1` (568 subestaciones, 428 líneas). `DISTRIBUCION_TRANSACCIONES` (0, 2, 3,
4) y `RESUMEN_FACTURACION/0` cargan metadatos pero responden 400 a toda
consulta, también en MapServer: las copias de `services3.arcgis.com` siguen
siendo la fuente de facturación y balance. `SERVMAE` y `portal` solo
duplican capas de mapa. `outStatistics` con `groupByFieldsForStatistics`
funciona: neto nacional 2025 = 37,8 TWh en una consulta.

**MSP, todas las gacetas.** `/wp-json/wp/v2/pages` no devuelve nada; con
`/posts?search=gaceta` paginado (124 resultados, 2 páginas) salen las 110
páginas de archivo de todas las series, sin necesidad de otros términos.
Cada serie usó dos o tres familias de slug, así que se clasifica con una
regex por serie. 18 series, ~3.500 PDF tras deduplicar por URL; 126 enlaces
apuntan a `instituciones.msp.gob.ec`, que no responde (la página 2012 de
Indicadores queda vacía y SIVE-Alerta pierde la mitad). Convenciones de
semana vistas: `SE-NN`, `SENN`, `SE_-NN`, `SEM-NN`, `SEMANA-NN`, `S20`,
`gaceta_brotesSE31`, número suelto (`ETV_Gaceta_42`, `5.-Gaceta-brotes-41`,
`ETAS-52`), año abreviado al final (`VECTORES-10_20`), sufijo de duplicado
pegado (`SE-341` = 34) y rangos acumulados (`SE-01-53`, `SE-01-SE45`,
`Lepra-SE-01-03`). Hay rutas `/wp-content/uploads/downloads/AAAA/MM/` y dos
enlaces `//www.salud.gob.ec/...`. El sitio devuelve 503 tras una ráfaga de
pedidos: concurrencia 3 y un reintento por página.

**Superbancos, resto del portal.** La API WordPress lista 59 páginas. Desde
esta fecha `admin-ajax.php?action=shareonedrive-get-filelist` responde 200
vacío salvo con `Origin: https://www.superbancos.gob.ec` o `Referer` de la
página; sin eso las secciones OneDrive ya construidas volvían solo con sus
tablas estáticas. El árbol del widget es perezoso: las subcarpetas de
segundo nivel (CAPCOL: año → CAPTACIONES/COLOCACIONES) aparecen solo en la
respuesta de su carpeta padre. Secciones nuevas: Indicadores de Solidez
(`/volumen-de-credito-2/`: un XLSX acumulado por año, ~9 MB, hojas BAL, PYG,
INDIC CARTERA, INDICAD, CAMEL, tablas FSI del FMI, ~293 columnas mensuales
desde 2003), Volumen de Crédito (con rama por género, ZIP de 4-27 MB, un
XLSB), Boletines de Series (8 páginas por tipo de entidad), boletines
mensuales de otras entidades (6 páginas, estático 2000-2021 + OneDrive),
CAPCOL (3 páginas), Finanzas Verdes, Seguridad Social (2 páginas) y
Estudios (10 widgets dentro de pestañas "advanced tabs" de Essential
Addons: el título del widget es el de la pestaña). `/visualizadores/` solo
tiene embeds Power BI; balances generales y patrimonio técnico son
formularios PrimeFaces (`bsf.jsf`, `bss.jsf`, `efpt.jsf`) en
`appweb.superbancos.gob.ec`. La mayoría de los archivos de series pasa de
5 MB.

## Trigésimo séptima pasada — formularios de Superbancos, Turismo, IGM y Registro Oficial (2026-11-04)

**Superbancos, balances y patrimonio técnico: descartado por captcha.** Las
páginas WordPress `balances-generales`, `balances-generales-3` y
`patrimonio-tecnico` incrustan
`appweb.superbancos.gob.ec/gen/publico/reportes/{bsf,bss,efpt}.jsf`. Los tres
son PrimeFaces con `javax.faces.ViewState` y combos en cascada por AJAX
(`tipoInstitucion` → `institucion` → `anio` → `mes` → `formato`, PDF o
`application/vnd.ms-excel`; en `efpt` el orden es año → mes → tipo). `bsf`
lista 19 tipos de institución (bancos privados nacionales `3`, cooperativas
`19`, mutualistas `14`, públicas `1`…), `bss` 4 de seguridad social y `efpt`
años 2002-2026. El botón Descargar va detrás de un widget reCAPTCHA v2
(`form:captcha`, sitekey de Google) en los tres formularios. Por la misma
política que SERCOP y SENESCYT, no se automatiza; los indicadores de
solidez y los boletines ya construidos cubren buena parte del contenido.

**Ministerio de Turismo: el dominio ya no existe.** `servicios.turismo.gob.ec`,
`turismo.gob.ec` y `www.turismo.gob.ec` dan NXDOMAIN (8.8.8.8, 1.1.1.1 y el
resolvedor local); el ministerio se fusionó con Producción (Decreto 60,
2025) y el trámite de gob.ec todavía enlaza la URL muerta. El sucesor es
`https://www.produccion.gob.ec/boletin-de-cifras-sector-turismo/` (post
15593): boletines mensuales en PDF de noviembre 2025 a septiembre 2026
(~33 páginas: barómetro ONU Turismo, entradas y salidas con tabla por
nacionalidad, ocupación en feriados, visitas a áreas protegidas, catastro
de 36.017 establecimientos, más cifras del BCE, INEC y SRI). Sin XLSX ni
CSV. La API de medios de WordPress enumera los PDFs con su URL real
(`/wp-json/wp/v2/media?search=turismo&per_page=30&_fields=date,source_url,mime_type`),
mejor que el post, cuyos enlaces pasan por acortadores (goo.su,
acortar.link, lix.li, este último con TLS roto). HEAD de un boletín: 200,
`application/pdf`, ~2,3 MB. Construible como listado de archivos +
`read_pdf`; las tablas habría que sacarlas del PDF.

**IGM Geoportal: geoservicios abiertos, GeoServer.** El host es
`www.geoportaligm.gob.ec` (no existen `geoportal.igm.gob.ec` ni
`www.igm.gob.ec`). WFS 2.0.0 con salida `application/json`, `SHAPE-ZIP` y
`csv`, sin login:

| Endpoint | Capas | Espacios de trabajo |
|---|---|---|
| `/nacional/wfs` (y `/nacional/wms`) | 68 | `nacional_2024` (37: límites, poblados, vías, ríos, curvas de nivel, ZEE…), `igm` (31) |
| `/50k/wfs` (y `/50k/wms`) | 629 | `actualizada` 207, `galapagos50k` 168, `igm` 130, `igm_reservada` 124 |
| `/25k/wfs` | 164 | `igm` |
| `/geoserver/ows` | WMS 15, WFS 1 | solo `fiscalizacion:fiscalizacion` |

`igm_reservada:*` responde 401 (reservada); 1:50.000 y 1:25.000 son
abiertas; lo catastral solo aparece como huellas de contratos. Ejemplo:
`/nacional/wfs?service=WFS&version=2.0.0&request=GetFeature&typeNames=nacional_2024:poblado_p_2024&count=1&outputFormat=application/json`
→ 200 JSON, `numberMatched: 1340`. CRS nativo EPSG:32717;
`srsName=EPSG:4326` funciona. Una sola provincia pesa 1,5 MB, así que hace
falta tope de tamaño. Los WMS en cascada de `/geoserver` (`mapabase:*`)
fallan en GetMap (el servidor no se alcanza a sí mismo); los teselas WMTS
cacheadas sí responden. Las descargas libres 1:1M del portal son `.rar`
(descartado). Encaja en `search_capas_geo`/`get_capa_geo_datos` como
cliente WFS, igual que INAMHI/SIPA.

**Registro Oficial: listado por AJAX abierto.** WordPress 6.7 + Divi, sin
WAF ni captcha; la API REST pide autorización (401) pero
`POST /wp-admin/admin-ajax.php` con `action=get_term_post_kilur_con_imagen`
responde sin sesión. Parámetros: `year_id` (2026=2002, 2025=2000; mapeo en
`data-year-id` de la página de producto, 26 años desde 2001), `mes_id`
(octubre=1988, noviembre=1989, compartido entre años), `name_folder`,
`page` (12 por página) e `id_carpeta` por tipo: 1954 Registro Oficial, 1991
Suplementos (todos los niveles), 1992 Edición Especial, 1995 Constitucional,
1994 Jurídica, 1993 Índice Mensual. Devuelve `{"success":true,"data":"<html>"}`
con tipo, número ("Año II - Nº 381"), fecha, páginas y enlace. No hay filtro
por día: se pide el mes y se pagina (los suplementos de octubre 2026 son
11 páginas). Para 2026-10-01: RO Nº 381 (49 pp.), Primer a Sexto Suplemento
y Ediciones Especiales 1673-1675. El PDF vive en
`esacc.corteconstitucional.gob.ec/storage/api/v1/10_DWL_FL/<base64({"carpeta":"ro","uuid":"<uuid>.pdf"})>`:
200, `application/pdf`, sin login, sin `Content-Length` y sin soporte de
Range (el tope de 5 MB se aplica descargando). La búsqueda propia del sitio
(`?s=`) no se probó.

## Trigésimo octava pasada — fuentes económicas candidatas (2026-11-07)

Revisión en vivo de siete pistas económicas que no figuraban en el ROADMAP,
desde una conexión residencial en Canadá (sin proxy).

**CFN (Corporación Financiera Nacional): construible.** `cfn.fin.ec/estadisticas/`
no publica archivos: es un Power BI público ("publish to web",
`app.powerbi.com/view?r=...`, recurso `bd2e40e9-243f-4d44-94b9-720388d3a408`,
tenant `17888ad5-...`). La clave no resuelve en los clústeres del SUT ni de
la Judicatura (401 `UnableToFindKeyInDBorCacheException`); la ruta
`/public/routing/cluster/{tenant}` en `wabi-south-central-us-api` devuelve
`FixedClusterUri` = `wabi-south-central-us-redirect`, y
`modelsAndExploration` responde 200 en `wabi-south-central-us-api`. Doce
páginas: Inicio, Ubicación, Líneas de crédito, Operaciones y monto por
provincia, Inclusión, Estados financieros (2), Inversiones, Garantías
otorgadas y cuatro del Fondo Nacional de Garantías (FNG). Encaja como
`fuente="cfn"` en `list_catalogo`/`get_sut_indicador_schema`/
`query_sut_indicador` reutilizando `helpers/sut_powerbi_client.py` con su
propio clúster. La biblioteca de medios de WordPress solo tiene un PDF suelto
("FNG ESTADISTICA Marzo 2025").

**FEDEXPOR "Reporte Estadístico Expordata": construible, confirmado de
nuevo.** `fedexpor.com/inteligencia-comercial/reporte-expordata/` responde
200 y lista 16 informes mensuales en Google Drive (`drive.google.com/file/d/...`),
sin login. Es comercio exterior mensual que SENAE no publica abierto.
Listado de archivos + `read_pdf` sobre el PDF de Drive (habría que pasar el
enlace de vista a descarga directa, `uc?export=download&id=`).

**AEADE: construible, confirmado de nuevo.** Boletines mensuales de venta de
vehículos en `aeade.net/boletines-de-prensa-venta-de-vehiculos/`: 73 descargas
por el plugin Simple Download Monitor (`?sdm_process_download=1&download_id=`).
Anuarios en PDF directos en `/anuario/` (2020, 2021, 2022, 2024, 2025). El
"Boletín de facturación del sector automotor" ya no enlaza archivos.

**Enterprise Surveys (Banco Mundial): bajo valor.** La API del Banco Mundial
la expone como fuente 13 (115 indicadores: soborno, crédito, mujeres en la
propiedad, exportación...), así que entraría en `get_serie_internacional`
con el cliente WDI cambiando `source`. Pero la fuente se actualizó por
última vez el 2022-03-25: para Ecuador solo trae la ronda 2017 y muchos
indicadores vacíos; la ronda 2024 está en el sitio, no en la API.

**BCE cuentas regionales: ya cubiertas.** `search_bce_paginas(catalogo=
"cuentas_nacionales", query="provincial")` devuelve "Cuentas Nacionales
Regionales — serie histórica provincial y cantonal" y los cuadros anuales
regionales. El listado de directorio `contenido.bce.fin.ec/.../CuentasProvinciales/`
da 403, pero no hace falta.

**BDE (Banco de Desarrollo del Ecuador): bloqueado.** `bde.fin.ec` responde
con el desafío de Imperva/Incapsula (`_Incapsula_Resource`) a cualquier
petición, también a la API de WordPress. Igual que con los captchas, no se
automatiza.

**PRO ECUADOR: sin datos estructurados.** El sitio tiene estudios de
inteligencia comercial y fichas, no series; la biblioteca de medios solo
devuelve imágenes con "estadística" en el nombre (2019). Las estadísticas
de comercio exterior ya llegan por Comtrade, BCE y, si se construye, FEDEXPOR.

**SCPM (Superintendencia de Control del Poder de Mercado): fuera de línea.**
`www.scpm.gob.ec` y `scpm.gob.ec` resuelven a `127.0.0.1`/`::1` también en
8.8.8.8 y 1.1.1.1: el DNS público apunta a localhost, así que no hay sitio
que leer hasta que lo corrijan.

## Trigésimo novena pasada — ministerios: MSP, MINEDEC, MIT, vivienda, Gobierno, Interior, ARCOTEL y LOTAIP (2026-11-07)

Tres revisiones en paralelo desde Canadá (curl, más el navegador para
Interior). Lo construido está en el ROADMAP (§ Ministerios: segunda pasada).

**MSP.** El sitio no está "vacío fuera de CKAN", como decía una nota de
2023: tiene (1) los precios techo de medicamentos del Consejo de Fijación
de Precios, ~110 revisiones en XLSX desde 2016, listadas por la API de
medios; (2) su propia organización de ArcGIS Online (dueño `mps_unfpa`,
org `mrexCE3lvn5U08zq`, 204 ítems públicos) con el registro de
establecimientos de la red pública e indicadores de salud sexual y
reproductiva por cantón; (3) recursos Nextcloud "Datos Abiertos" en
`almacenamiento.msp.gob.ec` (COVID, consulta externa, vacunas, emergencias,
laboratorio) que no responden desde Canadá, posiblemente la fuente más rica.
Los 7 Power BI de `informacion-de-salud/` dan PowerBINotLicensedException
(seis en el tenant `d1031f2d…`) o UnableToFindKeyInDBorCacheException
(ECTS). GeoSalud en Cifras volvió a existir, pero su Power BI tiene la
misma licencia vencida.

**MINEDEC.** `educacion.gob.ec` no responde desde Canadá ni desde los runners de GitHub (TCP en ~21 s; queda en la lista del proxy geográfico);
se leyó la copia de enero 2026 de Wayback. `/base-de-datos/` tiene el
registro AMIE por año lectivo (2009-2010 a 2024-2025, Inicio y Fin, XLSX
y CSV con diccionario y metadato), seis archivos temáticos por download
monitor y las estadísticas 1993-2007 con sus boletines.
`/publicaciones-estadistica-educativa/` solo tiene anuarios en PDF.

**MIT (ex MTOP) y vivienda.** `obraspublicas.gob.ec` ya falla en DNS. No
hay conteos de tráfico (TPDA), peajes ni SIG vial abiertos: geoportal, sig
y datos.mit.gob.ec fallan; `sitop.mit.gob.ec` responde 503. Sí hay un
informe diario de la Red Vial Estatal en PDF. Vivienda pasó al MIT; la API
de `prd-sitop.mit.gob.ec` pide token, y los archivos sueltos (proyectos
VIS/VIP a marzo 2025) son una foto con datos de contacto de promotores.
`habitatyvivienda.gob.ec` sigue con TLS roto.

**Gobierno.** Solo el CKAN `mdg` (organización territorial de CONALI,
vigente) y PDFs metodológicos del indicador PND; las tablas de migración
por nacionalidad y puerto de su biblioteca de medios terminan en 2020.

**Interior.** `cifras.ministeriodelinterior.gob.ec` responde 403 de
Incapsula también al navegador desde Canadá. El CKAN
`ministerio-del-interior` está vigente (seis paquetes con archivo histórico
y enero-septiembre 2026, actualizados entre el 13 y el 20 de octubre de
2026) y ECU 911 publica su base de emergencias mensual hasta septiembre
2026 (algunos recursos declarados CSV son XLSX). Ambos alcanzables con los
tools CKAN.

**ARCOTEL.** La biblioteca de medios tiene 3.074 XLSX, 974 XLS, 106 CSV y
67 ZIP. Los XLSX siguen el patrón `{código}-{Indicador}_{mes}_{año}` y
cada archivo mensual trae la serie completa (1.1.1 desde 2008, 3.1.1 desde
2010). Sin Power BI. MINTEL tiene 5 paquetes CKAN (madurez de ciudades
inteligentes, habilidades digitales 2023).

**LOTAIP.** Desde ~febrero 2025 los sitios institucionales solo redirigen
al portal nacional de la Defensoría (`transparencia.dpe.gob.ec/entidades/{id}`,
Gobierno 22, MIT 35, ARCOTEL 1362), que no responde desde Canadá; octubre
2024-enero 2025 queda en cada sitio como CSV por numeral (separador `;`,
latin-1) bajo download monitor. Una herramienta transversal no es viable
desde aquí; hay que probar el portal de la Defensoría desde Ecuador.

## Cuadragésima pasada — acceso a microdatos del Censo 2022 en ANDA y censoecuador.gob.ec (2026-11-08)

Origen: una tesis sobre la brecha digital (internet, computadora y celular
por provincia y cantón, Censo 2022) encontró que `search_anda` y
`download_anda_microdata` se contradecían. Revisado en vivo con curl.

**ANDA, catálogo 1085 (`ECU-INEC-CTIMA-CPV-2022-V1.6`).**
- La API (`api/catalog/1085?id_format=id`) da `data_access_type: direct`;
  el listado da `form_model: direct`. Ninguno distingue "archivo adjunto" de
  "enlace externo".
- `catalog/1085/get-microdata` es el formulario de términos (token `ncsrf`).
  Tras aceptarlo (POST), "Archivos de datos" trae UN recurso, "Bases de
  Datos CPV 2022", cuyo botón es `External link` hacia
  `https://www.censoecuador.gob.ec/data-censo-ecuador/` (clase `download`,
  pero el href no es `catalog/1085/download/N`). Eso es lo que el parser
  viejo no veía. `related_materials` sí tiene 10 descargas ANDA reales (PDF
  de metodología, cuestionario, dos ZIP de 418 KB), pero ninguna es una base.
- Muestra de 44 estudios con `form_model != data_na`: la mayoría son `directo`
  (archivos `catalog/N/download/M`); 1151 (camas hospitalarias) y 1324
  (registro de empleo en la seguridad social) son enlace externo (a BIINEC
  `aplicaciones3.ecuadorencifras.gob.ec/BIINEC-war/` y a
  `ecuadorencifras.gob.ec/registro-empleo-seguridad-social`); los 3
  `form_model: public` (351, 365, 389) son un muro de login ("Inicie sesión
  para acceder a los datos"), sin formulario de términos; el 400 (IPI 2014,
  `form_model` nulo) dice "Data Access Not Available". No se encontró en vivo
  ningún estudio `licensed`/solicitud: ese tipo se detecta por texto
  ("access-licensed", "request access", "solicitar acceso") sin haberlo visto.
- Decisión: el cliente clasifica por la página real (`parse_microdata_page`),
  no por el flag; `search_anda` verifica cada resultado con microdatos (2
  solicitudes, caché 6 h).

**censoecuador.gob.ec.** WordPress + Elementor, `robots.txt` con `Disallow:`
vacío y sitemap de Yoast; `wp-json` abierto (la API de medios lista los
uploads). El TLS verifica con el almacén del SO, no con certifi (ya tratado
por `helpers/tls.py`). Dos páginas HTML estáticas tienen todo, sin API JSON
detrás:
- `/resultados-censo/`: presentaciones y fichas temáticas (PDF), **Tabulados**
  en pestañas Población / Vivienda / Hogar, cada entrada "Nombre – Formato
  Excel y Formato CSV" (XLSX y ZIP con CSV, 0,4-2 MB): estructura
  poblacional, estado conyugal, etnia, migración, educación, trabajo,
  dificultades funcionales, identidad de género, pobreza por NBI, inscripción
  y cedulación, mortalidad (población); condiciones generales y servicios
  básicos (vivienda); composición del hogar, condiciones de vida, prácticas
  ambientales, **Uso de las Tecnologías de la Información y Comunicación**
  (`wp-content/uploads/2023/12/03_2022_CPV_TIC.xlsx` / `.zip`) y mascotas
  (hogar); serie histórica 1950-2022. Además las bases de datos y los
  diccionarios.
- `/data-censo-ecuador/`: bases 2022 por cantón, sector y manzana (CSV, SPSS,
  REDATAM; en `ecuadorencifras.gob.ec/documentos/web-inec/bd-censo/...`, el
  CSV cantonal pesa 692 MB), 2010 y 2001 recodificados a geografía 2022
  (nivel sector/manzana en ecuadorencifras, nacional en
  `censoecuador.gob.ec/public/*.zip|rar`), diccionarios (`dicc-censo/` y
  `wp-content/uploads/2025/02/`), guía de usuario, cuestionario, manuales.
- El libro `03_2022_CPV_TIC.xlsx` (verificado, 8 tablas). Población de 5+
  años por uso de celular, internet, computadora/laptop y tablet en los
  últimos 3 meses: 1 por provincia, área y sexo al nacer; 1.1 por cantón,
  área y sexo; 1.2 por cantón y parroquia; 2 y 2.1 por provincia o cantón,
  sexo y grupo quinquenal de edad. Hogares por disponibilidad de teléfono
  convencional, celular, televisión pagada, internet y computadora: 3 por
  provincia y área; 3.1 por cantón y área; 3.2 por cantón y parroquia.
- No es parte de este servidor: Visualizador (`cubos.inec.gob.ec/
  AppCensoEcuador/`, sin respuesta desde Canadá en esta pasada), Redatam
  (`redatam.inec.gob.ec`, R+SP WebServer, consulta interactiva sin API
  documentada) y el geovisualizador de CEPAL (`geo.cepal.org/censo-ecuador/`).
- `/data-y-resultados/` (la URL que usaba `censo_client`) ahora es un 404
  real ("Página no encontrada") con solo el menú; la tolerancia al 404 que
  documentaba el cliente ocultaba que ya no había resultados ahí.

Construido: `search_archivos(fuente="censo")` lee las dos páginas nuevas (ver
ROADMAP § INEC).

## Cuadragésima primera pasada — encabezados múltiples y filas de meses en las tablas IEM (2026-11-08)

Síntoma real: `get_bce_iem_table(table_id="iem-451-e", desde="2024-08")`
(confianza del consumidor, boletín 2095) devolvía `tabla_larga` con
encabezados casi vacíos (`["Período (5)(6)\\Variable","","TOTAL NACIONAL","",
"","URBANO",...]`) y solo las filas de enero.

- Diseño del XLSX (verificado, `IEM-451-e.xlsx`): fila 8 = grupos con celdas
  combinadas (`TOTAL NACIONAL` | `URBANO` | `RURAL`, 3 columnas cada uno; solo
  la primera celda del grupo trae texto), fila 9 = subencabezados (`Situación
  Presente (3)`, `Situación Futura (4)`, `Confianza del Consumidor`), columna A
  = año **solo en la fila de enero**, columna B = mes, sin encabezado; el
  pie de página son notas largas en una celda combinada que mencionan años.
- Causa raíz: `_extract_long_table` usaba solo la primera fila como encabezado
  y la columna A como período, así que las filas con A vacía (febrero a
  diciembre) no tenían período y se descartaban, y la nota al pie contaba
  como fila si su texto traía un año.
- Misma forma en ~40 de las 78 tablas del boletín 2095 (tasas y volúmenes de
  crédito 1.10/1.11, finanzas públicas 2.4, comercio exterior 3.x, petróleo
  4.1, precios 4.2, empleo 4.2.5, construcción 4.5.3, 4.5.4). Variantes
  vistas: año en la primera fila con mes en la columna B; `2024 Enero` en la
  columna A seguido de `Febrero` sin año (3.2.3, 3.3.x, 3.4.x); rangos
  trimestrales `Enero - Marzo` (4.2.5a, 4.5.1a, 4.5.2); filas semanales
  debajo de cada mes (1.10.1, 1.11.1); varios bloques con el mismo año bajo
  rótulos de una celda (`Porcentaje del PIB`, `A diciembre`).
- Distinto y sin cambio: `4.2.3` (meses en columnas, solo años en filas) y
  las 33 tablas `series_ancho`/`series_matriz`, que no pasan por este
  parser. `3.2.1` (períodos en columnas bajo una fila de encabezado sin
  etiqueta en A) pasó de `tabla_larga` con 1 fila a `series_matriz`.
- Construido: ver CHANGELOG (encabezados aplanados con ` — `, `Período`
  normalizado, `Bloque`, notas al pie excluidas).

## Cuadragésima segunda pasada — índice del contenido de los tabulados del Censo 2022 y velocidad de `search_anda` (2026-11-08)

**Tabulados.** Los 19 XLSX de `/resultados-censo/` (los 18 de las pestañas
Población/Vivienda/Hogar más la Serie histórica 1950-2022; 0,3-8,9 MB, ninguno
sobre el umbral de 25 MB) comparten diseño: hoja `Índice` (`Tabla.N°` /
`Contenido`) y una hoja por tabla donde la fila 4 dice `Nombre de la tabla:` (a
veces `Cuadro N°`), y la fila `Índice` abre el encabezado (columna B = geografía,
siguientes = variables). Hay 282 tablas. Las hojas `N`, `N.1`, `N.2` repiten la
misma tabla a nivel provincia, cantón y parroquia, así que los niveles se
leen del título y del encabezado de geografía, no del nombre de la hoja.
- Construido: `helpers/censo_index_build.py` (script `scripts/build_censo_index.py`)
  lee solo las primeras 16 filas de cada hoja (openpyxl `read_only`), descarga
  con tope (`--max-mb`) y guarda `helpers/data/censo_tabulados_index.json`
  (~160 KB) con URL, SHA-256, tamaño y fecha por archivo. El servidor solo lee
  ese JSON.
- Qué no está en el índice: "migración" y "agua potable" no aparecen como
  palabras en los títulos (son "lugar de nacimiento", "agua por red pública"),
  así que se añadieron alias (`potable`, `discapacidad`, `etnia`, `defunciones`).
  Es un recurso estático: si INEC republica un XLSX hay que reconstruirlo; el
  SHA-256 permite saber qué cambió.
- Los CSV comparten las tablas de su XLSX (mismo rótulo base de la página).

**ANDA.** Medido en vivo (`search_anda("encuesta", limit=50)`, 50 resultados, 35
con microdatos): ya antes de esta pasada las sondas corrían 6 a la vez, así que
el costo real no era la secuencialidad de las sondas sino el volumen (71
solicitudes: 3 de catálogo + 2 por estudio) y la paginación secuencial del
catálogo (~4,3 s solo con `verificar_acceso=false`).
| Variante | Tiempo | Solicitudes |
|---|---|---|
| antes (verificar todo, 6 a la vez) | 5,1-5,4 s | 71 |
| `auto`, frío | 3,4 s | 23 |
| `auto`, caché en disco | 2,8 s | 3 |
| `true`, frío (8 a la vez, páginas en paralelo) | 4,0 s | 69 |
| `true`, caché en disco | 2,8 s | 3 |
| `false` | 2,9-4,3 s | 3 |
- El listado trae `changed` (fecha de modificación del estudio): se usa en la
  clave del caché persistente junto con un TTL de 7 días, porque ANDA puede
  cambiar el acceso sin tocar `changed`.
- `form_model` fiable para saltarse la sonda: solo `public` (login; 351, 365,
  389). `direct` no lo es (CPV 2022) y `remote`/`licensed` nunca se vieron en vivo
  (de 100 filas de "encuesta": `data_na` 57, `direct` 40, `public` 2, nulo 1), así que
  esos siguen sondeándose.
- Compromiso de `auto`: los resultados 11+ de una página quedan `desconocido`
  hasta que se pida `verificar_acceso=true` o `get_anda_survey_info`. La
  exactitud de los 10 primeros no cambia.

## Cuadragésima tercera pasada — coincidencia por palabra en `search_inec_publicaciones` y país ambiguo en CEPALSTAT (2026-11-09)

**INEC.** `search_inec_publicaciones("TIC")` devolvía 1.458 resultados
irrelevantes ("Desnutrición", "Siniestros de Tránsito", inflación). Causa: el
parámetro `search` de la API REST de WordPress es una subcadena (`LIKE %tic%`)
sobre título, contenido y extracto, así que "tic" entra en "estadísticas",
"práctica" o "tránsito"; con varias palabras exige todas, sin ordenar por
relevancia, y el orden era por fecha.
- Ahora, con consulta, se pide a WordPress cada palabra por separado
  (100 por página, páginas en paralelo, tope 20 páginas por palabra, caché de
  30 min) y se re-filtra localmente sobre título + extracto: sin acentos ni
  mayúsculas, por límite de palabra. Palabras de 4+ caracteres coinciden por
  prefijo ("tecnolog" -> "tecnologías"); de 3 o menos solo como palabra entera
  ("TIC"). Se ignoran palabras vacías ("de", "la", "y"...).
- Orden: número de palabras coincidentes (todas primero), luego rareza de las
  palabras coincidentes, luego coincidencias en el título, luego fecha. Sin
  consulta, igual que antes (fecha descendente).
- En vivo: `TIC` baja de 1.458 a 22 resultados (los cinco primeros son
  "Tecnologías de la Información y Comunicación-TIC 2024/2023/2022/2020/2019").
  `ENEMDU TIC 2025` (331) sigue empezando por ENEMDU 2025 (ninguna publicación
  de TIC lleva "2025" ni "ENEMDU" en título o extracto: la TIC 2024 es la más
  reciente), pero ya no entra ruido por subcadena.
- Limitación: el contenido completo no se baja (pesa); una publicación que solo
  menciona el término en el cuerpo y no en título o extracto queda fuera.
- Mismo helper: `helpers/ant_client` (siniestros) llama a la misma función con
  consultas fijas; recibe la corrección sin cambios de código. Las otras
  búsquedas WordPress del repo (`ministerio_energia`, `msp_*`, `turismo`,
  `centrosur`) usan un término fijo interno, no consultas libres, y no se
  tocaron. Los demás `q in nombre` son subcadena documentada.

**CEPALSTAT.** `get_cepalstat_indicador(4891, pais="Bolivia")` fallaba con
"País ambiguo". No hay tabla de alias: la dimensión País del indicador trae, junto a
`Bolivia (Estado Plurinacional de)`, dos agregados cuyo nombre contiene
"Bolivia" (`Mercado Común del Sur (MERCOSUR)` y `Mercado Común del Sur
(MERCOSUR), Bolivia (Estado Plurinacional de) y Chile`), y el mensaje los unía
con ", " haciendo parecer que MERCOSUR coincidía con Bolivia.
- Resolución nueva: (1) nombre exacto, nombre antes del paréntesis o texto del
  paréntesis ("MERCOSUR"); (2) código ISO3 ("BOL", "PER"; los miembros de la
  API no traen ISO3, así que hay una tabla de ~45 países); (3) coincidencia
  parcial única entre países; los agregados (con coma, o con " y " que no sea
  un país como "Trinidad y Tabago") solo si nada más coincide. La ambigüedad
  real ("guin") sigue fallando y lista solo candidatos reales.
- Quiebres de serie: en porcentajes, un salto interanual de más de 25 pp se
  marca como `posible_quiebre_serie` (también en el texto). En vivo, 4891 Perú
  2022->2023: Total 55,2 -> 89,6 (+34,4), Rural 20,1 -> 76,8 (+56,7), Urbano
  64,6 -> 93,0 (+28,4); Bolivia 2019->2020 también (Total +32,2). Es una
  alerta, no una corrección: las notas de la fuente explican el cambio.
## Cuadragésima cuarta pasada — `search_ocds` no tiene orden estable y `get_resumen_compras` cambiaba de total (2026-11-09)

**Síntoma.** `get_resumen_compras("Manta", 2025)` daba USD 32,4 a 42,5 M y 207 o
214 `procesos_con_monto` en ejecuciones idénticas, siempre con `parcial=false` y
253 procesos leídos de 253.

**Causa raíz (medida en vivo).** La misma `page` de `search_ocds` devuelve
filas distintas en cada llamada (`/PLATAFORMA/api/search_ocds?year=2025&search=Manta&buyer=Manta&page=3`
tres veces: tres conjuntos de 10 ids distintos). Los parámetros `sort`, `order`,
`orderBy`, `per_page`, `limit` y `size` se ignoran. Un barrido de las 26 páginas
dio 253 filas pero solo 210 ids distintos: las duplicadas ocupaban el lugar de
las no vistas, así que el conteo coincidía con `total` y el resumen se declaraba
completo con un subconjunto distinto cada vez. Los 429 agravaban la lentitud
(cada barrido tardaba 70-80 s) pero no eran la causa. No es un problema de
campos: `amount` es el único monto sumado (valor adjudicado si el proceso lo
tiene, si no el estimado), `budget` va aparte.

**Corrección.** `summarize_buyer` barre las páginas varias veces sin la caché de
páginas, deduplica por OCID, suma en orden de OCID, para si el host entra en
enfriamiento por 429, limita solicitudes (6 barridos) y tiempo (150 s), con
concurrencia 2, y marca `parcial=true` salvo que haya tantos procesos distintos
como `total_en_fuente`. Devuelve `paginas_fallidas` y `solicitudes`. Las filas
distintas se guardan 15 min en memoria para que una repetición continúe donde
quedó la anterior.

**Medición tras el arreglo** (Manta 2025, tres llamadas seguidas en un proceso,
espaciadas 30 s): 251 → 252 → 253 procesos leídos; las dos primeras `parcial=true`,
la tercera `parcial=false` con USD 34.713.874,47 y 211 procesos con monto. Coste:
~150 s por llamada cuando SERCOP está limitando (429), porque completar el
conjunto exige varias pasadas sobre un muestreo aleatorio.

## Cuadragésima quinta pasada — los mayores vacíos de cobertura: IDE ambiental construida, el resto verificado (2026-11-24)

Pedido de Daniel: encontrar las 2-3 fuentes nuevas que más faltan. Método: se
cruzaron unos veinte temas contra ROADMAP.md, esta nota y el código (once no
aparecían con las palabras clave buscadas: finanzas de GAD, planificación/SNI,
combustibles ARCH, patrimonio INPC, FAOSTAT, Global Forest Watch, los portales
de datos abiertos de Quito y de Guayaquil, comercio por partida, DINARDAP y
Registro Social) y las candidatas se verificaron en vivo desde Canadá. Criterio de Daniel: una
fuente que solo republica datos que ya se alcanzan no sirve, salvo que
traiga datos nuevos.

### IDE del Ministerio de Ambiente y Energía — construida

El mapa interactivo del ministerio (`http://ide.ambiente.gob.ec/mapainteractivo/`,
un portal nfms4redd de la FAO) lleva en su `config.js` público la dirección
de su GeoServer: `http://ide.ambiente.gob.ec:8080/geoserver`. Solo responde
por HTTP y por el puerto 8080: el HTTPS de `ide.ambiente.gob.ec` y los hosts
`mapainteractivo.`, `geoportal.` y `sigmaa.ambiente.gob.ec` no contestan, y por
eso las pruebas iniciales sin el puerto dieron `404` o fallo de conexión.

- **WFS 2.0.0 `GetCapabilities`** (145 KB, sin login): 94 tipos de entidad,
  93 en el espacio `mae_ide` y uno del espacio de demostración `tiger`
  (`giant_polygon`), que se deja fuera. El WMS pesa 347 KB.
- **Capas que importan** (27 de los 94 tipos por palabra clave): cobertura de
  la tierra `v_ff010_cobertura_vegetal_<año>_a` para 1990, 2000, 2008, 2014,
  2016, 2018, 2020, 2022 y 2024 (290.004 polígonos en 2024); deforestación
  `v_fc010_deforestacion_<desde>_<hasta>_a` para 1990-2000, 2000-2008,
  2008-2014, 2014-2016, 2016-2018, 2018-2020, 2020-2022 y 2022-2024 (47.895
  polígonos en el último; ojo con los nombres, `90_20` es 1990-2000 y `20_08`
  es 2000-2008); SNAP `v_fa210_snap_a` (81 áreas; `_d` es la versión de
  descarga y hay una capa de Galápagos); bosque y vegetación protectores;
  carbono por estrato de bosque, actual y potencial; ecosistemas; vertientes
  protegidas; contaminación minera 2009-2023 (25 registros).
- **Atributos verificados.** SNAP: `fcode`, `csnap` (código, p. ej. HB01003),
  `nam` (nombre), `map` (p. ej. PARQUE NACIONAL), `ror` y `rom` (decreto o
  registro oficial de creación y de modificaciones), `psj` (p. ej.
  TERRESTRE), `subap` (p. ej. ESTATAL), `esc` (escala), `edel` (p. ej.
  CONCLUIDO o EN REVISIÓN), `txt`, `are` y `orden`. Deforestación 2022-2024:
  `fcode`, `peri` (el período), `cbos` (la transición, p. ej. "BOSQUE NATIVO A
  MOSAICO AGROPECUARIO"), `are` y `txt`. No se verificaron las unidades de
  `are`. **La capa de deforestación 2022-2024 no trae provincia ni cantón**
  (no se inspeccionaron los demás períodos), así que no hay corte territorial
  sin geometría.
- **Muestras con atributos solamente**, como el cliente del IGM: pedir la
  geometría de 290.004 polígonos no cabe en el tope de descarga. El texto
  llega en UTF-8 correcto (`GALÁPAGOS`).
- El `config.js` público del portal incluye además una credencial de correo
  de un servicio de comentarios. No se usó ni se reproduce aquí.
- No se calculan superficies agregadas (p. ej. hectáreas deforestadas por
  período): el WFS no suma y la cuenta exigiría descargar los polígonos. Si
  se quisiera, sería un agregado preconstruido fuera de línea.

Construido como `fuente="maate"` en `search_capas_geo` y `get_capa_geo_datos`
(`helpers/maate_client.py`, con la misma lógica de catálogo en disco y copia
obsoleta que `helpers/igm_client.py`). No suma tools: siguen siendo 86.

### Precios de alimentos de WFP y FAO en HDX — descartada

`wfp-food-prices-for-ecuador` (CC BY-IGO, CSV de 1,15 MB, metadatos
actualizados el 2026-11-22): 9.184 filas, 2005-01 a 2026-08, 78 productos,
seis mercados (Quito, Guayaquil, Cuenca, Ambato, Portoviejo, Riobamba). Pero
el propio metadato de HDX declara como fuentes el MAG (SIPA), SINAGAP e INEC
"via FAO: GIEWS, FPMA": es una republicación. Lo que trae de 2024 en adelante
(2.011 filas, 33 productos) es solo precio minorista de Quito y Guayaquil, y
ninguna serie nace en 2024 o después; el mayorista de arroz de grano largo
termina en septiembre de 2023. Lo único que no se alcanza hoy
en forma estructurada es el histórico mayorista 2005-2023, que el SIPA
publica en PDF mensuales. Decisión de Daniel (2026-11-24): sin datos nuevos
no vale la pena.

FAOSTAT por API: `faostatservices.fao.org` responde `Missing Authorization
Header` (exige token) y el host anterior `fenixservices.fao.org` responde 521.
Los archivos masivos (`bulks-faostat.fao.org`, p. ej. 34 MB para
producción de cultivos, con `Accept-Ranges`) y los extractos de HDX
(`ecu-faostat-food-prices`: precios al productor de 2 MB, IPC de alimentos,
deflactores) son también republicación.

### Verificadas y sin construir

- **Finanzas por GAD.** El MEF publica solo PDF agregados ("Presupuesto
  Ciudadano", con totales de GAD parroquiales y municipales); los GAD envían
  sus cédulas presupuestarias al MEF en PDF firmado cada trimestre (circular
  MEF-VGF-2026-0005-C). No hay datos por GAD publicados como datos.
- **Comercio por subpartida.** `wits.worldbank.org` `tradestats-trade` responde
  sin llave en SDMX-JSON, pero para Ecuador solo trae 29 grupos de producto,
  no HS de 6 dígitos. SENAE entrega la estadística por trámite
  (SENAE-008-001-001) y el BCE no publica NANDINA; ya estaba en Descartado.
- **Catastro minero.** Cerrado desde 2018; la reapertura gradual ordenada por
  acuerdo ministerial seguía estancada según prensa de julio de 2026. ARCOM
  emite un reporte gráfico catastral (PDF o shapefile) por solicitud y pago
  (15% de una RBU). Desde Canadá no responden `geo.controlminero.gob.ec` ni
  `recursosyenergia.gob.ec`.
- **Instituto Espacial Ecuatoriano.** Los trámites de geoinformación exigen una
  solicitud y una carta de compromiso de buen uso; la búsqueda ubica su
  geoportal en `institutoespacial.gob.ec`, que no se probó (se probó
  `espacial.gob.ec`, que no responde).
- **SNI (`sni.gob.ec`).** Vivo, pero son inventarios (el Inventario de Fuentes
  de Información 2025 en XLS) y PDF de planes de desarrollo y ordenamiento
  territorial; la página "Datos abiertos" está vacía.
- **Quito.** `aireambiente.quito.gob.ec` está vivo (ASP.NET con DevExpress y
  Google Maps) pero sin una API visible en el HTML; `datosambiente.quito.gob.ec`
  y `geoportal.quito.gob.ec` responden 403 desde Canadá; `datos.quito.gob.ec`,
  `datosabiertos.quito.gob.ec` y `datos.guayaquil.gob.ec` no responden.
- **INAMHI.** La búsqueda no encontró API ni descarga de series de estación
  (la prensa habla de unas 90 estaciones); los anuarios son PDF.
  `servicios.inamhi.gob.ec` responde 200 pero no se llegó a inspeccionar.
  **Corregido el 2026-11-28:** ese host sí tiene una API REST con datos de
  estación → § Quincuagésima primera pasada.

### NASA POWER — decidida y construida aparte

`power.larc.nasa.gov/api/temporal/daily/point` (v2.10.5) devuelve lluvia
(`PRECTOTCORR`) y temperatura (`T2M`) diarias por coordenada, sin llave.
Quito, 1-3 de enero de 2024: 0,74, 2,25 y 8,62 mm; 18,13, 18,27 y 17,59 °C.
No hay una serie equivalente en las fuentes ya integradas, pero es una
rejilla satelital y de modelo, no estaciones, y `helpers/data/cantones.json`
no trae coordenadas, así que haría falta una tabla de centroides. Daniel
decidió el 2026-11-24 que vale la pena: se construye como
`get_clima_nasa_power` y queda registrada en la cuadragésima séptima pasada.

## Cuadragésima sexta pasada — SNI: el Banco de evaluaciones se cataloga y el resto del sitio carga por AJAX (2026-11-24)

Daniel dio por válido el SNI (`sni.gob.ec`, Secretaría Nacional de Planificación)
como fuente. La revisión previa lo había dejado fuera por ser "inventarios y
PDF de planes"; al abrirlo de nuevo, una sección sí trae datos propios que
ninguna otra fuente integrada tiene, y es la que se construyó. El sitio es
WordPress con Divi; `sni.gob.ec` y `www.sni.gob.ec` responden igual.

### Banco de evaluaciones — construido

La página `/informacion-para-la-planificacion/informacion-estadistica/banco-de-evaluaciones/`
lleva una tabla TablePress (`tablepress-1`) en el HTML, UTF-8, sin login ni
JavaScript: 108 filas (Nro 1 a 108), todas con enlace al informe (104 PDF, tres
`.rar` y un `.zip`). Años de emisión: 2011 (1), 2013 (1), 2014 (2), 2015 (8),
2016 (4), 2017 (18), 2018 (4), 2019 (8), 2020 (9), 2021 (7), 2022 (16), 2023
(12), 2024 (12), 2025 (5) y 2026 (1).

- **Columnas:** Nro, Sector, Entidad ejecutora de la intervención, Entidad
  ejecutora de la evaluación, Tipo de evaluación, Nombre de la intervención
  evaluada, Año de emisión de la evaluación, Objetivo de la evaluación y Archivo.
  Varias celdas llevan `<br />` (el tipo de evaluación se lista en líneas
  sueltas: "Diseño / Implementación / Resultados"), que el cliente reduce a
  espacios.
- **Enlaces:** casi todos son relativos (`/wp-content/uploads/...`); dos apuntan
  a `https://sni.gob.ec/...` sin `www` y responden 200 igual.
- **Lectura:** `read_pdf` abrió el informe de 2026 de la Estrategia Nacional
  Agropecuaria para Mujeres Rurales (97 páginas, 1,4 MB) y extrajo el texto; la
  portada sale vacía porque es una imagen. No se midió el tamaño de los demás
  informes contra el tope de 5 MB de `read_pdf`.

Construido como `fuente="sni_evaluaciones"` en `search_archivos`
(`helpers/sni_client.py`, con caché en disco de seis horas y copia obsoleta si
el sitio falla). El título es la intervención evaluada; `categoria` guarda el
sector y `tipo` el tipo de evaluación. No suma tools: siguen siendo 86.

### Lo que no se construyó

- **Listas paginadas por AJAX.** Información de apoyo (28 archivos, de a 4 por
  página en 7 páginas; los cuatro de la primera son planillas XLSX de
  proyecciones de población parroquiales, cantonales y provinciales y de
  nacimientos cantonales), Inventario de información estadística (11 archivos,
  de a 3; los de la primera son el Inventario de Fuentes de Información 2025 en
  XLS, el de operaciones estadísticas 2017 en ZIP y el de 2018 en XLS) y
  Documentos técnicos y normativos (41 archivos, de a 3 en 14 páginas; los de
  la primera son las normas SIL SNPD-052-2015, 056-2015 y 006-2018 en PDF). Usan el
  módulo "Divi Machine" (`divi-ajax-filter`): el HTML trae `ajax_url`
  (`wp-admin/admin-ajax.php`) y un `security` (nonce) por página, y consultan
  tipos de entrada propios (`proyecciones_poblaci`, 20 caracteres, el máximo de
  WordPress). El HTML contiene solo la primera página de cada lista. Un cliente
  tendría que leer el nonce y repetir el POST de AJAX; no se intentó.
- **API de WordPress.** `/wp-json/wp/v2/types` solo expone `post`, `page`,
  `attachment` (`media`) y `project`; las listas anteriores no están (por
  ejemplo, `/wp-json/wp/v2/proyecciones_poblaci` responde 404).
  `/wp-json/wp/v2/media` reporta 716 adjuntos (`X-WP-Total`, 8 páginas de 100)
  con el nombre del archivo como título. Filtrando por tipo MIME aparece un
  solo `.xlsx` (`1.Proyeccion-de-poblacion-por-provincia-2020-2025-areas-urbana-y-rural.xlsx`),
  ningún `.xls` ni `.doc(x)` y un `.zip` (`36.-Evaluacion_plandetur2020.pdf.zip`):
  las planillas que enlazan las páginas, como `Inventario_de_Fuentes_de_Informacion_2025.xls`,
  no están en la biblioteca de medios, así que no sirve para completar el catálogo.
- **Inventario Nacional de Datos Geográficos y Sensores Remotos.** Dos XLS
  estáticos (`Inventario_Nacional_Datos_Geograficos_2017-2025.xls` e
  `Inventario_Productos_Sensores_Remotos_2017-2025.xls`, subidos en abril de
  2026) y un tablero de Power BI. Son inventarios de qué datos geográficos
  existen, no los datos, y un catálogo propio de dos archivos no se justificó.
  No se abrieron los XLS ni el tablero.
- **Páginas sin archivos.** La de planes de desarrollo y ordenamiento
  territorial (PDOT) no trae enlaces ni iframes en el HTML, solo el título y el
  menú. "Datos abiertos" solo enlaza a `datosabiertos.gob.ec`. "Instrumentos de
  planificación nacional" ofrece botones de "ir al sitio web" o "ver planes"
  (visor del Plan Nacional de Desarrollo, planes sectoriales e institucionales,
  agendas intersectoriales) y "Instrumentos internacionales" los de los ODS y el
  Sistema Binacional Ecuador-Colombia, sin archivos en la página; "Sistemas de
  información local" enlaza a sitios de tres GAD (El Oro, Guayas e Imbabura).
  Ninguno de esos destinos se siguió, ni la IEDG (`iedg.presidencia.gob.ec`).

## Cuadragésima séptima pasada — clima por cantón con NASA POWER (2026-11-24)

Decisión de Daniel (2026-11-24): NASA POWER vale la pena. Era la candidata
verificada de la cuadragésima quinta pasada: no hay en las fuentes integradas
una serie de lluvia o temperatura con lugar y rango de fechas (las capas del
INAMHI son mapas, no series).

### Lo verificado en vivo (desde Canadá, sin llave)

- **Diaria** (`/api/temporal/daily/point`, v2.10.5): un valor por día desde
  1981-01-01. El 2026-11-24 el último día con dato era el 2026-11-20 (unos
  cuatro días de rezago). Los días posteriores **no dan error**: la respuesta
  es HTTP 200 con el valor de relleno `-999`, que el cliente convierte en
  `None` y recorta del final. Un `start` anterior a 1981 y un parámetro
  inexistente dan HTTP 422 con la razón en `messages`.
- **Mensual** (`/api/temporal/monthly/point`, v2.10.1): pide años enteros
  (`start=2023&end=2024`) y agrega una clave de "mes 13" por año (`202313`)
  que es el promedio anual (3,93 mm/día para la lluvia de Quito en 2023, con
  un promedio de los doce meses de 3,92). El cliente la descarta y calcula su
  propio resumen.
- **Variables probadas:** `PRECTOTCORR` (mm/día), `T2M`, `T2M_MAX`, `T2M_MIN`
  (°C), `RH2M` (%), `WS2M` (m/s), `ALLSKY_SFC_SW_DWN` (MJ/m²/día) y `PS`
  (kPa; no se expone). Todas con `community=AG`.
- **Fuente del dato.** Las cabeceras nombran `MERRA2` para lo mensual y
  `GEOSIT` (y `POWER`) para lo diario reciente; una consulta diaria larga
  lista varias. Las celdas son de decenas de km, no estaciones: el punto de
  Quito (centroide del cantón, -0,104 / -78,5192) cae en una celda con
  elevación de 1.863 m, bien por debajo de los unos 2.850 m de la ciudad.
- Quito, enero a junio de 2024, mensual: lluvia de 3,1 a 6,28 mm/día y
  temperatura media de 18,07 a 18,95 °C.

### Coordenadas de los cantones

La capa ArcGIS `Cantones_del_Ecuador` que ya usa `scripts/fetch_cantones.py`
devuelve el centroide de cada polígono con `returnCentroid=true&outSR=4326`.
`scripts/fetch_canton_centroides.py` lo guarda en
`helpers/data/cantones_centroides.json`: 224 cantones.

- La capa todavía lista La Concordia como `0808` (Esmeraldas); el clasificador
  de `cantones.json` la tiene como `2302` (Santo Domingo de los Tsáchilas). El
  script traduce el código.
- Faltan Sevilla Don Bosco (`1413`) y Juval (`9006`, Zona No Delimitada); las
  otras tres zonas no delimitadas de `cantones.json` sí tienen. La herramienta
  pide coordenadas en esos dos casos.
- Es el centro geométrico del polígono, no la cabecera cantonal. El de
  Guayaquil (-2,4919 / -80,0931) está lejos de la ciudad.

### Una anomalía reciente (resuelta el 2026-11-27)

El 2026-11-24, con el centroide de Guayaquil, el promedio diario de lluvia fue
de 21,05 mm/día en octubre de 2026 y de 29,49 mm/día del 1 al 21 de noviembre
(máximo de 124,35 mm en un día). La serie mensual de 2016 a 2025 para octubre y
noviembre va de 0,1 a 1,4 mm/día en ese punto. En Quito, entre el 15 de
septiembre y el 21 de noviembre, los valores diarios pasan de octubre en
adelante a decenas de mm (36 el 2 de noviembre), frente a promedios
mensuales de 0,7 a 7,6 mm/día en 2023 y 2024. En Guayaquil la humedad relativa
subía de 66-68 % a 85-94 % y la temperatura bajaba de unos 29 °C a 25-27 °C en
el mismo período.

**Qué es.** Son dos cosas distintas, y la herramienta no avisaba de ninguna.

1. **Un episodio real en Guayaquil, de septiembre a octubre.** El 2026-10-19 el
   COE cantonal registró 170,37 mm hasta las 08:00 y 57 zonas inundadas (El
   Comercio, publicado ese día 08:57; titular "Guayaquil acumula 170 litros de
   lluvia por metro cuadrado y 57 zonas están afectadas"). NASA da 34,5 mm ese
   día para la celda del centroide, que está lejos de la ciudad. Open-Meteo
   (reanálisis, otro modelo) coincide en el sentido, con promedios de 5,75
   mm/día en septiembre y 12,41 en octubre en el mismo punto, frente a 0,06-1,18
   en los octubres de 2019 a 2025; la correlación diaria entre los dos del 20 de
   septiembre al 21 de noviembre es 0,59.
2. **Un salto de producto el 1 de noviembre.** `header.sources` de la API diaria
   lista `MERRA2` hasta el último mes completo y `GEOSIT` (corrida casi en
   tiempo real, provisional) para los días siguientes. Una consulta que termina
   el 2026-10-31 nombra solo `MERRA2`; una que termina el 11-01 nombra los dos.
   En Quito la lluvia diaria pasa de 4,88 mm el 10-31 a 40,59 mm el 11-01, y el
   promedio del 1 al 21 de noviembre es de 23,0 mm/día frente a 1,6-5,9 en los
   noviembres de 2019 a 2025, mientras Open-Meteo da 9,5 mm/día para el mismo
   punto (3,4-10,2 en esos años) y no tiene escalón. En Guayaquil noviembre
   queda en 29,5 mm/día (Open-Meteo: 26,5), así que ahí el salto de producto se
   suma a un mes también lluvioso.

**Los 21 mm/día de octubre ya no se reproducen.** El 11-27 la API da 8,02
mm/día para todo octubre en la celda de Guayaquil (19,3 del 18 al 28) y 2,75 en
la de Quito, con `MERRA2` como única fuente; el 11-24 eran 21,05 en Guayaquil y
decenas de mm en Quito. Lo más probable es que octubre fuera entonces de GEOS-IT
y que NASA lo reemplazara por MERRA-2 en esos tres días (no se guardó la
cabecera del 11-24, así que no está comprobado). Noviembre sigue en GEOS-IT y
es de esperar que baje cuando llegue MERRA-2.

**Qué hace ahora la herramienta.** Una consulta diaria con lluvia cuyo
`fuentes_datos` incluye GEOSIT agrega a `nota` que esos días son provisionales y
que GEOS-IT da mucha más lluvia en Ecuador, con los números de arriba. No se
verificó contra estaciones del INAMHI: sus series no están integradas y el
reporte periodístico es de un solo día. Open-Meteo no es una fuente integrada;
se usó solo para esta comprobación.

### No construido

- Serie horaria, varios puntos por consulta, promedios climatológicos
  (`/temporal/climatology`), presión (`PS`) y la elección de `community`.
- Centroides de parroquias (el índice de cantones basta para el uso previsto).

## Cuadragésima octava pasada — archivos grandes, fuentes degradadas y las ventas del SRI (2026-11-25)

Punto de partida: el smoke del 2026-11-25 marcó `get_sri_ruc_info` y
`get_certificado_cumplimiento_patronal` como degradadas, y un agente no pudo
bajar las ventas del SRI desde el servidor alojado.

### Las dos fuentes degradadas (#159)

- **Ficha del RUC.** La página de establecimientos (`ruc-establec.jspa`) dio
  HTTP 500 para dos RUC (1790016919001 y 0990004196001) desde los dos servidores
  alojados, mientras la ficha (`ruc-datos2.jspa`) respondía bien. El tool trae
  los establecimientos por defecto y fallaba entero. Ahora devuelve la ficha con
  `establecimientos_no_disponibles`. La nota de `smoke_status.py` decía que
  *toda* la página daba 500; era solo esa.
- **Certificado patronal del IESS.** El formulario carga en ~1 s; el envío, que
  genera el PDF, tardó 26, 12,6, 13,2 y 30,2 s medidos desde una máquina, y una
  llamada no terminó en 30 s. El límite plano de 30 s cortaba cerca de la
  mitad de las llamadas, también desde casa: no es un bloqueo a IP de
  datacenter, como decía la nota anterior. La lectura espera ahora 75 s (el
  smoke corta a los 90 s).

### Las ventas del SRI (`search_archivos(fuente="sri_datasets", query="ventas")`)

- Ocho CSV anuales (2017-2025) más el de 2026, y un diccionario. **Pesan entre
  5,2 y 5,7 MB cada uno**, no los 12-24 MB que anuncia el catálogo del SRI ("0,4
  Mb" para 2026, "24 Mb" para 2018): `read_zip_member` los leía hasta los 5 MB y
  perdía la última décima parte de las filas, sin forma de paginar el resto
  porque el host no admite HTTP Range (responde 200, no 206). Unas 48.000 a
  50.000 filas por año, una por año-mes-sector-provincia-cantón. A 1,4 MB/s
  bajan en 3 a 6 s.
- **Los formatos cambian entre años**, y eso decidió el diseño. 2017-2024:
  delimitador `|`, coma decimal ("194488,1500"), sin comillas; 2018 en Windows
  1252 (`AÑO` como 0xD1). 2025: delimitador coma, BOM UTF-8, valores entre
  comillas con coma decimal ("36631,46") y las columnas `TOTAL_VENTAS` y
  `TOTAL_COMPRAS` en el orden contrario. 2026: `|` otra vez. Las columnas de
  tarifa pasan de `VENTAS_NETAS_TARIFA_12` (2018) a `..._GRAVADA`, `..._VARIABLE`
  y `..._5` (2025 y 2026). Hay celdas vacías (2017) y ninguna con miles.
- **Decisión: `aggregate_csv`, un tool nuevo (88).** Baja el archivo entero (hasta
  30 MB; más se rechaza en vez de sumarlo incompleto), lo lee en un hilo y devuelve
  una fila por grupo con el número de filas y las sumas. Detecta delimitador,
  codificación y coma decimal; empareja columnas sin mayúsculas ni tildes; suma
  con `Decimal`; cuenta aparte celdas vacías y no numéricas. No lee un .zip ni
  una hoja de cálculo (para eso `read_zip_member`). Se descartó guardar el
  archivo en disco entre llamadas (el resultado de cada pregunta se guarda 30
  minutos en memoria) y un modo "streaming" por bloques: a estos tamaños no lo
  justifican, y un miembro de .zip seguiría el camino de `read_zip_member`.
- **Verificación independiente (2018):** una suma aparte con `Decimal` sobre el
  mismo archivo da 50.334 filas, 188.851.629.437,72 de `TOTAL_VENTAS` y
  79.478.758.026,36 para Pichincha, idéntico a `aggregate_csv`. 2025:
  265.976.992.905,41 de ventas y 217.307.142.012,08 de compras, con 47.784 filas.

### ZIP en hosts sin HTTP Range

`list_zip_contents` y `read_zip_member` fallaban con cualquier host que
respondiera 200 a una petición de rango (el del SRI es uno). Ahora, si el
.zip pesa hasta 20 MB, se baja entero una vez (se guarda 5 minutos para que
`read_zip_member` tras `list_zip_contents` no lo baje dos veces) y se sirven
los rangos desde memoria, con la misma validación (CRC, tamaños, cifrado,
ZIP64). Pasado ese tamaño el error dice que el host no admite Range y que el
.zip pesa más de 20 MB. Los mensajes de los previews que mandaban a
`download_resource` (también de 5 MB) ahora mandan a `list_zip_contents` y
`read_zip_member`, o al enlace directo.

### Abierto

Los dos pendientes de esta pasada se resolvieron en la cuadragésima novena.

## Cuadragésima novena pasada — .zip grandes: Range del SRI, respaldo en disco y `aggregate_csv` sobre un miembro (2026-11-27)

Punto de partida: los dos pendientes de la pasada anterior. `aggregate_csv` no
entraba en un miembro de .zip (el CSV de Pichincha pesa 740 MB y solo se leía
por la cabeza), y un host sin Range con un .zip de más de 20 MB no tenía lectura
parcial (los RUC de Guayas y Pichincha, 148 y 156 MB, exigían subir
`ECUADOR_MCP_NO_RANGE_ZIP_MB`).

### El host de los RUC sí admite Range

- Los .zip de RUC están en
  `descargas.sri.gob.ec/download/datosAbiertos/SRI_RUC_<Provincia>.zip`. Con
  `curl -H "Range: bytes=-65579"` responde 206. Con
  `Accept-Encoding: gzip, deflate`, que es lo que httpx manda por defecto,
  responde 200 con el archivo entero (10,8 MB recibidos en 25 s antes de cortar);
  con `Accept-Encoding: identity` vuelve a dar 206. Por eso el cliente lo tomaba
  por un host sin Range y bajaba el .zip completo: en Azuay (29 MB)
  `list_zip_contents` tardaba 51 s.
- `_fetch_range` manda ahora `Accept-Encoding: identity`: Azuay lista en 3,1 s y
  nada se baja entero. Los offsets de un .zip son de los bytes guardados, así
  que `identity` es también lo correcto en general.
- Velocidad medida desde una conexión doméstica el 2026-11-27: 0,5 MB/s con
  `curl` y de 0,16 a 0,23 MB/s dentro de las dos lecturas completas de Azuay. A
  ese ritmo Pichincha (156 MB) tardaría de 5 a 16 minutos y pasaría el plazo de
  10; no se midió desde Render, y desde Oracle el SRI no responde.
- `www.sri.gob.ec` (los CSV de ventas) no contestó a `curl` desde esta máquina,
  con ni sin `identity`: no se pudo ver si ese host también depende del
  encabezado. Esos CSV no son .zip y `aggregate_csv` los baja enteros.

### Respaldo en disco para hosts que sí ignoran Range

- El .zip entero se baja a un `tempfile.SpooledTemporaryFile`: en memoria hasta
  20 MB y en un archivo temporal sin nombre más allá. El sistema operativo lo
  borra al cerrarlo o al terminar el proceso, también tras un fallo, así que no
  queda nada que barrer. `helpers/zip_blob.SpooledBlob` se corta con `blob[a:b]`
  igual que `bytes`, y todo el análisis del directorio central y de los miembros
  sigue como estaba.
- El tope de la descarga pasa de 20 a 400 MB (`ECUADOR_MCP_NO_RANGE_ZIP_MB`,
  máximo 1024) y tiene un plazo de 10 minutos; una lectura detenida sigue
  fallando a los 30 s. Dos llamadas por el mismo .zip comparten una descarga. La
  caché de 5 minutos guarda hasta dos archivos y un `call_later` suelta el
  temporal cuando vence la entrada.

### `aggregate_csv` sobre un miembro (`member`)

- `locate_zip_member` busca el miembro (solo `.csv`, `.tsv`, `.txt`; rechaza
  carpetas, cifrados, métodos distintos de stored y deflate, y tamaños fuera de
  300 MB comprimido o 2 GB descomprimido) y deja sus bytes comprimidos a mano:
  el .zip entero si el host no admite Range, o solo los del miembro, bajados con
  Range a un archivo temporal, si lo admite. `iter_zip_member` los descomprime en
  trozos de 4 MB sin pasar del tamaño declarado y, al final, comprueba tamaño y
  CRC32: un .zip dañado falla en vez de dar un total sobre filas equivocadas.
- `aggregate_stream` es el mismo agrupador que `aggregate_bytes`, pero sobre un
  flujo, con un plazo de lectura de 180 s que revisa cada 65.536 filas.
- Medido con un CSV sintético de 734 MB y 4,6 millones de filas (67 MB
  comprimido, nueve columnas con el aspecto del RUC): 23,5 s (31 MB/s) y una
  memoria de proceso de 38 a 48 MB. Con datos reales, el RUC de Azuay (29 MB
  comprimido, 143 MB de texto, 413.846 filas) agrupado por
  `ESTADO_CONTRIBUYENTE`: ACTIVO 199.493, SUSPENDIDO 180.065, PASIVO 34.288
  (suman las 413.846 filas). Dos lecturas completas dieron los mismos totales, en
  127 y 183 s, casi todo descarga a la velocidad de arriba.

### Probado en Render (2026-11-27, tras el despliegue)

- Azuay: 67,5 s (unos 0,43 MB/s), con los mismos totales que desde la conexión
  doméstica.
- **Pichincha completo**, miembro `SRI_RUC_Pichincha.csv`: 155.882.985 bytes
  comprimidos y 776.776.049 de texto (741 MiB), 2.164.275 filas, agrupadas por
  `ESTADO_CONTRIBUYENTE` en 338,3 s con una sola llamada MCP: ACTIVO 1.034.847,
  SUSPENDIDO 922.313, PASIVO 207.115 (suman las 2.164.275 filas). Son unos
  0,46 MB/s de .zip por segundo entre descarga y lectura; no se separó cuánto fue
  de cada una. `/health` siguió respondiendo y Render no se reinició. El
  temporal de 156 MB cupo en su disco.
- Sin probar: Oracle (no alcanza al SRI), dos llamadas a la vez sobre el mismo
  .zip contra el servidor real, y el límite de disco temporal de Render.


## Quincuagésima pasada — revisión de la 0.15.3: codificación de `aggregate_csv`, caída del GeoServer del MAATE, archivos temporales (2026-11-28)

Punto de partida: una revisión del código y la operación de la 0.15.3. Lo
verificado en vivo y con pruebas locales:

### `aggregate_csv` leía mal un archivo Windows-1252 con el primer acento tarde

- La codificación se decidía con los primeros 64 KB y el resto se decodificaba
  como UTF-8 reemplazando los bytes inválidos. Un CSV en Windows-1252 con 72 KB
  de filas ASCII y luego `CAÑAR` devolvía el grupo `CA\ufffdAR`, y un filtro
  `{"PROVINCIA": "CAÑAR"}` no encontraba ninguna de las 2 filas, sin aviso.
- Ahora UTF-8 se lee de forma estricta y el primer byte que no es UTF-8 hace
  releer el archivo como Windows-1252, dentro del mismo límite de tiempo. Un
  miembro de .zip se vuelve a descomprimir desde su archivo temporal.

### El GeoServer del MAATE estuvo caído, no bloqueado

- El smoke diario falló el 2026-11-27 (runner en westus) y el 11-28 (eastus2)
  con `ConnectTimeout` en `maate`, en las dos pasadas; el 11-27 también en
  `igm`. Los mismos checks pasaron el 11-23 (us-east-1), el 11-25
  (westcentralus) y el 11-26 (centralus).
- Desde una conexión doméstica en Ecuador, el 11-28, el puerto 8080 de
  `ide.ambiente.gob.ec` no completó la conexión TCP (20 s, dos intentos)
  mientras el puerto 80 del mismo host respondía en 0,4 s. Es una caída del
  puerto del GeoServer para todos, no un bloqueo geográfico ni un fallo del
  cliente: `helpers/smoke_status.py` la clasifica como degradada
  (`maate_geoserver_down`), fuera de `GEOBLOCKED_SOURCES`.
- El IGM respondió ese mismo día (200 en 2,2 s). Una sola caída no es un patrón:
  sigue contando como fallo.

### NASA POWER: noviembre sigue siendo GEOS-IT

- El 11-28 un rango del 1 al 27 de noviembre nombraba solo `GEOSIT`, y el punto
  de Quito seguía pasando de 4,88 mm el 31 de octubre a 40,59 mm el 1 de
  noviembre. MERRA-2 aún no cubre noviembre.
- La nota del tool ya no cita cifras con fecha (NASA las revisa): explica que
  los días GEOS-IT son provisionales y que la serie salta. Las cifras quedan
  aquí y en el comentario de `helpers/nasa_power_client.py`.

### Archivos temporales de los .zip

- En un host con Range, dos llamadas simultáneas por el mismo miembro lo bajaban
  dos veces (el candado por URL y el caché de 5 minutos solo cubrían la descarga
  completa de un host sin Range). Con 8 peticiones concurrentes
  (`MCP_MAX_CONCURRENT_REQUESTS`) podían coexistir 8 archivos de 300 o 400 MB.
- Ahora las llamadas por el mismo miembro comparten una descarga, y hay un
  máximo de dos miembros sumándose a la vez y dos descargas completas a la vez;
  las demás esperan su turno.
- Sin medir todavía: el límite de disco temporal de Render y el comportamiento
  con llamadas de más de 338 s.

### Qué instancia corre qué commit

- `/health` daba la versión pero no el commit, así que dos servidores en 0.15.3
  podían estar en commits distintos sin que se notara. Ahora devuelve `commit`
  (de `ECUADOR_MCP_COMMIT`, de `RENDER_GIT_COMMIT` o de `git rev-parse HEAD`).

## Quincuagésima primera pasada — fuentes candidatas y notas desactualizadas (2026-11-28/29)

Revisión de qué fuentes faltan, hecha solo con lectura de este documento y del
roadmap, búsquedas y una a tres peticiones GET por host con un cliente
genérico. No se abrió ningún archivo grande ni se llamó a los servidores
alojados. La mayoría de las instituciones ya estaba construida o tenía un
veredicto; lo nuevo es poco. Las cuatro correcciones de abajo se volvieron a
comprobar el 2026-11-29 con una petición cada una.

### Correcciones a notas anteriores

- **INAMHI sí tiene una API.** `https://servicios.inamhi.gob.ec/wp-json/inamhi/v1`
  responde 200 con JSON y 23 rutas, entre ellas `tiempo-real/{lat}/{lon}`,
  `tiempo-real-5min`, `tiempo-real-horario`, `lluvia-horas/{lat}/{lon}`,
  `proyeccion/{lat}/{lon}`, `pronostico`, `advertencias`, `temperaturas`,
  `reporte-diario` y `redes/estado`. `tiempo-real/-0.22/-78.51` devolvió 17
  estaciones a menos de 15 km de Quito (M0024 IÑAQUITO, M0002 LA TOLA, M0003
  IZOBAMBA) con código, nombre, distancia, lluvia de 5 y 15 minutos y una
  observación de hace 4,5 minutos. Es la única serie de estaciones encontrada:
  NASA POWER es una rejilla satelital y el GeoServer del INAMHI no tiene capa
  de estaciones. Reservas: la API no está documentada, existe para el widget
  del propio sitio y no publica términos de uso; la cobertura es desigual
  (`tiempo-real-horario` para Guayaquil devolvió 25 estaciones, todas
  `sin_series`, y un 403 de origen). No tocar las rutas `registro`,
  `redes/actualizar` ni `inconsistencias`. Corrige la Cuadragésima quinta
  pasada, que decía que no se encontró API.
- **El boletín de deuda pública del MEF sí se sigue publicando.** Lo que está
  detenido en agosto de 2021 es la copia en CKAN. `finanzas.gob.ec` redirige a
  `economicoproductivo.gob.ec`, y su API de medios
  (`/wp-json/wp/v2/media?search=deuda`) lista
  `Boletin-de-deuda-MARZO-2026.xlsx` (2026-05-29), su revisión
  `Boletin-de-deuda-MARZO-2026-17.06.2026.xlsx` (2026-06-18) y las
  presentaciones hasta `Boletin-Deuda-Publica-ABRIL-2026.pptx` (2026-07-01).
  La página `/deuda-publica/` solo enlaza archivos de 2012-2013, así que el
  listado útil es la API de medios. No se abrió el XLSX ni se comprobó si hay
  meses posteriores a abril de 2026 con otro nombre.
- **Guayaquil tiene datos públicos en ArcGIS Online.** `datos.guayaquil.gob.ec`
  sigue sin responder, pero la organización del Municipio
  (`https://services7.arcgis.com/NWWHhu45fOJtCgG3/arcgis/rest/services?f=json`)
  lista 330 servicios públicos: uso de suelo, PUGS 2023-2027, límites de
  parroquias urbanas, deslizamientos, inundaciones, amenaza de incendios
  forestales, establecimientos de salud y educación, catastro turístico,
  cobertura wifi, estaciones de bomberos y estructura vial. **Hay que excluir**
  `PROPIETARIOS_PREDIOS_URBANOS`, `Deudas_Predios_gdb`, las capas de cámaras y
  los formularios de Survey123, que contienen datos personales o sensibles. No
  se revisó el número de filas ni la fecha de cada capa.
- **El volcado OCDS anual de SERCOP existe.** El registro de Open Contracting
  (`https://data.open-contracting.org/en/publication/110`) ofrece un archivo
  por año de 2015 a 2026 (`2015.jsonl.gz` … `2026.jsonl.gz`, también
  `.csv.tar.gz` y `.xlsx`). Es el volcado que la nota de `get_resumen_compras`
  daba como requisito para la cobertura completa. No se comprobó el tamaño de
  los archivos.

### Candidatas nuevas

| Fuente | Qué se comprobó | Encaje | Veredicto |
|---|---|---|---|
| API REST del INAMHI | Ver arriba | Tool nuevo por cantón o coordenada, con la tabla de centroides | Incluir; esfuerzo medio |
| Boletín de deuda del MEF (XLSX) | Ver arriba | `search_archivos(fuente="mef_deuda")`, mismo patrón que `msp_precios` | Incluir; esfuerzo bajo |
| ArcGIS del Municipio de Guayaquil | Ver arriba | `helpers/arcgis_client.py`, `search_capas_geo(fuente="guayaquil")` con catálogo curado | Incluir; el trabajo es curar |
| Banco Mundial: otras bases y PIP | `api.worldbank.org/v2/sources` lista gobernanza (3), deuda internacional (6), deuda pública trimestral (20), género (14), Findex (28); `pip/v1/pip?country=ECU&year=all` devolvió 29 años de encuesta (1987-2025) con pobreza y Gini | Parámetro `source` en `fuente="wdi"` y `fuente="pip"` | Incluir; esfuerzo bajo |
| UNICEF (SDMX) | `sdmx.data.unicef.org/ws/public/sdmxapi/rest/data/UNICEF,CME,1.0/ECU…` respondió 200 sin llave | `helpers/sdmx_json.py`, `fuente="unicef"` | Incluir; contenido inferido del catálogo |
| UNESCO UIS | `api.uis.unesco.org/api/public/data/indicators?indicator=CR.1&geoUnit=ECU` devolvió una serie anual desde 2000, sin llave | `fuente="uis"` | Incluir; términos sin leer |
| GBIF | `api.gbif.org/v1/occurrence/search?country=EC&limit=0`: 12.629.514 registros, sin llave | Tool nuevo; la licencia varía por dataset y hay que mostrarla | Incluir si se abre el dominio de biodiversidad |
| Observatorio de Turismo de Galápagos | `observatoriogalapagos.gob.ec/arribos-anuales` incrusta un informe público de Power BI | `helpers/sut_powerbi_client.py` | Más adelante; falta leer el esquema |
| INOCAR, tabla de mareas | `inocar.mil.ec/mareas/form_mareas.php`: formulario con 25 puertos, datos desde 2003 | Cliente nuevo | Más adelante; falta la petición del formulario |
| API de ODS de la ONU | `unstats.un.org/sdgs/UNSDGAPIV5/v1/sdg/Series/Data?seriesCode=SI_POV_DAY1&areaCode=218`: 162 observaciones | — | Más adelante; se solapa con CEPALSTAT |
| HDX (CKAN) | `data.humdata.org/api/3/action/package_search?fq=groups:ecu`: 265 datasets | `ckan_client`, `source="hdx"` | Más adelante; mucho es republicación |
| Open-Meteo, calidad del aire | Respondió PM2.5 y PM10 por hora para Quito, sin llave | — | Más adelante; es modelo, no monitores, y faltan sus términos de uso |
| USGS, catálogo sísmico | 62 eventos en 2026 en el recuadro de Ecuador | Opción de `search_sismos` | Más adelante; aporta poco sobre el IG-EPN |

No se comparó la lista de indicadores de las fuentes internacionales con lo que
ya devuelven CEPALSTAT, WDI, OMS y OIT, así que el solapamiento es desconocido.

### Descartadas o bloqueadas

- **Fiscalía (`fiscalia.gob.ec/estadisticas-fge/`).** Reto de Incapsula de 212
  bytes; coincide con el veredicto anterior.
- **CONADIS.** Tableau Public incrustado; el `.csv` devolvió 404 detrás de un
  captcha de AWS WAF.
- **Global Forest Watch.** 403: pide llave de API.
- **FMI DataMapper.** 403 a un cliente genérico.
- **Asamblea (proyectos de ley) y Corte Constitucional.** Aplicaciones sin API
  visible; el alcance legislativo y de jurisprudencia sigue sin decidir.
- **Función Judicial (e-SATJE).** Búsqueda por nombre de persona; no se pidió
  nada.
- **Quito en ArcGIS.** No se identificó una organización oficial; `SALUDQUITO`
  son sobre todo formularios.
- **Precios de combustibles.** No se encontró fuente estructurada; la API de
  WordPress de Petroecuador devolvió 404.

### Sin verificar

- **Lista de organizaciones del CKAN nacional.** `organization_list` devolvió
  403 con una página de bloqueo; la Vigésimo tercera pasada se detuvo en 100
  resultados, así que pueden quedar organizaciones sin documentar.
- **BIESS.** La portada respondió (8,9 MB); no se revisó su sección de
  estadísticas.
- **Cognos del MEF (`bi.finanzas.gob.ec`).** Responde con una página de IBM
  Cognos; no se confirmó si hay informes públicos sin sesión.
- **No examinadas:** BanEcuador, CONAFIPS, UAFE, CPCCS, INIAP, CACES, INSPI.

### Fuentes consolidadas, prueba en vivo (2026-11-28)

Tras mover el código compartido a `helpers/wfs_common.py` y
`helpers/download_monitor.py` se hizo una llamada de catálogo y una de detalle
por fuente desde una conexión doméstica: IGM (737 capas), INAMHI (282), MAG
(278), SGR (19 categorías), ARCSA (27) y CENACE (11) respondieron con la misma
forma de resultado. MAATE (`ide.ambiente.gob.ec:8080`) y Educación Superior
(`educacion.gob.ec`) no aceptaron la conexión desde esa red, la VM de Oracle ni
Render, el 28 y el 29 de noviembre; las dos caídas ya están clasificadas en
`helpers/smoke_status.py`.

## Quincuagésima segunda pasada — fuentes candidatas construidas (2026-11-29)

Se construyeron las fuentes de la lista anterior una por una, cada una con sus
propias peticiones de comprobación: unas pocas GET por host, con un cliente
genérico, sin tocar los servidores alojados. Lo que sigue es lo que cada una
mostró antes de escribir el analizador.

### Boletín de deuda pública del MEF

- **`search=deuda` no basta.** La API de medios
  (`economicoproductivo.gob.ec/wp-json/wp/v2/media?search=deuda&per_page=100`)
  devolvió 44 elementos en una página (`X-WP-Total: 44`), pero faltan los libros
  de enero, febrero y abril de 2026, cuyo nombre no menciona la deuda:
  `BOLETIN-ENERO-2026_final_PUB.xlsx`, `BOLETIN-FEBRERO-2026_PUBLICACION.xlsx` y
  `BOLETIN-ABRIL-2026_final.xlsx`. Aparecen con `search=boletin&media_type=application`
  (56 elementos), junto con boletines de otro tipo: `Boletin-PGE-*` (PDF del
  presupuesto), `Boletin-Nro-*` (PDF de un consejo) y un boletín estadístico
  semestral. El cliente une las dos búsquedas y acepta un libro o una presentación
  si el nombre dice "deuda" o empieza por `BOLETIN-<MES>-<AÑO>`.
- **El libro de abril de 2026 es el boletín de deuda.** Se descargó una vez
  (864.144 bytes): 21 hojas (`INDICE` y 20 cuadros numerados), "Deuda pública
  agregada del sector público total / no financiero", "Saldo al 30 de abril de
  2026", cifras en miles de USD, con columnas de saldo inicial, desembolsos,
  amortizaciones, intereses, comisiones, otros flujos económicos y atrasos. Los
  de enero y febrero de 2026 no se abrieron: se aceptan por tener el mismo patrón
  de nombre y el mismo día de subida que su presentación.
- **Contenido de la lista (2026-11-29).** Presentaciones PPTX y libros XLSX por
  mes desde junio de 2025 hasta abril de 2026 (la última subida es del
  2026-07-01), más el acumulado de 2019 (`ENE-SEP`, `ENE-OCT`, `ENE-DIC`). Hay
  dos archivos para marzo de 2026 (el original del 2026-05-29 y una revisión con
  `17.06.2026` en el nombre, subida el 2026-06-18) y varias presentaciones subidas
  dos veces con distinta carpeta (`NOV-2025`, `AGO-2025`, `JUN-2025`). Los PDF de
  las presentaciones de 2019 y los documentos sueltos (términos de referencia,
  plan anual de endeudamiento, imágenes) no se listan. No hay boletín posterior a
  abril de 2026 en la API.
- Los nombres traen acentos sin codificar (`Boletín`); el cliente devuelve el
  enlace con el camino codificado.

### Banco Mundial: otras bases y PIP

- **71 bases.** `api.worldbank.org/v2/sources?format=json&per_page=100` devolvió
  71 (WDI 2, gobernanza 3, deuda internacional 6, género 14, salud y nutrición
  16, deuda pública trimestral 20, Findex 28...). Algunos nombres traen un espacio
  inicial.
- **Gobernanza (3) responde por la ruta de siempre.** El catálogo
  (`/v2/indicator?source=3`, 36 indicadores) usa ids como `GOV_WGI_CC.EST`, no los
  `CC.EST` que se esperaban (con ese id la API contestó "The provided parameter
  value is not valid"). `/v2/country/ECU/indicator/GOV_WGI_CC.EST?source=3&date=2020:2024`
  devolvió cinco años (2024: -0,774) y la cabecera trae `sourceid`. Sin `source`
  la API encontró el mismo id, así que el parámetro sirve para desambiguar.
- **Deuda internacional (6) no sirve por esta ruta.** Su catálogo se lista
  (577 indicadores, `BN.CAB.XOKA.CD` entre ellos), pero un id de ese catálogo con
  `source=6` devolvió "The indicator was not found. It may have been deleted or
  archived" (también `DT.DOD.DECT.CD`). Tiene una dimensión de área contraparte
  que esta ruta no expresa; no se probó la ruta `/sources/6/...`. La deuda
  externa sigue en WDI.
- **Deuda pública trimestral (20).** El catálogo lista 564 indicadores
  (`DP.DOD.DECD.CR.BC` ...); la serie probada (`DP.DOD.DECD.CR.CG.Z1`) no trajo
  filas para Ecuador en 2023-2026, así que no se vio el formato de período
  trimestral de esta base. El cliente ya conserva etiquetas como `2020Q1`.
- No se probaron género (14), salud (16) ni Findex (28).
- **PIP.** `api.worldbank.org/pip/v1/pip?country=ECU&year=all` devolvió 29 filas
  (26.128 bytes, JSON, sin llave): años de encuesta 1987-2025, ENEMDU desde 2003
  (antes EPED y ECV), bienestar siempre `income`. La línea de pobreza es 3 en
  todas las filas. `headcount` y `gini` son fracciones. 1987, 1995 y 1998 son
  solo urbanos; `comparable_spell` separa 1987, 1994, 1995, 1998, 1999, 2000,
  2003-2006 y 2007-2025. `pip-info` lista versiones de datos con PPA 2021 y
  2017 (la más nueva `20260922_2021_01_02_PROD`); no se pidió una versión, así
  que la fila trae lo que la API da por defecto, y no se confirmó contra la
  documentación de PIP que `mean` y `median` sean por persona al día (así se
  informan). No se comparó con las series `SI.POV.*` de WDI, que son un
  solapamiento probable.
- No se expuso la línea de pobreza (`povline`) ni `fill_gaps`: la herramienta
  devuelve solo las estimaciones de años con encuesta a la línea por defecto.

### UNICEF (SDMX)

- **Catálogo.** `sdmx.data.unicef.org/ws/public/sdmxapi/rest/dataflow/UNICEF?detail=allstubs&format=sdmx-json`
  devolvió 46 flujos (24.825 bytes): CME, NUTRITION, IMMUNISATION,
  WASH_HOUSEHOLDS, EDUCATION, PT, CHLD_PVTY, GLOBAL_DATAFLOW, DM y otros, varios
  marcados `[DRAFT]` (HAZARD_*). Todos en versión 1.0 salvo SDG_PROG_ASSESSMENT
  (1.1).
- **Formato.** La respuesta de datos es SDMX-JSON 1.0 (`structure` y
  `dataSets`) pero dentro de un objeto `data`, a diferencia del FMI (sin
  envoltura) y de la OIT (2.0, con `structures`). Cada observación es
  `[valor, REF_PERIOD, LOWER_BOUND, UPPER_BOUND, OBS_STATUS]`; el valor llega como
  texto.
- **Claves.** La versión puede omitirse (`UNICEF,CME/...` toma la última) y una
  clave corta funciona: `UNICEF,CME/ECU?lastNObservations=1` devolvió las 78
  series de Ecuador (34 indicadores por sexo; 19.521 bytes). REF_AREA fue la
  primera dimensión en CME y en GLOBAL_DATAFLOW, los dos flujos probados. Una
  clave sin datos (`XYZ.CME_MRY0T4`) es un 404 con
  `{"errors":[{"code":404,"message":"No data for data query ..."}]}`.
- **Valor comprobado.** Mortalidad de menores de cinco años de Ecuador
  (`ECU.CME_MRY0T4._T._T`): 13,05 en 2023 y 12,88 en 2024 por 1.000 nacidos
  vivos.
- No se comparó con las series de la OMS y del WDI que cubren mortalidad
  infantil, vacunación y nutrición, ni se leyeron los términos de uso.

### UNESCO UIS

- **Catálogo.** `api.uis.unesco.org/api/public/definitions/indicators` devolvió
  5.302 indicadores (2.008.271 bytes, servidos desde CloudFront) en cuatro temas:
  EDUCATION, SCIENCE_TECHNOLOGY_INNOVATION, CULTURE y
  DEMOGRAPHIC_SOCIOECONOMIC. Cada uno trae código, nombre, tema, fecha de la
  última publicación ("November 2026 Data Release") y los años que cubre.
- **Datos.** `/data/indicators?indicator=CR.1&geoUnit=ECU&start=2018&end=2022&indicatorMetadata=true`
  devolvió cinco registros (`year`, `value`, `magnitude`, `qualifier`; los dos
  últimos nulos) y, con `indicatorMetadata`, el nombre y una definición larga
  del glosario. Sin `start`/`end` la serie empieza en 2000. Los valores son de
  precisión simple (98.19999694824219 por 98,2); el cliente los recorta a seis
  cifras significativas.
- **Código inexistente.** `indicator=NOPE.X` responde 200 con `records` vacío y
  `{"code":"UIS::HINT::001","message":"The indicator could not be found, NOPE.X"}`
  en `hints`; el cliente muestra ese mensaje.
- **Valor comprobado.** Tasa de finalización de primaria de Ecuador (`CR.1`):
  98,8 % en 2023.
- No se leyeron los términos de uso de la API ni se compararon sus series con
  las de educación de WDI y CEPALSTAT.

### API REST del INAMHI

Unas diez GET con un cliente genérico, ninguna a `registro`, `redes/actualizar`
ni `inconsistencias`, y sin el parámetro `refresh` de `advertencias`.

- **Índice.** `/wp-json/inamhi/v1` lista 23 rutas, todas GET; ninguna declara
  argumentos salvo `tiempo-real` (lat, lon) y `advertencias` (refresh).
- **`tiempo-real/{lat}/{lon}`.** Estaciones a menos de `near_km` (15) con
  `codigo`, `nombre`, `distancia_km`, `precipitacion_mm`, `lluvia_15min_mm`,
  `mm_h`, `observado_local` y `antiguedad_minutos`, más un resumen (`status`,
  `rt5`, `temp`, `rad`). Quito: 19 estaciones (después 17 y una sin dato
  reciente desde el centroide del cantón), Guayaquil 5, Loja 14, el centroide de
  Taisha ninguna. `mm_h` es una intensidad, y `precipitacion_mm` un acumulado de
  período no documentado: Izobamba mostraba 1,5 mm con 0 en los últimos 15
  minutos. Sin estaciones cerca, la respuesta cambia a `source: horario` con
  `max_age_minutes` 190 y toma la temperatura de una estación lejana
  (`temp.aproximada: true`, `km: 86` en Taisha).
- **`pronostico`.** 30 localidades (16.203 bytes) del pronóstico oficial,
  reenviado desde `inamhi.gob.ec/api_pronos/forecast/daily_forecast/list_by_date_now/`:
  nombre, provincia, fecha, coordenadas, temperatura mínima y máxima (como
  texto) y la condición de cada período (madrugada, mañana, tarde, noche).
- **`advertencias`.** `alerts` vacío el 2026-11-29; `sources` muestra que el
  servidor descargó `advertencia.pdf` (2 MB) y `nowcasting.pdf` (3 MB) y no
  encontró "la vigencia o el fenómeno" en ninguno. Una lista vacía no prueba
  que no haya advertencias.
- **Descartadas.** `tiempo-real-horario` respondió con `status: unknown` y las
  25 (Guayaquil) y 43 (Quito) estaciones `sin_series`, casi todas con `http: 403`
  del servicio de origen. `proyeccion/{lat}/{lon}` mezcla el modelo WRF con las
  estaciones y declara `pronostico_oficial: no`; no se expone. `lluvia-horas`
  devolvió `{"ok":true,"mostrar":false}` para Quito.
- Sin términos de uso publicados. No se midió la cobertura del país completo ni
  si el servidor limita la tasa.

### Municipio de Guayaquil en ArcGIS Online

- **Lista.** `services7.arcgis.com/NWWHhu45fOJtCgG3/arcgis/rest/services?f=json`
  devolvió 331 servicios (58.118 bytes), casi todos FeatureServer, con
  duplicados y vistas de prueba (`EQUIPAMIENTOS_URBANOS_view_PRUEBA`) y unas
  quince capas de puntos wifi distintas.
- **Revisión de campos.** Para 14 candidatas se leyó `FeatureServer/layers?f=json`
  y el conteo (`returnCountOnly`). 13 solo traen atributos de lugar, zonificación,
  amenaza o equipamiento y entraron (el uso de suelo tiene tres capas, así que
  son 15 claves). `PUNTOS_WIFI` (8.649 puntos) tiene un campo `LOGIN`, que parece
  el usuario de quien cargó el punto, y quedó fuera.
- **Conteos y fechas (2026-11-29).** Parroquias urbanas 16; uso de suelo 2.666
  (cabecera), 3.037 (rural) y 214 (cabeceras parroquiales); clasificación del
  suelo urbano 18 (2021); susceptibilidad a deslizamientos 25.100 (capa 20 del
  servicio, editada en 2025); eventos de inundación 291 (editada en 2025);
  puntos vulnerables por basura 101 (2025, capa 1); amenaza de incendios
  forestales 511; PGA 31; equipamientos de salud 18; educativos 1.582;
  cuarteles de bomberos 46; mercados 40; estructura vial urbana 441 (última
  edición 2018). El texto llega en UTF-8 limpio.
- **Excluidas a propósito.** `PROPIETARIOS_PREDIOS_URBANOS`, `Deudas_Predios_gdb`,
  las capas de cámaras (`PARQUES_VIDEO_VIGILANCIA` y otras), los formularios de
  Survey123 y sus resultados, y `PUNTOS_WIFI`. El cliente solo resuelve claves de
  su lista curada, así que esos nombres, o una URL de la organización, se
  rechazan sin hacer ninguna petición.
- No se revisaron los otros ~300 servicios uno por uno; el catálogo puede
  crecer con la misma revisión de campos.

## Archivo del roadmap (2026-11-24)

El 2026-11-24 se limpió [ROADMAP.md](ROADMAP.md). Las filas de ese archivo que ya
estaban hechas, que se verificaron sin trabajo pendiente o que cargaban historia
larga salieron de allí, y su texto completo queda aquí sin cambios. Los nombres
de tools son los de entonces; varios se fusionaron después en `search_archivos`,
`search_capas_geo`, `search_cortes` y `search_bce_paginas`.

### Ya hecho o resuelto

Filas que ya estaban hechas o resueltas, o que repetían otra fila. Lo hecho quedó en Hecho, en una línea cuando aplicaba.

#### Contrato de respuesta para agentes

*Sección del roadmap: Pendiente › Producto: portable y usable desde móvil.*

**Estado:** Hecho 2026-11-07 salvo lista blanca de campos

**Qué faltaba:** Desde 2026-11-07: tope de bytes uniforme (`ECUADOR_MCP_MAX_RESPONSE_BYTES`, 200 KB) declarado en `metadatos.truncado`, `metadatos.paginacion` común y bloques `resource_link` para las listas de archivos; y los catálogos cacheados responden con la última copia buena (hasta 7 días, `frescura: "obsoleta"`) cuando su fuente cae. Antes: Las 83 tools publican un `outputSchema` por familia (búsqueda, listado, archivos, serie, tabla, ficha; `helpers/result_types.py`) y llevan el bloque `metadatos` (`contrato`, `fuente`, `url_fuente`, `consultado_en`, `esquema`) en `structuredContent`, desde 2026-11-04. Los tools que no lo arman solos reciben uno genérico desde lo que la respuesta ya dice de sí misma (`fecha_corte`/`fecha_publicacion`/`frescura` quedan `null` salvo en BCE y Supercías). El schema publicado es compacto para no pasar el presupuesto de `tools/list` (97k de 110k caracteres). La lista blanca de campos por familia queda fuera a propósito → MCP_ARCHITECTURE.md § Fase 6

#### Rate limiting por usuario/IP y proxy HTTPS

*Sección del roadmap: Pendiente › Producto: portable y usable desde móvil.*

**Estado:** Parcial — falta el proxy real

**Qué faltaba:** Cuotas por cliente/IP + límite global + Bearer opcional + TLS directo vía Uvicorn ya existen; falta proxy HTTPS/DNS/política operativa del endpoint remoto

#### EMOE y coyuntura

*Sección del roadmap: Pendiente › BCE — cobertura completa de BCEData e IEM.*

**Estado:** Parcial

**Qué faltaba:** Expectativas económicas, confianza del consumidor, inflación y ciclo económico resueltos vía sistema de índices; mercado laboral (BCEData id_grupo 64/65/68/102) y pobreza/desigualdad (`search_inec_publicaciones`) confirmados ya cubiertos por tools existentes, sin código nuevo → RESEARCH.md § Vigésimo segunda pasada

#### Catálogo de publicaciones

*Sección del roadmap: Pendiente › BCE — cobertura completa de BCEData e IEM.*

**Estado:** Parcial

**Qué faltaba:** `search_archivos(fuente="bce_publicaciones")` solo expone ventana rodante (~30 recientes), sin fecha ni paginación; Cifras Económicas del Ecuador ya cubierta vía `search_bce_indices` (243 archivos, 2005-2025) y el calendario de publicaciones futuras vía `search_bce_calendario` (523 entradas) → RESEARCH.md § Vigésimo segunda pasada

#### Fuente masiva actualizable

*Sección del roadmap: Pendiente › Supercías — pipeline financiero.*

**Estado:** No iniciado

**Qué faltaba:** Usar el Ranking de Compañías oficial (`bi_ranking.csv` + tablas auxiliares, actualización cada 24h) en vez del proceso manual actual

#### INEC — preview de archivos grandes

*Sección del roadmap: Pendiente › Otros ítems parciales.*

**Estado:** Parcial

**Qué faltaba:** `list_zip_contents` lista miembros de ZIP vía HTTP Range sin descargar todo, y `read_zip_member` (2026-11-07) lee un miembro CSV/TSV/TXT o de hoja de cálculo bajando solo sus bytes (caso real: los 90 tabulados CSV de la ENDI R3); un CSV de cualquier tamaño se lee desde su inicio (hasta 5 MB) y las hojas de cálculo y los .zip internos hasta 20 MB (2026-11-24). Sigue decidido en contra de un índice pre-construido por dataset y de cualquier transferencia completa de archivo. Desde la misma fecha ambos tools leen ZIP64, y read_zip_member detecta el encabezado real de los tabulados (bloque de título arriba, cientos de columnas vacías)

#### Simplificar y armonizar la arquitectura MCP

*Sección del roadmap: Pendiente › Calidad y arquitectura.*

**Estado:** Parcial — fases 0-3 publicadas en 0.8.9

**Qué faltaba:** Duplicados retirados (115 → 113), perfiles público/mantenimiento, `title`/anotaciones/`Literal` en 113/113 y `structuredContent` + `isError` en todas. Lo que la medición del 2026-09-18 dejó abierto son las fases 4-8 de [MCP_ARCHITECTURE.md](MCP_ARCHITECTURE.md), en las filas de abajo

#### Presupuesto de contexto de `tools/list`

*Sección del roadmap: Pendiente › Calidad y arquitectura.*

**Estado:** Hecho en 0.9.0-0.10.0

**Qué faltaba:** 199k → ~80k caracteres (≈50k → ≈20k tokens): descripciones cortas con referencia completa en `ecuador://herramientas/{nombre}`, cada parámetro descrito en el schema, 121 → 90 tools (fusiones por `fuente`, perfil `public` por defecto). Gate en `tests/test_tools_list_budget.py`. Pendiente opcional: perfiles por dominio (decidido no hacerlo por ahora) → MCP_ARCHITECTURE.md

#### `outputSchema` en los tools MCP

*Sección del roadmap: Pendiente › Calidad y arquitectura.*

**Estado:** Hecho 2026-11-04

**Qué faltaba:** Retorno anotado `Annotated[CallToolResult, Resultado<Familia>]` en las 85 tools; el SDK publica y valida el schema. Se publica compacto (`helpers/mcp_server.compact_output_schema`) porque el completo duplicaba `tools/list` a 222k caracteres → MCP_ARCHITECTURE.md § Fase 5

#### Telemetría de uso de tools

*Sección del roadmap: Pendiente › Calidad y arquitectura.*

**Estado:** Hecho en 0.9.0

**Qué faltaba:** `/usage` (HTTP) y `usage.jsonl` con `ECUADOR_MCP_USAGE_LOG=1`, resumido por `scripts/usage_report.py` → MCP_ARCHITECTURE.md § Fase 8

### Verificado, sin trabajo pendiente

Filas verificadas en vivo sin trabajo pendiente: bloqueadas, de bajo valor, fuera de alcance o sin datos nuevos. Quedó una línea en Descartado.

#### Sector eléctrico — Power BI de pérdidas de ARCONEL

*Sección del roadmap: Pendiente › Otras fuentes por explorar.*

**Estado:** No iniciado, baja prioridad

**Qué faltaba:** Embed público con esquema accesible; duplica las capas ArcGIS de balance y `reportes.arconel.gob.ec` → RESEARCH.md § Trigésimo quinta pasada

#### Consejo de la Judicatura — Estadística Judicial, resto del portal

*Sección del roadmap: Pendiente › Otras fuentes por explorar.*

**Estado:** Parcial — 10 tableros construidos (ver Hecho)

**Qué faltaba:** `medidasdeproteccion.html` enlaza un reporte Power BI de otro tenant (`t=b720ecd0-…`) cuya llave no resuelve en ninguno de los clústeres probados (401 `UnableToFindKeyInDBorCacheException`); `causas.html` es un stub vacío (8 KB, sin reporte) y el resto de las páginas listadas en el portal (violencia/femicidio) no tienen reporte propio → RESEARCH.md § Judicatura Power BI

#### Registro Oficial (gaceta oficial)

*Sección del roadmap: Pendiente › Otras fuentes por explorar.*

**Estado:** Fuera de alcance (decidido 2026-11-07)

**Qué faltaba:** Normativa, no datos estadísticos: Daniel lo dejó fuera del alcance del proyecto. Lo técnico queda anotado por si cambia la decisión: Listado abierto vía `admin-ajax.php` (`action=get_term_post_kilur_con_imagen`) por año, mes y tipo de edición (ordinaria, suplementos, especial, constitucional, jurídica, índice), 12 por página, 2001-2026; PDFs públicos en `esacc.corteconstitucional.gob.ec` sin login ni captcha. Sin filtro por día: se pide el mes y se pagina. Queda la decisión de alcance (ver Datos legislativos) → RESEARCH.md § Trigésimo séptima pasada

#### Enterprise Surveys (Banco Mundial)

*Sección del roadmap: Pendiente › Otras fuentes por explorar.*

**Estado:** Verificado 2026-11-07, bajo valor

**Qué faltaba:** Fuente 13 de la API del Banco Mundial (115 indicadores), alcanzable con el cliente WDI; pero actualizada por última vez en 2022, solo la ronda 2017 de Ecuador → RESEARCH.md § Trigésimo octava pasada

#### BDE, PRO ECUADOR, SCPM

*Sección del roadmap: Pendiente › Otras fuentes por explorar.*

**Estado:** Verificado 2026-11-07, no construible hoy

**Qué faltaba:** BDE detrás de Imperva/Incapsula; PRO ECUADOR sin series (estudios e imágenes); SCPM con DNS público apuntando a localhost. Las cuentas provinciales y cantonales del BCE ya están en `search_bce_paginas` → RESEARCH.md § Trigésimo octava pasada

#### CORDES

*Sección del roadmap: Pendiente › Otras fuentes por explorar.*

**Estado:** No iniciado, bajo valor confirmado

**Qué faltaba:** Think tank privado (fundado 1984) que publica libros/PDFs; sin evidencia de una base de datos pública o API tras verificación en vivo — protección anti-bot no confirmada pero tampoco relevante si no hay dato estructurado que extraer → RESEARCH.md § Fuentes externas de sociedad civil, § Vigésimo cuarta pasada

#### Nowcast / Encuesta de Expertos

*Sección del roadmap: Pendiente › Otras fuentes por explorar.*

**Estado:** No iniciado, valor cuestionado

**Qué faltaba:** Confirmado que el BCE solo publica PIB trimestral con ~3 meses de rezago, sin producto de "nowcast" oficial y en vivo; el EMOE (`indice-de-expectativas-de-la-economia-indice`, ya cubierto vía `search_bce_indices`) es lo más cercano a una encuesta de expectativas real → RESEARCH.md § Vigésimo cuarta pasada

#### Vivienda MIDUVI

*Sección del roadmap: Pendiente › Otras fuentes por explorar.*

**Estado:** Verificado 2026-11-07, sin datos nuevos

**Qué faltaba:** Vivienda pasó al MIT (`www.mit.gob.ec/vivienda/`, `plan-vivienda.mit.gob.ec`); su API pide token. El CKAN `miduvi` (5 paquetes Casa para Todos) está congelado desde 2021-12 y ya es alcanzable con los tools CKAN → RESEARCH.md § Trigésimo novena pasada. Nota previa: El ministerio se renombró a "Hábitat y Vivienda" (`habitatyvivienda.gob.ec`) — verificado en vivo que también falla a nivel TLS: el certificado presentado cubre ~25 otros dominios `.gob.ec` pero no este, un problema de configuración TLS compartida del gobierno, no solo del dominio viejo; CKAN cubre parcialmente (5 datasets); entidad relacionada `viviendaydesarrollourbano.gob.ec` sin verificar en vivo → RESEARCH.md § Vivienda (MIDUVI), § Vigésimo cuarta pasada

#### Prensa

*Sección del roadmap: Pendiente › Otras fuentes por explorar.*

**Estado:** No iniciado, bajo valor confirmado

**Qué faltaba:** Fundamedios real y activo (informe semestral 2026: 100 agresiones enero-junio, histórico desde 2007) pero su contenido es informes narrativos en PDF, no datasets estructurados — encaja mejor con `read_pdf` puntual que con un tool dedicado; SECOM parece ser oficina de comunicación, no publicador de datos → RESEARCH.md § Vigésimo cuarta pasada

#### SENESCYT/Educación Superior

*Sección del roadmap: Pendiente › Otros ítems parciales.*

**Estado:** Parcial

**Qué faltaba:** Biblioteca y SIAU CTI ya cubiertos (ver Hecho); registro de títulos sigue bloqueado por captcha (no automatizable, por política) → RESEARCH.md § SENESCYT, § Vigésimo cuarta pasada

#### CEPAL — geoportal del Censo Ecuador

*Sección del roadmap: Pendiente › Otros ítems parciales.*

**Estado:** Parcial

**Qué faltaba:** 9 capas reales vía API, pero derivadas del Clasificador Geográfico de INEC (fuente primaria); bajo valor salvo interés específico en la geometría → RESEARCH.md § CEPAL

### Detalle retirado de filas que siguen vigentes

Texto completo de filas que siguen vigentes y ahora conservan solo lo que falta.

#### Operación 24/7

*Sección del roadmap: Pendiente › Producto: portable y usable desde móvil.*

**Estado:** Parcial — falta alertas de esquema

**Qué faltaba:** Smoke test diario (`scripts/smoke_e2e.py`) en GitHub Actions, separado de CI: desde 2026-11-04 llama a las 83 tools del perfil público (antes 59), las que necesitan un id mediante cadenas list → get con ids descubiertos en vivo. Falta alertar sobre cambios de esquema específicos → RESEARCH.md § Infraestructura operativa

#### Refresh idempotente y automatización diaria

*Sección del roadmap: Pendiente › Supercías — pipeline financiero.*

**Estado:** Parcial

**Qué faltaba:** Ya existe: reemplazo atómico tras validar, base vieja servida mientras refresca, backoff 1h/6h/24h tras fallos, lock entre procesos con PID (un lock cuyo proceso ya murió se libera al instante), build lanzado desacoplado del servidor para que cerrar una sesión stdio no lo mate, rechazo por filas malformadas (>0,1%) o caída de filas (>20%), estado en `/health`. Falta: construir por cron/Actions y publicar la base como asset versionado (Release) que el servidor solo descarga. El build ya vive en el paquete (`helpers/supercias_financials_build.py`) y escribe en `helpers/paths.data_dir()`

#### Consultas históricas sin respuestas gigantes

*Sección del roadmap: Pendiente › Supercías — pipeline financiero.*

**Estado:** Parcial

**Qué faltaba:** Ya existe: toda la historia 2008-presente en la base, `anio` validado en ambos tools, `desde`/`hasta` en `get_financials`, paginación de rankings. Falta: consultas resumidas por año/compañía/CIIU/métrica

#### Comparabilidad entre años

*Sección del roadmap: Pendiente › Supercías — pipeline financiero.*

**Estado:** Parcial

**Qué faltaba:** Ya existe: ratios que Supercías no pudo calcular guardados como `null` (no 0), cuartiles por sector y año calculados del propio ranking en vez de los promedios de `indicadores_sector.csv`, y `margen_operacional`/`per_med_cobranza`/`per_med_pago` documentados y marcados como sin escala coherente → RESEARCH.md § Supercías — promedios sectoriales, ratios en cero y escala. Falta: registrar cambios de esquema y documentar otras razones no comparables entre años

#### Archivo histórico de cortes de luz (crisis sep-dic 2024) — resto de distribuidoras

*Sección del roadmap: Pendiente › Otras fuentes por explorar.*

**Estado:** Parcial — Centrosur y EEQ ya construidos (ver Hecho); el snapshot de energia-ecuador.com vía Wayback Machine se retiró el 2026-11-04

**Qué faltaba:** EEQ: la lista semilla puede tener huecos (sep-oct 2024 y abril 2024 solo por buscador) — ampliar con más búsquedas dirigidas; los PDFs de EEQ y Centrosur ya se parsean a filas (ver Hecho); el de Centrosur de sep 2024 es un escaneo que requeriría OCR. Centrosur: carpeta `CortesEstiaje/` enumerada vía Wayback CDX (8 archivos vivos, lista semilla fija); su app de cortes tiene una API JSON (`nest.centrosur.gob.ec/cortes/api/v2/database/findOne`) con la última publicación estructurada (oct-2024), útil como feed en el próximo racionamiento. EEASA: dominio de vuelta, PDFs con texto pero sin enumeración (lista semilla por buscador). EEQ: además, polígonos de corte por alimentador en su ArcGIS público (oct-2024). CNEL: solo cronogramas de emergencia en PDF (2026); CNEL confirmado sin archivo recuperable por ninguna vía probada (ni su WordPress por tag/búsqueda, ni Wayback Machine — sus páginas en energia-ecuador.com nunca tuvieron una captura 200); EERSSA: el 403 parece límite de tasa (las primeras peticiones bajaron `cortes_eerssa_2024.pdf`), no un bloqueo fijo → RESEARCH.md § Vigésimo séptima, Vigésimo octava, Trigésimo primera y Trigésimo quinta pasada

#### Ministerio de Salud Pública — fuera de las gacetas

*Sección del roadmap: Pendiente › Otras fuentes por explorar.*

**Estado:** Parcial — precios techo y capas ArcGIS construidos 2026-11-07 (ver Hecho)

**Qué faltaba:** Quedan los recursos Nextcloud "Datos Abiertos" de `almacenamiento.msp.gob.ec` (casos COVID, consulta externa, vacunas, emergencias, laboratorio): el host no responde desde Canadá, probar con proxy. Los 7 Power BI de `salud.gob.ec/informacion-de-salud/` responden PowerBINotLicensedException (licencia vencida) → RESEARCH.md § Trigésimo novena pasada. Antes: Las 18 series de gacetas ya están construidas (ver Hecho). Sin explorar: plataforma de datos COVID-19, GeoSalud en Cifras; solo 8 paquetes en la organización CKAN del MSP → RESEARCH.md § Séptima pasada, § Vigésimo tercera pasada

#### Fuentes externas de sociedad civil (FCD, FARO)

*Sección del roadmap: Pendiente › Otras fuentes por explorar.*

**Estado:** Decisión de alcance pendiente

**Qué faltaba:** Datasets tabulares reales confirmados (votaciones de la Asamblea, declaraciones patrimoniales, ordenanzas municipales Quito/Guayaquil); FCD opera además `observatoriolegislativo.ec` (Asamblea) y `ojoalconcejo.org` (concejos municipales) como portales propios, no solo informes; `cuentasclaras.org` tiene spam inyectado — no tocar sin verificar que está limpio. Nuevo: el portal de declaraciones patrimoniales de Contraloría exige desde abril 2026 cédula/datos personales obligatorios para buscar — más restringido que antes → RESEARCH.md § Fuentes externas de sociedad civil, § Vigésimo cuarta pasada

#### Gremios privados (ASOBANCA)

*Sección del roadmap: Pendiente › Otras fuentes por explorar.*

**Estado:** Parcial — AEADE y FEDEXPOR construidos 2026-11-07 (ver Hecho)

**Qué faltaba:** AEADE (73 boletines mensuales de ventas por Simple Download Monitor, anuarios en PDF) y FEDEXPOR (16 informes mensuales Expordata en Google Drive) confirmados y descargables, construibles como listado de archivos + `read_pdf`; ASOBANCA Datalab ("Clicstat") confirmado como app **Qlik** embebida (`QlikTicket=` en la URL, no una SPA genérica) — extraerla exige la API del motor Qlik (WebSocket) o un endpoint de exportación, ninguno confirmado todavía → RESEARCH.md § Gremios/asociaciones privadas, § Vigésimo cuarta pasada

#### Datos legislativos/normativos

*Sección del roadmap: Pendiente › Otras fuentes por explorar.*

**Estado:** Investigado, alcance en duda

**Qué faltaba:** Jurisprudencia y proyectos de ley investigados a fondo; Daniel señaló que puede no ser relevante para el alcance del proyecto. FCD opera dos portales dedicados (`observatoriolegislativo.ec`, `ojoalconcejo.org`) que serían el punto de entrada si el alcance cambiara → RESEARCH.md § Datos legislativos, § Vigésimo cuarta pasada

#### Censo 2022 — contenido de los tabulados y visualizadores

*Sección del roadmap: Pendiente › Otros ítems parciales.*

**Estado:** Parcial

**Qué faltaba:** Hecho (2026-11-08): índice de 19 tabulados / 282 tablas (título, niveles, columnas, SHA-256) en `helpers/data/censo_tabulados_index.json`, usado por `search_archivos(fuente="censo")`, reconstruible con `scripts/build_censo_index.py` → RESEARCH.md § Cuadragésima segunda pasada. Faltan el Visualizador (`cubos.inec.gob.ec/AppCensoEcuador/`, sin respuesta desde Canadá), Redatam (`redatam.inec.gob.ec`, sin API documentada) y el tipo de acceso `solicitud` de ANDA (nunca visto en vivo, detectado solo por texto)

#### Resúmenes de compras por comprador

*Sección del roadmap: Pendiente › Calidad y arquitectura.*

**Estado:** Hecho 2026-11-07

**Qué faltaba:** `get_resumen_compras` totaliza procesos, monto, presupuesto, tipos de procedimiento, meses y proveedores de un comprador en un año, sobre la búsqueda OCDS (hasta 300 procesos, marcado `parcial` si hay más). Era la principal brecha frente a otros servidores MCP de compras ecuatorianas. Falta: cobertura completa sin tope de páginas, que pediría un volcado OCDS anual preconstruido como la base de Supercías

#### Capa HTTP compartida y caché persistente

*Sección del roadmap: Pendiente › Calidad y arquitectura.*

**Estado:** Parcial — base hecha 2026-11-04, falta migrar clientes

**Qué faltaba:** `helpers/http_client.py`: fábrica de clientes con timeout por perfil (15/30/120 s), User-Agent y proxy geográfico, y `get_with_retry` con reintento ante 429/5xx, `Retry-After` acotado y cooldown por host. SERCOP ya la usa. `TtlCache(persist=...)` guarda en `data/cache/` y sobrevive reinicios (desactivable con `ECUADOR_MCP_DISK_CACHE=0`); activo para índices del BCE, árbol BCEData, catálogo IEM, Biblioteca y SITREP de SGR, secciones de Superbancos, temas INEC y árbol CEPALSTAT. Falta migrar los otros ~31 clientes con `httpx` directo, fuente por fuente → MCP_ARCHITECTURE.md § Fase 7

#### BCEData — detección de cambios de revisión

*Sección del roadmap: Descartado.*

El endpoint no expone ningún marcador explícito de revisión/versión (`ETag`/`Last-Modified` confirmado ausente, ver Duodécima pasada); solo quedaría comparación por contenido bajo demanda, ya cubierta por `audit_bce_catalog`. Fuera de alcance por decisión explícita de Daniel (2026-09-09)

#### BCEData ↔ IEM — revisar manualmente los ~75 candidatos restantes

*Sección del roadmap: Descartado.*

De 77 candidatos que `compare_bce_sources` señala por similitud de etiqueta, solo 2 fueron confirmados con datos en vivo (Decimotercera pasada); los otros 75 exigirían comparar valores y metodología uno por uno, sin ninguna garantía de que la mayoría resulte en una equivalencia real (3 de los primeros 5 revisados ya resultaron falsos positivos). Daniel decidió no seguir revisando a mano (2026-09-09) — la cola de candidatos sin revisar queda expuesta tal cual en `compare_bce_sources`, sin tratarla como duplicado confirmado

#### IEM — hashing masivo del histórico completo

*Sección del roadmap: Descartado.*

La infraestructura existe y quedó corregida (`hash_catalog_tables` deduplicaba mal — re-descargaba el mismo ZIP legado una vez por tabla miembro en vez de una vez por boletín — corregido 2026-09-09) y es accionable hoy vía `search_bce_iem(hash_archivos=true)`/`scripts/audit_bce_iem.py --hash-xlsx`. Correrla sobre las ~17.000-18.000 URLs únicas de los 367 boletines tomaría varias horas de carga sostenida contra el servidor del BCE sin que nada del proyecto dependa hoy de tener ese manifiesto; Daniel decidió no ejecutarla (2026-09-09)

#### SRI Saiku (OLAP)

*Sección del roadmap: Descartado.*

Tools removidas 2026-09-05 (`srienlinea.sri.gob.ec` inalcanzable desde tres entornos: la conexión TLS se cerraba abruptamente) y re-verificadas en vivo el 2026-10-18: **el servicio volvió a responder, pero la decisión es no reconstruirlas** (2026-10-18). Lo que aportarían ya está cubierto por archivos oficiales que el catálogo alcanza, y con más historia: `Recaudación por impuesto provincia y cantón` (hoja `BDD`: año, provincia, cantón, mes, grupo de impuesto, impuesto, gran contribuyente), `Recaudación por actividad económica` y `Estadísticas de Recaudación` vía `search_archivos(fuente="sri_recaudacion")`, más los 127 datasets del SRI en CKAN (`Recaudación de Impuestos`, `Ventas_Compras`, `Contribuyentes Activos Catastro`, 2017-2026, con recurso CSV). Solo `D101` (balance y resultados de sociedades) y `D103` (retenciones) son exclusivos del cubo, y no compensan un Saiku 2.6 sin contrato ni documentación, detrás de un WAF, que ya se cayó entero una vez y que crea un objeto de consulta en su servidor por cada llamada. Revisar solo si ese hueco pesa → RESEARCH.md § SRI Saiku re-verificado

## Notas históricas

**Corrección de diagnóstico (2026-08-13):** el 403 de CKAN que se creía un
bloqueo geográfico/upstream era en realidad un bug de vhost — el apex
`datosabiertos.gob.ec` y el subdominio `presidencia` resuelven a la misma
IP pero devuelven 403; solo `www.datosabiertos.gob.ec` está conectado. Ya
corregido en el repo; los 38 tools funcionan.
