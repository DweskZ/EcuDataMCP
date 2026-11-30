# Research — Decimoquinta a vigésimo segunda pasada

Parte de [RESEARCH.md](../RESEARCH.md), el índice de las notas de investigación.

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
construirlos, siguiendo el mismo patrón que `helpers/sources/inamhi_client.py`/
`helpers/sources/sipa_geoportal_client.py`.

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
  `_EXTRA_TOPICS` en `helpers/sources/inec_client.py`, mismo patrón que el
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
  **Construido el mismo día:** `helpers/sources/arcsa_client.py` +
  `list_arcsa_categorias`/`get_arcsa_categoria_archivos`, reutilizando
  literalmente la misma lógica de parsing que
  `helpers/sources/sgr_publicaciones_client.py`'s Biblioteca (`ul-downloads`/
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
construir `helpers/sources/cne_client.py`. Si se decide seguir, la estructura de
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
natural para `helpers/sources/arconel_reportes_client.py`: toda la mecánica de
sesión/postback/delta/anidamiento de tabla ya está resuelta y verificada
en vivo arriba; lo único pendiente de verificar antes de escribir código
es el criterio de fin de paginación.

---

## Vigésimo primera pasada — AIP Ecuador (eAIP público en IFIS3), y "movimientos por aeropuerto" descartado (2026-09-06)

Pedido de Daniel: seguir buscando fuentes más allá de la integración CKAN
del sector eléctrico recién cerrada. Se exploró el dominio ya integrado
`ais.aviacioncivil.gob.ec` (base de `helpers/sources/aviacion_client.py`,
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
`helpers/sources/bce_cuentas_nacionales_client.py` parsea sobre ese hecho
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
  1996-2026) que `helpers/sources/bce_iem_client.py` ya usa como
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
funcionario del BCE asignado a cada publicación. `helpers/sources/bce_calendario_client.py`
las descarta explícitamente al parsear: son identificadores directos de
una persona real, sin ninguna relación con la pregunta que este tool
responde ("¿cuándo se publica X?"). El resto de columnas (fechas, nombre,
tipo, periodicidad, categoría, período de referencia, enlace,
observaciones) se exponen tal cual.

Construido `helpers/sources/bce_calendario_client.py` + `search_bce_calendario`
(`query`, `categoria`, `periodicidad`, `desde`/`hasta`, `solo_proximas`).
5 tests nuevos. Tool count: 108 → 109.

