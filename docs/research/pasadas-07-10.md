# Research — Séptima a décima pasada

Parte de [RESEARCH.md](../RESEARCH.md), el índice de las notas de investigación.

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
`helpers/sources/sri_client.py`): reportes XLSX mensuales pre-agregados por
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
separado del backend ArcGIS que ya usa `helpers/sources/sgr_client.py`) tiene un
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
`helpers/sources/contraloria_client.py` (ahí con `tipo=pesdoc`) — IDs confirmados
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

El censo sí necesitó cliente nuevo (`helpers/sources/censo_client.py`) por dos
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

**Resultado:** `helpers/sources/sut_powerbi_client.py` +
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
  `_MANUAL_CAMPOS` (`helpers/sources/sut_powerbi_client.py`), fusionados con el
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
(`helpers/sources/bce_indicadores_diarios_client.py` o similar) que parsee estos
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
8 ya catalogados en `helpers/sources/sut_powerbi_client.py`.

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

Construido `helpers/sources/cenace_client.py` (`get_cenace_tablero`) igual: el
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

