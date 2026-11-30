# Research — Archivo del roadmap y notas históricas

Parte de [RESEARCH.md](../RESEARCH.md), el índice de las notas de investigación.

## Archivo del roadmap (2026-11-24)

El 2026-11-24 se limpió [ROADMAP.md](../ROADMAP.md). Las filas de ese archivo que ya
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

**Qué faltaba:** Duplicados retirados (115 → 113), perfiles público/mantenimiento, `title`/anotaciones/`Literal` en 113/113 y `structuredContent` + `isError` en todas. Lo que la medición del 2026-09-18 dejó abierto son las fases 4-8 de [MCP_ARCHITECTURE.md](../MCP_ARCHITECTURE.md), en las filas de abajo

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

**Qué faltaba:** Ya existe: reemplazo atómico tras validar, base vieja servida mientras refresca, backoff 1h/6h/24h tras fallos, lock entre procesos con PID (un lock cuyo proceso ya murió se libera al instante), build lanzado desacoplado del servidor para que cerrar una sesión stdio no lo mate, rechazo por filas malformadas (>0,1%) o caída de filas (>20%), estado en `/health`. Falta: construir por cron/Actions y publicar la base como asset versionado (Release) que el servidor solo descarga. El build ya vive en el paquete (`helpers/sources/supercias_financials_build.py`) y escribe en `helpers/paths.data_dir()`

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

