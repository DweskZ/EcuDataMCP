# Research — Undécima a decimocuarta pasada

Parte de [RESEARCH.md](../RESEARCH.md), el índice de las notas de investigación.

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
(`helpers/sources/bce_indices_client.py`). El catálogo se construye descubriendo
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

`search_bce_publicaciones` (`helpers/sources/bce_publicaciones_client.py`).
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
`helpers/sources/bce_iem_client.py`. Tras la corrección, cero errores en los 4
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
`search_bce_precios_comex` (`helpers/sources/bce_precios_comex_client.py`), con las
dos páginas útiles hardcodeadas (mismo patrón que `_EXTRA_TOPICS` en
`helpers/sources/inec_client.py`) y cada archivo real scrapeado en vivo.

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
`get_inamhi_capa_datos` (`helpers/sources/inamhi_client.py`).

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
`get_metar`/`get_notam`/`get_sigmet` (`helpers/sources/aviacion_client.py`).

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
(`helpers/sources/seps_client.py`), mismo patrón que Superbancos. Al menos una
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
(`helpers/sources/cnig_client.py`).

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
`search_arcotel_boletines` (`helpers/sources/arcotel_client.py`).

### SGR — Informes de Situación (SITREP) y Biblioteca resueltos

`gestionderiesgos.gob.ec` (sitio WordPress, distinto del backend ArcGIS de
`helpers/sources/sgr_client.py`) tiene un índice plano de 54 eventos adversos
2016-2026 con estado (EN CURSO/CERRADO/EN OBSERVACIÓN) — cada evento
enlaza a su propia página con los PDFs SITREP reales, organizados por
encabezados Nacional/Provincial/Cantonal (el evento "Época Lluviosa 2026",
aún abierto, tiene 700+ PDFs). Biblioteca (`/biblioteca/`) es un acordeón
`download-monitor` (mismo patrón de `helpers/sources/cnig_client.py`) con
anidamiento real: 19 categorías de primer nivel, varias con subcategorías
por provincia, ~1660 documentos — resoluciones, planes de contingencia,
mapas de amenaza y rutas de evacuación por tsunami. Hallazgo real: una
parte de los enlaces de Biblioteca da 404 en vivo, sin patrón claro por
rango de id ni categoría — se expone como catálogo candidato, no garantía
de descarga; el formato se reporta desconocido porque `download.php` no
lleva extensión. Construido como `search_sgr_sitreps`/
`get_sgr_sitrep_archivos`/`list_sgr_biblioteca_categorias`/
`get_sgr_biblioteca_categoria_archivos` (`helpers/sources/sgr_publicaciones_client.py`).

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
(`helpers/sources/sipa_geoportal_client.py`), mismo patrón que
`helpers/sources/inamhi_client.py`.

### SIPA — Resumen de Indicadores Sectoriales resuelto, los otros 6 ítems del tablero son callejones sin salida

De los siete ítems nombrados bajo "tablero-dinámico/indicadores-sectoriales"
(hallazgo de 2026-08-31), seis resultaron callejones sin salida:
"Indicador Agroeconómico", "Indicador Agrosocial" y el tablero de
"Rendimientos Objetivos" son embeds genuinos de **Tableau Server**
(`bi.mag.gob.ec`, vía `servicios.mag.gob.ec/tableros/...` con JWT firmado)
— reproducirlo exige decodificar el protocolo de Tableau, esfuerzo
comparable al de `helpers/sources/sut_powerbi_client.py`, fuera de alcance.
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
(`helpers/sources/sipa_resumen_indicadores_client.py`).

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
(`helpers/sources/mef_fiscal_client.py`). Ojo con el alcance:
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
`search_minedec_matricula` (`helpers/sources/minedec_client.py`).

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
(`helpers/sources/trabajo_boletin_anual_client.py`, lista fija sin scraping en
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
`search_infomies_boletines_zonales` (`helpers/sources/infomies_client.py`).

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
(`helpers/sources/salarios_sectoriales_client.py`).

