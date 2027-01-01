# Catálogo de fuentes y tools

Generado por `scripts/generate_catalog.py` desde `resources/catalog.py` y las
descripciones de `tools/*.py`; no editar a mano.

82 fuentes, 109 tools públicas.

## Datos Abiertos CKAN

- Id: `ckan`
- Base: https://www.datosabiertos.gob.ec/

- `search_datasets`: Search CKAN open-data datasets (national portal by default; see source). Use sort="recent" without a query to browse new or updated datasets. Next: list_dataset_resources. For trámites, regulations or contracts use search_ecuador.
- `get_dataset_info`: Metadata for one CKAN dataset: description, organization, tags, dates, license, update frequency and the publisher's source URL. Take dataset_id from search_datasets; next list_dataset_resources for its files.
- `list_dataset_resources`: Files (resources) in a CKAN dataset with format, size, URL and dates, flagging name groups that look like periodic series. Next: preview_resource_data or query_resource_data.
- `get_resource_info`: Metadata for one CKAN resource (file): format, size, MIME type, download URL and parent dataset. Take resource_id from list_dataset_resources; then preview_resource_data or query_resource_data for its contents.
- `preview_resource_data`: First rows of a CKAN resource as a table: CSV/TSV, JSON/GeoJSON, XLS/XLSX/XLSB, ODS, and ZIP/tar.gz wrapping a CSV. Max 5 MB; for DataStore resources prefer query_resource_data.
- `download_resource`: Raw bytes of a CKAN resource, base64-encoded, for formats the preview can't parse. Max 5 MB. Use format="json"; text only confirms the download.
- `query_resource_data`: Query a tabular CKAN resource through the DataStore without downloading it: full-text query, exact filters (filters_json), sort and pagination.
- `detect_series_pattern`: Tell whether a dataset's periodic files are cumulative (newest file suffices) or incremental (combine all) by comparing period values in the two newest files. Heuristic over up to 500 rows each.
- `read_pdf`: Extract text from a PDF at a direct URL (max 50 MB, 20 pages per call; pages selects a range), or pass query to find the pages where a text appears; member reads a PDF inside a ZIP; layout keeps table columns. No OCR: scanned PDFs come back empty.
- `search_organizations`: Search the institutions publishing on a CKAN portal (98+ on the national one: INEC, SRI, MSP, BCE...). Returns the slugs get_organization_info takes; to find datasets by topic use search_datasets.
- `get_organization_info`: One CKAN organization and its datasets, the way to browse a large publisher (e.g. sri-servicio-de-rentas-internas). Take the slug from search_organizations; query filters dataset titles. To search by topic across publishers use search_datasets.
- `list_categories`: Thematic categories of a CKAN portal with dataset counts; pass a name as search_datasets' category.
- `get_category_info`: Details and sample datasets for one CKAN thematic category (name from list_categories).

## Cuenca en Datos (portal municipal CKAN, independiente del nacional)

- Id: `cuenca`
- Base: https://cuencaendatos.cuenca.gob.ec/

- `search_datasets`: Search CKAN open-data datasets (national portal by default; see source). Use sort="recent" without a query to browse new or updated datasets. Next: list_dataset_resources. For trámites, regulations or contracts use search_ecuador.
- `get_dataset_info`: Metadata for one CKAN dataset: description, organization, tags, dates, license, update frequency and the publisher's source URL. Take dataset_id from search_datasets; next list_dataset_resources for its files.
- `list_dataset_resources`: Files (resources) in a CKAN dataset with format, size, URL and dates, flagging name groups that look like periodic series. Next: preview_resource_data or query_resource_data.
- `get_resource_info`: Metadata for one CKAN resource (file): format, size, MIME type, download URL and parent dataset. Take resource_id from list_dataset_resources; then preview_resource_data or query_resource_data for its contents.
- `preview_resource_data`: First rows of a CKAN resource as a table: CSV/TSV, JSON/GeoJSON, XLS/XLSX/XLSB, ODS, and ZIP/tar.gz wrapping a CSV. Max 5 MB; for DataStore resources prefer query_resource_data.
- `download_resource`: Raw bytes of a CKAN resource, base64-encoded, for formats the preview can't parse. Max 5 MB. Use format="json"; text only confirms the download.
- `query_resource_data`: Query a tabular CKAN resource through the DataStore without downloading it: full-text query, exact filters (filters_json), sort and pagination.
- `detect_series_pattern`: Tell whether a dataset's periodic files are cumulative (newest file suffices) or incremental (combine all) by comparing period values in the two newest files. Heuristic over up to 500 rows each.
- `read_pdf`: Extract text from a PDF at a direct URL (max 50 MB, 20 pages per call; pages selects a range), or pass query to find the pages where a text appears; member reads a PDF inside a ZIP; layout keeps table columns. No OCR: scanned PDFs come back empty.
- `search_organizations`: Search the institutions publishing on a CKAN portal (98+ on the national one: INEC, SRI, MSP, BCE...). Returns the slugs get_organization_info takes; to find datasets by topic use search_datasets.
- `get_organization_info`: One CKAN organization and its datasets, the way to browse a large publisher (e.g. sri-servicio-de-rentas-internas). Take the slug from search_organizations; query filters dataset titles. To search by topic across publishers use search_datasets.
- `list_categories`: Thematic categories of a CKAN portal with dataset counts; pass a name as search_datasets' category.
- `get_category_info`: Details and sample datasets for one CKAN thematic category (name from list_categories).

## Data Mashca (portal municipal CKAN de Latacunga, independiente del nacional)

- Id: `latacunga`
- Base: https://datosabiertos.latacunga.gob.ec/

- `search_datasets`: Search CKAN open-data datasets (national portal by default; see source). Use sort="recent" without a query to browse new or updated datasets. Next: list_dataset_resources. For trámites, regulations or contracts use search_ecuador.
- `get_dataset_info`: Metadata for one CKAN dataset: description, organization, tags, dates, license, update frequency and the publisher's source URL. Take dataset_id from search_datasets; next list_dataset_resources for its files.
- `list_dataset_resources`: Files (resources) in a CKAN dataset with format, size, URL and dates, flagging name groups that look like periodic series. Next: preview_resource_data or query_resource_data.
- `get_resource_info`: Metadata for one CKAN resource (file): format, size, MIME type, download URL and parent dataset. Take resource_id from list_dataset_resources; then preview_resource_data or query_resource_data for its contents.
- `preview_resource_data`: First rows of a CKAN resource as a table: CSV/TSV, JSON/GeoJSON, XLS/XLSX/XLSB, ODS, and ZIP/tar.gz wrapping a CSV. Max 5 MB; for DataStore resources prefer query_resource_data.
- `download_resource`: Raw bytes of a CKAN resource, base64-encoded, for formats the preview can't parse. Max 5 MB. Use format="json"; text only confirms the download.
- `query_resource_data`: Query a tabular CKAN resource through the DataStore without downloading it: full-text query, exact filters (filters_json), sort and pagination.
- `detect_series_pattern`: Tell whether a dataset's periodic files are cumulative (newest file suffices) or incremental (combine all) by comparing period values in the two newest files. Heuristic over up to 500 rows each.
- `read_pdf`: Extract text from a PDF at a direct URL (max 50 MB, 20 pages per call; pages selects a range), or pass query to find the pages where a text appears; member reads a PDF inside a ZIP; layout keeps table columns. No OCR: scanned PDFs come back empty.
- `search_organizations`: Search the institutions publishing on a CKAN portal (98+ on the national one: INEC, SRI, MSP, BCE...). Returns the slugs get_organization_info takes; to find datasets by topic use search_datasets.
- `get_organization_info`: One CKAN organization and its datasets, the way to browse a large publisher (e.g. sri-servicio-de-rentas-internas). Take the slug from search_organizations; query filters dataset titles. To search by topic across publishers use search_datasets.
- `list_categories`: Thematic categories of a CKAN portal with dataset counts; pass a name as search_datasets' category.
- `get_category_info`: Details and sample datasets for one CKAN thematic category (name from list_categories).

## SRI: datasets fuera de CKAN, RUC y estadísticas de recaudación

- Id: `sri`
- Base: https://www.sri.gob.ec/datasets

- `search_archivos`: File links from one institution's catalog, filtered by text: SRI, MEF, SENAE, Census, MINEDEC, SENESCYT, MSP, CNIG, Trabajo, ARCOTEL and BCE, Turismo, FEDEXPOR, AEADE, ARCOTEL series, MSP prices and open data, MIT roads, SNI evaluations, SNAI prisons, SDGs, ARCA, MEF public debt, Quito (IIC, Quito Cómo Vamos, EPMMOP, EEQ). Links, not contents.
- `get_sri_ruc_info`: Public SRI record for one 13-digit RUC: name, status, type, activity, dates and registered establishments. No tax amounts.
- `get_ficha_ruc`: One 13-digit RUC across sources in a single call: SRI record, Supercías registry and latest balance sheets. Each section reports its own status, so one source being down does not hide the others.
- `search_sri_ruc`: Find SRI taxpayers by partial razón social or trade name (min 4 characters) when the RUC is unknown. SRI caps results at 100.

## ARCSA Base de Registros Emitidos (registro sanitario vigente)

- Id: `arcsa`
- Base: https://www.controlsanitario.gob.ec/base-de-datos/

- `list_archivo_secciones`: List the sections of one institution's document archive (ARCSA, Superbancos, SEPS, INEVAL, SGR, Educación Superior, SIPA, Petroecuador, Energy Ministry, CNE, BVG, BVQ, CENACE, ARCONEL, EEASA). Next: get_archivo_seccion(fuente, seccion).
- `get_archivo_seccion`: List the downloadable files (title, URL, format) in one section from list_archivo_secciones. Returns links, not file contents; download large files directly (preview/download tools cap at 5 MB).

## gob.ec trámites / instituciones / regulaciones

- Id: `gobec`
- Base: https://www.gob.ec/api/v1/

- `search_tramites`: Search gob.ec government procedures (trámites). Pass institution_id (SRI=8, IESS=163, Registro Civil=23, ANT=48, Cancillería=6; others via list_instituciones) for relevant results.
- `get_tramite_info`: One gob.ec trámite's requirements, beneficiaries, cost and responsible institution (tramite_id from search_tramites).
- `get_tramite_estadisticas`: Monthly attentions (people served) and complaints for one gob.ec trámite, from 2019 or later depending on the trámite. Take tramite_id from search_tramites; for requirements and cost use get_tramite_info.
- `search_regulaciones`: Search or list regulations published on gob.ec, with Registro Oficial references when available.
- `get_regulacion_info`: One gob.ec regulation's type, Registro Oficial reference, description and PDF link. Take regulacion_id from search_regulaciones; read the PDF's text with read_pdf.
- `list_instituciones`: List or search public institutions registered on gob.ec, with their IDs.
- `get_institucion_info`: One gob.ec institution's acronym, sector, description and websites. Take institucion_id from list_instituciones (SRI=8, IESS=163, Registro Civil=23); for its procedures use search_tramites.

## SERCOP Contrataciones Abiertas OCDS

- Id: `sercop`
- Base: https://datosabiertos.compraspublicas.gob.ec/PLATAFORMA/

- `search_contratos`: Search SERCOP public procurement (OCDS) by keyword (min 3 characters), year, buyer or supplier.
- `get_contrato_info`: Full OCDS record of one SERCOP procurement process (ocid from search_contratos): buyer, tender, awards, contracts.
- `get_resumen_compras`: Summarize one buyer's SERCOP procurement in a year: process count, total amount, by type and month, top suppliers and largest processes. Reads up to 300 processes, or a prebuilt yearly file if installed; says when partial.

## SGR Gestión de Riesgos (COE + SAT)

- Id: `sgr`
- Base: https://sgrportal.gestionderiesgos.gob.ec/server/rest/services

- `search_eventos_riesgo`: Current and recent SGR (Gestión de Riesgos) risk events from the live COE feed: landslides, floods, structural damage, with location, status and impacts. No history; for past event dossiers use search_sgr_sitreps.
- `list_sat_tsunami`: SGR tsunami early-warning (SAT) stations with codes and coordinates: a static station list, not alerts. For recent seismic events use search_sismos.

## SGR Gestión de Riesgos (SITREP de eventos adversos y Biblioteca)

- Id: `sgr-publicaciones`
- Base: https://www.gestionderiesgos.gob.ec/

- `search_sgr_sitreps`: SGR's archive of ~57 adverse-event dossiers 2016-2026 (earthquakes, rainy and fire seasons, volcanic activity) with status. Next: get_sgr_sitrep_archivos(evento_url) for the SITREP PDFs.
- `get_sgr_sitrep_archivos`: SITREP PDF links (national, provincial, cantonal) for one SGR event page from search_sgr_sitreps. Returns links, not contents.
- `list_archivo_secciones`: List the sections of one institution's document archive (ARCSA, Superbancos, SEPS, INEVAL, SGR, Educación Superior, SIPA, Petroecuador, Energy Ministry, CNE, BVG, BVQ, CENACE, ARCONEL, EEASA). Next: get_archivo_seccion(fuente, seccion).
- `get_archivo_seccion`: List the downloadable files (title, URL, format) in one section from list_archivo_secciones. Returns links, not file contents; download large files directly (preview/download tools cap at 5 MB).

## INAMHI (geoportal hidrometeorológico, capas WMS/WFS)

- Id: `inamhi`
- Base: https://geoservicios.inamhi.gob.ec/geoserver

- `search_capas_geo`: Search layers of a geoportal: inamhi (rainfall, watersheds), mag (agro zoning, rural cadastre), igm (base cartography 1:1M to 1:25k), arconel (energy balance, billing, plants, grid), celec (plants, transmission), msp (health facilities, indicators), or a city: guayaquil, quito, ambato, riobamba (land use, hazards).
- `get_capa_geo_datos`: Attributes of a layer from search_capas_geo. GeoServer (inamhi, mag, igm): a sample of up to 20 features. ArcGIS (the rest): up to 500 rows with a SQL filtro and offset, or server-side sums by group (sumar, agrupar), or shapes as GeoJSON (geometria). zona keeps only a box or a radius around a point.

## IGM (cartografía oficial: 737 capas WFS a 1:1M, 1:50.000 y 1:25.000)

- Id: `igm`
- Base: https://www.geoportaligm.gob.ec

- `search_capas_geo`: Search layers of a geoportal: inamhi (rainfall, watersheds), mag (agro zoning, rural cadastre), igm (base cartography 1:1M to 1:25k), arconel (energy balance, billing, plants, grid), celec (plants, transmission), msp (health facilities, indicators), or a city: guayaquil, quito, ambato, riobamba (land use, hazards).
- `get_capa_geo_datos`: Attributes of a layer from search_capas_geo. GeoServer (inamhi, mag, igm): a sample of up to 20 features. ArcGIS (the rest): up to 500 rows with a SQL filtro and offset, or server-side sums by group (sumar, agrupar), or shapes as GeoJSON (geometria). zona keeps only a box or a radius around a point.

## Turismo (Boletín de Cifras del Sector Turismo, Ministerio de Producción)

- Id: `turismo`
- Base: https://www.produccion.gob.ec/boletin-de-cifras-sector-turismo/

- `search_archivos`: File links from one institution's catalog, filtered by text: SRI, MEF, SENAE, Census, MINEDEC, SENESCYT, MSP, CNIG, Trabajo, ARCOTEL and BCE, Turismo, FEDEXPOR, AEADE, ARCOTEL series, MSP prices and open data, MIT roads, SNI evaluations, SNAI prisons, SDGs, ARCA, MEF public debt, Quito (IIC, Quito Cómo Vamos, EPMMOP, EEQ). Links, not contents.

## SNI (Banco de evaluaciones de intervenciones públicas: 108 informes 2011-2026)

- Id: `sni_evaluaciones`
- Base: https://www.sni.gob.ec/informacion-para-la-planificacion/informacion-estadistica/banco-de-evaluaciones/

- `search_archivos`: File links from one institution's catalog, filtered by text: SRI, MEF, SENAE, Census, MINEDEC, SENESCYT, MSP, CNIG, Trabajo, ARCOTEL and BCE, Turismo, FEDEXPOR, AEADE, ARCOTEL series, MSP prices and open data, MIT roads, SNI evaluations, SNAI prisons, SDGs, ARCA, MEF public debt, Quito (IIC, Quito Cómo Vamos, EPMMOP, EEQ). Links, not contents.

## SNI (visor de indicadores del Plan Nacional de Desarrollo 2024-2025)

- Id: `sni_pnd`
- Base: https://www.sni.gob.ec/visor-de-indicadores-del-plan-nacional-de-desarrollo/

- `query_sut_indicador`: Live query of one SUT, Judicatura, CFN, IESS (monthly affiliates) or PND (development plan) dashboard's data model (fuente): choose campos, optional equality filtros (plain columns only) and a row limite. Take the indicador from list_catalogo(fuente) and its valid campos from get_sut_indicador_schema.
- `get_sut_indicador_schema`: Queryable fields of one SUT, Judicatura, CFN, IESS or PND dashboard (fuente): columns, measures ([medida]/[suma]/[promedio]) and date levels, for query_sut_indicador.
- `list_catalogo`: List one source's catalog, the step before its get tool: arconel (get_arconel_reporte), bce_diarios (get_bce_indicador_diario), contraloria (get_contraloria_informe), iess (get_iess_archivos; its monthly affiliates dashboards use the next pair), sut, judicatura, cfn and pnd (get_sut_indicador_schema, query_sut_indicador with the same fuente).

## ODS Ecuador (informes, revisiones locales y alineación PND-ODS)

- Id: `ods_ecuador`
- Base: https://www.odsecuador.ec/

- `search_archivos`: File links from one institution's catalog, filtered by text: SRI, MEF, SENAE, Census, MINEDEC, SENESCYT, MSP, CNIG, Trabajo, ARCOTEL and BCE, Turismo, FEDEXPOR, AEADE, ARCOTEL series, MSP prices and open data, MIT roads, SNI evaluations, SNAI prisons, SDGs, ARCA, MEF public debt, Quito (IIC, Quito Cómo Vamos, EPMMOP, EEQ). Links, not contents.
- `query_sut_indicador`: Live query of one SUT, Judicatura, CFN, IESS (monthly affiliates) or PND (development plan) dashboard's data model (fuente): choose campos, optional equality filtros (plain columns only) and a row limite. Take the indicador from list_catalogo(fuente) and its valid campos from get_sut_indicador_schema.

## ARCA (boletines estadísticos de agua potable y saneamiento)

- Id: `arca`
- Base: https://www.regulacionagua.gob.ec/

- `search_archivos`: File links from one institution's catalog, filtered by text: SRI, MEF, SENAE, Census, MINEDEC, SENESCYT, MSP, CNIG, Trabajo, ARCOTEL and BCE, Turismo, FEDEXPOR, AEADE, ARCOTEL series, MSP prices and open data, MIT roads, SNI evaluations, SNAI prisons, SDGs, ARCA, MEF public debt, Quito (IIC, Quito Cómo Vamos, EPMMOP, EEQ). Links, not contents.

## DGAC / AIS Ecuador (AIP de aeródromos, METAR, NOTAM, SIGMET)

- Id: `aviacion`
- Base: https://www.ais.aviacioncivil.gob.ec/

- `list_aip_aerodromos`: ICAO codes and names of aerodromes/helipads with a published AIP AD 2 page (DGAC eAIP). Next: get_aip_aerodromo.
- `get_aip_aerodromo`: Full published AIP AD 2 data sheet for one aerodrome (ICAO code): coordinates, runways, hours, services, frequencies, procedures.
- `get_aviso_aeronautico`: Live aeronautical notices from DGAC/AIS: metar (latest weather reports) or notam (active notices) for an aerodrome ICAO code, e.g. SEQM; sigmet (active SIGMETs for the whole FIR, no code needed). Raw ICAO text.

## Instituto Geofísico EPN (catálogo sísmico + informes sísmicos/volcánicos)

- Id: `igepn`
- Base: https://www.igepn.edu.ec/portal/eventos/www/

- `search_sismos`: Earthquakes in Ecuador: magnitude, depth, coordinates, time and place. fuente='igepn' (default) is the official feed, about the last month; fuente='usgs' goes back to 1900, e.g. the largest of a year with desde, hasta and orden='magnitud'.
- `search_informes_igepn`: Search IG-EPN's PDF report archive: seismic bulletins and volcanic alerts/reports, by year and group. Next: get_informe_igepn to read one. For raw earthquake data use search_sismos.
- `get_informe_igepn`: Download and extract the text of one IG-EPN report from search_informes_igepn, re-located by exact nombre, grupo and anio (plus volcan when names repeat). pages limits the range (max 20/call).

## USGS (catálogo sísmico histórico, desde 1900)

- Id: `usgs`
- Base: https://earthquake.usgs.gov/fdsnws/event/1/

- `search_sismos`: Earthquakes in Ecuador: magnitude, depth, coordinates, time and place. fuente='igepn' (default) is the official feed, about the last month; fuente='usgs' goes back to 1900, e.g. the largest of a year with desde, hasta and orden='magnitud'.

## DPA provincias, cantones y parroquias (referencia offline INEC)

- Id: `geo`

- `lookup_ubicacion`: Look up Ecuador's provinces, cantons and parroquias (rural and urban) with INEC codes, region and population. For parroquias, filter by canton and/or provincia.
- `get_ficha_canton`: One canton across sources in a single call: population (2022 census), formal jobs (IESS), SRI taxes, homicides, robbery complaints, climate and night lights, each with its period and source. anio_mensual adds monthly night lights; parroquia gives a parish's estimated night lights. Without canton, ranks cantons by night lights.

## ANDA / INEC (encuestas, censos y microdatos)

- Id: `anda`
- Base: https://anda.inec.gob.ec/anda5/

- `search_anda`: Search INEC's ANDA catalog of 437+ surveys and censuses; the broadest INEC index. Entries without microdata point to search_inec_estadisticas. Next: get_anda_survey_info.
- `get_anda_survey_info`: Full metadata for one ANDA survey (string idno from search_anda): scope, variables, microdata availability and access terms.
- `get_anda_materiales`: List downloadable related materials for one numeric INEC ANDA catalog ID, including aggregate-only studies such as IPC and canasta. Returns links, not parsed data. Discover the study with search_anda first.
- `download_anda_microdata`: Links to an ANDA survey's microdata, with tipo_acceso (directo, enlace_externo, registro, solicitud, ninguno); accepts ANDA's research-use terms. External links point to other INEC sites. Check get_anda_survey_info first.
- `get_estadistica_electrica`: ARCONEL's 2012-2024 electricity statistics by distributor and month: customers, losses, energy balance, billing, networks, generation (INEC ANDA). ANDA's 2013 and 2014 are the 2012 files; some others are damaged or incomplete: read the ADVERTENCIA notes. Without `archivo`, lists them.

## Ecuador en Cifras / INEC (estadísticas publicadas)

- Id: `inec-estadisticas`
- Base: https://www.ecuadorencifras.gob.ec/

- `search_inec_estadisticas`: INEC's ~75 statistical topic pages on ecuadorencifras.gob.ec (IPC, ENEMDU, pobreza, comercio exterior...), where published aggregate series live. Next: get_inec_estadistica_files.
- `get_inec_estadistica_files`: File links (bulletins, methodology, historical series) on one INEC topic page from search_inec_estadisticas. For a ZIP, next: list_zip_contents, then read_zip_member.
- `search_inec_publicaciones`: Every INEC post on Ecuador en Cifras; posts matching the whole query come first, latest update on top. Use for the latest release of an operation (topic pages can go stale). Next: get_inec_publicacion_archivos.
- `get_inec_publicacion_archivos`: File links (PDF/XLSX/CSV/ZIP) in one INEC publication (id or URL from search_inec_publicaciones). For a ZIP, next: list_zip_contents, then read_zip_member.
- `ipc_ponderaciones`: Ecuador's CPI (IPC, INEC) basket by CCIF division or group: official weight, latest index and 12-month change, national or for 9 cities. Its codes are what ipc_indice_personal takes.
- `ipc_indice_personal`: Personal inflation in Ecuador: price change of a person's own spending by CPI category, beside INEC's official rate, with what each category adds. An estimate, not an official statistic. Codes from ipc_ponderaciones; the official CPI alone is in search_inec_publicaciones.
- `ipc_valores_reales`: Real values: dollar amounts of Ecuador (wages, sales, tax revenue) from several periods in constant dollars of one, with INEC's CPI, and the change before and after inflation. Get the amounts from their own tool first.

## Siniestros de tránsito (registros de la ANT, vía INEC y CKAN)

- Id: `ant-siniestros`
- Base: https://www.ecuadorencifras.gob.ec/

- `search_siniestros_ant`: Find Ecuador road-crash (siniestros de tránsito) data from ANT records: INEC quarterly/annual releases with XLSX/CSV microdata plus CKAN datasets (SPPAT deaths, ANT). ant.gob.ec is unreachable.

## BIINEC / INEC (lista curada de registros)

- Id: `inec-biinec`
- Base: https://aplicaciones3.ecuadorencifras.gob.ec/BIINEC-war/

- `search_biinec_extras`: Small curated list of INEC environmental modules missing from ANDA (health facility waste, household practices), with the Ecuador en Cifras post of each year. Not a live BIINEC search. Next: get_inec_publicacion_archivos.

## Censo Ecuador 2022 / INEC (microdatos completos y tabulados de resultados)

- Id: `inec-censo`
- Base: https://www.censoecuador.gob.ec/

- `search_archivos`: File links from one institution's catalog, filtered by text: SRI, MEF, SENAE, Census, MINEDEC, SENESCYT, MSP, CNIG, Trabajo, ARCOTEL and BCE, Turismo, FEDEXPOR, AEADE, ARCOTEL series, MSP prices and open data, MIT roads, SNI evaluations, SNAI prisons, SDGs, ARCA, MEF public debt, Quito (IIC, Quito Cómo Vamos, EPMMOP, EEQ). Links, not contents.

## Banco Central del Ecuador (BCEData, Información Estadística Mensual, indicadores diarios en línea y remesas de trabajadores)

- Id: `bce`
- Base: https://contenido.bce.fin.ec/

- `search_indicadores_bce`: Search BCEData indicator groups (monetary, fiscal, external, real sector), matching series names too. Not CPI or poverty (INEC). First call after 24h can take 10-15 s. Next: get_indicador_bce.
- `get_indicador_bce`: Time series of one BCEData group (id_grupo from search_indicadores_bce), with optional YYYY-MM range, frequency and unit.
- `get_salario_basico`: Ecuador's national minimum wage (salario básico unificado, SBU) in USD per month, by year since 2005, with the month it took effect and a source link. For minimum wages by sector: search_archivos(fuente='salarios').
- `audit_bce_catalog`: Operator tool: audit BCEData catalog coverage (groups, series, failures); optionally save a snapshot, compare with the last one or probe values. Writes local files.
- `compare_bce_sources`: Operator tool: candidate equivalences between BCEData series and IEM tables by label. Candidates only; confirm definitions before combining. Can save a review file.
- `search_bce_iem`: Search the Excel tables of BCE's monthly IEM bulletin (trade by country, debt, fiscal, oil, GDP detail). historico=true searches past bulletins. Next: get_bce_iem_table.
- `get_bce_iem_table`: One IEM XLSX table (table_id from search_bce_iem): date-filterable series for the standard layout, a faithful preview otherwise. boletin_numero selects a past bulletin.
- `search_bce_paginas`: BCE publication pages with file archives: indices (sector bulletins, yearbook, price and confidence indices, FX, balance of payments), cuentas_nacionales (annual, quarterly, regional accounts, input-output, IMAEC) or series (whole series in Excel: debt, foreign investment, reserves, loans by bank, oil). Next: get_bce_pagina_archivos(pagina_id).
- `get_bce_pagina_archivos`: Files of one BCE publication page (pagina_id from search_bce_paginas): title, URL and format; indices most recent first, the others in page order. anio filters the indices catalog by year.
- `list_catalogo`: List one source's catalog, the step before its get tool: arconel (get_arconel_reporte), bce_diarios (get_bce_indicador_diario), contraloria (get_contraloria_informe), iess (get_iess_archivos; its monthly affiliates dashboards use the next pair), sut, judicatura, cfn and pnd (get_sut_indicador_schema, query_sut_indicador with the same fuente).
- `get_bce_indicador_diario`: One BCE daily/monthly indicator (archivo and codigo from list_catalogo(fuente='bce_diarios')): the last ultimos_n points or a date range, capped at 366 rows.
- `search_bce_calendario`: BCE's forward-looking statistical release calendar: dates, category, periodicity and reference period. solo_proximas=true keeps upcoming releases. Says when data will be published, not the data itself; for values use get_indicador_bce.

## SIPA / Ministerio de Agricultura (estadísticas agropecuarias)

- Id: `sipa`
- Base: https://sipa.agricultura.gob.ec/

- `list_archivo_secciones`: List the sections of one institution's document archive (ARCSA, Superbancos, SEPS, INEVAL, SGR, Educación Superior, SIPA, Petroecuador, Energy Ministry, CNE, BVG, BVQ, CENACE, ARCONEL, EEASA). Next: get_archivo_seccion(fuente, seccion).
- `get_archivo_seccion`: List the downloadable files (title, URL, format) in one section from list_archivo_secciones. Returns links, not file contents; download large files directly (preview/download tools cap at 5 MB).
- `get_sipa_resumen_indicadores`: Monthly PDF links of SIPA's (MAG) "Resumen de Indicadores" for one year, 2018 onward.
- `search_capas_geo`: Search layers of a geoportal: inamhi (rainfall, watersheds), mag (agro zoning, rural cadastre), igm (base cartography 1:1M to 1:25k), arconel (energy balance, billing, plants, grid), celec (plants, transmission), msp (health facilities, indicators), or a city: guayaquil, quito, ambato, riobamba (land use, hazards).
- `get_capa_geo_datos`: Attributes of a layer from search_capas_geo. GeoServer (inamhi, mag, igm): a sample of up to 20 features. ArcGIS (the rest): up to 500 rows with a SQL filtro and offset, or server-side sums by group (sumar, agrupar), or shapes as GeoJSON (geometria). zona keeps only a box or a radius around a point.

## EP Petroecuador (Cifras Institucionales y precios de combustibles en terminal desde 2018)

- Id: `petroecuador`
- Base: https://www.eppetroecuador.ec/

- `get_precios_combustibles`: Fuel prices at EP Petroecuador terminals by product and sector (gasoline, diesel, jet fuel, LPG...), with unit, IVA and validity dates. In force by default; anio/mes for the history since 2018. Not the pump price.
- `list_archivo_secciones`: List the sections of one institution's document archive (ARCSA, Superbancos, SEPS, INEVAL, SGR, Educación Superior, SIPA, Petroecuador, Energy Ministry, CNE, BVG, BVQ, CENACE, ARCONEL, EEASA). Next: get_archivo_seccion(fuente, seccion).
- `get_archivo_seccion`: List the downloadable files (title, URL, format) in one section from list_archivo_secciones. Returns links, not file contents; download large files directly (preview/download tools cap at 5 MB).
- `read_pdf`: Extract text from a PDF at a direct URL (max 50 MB, 20 pages per call; pages selects a range), or pass query to find the pages where a text appears; member reads a PDF inside a ZIP; layout keeps table columns. No OCR: scanned PDFs come back empty.

## Ministerio de Ambiente y Energía (estadística de hidrocarburos, minería y Balance Energético Nacional)

- Id: `energia`
- Base: https://www.ambienteyenergia.gob.ec/

- `list_archivo_secciones`: List the sections of one institution's document archive (ARCSA, Superbancos, SEPS, INEVAL, SGR, Educación Superior, SIPA, Petroecuador, Energy Ministry, CNE, BVG, BVQ, CENACE, ARCONEL, EEASA). Next: get_archivo_seccion(fuente, seccion).
- `get_archivo_seccion`: List the downloadable files (title, URL, format) in one section from list_archivo_secciones. Returns links, not file contents; download large files directly (preview/download tools cap at 5 MB).
- `read_pdf`: Extract text from a PDF at a direct URL (max 50 MB, 20 pages per call; pages selects a range), or pass query to find the pages where a text appears; member reads a PDF inside a ZIP; layout keeps table columns. No OCR: scanned PDFs come back empty.

## Bolsa de Valores de Guayaquil (estadísticas históricas)

- Id: `bvg`
- Base: https://www.bolsadevaloresguayaquil.com/

- `list_archivo_secciones`: List the sections of one institution's document archive (ARCSA, Superbancos, SEPS, INEVAL, SGR, Educación Superior, SIPA, Petroecuador, Energy Ministry, CNE, BVG, BVQ, CENACE, ARCONEL, EEASA). Next: get_archivo_seccion(fuente, seccion).
- `get_archivo_seccion`: List the downloadable files (title, URL, format) in one section from list_archivo_secciones. Returns links, not file contents; download large files directly (preview/download tools cap at 5 MB).

## Bolsa de Valores de Quito (estadísticas)

- Id: `bvq`
- Base: https://www.bolsadequito.com/index.php/estadisticas

- `list_archivo_secciones`: List the sections of one institution's document archive (ARCSA, Superbancos, SEPS, INEVAL, SGR, Educación Superior, SIPA, Petroecuador, Energy Ministry, CNE, BVG, BVQ, CENACE, ARCONEL, EEASA). Next: get_archivo_seccion(fuente, seccion).
- `get_archivo_seccion`: List the downloadable files (title, URL, format) in one section from list_archivo_secciones. Returns links, not file contents; download large files directly (preview/download tools cap at 5 MB).

## Contraloría General del Estado (informes de auditoría)

- Id: `contraloria`
- Base: https://www.contraloria.gob.ec/Portal/24287

- `list_catalogo`: List one source's catalog, the step before its get tool: arconel (get_arconel_reporte), bce_diarios (get_bce_indicador_diario), contraloria (get_contraloria_informe), iess (get_iess_archivos; its monthly affiliates dashboards use the next pair), sut, judicatura, cfn and pnd (get_sut_indicador_schema, query_sut_indicador with the same fuente).
- `get_contraloria_informe`: Rows of one Contraloría audit-reports CSV (one row per approved report), or metadata and a read_pdf pointer for an annual plan.

## Superintendencia de Compañías (directorio de compañías, auditores externos)

- Id: `supercias`
- Base: https://mercadodevalores.supercias.gob.ec/reportes/

- `search_companias`: Search Supercías' registry of 226k+ companies by name or RUC: legal status, incorporation, representative, capital, CIIU, address. The first call may ask you to retry in 1-2 min while the export downloads.
- `get_compania_info`: Supercías registry record for one company by RUC: status, incorporation, representative, capital, CIIU, address. No financials.
- `search_auditores`: Search Supercías' registry of 1,447 authorized external auditors by name or ID.
- `get_auditor_info`: One external auditor's authorization, nationality and contact details by RUC or cédula.

## Superintendencia de Compañías (ranking financiero, 2008 en adelante)

- Id: `supercias-financials`
- Base: https://appscvsmovil.supercias.gob.ec/ranking/

- `search_ranking`: Rank Supercías companies by financial indicators for one fiscal year (2008 to the latest year); descending=true for top-N by a column. With agrupar, totals and medians of a metric by year, CIIU, province or size instead of a company list.
- `get_financials`: One company's Supercías financial history (fiscal years 2008 to the latest): revenue, assets, equity, profit, employees and ratios. Takes expediente or RUC; anio or desde/hasta narrow the years.

## Superintendencia de Bancos (boletines financieros y de series, indicadores de solidez, volumen de crédito, CAPCOL, seguridad social, estudios)

- Id: `superbancos`
- Base: https://www.superbancos.gob.ec/estadisticas/portalestudios

- `list_archivo_secciones`: List the sections of one institution's document archive (ARCSA, Superbancos, SEPS, INEVAL, SGR, Educación Superior, SIPA, Petroecuador, Energy Ministry, CNE, BVG, BVQ, CENACE, ARCONEL, EEASA). Next: get_archivo_seccion(fuente, seccion).
- `get_archivo_seccion`: List the downloadable files (title, URL, format) in one section from list_archivo_secciones. Returns links, not file contents; download large files directly (preview/download tools cap at 5 MB).

## CENACE (snapshot en vivo de generación y demanda eléctrica, boletín mensual de transacciones y Biblioteca)

- Id: `cenace`
- Base: https://www.cenace.gob.ec/

- `get_cenace_tablero`: CENACE live grid snapshot: energy produced today so far, demand now, last closed day, month or year to date, with units. No historical queries.
- `get_cenace_boletin`: CENACE monthly electricity-market bulletin (2019 onward): production by resource, demand by distributor, average prices, trade with Colombia and Peru. Empty mes lists the issues; mes=YYYY-MM returns its text by page.
- `list_archivo_secciones`: List the sections of one institution's document archive (ARCSA, Superbancos, SEPS, INEVAL, SGR, Educación Superior, SIPA, Petroecuador, Energy Ministry, CNE, BVG, BVQ, CENACE, ARCONEL, EEASA). Next: get_archivo_seccion(fuente, seccion).
- `get_archivo_seccion`: List the downloadable files (title, URL, format) in one section from list_archivo_secciones. Returns links, not file contents; download large files directly (preview/download tools cap at 5 MB).

## ARCONEL (reportes estadísticos, capas ArcGIS de balance y facturación, estadística anual, tarifas y regulaciones)

- Id: `arconel`
- Base: https://arconel.gob.ec/

- `list_catalogo`: List one source's catalog, the step before its get tool: arconel (get_arconel_reporte), bce_diarios (get_bce_indicador_diario), contraloria (get_contraloria_informe), iess (get_iess_archivos; its monthly affiliates dashboards use the next pair), sut, judicatura, cfn and pnd (get_sut_indicador_schema, query_sut_indicador with the same fuente).
- `get_arconel_reporte`: Run one ARCONEL report (e.g. "Balance Energía" for a year) and return its rows. Slow, ~50 rows per page; max_paginas caps work and completo says if everything was read.
- `search_capas_geo`: Search layers of a geoportal: inamhi (rainfall, watersheds), mag (agro zoning, rural cadastre), igm (base cartography 1:1M to 1:25k), arconel (energy balance, billing, plants, grid), celec (plants, transmission), msp (health facilities, indicators), or a city: guayaquil, quito, ambato, riobamba (land use, hazards).
- `get_capa_geo_datos`: Attributes of a layer from search_capas_geo. GeoServer (inamhi, mag, igm): a sample of up to 20 features. ArcGIS (the rest): up to 500 rows with a SQL filtro and offset, or server-side sums by group (sumar, agrupar), or shapes as GeoJSON (geometria). zona keeps only a box or a radius around a point.
- `list_archivo_secciones`: List the sections of one institution's document archive (ARCSA, Superbancos, SEPS, INEVAL, SGR, Educación Superior, SIPA, Petroecuador, Energy Ministry, CNE, BVG, BVQ, CENACE, ARCONEL, EEASA). Next: get_archivo_seccion(fuente, seccion).
- `get_archivo_seccion`: List the downloadable files (title, URL, format) in one section from list_archivo_secciones. Returns links, not file contents; download large files directly (preview/download tools cap at 5 MB).

## CELEC EP (centrales de generación y red de transmisión, ArcGIS)

- Id: `celec`
- Base: https://portalarcgis.celec.gob.ec/server/rest/services/Hosted

- `search_capas_geo`: Search layers of a geoportal: inamhi (rainfall, watersheds), mag (agro zoning, rural cadastre), igm (base cartography 1:1M to 1:25k), arconel (energy balance, billing, plants, grid), celec (plants, transmission), msp (health facilities, indicators), or a city: guayaquil, quito, ambato, riobamba (land use, hazards).
- `get_capa_geo_datos`: Attributes of a layer from search_capas_geo. GeoServer (inamhi, mag, igm): a sample of up to 20 features. ArcGIS (the rest): up to 500 rows with a SQL filtro and offset, or server-side sums by group (sumar, agrupar), or shapes as GeoJSON (geometria). zona keeps only a box or a radius around a point.

## Empresa Eléctrica Quito (cronogramas de cortes de luz en PDF)

- Id: `eeq`
- Base: https://www.eeq.com.ec/

- `search_cortes`: Scheduled power cuts of one utility: 2023-2024 crisis schedule PDFs from eeq (Quito), centrosur and eeasa (2024), or current maintenance notices from emelnorte, elecgalapagos and eeasa. Next: get_cortes_horarios with an archivo.
- `get_cortes_horarios`: Parse one power-cut schedule or notice (archivo from search_cortes) into rows: date, time blocks without power, location and sectors, plus the motive for maintenance notices. query filters by place.

## Centrosur (cronogramas de cortes de luz en Azuay, Cañar y Morona Santiago)

- Id: `centrosur`
- Base: https://www.centrosur.gob.ec/

- `search_cortes`: Scheduled power cuts of one utility: 2023-2024 crisis schedule PDFs from eeq (Quito), centrosur and eeasa (2024), or current maintenance notices from emelnorte, elecgalapagos and eeasa. Next: get_cortes_horarios with an archivo.
- `get_cortes_horarios`: Parse one power-cut schedule or notice (archivo from search_cortes) into rows: date, time blocks without power, location and sectors, plus the motive for maintenance notices. query filters by place.

## Emelnorte (avisos de cortes por mantenimiento en Imbabura, Carchi y norte de Pichincha)

- Id: `emelnorte`
- Base: https://www.emelnorte.com/

- `search_cortes`: Scheduled power cuts of one utility: 2023-2024 crisis schedule PDFs from eeq (Quito), centrosur and eeasa (2024), or current maintenance notices from emelnorte, elecgalapagos and eeasa. Next: get_cortes_horarios with an archivo.
- `get_cortes_horarios`: Parse one power-cut schedule or notice (archivo from search_cortes) into rows: date, time blocks without power, location and sectors, plus the motive for maintenance notices. query filters by place.

## ElecGalápagos (avisos de mantenimientos programados por isla)

- Id: `elecgalapagos`
- Base: https://www.elecgalapagos.com.ec/

- `search_cortes`: Scheduled power cuts of one utility: 2023-2024 crisis schedule PDFs from eeq (Quito), centrosur and eeasa (2024), or current maintenance notices from emelnorte, elecgalapagos and eeasa. Next: get_cortes_horarios with an archivo.
- `get_cortes_horarios`: Parse one power-cut schedule or notice (archivo from search_cortes) into rows: date, time blocks without power, location and sectors, plus the motive for maintenance notices. query filters by place.

## EEASA (cortes en Tungurahua y Pastaza, vigentes y de la crisis de 2024, y estadística anual 2008-2024)

- Id: `eeasa`
- Base: https://www.eeasa.com.ec/

- `search_cortes`: Scheduled power cuts of one utility: 2023-2024 crisis schedule PDFs from eeq (Quito), centrosur and eeasa (2024), or current maintenance notices from emelnorte, elecgalapagos and eeasa. Next: get_cortes_horarios with an archivo.
- `get_cortes_horarios`: Parse one power-cut schedule or notice (archivo from search_cortes) into rows: date, time blocks without power, location and sectors, plus the motive for maintenance notices. query filters by place.
- `list_archivo_secciones`: List the sections of one institution's document archive (ARCSA, Superbancos, SEPS, INEVAL, SGR, Educación Superior, SIPA, Petroecuador, Energy Ministry, CNE, BVG, BVQ, CENACE, ARCONEL, EEASA). Next: get_archivo_seccion(fuente, seccion).
- `get_archivo_seccion`: List the downloadable files (title, URL, format) in one section from list_archivo_secciones. Returns links, not file contents; download large files directly (preview/download tools cap at 5 MB).

## Ministerio del Trabajo / SUT (tableros Power BI en vivo: contratos, brechas de empleo, políticas de género)

- Id: `sut`
- Base: https://sut.trabajo.gob.ec/

- `list_catalogo`: List one source's catalog, the step before its get tool: arconel (get_arconel_reporte), bce_diarios (get_bce_indicador_diario), contraloria (get_contraloria_informe), iess (get_iess_archivos; its monthly affiliates dashboards use the next pair), sut, judicatura, cfn and pnd (get_sut_indicador_schema, query_sut_indicador with the same fuente).
- `get_sut_indicador_schema`: Queryable fields of one SUT, Judicatura, CFN, IESS or PND dashboard (fuente): columns, measures ([medida]/[suma]/[promedio]) and date levels, for query_sut_indicador.
- `query_sut_indicador`: Live query of one SUT, Judicatura, CFN, IESS (monthly affiliates) or PND (development plan) dashboard's data model (fuente): choose campos, optional equality filtros (plain columns only) and a row limite. Take the indicador from list_catalogo(fuente) and its valid campos from get_sut_indicador_schema.

## CFN (Corporación Financiera Nacional: crédito por provincia, estados financieros y garantías del FNG, Power BI en vivo)

- Id: `cfn`
- Base: https://www.cfn.fin.ec/estadisticas/

- `list_catalogo`: List one source's catalog, the step before its get tool: arconel (get_arconel_reporte), bce_diarios (get_bce_indicador_diario), contraloria (get_contraloria_informe), iess (get_iess_archivos; its monthly affiliates dashboards use the next pair), sut, judicatura, cfn and pnd (get_sut_indicador_schema, query_sut_indicador with the same fuente).
- `get_sut_indicador_schema`: Queryable fields of one SUT, Judicatura, CFN, IESS or PND dashboard (fuente): columns, measures ([medida]/[suma]/[promedio]) and date levels, for query_sut_indicador.
- `query_sut_indicador`: Live query of one SUT, Judicatura, CFN, IESS (monthly affiliates) or PND (development plan) dashboard's data model (fuente): choose campos, optional equality filtros (plain columns only) and a row limite. Take the indicador from list_catalogo(fuente) and its valid campos from get_sut_indicador_schema.

## Gremios privados: FEDEXPOR (Expordata, comercio exterior mensual) y AEADE (ventas de vehículos, anuarios)

- Id: `gremios`
- Base: https://www.fedexpor.com/inteligencia-comercial/reporte-expordata/

- `search_archivos`: File links from one institution's catalog, filtered by text: SRI, MEF, SENAE, Census, MINEDEC, SENESCYT, MSP, CNIG, Trabajo, ARCOTEL and BCE, Turismo, FEDEXPOR, AEADE, ARCOTEL series, MSP prices and open data, MIT roads, SNI evaluations, SNAI prisons, SDGs, ARCA, MEF public debt, Quito (IIC, Quito Cómo Vamos, EPMMOP, EEQ). Links, not contents.

## Consejo de la Judicatura (Portal de Estadística Judicial: tableros Power BI en vivo de audiencias, mediación, notarial, productividad de jueces, SUPA)

- Id: `judicatura`
- Base: https://fsweb.funcionjudicial.gob.ec/estadisticas/

- `list_catalogo`: List one source's catalog, the step before its get tool: arconel (get_arconel_reporte), bce_diarios (get_bce_indicador_diario), contraloria (get_contraloria_informe), iess (get_iess_archivos; its monthly affiliates dashboards use the next pair), sut, judicatura, cfn and pnd (get_sut_indicador_schema, query_sut_indicador with the same fuente).
- `get_sut_indicador_schema`: Queryable fields of one SUT, Judicatura, CFN, IESS or PND dashboard (fuente): columns, measures ([medida]/[suma]/[promedio]) and date levels, for query_sut_indicador.
- `query_sut_indicador`: Live query of one SUT, Judicatura, CFN, IESS (monthly affiliates) or PND (development plan) dashboard's data model (fuente): choose campos, optional equality filtros (plain columns only) and a row limite. Take the indicador from list_catalogo(fuente) and its valid campos from get_sut_indicador_schema.

## ARCOTEL (estadísticas del sector de telecomunicaciones: reportes mensuales, boletines anuales/temáticos y 25 series XLSX con historia completa)

- Id: `arcotel`
- Base: https://www.arcotel.gob.ec/

- `search_archivos`: File links from one institution's catalog, filtered by text: SRI, MEF, SENAE, Census, MINEDEC, SENESCYT, MSP, CNIG, Trabajo, ARCOTEL and BCE, Turismo, FEDEXPOR, AEADE, ARCOTEL series, MSP prices and open data, MIT roads, SNI evaluations, SNAI prisons, SDGs, ARCA, MEF public debt, Quito (IIC, Quito Cómo Vamos, EPMMOP, EEQ). Links, not contents.

## Ministerio del Trabajo (salarios sectoriales y boletín estadístico anual)

- Id: `trabajo`
- Base: https://www.trabajo.gob.ec/

- `search_archivos`: File links from one institution's catalog, filtered by text: SRI, MEF, SENAE, Census, MINEDEC, SENESCYT, MSP, CNIG, Trabajo, ARCOTEL and BCE, Turismo, FEDEXPOR, AEADE, ARCOTEL series, MSP prices and open data, MIT roads, SNI evaluations, SNAI prisons, SDGs, ARCA, MEF public debt, Quito (IIC, Quito Cómo Vamos, EPMMOP, EEQ). Links, not contents.

## IESS (afiliados activos por mes en Power BI en vivo, boletines y documentos estadísticos, certificado de cumplimiento patronal)

- Id: `iess`
- Base: https://www.iess.gob.ec/

- `list_catalogo`: List one source's catalog, the step before its get tool: arconel (get_arconel_reporte), bce_diarios (get_bce_indicador_diario), contraloria (get_contraloria_informe), iess (get_iess_archivos; its monthly affiliates dashboards use the next pair), sut, judicatura, cfn and pnd (get_sut_indicador_schema, query_sut_indicador with the same fuente).
- `get_iess_archivos`: Documents in one IESS collection with direct links. anio is required for informes_auditoria. Bulletins and actuarial studies stop at 2024: for current affiliates use query_sut_indicador(fuente='iess').
- `get_sut_indicador_schema`: Queryable fields of one SUT, Judicatura, CFN, IESS or PND dashboard (fuente): columns, measures ([medida]/[suma]/[promedio]) and date levels, for query_sut_indicador.
- `query_sut_indicador`: Live query of one SUT, Judicatura, CFN, IESS (monthly affiliates) or PND (development plan) dashboard's data model (fuente): choose campos, optional equality filtros (plain columns only) and a row limite. Take the indicador from list_catalogo(fuente) and its valid campos from get_sut_indicador_schema.
- `get_certificado_cumplimiento_patronal`: Whether an employer (RUC) or person (cédula) is current on IESS contributions. A compliance check, not a headcount; for employees use get_financials' n_empleados.

## SEPS (estadísticas de la economía popular y solidaria)

- Id: `seps`
- Base: https://estadisticas.seps.gob.ec/

- `list_archivo_secciones`: List the sections of one institution's document archive (ARCSA, Superbancos, SEPS, INEVAL, SGR, Educación Superior, SIPA, Petroecuador, Energy Ministry, CNE, BVG, BVQ, CENACE, ARCONEL, EEASA). Next: get_archivo_seccion(fuente, seccion).
- `get_archivo_seccion`: List the downloadable files (title, URL, format) in one section from list_archivo_secciones. Returns links, not file contents; download large files directly (preview/download tools cap at 5 MB).

## MEF / SENAE (operaciones fiscales, tributos recaudados, boletín de deuda pública y proforma del Presupuesto General del Estado)

- Id: `mef`
- Base: https://www.economicoproductivo.gob.ec/

- `search_archivos`: File links from one institution's catalog, filtered by text: SRI, MEF, SENAE, Census, MINEDEC, SENESCYT, MSP, CNIG, Trabajo, ARCOTEL and BCE, Turismo, FEDEXPOR, AEADE, ARCOTEL series, MSP prices and open data, MIT roads, SNI evaluations, SNAI prisons, SDGs, ARCA, MEF public debt, Quito (IIC, Quito Cómo Vamos, EPMMOP, EEQ). Links, not contents.
- `get_proforma_pge`: Documents of the state budget proposal (proforma) sent to the Assembly for one year, 2012 on, with section (income, spending, investment plan, annexes) and direct link. It is the submitted proposal, not the approved or codified budget.

## SENESCYT / Educación Superior (estadísticas SIAU y Biblioteca)

- Id: `senescyt`
- Base: https://siau.senescyt.gob.ec/

- `search_archivos`: File links from one institution's catalog, filtered by text: SRI, MEF, SENAE, Census, MINEDEC, SENESCYT, MSP, CNIG, Trabajo, ARCOTEL and BCE, Turismo, FEDEXPOR, AEADE, ARCOTEL series, MSP prices and open data, MIT roads, SNI evaluations, SNAI prisons, SDGs, ARCA, MEF public debt, Quito (IIC, Quito Cómo Vamos, EPMMOP, EEQ). Links, not contents.
- `list_archivo_secciones`: List the sections of one institution's document archive (ARCSA, Superbancos, SEPS, INEVAL, SGR, Educación Superior, SIPA, Petroecuador, Energy Ministry, CNE, BVG, BVQ, CENACE, ARCONEL, EEASA). Next: get_archivo_seccion(fuente, seccion).
- `get_archivo_seccion`: List the downloadable files (title, URL, format) in one section from list_archivo_secciones. Returns links, not file contents; download large files directly (preview/download tools cap at 5 MB).

## MINEDEC (matrícula escolar histórica, registros AMIE por año lectivo en XLSX/CSV, archivos temáticos)

- Id: `minedec`
- Base: https://educacion.gob.ec/datos-abiertos-minedec/

- `search_archivos`: File links from one institution's catalog, filtered by text: SRI, MEF, SENAE, Census, MINEDEC, SENESCYT, MSP, CNIG, Trabajo, ARCOTEL and BCE, Turismo, FEDEXPOR, AEADE, ARCOTEL series, MSP prices and open data, MIT roads, SNI evaluations, SNAI prisons, SDGs, ARCA, MEF public debt, Quito (IIC, Quito Cómo Vamos, EPMMOP, EEQ). Links, not contents.

## INEVAL (resultados de evaluaciones educativas)

- Id: `ineval`
- Base: https://evaluaciones.evaluacion.gob.ec/BI

- `list_archivo_secciones`: List the sections of one institution's document archive (ARCSA, Superbancos, SEPS, INEVAL, SGR, Educación Superior, SIPA, Petroecuador, Energy Ministry, CNE, BVG, BVQ, CENACE, ARCONEL, EEASA). Next: get_archivo_seccion(fuente, seccion).
- `get_archivo_seccion`: List the downloadable files (title, URL, format) in one section from list_archivo_secciones. Returns links, not file contents; download large files directly (preview/download tools cap at 5 MB).

## CNE (resultados y registro electoral por proceso, 2002-2025)

- Id: `cne`
- Base: https://www.cne.gob.ec/estadisticas/bases-de-datos/

- `list_archivo_secciones`: List the sections of one institution's document archive (ARCSA, Superbancos, SEPS, INEVAL, SGR, Educación Superior, SIPA, Petroecuador, Energy Ministry, CNE, BVG, BVQ, CENACE, ARCONEL, EEASA). Next: get_archivo_seccion(fuente, seccion).
- `get_archivo_seccion`: List the downloadable files (title, URL, format) in one section from list_archivo_secciones. Returns links, not file contents; download large files directly (preview/download tools cap at 5 MB).

## infoMIES (bases mensuales y boletines zonales del MIES)

- Id: `infomies`
- Base: https://info.desarrollohumano.gob.ec/

- `search_infomies_bases_mensuales`: infoMIES monthly program databases, serie "anc" (economic inclusion) or "is" (social inclusion). Closed years have one year-end file. .rar files: links only.
- `search_infomies_boletines_zonales`: infoMIES zonal bulletins: modo="zonal" (per-zone .rar, 2017-2021, needs zona) or "consolidado" (yearly XLSX 2021-2026, still updated). Returns links.

## MSP (gacetas epidemiológicas, datos abiertos de servicios y vacunas, precios techo de medicamentos, capas ArcGIS: establecimientos de la red pública, indicadores de salud sexual y reproductiva, atenciones y egresos)

- Id: `msp`
- Base: https://www.salud.gob.ec/

- `search_archivos`: File links from one institution's catalog, filtered by text: SRI, MEF, SENAE, Census, MINEDEC, SENESCYT, MSP, CNIG, Trabajo, ARCOTEL and BCE, Turismo, FEDEXPOR, AEADE, ARCOTEL series, MSP prices and open data, MIT roads, SNI evaluations, SNAI prisons, SDGs, ARCA, MEF public debt, Quito (IIC, Quito Cómo Vamos, EPMMOP, EEQ). Links, not contents.
- `search_capas_geo`: Search layers of a geoportal: inamhi (rainfall, watersheds), mag (agro zoning, rural cadastre), igm (base cartography 1:1M to 1:25k), arconel (energy balance, billing, plants, grid), celec (plants, transmission), msp (health facilities, indicators), or a city: guayaquil, quito, ambato, riobamba (land use, hazards).
- `get_capa_geo_datos`: Attributes of a layer from search_capas_geo. GeoServer (inamhi, mag, igm): a sample of up to 20 features. ArcGIS (the rest): up to 500 rows with a SQL filtro and offset, or server-side sums by group (sumar, agrupar), or shapes as GeoJSON (geometria). zona keeps only a box or a radius around a point.

## MIT (ex MTOP: informe diario de la Red Vial Estatal)

- Id: `mit`
- Base: https://www.mit.gob.ec/

- `search_archivos`: File links from one institution's catalog, filtered by text: SRI, MEF, SENAE, Census, MINEDEC, SENESCYT, MSP, CNIG, Trabajo, ARCOTEL and BCE, Turismo, FEDEXPOR, AEADE, ARCOTEL series, MSP prices and open data, MIT roads, SNI evaluations, SNAI prisons, SDGs, ARCA, MEF public debt, Quito (IIC, Quito Cómo Vamos, EPMMOP, EEQ). Links, not contents.

## CNIG (estadísticas de violencia de género y femicidios)

- Id: `cnig`
- Base: https://www.igualdadgenero.gob.ec/violencia/

- `search_archivos`: File links from one institution's catalog, filtered by text: SRI, MEF, SENAE, Census, MINEDEC, SENESCYT, MSP, CNIG, Trabajo, ARCOTEL and BCE, Turismo, FEDEXPOR, AEADE, ARCOTEL series, MSP prices and open data, MIT roads, SNI evaluations, SNAI prisons, SDGs, ARCA, MEF public debt, Quito (IIC, Quito Cómo Vamos, EPMMOP, EEQ). Links, not contents.

## SNAI (población penitenciaria)

- Id: `snai`
- Base: https://www.atencionintegral.gob.ec/estadisticas/

- `search_archivos`: File links from one institution's catalog, filtered by text: SRI, MEF, SENAE, Census, MINEDEC, SENESCYT, MSP, CNIG, Trabajo, ARCOTEL and BCE, Turismo, FEDEXPOR, AEADE, ARCOTEL series, MSP prices and open data, MIT roads, SNI evaluations, SNAI prisons, SDGs, ARCA, MEF public debt, Quito (IIC, Quito Cómo Vamos, EPMMOP, EEQ). Links, not contents.

## Banco Mundial Space2Stats (luces nocturnas por cantón, NASA Black Marble)

- Id: `luces_nocturnas`
- Base: https://datacatalog.worldbank.org/search/dataset/0066940

- `get_ficha_canton`: One canton across sources in a single call: population (2022 census), formal jobs (IESS), SRI taxes, homicides, robbery complaints, climate and night lights, each with its period and source. anio_mensual adds monthly night lights; parroquia gives a parish's estimated night lights. Without canton, ranks cantons by night lights.

## CEPALSTAT (indicadores de CEPAL filtrados a Ecuador)

- Id: `cepalstat`
- Base: https://api-cepalstat.cepal.org/cepalstat/api/v1

- `search_cepalstat_indicadores`: Search CEPALSTAT's 2,059 regional indicators (demographic, economic, environmental, SDG). Next: get_cepalstat_indicador for Ecuador's values.
- `get_cepalstat_indicador`: Observations of one CEPALSTAT indicator for Ecuador (default) or pais="LATAM" / several countries to compare (latest year; desde/hasta for history). offset pages long results. Take indicator_id from search_cepalstat_indicadores (query="principales" for the main ones).

## Series internacionales con Ecuador: Banco Mundial (WDI, otras bases y PIP de pobreza y desigualdad), IRENA, Ember, XM Colombia, UN Comtrade, FMI, OMS, OIT, ACNUR, UNICEF, UNESCO UIS

- Id: `series_internacionales`
- Base: https://api.worldbank.org/v2

- `get_serie_internacional`: International series for Ecuador via `fuente`: wdi (World Bank; pais=LATAM compares; query=principales), pip (poverty, Gini), irena, ember (power), xm (Colombia flows), comtrade (trade), imf, who (health), ilo, unhcr (refugees), unicef, uis (education). Without indicador, wdi/who/imf/ilo/unicef/uis list their catalog (set query).

## Municipio de Guayaquil (ArcGIS Online: uso de suelo, amenazas, equipamientos)

- Id: `guayaquil`
- Base: https://services7.arcgis.com/NWWHhu45fOJtCgG3/arcgis/rest/services

- `search_capas_geo`: Search layers of a geoportal: inamhi (rainfall, watersheds), mag (agro zoning, rural cadastre), igm (base cartography 1:1M to 1:25k), arconel (energy balance, billing, plants, grid), celec (plants, transmission), msp (health facilities, indicators), or a city: guayaquil, quito, ambato, riobamba (land use, hazards).
- `get_capa_geo_datos`: Attributes of a layer from search_capas_geo. GeoServer (inamhi, mag, igm): a sample of up to 20 features. ArcGIS (the rest): up to 500 rows with a SQL filtro and offset, or server-side sums by group (sumar, agrupar), or shapes as GeoJSON (geometria). zona keeps only a box or a radius around a point.

## Municipio de Quito (ArcGIS: 16 capas)

- Id: `quito`
- Base: https://geoquito.quito.gob.ec/server/rest/services

- `search_capas_geo`: Search layers of a geoportal: inamhi (rainfall, watersheds), mag (agro zoning, rural cadastre), igm (base cartography 1:1M to 1:25k), arconel (energy balance, billing, plants, grid), celec (plants, transmission), msp (health facilities, indicators), or a city: guayaquil, quito, ambato, riobamba (land use, hazards).
- `get_capa_geo_datos`: Attributes of a layer from search_capas_geo. GeoServer (inamhi, mag, igm): a sample of up to 20 features. ArcGIS (the rest): up to 500 rows with a SQL filtro and offset, or server-side sums by group (sumar, agrupar), or shapes as GeoJSON (geometria). zona keeps only a box or a radius around a point.

## Municipio de Ambato (ArcGIS Online: 8 capas)

- Id: `ambato`
- Base: https://services9.arcgis.com/KATPZHwySt7LDkzQ/arcgis/rest/services

- `search_capas_geo`: Search layers of a geoportal: inamhi (rainfall, watersheds), mag (agro zoning, rural cadastre), igm (base cartography 1:1M to 1:25k), arconel (energy balance, billing, plants, grid), celec (plants, transmission), msp (health facilities, indicators), or a city: guayaquil, quito, ambato, riobamba (land use, hazards).
- `get_capa_geo_datos`: Attributes of a layer from search_capas_geo. GeoServer (inamhi, mag, igm): a sample of up to 20 features. ArcGIS (the rest): up to 500 rows with a SQL filtro and offset, or server-side sums by group (sumar, agrupar), or shapes as GeoJSON (geometria). zona keeps only a box or a radius around a point.

## Municipio de Riobamba (ArcGIS Online: 11 capas)

- Id: `riobamba`
- Base: https://services9.arcgis.com/WR0heBS35BiLFAuA/arcgis/rest/services

- `search_capas_geo`: Search layers of a geoportal: inamhi (rainfall, watersheds), mag (agro zoning, rural cadastre), igm (base cartography 1:1M to 1:25k), arconel (energy balance, billing, plants, grid), celec (plants, transmission), msp (health facilities, indicators), or a city: guayaquil, quito, ambato, riobamba (land use, hazards).
- `get_capa_geo_datos`: Attributes of a layer from search_capas_geo. GeoServer (inamhi, mag, igm): a sample of up to 20 features. ArcGIS (the rest): up to 500 rows with a SQL filtro and offset, or server-side sums by group (sumar, agrupar), or shapes as GeoJSON (geometria). zona keeps only a box or a radius around a point.

## Municipio de Quito — Instituto de Investigaciones de la Ciudad (estudios y boletines: mercado laboral, pobreza, vivienda, ENIGHUR del DMQ)

- Id: `iic_quito`
- Base: https://investigaciones.quito.gob.ec/

- `search_archivos`: File links from one institution's catalog, filtered by text: SRI, MEF, SENAE, Census, MINEDEC, SENESCYT, MSP, CNIG, Trabajo, ARCOTEL and BCE, Turismo, FEDEXPOR, AEADE, ARCOTEL series, MSP prices and open data, MIT roads, SNI evaluations, SNAI prisons, SDGs, ARCA, MEF public debt, Quito (IIC, Quito Cómo Vamos, EPMMOP, EEQ). Links, not contents.

## Quito Cómo Vamos (sociedad civil: base por persona de la encuesta de percepción 2020-2024, informes de calidad de vida desde 2020 y fichas por tema)

- Id: `quito_como_vamos`
- Base: https://quitocomovamos.org/

- `search_archivos`: File links from one institution's catalog, filtered by text: SRI, MEF, SENAE, Census, MINEDEC, SENESCYT, MSP, CNIG, Trabajo, ARCOTEL and BCE, Turismo, FEDEXPOR, AEADE, ARCOTEL series, MSP prices and open data, MIT roads, SNI evaluations, SNAI prisons, SDGs, ARCA, MEF public debt, Quito (IIC, Quito Cómo Vamos, EPMMOP, EEQ). Links, not contents.

## EPMMOP — Empresa Metropolitana de Movilidad y Obras Públicas de Quito (transparencia mensual desde 2011: presupuesto, contratación, metas, planes, convenios, auditorías y crédito; no responde desde algunas redes fuera de Ecuador)

- Id: `epmmop`
- Base: https://epmmop.quito.gob.ec/

- `search_archivos`: File links from one institution's catalog, filtered by text: SRI, MEF, SENAE, Census, MINEDEC, SENESCYT, MSP, CNIG, Trabajo, ARCOTEL and BCE, Turismo, FEDEXPOR, AEADE, ARCOTEL series, MSP prices and open data, MIT roads, SNI evaluations, SNAI prisons, SDGs, ARCA, MEF public debt, Quito (IIC, Quito Cómo Vamos, EPMMOP, EEQ). Links, not contents.

## EEQ — Empresa Eléctrica Quito (rendición de cuentas 2013-2025; transparencia mensual 2015-2023: presupuesto, contratación, metas, planes, auditorías y crédito)

- Id: `eeq`
- Base: https://www.eeq.com.ec/

- `search_archivos`: File links from one institution's catalog, filtered by text: SRI, MEF, SENAE, Census, MINEDEC, SENESCYT, MSP, CNIG, Trabajo, ARCOTEL and BCE, Turismo, FEDEXPOR, AEADE, ARCOTEL series, MSP prices and open data, MIT roads, SNI evaluations, SNAI prisons, SDGs, ARCA, MEF public debt, Quito (IIC, Quito Cómo Vamos, EPMMOP, EEQ). Links, not contents.

## Observatorio del Hábitat de Quito (vivienda, servicios, ingreso y expansión urbana del DMQ vs Ecuador, con error estándar)

- Id: `observatorio_habitat`
- Base: https://geoquito.quito.gob.ec/observatorio_habitat/

- `get_observatorio_habitat`: Housing, services, income and urban-growth series for the Distrito Metropolitano de Quito vs Ecuador (15 indicators, 2019-2025, ENEMDU with standard errors). Without `indicador`, lists them.

## Asamblea Nacional (proyectos de ley presentados desde 2009: fase y documentos)

- Id: `asamblea_proyectos_ley`
- Base: https://leyes.asambleanacional.gob.ec/

- `search_proyectos_ley`: Bills filed in the Asamblea Nacional since 2009 (official): name, proposer, filing date, committee and phase, by text, dates, phase or procedure number. For the files use get_proyecto_ley_documentos.
- `get_proyecto_ley_documentos`: Files of one bill of the Asamblea Nacional with direct links: text filed, committee reports, votes, approved text, Registro Oficial. id_proyecto comes from search_proyectos_ley.

## Observatorio Legislativo de la Fundación Ciudadanía y Desarrollo (sociedad civil: votaciones del Pleno de la Asamblea y asambleístas, 2025-2029)

- Id: `fcd_observatorio_legislativo`
- Base: https://observatoriolegislativo.ec/

- `search_votaciones_asamblea`: Plenary votes of the Asamblea Nacional since May 2025, from FCD's Observatorio Legislativo (civil society): search by text, year, topic or outcome; with `votacion_id`, each legislator's vote and the count by party.
- `list_asambleistas`: The 151 members of the Asamblea Nacional (2025-2029) from FCD's Observatorio Legislativo: party, caucus, gender, province or overseas district, committees and alternate, filtered by name, party, constituency or committee.

## Ojo al Concejo de la Fundación Ciudadanía y Desarrollo (sociedad civil: proyectos de ordenanza y resolución de los concejos de Quito, Guayaquil y Cuenca, hasta 2025)

- Id: `fcd_ojo_al_concejo`
- Base: https://ojoalconcejo.org/

- `search_proyectos_concejo`: Ordinance and resolution bills of the Quito, Guayaquil and Cuenca councils from FCD's Ojo al Concejo (civil society, to 2025): name, sponsor, filing date and stage, by text, stage, sponsor or year.

## Banderas rojas en contratación pública de la Fundación Ciudadanía y Desarrollo (sociedad civil: puntajes por procedimiento sobre el OCDS de SERCOP, 2015 a marzo de 2024)

- Id: `fcd_banderas_rojas`
- Base: https://www.contratostransparentes.ec/banderas-rojas

- `get_banderas_rojas`: FCD's red-flag scores for SERCOP procedures, 2015 to March 2024 (civil society): 0-1 scores for competitiveness, traceability, transparency and timeliness plus ~20 indicators. Without `anio`, the yearly files; 2024 is filterable here.

## Radiografía Política de la Fundación Ciudadanía y Desarrollo (sociedad civil: declaraciones patrimoniales, impuestos pagados y estudios de funcionarios, candidatos, jueces y fiscales)

- Id: `fcd_radiografia_politica`
- Base: https://www.radiografiapolitica.org/datos-abiertos

- `search_funcionarios_patrimonio`: Public officials' and candidates' sworn asset declarations (net worth, assets, liabilities, houses, cars, companies), SRI tax paid per year and education, from FCD's Radiografía Política; `alcance=judicial` for judges and prosecutors.

## Observatorio Judicial de la Fundación Ciudadanía y Desarrollo (sociedad civil: causas de la Corte Nacional, destituciones judiciales, consultorios jurídicos, accesibilidad y servidores; histórico 2009-2019, CC0)

- Id: `fcd_observatorio_judicial`
- Base: https://observatoriojudicial.ec/datos-abiertos-observatorio-judicial

- `get_observatorio_judicial`: Historical justice data from FCD's Observatorio Judicial (CC0, frozen in 2019): Corte Nacional caseload 2012-2019, dismissals of judges and staff 2009-2019, free legal-aid clinics, court-building accessibility, Judicatura staff. Without `dataset`, lists them.

## NASA POWER (clima diario y mensual de satélite y modelo, por cantón o coordenada)

- Id: `nasa_power`
- Base: https://power.larc.nasa.gov/api/temporal

- `get_clima_nasa_power`: Daily or monthly rainfall, temperature, humidity, wind and solar radiation for an Ecuadorian canton (its centroid) or a latitude/longitude, 1981 to a few days ago, from NASA POWER. A satellite and model grid, not weather stations.

## INAMHI — tiempo actual (lluvia en estaciones automáticas, pronóstico oficial y advertencias, por cantón o coordenada)

- Id: `inamhi_tiempo`
- Base: https://servicios.inamhi.gob.ec/wp-json/inamhi/v1

- `get_tiempo_inamhi`: Current rain at INAMHI automatic stations near an Ecuadorian canton (its city or centroid) or a latitude/longitude, the official INAMHI forecast for the nearest locality, and active warnings. Now only, no history.

## Utilidades transversales (búsqueda global, archivos, orientación)

- Id: `utilidades`

- `search_ecuador`: Unified first-step search across CKAN datasets, organizations, gob.ec trámites and regulations, public contracts (where this server reaches them) and SGR risk events, a few hits per source. Also names the tool that holds a figure (inflation, jobs, GDP, taxes, companies), which it does not read itself.
- `investigate_dataset`: One-step shortcut: search CKAN, pick the top dataset and preview its first readable resource. Use the individual tools when the top hit isn't the right one.
- `list_zip_contents`: List a remote ZIP's members (name, size) via HTTP Range requests, without downloading it; works for archives far beyond 5 MB, ZIP64 included.
- `read_zip_member`: Read one CSV/TSV/TXT or XLSX/XLS/XLSB/ODS file inside a remote ZIP as a table, fetching only that file's bytes via HTTP Range (a CSV is read from its first 5 MB; for totals over a whole CSV use aggregate_csv); any sheet, a zip inside the zip (inner_member), or with member='' a spreadsheet published at the URL itself. Names from list_zip_contents.
- `aggregate_csv`: Group and total a CSV/TSV/TXT at a URL by reading all of it, not just its head: up to 40 MB, or a CSV inside a .zip (member) up to 2 GB unzipped. group_by, sum_columns, exact filters, ordering; reads decimal commas, pipe or semicolon delimiters and a BOM. Built for SRI's sales (sri_ventas_AAAA.csv) and RUC files.
- `get_download_script`: For a file too big for the MCP (over download_resource's 5 MB, or a whole CSV inside a ZIP): its size, its ZIP members and a ready R or Python script that downloads it, unzips the data file and reads it. Give url or a CKAN resource_id.
- `check_answer`: Check a draft answer's figures against the source before replying: call it once with every figure and the tool call that gave it. It runs those calls again and reports wrong values, periods, series, scales and units, each with a fix, and what it could not check.
