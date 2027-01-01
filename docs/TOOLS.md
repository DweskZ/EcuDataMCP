# Herramientas disponibles

Referencia detallada de las 109 herramientas MCP del perfil público (por defecto)
de EcuDataMCP, más 2 herramientas de mantenimiento (`audit_bce_catalog` y
`compare_bce_sources`) que solo se registran con otro `MCP_PROFILE`. Casi todas
aceptan `format="json"` además de texto.

## Entrada unificada

| Tool | Descripción |
|------|-------------|
| `search_ecuador` | Busca a la vez en datasets, orgs, trámites, regulaciones, contratos y riesgos. |
| `lookup_ubicacion` | Provincias, cantones y parroquias (código INEC, región; población y viviendas del Censo 2022 por cantón). |
| `check_answer` | Verifica las cifras de una respuesta antes de enviarla: repite las consultas que las dieron y dice cuáles no coinciden (valor, período, serie, escala o unidad), con su corrección, y cuáles no pudo comprobar. |
| `get_ficha_canton` | Reúne en una consulta lo que publican seis fuentes sobre un cantón: población (Censo 2022), empleo formal (IESS), recaudación (SRI), homicidios por año (INEC) clima (NASA POWER) y luces nocturnas desde 2012 (Banco Mundial), con el período y el estado de cada una. Con `anio_mensual` agrega los meses de un año; con `parroquia`, las luces de una parroquia. Incluye robos denunciados ante la Fiscalía. Sin `canton`, ordena los cantones por luces nocturnas. |

## Datos Abiertos

| Tool | Descripción |
|------|-------------|
| `search_datasets` | Buscar datasets por palabras clave, o listar los más recientemente actualizados con `sort="recent"`. Soporta filtro por categoría. |
| `get_dataset_info` | Metadata detallada de un dataset: título, descripción, organización, tags, licencia, fechas. |
| `list_dataset_resources` | Listar todos los archivos (recursos) de un dataset con formato, tamaño, URL y fechas de creación/modificación. |
| `get_resource_info` | Información detallada de un archivo específico. |
| `preview_resource_data` | Preview de CSV/TSV, JSON/GeoJSON o Excel (XLS/XLSX) como tabla (máx. 5 MB). |
| `download_resource` | Baja el archivo crudo de un recurso en base64 (máx. 5 MB), para formatos que no se pueden previsualizar como tabla (.rar, .tar.gz, etc.). |
| `query_resource_data` | Consulta tabular vía CKAN DataStore (filtros, texto, paginación) sin descargar el archivo. |
| `detect_series_pattern` | Para datasets con un archivo por período: determina si cada archivo nuevo reemplaza a los anteriores (acumulado) o los complementa (incremental). |
| `search_archivos` (`fuente="sri_datasets"`) | Buscar entre ~130 archivos del SRI publicados fuera del portal CKAN: catastro RUC por provincia, recaudación, ventas/compras, vehículos, CEL, diccionarios de variables. Incluye `fuente="turismo"`: boletines mensuales de cifras de turismo (PDF, noviembre 2025 en adelante). `fuente="fedexpor"`: informes mensuales Expordata de comercio exterior (Google Drive, ~30 MB). `fuente="aeade"`: boletines mensuales de ventas de vehículos y anuarios. Más: `arcotel_series` (25 series XLSX de ARCOTEL, la más reciente por código, con historia completa), `msp_precios` (precios techo de medicamentos 2016+), `mit_vias` (informe diario de la Red Vial Estatal) y `minedec_bases` (registros AMIE por año lectivo 2009-2025 en XLSX/CSV y archivos temáticos). `fuente="sni_evaluaciones"`: el Banco de evaluaciones del SNI, 108 informes 2011-2026 de programas y proyectos públicos (PDF, con sector, entidad ejecutora y evaluadora, tipo, año y objetivo). `fuente="mef_deuda"`: el boletín mensual de deuda pública del MEF, que sigue publicándose aunque la copia en CKAN quedó en 2021 (por mes un libro XLSX con saldos y flujos de la deuda externa e interna en miles de USD, `tipo` base_datos, y una presentación PPTX; 2025 en adelante y 2019). |

Los tools CKAN genéricos aceptan `source="nacional"` (default), `source="cuenca"` o `source="latacunga"` (portales municipales), o `source="iadb"` (data.iadb.org, el portal de datos abiertos del BID — NO exclusivo de Ecuador, un catálogo regional/global: Latin Macro Watch e indicadores del Banco Mundial/BID).

## Trámites Gubernamentales

| Tool | Descripción |
|------|-------------|
| `search_tramites` | Buscar trámites del gobierno ecuatoriano (cédula, pasaporte, RUC, licencia, etc.). |
| `get_tramite_info` | Detalle completo: requisitos, procedimiento, costo, tiempo estimado. |
| `get_tramite_estadisticas` | Serie mensual de atenciones/quejas de transparencia de un trámite, desde 2021. |
| `list_instituciones` | Listar instituciones públicas del Ecuador. |
| `get_institucion_info` | Detalle de una institución (sector, web, descripción). |

## ANDA (INEC)

| Tool | Descripción |
|------|-------------|
| `search_anda` | Buscar encuestas y censos en el catálogo ANDA del INEC (NADA/IHSN). Indica si cada encuesta tiene microdatos descargables. `verificar_acceso="auto"` (default) comprueba la página de descarga real de los 10 primeros resultados; `true` de todos; `false` usa el flag del catálogo. |
| `get_anda_survey_info` | Metadata completa de una encuesta ANDA: resumen, variables, confidencialidad y contacto. |
| `get_anda_materiales` | Enlaces a los materiales relacionados de un estudio ANDA (series históricas de IPC y canasta, metodologías), con nombre, formato y tamaño. |
| `download_anda_microdata` | Enlaces a los microdatos de una encuesta ANDA con su `tipo_acceso` (directo, enlace externo, registro, solicitud, ninguno). |

## Macroeconomía (BCE)

| Tool | Descripción |
|------|-------------|
| `search_indicadores_bce` | Buscar en el catálogo estadístico del Banco Central del Ecuador (monetario/financiero, finanzas públicas, sector externo, sector real). |
| `get_indicador_bce` | Serie de tiempo de un indicador por id_grupo: período, frecuencia y unidad configurables (defaults según el grupo). |
| `get_salario_basico` | Salario básico unificado en USD por mes, por año desde 2005, con el mes en que empezó a regir y el enlace al BCE. |

## Compañías (Supercías)

| Tool | Descripción |
|------|-------------|
| `search_companias` | Buscar en el directorio de compañías de la Superintendencia de Compañías (226k+, por nombre/RUC, provincia, situación legal). |
| `get_compania_info` | Ficha completa de una compañía por RUC: representante legal, capital suscrito, CIIU, dirección. |
| `search_ranking` | Rankear/filtrar compañías por indicadores financieros (año, CIIU, provincia, tamaño, cualquier columna), o totales y medianas con `agrupar`; requiere el build local de la base financiera. |
| `get_financials` | Historial financiero de una compañía por expediente o RUC: ingresos, activos, patrimonio, ~38 ratios (liquidez, endeudamiento, rentabilidad). |
| `get_ficha_ruc` | Reúne en una consulta lo que publican el SRI y Supercías sobre un RUC: registro, compañía y últimos balances, con el estado de cada fuente. |
| `search_auditores` | Buscar en el registro de auditores externos autorizados (1,447 firmas/personas, por nombre o identificación, provincia). |
| `get_auditor_info` | Ficha completa de un auditor externo por identificación: resolución de autorización, nacionalidad, dirección, contacto. |

## Regulaciones y contratos

| Tool | Descripción |
|------|-------------|
| `search_regulaciones` | Buscar/listar regulaciones en gob.ec (con referencia al Registro Oficial). |
| `get_regulacion_info` | Detalle de una regulación + enlace al PDF. |
| `search_contratos` | Buscar procedimientos de contratación pública (SERCOP/OCDS). |
| `get_contrato_info` | Expediente OCDS: comprador, licitación, adjudicaciones, contratos. |
| `get_resumen_compras` | Resumen de las compras de un comprador en un año: procesos, monto total, por tipo de procedimiento, por mes, principales proveedores y procesos mayores, con fechas `desde`/`hasta` (hasta 300 procesos, o el año completo del archivo de Open Contracting si se armó con `scripts/build_sercop_db.py`; marca `parcial` lo que falte). |

## Riesgos y sismos

| Tool | Descripción |
|------|-------------|
| `search_eventos_riesgo` | Eventos de emergencia/riesgo del COE (deslizamientos, inundaciones, etc.). |
| `list_sat_tsunami` | Estaciones SAT de alerta temprana por tsunami. |
| `search_sismos` | Sismos del catálogo del Instituto Geofísico (IG-EPN, último mes) o, con `fuente="usgs"`, del USGS desde 1900: magnitud, profundidad, ubicación y estado de revisión. Filtra por fechas y ordena por magnitud. |
| `search_sgr_sitreps` | Archivo histórico de eventos adversos de la SGR (2016-2026). |
| `get_sgr_sitrep_archivos` | Reportes SITREP en PDF de un evento adverso de la SGR. |
| `list_archivo_secciones` (`fuente="sgr"`) | Categorías de la biblioteca documental de la SGR (~1660 documentos). |
| `get_archivo_seccion` (`fuente="sgr"`) | Documentos de una categoría de la biblioteca de la SGR. |
| `search_capas_geo` (`fuente="inamhi"`) | Catálogo de capas del geoportal de INAMHI (meteorología e hidrología). Incluye `fuente="igm"`: 737 capas WFS de cartografía oficial del IGM (1:1M, 1:50.000, 1:25.000; `categoria` elige la escala). `fuente="msp"`: 9 capas ArcGIS del MSP (establecimientos de la red pública, indicadores de salud sexual y reproductiva por cantón, atenciones y egresos por establecimiento). `fuente="guayaquil"`: 15 capas curadas del ArcGIS Online del Municipio de Guayaquil (límites de parroquias urbanas, uso de suelo urbano, rural y de cabeceras parroquiales, clasificación del suelo urbano, susceptibilidad a deslizamientos, eventos de inundación, puntos vulnerables a inundación por basura, amenaza de incendios forestales, aceleración máxima del suelo (PGA), equipamientos de salud y educativos, cuarteles de bomberos, mercados municipales y estructura vial urbana); las capas con datos personales no son accesibles. |
| `get_capa_geo_datos` (`fuente="inamhi"`) | Muestra de atributos reales de una capa del geoportal de INAMHI. |

## Exploración

| Tool | Descripción |
|------|-------------|
| `search_organizations` | Buscar entre 98+ instituciones que publican datos (INEC, SRI, BCE, MSP, etc.). |
| `get_organization_info` | Info de una organización, con datasets filtrables por texto. |
| `list_categories` | Categorías temáticas con conteo de datasets. |
| `get_category_info` | Detalle de una categoría y datasets de ejemplo. |

## BCE y series especializadas

| Tool | Descripción |
|------|-------------|
| `audit_bce_catalog` (mantenimiento) | Audita en vivo el catálogo BCEData y reporta su cobertura. |
| `compare_bce_sources` (mantenimiento) | Construye un mapa cauteloso de equivalencias candidatas entre BCEData e IEM. |
| `get_bce_iem_table` | Inspecciona una tabla XLSX oficial del boletín IEM más reciente del BCE. |
| `get_bce_indicador_diario` | Obtiene la serie temporal de un indicador diario/mensual del BCE (ej. Riesgo País). |
| `list_catalogo` (`fuente="bce_diarios"|"arconel"|"contraloria"|"iess"|"sut"|"judicatura"`) | Catálogo previo al `get_*` de cada fuente: widgets diarios/mensuales del BCE (Riesgo País desde 2004), reportes de ARCONEL, informes de Contraloría, colecciones del IESS, tableros del SUT y tableros del Consejo de la Judicatura. |
| `search_archivos` (`fuente="bce_remesas"|"bce_precios_comex"|"bce_publicaciones"`) | Enlaces a archivos de remesas, índices de precios de comercio exterior y las publicaciones recientes del BCE. |
| `get_aviso_aeronautico` (`tipo="metar"|"notam"|"sigmet"`) | METAR/SPECI y NOTAM de un aeródromo (código ICAO) y SIGMET activos del FIR ecuatoriano, desde DGAC/AIS. |
| `get_serie_internacional` (`fuente="wdi"|"pip"|"irena"|"xm"`) | Series con Ecuador del Banco Mundial (WDI; con `base` otra de sus bases, p. ej. gobernanza, y `base="lista"` las enumera), la Plataforma de Pobreza y Desigualdad del Banco Mundial (`fuente="pip"`: tasa de pobreza, brecha, Gini, media y mediana por año con encuesta, 1987-2025), IRENA (capacidad y generación) y XM Colombia (flujos horarios Colombia-Ecuador desde 2003). Incluye `fuente="ember"`: mix eléctrico de Ember vía Our World in Data, anual o mensual (2019+), por fuente, demanda, importaciones netas e intensidad de carbono. `fuente="unicef"`: el almacén de datos de UNICEF por SDMX (46 flujos: mortalidad infantil, nutrición, vacunación, agua y saneamiento, educación, protección infantil). `fuente="uis"`: el Instituto de Estadística de la UNESCO (unos 5.300 indicadores anuales de educación, ciencia, cultura y demografía). |
| `search_bce_iem` | Busca tablas individuales de Excel en el último boletín IEM del BCE. |
| `search_bce_paginas` (`catalogo="indices"`) | Catálogo de páginas "índice" del BCE con archivo histórico por serie. |
| `get_bce_pagina_archivos` (`catalogo="indices"`) | Archivo de archivos de una página "índice" del BCE. |
| `search_bce_calendario` | Calendario de publicaciones estadísticas programadas del BCE. |
| `search_bce_paginas` (`catalogo="cuentas_nacionales"`) | Páginas de publicación de Cuentas Nacionales del BCE. |
| `get_bce_pagina_archivos` (`catalogo="cuentas_nacionales"`) | Listado de archivos de una página de Cuentas Nacionales del BCE. |

## INEC: estadísticas, BIINEC y censo

| Tool | Descripción |
|------|-------------|
| `get_inec_estadistica_files` | Lista los enlaces directos a archivos publicados en una página de tema estadístico del INEC. |
| `get_inec_publicacion_archivos` | Lista los enlaces directos a archivos (PDF/XLSX/CSV/ZIP) incrustados en una publicación del INEC encontrada vía search_inec_publicaciones. |
| `ipc_indice_personal` | Calcula la inflación del gasto de una persona o un hogar por rubro del IPC, junto a la oficial, con el aporte de cada rubro. Es una estimación, no una estadística oficial; ver docs/IPC_PERSONAL.md. |
| `ipc_ponderaciones` | Muestra la canasta del IPC (13 divisiones o 43 grupos): ponderación, último índice y variación en 12 meses, nacional, por región o en 9 ciudades. |
| `ipc_valores_reales` | Convierte montos en dólares de varios años, trimestres o meses a dólares constantes de uno, con el IPC del INEC desde 2000, y separa el cambio real de la inflación; ver docs/VALORES_REALES.md. |
| `search_biinec_extras` | Revisa el BIINEC ("Banco de Datos Abiertos") del INEC en busca de datos que no aparecen en search_anda ni en search_inec_estadisticas. |
| `search_archivos` (`fuente="censo"`) | Busca en el micrositio dedicado del Censo 2022 del INEC (censoecuador.gob.ec) enlaces directos a los tabulados de resultados (XLSX/CSV, incl. TIC de hogares), microdatos (CSV/SPSS/REDATAM), diccionarios y metodología. Una consulta también busca dentro de los tabulados (títulos de tabla, niveles geográficos y columnas, de un índice incluido) y devuelve `tablas_coincidentes`. |
| `search_inec_estadisticas` | Busca en las páginas de temas estadísticos del INEC (ecuadorencifras.gob.ec). |
| `search_inec_publicaciones` | Busca en todas las publicaciones del INEC en Ecuador en Cifras, vía su API REST pública de WordPress -- siempre actualizada, más recientes primero. |

## SRI: RUC y recaudación

| Tool | Descripción |
|------|-------------|
| `get_sri_ruc_info` | Consultar la información pública de un contribuyente por RUC en el SRI. |
| `search_archivos` (`fuente="sri_recaudacion"`) | Busca en la página "Estadísticas de Recaudación" del SRI enlaces directos a archivos. |
| `search_sri_ruc` | Buscar contribuyentes en el RUC del SRI por razón social o nombre comercial (texto parcial), sin necesitar el RUC exacto de antemano. |

## SIPA, Contraloría y Superbancos

| Tool | Descripción |
|------|-------------|
| `get_contraloria_informe` | Descarga y previsualiza un documento de la Contraloría (Datos Abiertos o Plan Anual de Control). |
| `list_archivo_secciones` (`fuente="petroecuador"`) | Las 8 secciones de "Cifras Institucionales" de EP Petroecuador (informes estadísticos, producción, precios, refinación). |
| `get_archivo_seccion` (`fuente="petroecuador"`) | Enlaces PDF de una sección de EP Petroecuador; el contenido se lee con `read_pdf`. |
| `get_precios_combustibles` | Precios de combustibles en terminal de EP Petroecuador por producto y sector, vigentes o por `anio` y `mes` desde 2018. No es el precio al público de la gasolinera. |
| `search_siniestros_ant` | Siniestros de tránsito (registros de la ANT): publicaciones trimestrales del INEC con microdatos y datasets CKAN. |
| `get_archivo_seccion` (`fuente="energia"`) | Lista los PDF/XLSX de una sección del Ministerio de Ambiente y Energía: estadística de hidrocarburos, minería o Balance Energético Nacional. |
| `get_archivo_seccion` (`fuente="sipa"`) | Lista los enlaces de descarga directa publicados en un módulo de estadísticas de SIPA. |
| `get_archivo_seccion` (`fuente="superbancos"`) | Lista los enlaces de descarga directa publicados en una sección de estadísticas de Superbancos. |
| `list_archivo_secciones` (`fuente="energia"`) | Lista las 4 secciones estadísticas del Ministerio de Ambiente y Energía (ambienteyenergia.gob.ec). |
| `list_archivo_secciones` (`fuente="sipa"`) | Lista los módulos de descarga de estadísticas de SIPA (sipa.agricultura.gob.ec). |
| `list_archivo_secciones` (`fuente="superbancos"`) | Lista las secciones de estadísticas de la Superintendencia de Bancos (superbancos.gob.ec/estadisticas/portalestudios/). |
| `get_sipa_resumen_indicadores` | PDF mensuales del "Resumen de Indicadores" de SIPA (Ministerio de Agricultura), por año. |
| `search_capas_geo` (`fuente="mag"`) | Catálogo de capas del geoportal del Ministerio de Agricultura (SIPA). |
| `get_capa_geo_datos` (`fuente="mag"`) | Muestra de atributos reales de una capa del geoportal de SIPA. |

## CENACE, SUT e IG-EPN

| Tool | Descripción |
|------|-------------|
| `get_cenace_tablero` | Obtiene un tablero del snapshot en vivo de la operación de la red eléctrica de CENACE (el operador nacional de Ecuador) — mezcla de generación y demanda, siempre al instante. |
| `get_cenace_boletin` | Boletín y Estadística Mensual de Transacciones Comerciales de CENACE (2019 en adelante): producción por recurso, demanda por distribuidora, precios medios e intercambios con Colombia y Perú. Sin `mes` lista los números; con `mes=YYYY-MM` devuelve el texto de cada página. |
| `list_archivo_secciones` (`fuente="cenace"`) | Las 11 categorías de la Biblioteca de CENACE (~2.480 PDF): informes ejecutivos mensuales, informes anuales y operativos, factores de emisión de CO₂, indisponibilidad del SNT. |
| `search_capas_geo` / `get_capa_geo_datos` (`fuente="arconel"`\|`"celec"`) | Capas ArcGIS del sector eléctrico: balance de energía y pérdidas por distribuidora y mes (1999-abr 2024), facturación, recaudación, subsidios y clientes (1999-2025), centrales, líneas, subestaciones y áreas de servicio (ARCONEL); centrales y red de transmisión de CELEC. `get_capa_geo_datos` acepta un `filtro` SQL y `offset`, hasta 500 filas. |
| `search_capas_geo` / `get_capa_geo_datos` (`fuente="quito"`\|`"ambato"`\|`"riobamba"`) | Capas ArcGIS municipales, sin catastro ni datos personales. En todas las fuentes, `zona` filtra por caja (`lon_min,lat_min,lon_max,lat_max`); en ArcGIS también por radio (`lon,lat,radio_km`). |
| `list_archivo_secciones` (`fuente="arconel"`) | Archivos publicados por ARCONEL: estadística anual y multianual 1990-2025 y Atlas, mapas, balance nacional vigente y multianual, cobertura, tarifas 2023-2026 y las 51 regulaciones vigentes por tema. |
| `get_arconel_reporte` | Ejecuta un reporte de ARCONEL (p. ej. "Balance Energía" de un año) y devuelve sus filas. |
| `search_cortes` (`distribuidora="eeq"`\|`"centrosur"`) | Archivo de PDFs de cortes de luz programados de EEQ (Quito, crisis 2023-2024) o Centrosur (Azuay, Cañar, Morona Santiago, 2023 en adelante). |
| `search_cortes` (`distribuidora="emelnorte"`\|`"elecgalapagos"`\|`"eeasa"`) | Avisos vigentes de cortes por mantenimiento: los 100 más recientes de Emelnorte (Imbabura, Carchi, norte de Pichincha) y ElecGalápagos (por isla), y los trabajos programados de los próximos días de EEASA (Tungurahua, Pastaza), más sus 21 PDFs de cortes de abril y sep-nov 2024. |
| `get_cortes_horarios` | Convierte un PDF o aviso de cortes en filas: fecha, bloques horarios sin luz, ubicación (subestación, provincia/cantón/zona o isla), sectores y, en los avisos de mantenimiento, el motivo. |
| `get_informe_igepn` | Descarga y extrae el texto de un informe del IG-EPN encontrado vía search_informes_igepn. |
| `get_sut_indicador_schema` | Lista las columnas/medidas/niveles de fecha consultables de un tablero Power BI del SUT, la Judicatura, la CFN, el IESS o el visor del PND (`fuente`), descubiertos desde la definición propia del reporte (la consulta subyacente de cada visual), no por adivinanza. |
| `query_sut_indicador` | Ejecuta una consulta en vivo contra el modelo de datos subyacente de un tablero Power BI del SUT, la Judicatura, la CFN, el IESS o el visor del PND (`fuente`) — cualquier combinación de sus campos, ej. mes y provincia juntos. `fuente="cfn"`: tablero de estadísticas de la Corporación Financiera Nacional (crédito por provincia, estados financieros mensuales, garantías del FNG). `fuente="iess"`: afiliados activos por mes, hasta el mes anterior (`afiliados_activos`, y `afiliados_activos_cantonal` desde 2018); incluye siempre el mes en `campos`. |
| `search_informes_igepn` | Busca en el archivo de informes PDF del IG-EPN (Instituto Geofísico): boletines sísmicos diarios/semanales/mensuales/especiales, alertas volcánicas "IG Al Instante", informes de campo/anuales, etc. |
| `get_estadistica_electrica` | Estadística del Sector Eléctrico Ecuatoriano de ARCONEL en el ANDA del INEC, 2012-2024 (2024 por defecto), tal como se publica, con advertencias y los totales aparte. |

## Utilidades de investigación

| Tool | Descripción |
|------|-------------|
| `investigate_dataset` | Atajo de investigación en un solo paso: busca un dataset, lista sus recursos, y previsualiza los datos reales del más prometedor -- el flujo search_datasets -> list_dataset_resources -> preview_resource_data en una sola llamada, para el caso común de "encuéntrame datos sobre X y muéstrame qué hay dentro" |
| `list_zip_contents` | Lista los archivos miembro (nombre, tamaño) de un .zip desde una URL directa, sin descargar el archivo completo. |
| `read_zip_member` | Lee como tabla un archivo (CSV/TSV/TXT, XLSX/XLS/XLSB/ODS) dentro de un .zip remoto, bajando solo los bytes de ese miembro vía HTTP Range. Un CSV/TSV/TXT de cualquier tamaño se lee desde su inicio (baja a lo más 5 MB y marca `truncated`; para totales sobre un CSV entero, `aggregate_csv`); las hojas de cálculo y los .zip internos se abren completos y pueden pesar hasta 20 MB. Detecta el encabezado bajo el bloque de título de los tabulados y omite columnas vacías. `sheet` elige la hoja por nombre o número y la respuesta lista todas; `inner_member` lee un archivo dentro de un .zip que está dentro del .zip; con `member=''` lee una hoja de cálculo publicada directamente en la URL (hasta 20 MB). |
| `aggregate_csv` | Agrupa y suma un CSV/TSV/TXT completo desde una URL (hasta 40 MB, no solo su inicio; o un CSV dentro de un .zip con `member`, hasta 2 GB descomprimido): `group_by`, `sum_columns`, filtros exactos (`filters_json`), orden y `limit`. Lee coma decimal, delimitador `\|`, `;`, coma o tabulador y BOM, y ajusta la codificación (UTF-8 o Windows 1252); las columnas se nombran sin importar mayúsculas ni tildes. Suma con precisión decimal exacta y cuenta aparte las celdas vacías y no numéricas. Pensado para los CSV de ventas del SRI (`sri_ventas_AAAA.csv`, ~5,5 MB cada uno): ventas y compras por provincia, cantón y sector. Con `member` lee un CSV dentro de un .zip mientras lo descomprime, sin guardar sus filas: sirve el RUC de Pichincha del SRI (156 MB comprimido, 740 MB de texto). Las hojas de cálculo van por `read_zip_member`. |
| `get_download_script` | Para un archivo demasiado grande para el MCP (más de 5 MB, o un CSV completo dentro de un .zip): lee solo metadatos (tamaño en las cabeceras y, para un .zip, la lista de archivos vía HTTP Range) y devuelve un script listo en R o Python (`language`) que lo baja a `data/raw/`, extrae el archivo de datos (`member`, o el CSV elegido como en `preview_resource_data`), borra el .zip y lo lee: R con readr (adivina separador y codificación) o readxl, Python con polars (UTF-8 o Windows-1252, separador detectado). Acepta `url` o `resource_id` de CKAN. Pensado para los `balances_*` de Supercías y los microdatos del INEC. |
| `read_pdf` | Extrae texto de un PDF en una URL directa (hasta 50 MB); con `query` devuelve las páginas donde aparece un texto, con `member` lee un PDF dentro de un ZIP y con `layout=true` conserva las columnas de las tablas con celdas vacías. |

## SEPS y economía popular

| Tool | Descripción |
|------|-------------|
| `list_archivo_secciones` (`fuente="seps"`) | Secciones de estadísticas de la SEPS (sector financiero popular y solidario). |
| `get_archivo_seccion` (`fuente="seps"`) | Documentos de una sección de estadísticas de la SEPS. |

## IESS: documentos institucionales

| Tool | Descripción |
|------|-------------|
| `get_iess_archivos` | Documentos de una colección del IESS. Los boletines y estudios actuariales llegan a 2024: para afiliados recientes, `query_sut_indicador(fuente="iess")`. |
| `get_proforma_pge` | Documentos de la proforma del Presupuesto General del Estado, 2012 en adelante, por sección y con enlace directo. Es la propuesta enviada a la Asamblea, no el presupuesto aprobado. |
| `get_certificado_cumplimiento_patronal` | Verifica si un empleador (RUC) o una persona (cédula) está al día en sus aportes al IESS (certificado de cumplimiento de obligaciones patronales). No es un conteo de empleados. |

## INEVAL: evaluación educativa

| Tool | Descripción |
|------|-------------|
| `list_archivo_secciones` (`fuente="ineval"`) | Familias de evaluación del INEVAL con página de bases de datos. |
| `get_archivo_seccion` (`fuente="ineval"`) | Enlaces de descarga de una familia de evaluación del INEVAL. |

## CNE: datos electorales

| Tool | Descripción |
|------|-------------|
| `list_archivo_secciones` (`fuente="cne"`) | Procesos electorales 2002-2025 con base de datos del CNE. |
| `get_archivo_seccion` (`fuente="cne"`) | Enlaces de un proceso: diccionarios, organizaciones, candidatos, registro electoral y resultados por parroquia (SPSS `.sav`). |

## Asamblea y concejos municipales (observatorios de FCD)

Datos de sociedad civil: los mantiene la Fundación Ciudadanía y Desarrollo, no la Asamblea.

| Tool | Descripción |
|------|-------------|
| `search_votaciones_asamblea` | Votaciones del Pleno desde mayo de 2025 (405 al 2026-12-15): busca por texto, `anio`, `tema` (tipo, tema, subtema o categoría) y `estado` (Aprobado/Rechazado, cargado en menos de la mitad). Con `votacion_id`, el voto de cada uno de los 151 asambleístas (SI, NO, AB, BL, AU, y si votó el suplente) y los totales por partido. |
| `search_proyectos_ley` | Proyectos de ley presentados en la Asamblea Nacional desde 2009, por texto, fechas, fase o número de trámite. |
| `get_proyecto_ley_documentos` | Documentos de un proyecto de ley (texto presentado, informes de debate, votaciones, texto aprobado) con enlace directo. |
| `list_asambleistas` | Los 151 asambleístas en funciones: partido, bancada, género, tipo de circunscripción y provincia o distrito del exterior, comisiones y suplente; filtra por nombre, `organizacion`, `circunscripcion` y `comision`. A cerca de un tercio le falta la provincia o la comisión en los datos de FCD. |
| `search_proyectos_concejo` | Proyectos de ordenanza y de resolución de los concejos de Quito, Guayaquil y Cuenca según Ojo al Concejo (FCD): nombre, proponente, fecha de presentación y etapa, con conteo por etapa; filtra por `query`, `estado`, `proponente` y `anio`. Quito es el más completo (199 ordenanzas de 2023-05 a 2025-04 y 97 resoluciones); Guayaquil y Cuenca solo ordenanzas, casi sin fecha. El sitio no se actualiza desde mayo de 2025. |
| `get_banderas_rojas` | Banderas rojas de contratostransparentes.ec (FCD) sobre el OCDS de SERCOP: puntajes de 0 a 1 (1 es mejor) en competitividad, trazabilidad, transparencia y temporalidad, más unos 20 indicadores por procedimiento. Sin `anio`, los CSV anuales 2015-2024 con URL y tamaño, las categorías y el diccionario. Con `anio=2024` (solo 2024-01-02 a 2024-03-06) filtra por `entidad`, `proveedor`, `ocid`, `bandera` y `puntaje_max`, con el peor puntaje primero. Los años 2015-2023 pesan 104-232 MB: devuelve una muestra y remite a `get_download_script`. |
| `search_funcionarios_patrimonio` | Radiografía Política (FCD, CC-BY-SA): declaraciones juramentadas de bienes (patrimonio, activos, pasivos, casas, carros, compañías y fecha), impuesto a la renta e ISD pagados por año y estudios de 850 funcionarios actuales y pasados y candidatos (259 con declaración); `alcance="judicial"`: 912 jueces y fiscales (870 con declaración). Filtra por nombre, `cargo`, `funcion` y `con_patrimonio`; `orden="patrimonio"` ordena por el último patrimonio declarado. |
| `get_observatorio_judicial` | Observatorio Judicial (FCD, CC0), foto histórica congelada en octubre de 2019: `movimiento_causas` (causas recibidas, resueltas y pendientes por sala de la Corte Nacional, 2012-2019), `destituciones` (1.625 destituciones de jueces y servidores por provincia, año y causal, 2009-2019, con total), `consultorios` (71 consultorios jurídicos gratuitos y sus patrocinios de 2019), `accesibilidad` (12 parámetros en 569 edificios judiciales, 2015) y `servidores` (Consejo de la Judicatura, 2019). Filtra por `provincia` y `anio`; sin `dataset` lista los cinco. |

## Aviación civil (DGAC)

| Tool | Descripción |
|------|-------------|
| `list_aip_aerodromos` | Lista de aeródromos/helipuertos con ficha AIP publicada. |
| `get_aip_aerodromo` | Ficha AIP AD 2.x completa de un aeródromo ecuatoriano. |

## ARCOTEL: telecomunicaciones

| Tool | Descripción |
|------|-------------|
| `search_archivos` (`fuente="arcotel_boletines"|"arcotel_mensuales"`) | Reportes estadísticos mensuales (`tipo="reportes_mensuales"`) o boletines anuales/temáticos (`tipo="boletines"`) de ARCOTEL sobre telecomunicaciones. |

## ARCSA: registro sanitario

| Tool | Descripción |
|------|-------------|
| `list_archivo_secciones` (`fuente="arcsa"`) | Categorías del registro sanitario de ARCSA (Base de Registros Emitidos). |
| `get_archivo_seccion` (`fuente="arcsa"`) | Documentos de una categoría del registro sanitario de ARCSA. |

## Bolsas de valores: Guayaquil y Quito

| Tool | Descripción |
|------|-------------|
| `list_archivo_secciones` (`fuente="bvg"|"bvq"`) | Secciones de archivos públicos de la Bolsa de Valores de Guayaquil (histórico de negociaciones, dividendos, valores permitidos, ofertas públicas) o de Quito (cotizaciones, emisiones, boletines, valoración, emisores). |
| `get_archivo_seccion` (`fuente="bvg"|"bvq"`) | Enlaces XLSX/XLS de una sección, con fecha de última modificación y tamaño de cada archivo. |

## Fuentes sectoriales adicionales

| Tool | Descripción |
|------|-------------|
| `search_archivos` (`fuente="cnig"`) | Estadísticas de violencia de género del CNIG, incluyendo femicidios. |
| `search_archivos` (`fuente="minedec"`) | Registro histórico de matrícula de educación básica y bachillerato. |
| `search_archivos` (`fuente="mef"|"senae"`) | Cifras fiscales de Ecuador (MEF/MDEP o SENAE), incluyendo ingresos arancelarios. |
| `search_infomies_bases_mensuales` | Bases de datos mensuales de infoMIES (inclusión económica y social). |
| `search_infomies_boletines_zonales` | Boletines zonales de infoMIES, por zona o consolidados por año. |
| `search_archivos` (`fuente="trabajo_boletin"`) | Boletín estadístico anual del mercado laboral ecuatoriano. |
| `search_archivos` (`fuente="iic_quito"`) | Estudios y boletines del Instituto de Investigaciones de la Ciudad (Municipio de Quito) sobre el DMQ: mercado laboral, pobreza, vivienda, ENIGHUR, censo. |
| `search_archivos` (`fuente="quito_como_vamos"`) | Bases por persona de la encuesta de percepción de Quito Cómo Vamos (2020-2024), sus informes, los informes de calidad de vida y las fichas por tema. |
| `search_archivos` (`fuente="epmmop"`) | Archivos mensuales de transparencia de la EPMMOP desde 2011 (presupuesto, contratación, metas, planes, convenios, auditorías, crédito). El tema y el año van en `query`; el sitio no responde desde algunas redes fuera de Ecuador. |
| `search_archivos` (`fuente="eeq"`) | Empresa Eléctrica Quito: rendición de cuentas 2013-2025 y transparencia mensual 2015-2023. |
| `search_archivos` (`fuente="msp_datos"`) | Tablas anuales de conteos del Ministerio de Salud, 2020-2024: vacunas, laboratorio e imagen, cirugías, nutrición y emergencias. Se leen con `read_zip_member` (`member=""`). |
| `search_archivos` (`fuente="salarios"`) | Tablas de salarios mínimos sectoriales de Ecuador. |
| `search_archivos` (`fuente="senescyt"`) | Reportes del SIAU de SENESCYT: estadísticas de educación superior y CTI. |
| `list_archivo_secciones` (`fuente="senescyt"`) | Categorías de la Biblioteca de Educación Superior (MINEDEC/SENESCYT). |
| `get_archivo_seccion` (`fuente="senescyt"`) | Documentos de una categoría de la Biblioteca de Educación Superior. |
| `search_archivos` (`fuente="msp"`) | Gacetas epidemiológicas semanales de enfermedades prevenibles por vacunación (MSP). |
| `search_archivos` (`fuente="ods"`) | Informes de ODS Ecuador, revisiones locales y la alineación PND-ODS. |
| `search_archivos` (`fuente="arca"`) | Boletines estadísticos de agua y saneamiento de ARCA. |
| `search_archivos` (`fuente="snai"`) | SNAI: libros XLSX de población penitenciaria (mensuales del año en curso, anuales desde 2017) e indicadores PND y ODS 16.3.2. |
| `get_observatorio_habitat` | 15 indicadores del Observatorio del Hábitat de Quito (vivienda, servicios básicos, ingreso, expansión urbana, parques) del DMQ frente a Ecuador, 2019-2025: la mayoría de la ENEMDU, con error estándar (`se_*`) y coeficiente de variación (`cv_*`); urbano y rural, sin parroquias. Sin `indicador` los lista con su ficha PDF; filtra por `anio_desde`, `anio_hasta` y `categoria`. |

## Fuentes internacionales

| Tool | Descripción |
|------|-------------|
| `search_cepalstat_indicadores` | Busca un indicador en el catálogo regional de CEPALSTAT (CEPAL). |
| `get_cepalstat_indicador` | Observaciones de un indicador de CEPALSTAT, filtradas a un país (Ecuador por defecto) o comparando con América Latina (`pais="LATAM"`), con historia usando `desde`/`hasta` y páginas con `offset`/`limit`. |
| `get_clima_nasa_power` | Clima diario o mensual desde 1981 de un cantón (en el centroide de su polígono) o de unas coordenadas: lluvia, temperatura, humedad, viento y radiación solar de NASA POWER. Es una rejilla de satélite y modelo, no una estación. En la serie diaria, los días de lluvia que NASA aún no cierra salen marcados como provisionales y sumados aparte. |
| `get_tiempo_inamhi` | Tiempo actual en un cantón (su centroide) o unas coordenadas, de la API del sitio del INAMHI: lluvia en las estaciones automáticas a menos de 15 km (últimos 15 minutos, intensidad, hora de la lectura; las estaciones sin dato reciente aparte), el pronóstico oficial del día para la localidad más cercana de las 30 que publica y las advertencias activas. Solo el momento actual, sin historia. |

## Flujo de trabajo típico

```text
1. search_ecuador("recaudación tributaria")  → Orientación rápida
2. list_dataset_resources("dataset-id")       → Ve los archivos disponibles
3. query_resource_data("resource-id", ...)     → Consulta tabular (DataStore)
   o preview_resource_data("resource-id")      → Preview del archivo
```

## Prompts MCP

Plantillas listas para el cliente: `explorar_datos`, `explorar_tema`,
`consultar_tramite`, `investigar_contrato`, `buscar_regulacion`, `buscar_inec`
y `monitorear_riesgos`.

## Resources MCP

| URI | Contenido |
|-----|-----------|
| `ecuador://fuentes` | Fuentes integradas y tools asociadas. |
| `ecuador://provincias` | 24 provincias. |
| `ecuador://cantones` | 224 cantones. |
| `ecuador://parroquias` | Parroquias con referencia geográfica. |
| `ecuador://instituciones-clave` | IDs frecuentes de gob.ec. |

## Auditorías BCEData e IEM

- `audit_bce_catalog` comprueba el catálogo BCEData, puede persistir snapshots
  y comparar el actual con el último completo.
- `search_bce_iem` descubre tablas del boletín mensual o archivo histórico;
  puede guardar el catálogo y calcular hashes XLSX de forma acotada.
- `compare_bce_sources` genera candidatos BCEData ↔ IEM. Con
  `guardar_revision=true` guarda una cola revisable bajo
  `BCE_EQUIVALENCE_REVIEW_DIR`; nunca declara equivalencia metodológica solo
  por el título.
