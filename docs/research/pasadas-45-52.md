# Research — Cuadragésima quinta a quincuagésima segunda pasada

Parte de [RESEARCH.md](../RESEARCH.md), el índice de las notas de investigación.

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
(`helpers/sources/maate_client.py`, con la misma lógica de catálogo en disco y copia
obsoleta que `helpers/sources/igm_client.py`). No suma tools: siguen siendo 86.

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
(`helpers/sources/sni_client.py`, con caché en disco de seis horas y copia obsoleta si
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
  aquí y en el comentario de `helpers/sources/nasa_power_client.py`.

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
| ArcGIS del Municipio de Guayaquil | Ver arriba | `helpers/sources/arcgis_client.py`, `search_capas_geo(fuente="guayaquil")` con catálogo curado | Incluir; el trabajo es curar |
| Banco Mundial: otras bases y PIP | `api.worldbank.org/v2/sources` lista gobernanza (3), deuda internacional (6), deuda pública trimestral (20), género (14), Findex (28); `pip/v1/pip?country=ECU&year=all` devolvió 29 años de encuesta (1987-2025) con pobreza y Gini | Parámetro `source` en `fuente="wdi"` y `fuente="pip"` | Incluir; esfuerzo bajo |
| UNICEF (SDMX) | `sdmx.data.unicef.org/ws/public/sdmxapi/rest/data/UNICEF,CME,1.0/ECU…` respondió 200 sin llave | `helpers/sdmx_json.py`, `fuente="unicef"` | Incluir; contenido inferido del catálogo |
| UNESCO UIS | `api.uis.unesco.org/api/public/data/indicators?indicator=CR.1&geoUnit=ECU` devolvió una serie anual desde 2000, sin llave | `fuente="uis"` | Incluir; términos sin leer |
| GBIF | `api.gbif.org/v1/occurrence/search?country=EC&limit=0`: 12.629.514 registros, sin llave | Tool nuevo; la licencia varía por dataset y hay que mostrarla | Incluir si se abre el dominio de biodiversidad |
| Observatorio de Turismo de Galápagos | `observatoriogalapagos.gob.ec/arribos-anuales` incrusta un informe público de Power BI | `helpers/sources/sut_powerbi_client.py` | Más adelante; falta leer el esquema |
| INOCAR, tabla de mareas | `inocar.mil.ec/mareas/form_mareas.php`: formulario con 25 puertos, datos desde 2003 | Cliente nuevo | Más adelante; falta la petición del formulario |
| API de ODS de la ONU | `unstats.un.org/sdgs/UNSDGAPIV5/v1/sdg/Series/Data?seriesCode=SI_POV_DAY1&areaCode=218`: 162 observaciones | — | Más adelante; se solapa con CEPALSTAT |
| HDX (CKAN) | `data.humdata.org/api/3/action/package_search?fq=groups:ecu`: 265 datasets | `ckan_client`, `source="hdx"` | Más adelante; mucho es republicación |
| Open-Meteo, calidad del aire | Respondió PM2.5 y PM10 por hora para Quito, sin llave | — | Más adelante; es modelo, no monitores, y faltan sus términos de uso |
| USGS, catálogo sísmico | 62 eventos en 2026 en el recuadro de Ecuador | Opción de `search_sismos` | Más adelante; aporta poco sobre el IG-EPN. Construido el 2026-12-24 como `search_sismos(fuente="usgs")`: el feed del IG-EPN solo cubre cerca de un mes |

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

### Instituto de Investigaciones de la Ciudad (Municipio de Quito)

- (2026-11-30) `investigaciones.quito.gob.ec` es WordPress con la API de medios abierta:
  380 archivos, 145 PDF (`mime_type=application/pdf`, 2 páginas de 100). No
  hay una página que liste todas las publicaciones. Cerca de dos tercios de
  los PDF son de rendición de cuentas (formularios CPCCS, actas, POA,
  presupuestos, oficios `IIC-AAAA-NNNN`): se filtran por nombre y quedan ~70
  estudios y boletines. Integrado como `search_archivos(fuente="iic_quito")`.
- Los archivos llegan a 10-23 KB/s desde fuera de Ecuador y desde la VM de Bogotá; el servidor
  ignora `Range` (responde 200 con el archivo entero) y un `HEAD` devuelve una
  página HTML de 2.446 bytes. `read_pdf` desde Render agotó los 300 s con el
  "Mercado Laboral Anual 2025"; desde la VM de Bogotá ese PDF pasó de 4,58 MB
  sin terminar en 280 s.
- El "Boletín Tendencias del Mercado Laboral" (13-03-2025, 15 páginas, 902 KB)
  se leyó completo desde la VM: cada gráfico cita la ENEMDU anual del INEC
  (2018-2024) y "Elaboración: Dirección de Estudios Socioeconómicos". La cifra
  de prensa de desempleo juvenil 17,1 % → 23,3 % (I trimestre 2025 → 2026) no
  está en ese boletín (allí 17,1 % es el subempleo de las mujeres en 2024).

