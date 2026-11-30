# Research — Trigésimo primera a trigésimo séptima pasada (hasta 2026-10-18)

Parte de [RESEARCH.md](../RESEARCH.md), el índice de las notas de investigación.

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
lista semilla fija en `helpers/sources/eeq_cortes_client.py`; probablemente hay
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

**Construido (mismo día):** `helpers/sources/arconel_reportes_client.py` +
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
estuvo sin luz tal barrio?". Construido `helpers/sources/eeq_cortes_pdf.py` +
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

Segundo paso de A6, tras EEQ. `helpers/sources/centrosur_cortes_pdf.py` +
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
- Secciones construidas (`helpers/sources/ministerio_energia_client.py`, expuestas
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
- Implementado en `helpers/sources/ant_client.py` + `tools/search_siniestros_ant.py`:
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
`helpers/sources/bvg_client.py`, `helpers/sources/bvq_client.py`, `helpers/sources/bolsas_common.py`;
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
(`helpers/sources/sut_powerbi_client.py`, Décima pasada).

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

