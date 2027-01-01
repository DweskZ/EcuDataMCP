# Roadmap

Roadmap público de EcuDataMCP — servidor MCP de datos abiertos del gobierno
ecuatoriano (CKAN, BCE, SRI, INEC, Supercías, IESS/SENESCYT, SIPA, sector
eléctrico, y más). Para el porqué de cada fila — hallazgos, cifras
verificadas, dominios investigados, dead ends confirmados — ver
[RESEARCH.md](RESEARCH.md), el índice de `research/`; las referencias "RESEARCH.md §
Título" nombran un encabezado que ese índice ubica en su archivo.

Leyenda de Estado (tablas de Pendiente): **No iniciado** · **Parcial — ...**

Este archivo guarda solo lo vigente: lo hecho, lo que falta y lo descartado,
cada uno en una línea. El texto completo de las filas que se retiraron el
2026-11-24 (ya resueltas, decididas en contra o con historia larga) está en
[research/archivo-roadmap.md § Archivo del roadmap (2026-11-24)](research/archivo-roadmap.md#archivo-del-roadmap-2026-11-24).

---

## Hecho

Fuentes de datos ya integradas (herramienta MCP construida y verificada en
vivo). Varias siguen ampliándose — ver la tabla de Pendiente para el detalle
de cobertura que falta en cada una.

### Banco Central del Ecuador (BCE)

| Fuente | Herramientas | Qué cubre |
|---|---|---|
| BCEData (catálogo) | `search_indicadores_bce`, `get_indicador_bce`, `audit_bce_catalog` | 78 grupos / 2.360 series de la API pública sin auth; auditoría de cobertura en vivo (`guardar_snapshot`/`comparar_anterior`) → RESEARCH.md § Banco Central del Ecuador (BCE), § Duodécima pasada |
| Salario básico unificado | `get_salario_basico` | Por año desde 2005, del grupo 64 de BCEData; el valor decretado para 2027 va aparte hasta que el BCE lo publique → RESEARCH.md § Quincuagésima séptima pasada |
| Información Estadística Mensual (IEM/IEEM) | `search_bce_iem`, `get_bce_iem_table` | Archivo completo 1996-2026 (367 boletines, 3 eras de formato: XLSX individual, ZIP `.xls` legado, HTML de frameset), lectura semántica de tablas; los 127 boletines de la era frameset verificados en vivo (122/127 con la misma forma) → RESEARCH.md § Decimotercera pasada, § Vigésimo segunda pasada |
| BCEData ↔ IEM | `compare_bce_sources` | Mapa de coincidencias candidatas por etiqueta/confianza; 2 de 77 confirmadas manualmente, el resto queda como candidato sin revisar (ver Descartado) → RESEARCH.md § Decimotercera pasada |
| Indicadores diarios/mensuales | `list_catalogo(fuente="bce_diarios")`, `get_bce_indicador_diario` | 49 series en 13 archivos JSON: Riesgo País (D), Producción Petrolera (D), oro/WTI/Dow Jones/SOFR, bonos soberanos, reservas, deuda pública, balanza comercial... → RESEARCH.md § Décima pasada, § Decimotercera pasada |
| Sistema de páginas índice editoriales | `search_bce_paginas(catalogo="indices")`, `get_bce_pagina_archivos(catalogo="indices")` | 43 páginas con archivo histórico completo por publicación con nombre propio (boletines sectoriales, precios/confianza, divisas, balanza de pagos, mercado interbancario, entorno macroeconómico, Cifras Económicas del Ecuador, tasas máximas y referenciales) → RESEARCH.md § Duodécima pasada, § Vigésimo segunda pasada |
| Series largas en archivos | `search_bce_paginas(catalogo="series")`, `get_bce_pagina_archivos(catalogo="series")` | 11 páginas que BCEData no trae: deuda externa desde 1938, reservas desde 1927, inversión directa, montos y tasas por entidad, finanzas públicas 1983-2011, petróleo y las tablas de los 90 años → RESEARCH.md § Quincuagésima séptima pasada |
| Cuentas Nacionales completas | `search_bce_paginas(catalogo="cuentas_nacionales")`, `get_bce_pagina_archivos(catalogo="cuentas_nacionales")` | 18 páginas / 244 archivos: anuales, trimestrales, regionales, retropolación desde 1965, TOU, CEI, MEI, matrices insumo-producto y de contabilidad social (base fija y móvil), cuenta temática de bioeconomía, IMAEC (solo mes vigente) → RESEARCH.md § Vigésimo segunda pasada |
| Remesas de trabajadores | `search_archivos(fuente="bce_remesas")` | Agregados, serie histórica y bases mensuales, desagregación por entidad desde jul-2025 → RESEARCH.md § Banco Central del Ecuador (BCE) |
| Precios de comercio exterior | `search_archivos(fuente="bce_precios_comex")` | IPX/IPM/ITI desagregados por categoría de uso económico y producto individual → RESEARCH.md § Decimotercera pasada |
| Últimas publicaciones | `search_archivos(fuente="bce_publicaciones")` | Ventana rodante (~30 más recientes) → RESEARCH.md § Duodécima pasada |
| Calendario de publicaciones | `search_bce_calendario` | Calendario anual completo (523 entradas, 2026-01-05 a 2026-12-31, 162 fechas futuras al momento de construirlo): fecha, tipo, nombre, periodicidad, categoría, período de referencia y enlace por cada publicación programada del año → RESEARCH.md § Vigésimo segunda pasada |

### SRI

| Fuente | Herramientas | Qué cubre |
|---|---|---|
| Página de datasets | `search_archivos(fuente="sri_datasets")` | 130 enlaces directos (CSV/ZIP/XLSX) de un CMS Liferay sin API → RESEARCH.md § SRI — página de datasets |
| Estadísticas de recaudación | `search_archivos(fuente="sri_recaudacion")` | Reportes XLSX mensuales por provincia/cantón/sector, complementario a `/datasets` → RESEARCH.md § Séptima pasada |

### ARCSA

| Fuente | Herramientas | Qué cubre |
|---|---|---|
| Base de Registros Emitidos | `list_archivo_secciones(fuente="arcsa")`, `get_archivo_seccion(fuente="arcsa", …)` | Registro sanitario vigente por categoría (alimentos, medicamentos, cosméticos, dispositivos médicos, plaguicidas, etc.), 27 categorías / 77 archivos; reutiliza el mismo parser de la Biblioteca de SGR (mismo plugin WordPress download-monitor) → RESEARCH.md § Decimoctava pasada |
| Datasets CKAN (registros suspendidos/cancelados) | tools CKAN genéricos | 4 datasets ya alcanzables sin código nuevo, complementarios al registro vigente de arriba → RESEARCH.md § Décima pasada |

### Superintendencia de Compañías (Supercías)

| Fuente | Herramientas | Qué cubre |
|---|---|---|
| Directorio de compañías | `search_companias`, `get_compania_info` | 226k+ compañías, actualizado a diario desde el export Excel estático del portal → RESEARCH.md § Superintendencia de Compañías (Supercías) |
| Ranking financiero | `search_ranking`, `get_financials` | ~38 ratios financieros por compañía/año fiscal, incluido `n_empleados` (número de empleados — el único campo de plantilla laboral por empresa en todo el proyecto, corregido 2026-09-21: estaba en `NULL` para el 100% de las filas por un bug de conversión, no por falta de dato en la fuente), años fiscales 2008-2025 (ratios desde 2018, CIIU desde 2009), `search_ranking(agrupar=...)` da suma, mediana y número de compañías por año, CIIU, provincia o tamaño; los montos que la fuente trae en 0 en 2010, 2011 y 2014 salen como desconocidos. Sobre SQLite local (`helpers/sources/supercias_financials_build.py`) — ver Pendiente para portabilidad/actualización → RESEARCH.md § Trigésima pasada y § Supercías — cobertura por año del Ranking de Compañías y § Quincuagésima quinta pasada |
| Ficha por RUC | `get_ficha_ruc` | Une `get_sri_ruc_info`, `get_compania_info` y `get_financials` para un RUC, con el estado de cada fuente. Sin contratos: SERCOP busca por nombre, no por RUC |
| Auditores externos | `search_auditores`, `get_auditor_info` | Registro de auditores externos |

### SIPA (Ministerio de Agricultura)

| Fuente | Herramientas | Qué cubre |
|---|---|---|
| Módulos económico/productivo/social/censos | `list_archivo_secciones(fuente="sipa")`, `get_archivo_seccion(fuente="sipa", …)` | 30 archivos Excel reales en 4 módulos → RESEARCH.md § Quinta pasada |
| Geoportal (GeoServer) | `search_capas_geo(fuente="mag")`, `get_capa_geo_datos(fuente="mag")` | 277 capas WMS, 257 con WFS real, en 24 endpoints por workspace → RESEARCH.md § Decimocuarta pasada |
| Resumen de Indicadores Sectoriales | `get_sipa_resumen_indicadores` | PDFs mensuales 2018-2026 (el único de 7 ítems del tablero que no es Tableau/flipbook) → RESEARCH.md § Decimocuarta pasada |

### Contraloría General del Estado

| Fuente | Herramientas | Qué cubre |
|---|---|---|
| Informes aprobados + Plan anual de control | `list_catalogo(fuente="contraloria")`, `get_contraloria_informe` | CSV trimestrales de informes de auditoría a cualquier institución pública; mismo patrón `WFDescarga.aspx` para el plan anual → RESEARCH.md § Quinta y sexta pasada, § Séptima pasada |

### gob.ec

| Fuente | Herramientas | Qué cubre |
|---|---|---|
| Estadísticas de trámites | `get_tramite_estadisticas` | Serie mensual de atenciones/quejas por trámite desde 2021, sin auth, trámite por trámite (sin endpoint masivo) → RESEARCH.md § Séptima pasada |

### Sector eléctrico

| Fuente | Herramientas | Qué cubre |
|---|---|---|
| CENACE — Boletín y Estadística Mensual de Transacciones Comerciales | `get_cenace_boletin` | 91+ números ene-2019 en adelante, indexados en `boletines.xlsx`; el texto de cada página sale del índice de búsqueda del flipbook FlipHTML5 (`files/search/search_config.js`), sin navegador. Producción por recurso, demanda por distribuidora, precios medios, transacciones con Colombia y Perú; nada de eso en CKAN. Tablas como filas de texto, no columnas → RESEARCH.md § Trigésimo quinta pasada |
| CENACE — Biblioteca | `list_archivo_secciones(fuente="cenace")`, `get_archivo_seccion` | ~2.480 PDF en 11 categorías (mismo plugin download-monitor que SGR/ARCSA/SENESCYT): Informe Ejecutivo de Gestión Mensual 2016 en adelante, informes anuales y operativos, factores de emisión de CO₂, indisponibilidad del SNT, POA/PEI, convenios de interconexión → RESEARCH.md § Trigésimo quinta pasada |
| CENACE — Información Operativa | `get_cenace_tablero` | 5 tableros server-rendered, snapshot "a este instante" (no serie histórica), TTL de caché 180s. El desglose Plotly por central y la curva semihoraria no se agregan: decisión de Daniel (2026-10-26), el tablero basta → RESEARCH.md § Décima y Trigésimo quinta pasada |
| ARCONEL — reportes estadísticos (`reportes.arconel.gob.ec`) | `list_catalogo(fuente="arconel")`, `get_arconel_reporte` | 28 tipos de reporte (balance de energía, energía comprada/vendida/producida, pérdidas, facturación, infraestructura, indicadores de calidad, datos por parroquia), 1998-presente, sin login. ASP.NET ReportViewer/SSRS paginado: el cliente sigue las páginas hasta que `ToolBarUpdate` deja de ser estimado, con tope `max_paginas` y `completo` en la respuesta; lento por naturaleza (~50 filas y varios segundos por página), caché 24h. Requiere User-Agent tipo navegador y el intermedio GoGetSSL empaquetado → RESEARCH.md § Vigésima y Trigésimo segunda pasada |
| ARCONEL y CELEC — capas ArcGIS | `search_capas_geo`/`get_capa_geo_datos` (`fuente="arconel"`, `"celec"`) | Cliente ArcGIS REST genérico (`helpers/sources/arcgis_client.py`) con catálogo curado. ARCONEL (copias en `services3.arcgis.com`): balance y pérdidas por distribuidora y mes (ene 1999-abr 2024), facturación, recaudación, subsidios y clientes (1999-2025), 355 centrales, líneas, subestaciones, áreas de servicio. CELEC: 40 centrales y la red SNT de marzo 2025; las capas Survey123, encuestas y predios se excluyen a propósito. `filtro` SQL + `offset`, hasta 500 filas → RESEARCH.md § Trigésimo quinta pasada |
| ARCONEL — publicaciones (`arconel.gob.ec`) | `list_archivo_secciones(fuente="arconel")`, `get_archivo_seccion` | Estadística anual y multianual 1990-2025 y Atlas (49 PDF), mapas (38 PDF), BNEE vigente (más nuevo que CKAN), balance multianual, cobertura y consumo per cápita (XLS/XLSX), tarifas 2023-2026 (~41 PDF), 51 regulaciones y resoluciones vigentes por tema (arreglo `TEMAS` del post 3765) → RESEARCH.md § Trigésimo quinta pasada |
| Emelnorte, ElecGalápagos, EEASA — cortes por mantenimiento | `search_cortes`/`get_cortes_horarios` (`distribuidora="emelnorte"`, `"elecgalapagos"`, `"eeasa"`) | Avisos vigentes, uno por `archivo`, con motivo: los 100 posts más recientes de Emelnorte (los de mantenimientos grandes solo como imagen) y ElecGalápagos (por isla, tres formatos de aviso), y la página `/trabajos-programados/` de EEASA (más 21 PDFs de la crisis de 2024, lista fija; su estadística anual 2008-2024 está en `get_archivo_seccion(fuente="eeasa")`). EEQ, CNEL, Centrosur y ELEPCO no publican mantenimiento rutinario → RESEARCH.md § Trigésimo quinta pasada |
| CENACE, CNEL EP, ARCONEL/ARCERNNR, IIGE (datasets CKAN) | Tools CKAN genéricos (`source="nacional"`, orgs `cenace`, `cnel-ep`, `agencia-de-regulacion-y-control-de-energia-y-recursos-naturales-no-renovables`, `instituto-de-investigacion-geologico-y-energetico-iige`) | 45 + 40 + 54 recursos (BNEE) + 19 datasets ya alcanzables sin código nuevo — producción del parque generador, potencia efectiva, facturación/venta de energía, Balance Nacional de Energía Eléctrica, investigación geológica/energética → RESEARCH.md § Sector eléctrico (segunda pasada) |
| Ministerio de Ambiente y Energía (ex Energía y Minas) — estadística de hidrocarburos, minería y Balance Energético Nacional | `list_archivo_secciones(fuente="energia")`, `get_archivo_seccion` | 4 secciones leídas de la biblioteca de medios de `ambienteyenergia.gob.ec`: estadística hidrocarburífera crudo/derivados 2002-2024 (con huecos) y matriz de producción por campo 2024, exportaciones y recaudación mineras, reportes semanales de minería 2020-21 y BEN 2018-2025 por capítulos. Solo enlaces PDF/XLS(X); los hosts de ARCERNNR y `recursosyenergia.gob.ec` no sirven contenido → RESEARCH.md § Trigésimo sexta pasada |
| Centrosur — cortes de luz programados (incluida la crisis 2024) | `search_cortes(distribuidora="centrosur")`, `get_cortes_horarios(distribuidora="centrosur")` | Archivo de PDFs de "Programación de cortes del servicio de energía eléctrica" para Azuay/Cañar/Morona Santiago, 2023-presente, incluida la crisis por estiaje sep-dic 2024; enumerado vía la API REST de Media Library de WordPress (`wp-json/wp/v2/media?search=...`), sin login — el único distribuidor del proyecto con un mecanismo de enumeración programática real para este tipo de documento. Incluye 18 PDFs de la carpeta `CortesEstiaje/`, que no está en la media library (lista fija). `get_cortes_horarios(distribuidora="centrosur")` convierte cada PDF en filas horario × provincia × cantón × zona × sectores: las tablas de oct 2023 y el horario de abril 2024 (4 PDFs distintos, 207 filas); el de sep 2024 es un escaneo sin texto (necesitaría OCR, se informa sin filas) y uno es en realidad un PDF de EEQ subido por error (se procesa con el parser de EEQ). Las tablas se leen por los bordes de las celdas; un archivo poco fiable lleva `aviso`, y dos del 27 de octubre de 2023 devuelven solo el enlace → RESEARCH.md § Vigésimo séptima y Trigésimo cuarta pasada |
| EEQ (Quito) — cortes de luz programados (crisis 2023 y 2024) | `search_cortes(distribuidora="eeq")`, `get_cortes_horarios(distribuidora="eeq")` | 26 PDFs en vivo en `eeq.com.ec/documents/d/empresa-electrica-quito/{slug}`: mediados de oct-dic 2024 enumerado en vivo desde la búsqueda del propio sitio (`/search?q=horarios`, artículos de contenido web "Horarios" con el slug del PDF en la tarjeta); oct-nov 2023, abril/junio 2024 y sep-inicios de oct 2024 como lista semilla fija recuperada por buscador (no indexados por el sitio). APIs de Liferay cerradas a invitados (headless 403, JSONWS `{}`) `get_cortes_horarios(distribuidora="eeq")` convierte cada PDF en filas fecha × bloque horario × subestación × sectores, leyendo la posición del texto en la lámina (ambos diseños, 2023 y 2024): 2.150 filas en los 26 PDFs, ninguna sin subestación ni horario → RESEARCH.md § Trigésimo primera y Trigésimo tercera pasada |

### EP Petroecuador

| Fuente | Herramientas | Qué cubre |
|---|---|---|
| Cifras Institucionales (`eppetroecuador.ec/?p=3721`) | `list_archivo_secciones(fuente="petroecuador")`, `get_archivo_seccion(fuente="petroecuador", …)` | 8 secciones (estados financieros 2015-2025, informes estadísticos mensuales y anuales 2006-presente, exploración y producción con la producción diaria de campo, comercialización, refinación, WTI, gestión de riesgos), enlaces a PDF; solo enlaces, el contenido se lee con `read_pdf` → RESEARCH.md § EP Petroecuador — Cifras Institucionales |
| Precios de combustibles (`?p=8062` y `?p=20421`) | `get_precios_combustibles` | Precios en terminal por producto y sector, vigentes y por mes desde enero de 2018, leídos de los PDF; jet fuel sale de los documentos mensuales en 2025 → RESEARCH.md § Quincuagésima séptima pasada |

### CNT/ARCOTEL (telecomunicaciones)

| Fuente | Herramientas | Qué cubre |
|---|---|---|
| Reportes mensuales + Boletín Estadístico | `search_archivos(fuente="arcotel_mensuales")`, `search_archivos(fuente="arcotel_boletines")` | Serie mensual ene-2017→jun-2026 (~2 meses de rezago) y boletín anual/temático 2015-2024, solo PDF → RESEARCH.md § Octava pasada, § Decimocuarta pasada |

### IG-EPN (Instituto Geofísico)

| Fuente | Herramientas | Qué cubre |
|---|---|---|
| Catálogo sísmico | `search_sismos` | Feed CSV de sismos en casi tiempo real (cerca de un mes) |
| Catálogo sísmico histórico (USGS) | `search_sismos(fuente="usgs")` | Sismos desde 1900 en un rectángulo sobre Ecuador, con fechas y orden por magnitud. Es el catálogo de otra agencia: sus magnitudes pueden diferir de las del IG-EPN |
| Archivo de informes | `search_informes_igepn`, `get_informe_igepn` | App JSF/PrimeFaces separada, sesión+ViewState+POST; solo Tipo/Año filtran de verdad en servidor → RESEARCH.md § Undécima pasada |

### SGR (Secretaría de Gestión de Riesgos)

| Fuente | Herramientas | Qué cubre |
|---|---|---|
| SITREP + Biblioteca | `search_sgr_sitreps`, `get_sgr_sitrep_archivos`, `list_archivo_secciones(fuente="sgr")`, `get_archivo_seccion(fuente="sgr", …)` | ~57 eventos adversos 2016-2026 con PDFs; Biblioteca con 19 categorías, ~1660 documentos (mapas de amenaza, rutas de evacuación) → RESEARCH.md § Decimocuarta pasada |

### INEVAL

| Fuente | Herramientas | Qué cubre |
|---|---|---|
| Familias de exámenes nacionales | `list_archivo_secciones(fuente="ineval")`, `get_archivo_seccion(fuente="ineval", …)` | 9 familias (Ser Bachiller, Ser Estudiante, Ser Maestro, Ser Profesional, Llece), 557 enlaces, sin login/CAPTCHA → RESEARCH.md § INEVAL |

### CNE (Consejo Nacional Electoral)

| Fuente | Herramientas | Qué cubre |
|---|---|---|
| Bases de datos por proceso electoral | `list_archivo_secciones(fuente="cne")`, `get_archivo_seccion(fuente="cne", …)` | 19 procesos 2002-2025 (Generales, Seccionales, Referéndum/Consultas, elecciones parroquiales/cantonales especiales); cada uno con diccionarios, organizaciones políticas, candidatos, registro electoral por parroquia y resultados por parroquia, en SPSS `.sav` (hasta 77 MB), sin login/CAPTCHA. El bloqueo Incapsula de la Decimonovena pasada ya no aplica → RESEARCH.md § Trigésimo sexta pasada |

### Superbancos

| Fuente | Herramientas | Qué cubre |
|---|---|---|
| Secciones estadísticas + widgets OneDrive | `list_archivo_secciones(fuente="superbancos")`, `get_archivo_seccion(fuente="superbancos", …)` | 12 secciones: Boletines Financieros Mensuales (bancos, ~214 archivos 1997-2026) y de otras entidades (~830), Boletines de Series (~380), Indicadores de Solidez Financiera (CAMEL, morosidad, liquidez, solvencia, tablas FSI del FMI; mensual desde 2003), Volumen de Crédito, Cartera y Depósitos (CAPCOL), Servicios Financieros (~660), Seguridad Social (IESS/ISSFA/ISSPOL/SCPN, fondos complementarios, BIESS; ~670), Finanzas Verdes, Estudios (~580 PDF), Información Histórica, Calendario Estadístico. Widgets OneDrive recorridos a toda profundidad; desde 2026-11-04 el plugin exige `Origin`/`Referer`. Quedan fuera los visualizadores Power BI y los formularios JSF de balances y patrimonio técnico → RESEARCH.md § Séptima, Décima, Duodécima y Trigésimo sexta pasada |

### Bolsas de valores (BVG, BVQ)

| Fuente | Herramientas | Qué cubre |
|---|---|---|
| Bolsa de Valores de Guayaquil | `list_archivo_secciones(fuente="bvg")`, `get_archivo_seccion(fuente="bvg", …)` | 11 archivos en 4 secciones: negociaciones históricas desde 2019 (acciones, obligaciones, papel comercial, titularizaciones, bonos del Estado, notas de crédito, cetes), dividendos desde 2002, valores permitidos, ofertas públicas (en circulación y saldos). Con fecha de modificación por archivo → RESEARCH.md § Bolsas de valores |
| Bolsa de Valores de Quito | `list_archivo_secciones(fuente="bvq")`, `get_archivo_seccion(fuente="bvq", …)` | ~45 archivos públicos en 10 secciones (cotizaciones históricas por instrumento, emisiones, renta variable, sector público, boletines, vectores de precios, curva spot, registro de emisores); sin login. El Infolab BVQ sí lo exige y queda fuera → RESEARCH.md § Bolsas de valores |

### MEF/SENAE

| Fuente | Herramientas | Qué cubre |
|---|---|---|
| Fiscal (MEF) + recaudación aduanera (SENAE) | `search_archivos` (`fuente="mef"\|"senae"`) | 76 XLSX del MEF (metodología GFSM, 2025-01→2026-09) y 60 archivos de SENAE (recaudación aduanera por tipo de gravamen, 2012-2021) → RESEARCH.md § Recaudación arancelaria, § Decimocuarta pasada |
| Boletín mensual de deuda pública (MEF) | `search_archivos` (`fuente="mef_deuda"`) | Por mes un libro XLSX (`tipo` base_datos: saldos, desembolsos, amortizaciones, intereses y atrasos de la deuda externa e interna, en miles de USD) y una presentación PPTX; 2025 en adelante y 2019, con `periodo` y fecha de publicación. Sigue publicándose en el sitio del ministerio aunque la copia en CKAN quedó en 2021. Los libros de ene, feb y abr 2026 no llevan "deuda" en el nombre: se listan con una segunda búsqueda. Se abrió el de abril 2026 (21 hojas, saldo al 30-04-2026) → RESEARCH.md § Quincuagésima primera pasada, § Quincuagésima segunda pasada |
| Proforma del Presupuesto General del Estado | `get_proforma_pge` | Documentos por año (2012-2027) y sección, desde el índice oficial; los presupuestos prorrogados van aparte → RESEARCH.md § Quincuagésima séptima pasada |
| Instituto de Investigaciones de la Ciudad (Municipio de Quito) | `search_archivos` (`fuente="iic_quito"`) | ~70 estudios y boletines sobre el DMQ desde 2023 (`tipo` boletin, estudio o anexo): mercado laboral, pobreza NBI, vivienda, ENIGHUR del DMQ, censo, expansión urbana, "Quiteñas en cifras". Listados desde la API de medios de WordPress, sin la documentación de rendición de cuentas. Son análisis del IIC: el boletín laboral de marzo de 2025 cita la ENEMDU anual del INEC en cada cifra. El servidor entrega los PDF a 10-23 KB/s sin Range, así que `read_pdf` puede agotar el tiempo. |
| Quito Cómo Vamos (sociedad civil) | `search_archivos` (`fuente="quito_como_vamos"`) | Bases por persona de la Encuesta de Percepción Ciudadana 2020-2024 (un ZIP por año, unas 1.000 entrevistas por ronda, XLSX y casi siempre SPSS), sus informes, los informes de calidad de vida desde 2020 y las fichas "Datos al Paso". Las bases están en una carpeta pública de Google Drive enlazada desde el visor de la encuesta. Mide percepción; los informes recopilan cifras de otras instituciones. |
| EPMMOP (movilidad y obras públicas de Quito) | `search_archivos` (`fuente="epmmop"`) | Archivos mensuales de transparencia desde 2011 en siete temas (`categoria`): presupuesto, contratación, metas, planes, convenios, auditorías y crédito. PDF hasta agosto de 2023, CSV con diccionario después. El tema y el año van en `query`. Fuera a propósito: personal, viáticos, audiencias y solicitudes ciudadanas. El sitio no responde desde algunas redes fuera de Ecuador (`ECUADOR_MCP_GEO_PROXY` desde otro lugar). |
| Empresa Eléctrica Quito | `search_archivos` (`fuente="eeq"`) | Rendición de cuentas 2013-2025 y transparencia mensual 2015-2023 → RESEARCH.md § Quincuagésima séptima pasada |
| Observatorio del Hábitat de Quito | `get_observatorio_habitat` | 15 indicadores del DMQ (cantón 1701) frente a Ecuador, 2019-2025, en un zip de 12 KB con un CSV por indicador: déficit habitacional, hacinamiento, tenencia, servicios básicos, saneamiento, basura, hogares, población, ingreso, viviendas a construir, mancha urbana y cobertura verde en parques. La mayoría de la ENEMDU, con error estándar y cv; urbano y rural son áreas de la encuesta, no parroquias. La edición (Anual 2025) es una constante: la página que enlaza el zip es una tabla en JavaScript. Fichas PDF en `fichas/<código>.pdf` → issue 192 |
| ARCONEL — Estadística del Sector Eléctrico (ANDA 2012-2024) | `get_estadistica_electrica` | Tal como se publican, con advertencias y totales aparte. Los catálogos 2013 y 2014 repiten 2012; las cifras reales de esos años salen por `get_arconel_reporte`. Los libros anuales en PDF se enlazan, no se tabulan (#192). |

### MINEDEC

| Fuente | Herramientas | Qué cubre |
|---|---|---|
| Matrícula histórica | `search_archivos(fuente="minedec")` | Registro 2009-2025, 5 archivos reales (WordPress, no CKAN) → RESEARCH.md § Decimocuarta pasada |

### SENESCYT / Educación Superior

| Fuente | Herramientas | Qué cubre |
|---|---|---|
| SIAU — Estadísticas de Educación Superior, CTI | `search_archivos(fuente="senescyt")` | 12 archivos reales (fichas metodológicas, reportes de indicadores 2021/2022/2024, índice de competitividad, inventario CTI/saberes ancestrales, demanda laboral, impacto COVID-19), acordeón WPBakery mezclando paquetes WordPress Download Manager y links directos/Nextcloud → RESEARCH.md § SENESCYT / Educación Superior / MINEDEC |
| Biblioteca de Educación Superior | `list_archivo_secciones(fuente="senescyt")`, `get_archivo_seccion(fuente="senescyt", …)` | 1.259 documentos reales en 17 categorías de primer nivel (PAC por año, Normativa, LOES, SNNA, Acuerdos —694 por sí sola—, Indicadores ACTI, exámenes especiales), mismo patrón download-monitor que SGR/ARCSA; nesting hasta 3 niveles de profundidad (más que SGR/ARCSA) → RESEARCH.md § SENESCYT / Educación Superior / MINEDEC |

### SEPS (Economía Popular y Solidaria)

| Fuente | Herramientas | Qué cubre |
|---|---|---|
| Secciones SFPS/EPS | `list_archivo_secciones(fuente="seps")`, `get_archivo_seccion(fuente="seps", …)` | 26 secciones reales, incluida calificación de riesgo (112 entidades, 2020-2025) → RESEARCH.md § Decimotercera pasada |

### CNIG (Igualdad de Género)

| Fuente | Herramientas | Qué cubre |
|---|---|---|
| Violencia — femicidios | `search_archivos(fuente="cnig")` | 20 tablas PDF, incluida la matriz de femicidios/homicidios de mujeres → RESEARCH.md § Decimotercera pasada |

### INAMHI

| Fuente | Herramientas | Qué cubre |
|---|---|---|
| Geoservicios (WMS/WFS) | `search_capas_geo(fuente="inamhi")`, `get_capa_geo_datos(fuente="inamhi")` | 222 capas WMS, 199 con WFS real (precipitación, WRF, límites administrativos); sin capa de estaciones puntuales → RESEARCH.md § Decimotercera pasada |

### Aviación civil

| Fuente | Herramientas | Qué cubre |
|---|---|---|
| IFIS — METAR/NOTAM/SIGMET | `get_aviso_aeronautico(tipo="metar")`, `get_aviso_aeronautico(tipo="notam")`, `get_aviso_aeronautico(tipo="sigmet")` | Públicos sin sesión (solo `/fpl/*` exige login); SIGMET a nivel de FIR completo (SEFG) → RESEARCH.md § Decimotercera pasada |
| IFIS3 — AIP Ecuador (eAIP) | `list_aip_aerodromos`, `get_aip_aerodromo` | Ficha AD 2.x completa por aeródromo (~22 aeródromos/helipuertos): coordenadas ARP, elevación, variación magnética, horas de operación, contactos, tipos de tránsito, y el resto de subsecciones OACI Anexo 15; sin login/JS/WAF → RESEARCH.md § Vigésimo primera pasada |

### INEC / Ecuador en Cifras

| Fuente | Herramientas | Qué cubre |
|---|---|---|
| Páginas de tema + BIINEC exclusivos | `search_inec_estadisticas`, `get_inec_estadistica_files`, `search_biinec_extras` | ~91 temas (boletines + series históricas), incluyendo el Laboratorio de Dinámica Laboral y Empresarial (LDLE, añadido a `_EXTRA_TOPICS` por no estar linkeado en ningún menú); 3 registros BIINEC confirmados exclusivos (desechos peligrosos en salud, módulos ambientales ENEMDU/ECV) → RESEARCH.md § Ecuador en Cifras / portal BI del INEC |
| Siniestros de tránsito (ANT) | `search_siniestros_ant` | Combina las publicaciones trimestrales/anuales "Siniestros de Tránsito" del INEC (registros administrativos de la ANT; tabulados, microdatos abiertos, diccionario, nota técnica) con datasets CKAN (ANET 2019, SPPAT fallecidos 2016-2021, org `antec`). `ant.gob.ec` y `ecu911.gob.ec` siguen inalcanzables (TLS cortado) → RESEARCH.md § ANT / siniestros de tránsito |
| API REST de publicaciones (WordPress) | `search_inec_publicaciones`, `get_inec_publicacion_archivos` | Búsqueda de texto completo sobre 1.707 posts — cubre páginas que el menú mega-menu de una sola semilla no alcanza (ENEMDU anual, etc.) → RESEARCH.md § Novena pasada |
| IPC por rubro | `ipc_ponderaciones`, `ipc_indice_personal` | Ponderaciones e índices de la base julio 2025 - junio 2026 = 100 (13 divisiones, 43 grupos; nacional, 2 regiones y 9 ciudades) e inflación del gasto propio. Lee los tabulados en Excel del mes y las series empalmadas → docs/IPC_PERSONAL.md |
| Valores reales | `ipc_valores_reales` | Montos en dólares constantes con el IPC general: serie empalmada del INEC desde 2005 (Santo Domingo desde 2015) y, para el nacional, la serie histórica de la base 2014 desde 2000. Falta: leer el monto de su propia fuente, como hace UnitedStats; otros deflactores (PIB); montos en sucres → docs/VALORES_REALES.md |
| Censo 2022 (censoecuador.gob.ec) | `search_archivos(fuente="censo")` (cliente `censo_client`) | ~100 archivos de `/resultados-censo/` y `/data-censo-ecuador/`: tabulados por tema en XLSX/CSV (incl. TIC de hogares por provincia y cantón), bases por cantón/sector/manzana (CSV, SPSS, REDATAM), 2010 y 2001 recodificados a 2022, diccionarios. Solo metadata + URL. El ítem de ANDA 1085 enlaza aquí → RESEARCH.md § Cuadragésima pasada |
| ANDA — tipo de acceso real | `search_anda`, `get_anda_survey_info`, `download_anda_microdata` | `tipo_acceso` (directo, enlace_externo, registro, solicitud, ninguno) leído de la página de descarga, no del flag del catálogo → RESEARCH.md § Cuadragésima pasada. `verificar_acceso="auto"` (default) verifica los 10 primeros; caché en disco 7 días y sondas 8 a la vez → RESEARCH.md § Cuadragésima segunda pasada |
| ANDA — materiales relacionados | `get_anda_materiales` | Enlaces de la página de materiales relacionados de un estudio (series históricas de IPC desde 1969, canasta desde 1982, metodologías), con nombre propio, formato y tamaño; no descarga ni lee los archivos → docs/ANDA_PRECIOS_HISTORICOS.md. |
| Archivos grandes en ZIP remotos | `list_zip_contents`, `read_zip_member` | Lista los miembros de un ZIP remoto por HTTP Range sin descargarlo entero y lee un miembro CSV/TSV/TXT o de hoja de cálculo bajando solo sus bytes (caso real: los 90 tabulados CSV de la ENDI R3). Lee cualquier hoja, ZIP dentro de ZIP y hojas de cálculo en una URL directa; ZIP64; detecta el encabezado real de los tabulados. Un CSV se lee desde su inicio (hasta 5 MB), las hojas y los .zip internos hasta 20 MB (2026-11-24). Si el host no admite Range (el del SRI no), un .zip de hasta 20 MB se baja entero una vez y se lee desde memoria (2026-11-25). Decidido en contra de un índice pre-construido por dataset y de cualquier transferencia completa de archivo → CHANGELOG.md |
| Totales sobre un CSV entero | `aggregate_csv` | Agrupa y suma un CSV/TSV/TXT completo desde una URL (hasta 30 MB, o un CSV dentro de un .zip con `member`, hasta 2 GB descomprimido): `group_by`, `sum_columns`, filtros exactos, orden. Detecta delimitador (`\|`, `;`, coma, tabulador), BOM, codificación y coma decimal, suma con `Decimal` y cuenta aparte las celdas vacías y no numéricas. Caso real: los CSV de ventas del SRI (~5,5 MB por año, 2017-2026, formatos distintos entre años) que `read_zip_member` solo leía hasta los 5 MB. Verificado contra una suma independiente (2018: 50.334 filas, 188.851.629.437,72). Con `member` lee un CSV dentro de un .zip como flujo (RUC de Pichincha: 156 MB comprimido, 740 MB de texto); las hojas de cálculo van por `read_zip_member` → CHANGELOG.md, RESEARCH.md § Cuadragésima octava y novena pasadas |

### IGM (Instituto Geográfico Militar)

| Fuente | Herramientas | Qué cubre |
|---|---|---|
| Geoportal IGM (GeoServer WFS) | `search_capas_geo(fuente="igm")`, `get_capa_geo_datos(fuente="igm")` | 737 capas abiertas de cartografía oficial: 68 nacionales 1:1.000.000 (`nacional_2024`: límites, poblados, vías, ríos, curvas, ZEE), 505 a 1:50.000 y 164 a 1:25.000; `igm_reservada` (401) queda fuera. La muestra pide solo atributos (`propertyName` tras `DescribeFeatureType`), porque una provincia pesa ~1,5 MB; `categoria` elige la escala. Catálogo cacheado en disco con copia obsoleta si el host cae (2026-11-07) → RESEARCH.md § Trigésimo séptima pasada |

### Turismo (Ministerio de Producción)

| Fuente | Herramientas | Qué cubre |
|---|---|---|
| Boletín de Cifras del Sector Turismo | `search_archivos(fuente="turismo")` | 12 boletines mensuales en PDF, noviembre 2025 a octubre 2026 (~33 páginas: barómetro ONU Turismo, llegadas y salidas por nacionalidad, ocupación en feriados, áreas protegidas, catastro). Listados desde la API de medios de WordPress de `produccion.gob.ec` (el post enlaza por acortadores, uno con TLS roto); cada archivo trae `anio`, `mes` y `periodo`; las tablas se leen con `read_pdf` (2026-11-07) → RESEARCH.md § Trigésimo séptima pasada |

### SNI (Secretaría Nacional de Planificación)

| Fuente | Herramientas | Qué cubre |
|---|---|---|
| Banco de evaluaciones | `search_archivos(fuente="sni_evaluaciones")` | 108 informes de evaluación de programas y proyectos públicos, 2011-2026, de una tabla estática de `sni.gob.ec`: sector (`categoria`), entidad ejecutora y evaluadora, `tipo` de evaluación, `anio` y `objetivo`; 104 PDF (`read_pdf` los lee), tres `.rar` y un `.zip`. Las demás secciones del SNI cargan por AJAX con nonce y no están catalogadas → RESEARCH.md § Cuadragésima sexta pasada |

### CFN y gremios privados

| Fuente | Herramientas | Qué cubre |
|---|---|---|
| CFN — estadísticas (Power BI) | `list_catalogo(fuente="cfn")`, `get_sut_indicador_schema("estadisticas", fuente="cfn")`, `query_sut_indicador(fuente="cfn")` | Tablero público de la Corporación Financiera Nacional, 167 campos en 12 páginas: líneas de crédito, desembolsos y operaciones por provincia, inclusión, estados financieros mensuales, inversiones y garantías del Fondo Nacional de Garantías por provincia, sector y tipo de persona. Clúster propio `wabi-south-central-us-api`; algunas combinaciones de `[suma]` entre tablas vuelven sin descriptor de columnas y se informan como error claro (2026-11-07) → RESEARCH.md § Trigésimo octava pasada |
| FEDEXPOR — Reporte Estadístico Expordata | `search_archivos(fuente="fedexpor")` | Informe mensual de comercio exterior (enero 2026 en adelante, más especiales), en Google Drive; ~30 MB por PDF, sobre el tope de `read_pdf`, así que se entrega el enlace directo `descarga_directa` (2026-11-07) → RESEARCH.md § Trigésimo octava pasada |
| AEADE — ventas de vehículos y anuarios | `search_archivos(fuente="aeade")` | 73 boletines mensuales de ventas de vehículos (Simple Download Monitor) y los anuarios del sector automotor 2020-2025, con `anio`, `mes`, `periodo` y `tipo` (2026-11-07) → RESEARCH.md § Trigésimo octava pasada |

### Ministerios: segunda pasada (2026-11-07)

| Fuente | Herramientas | Qué cubre |
|---|---|---|
| MSP — capas ArcGIS Online | `search_capas_geo(fuente="msp")`, `get_capa_geo_datos(fuente="msp")` | 9 capas curadas de la organización ArcGIS del MSP (`mps_unfpa`): 6.411 establecimientos de la Red Pública Integral de Salud (71 campos), establecimientos MSP al 16-09-2026, 18 indicadores de salud sexual y reproductiva por cantón, año y rango etario 2018-2026 (71.617 filas), atenciones y egresos por establecimiento desde 2019, fecundidad, vacunación COVID cantonal (dic-2022), áreas EAIS y distritos; con filtro y sumas por grupo |
| MSP — precios techo de medicamentos | `search_archivos(fuente="msp_precios")` | Cada revisión del Consejo Nacional de Fijación y Revisión de Precios desde 2016 (107 consolidados de precios techo y 19 de segmentos de mercado), por la API de medios de WordPress; ~1.810 medicamentos por archivo |
| ARCOTEL — series estadísticas XLSX | `search_archivos(fuente="arcotel_series")` | El XLSX más reciente de cada una de 25 series (líneas activas, radiobases, portabilidad, telefonía fija, cuentas de internet, TV pagada, SPT, troncalizado, satélite, concesiones de radio y TV, homologación, cable submarino, reclamos, IVAP...); cada archivo trae la historia completa (líneas desde 2008, internet desde 2010). Listado por la API de medios, sin los formularios de consulta |
| MIT (ex MTOP) — Red Vial Estatal | `search_archivos(fuente="mit_vias")` | Informe diario en PDF de vías cerradas y con paso restringido por provincia, enlazado desde la portada; los días anteriores se retiran |
| MINEDEC — registros por año lectivo | `search_archivos(fuente="minedec_bases")` | `educacion.gob.ec/base-de-datos/`: registro AMIE 2009-2010 a 2024-2025, corte Inicio y Fin, en XLSX y CSV con diccionario y metadato; archivos temáticos (conectividad, MOSEIB, tipología 2024-2025, SAFPI, plan de víctimas de violencia) y estadísticas 1993-2007. El host no responde fuera de Ecuador (ni desde Canadá ni desde los runners de GitHub): va por el proxy geográfico y el smoke lo marca `minedec_geoblock` sin túnel; el parser se armó sobre la copia de enero 2026 de Wayback |

### CKAN municipales (Cuenca, Latacunga)

| Fuente | Herramientas | Qué cubre |
|---|---|---|
| Cuenca en Datos | Tools CKAN genéricos con `source="cuenca"` | 92 datasets, 13 categorías, mismo shape de API que el portal nacional → RESEARCH.md § Cuenca en Datos |
| Data Mashca (Latacunga) | Tools CKAN genéricos con `source="latacunga"` | 15 datasets (catastro predial, adopción/esterilización de mascotas, ordenanzas vigentes, rutas de recolección de desechos, sitios patrimoniales, puntos wifi) → RESEARCH.md § Decimosexta pasada |

### Ministerio del Trabajo

| Fuente | Herramientas | Qué cubre |
|---|---|---|
| SUT — Power BI descifrado | `list_catalogo(fuente="sut")`, `get_sut_indicador_schema`, `query_sut_indicador` | 8 dashboards (contratos mensual desde 2015, demanda laboral, sentencia/género, capacitación SETEC, PND, empleabilidad, denuncias, Encuentra Empleo) vía protocolo Power BI genérico → RESEARCH.md § Décima pasada |
| Boletín Estadístico Anual | `search_archivos(fuente="trabajo_boletin")` | 3 ediciones confirmadas (2020/2021/2022, lista fija); sin ediciones 2023-2025 encontradas → RESEARCH.md § Décima pasada, § Decimocuarta pasada |
| Salarios mínimos sectoriales | `search_archivos(fuente="salarios")` | Una entrada por año 2020-2025, sin tabla 2026 (vigente 2025 por inacción) → RESEARCH.md § Octava pasada, § Decimocuarta pasada |

### Consejo de la Judicatura

| Fuente | Herramientas | Qué cubre |
|---|---|---|
| Estadística Judicial — Power BI | `list_catalogo(fuente="judicatura")`, `get_sut_indicador_schema(fuente="judicatura")`, `query_sut_indicador(fuente="judicatura")` | 10 tableros del Portal de Estadística Judicial reutilizando el cliente Power BI del SUT (clúster propio `wabi-paas-1-scus-api`, `base` por indicador): audiencias, boletas, capacitaciones, destituciones, escritos, mediación, notarial, productividad de jueces, remates judiciales y SUPA (pensiones alimenticias). Esquema por fallback sobre el documento PBIR cuando el layout no trae `config` → RESEARCH.md § Judicatura Power BI |

### MIES / Ministerio de Desarrollo Humano

| Fuente | Herramientas | Qué cubre |
|---|---|---|
| infoMIES — bases mensuales + boletines zonales | `search_infomies_bases_mensuales`, `search_infomies_boletines_zonales` | Bases mensuales solo año en curso (años cerrados = 1 archivo/diciembre); Reporte Boletines Zonales consolidado 2021-2026 → RESEARCH.md § Décima pasada, § Decimocuarta pasada |

### IESS

| Fuente | Herramientas | Qué cubre |
|---|---|---|
| Boletines Estadísticos + Estudios Actuariales + Informes de Auditoría | `list_catalogo(fuente="iess")`, `get_iess_archivos` | 3 archivos Liferay (`document_library_display`) resueltos a URL directa: 26 boletines anuales 1978-2024, 71 estudios actuariales en 6 años publicados (2010/2013/2018/2020/2022/2024, verificado 2026-12-01), 325 informes de auditoría en 20 carpetas por año 2007-2026; detección de formato por el ícono de la página de detalle, no por la extensión de la URL (varios enlaces reales no tienen `.pdf`) → RESEARCH.md § IESS |
| Afiliados activos por mes (Power BI) | `list_catalogo(fuente="iess")`, `get_sut_indicador_schema(…, fuente="iess")`, `query_sut_indicador(fuente="iess")` | Los dos visores públicos del IESS: `afiliados_activos` (relación de trabajo, tipo de empleador, sexo, edad, provincia, cantón; desde enero de 2025) y `afiliados_activos_cantonal` (régimen, sexo, edad, cantón; desde enero de 2018). Comprobado el 2026-12-23: 3.618.373 en octubre y 3.617.751 en noviembre de 2026, igual que el visor. Sin el mes en la consulta la medida suma todos los meses; cada resultado lo avisa en `nota` |
| Certificado de Cumplimiento de Obligaciones Patronales | `get_certificado_cumplimiento_patronal` | Consulta pública sin login de mora patronal por cédula/RUC — formulario JSF con postback de `ViewState` (mismo patrón de estado que `reportes.arconel.gob.ec`), respuesta es un PDF generado al vuelo que este cliente parsea. Solo indica mora sí/no, no número de empleados/afiliados — esa cifra no está pública por empresa en ninguna fuente encontrada (ni SRI ni IESS) → RESEARCH.md § Vigésimo novena pasada |

### Fuentes internacionales con foco Ecuador

No son fuentes exclusivas de Ecuador — Ecuador es una entrada consultable
dentro de un catálogo regional/global, no un dataset propio.

| Fuente | Herramientas | Qué cubre |
|---|---|---|
| IADB Latin Macro Watch + World Bank/IADB DPI | Tools CKAN genéricos con `source="iadb"` | 692+ datasets en `data.iadb.org` (portal CKAN estándar); Latin Macro Watch: 665 recursos CSV (desempleo, IPC, tipo de cambio, fiscal) para 26 países incluido Ecuador; DPI: ~180 países, 1975-2023. Títulos/notas multilingües (`{"es":..., "en":...}`) normalizados a un solo idioma en `helpers/sources/ckan_client.py` para que el renderizado de texto existente siga funcionando → RESEARCH.md § Vigésimo quinta pasada |
| Series internacionales: Banco Mundial WDI, IRENA, XM Colombia | `get_serie_internacional(fuente)` | Una sola tool con selector `fuente` (patrón de `search_archivos`) para no sumar tools. wdi: 1.400+ indicadores anuales (sin key; sin `indicador` busca en el catálogo); irena: capacidad (MW) y generación (GWh) por tecnología 2000-2024, tabla descubierta desde el listado de carpeta; xm: flujos horarios Colombia↔Ecuador desde 2003 sumados por día/mes (máx. 366 días, tramos de 31). Verificado en vivo 2026-10-01 (oct-2024 = 5,53 GWh, la suspensión) → RESEARCH.md § Trigésimo quinta pasada |
| Banco Mundial: otras bases y Plataforma de Pobreza y Desigualdad (PIP) | `get_serie_internacional(fuente="wdi", base=...)` y `get_serie_internacional(fuente="pip")` | `base` (id o código; `base="lista"` enumera las 71) lee otra base por la misma ruta de la API v2: gobernanza (WGI, 3) respondió para Ecuador; deuda internacional (6) lista su catálogo pero no devuelve series por esa ruta (para deuda externa, WDI). Las demás (género 14, salud 16, deuda pública trimestral 20, Findex 28) están en la lista y no se probaron. `pip`: 29 años con encuesta (1987-2025) con tasa de pobreza a la línea internacional de la API, brecha, severidad, Gini, media y mediana; 1987, 1995 y 1998 solo urbanos; tramos no comparables entre sí → RESEARCH.md § Quincuagésima segunda pasada |
| UNICEF (almacén de datos, SDMX) | `get_serie_internacional(fuente="unicef")` | 46 flujos de `sdmx.data.unicef.org` sin llave, con el mismo patrón que `imf`/`ilo`: sin `indicador` lista los flujos; con un flujo y sin `clave` trae todos sus indicadores para el país (CME: 34 indicadores por sexo); `clave` acota (`ECU.CME_MRY0T4`). Responde SDMX-JSON 1.0 dentro de un objeto `data`. Sin comparar con OMS y WDI, que cubren parte de los mismos indicadores → RESEARCH.md § Quincuagésima segunda pasada |
| UNESCO UIS (Instituto de Estadística) | `get_serie_internacional(fuente="uis")` | 5.302 indicadores anuales de `api.uis.unesco.org` sin llave (educación, ciencia y tecnología, cultura, demografía): sin `indicador` busca por código, nombre o tema; con un código (`CR.1`) trae la serie del país. Los valores llegan en precisión simple y se recortan a seis cifras significativas. Términos de uso sin leer; sin comparar con los indicadores de educación de WDI y CEPALSTAT → RESEARCH.md § Quincuagésima segunda pasada |
| Ember (vía Our World in Data) | `get_serie_internacional(fuente="ember")` | Mix eléctrico de Ember (CC BY 4.0) desde el explorador "electricity-mix" de OWID, sin key (la API propia de Ember pide key y sus CSV pesan 49-70 MB): 56 vistas métrica/fuente (generación y participación por fuente, per cápita, demanda, importaciones netas, intensidad de carbono), anuales (generación desde 1965) o mensuales desde 2019-01. `tab=chart` es obligatorio (sin él OWID devuelve solo el último año); las vistas mensuales por fuente llegan vacías y se arman uniendo las series de cada fuente. Muestra la crisis de 2024: hidro 1,01 TWh en nov-2024 frente a 1,53 en sep → RESEARCH.md § Trigésimo quinta pasada |
| Series internacionales (2.ª tanda): UN Comtrade, FMI, OMS, OIT, ACNUR | `get_serie_internacional(fuente)` con `fuente` = `comtrade`, `imf`, `who`, `ilo`, `unhcr` (sin tools nuevas) | Todas sin key. comtrade: comercio bilateral en USD (vista previa pública: máx. 500 filas y UN solo período por llamada, 429 si se llama más de 1 vez cada ~2 s, con reintento automático; solo códigos, sin nombres). imf: SDMX `IMF.STA` (190 flujos: CPI, balanza de pagos, tipo de cambio, finanzas públicas, dinero y banca; una clave corta es prefijo, así `ECU` trae todo el país; el orden de dimensiones viene en la respuesta). who: GHO OData (3.099 indicadores, por sexo/edad). ilo: ILOSTAT SDMX (1.215 flujos; la clave exige todas las dimensiones y el cliente completa con comodines). unhcr: población refugiada y solicitante de asilo en Ecuador por año y origen (paginada). Cada fuente se descubre con `query` sin `indicador` (imf/ilo listan flujos, who busca indicadores). Resuelve el ítem FMI/IFS de Pendiente → RESEARCH.md § Trigésimo séptima pasada |
| CEPALSTAT (CEPAL/ECLAC) | `search_cepalstat_indicadores`, `get_cepalstat_indicador` | 2.059 indicadores regionales (Demográficos y sociales, Económicos, Ambientales, Temas transversales/ODS); filtrado a un país por defecto (Ecuador) para acotar el payload (~2.5 MB sin filtro → ~85 KB filtrado a un país); decodifica las dimensiones crudas (`dim_N`) a etiquetas legibles → RESEARCH.md § Vigésimo quinta pasada |
| INAMHI — tiempo actual (API del sitio) | `get_tiempo_inamhi` | Por cantón (centroide) o coordenada: lluvia en las estaciones automáticas a menos de 15 km con lectura de los últimos ~20 min (15 min, intensidad, acumulado de período no documentado), las cercanas sin dato reciente aparte, el pronóstico oficial del día para la localidad más cercana de 30 y las advertencias activas. Rutas `tiempo-real`, `pronostico` y `advertencias`; API sin documentar ni términos publicados. Sin historia. `tiempo-real-horario` respondió todas las estaciones `sin_series` (403 de origen) y no se usa; las advertencias se leen de un PDF que el servidor no siempre entiende. Quito 17-19 estaciones, Guayaquil 5, Loja 14, Taisha ninguna (2026-11-29) → RESEARCH.md § Quincuagésima segunda pasada |
| Municipio de Guayaquil — ArcGIS Online | `search_capas_geo` / `get_capa_geo_datos` (`fuente="guayaquil"`) | 15 capas curadas de los 331 servicios públicos de la organización municipal: límites de parroquias urbanas, uso de suelo urbano, rural y de cabeceras parroquiales, clasificación del suelo urbano, susceptibilidad a deslizamientos, eventos de inundación, puntos vulnerables a inundación por basura, amenaza de incendios forestales, aceleración máxima del suelo (PGA), equipamientos de salud y educativos, cuarteles de bomberos, mercados municipales y estructura vial urbana. Misma consulta ArcGIS que `arconel`/`celec`/`msp` (filtro SQL, suma por grupos). Solo se llega a una capa por su clave en la lista: propietarios y deudas de predios, cámaras, formularios Survey123 y `PUNTOS_WIFI` (campo `LOGIN`) quedan fuera, y un test lo comprueba → RESEARCH.md § Quincuagésima segunda pasada |
| Municipios de Quito, Ambato y Riobamba — ArcGIS | `search_capas_geo` / `get_capa_geo_datos` (`fuente="quito"`, `"ambato"`, `"riobamba"`) | 35 capas curadas (16, 8 y 11), sin catastro ni capas con datos personales. `zona` filtra cualquier capa por caja, y las de ArcGIS también por punto y radio → RESEARCH.md § Quincuagésima quinta pasada |
| NASA POWER — clima por cantón | `get_clima_nasa_power` | Lluvia, temperatura (media, máxima y mínima), humedad, viento y radiación solar, diaria (hasta 366 días por consulta) o mensual, desde 1981 hasta unos días antes de hoy, sin llave. Un cantón se consulta en el centroide de su polígono (`helpers/data/cantones_centroides.json`, 224 de 226; faltan Sevilla Don Bosco y Juval) o cualquier punto por coordenadas. Es una rejilla de satélite y modelo de decenas de km, no una estación → RESEARCH.md § Cuadragésima séptima pasada |
| Ficha por cantón | `get_ficha_canton` | Une en una consulta el Censo 2022, los afiliados del IESS (Power BI, relación de dependencia y total), la recaudación del SRI (XLSX mensual por provincia y cantón, solo el año en curso), los homicidios por cantón y mes desde 2014 (INEC, página «Justicia y crimen», con meses de rezago) y NASA POWER. 221 cantones en todas las fuentes; faltan los dos más nuevos, Sevilla Don Bosco (2024) y Borbón (julio de 2026, que tampoco está en `cantones.json`). Sin tasas por habitante |
| SNAI (población penitenciaria e indicadores) | `search_archivos` (`fuente="snai"`) | Un XLSX por mes del año en curso y uno anual desde 2017; indicadores PND y ODS 16.3.2 (xls, xlsx, zip), con copias ZIP del SNAI para sus enlaces `.rar` caídos (#249). |
| Luces nocturnas por cantón y parroquia | `get_ficha_canton` | Cantones: Space2Stats (NASA Black Marble), anual 2012-2024 y mensual 2012-2025. Parroquias: calculadas desde Light Every Night (anual y mensual, precalculado con `luces_parroquias_build`; 2025 hasta junio). Faltan las parroquias creadas después de 2017 (#250). |
| Robos denunciados por cantón | `get_ficha_canton` | Fiscalía (SIAF), en el archivo "Justicia y crimen" del INEC: seis tipos, 2014-2026 (#241). |
| ODS y boletines de ARCA | `search_archivos` (`fuente="ods"`, `"arca"`), `query_sut_indicador` (`fuente="pnd"`, `ods`) | Indicadores ODS 2018-2025 e informes; boletines de agua y saneamiento por cantón, que cubren en parte a EPMAPS (#192). |
| Comparación con América Latina | `get_serie_internacional` (`fuente="wdi"`), `get_cepalstat_indicador` | `pais="LATAM"` o una lista; último año o `desde`/`hasta`; promedios regionales de la propia fuente (#262). |
| Visor del PND 2024-2025 (SNI) | `query_sut_indicador` (`fuente="pnd"`) | Cifras nacionales 2010-2024 de 106 indicadores, con unidad, entidad responsable, ODS y fichas. |

### CKAN nacional — organizaciones ya alcanzables sin código nuevo

Confirmadas en vivo, reachable con los tools CKAN genéricos existentes
(`search_datasets`, `search_organizations`, etc.) — documentadas aquí como
fuente conocida, sin cliente dedicado. `get_organization_info` ganó un
parámetro `query` (2026-09-10) para filtrar los paquetes de una
organización grande por texto, y ya no trunca a 25 en `format=json` —
necesario para que SRI genérico (127)/MEF genérico (97)/IEPS (106) sean
realmente navegables sin adivinar el slug exacto cada vez.

| Fuente | Qué cubre |
|---|---|
| Homicidios Intencionales (Ministerio del Interior) | `ministerio-del-interior`: 6 paquetes confirmados en vivo (Homicidios Intencionales —4 XLSX: mensual 2026, histórico 2014-2025, microdatos 2014-2024 de 93 MB—, Trata de Personas, Personas Desaparecidas, Armas Ilícitas, Personas Detenidas, Sustancias Catalogadas), actualizado 2026-08-19. Complementario, no duplicado, de `search_archivos(fuente="cnig")`: CNIG publica un PDF-snapshot (abril 2023) del subconjunto "Femicidios y Homicidios Intencionales **de Mujeres**" citando datos de Interior entre sus fuentes — este dataset es el total nacional por todas las víctimas, en XLSX nativo y actualizado, no un derivado parcial en PDF → RESEARCH.md § Vigésimo tercera pasada |
| Autoridades portuarias (APPB, APG, APM) | Tres organizaciones CKAN reales confirmadas en vivo, no solo Puerto Bolívar: `autoridad-portuaria-de-puerto-bolivar-appb` (246 paquetes — el conteo más alto de cualquier organización del portal: tráfico de buques, carga import/export por producto con tonelaje y país de origen/destino, obras de inversión, mensual desde nov-2021, actualizado hasta agosto 2026), `autoridad-portuaria-de-guayaquil-apg` (6 paquetes: distributivo de personal, remuneración mensual, buques por muelle, tonelaje y contenedores de importación/exportación — **última actualización oct-2025**, posiblemente sin mantenimiento activo), `apm` = Autoridad Portuaria de **Manta**, no APM Terminals (11 paquetes: buques arribados, TEUs, carga, vehículos, turistas, actualizado jul-2026). **APPB confirmado desordenado, decisión explícita de no construir cliente dedicado (2026-09-10):** los 246 paquetes son solo ~6 tipos de reporte reales con ~50 variantes de título (capitalización, acentos, orden de palabras inconsistentes — ej. "Reporte Movimiento Carga Exportación" vs "Reporte de Movimiento de Carga de Exportación"); la búsqueda de texto completo sigue funcionando porque CKAN indexa contenido, no el título exacto. APM tiene un error real de `format` declarado ("cvs" en vez de "CSV" en un recurso real) — mismo patrón de "no confiar en el formato declarado de CKAN" ya documentado en CONTRIBUTING.md → RESEARCH.md § Vigésimo tercera pasada, § Vigésimo sexta pasada |
| Cancillería (Ministerio de Relaciones Exteriores y Movilidad Humana) | `ministerio-de-relaciones-exteriores-y-movilidad-humana`: 13 paquetes confirmados en vivo, más ricos de lo documentado antes — Registro Movilidad Humana desagregado en 9 paquetes (Visas, Apostillas y Legalizaciones, Órdenes de Cedulación, Actos Notariales, Pasaportes de Emergencia, Certificado de Migrante Retornado, Naturalizaciones, Solicitantes de Refugio, Histórico Refugiados Anuales), más Autorización de salida de menores, Presupuesto de Misiones Diplomáticas, Ayuda y financiamiento internacional. Complementario, no duplicado, de `search_tramites`/`get_tramite_estadisticas` (institución "6"): esas tools dan tiempos de atención/quejas por trámite individual (métricas de servicio), estos paquetes CKAN son los registros administrativos reales → RESEARCH.md § Vigésimo cuarta pasada, § Vigésimo sexta pasada |
| SRI genérico | `sri-servicio-de-rentas-internas`: 127 paquetes confirmados en vivo, separado de `search_archivos(fuente="sri_datasets")`/`search_archivos(fuente="sri_recaudacion")` (que scrapean la página `/datasets` y los reportes de recaudación por provincia/cantón). Este catálogo CKAN cubre RUC desagregado por las 23 provincias, Catastro de Contribuyentes (inscripciones/suspensiones/activos por año 2017-2026), comprobantes electrónicos (emisores/comprobantes CEL), estadísticas de vehículos, índice de actividad empresarial no petrolera, ventas_compras, presión fiscal, catastro de agregadores de pago/empresas fantasmas/servicios digitales/mercados en línea. Actualizado hasta agosto 2026. **Posible solape parcial, no confirmado:** sus paquetes anuales "Recaudación de Impuestos - YYYY" podrían ser una versión más agregada (anual) de lo que `search_archivos(fuente="sri_recaudacion")` ya da mensual por provincia/cantón/sector — el resto del catálogo es claramente no duplicado → RESEARCH.md § Vigésimo sexta pasada |
| MEF genérico | `ministerio-de-economia-y-finanzas`: 97 paquetes confirmados en vivo, separado de `search_archivos(fuente="mef")` (metodología GFSM). Este catálogo CKAN cubre ejecución mensual del Presupuesto General del Estado por ingreso/gasto (2021-2025), ejecución de nóminas y distributivo de remuneraciones mensual (nómina de personal del sector público), y un Boletín de Deuda Pública (22 recursos). No duplicado — ángulo de nómina/ejecución presupuestaria, no macro fiscal GFSM. **Aparenta estar desactualizado:** la mayoría de series mensuales se detienen a mediados de 2025, y el Boletín de Deuda Pública no se actualiza desde agosto 2021 **en CKAN** (el ministerio sí lo publica en su sitio, ver Hecho › MEF/SENAE) → RESEARCH.md § Vigésimo sexta pasada, § Quincuagésima primera pasada |
| IEPS (Instituto Nacional de Economía Popular y Solidaria) | `ieps`: 106 paquetes confirmados en vivo, actualizado hasta septiembre 2026. Institución distinta de SEPS (ya cubierta): SEPS es el regulador/calificador de riesgo, IEPS es el instituto de fomento — proyectos de inversión para actores EPS, ferias inclusivas, fortalecimiento de capacidades organizativas, espacios de comercialización, registro de organizaciones EPS por sector productivo. No duplicado. Mismo patrón de deriva en los títulos año a año que APPB/COSEDE; varios paquetes de 2024 traen solo 1 recurso frente a 9-13 en 2025/2026 → RESEARCH.md § Vigésimo sexta pasada |
| COSEDE (Corporación del Seguro de Depósitos) | `cosede`: 88 paquetes confirmados en vivo, mensual desde nov-2021, actualizado el mismo día de esta verificación (2026-09-10). Dos series paralelas ("Entidades Contribuyentes", "Pago del Seguro de Depósitos") más diccionarios/metadatos de datos. Seguro de depósitos — distinto de Superbancos (solvencia bancaria) y SEPS (calificación de riesgo EPS), no duplicado → RESEARCH.md § Vigésimo sexta pasada |
| IPAIP (Instituto Público de Investigación de Acuicultura y Pesca) | `ipaip`: 70 paquetes confirmados en vivo, trimestral, actualizado hasta julio 2026. Registro de publicaciones científicas por especie/tema (Pesca Demersal, Recursos Pelágicos, Acuacultura, Camarón, Merluza, Oceanografía y Cambio Climático) — un índice de publicaciones de investigación, no estadísticas de captura crudas. Territorio nuevo: ninguna otra fuente del proyecto cubre pesca/acuicultura → RESEARCH.md § Vigésimo sexta pasada |
| MAG genérico (parcial — mitad reachable, mitad confirmado duplicado) | `mag`: 69 paquetes confirmados en vivo. **Series de precios de agroindustrias** (aceite, cacao, café, granos, azúcar — 16-22 recursos por paquete, historia real desde 2012) — no duplicadas: distinto del "precios mayoristas" ya descartado (ver Descartado), que evaluaba precio minorista/mayorista en 3 mercados, no precio pagado por plantas procesadoras a productores. Reachable sin código nuevo. **Los 54 paquetes de mapas geoespaciales SÍ están confirmados duplicados** del geoportal SIPA ya construido (`search_capas_geo(fuente="mag")`): coincidencias de título exactas confirmadas ("Mapa de Susceptibilidad a Inundaciones Ecuador Continental, escala 1:25.000, 2024" es idéntico palabra por palabra en ambos catálogos; toda la familia "Zonificación agroecológica del [cultivo]" existe en ambos, cultivo por cultivo) — no construir ningún cliente para estos, usar `search_capas_geo(fuente="mag")`/`get_capa_geo_datos(fuente="mag")` en su lugar → RESEARCH.md § Vigésimo tercera pasada, § Vigésimo sexta pasada |

### Asamblea Nacional

| Fuente | Herramientas | Qué cubre |
|---|---|---|
| Consulta de proyectos de ley (`leyes.asambleanacional.gob.ec`) | `search_proyectos_ley`, `get_proyecto_ley_documentos` | 3.639 proyectos presentados desde 2009, con fase y documentos de los dos sistemas del sitio → RESEARCH.md § Quincuagésima séptima pasada |

### Fundación Ciudadanía y Desarrollo (sociedad civil)

| Fuente | Herramientas | Qué cubre |
|---|---|---|
| Observatorio Legislativo (`observatoriolegislativo.ec`) | `search_votaciones_asamblea`, `list_asambleistas` | 405 votaciones del Pleno (2025-05-14 a 2026-05-21) por la API REST de WordPress (`/wp-json/wp/v2/votacion`, nombres de tema, subtema, tipo, categoría y estado por sus taxonomías) y el voto de cada asambleísta por el botón CSV de cada votación (`admin-ajax.php?action=ol_generate_csv_votacion`); los 151 asambleístas por `/wp-json/wp/v2/perfil?tipo_perfil=87` más el CSV de legisladores (suplente, tipo de circunscripción; su columna de comisiones viene vacía). Los CSV de FCD vienen con cada celda en UTF-16LE y separadores de un byte (`helpers/sources/fcd_common.py`). `estado` está en 177 de 405 votaciones. Verificado en vivo el 2026-12-15 |
| Ojo al Concejo (`ojoalconcejo.org`) | `search_proyectos_concejo` | Proyectos de ordenanza y de resolución por ciudad desde el botón CSV de cada listado (`admin-ajax.php?action=oda_generate_csv_listado_ordenanzas` y `oda_generate_csv_listado_resoliciones`, así escrito; `city` 9 Quito, 11 Guayaquil, 13 Cuenca). Quito: 199 ordenanzas (2023-05 a 2025-04) y 97 resoluciones; Guayaquil 70 y Cuenca 15 ordenanzas, casi sin fecha, sin resoluciones. Fechas mes/día/año. La columna "Comisión tratante" repite el nombre del proyecto (o uno más largo), así que se entrega como `nombre_completo`. No se integran los votos de los concejales por moción (`oda_generate_csv_votacion`): ninguna vía pública une una moción con su ciudad, fecha o proyecto salvo el HTML. El sitio no se actualiza desde mayo de 2025. Verificado en vivo el 2026-12-15 |
| Banderas rojas (`contratostransparentes.ec`) | `get_banderas_rojas` | La sección "Descarga todas las banderas" ofrece un CSV por año en `s3.amazonaws.com/uploads.dskt.ch/fcd/banderas-rojas/<año>.csv` (2015-2023: 104-232 MB; 2024: 1,1 MB, solo del 2 de enero al 6 de marzo), todos modificados el 2024-08-02. Los enlaces del sitio para 2024 y "Todos" (`corporatetrails.com`) redirigen a otro dominio; el de 2024 está en el S3. Puntajes por procedimiento (comp, traz, trans, temp; 1 es mejor) y ~20 indicadores; la quinta categoría (confiabilidad) es por entidad y no viene. Diccionario en Google Sheets. Solo 2024 cabe bajo los topes: se filtra; los demás años dan una muestra y van a `get_download_script`. Esto corrige la evaluación anterior (app Shiny sin descarga): la descarga existía bajo el explorador. Verificado en vivo el 2026-12-15 |
| Radiografía Política (`radiografiapolitica.org` y `judicial.radiografiapolitica.org`) | `search_funcionarios_patrimonio` | API JSON de `/datos-abiertos` en ambos sitios: `json-genero` (personas, cargo y función), `json-patrimonio` (declaraciones juramentadas), `json-estudio` y `json-sri` (`tipo_impuesto_sri` 1 = salida de divisas, 2 = renta, cotejado con una ficha; filas repetidas). 850 personas generales (259 con declaración) y 912 judiciales (870). La API declara CC-BY-SA-4.0 y el pie del sitio CC BY-NC-SA 3.0 Ecuador: ambas piden citar a FCD. Se omiten fecha de nacimiento, fotos y redes. Verificado en vivo el 2026-12-15 |
| Observatorio Judicial (`observatoriojudicial.ec`) | `get_observatorio_judicial` | API JSON de `/datos-abiertos-observatorio-judicial`: movimiento de causas de la Corte Nacional, destituciones, consultorios jurídicos, accesibilidad de edificios y servidores del Consejo de la Judicatura. Licencia CC0. Metadatos con fecha 2019-10-23 y sin datos nuevos desde entonces: se integra como serie histórica. `json-numeros-accesibilidad` repite `json-accesibilidad-edificaciones` y se omite. Verificado en vivo el 2026-12-15 |

### Ministerio de Salud Pública

| Fuente | Herramientas | Qué cubre |
|---|---|---|
| Gacetas epidemiológicas del MSP (18 series) | `search_archivos(fuente="msp")` | ~3.500 PDF semanales 2013-presente: inmunoprevenibles, vectoriales, piel/reemergentes, indicadores, general, ETAS, IRAG, brotes, efectos tóxicos, respiratorias, zoonóticas, muerte materna y neonatal, tuberculosis, desnutrición, VIH, fiebre amarilla, SIVE-Alerta. Un solo cliente (`helpers/sources/msp_gacetas_client.py`): búsqueda WordPress paginada (`search=gaceta`, ~110 páginas) y clasificación por slug; `semana` lee todas las convenciones de nombre y el final de los rangos acumulados. Los enlaces a `instituciones.msp.gob.ec` (host muerto) se descartan → RESEARCH.md § Ministerio de Salud Pública, § Vigésimo sexta y Trigésimo sexta pasada |
| Datos abiertos del MSP | `search_archivos(fuente="msp_datos")` | 36 archivos de conteos 2020-2024. Fuera a propósito: consulta externa, casos COVID-19 y emergencias desde 2021, con una fila por paciente → RESEARCH.md § Quincuagésima séptima pasada |

### SERCOP (compras públicas)

| Fuente | Herramientas | Qué cubre |
|---|---|---|
| Contrataciones Abiertas OCDS | `search_contratos`, `get_contrato_info`, `get_resumen_compras` | Búsqueda por palabra clave, año, comprador o proveedor; registro OCDS completo de un proceso (comprador, licitación, adjudicaciones, contratos); y `get_resumen_compras`, que totaliza procesos, monto, presupuesto, tipos de procedimiento, meses, proveedores y procesos mayores de un comprador en un año o entre dos fechas (hasta 300 procesos en vivo, o sin tope con el archivo anual de Open Contracting que arma `scripts/build_sercop_db.py`; a esos archivos les faltan meses y lo dice). El catálogo y las órdenes de compra quedan fuera por CAPTCHA (ver Descartado) → RESEARCH.md § Cuadragésima cuarta y Quincuagésima quinta pasada |

Acceso (2026-12-14): desde Ecuador la API responde, despacio (24-45 s; el cliente espera hasta 60 s); desde Render y desde una VM en Bogotá el host no abre la conexión, así que las tres herramientas se ocultan en copias alojadas con `ECUADOR_MCP_HIDE_GEOBLOCKED` → RESEARCH.md § Quincuagésima tercera pasada.

### Calidad, formatos y operación

Capacidades transversales, no atadas a una sola fuente de datos.

| Área | Qué cubre |
|---|---|
| Detección de patrón de serie | `detect_series_pattern` — clasifica acumulado/incremental/indeterminado, verificado contra IESS y MPCEIP → RESEARCH.md § `detect_series_pattern` — verificación end-to-end |
| Búsqueda por siglas/acrónimos | Expansión de siglas/acrónimos en `search_datasets` y afines |
| Formatos de archivo | `read_pdf` valida extensión/Content-Type antes de descargar; soporte para `.ods`, `.tar.gz`, `.xls` legado, `.xlsb`, `.zip` (truncado / sin miembro tabular / CSV malformado); `.rar` descartado explícitamente (ver Descartado). XLSX/XLSB/ODS (contenedores ZIP, fallan por completo si se truncan) usan un límite de descarga de 20 MB en vez del de 5 MB del resto → RESEARCH.md § Decimoséptima pasada |
| Verificación end-to-end de cifras | Cifras reales verificadas contra el portal para SRI, IESS, MPCEIP, `.xls`/`.zip`, degradación cuando el portal no responde → RESEARCH.md § Verificación end-to-end de cifras |
| Investigación "one-shot" | `investigate_dataset` — encadena `search_datasets` → `list_dataset_resources` → `preview_resource_data`, señala `detect_series_pattern` cuando aplica |
| Protección HTTP base | `/mcp` admite Bearer token opcional, bind local por defecto a loopback, límite global de concurrencia; `/health` libre para health checks |
| TLS | Renovación de certificado; CA intermedia Sectigo embebida en `helpers/tls.py` (reemplaza el fallback "OS trust store", que fallaba en runners Linux limpios) → RESEARCH.md § Infraestructura operativa |
| Distribución | Paquete `ecuador-mcp` en PyPI (`pip install`/`uvx`, entry point `ecuador-mcp`), MCP Registry y bundle `.mcpb`, publicados por `.github/workflows/publish.yml` al crear un release; datos de runtime en `helpers/paths.data_dir()` (`ECUADOR_MCP_DATA_DIR` lo sobreescribe). Ya no se publica en Smithery (dejó de aceptar actualizaciones el 2026-10-17) |
| Contrato de respuesta y `outputSchema` | `outputSchema` por familia de tool (`helpers/result_types.py`), publicado compacto, y bloque `metadatos` (`contrato`, `fuente`, `url_fuente`, `consultado_en`, `esquema`) en `structuredContent`; tope de bytes uniforme (`ECUADOR_MCP_MAX_RESPONSE_BYTES`, 200 KB) declarado en `metadatos.truncado`, `metadatos.paginacion` común y bloques `resource_link` para listas de archivos; los catálogos cacheados responden con la última copia buena (hasta 7 días, `frescura: "obsoleta"`) cuando su fuente cae. La lista blanca de campos por familia queda fuera a propósito → MCP_ARCHITECTURE.md § Fases 5 y 6 |
| Presupuesto de contexto de `tools/list` | Descripciones cortas con la referencia completa en `ecuador://herramientas/{nombre}`, cada parámetro descrito en el schema, fusiones por `fuente` y perfil `public` por defecto; gate en `tests/test_tools_list_budget.py` → MCP_ARCHITECTURE.md § Fase 4 |
| Telemetría de uso | `/usage` (HTTP) y `usage.jsonl` con `ECUADOR_MCP_USAGE_LOG=1`, resumido por `scripts/usage_report.py` → MCP_ARCHITECTURE.md § Fase 8 |

---

## Pendiente

### Producto: portable y usable desde móvil

| Fuente | Estado | Qué falta |
|---|---|---|
| Separar cliente y despliegue | No iniciado | CI ya construye la imagen en amd64 y arm64, pero no la publica. Falta: publicarla, y configuración solo por variables de entorno; el cliente móvil solo debe consumir un endpoint MCP remoto por HTTPS |
| Endpoint remoto para agentes | Parcial — hay dos instancias en el fork, falta una del proyecto | Bearer/HTTPS directo/límites de concurrencia y por IP ya existen, y el fork de despliegue mantiene dos instancias públicas (Render, y una VM de Oracle detrás de Caddy con HTTPS desde 2026-11-09). Falta una instancia del proyecto con dominio propio (hoy `sslip.io` y `onrender.com`) e instalar en la VM el actualizador de `deploy/` (construido el 2026-12-25, opcional): mientras tanto se redespliega a mano, y `/health` devuelve `commit` para comparar cada instancia con su rama |
| Persistencia portable | Parcial — falta copia fuera de la máquina | `ECUADOR_MCP_DATA_DIR` (`helpers/paths.data_dir()`) ya separa los datos del código y `docker-compose.yml` los monta en un volumen. `scripts/backup_data.py` respalda y restaura, con un temporizador diario en `deploy/`. Falta: guardar los respaldos fuera de la misma máquina |
| Operación 24/7 | Parcial — falta alertas de esquema | Smoke test diario (`scripts/smoke_e2e.py`) en GitHub Actions, separado de CI: llama a las tools del perfil público, las que necesitan un id mediante cadenas list → get con ids descubiertos en vivo. Falta alertar sobre cambios de esquema específicos, y abrir el túnel geográfico del workflow (`GEO_SSH_*` sin configurar): sin él, 6 fuentes con bloqueo regional se saltan en cada corrida → RESEARCH.md § Infraestructura operativa, § Quincuagésima pasada |

### Supercías — pipeline financiero

| Fuente | Estado | Qué falta |
|---|---|---|
| Refresh idempotente y automatización diaria | Parcial | Falta: construir por cron/Actions y publicar la base como asset versionado (Release) que el servidor solo descarga. El refresh atómico, el backoff y el lock entre procesos ya existen; el build vive en el paquete (`helpers/sources/supercias_financials_build.py`) y escribe en `helpers/paths.data_dir()` |
| Almacenamiento histórico por capas | No iniciado | SQLite indexado para búsquedas puntuales/rankings chicos, archivos fuente comprimidos por año como respaldo, Parquet/DuckDB solo para agregaciones grandes |
| Comparabilidad entre años | Parcial | Falta: registrar cambios de esquema y documentar otras razones no comparables entre años. Los ceros de 2010, 2011 y 2014 y las utilidades dudosas de 2020-2021 ya se marcan (§ Quincuagésima quinta pasada). Ya existen los `null` (no 0) para ratios no calculables, los cuartiles por sector y año, y la marca de escala en `margen_operacional`, `per_med_cobranza` y `per_med_pago` → RESEARCH.md § Supercías — promedios sectoriales, ratios en cero y escala |
| Distinguir diario de tiempo real | Parcial | `search_ranking` y `get_financials` ya dicen que son una copia masiva y no una consulta en tiempo real. Falta: investigar un `live_lookup` bajo demanda contra el Portal de Información oficial, con fallback explícito |

### Otras fuentes por explorar

| Fuente | Estado | Qué falta |
|---|---|---|
| IFIS3 — AIP Ecuador (GEN/ENR + AMDT/SUP/AIC) | Parcial | Ficha AD 2.x por aeródromo ya cubierta (ver Hecho); falta GEN (regulaciones/servicios nacionales) y ENR (espacio aéreo, rutas ATS, radioayudas) del mismo eAIP, y las pestañas AMDT/SUP/AIC (enmiendas/suplementos/circulares, probablemente PDFs por edición) sin explorar → RESEARCH.md § Vigésimo primera pasada |
| Sector eléctrico — EEQ e IIGE en ArcGIS | No iniciado, baja prioridad | Con el cliente de `helpers/sources/arcgis_client.py` quedan EEQ (polígonos de corte 2024) e IIGE (solo geología). El servidor propio de ARCONEL ya está construido (ver Hecho); sus capas de facturación y pérdidas (`DISTRIBUCION_TRANSACCIONES`, `RESUMEN_FACTURACION`) responden 400 a toda consulta → RESEARCH.md § Trigésimo quinta y Trigésimo sexta pasada |
| Sector eléctrico — estadísticas de distribuidoras fuera de CKAN | Parcial — EEASA construida (ver Hecho) | CNEL retiró `/intranet-indicadores/` (404 el 2026-12-25); Centrosur solo tiene 2 PDFs → RESEARCH.md § Quincuagésima quinta pasada |
| Archivo histórico de cortes de luz (crisis sep-dic 2024) — resto de distribuidoras | Parcial — Centrosur, EEQ y EEASA construidos (ver Hecho) | Falta: OCR del PDF escaneado de Centrosur de sep 2024; los cortes de Centrosur de oct-dic 2024, sin archivo encontrado; CNEL sin archivo recuperable por ninguna vía probada (solo cronogramas de emergencia en PDF, 2026); EERSSA, donde el 403 parece límite de tasa y no un bloqueo fijo. Para el próximo racionamiento: la API JSON de cortes de Centrosur (`nest.centrosur.gob.ec/cortes/api/v2/database/findOne`) trae la última publicación estructurada (oct-2024) → RESEARCH.md § Vigésimo séptima, Vigésimo octava, Trigésimo primera y Trigésimo quinta pasada |
| Ministerio de Salud Pública — fuera de las gacetas | Parcial — precios techo y capas ArcGIS construidos (ver Hecho) | Los datos abiertos de `almacenamiento.msp.gob.ec` están construidos (ver Hecho); el host responde desde Ecuador, no desde Render ni la VM de Bogotá (2026-12-26). Los 7 Power BI de `salud.gob.ec/informacion-de-salud/` responden PowerBINotLicensedException (licencia vencida). Sin explorar: plataforma de datos COVID-19 y GeoSalud en Cifras → RESEARCH.md § Trigésimo novena pasada, § Séptima pasada, § Vigésimo tercera pasada |
| Fuentes internacionales sin llave (GBIF) | No iniciado, esfuerzo bajo | Respondió para Ecuador (el Banco Mundial, UNICEF y UNESCO UIS ya están hechos, ver Hecho); falta comparar sus indicadores con CEPALSTAT, WDI, OMS y OIT antes de construir → RESEARCH.md § Quincuagésima primera pasada |
| Permisos y portales municipales | Parcial — Quito: Observatorio del Hábitat, Quito Cómo Vamos, EPMMOP y EEQ construidos (ver Hecho) | ~221 GADs sin investigar; `municipiosabiertos.gob.ec` confirma que Cuenca, Quito y Riobamba son los más avanzados (Cuenca ya cubierto) — empezar por Quito y Guayaquil si se persigue; del issue 192 faltan EPMAPS (`www.aguaquito.gob.ec` devuelve 403 con protección contra bots también desde Ecuador; `agua.quito.gob.ec` no lista archivos), de EPMAPS faltan sus series propias: su sitio bloquea peticiones automáticas. Guayaquil ya está en `search_capas_geo(fuente="guayaquil")` (15 capas curadas de ArcGIS Online, ver Hecho) y Quito, en `fuente="quito"` → RESEARCH.md § Permisos municipales, § Vigésimo cuarta pasada, § Quincuagésima primera pasada |
| Fuentes externas de sociedad civil y datos legislativos (FCD, FARO) | Parcial: Observatorio Legislativo, Ojo al Concejo, banderas rojas, Radiografía Política y Observatorio Judicial construidos (ver Hecho) | Datasets tabulares reales confirmados (votaciones de la Asamblea, declaraciones patrimoniales, ordenanzas municipales de Quito y Guayaquil); FCD opera además `observatoriolegislativo.ec` y `ojoalconcejo.org`, que serían el punto de entrada si el alcance cambiara. Daniel señaló que los datos legislativos pueden no ser relevantes para el proyecto. `cuentasclaras.org` tiene spam inyectado: no tocar sin verificar que está limpio. El portal de declaraciones patrimoniales de Contraloría exige desde abril 2026 cédula/datos personales para buscar → RESEARCH.md § Fuentes externas de sociedad civil, § Datos legislativos/normativos, § Vigésimo cuarta pasada |
| Gremios privados (ASOBANCA) | Parcial — AEADE y FEDEXPOR construidos (ver Hecho) | ASOBANCA Datalab ("Clicstat") es una app **Qlik** embebida (`QlikTicket=` en la URL); extraerla exige la API del motor Qlik (WebSocket) o un endpoint de exportación, ninguno confirmado todavía → RESEARCH.md § Gremios/asociaciones privadas, § Vigésimo cuarta pasada |
| Calidad del aire de Quito | No iniciado, archivo histórico real encontrado y bloqueado por `.rar` | `datosambiente.quito.gob.ec` es un archivo histórico real de descarga directa (CO, NO2, O3, PM2.5, PM10, SO2, meteorología, 2004-2025) — pero en formato `.rar`, ya descartado explícitamente por este proyecto (ver Descartado). El dashboard en tiempo real (`aireambiente.quito.gob.ec`) sigue sin confirmar si necesita browser real → RESEARCH.md § Vigésimo cuarta pasada |
| Geoportales municipales (Portoviejo, Cuenca, Manta y otros) | Parcial — Guayaquil, Quito, Ambato y Riobamba construidos (ver Hecho) | El 2026-12-25 el visor de Portoviejo no tenía DNS, `ide.` de Cuenca respondía 503 y el de Manta pide login → RESEARCH.md § Quincuagésima quinta pasada |

### Otros ítems parciales

| Fuente | Estado | Qué falta |
|---|---|---|
| Censo 2022 — visualizadores y accesos sin construir | Parcial | El índice de tabulados (19 libros, 282 tablas) ya existe y alimenta `search_archivos(fuente="censo")`. Faltan el Visualizador (`cubos.inec.gob.ec/AppCensoEcuador/`, sin respuesta desde Canadá), Redatam (`redatam.inec.gob.ec`, sin API documentada) y el tipo de acceso `solicitud` de ANDA (nunca visto en vivo, detectado solo por texto) → RESEARCH.md § Cuadragésima segunda pasada |

### Calidad y arquitectura

| Fuente | Estado | Qué falta |
|---|---|---|
| Resúmenes de compras por comprador | Parcial — sin tope de procesos, con meses faltantes en la fuente | El archivo anual de Open Contracting no trae todos los meses (p. ej. junio de 2021; febrero a abril de 2019) y no se ha comparado con SERCOP, que no responde desde fuera de Ecuador. Falta: armar los archivos en las instancias públicas; la tool aparece allí en cuanto hay uno → RESEARCH.md § Quincuagésima quinta pasada |
| Estimaciones ponderadas sobre microdatos | No iniciado (decidido no hacerlo en vivo) | Calcular medias, proporciones y totales con el factor de expansión y el diseño muestral (ENEMDU, ENIGHUR, ENDI) exige el archivo completo de microdatos, de 50 a varios cientos de MB. `aggregate_csv` ya lee un CSV entero dentro de un .zip (hasta 2 GB), pero solo suma y cuenta: no pondera ni calcula errores estándar con el diseño muestral, y los microdatos suelen venir en `.sav`/`.dta`. Camino viable: una base preconstruida por ronda (Parquet con peso, estrato y UPM), armada fuera de línea como la de Supercías, y una tool que estime con errores estándar sobre ella. Mientras tanto, los tabulados oficiales del INEC ya traen estimaciones ponderadas con error estándar e intervalos, y `read_zip_member` los lee |
| Búsqueda semántica | No iniciado | `search_datasets` sigue siendo keyword puro de CKAN, sin comprensión semántica sobre el catálogo completo |
| Capa HTTP compartida y caché persistente (fase 7 de la arquitectura MCP) | Parcial — base hecha 2026-11-04, falta migrar clientes | `helpers/http_client.py` (timeout por perfil, `get_with_retry`) ya lo usa SERCOP, y `TtlCache(persist=...)` guarda en `data/cache/` y sobrevive reinicios (`ECUADOR_MCP_DISK_CACHE=0` lo desactiva). Falta migrar los demás clientes con `httpx` directo (26 archivos de `helpers/` al 2026-11-28), fuente por fuente → MCP_ARCHITECTURE.md § Fase 7 |
| Manejo geoespacial | Parcial | `get_capa_geo_datos` agrupa, suma, filtra por zona y devuelve GeoJSON (`geometria`) en las fuentes ArcGIS. Falta: recortar las figuras a la zona y las figuras de inamhi, mag e igm |
| Type-checking en CI | Parcial | mypy corre en CI desde 2026-12-25. Quedan 34 módulos exentos en `pyproject.toml` (anotaciones más estrechas que el código); sacarlos uno por uno |

---

## Descartado

Bloqueos reales confirmados en vivo, o decisiones explícitas de no construir — no falta de esfuerzo.

| Fuente | Por qué |
|---|---|
| Ministerio de Ambiente y Energía — IDE ambiental (`ide.ambiente.gob.ec:8080`) | Deprecado 2026-12-14: el puerto 8080 no completa el handshake TCP desde ningún origen probado (Quito, Oracle Bogotá, Render, Azure Chile, Google Santiago), así que `search_capas_geo` y `get_capa_geo_datos` ya no aceptan `fuente="maate"`. Reconsiderar si el ministerio publica un GeoServer nuevo → RESEARCH.md § Cuadragésima quinta pasada |
| `sisdatbi.arconel.gob.ec` | Bloqueo geográfico confirmado con VPN; app PHP con login obligatorio, sin contenido de invitado → RESEARCH.md § Decimoquinta pasada |
| CELEC EP (transparencia/rendición de cuentas) | Contenido real solo LOTAIP genérico por unidad de negocio, no dato sectorial; tampoco hay publicación recurrente de niveles de embalse. Excepción: su servidor ArcGIS sí tiene datos (ver Pendiente, ARCONEL ArcGIS) → RESEARCH.md § Decimoquinta y Trigésimo quinta pasada |
| OLADE sieLAC | API solo con usuario y contraseña enviados por correo, sin registro autoservicio; términos restringen el uso. Reconsiderar si se piden credenciales → RESEARCH.md § Trigésimo quinta pasada |
| COES (Perú) — interconexión Zorritos-Machala | Endpoint vivo pero devuelve tablas vacías o 500 en todo rango probado → RESEARCH.md § Trigésimo quinta pasada |
| CENACE — despacho diario / costos marginales | Solo 5 XLSX huérfanos de feb-mar 2024, sin serie; nada público de posdespacho, costos marginales ni pronóstico → RESEARCH.md § Trigésimo quinta pasada |
| `.rar` | Riesgo de subprocess/CVE — decidido explícitamente en contra |
| SIPA/MAG — precios mayoristas como fuente de alta frecuencia | Solo boletines PDF mensuales y un documento regulatorio de piso/techo sin historia; app móvil "cgsin.precios" sin explorar → RESEARCH.md § Duodécima pasada |
| BCE — prueba de completitud y frescura programada | Requiere scheduler con almacenamiento persistente de snapshots; Daniel decidió no construir esa infraestructura (la comparación bajo demanda ya existe vía `audit_bce_catalog`) |
| BCEData — detección de cambios de revisión | El endpoint no expone ningún marcador de revisión/versión (`ETag`/`Last-Modified` ausentes); solo quedaría la comparación por contenido bajo demanda, ya cubierta por `audit_bce_catalog`. Fuera de alcance por decisión de Daniel (2026-09-09) → RESEARCH.md § Duodécima pasada |
| BCEData ↔ IEM — revisar manualmente los ~75 candidatos restantes | De 77 candidatos que `compare_bce_sources` señala, solo 2 se confirmaron con datos en vivo y 3 de los primeros 5 revisados resultaron falsos positivos. Daniel decidió no seguir a mano (2026-09-09); la cola queda expuesta tal cual en `compare_bce_sources`, sin tratarla como duplicado confirmado → RESEARCH.md § Decimotercera pasada |
| IEM — hashing masivo del histórico completo | La infraestructura existe (`scripts/audit_bce_iem.py --hash-xlsx`), pero hashear las ~17.000-18.000 URLs únicas de los 367 boletines serían varias horas de carga contra el servidor del BCE sin que nada del proyecto dependa del manifiesto. Daniel decidió no ejecutarla (2026-09-09) |
| Micrositio de Interior (`cifras.ministeriodelinterior.gob.ec`) | WAF Incapsula |
| Aduana/SENAE — comercio exterior | No publicado en portal abierto, solo por oficio (FEDEXPOR cubre el hueco, ver gremios privados) |
| Fiscalía General del Estado | Sin dataset agregado propio; sus herramientas de consulta son caso-por-caso |
| Supercías — Valores y Seguros | Login-gated casi por completo; un solo PDF estático encontrado |
| SERCOP — catálogo/órdenes de compra | CAPTCHA |
| IG-EPN — `descarga-de-datos` | Cuenta obligatoria |
| Superbancos — Catastro de Compañías | Login obligatorio (app JSF aparte) |
| Superbancos — Balances Generales y Patrimonio Técnico | Los tres formularios PrimeFaces (`bsf.jsf`, `bss.jsf`, `efpt.jsf`) exigen reCAPTCHA v2 para descargar (verificado 2026-11-04); no se automatiza, igual que SERCOP → RESEARCH.md § Trigésimo séptima pasada |
| SRI Saiku (OLAP) | Tools removidas 2026-09-05 (`srienlinea.sri.gob.ec` inalcanzable). El servicio volvió a responder (verificado 2026-10-18), pero se decidió no reconstruirlas: lo que aportarían ya está cubierto, con más historia, por `search_archivos(fuente="sri_recaudacion")` y los 127 datasets del SRI en CKAN; solo `D101` (balance y resultados de sociedades) y `D103` (retenciones) son exclusivos del cubo, y no compensan un Saiku 2.6 sin contrato ni documentación, detrás de un WAF. Revisar solo si ese hueco pesa → RESEARCH.md § SRI Saiku re-verificado |
| Contrato de respuesta — lista blanca de campos por familia | Fuera a propósito (2026-11-07): el contrato de respuesta ya está hecho (ver Hecho, Calidad) y la lista blanca de campos por familia no se construye → MCP_ARCHITECTURE.md § Fase 6 |
| Registro Oficial (gaceta oficial) | Fuera de alcance (decidido 2026-11-07): normativa, no datos estadísticos; Daniel lo dejó fuera del proyecto. Lo técnico (listado por `admin-ajax.php`, PDFs públicos en `esacc.corteconstitucional.gob.ec`) queda anotado por si cambia la decisión → RESEARCH.md § Trigésimo séptima pasada |
| Enterprise Surveys (Banco Mundial) | Verificado 2026-11-07, bajo valor: alcanzable con el cliente WDI, pero actualizada por última vez en 2022 y solo con la ronda 2017 de Ecuador → RESEARCH.md § Trigésimo octava pasada |
| BDE, PRO ECUADOR, SCPM | Verificado 2026-11-07, no construible hoy: BDE detrás de Imperva/Incapsula; PRO ECUADOR sin series (estudios e imágenes); SCPM con DNS público apuntando a localhost. Las cuentas provinciales y cantonales del BCE ya están en `search_bce_paginas` → RESEARCH.md § Trigésimo octava pasada |
| CORDES | Bajo valor confirmado: think tank privado que publica libros y PDFs, sin base de datos pública ni API tras verificar en vivo → RESEARCH.md § Fuentes externas de sociedad civil, § Vigésimo cuarta pasada |
| Nowcast / Encuesta de Expertos | Valor cuestionado: el BCE solo publica PIB trimestral con ~3 meses de rezago y no tiene un nowcast oficial en vivo; lo más cercano a una encuesta de expectativas es el EMOE, ya cubierto vía `search_bce_paginas` → RESEARCH.md § Vigésimo cuarta pasada |
| Prensa | Bajo valor confirmado: Fundamedios publica informes narrativos en PDF, no datasets estructurados (encaja mejor con `read_pdf` puntual); SECOM no publica datos → RESEARCH.md § Prensa, § Vigésimo cuarta pasada |
| Vivienda MIDUVI | Verificado 2026-11-07, sin datos nuevos: la vivienda pasó al MIT y su API pide token; el CKAN `miduvi` (5 paquetes Casa para Todos, congelado desde 2021-12) ya es alcanzable con los tools CKAN → RESEARCH.md § Trigésimo novena pasada, § Vivienda (MIDUVI) |
| Judicatura — medidas de protección y causas | Bloqueado: `medidasdeproteccion.html` enlaza un Power BI de otro tenant cuya llave no resuelve (401); `causas.html` es un stub vacío → RESEARCH.md § Judicatura Power BI |
| SENESCYT — registro de títulos | Captcha, no automatizable por política → RESEARCH.md § SENESCYT, § Vigésimo cuarta pasada |
| CEPAL — geoportal del Censo Ecuador | Bajo valor: 9 capas reales vía API, pero derivadas del Clasificador Geográfico del INEC (fuente primaria) → RESEARCH.md § CEPAL |
| Power BI de pérdidas de ARCONEL | Bajo valor: embed público con esquema accesible, pero duplica las capas ArcGIS de balance y `reportes.arconel.gob.ec` → RESEARCH.md § Trigésimo quinta pasada |

---

## Arquitectura

Cada fuente sigue el mismo patrón de 3 piezas, documentado en
[CONTRIBUTING.md](../CONTRIBUTING.md):

```
helpers/<source>_client.py   # cliente HTTP + parseo
tools/<name>.py               # tool(s) MCP, registrados en tools/__init__.py
tests/test_<name>_client.py   # mocks con pytest-httpx
```

Cacheo TTL por fuente vía `helpers/cache.py`; nunca confiar en el `format`
declarado por CKAN antes que la extensión de la URL (ver CONTRIBUTING.md,
"Convenciones"). El diagnóstico y diseño propuesto para simplificar la
superficie pública de tools vive en
[MCP_ARCHITECTURE.md](MCP_ARCHITECTURE.md).

## Agregar una fuente nueva

Seguir el patrón de arquitectura de arriba: un `helpers/<source>_client.py`
nuevo más su `tools/*.py`, registrados en `tools/__init__.py`. Antes de
construir, investigar en vivo (no solo leer el HTML) y dejar el hallazgo —
cifras verificadas, bugs encontrados, dead ends — documentado en
[RESEARCH.md](RESEARCH.md); la fila correspondiente en este roadmap se
agrega o mueve de Pendiente a Hecho una vez que el tool está construido y
verificado.
