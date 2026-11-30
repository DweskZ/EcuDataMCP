# Revisión de arquitectura MCP

Revisión iniciada el 2026-08-31 para decidir si EcuDataMCP debe simplificar,
armonizar o reducir su número de tools. Es una guía de diseño, no implica que
todos los cambios deban hacerse de una sola vez — ver "Plan de ejecución" al
final para el orden real.

## Historial de conteos

El número de tools registradas creció durante toda la vida de esta revisión.
Cada fila refleja el conteo exacto verificado en esa fecha — no se
reescriben retroactivamente cuando el total sube después.

| Fecha | Total | Qué cambió |
|---|---|---|
| 2026-08-31 | 74 | Revisión original. |
| 2026-09-04 | 103 | Recalculado contra el repo actual; diagnóstico y diseño siguen válidos, sin duplicación nueva entre las 29 tools agregadas. Bug de versión fija en `list_capabilities` corregido (`helpers/version.py` es ahora la única fuente de verdad). |
| 2026-09-05 | 100 | Se removieron 3 tools de SRI Saiku (`srienlinea.sri.gob.ec` confirmado inalcanzable desde tres entornos distintos). |
| 2026-09-05 | 102 | Se agregaron 2 tools de ARCSA (`list_arcsa_categorias`, `get_arcsa_categoria_archivos`). |
| 2026-09-10 | 115 | +13: BCE Cuentas Nacionales (2), calendario de publicaciones BCE (1), SENESCYT SIAU + Biblioteca (3), CEPALSTAT (2), Gacetas de Inmunoprevenibles del MSP (1). Ver auditoría 2026-09-11 abajo para la verificación directa contra el código, no solo un barrido nombre por nombre. |
| 2026-09-12 | 113 | Fase 0 ejecutada: `list_recent_datasets` fusionado en `search_datasets(sort="recent")`; `search_arcotel_boletines`/`search_arcotel_reportes_mensuales` fusionados en `search_arcotel(tipo=...)`. `list_capabilities` se mantiene como alias (regla 1, período de transición) — sus instrucciones generales ya viven en `MCPServer(instructions=...)`. El trío de aviación (METAR/NOTAM/SIGMET) se evaluó y **no** se fusionó: sus formas de respuesta difieren de verdad (SIGMET no tiene `designador`, y los campos `reportes`/`notams`/`sigmets` no son intercambiables) — fusionarlos habría producido exactamente el antipatrón de argumentos opcionales y respuesta de forma variable que la regla 4 ya prohíbe para otros casos. |
| 2026-09-27 | 109 | 121 → 109: 14 tools de archivos institucionales fusionadas en `list_archivo_secciones`/`get_archivo_seccion` (ver "Ejecución 2026-09-27"). Entre 09-12 y 09-27 el conteo había subido a 121 con fuentes nuevas (energía, aviación, IESS...). |

**Patrón ya en uso para no agregar tools por fuente nueva:** la ampliación
de `source=` a `"iadb"` en los tools CKAN genéricos existentes, y el nuevo
parámetro `query` en `get_organization_info` (en vez de tools nuevos
por-organización para SRI/MEF genéricos) — ver docs/research/pasadas-23-30.md § Vigésimo
sexta pasada. Es exactamente la recomendación de "preferir un tool
parametrizada sobre duplicar la superficie pública" ya aplicada dos veces.

## Conclusión corta

El número bruto no es, por sí solo, un problema de MCP: `tools/list` admite
paginación y la especificación no fija un máximo pequeño. El problema real es
la forma de describir y devolver esas tools — todas aceptan `format: str` y
devuelven `str`, sin `title`, sin anotaciones, sin schema de entrada
tipado, y sin distinguir un tool de solo-lectura de una que escribe
artefactos locales.

**Sobre si 115 es demasiado (pregunta directa de Daniel, 2026-09-11):**
auditoría dirigida contra el código (no solo un barrido nombre-por-nombre)
encontró **exactamente 2 duplicados reales**, sin cambios respecto a la
revisión original. 115 tools cubriendo 115 endpoints genuinamente distintos
de un panorama de datos gubernamentales fragmentado es, hasta donde se pudo
verificar, un conteo honesto — no hay una bolsa grande de redundancia
escondida. La recomendación sigue siendo la misma: mantener las capacidades
específicas de cada fuente, reducir solo donde hay duplicación clara, y
resolver la fatiga de navegación con perfiles + mejores descripciones, no
con una purga arbitraria.

## Auditoría de redundancia real (2026-09-11)

Daniel pidió verificar directamente, no confiar en el resumen de la
revisión anterior. Se re-auditó el cluster más grande (BCE, 14 tools) leyendo
el código y RESEARCH.md directamente, más un barrido de nombres sobre las
115 tools completas.

**Los 2 duplicados reales ya identificados siguen siendo los únicos:**
1. `search_datasets` / `list_recent_datasets` — mismo catálogo, la segunda
   solo cambia el criterio de orden.
2. `list_capabilities` — repite información ya disponible en el recurso
   `ecuador://fuentes`.

**Cluster BCE (14 tools) — la superposición aparente está resuelta con
evidencia dura, no es descuido:**

- `search_bce_indices` cubre remesas, precios de comercio exterior y
  boletines monetarios semanales *por nombre* entre sus ~35 páginas
  "índice" — a primera vista se solapa con `search_bce_remesas`,
  `search_bce_precios_comex` y `search_bce_publicaciones`. Investigado a
  fondo en cada caso:
  - Remesas: la página índice es un *boletín analítico* (comentario,
    distinto artefacto), no la serie cruda que `search_bce_remesas` ya
    expone. Mantenidos separados a propósito.
  - Precios de comercio exterior: `search_bce_precios_comex` fue
    construido tras confirmar en vivo que sus dos páginas fuente no
    aparecen en el descubrimiento de `search_bce_indices` (sus slugs no
    terminan en "-indice(s)") y exponen desagregación por producto que no
    existe en ningún otro lado del proyecto. Una tercera página candidata
    (serie histórica IPX/IPM/ITI) fue investigada y **descartada
    explícitamente** tras cruzar valores exactos en vivo con BCEData
    (ITI, IPX idénticos salvo ruido de precisión de punto flotante) —
    hubiera sido un duplicado puro.
  - Boletines monetarios semanales: `bce_indices_client.py` ya excluyó
    activamente una página duplicada (`reporte-monetario-semanal`,
    mismo conteo de archivos y rango de años que
    `reporte-monetario-semanal-indices`). El solape restante entre
    `search_bce_indices` (archivo histórico completo de una serie) y
    `search_bce_publicaciones` (ventana rodante de ~30 publicaciones
    recientes de tipos mixtos) es un solape de *contenido*, no de
    *tool* — ambas herramientas sirven propósitos distintos (archivo
    completo de una serie vs. panorama de qué se publicó últimamente) y
    la misma publicación puede aparecer en ambas legítimamente. No hay
    nada que fusionar aquí sin perder una de las dos funciones.
- Ningún otro tool de BCE se superpone: BCEData, IEM, indicadores
  diarios/mensuales y Cuentas Nacionales están explícitamente delimitados en
  sus propios docstrings contra los otros tres.

**Dos candidatos de fusión nuevos, encontrados en esta pasada — no son
duplicados, son hermanos con la misma forma de parámetros:**

| Candidato | Forma actual | Fusión posible |
|---|---|---|
| `get_metar(designador)`, `get_notam(designador)`, `get_sigmet()` | 3 tools DGAC, firma casi idéntica | Hecho: `get_aviso_aeronautico(tipo, designador="")` |
| `search_arcotel_boletines(query)`, `search_arcotel_reportes_mensuales(query)` | 2 tools ARCOTEL, firma idéntica | `search_arcotel(tipo, query="")` |

Ejecutar estas dos fusiones bajaría el conteo en hasta 3 (115 → 112), sumado
a las 2 reducciones ya planeadas (→ 110). Es un ahorro real pero modesto —
no cambia la conclusión de que la cantidad bruta no es el problema central.

**Un tercer candidato investigado y descartado, por completitud:**
`search_infomies_bases_mensuales` (`serie`, `anio`) vs.
`search_infomies_boletines_zonales` (`modo`, `zona`, `anio`) — parámetros
genuinamente distintos. Fusionarlos produciría exactamente el patrón que la
regla 4 más abajo ya prohíbe: argumentos opcionales según el caso y
respuestas de forma variable. Se mantienen separados.

## Arquitectura propuesta

Un solo repositorio puede contener dos perfiles del mismo servidor:

```text
Perfil público
  Herramientas de búsqueda y consulta de datos
  Solo lectura para el usuario final

Perfil de mantenimiento
  audit_bce_catalog
  compare_bce_sources
  Otras herramientas operativas futuras
```

Los dos perfiles comparten `helpers/`, clientes, pruebas y modelos. Solo cambia
qué tools se registran en cada instancia `FastMCP`.

En producción podrían ser dos servicios del mismo contenedor:

```text
mcp-public       → endpoint público
mcp-maintenance  → endpoint local o protegido para el operador
```

La separación no borra ni duplica la lógica. Evita que una persona que busca un
dataset tenga que ver herramientas que auditan catálogos o guardan snapshots.
Además, `audit_bce_catalog` y `compare_bce_sources` pueden escribir artefactos
locales, por lo que no deben tratarse igual que una consulta pública.

## Reducciones recomendadas

### 1. Retirar `list_capabilities` de la superficie pública

Trasladar las instrucciones generales a `FastMCP(instructions=...)` y conservar
`ecuador://fuentes` como catálogo estructurado. Para no romper clientes viejos,
se puede mantener el tool como alias durante una versión y después retirarlo.

### 2. Integrar datasets recientes en `search_datasets`

Usar una sola tool con un criterio de orden explícito, por ejemplo:

```text
search_datasets(query="", sort="recent")
```

La respuesta debería tener el mismo formato en ambos casos. Esto elimina una
duplicación real, no solo dos nombres parecidos.

### 3. Separar los tools de mantenimiento

Mover `audit_bce_catalog` y `compare_bce_sources` a la instancia de
mantenimiento. Siguen disponibles en el repositorio y para el operador, pero
no aparecen en el menú público.

### 4. No fusionar todos los pares `list`/`get`

Estos pares suelen representar un flujo lógico de dos pasos:

```text
list_sipa_modulos() → get_sipa_modulo_archivos("economico")
```

Fusionarlos normalmente produce un tool con argumentos opcionales, respuestas
de varios tipos y reglas difíciles de explicar. Se mantienen separados, en
particular para SIPA, Superbancos, Contraloría y BCEData/IEM.

### 5. (Opcional, bajo impacto) Fusionar hermanos de forma idéntica

Ver la tabla de la auditoría 2026-09-11 arriba: aviación (METAR/NOTAM/SIGMET)
y ARCOTEL (boletines/reportes mensuales) son candidatos porque comparten
firma exacta, no porque haya evidencia de fusión previa. A diferencia de la
regla 4, esto no es un flujo de dos pasos — es la misma pregunta
("dame el reporte de tipo X") repetida tres o dos veces. Evaluar caso por
caso si el nombre específico (ej. `get_metar`, término estándar de aviación
que un modelo reconoce sin ayuda) vale más que el ahorro de un tool.

## Armonización de nombres

Los nombres existentes deben conservarse para no romper clientes. Para tools
nuevas, usar una convención consistente y orientada a la tarea:

```text
search   → descubrir
list     → enumerar opciones
get      → obtener un elemento identificado
query    → consultar valores
preview  → leer una muestra
download → obtener un archivo
audit    → revisar el estado del sistema
```

También conviene definir una convención para tools nuevos, preferiblemente con
la fuente primero, como `bce.search_indicators` o `sri.search_ruc`. No se debe
renombrar toda la API actual en un solo cambio.

Cada tool nuevo debería tener un `title` legible en español y una descripción
que indique qué hace, cuándo usarla, qué no devuelve y cuáles son sus límites.

## Esquemas de entrada

Las firmas deben ayudar al cliente a construir una llamada válida, no aceptar
cualquier texto y corregirlo solo después. La migración debería usar:

- `Literal["nacional", "cuenca", "latacunga", "iadb"]` para fuentes cerradas
  (el conjunto real ya creció a 4 valores — ver Historial de conteos).
- `Literal["text", "json"]` mientras exista compatibilidad con `format`.
- `Annotated` y `Field` para describir y limitar `limit`, `rows`, `page_size` y
  otros parámetros numéricos.
- Modelos tipados para argumentos complejos, como filtros de consultas.

Los límites deben seguir existiendo en el código aunque estén declarados en el
schema. El schema ayuda a la IA; la validación del servidor sigue siendo la
protección real.

## Resultados y contrato de respuesta

El contrato actual de `metadatos` es un buen punto de partida, pero está dentro
de respuestas textuales. La migración recomendada es:

1. Definir modelos de resultado con `TypedDict`, dataclasses o Pydantic.
2. Devolver objetos JSON estructurados con `outputSchema` y
   `structuredContent`.
3. Mantener una representación textual compatible durante la transición.
4. Retirar gradualmente `format` cuando los clientes ya consuman el resultado
   estructurado.

Cada resultado debería conservar, cuando corresponda, fuente, URL, fecha de
consulta, fecha de corte, frescura, cobertura, límites y nombre del esquema.

## Anotaciones MCP y errores

Los tools de consulta pública deberían indicar que son de solo lectura y, en
general, trabajan sobre catálogos cerrados. Los tools que guardan snapshots o
colas de revisión deben tener un tratamiento distinto y permanecer en el perfil
de mantenimiento. Las anotaciones son pistas para el cliente, no sustituyen la
seguridad.

Los errores de API, validación y límites deben llegar como errores de ejecución
MCP (`isError: true`), no como una cadena que parece una respuesta exitosa. Así
el modelo puede distinguir "no hubo resultados" de "la consulta falló" y
corregir sus argumentos.

## Plan de ejecución

Cuatro fases, cada una entregable de forma independiente — no es necesario
completar una fase entera antes de que el proyecto obtenga valor de ella.
Cada fase lista qué cambia, en qué archivos, y cómo se verifica.

### Fase 0 — Reducciones de bajo riesgo (1-2 sesiones) — ejecutada 2026-09-12

La única fase que borra o fusiona tools. Todo lo demás es aditivo (schemas,
anotaciones) y no rompe nada existente.

1. ~~Retirar `list_capabilities` del perfil público (regla 1).~~ Sin perfiles
   todavía (Fase 1 no ejecutada), se dejó como alias de compatibilidad y se
   movieron las instrucciones generales a `MCPServer(instructions=...)` en
   `main.py`. Retirar el tool en sí queda pendiente de la Fase 1.
2. Fusionado `list_recent_datasets` en `search_datasets(sort="recent")`
   (regla 2). Archivos: `tools/search_datasets.py` (ahora acepta `sort` y
   `query` opcional); `tools/list_recent_datasets.py` eliminado;
   `tools/__init__.py` y `resources/catalog.py` actualizados.
3. Fusionado el par ARCOTEL (regla 5) en `search_arcotel(tipo, query)` —
   firma y forma de respuesta eran idénticas entre las dos, sin
   antipatrón. Archivos: `tools/search_arcotel.py` (nuevo),
   `tools/search_arcotel_boletines.py` y
   `tools/search_arcotel_reportes_mensuales.py` eliminados.
   **No** se fusionó el trío de aviación (METAR/NOTAM/SIGMET): a diferencia
   de ARCOTEL, sus respuestas tienen formas genuinamente distintas
   (`designador` ausente en SIGMET; campos `reportes`/`notams`/`sigmets` no
   intercambiables) — fusionarlos habría violado la regla 4 en vez de
   aplicar la regla 5.
4. Verificación: `uv run pytest`, conteo de tools actualizado en el
   Historial de conteos (115 → 113), `scripts/smoke_e2e.py` actualizado
   para el tool renombrado.

Resultado: 115 → 113. El ahorro de 3 (a 110) vía aviación no se tomó — ver
justificación en el punto 3.

### Fase 1 — Perfiles público / mantenimiento (1 sesión) — ejecutada 2026-09-12

1. `audit_bce_catalog` y `compare_bce_sources` movidos a
   `register_maintenance_tools(mcp)`, separado de `register_tools(mcp)`
   (regla 3). `helpers/` y la lógica de ambos tools no se tocaron.
   Archivo: `tools/__init__.py`.
2. Mecanismo elegido: **flag de arranque en el mismo proceso**, no proceso
   separado por defecto — env var `MCP_PROFILE` (`public` | `maintenance` |
   `all`, default `all`) leída en `main.py` vía
   `helpers/env_config.get_mcp_profile()`. `all` reproduce exactamente el
   comportamiento anterior a esta fase, así que un despliegue existente que
   no fije `MCP_PROFILE` no cambia. `docker-compose.yml` gana un segundo
   servicio `mcp-maintenance` bajo el `profiles: ["maintenance"]` propio de
   Compose (no arranca con `docker compose up`, solo con
   `docker compose --profile maintenance up mcp-maintenance`), en su propio
   puerto (`MCP_MAINTENANCE_PORT`, default 8001) y con su propio
   `MCP_MAINTENANCE_AUTH_TOKEN`, compartiendo el volumen `supercias_data`
   con `mcp` porque ahí viven los snapshots/reportes que ambos tools
   escriben. `Dockerfile` no cambió — misma imagen para ambos servicios.
3. Verificación: con `MCP_PROFILE=public`, `tools/list` devuelve 111 tools
   sin `audit_bce_catalog`/`compare_bce_sources`; con `MCP_PROFILE=maintenance`
   devuelve exactamente esos 2; sin la variable (o `all`), devuelve los 113
   de siempre. `uv run pytest` (661 tests) sin cambios.

### Fase 2 — Metadatos de tool (2-3 sesiones, incremental por fuente)

No requiere tocar lógica de negocio — solo las firmas y docstrings de
`tools/*.py`. Puede hacerse fuente por fuente sin bloquear el resto.

1. Agregar `title` legible en español a cada tool.
2. Migrar `source: str` a `Literal["nacional", "cuenca", "latacunga", "iadb"]`
   (y equivalentes para cualquier otro parámetro con un conjunto cerrado de
   valores) sin cambiar el comportamiento en runtime.
3. Agregar anotaciones MCP (solo-lectura vs. escribe artefactos) — todas
   los tools públicos son solo-lectura salvo que se documente lo contrario.
4. Verificación: `tools/list` expone `title` y anotaciones para el 100% de
   los tools públicos; test de regresión que falla si un tool nuevo no
   declara `title`.

### Fase 3 — Contrato de respuesta estructurado (varias sesiones, la más grande)

La migración de mayor alcance — tocar cada `tools/*.py` para devolver
`structuredContent` además de texto. Diseñada para hacerse en paralelo con
trabajo de fuentes nuevas, no como un bloque dedicado.

1. Definir el modelo base de resultado (fuente, URL, fecha de consulta,
   fecha de corte, límites) como un `TypedDict`/dataclass compartido en
   `helpers/format_out.py` o un módulo nuevo.
2. Migrar una fuente piloto completa (sugerido: BCE, ya tiene el contrato
   `metadatos` más maduro) a `outputSchema` + `structuredContent`,
   manteniendo `format="text"` como salida legada.
3. Reemplazar errores de aplicación devueltos como string por errores de
   ejecución MCP (`isError: true`) — empezar por la misma fuente piloto.
4. Repetir por fuente, sin fecha límite fija — cada fuente migrada es una
   mejora entregada, no depende de que las demás también migren.
5. Retirar `format` (o dejarlo como alias de solo-texto) solo después de
   que los clientes reales del proyecto confirmen que consumen el resultado
   estructurado.

Antes de retirar más tools en cualquier fase conviene medir llamadas reales,
errores de selección y herramientas que nunca se usan. No se debe reducir la
superficie únicamente para alcanzar un número arbitrario.

## Medición de la superficie ya migrada (2026-09-18)

Las fases 0-3 se publicaron en 0.8.9. Esta sección mide el resultado real
contra el servidor, no contra el plan — todas las cifras salen de levantar
`main.py` con `MCP_PROFILE=all` (113 tools) y leer `tools/list`.

| Métrica | Valor medido | Cómo se midió |
|---|---|---|
| Tamaño de `tools/list` | 188.352 caracteres de JSON (≈47.000 tokens con la aproximación de 4 caracteres/token) | Suma de `model_dump()` de las 113 tools |
| Tamaño por tool | mediana 1.616 caracteres; las mayores entre 2.363 y 3.189 (`search_sipa_geoportal_capas`, `search_mef_fiscal`, `search_datasets`) | Mismo dump, por tool |
| `title` y anotaciones | 113/113 | Fase 2, ya completa |
| `outputSchema` útil | 0/113 — las 113 publican `{"type": "object", "additionalProperties": true}` | Fase 3 entregó `structuredContent`, pero la anotación de retorno es `dict[str, Any]`, así que el SDK no puede derivar forma |
| Contrato `metadatos` | 4/113 (`search_bce_iem`, `get_bce_iem_table`, `audit_bce_catalog`, `compare_bce_sources`) | `rg -l with_response_metadata` |
| Cobertura del smoke en vivo | 43/113 tools (38%), 70 sin ninguna llamada real | Nombres de tool citados en `scripts/smoke_e2e.py` cruzados con `tools/list` |

Dos conclusiones nuevas, ninguna visible antes de medir:

1. **El costo de contexto pasó a ser el problema real, no el conteo.** La
   conclusión de 2026-09-11 ("115 tools no es el problema, la forma de
   describirlas sí") sigue siendo correcta, pero las descripciones que
   resolvieron la fatiga de selección ahora cuestan ~47k tokens en cada
   conversación, antes de la primera pregunta del usuario. En un cliente de
   200k de contexto eso es ~24% gastado en el menú.
2. **`structuredContent` sin `outputSchema` real es la mitad del contrato.**
   Un agente recibe el objeto pero no puede saber su forma antes de llamar,
   que era justamente el objetivo de la fase 3. El SDK ya deriva el schema
   del tipo de retorno (`mcp/server/mcpserver/utilities/func_metadata.py`),
   así que el arreglo es tipar el retorno, no escribir schemas a mano.

### Fase 4 — Presupuesto de contexto de `tools/list`

Objetivo medible: bajar de ~188k caracteres a <60k sin perder capacidades.

1. Descripción en dos niveles: docstring corto (qué hace, cuándo usarla, qué
   no devuelve) en el tool, y el detalle largo (tabla de parámetros,
   ejemplos, límites de la fuente) movido a `docs/TOOLS.md` y al recurso
   `ecuador://fuentes`, que ya existe y no se cobra por conversación.
2. Perfiles por dominio sobre el mecanismo que la fase 1 ya construyó:
   extender `MCP_PROFILE` de `public|maintenance|all` a toolsets
   (`ckan`, `bce`, `salud`, `geo`, `empresas`...), de modo que un cliente que
   solo necesita datos económicos no pague las 113. `MCPServer.remove_tool`
   existe en el SDK, así que también permite activación dinámica.
3. Verificación: test de regresión que falle si `tools/list` supera el
   presupuesto de caracteres acordado — la misma forma de gate que
   `tests/test_tool_metadata.py` usa para `title`.

### Fase 5 — `outputSchema` real

1. Definir modelos de resultado por *familia*, no por tool: búsqueda
   paginada, listado de opciones, listado de archivos, serie temporal,
   preview tabular, documento. Son 6 formas que cubren las 113 tools.
2. Tipar el retorno de cada tool con el `TypedDict` de su familia en vez de
   `dict[str, Any]`; el SDK publica el schema derivado sin tocar la lógica.
3. Extender el envoltorio `metadatos` de `helpers/response_contract.py` a
   esas familias (hoy 4/113), que es el paso que la fila "Contrato de
   respuesta para agentes" del ROADMAP dejó pendiente.

### Fase 6 — Tamaño de respuesta, paginación y enlaces

`search_datasets` reenvía los objetos CKAN completos a `structuredContent`
sin recortar campos ni límite de bytes: una búsqueda de 20 filas puede
devolver cientos de KB donde el texto equivalente recorta las notas a 200
caracteres. Es el mismo patrón en los tools de catálogo de otras fuentes.

1. Lista blanca de campos por familia y un parámetro `campos`
   (`minimo`/`completo`) para pedir el objeto crudo explícitamente.
2. Tope de bytes por respuesta con truncamiento declarado en `metadatos`
   (cuántas filas se omitieron y cómo pedir el resto), en vez de depender de
   que el cliente aguante.
3. Cursor de paginación uniforme entre tools, y `resource_link` para
   archivos grandes en vez de inline.

### Fase 7 — Capa HTTP compartida y caché persistente

32 de los 69 módulos de `helpers/` usan `httpx` directamente, con timeouts
dispersos (25s, 30s, 120s) y sin política común de reintento: la escalera de
reintentos TLS (`helpers/tls.py`) está compartida, pero el manejo de 429 con
`Retry-After` y cooldown solo existe en `helpers/sources/sercop_client.py`, y
`AsyncHTTPTransport(retries=2)` solo en `helpers/sources/gobec_client.py`.

1. Promover el patrón de SERCOP a un cliente compartido (factory con
   timeout por perfil de fuente, backoff ante 429/5xx, pooling reutilizado,
   cooldown por host) y migrar fuente por fuente, sin big bang.
2. Caché con persistencia: `helpers/cache.py` es TTL en memoria, así que
   cada reinicio vuelve a raspar catálogos caros (índices del BCE, ~1.660
   documentos de la Biblioteca de SGR, 312 archivos de Superbancos). Un
   caché en disco por URL con revalidación `ETag`/`Last-Modified` es
   prerequisito real de la fila "Operación 24/7" del ROADMAP.

### Fase 8 — Telemetría de uso

Esta revisión repite desde su primera versión que no se deben retirar tools
sin medir llamadas reales, y el servidor todavía no registra ninguna. Un
contador por tool (llamadas, latencia p50/p95, tasa de error, fuente
degradada) expuesto en un endpoint local estilo Prometheus convierte esa
recomendación en algo accionable, y es también lo que diría qué tools entran
en cada perfil de la fase 4.

## Ejecución 2026-09-27: fases 4 (primer paso) y 8, y fusión de archivos

Motivo inmediato: el puntaje de Glama marcó "Tool Count 1/5" (121 tools),
y la medición de 2026-09-18 ya había mostrado que el costo real era el
tamaño de `tools/list`, no el número.

| Métrica | Antes (121 tools) | Después (109 tools) |
|---|---|---|
| `tools/list` (JSON) | 199.151 caracteres (≈50k tokens) | 66.125 caracteres (≈16,5k tokens) |
| Descripciones | 121.662 | 15.512 |
| `inputSchema` | 39.453 | 26.337 |
| `outputSchema` | 10.984 | 5.232 |

1. **Fusión de archivos institucionales (nueva, no estaba en el plan).**
   14 tools — los pares `list_*`/`get_*` de ARCSA, Superbancos, SEPS,
   INEVAL, Biblioteca SGR, Biblioteca de Educación Superior y SIPA — pasan
   a `list_archivo_secciones(fuente)` y `get_archivo_seccion(fuente,
   seccion)`. No contradice la regla 4: no se fusionan los dos pasos de una
   fuente, sino la misma pareja repetida entre fuentes con idéntica forma
   de respuesta (verificado contra los clientes), igual que `source=` en
   los tools CKAN. IESS queda fuera: su `get` lleva filtros propios
   (`anio` obligatorio para auditorías, `query`), justo lo que la regla 4
   prohíbe mezclar.
2. **Fase 4, paso 1 (descripciones en dos niveles).** Cada tool declara un
   `description=` corto (mediana 141 caracteres, máximo 350 por test); el
   docstring completo sigue en el código y se sirve bajo demanda en el
   recurso `ecuador://herramientas/{nombre}` (registrado por `log_tool`).
   Lo que casi todos los docstrings repetían (valores de `source`,
   `format`, "devuelve enlaces, tope de 5 MB") pasa una sola vez a las
   instrucciones del servidor. `helpers/mcp_server.EcuadorMCPServer` quita
   los `title` que pydantic genera en cada schema. Gate:
   `tests/test_tools_list_budget.py` (80k caracteres).
3. **Fase 8 (telemetría).** `log_tool` registra nombre, resultado y
   duración de cada llamada (nunca argumentos): `/usage` en HTTP, y
   `usage.jsonl` con `ECUADOR_MCP_USAGE_LOG=1`, resumido por
   `scripts/usage_report.py` (incluye los tools nunca llamados). Es la
   evidencia que esta revisión exige antes de retirar más tools o de
   definir perfiles por dominio (resto de la fase 4).

Pendiente: perfiles por dominio (fase 4, paso 2) una vez haya datos de
uso; fases 5-7 sin cambios.

## Ejecución 2026-09-28: descripciones de parámetros y fusiones rápidas (0.10.0)

Resultado de 0.9.x en Glama: "Tool Count 1/5" sin cambios con 109 tools, y
la calidad por tool bajó de A (4,5) a B (3,5). El motivo, según su propio
diagnóstico: "schema description coverage 0%" — al acortar las
descripciones desapareció la única documentación de parámetros.

1. **Parámetros documentados en el schema.** `EcuadorMCPServer` añade a cada
   propiedad la primera oración de su entrada en `Args` (363/363, con test).
   Cuesta ~14k caracteres; vale la pena porque es justo lo que los clientes
   muestran al elegir argumentos.
2. **Fusiones rápidas** (mismo criterio que la de archivos institucionales:
   misma llamada, misma forma de respuesta, clientes intactos):
   `search_archivos` (11 buscadores de enlaces a archivos), `search_cortes`/
   `get_cortes_horarios` (EEQ, Centrosur), `search_capas_geo`/
   `get_capa_geo_datos` (INAMHI, MAG), `search_bce_paginas`/
   `get_bce_pagina_archivos` (índices, Cuentas Nacionales). Se dejaron
   fuera BIINEC (registros de catálogo, no archivos) y el snapshot de
   energia-ecuador (otra forma de fila).
3. **Perfil `public` por defecto** y retiro de `list_capabilities`.

| Métrica | 0.8.13 | 0.10.0 |
|---|---|---|
| Tools (perfil por defecto) | 121 | 90 |
| `tools/list` en el cable | ≈199k caracteres | ≈80k caracteres |
| Parámetros con descripción | 0/363 | 100% |

**Decisión:** no se hará el cambio estructural (núcleo pequeño por defecto
con dominios opcionales, activación dinámica o servidores separados). El
puntaje de "Tool Count" de Glama probablemente siga bajo con 90 tools; se
acepta a cambio de que un cliente con la configuración por defecto vea
todas las fuentes.

## Ejecución 2026-11-04: fases 5 y 7 (primer paso)

**Fase 5, hecha.** Las 85 tools anotan su retorno como
`Annotated[CallToolResult, Resultado<Familia>]` con seis familias
(`helpers/result_types.py`): búsqueda, listado, archivos, serie, tabla y
ficha. El SDK publica el schema y valida `structuredContent` en cada
llamada. Los campos del cuerpo están tipados `Any` y las familias aceptan
claves extra a propósito: la clave de la lista cambia por fuente
(`companias`, `indicadores`, `archivos`…) y un schema estricto convertiría
un campo nuevo inofensivo en una llamada fallida. Lo garantizado es
`metadatos`: `render_structured` lo completa para toda respuesta que no lo
traiga (`helpers/response_contract.ensure_response_metadata`), con el nombre
del tool que `log_tool` deja en un `ContextVar`.

El schema completo de pydantic repite un bloque `$defs` de ~800 caracteres
por tool y llevó `tools/list` de ~95k a 222k caracteres, más que el doble
del presupuesto de la fase 4. `compact_output_schema` publica solo lo que
un agente necesita: `metadatos` requerido con `contrato` constante y los
nombres de las claves compartidas de la familia. Resultado: 97k de 110k.
El detalle de `metadatos` queda documentado en `helpers/result_types.py` y
se valida igual en el servidor.

**Fase 6, hecha salvo la lista blanca de campos (2026-11-07).**
`render_structured` aplica a toda respuesta un tope de bytes uniforme
(`ECUADOR_MCP_MAX_RESPONSE_BYTES`, 200 KB por defecto; `search_datasets`
mantiene su tope propio de 60 KB): pasado el tope recorta la lista
principal y lo declara en `metadatos.truncado`. `metadatos.paginacion`
describe en una sola forma (`estilo` offset o page, `actual`, `total`,
`hay_mas`, `siguiente`) lo que cada tool ya dice de su paginación, sin
adivinar: se omite cuando la respuesta no lo dice. Las listas de archivos
(`archivos`, `files`, `resources`) salen además como bloques
`resource_link` (hasta 25) después del bloque de texto, con el payload JSON
intacto. La lista blanca de campos con un parámetro `campos` queda fuera:
la regla de este documento rechaza parámetros que cambian la forma de la
respuesta, y el tope de bytes ya acota el riesgo de tamaño.

**Respuesta obsoleta ante caídas.** Los cachés `TtlCache` guardan una
entrada vencida 7 días más (`stale_seconds`); `get` nunca la devuelve, pero
`serve_stale` sí, cuando la consulta fresca falla. Los catálogos
persistidos (índices y catálogo IEM del BCE, árbol BCEData, árbol
CEPALSTAT, temas y categorías del INEC, índice de SITREP y Biblioteca de la
SGR, secciones de Superbancos) responden así con la última copia buena, y
el sobre lo dice: `metadatos.frescura = "obsoleta"` y
`metadatos.respuesta_obsoleta` (`datos_de`, `catalogos`, `motivo`).

**Fase 7, primer paso.** `helpers/http_client.py` promueve el patrón de
SERCOP: `new_client` (timeout por perfil `rapido`/`normal`/`lento` =
15/30/120 s, User-Agent, proxy geográfico) y `get_with_retry` (reintento
ante errores de transporte y 429/500/502/503/504, `Retry-After` en segundos
o fecha HTTP acotado a 1-20 s, cooldown por host tras 429 repetidos).
SERCOP es el primer cliente migrado; el resto sigue con `httpx` directo y
se migra fuente por fuente. `TtlCache(persist=...)` escribe en
`data_dir()/cache/<nombre>.json` con vencimiento en hora de reloj, de modo
que un reinicio no alarga la vida de una entrada; solo guarda valores que
sobreviven un viaje de ida y vuelta por JSON. No hay revalidación
`ETag`/`Last-Modified` todavía: los catálogos activados se rearman al
vencer su TTL.

## Fuentes oficiales consultadas

- [MCP Tools, especificación 2025-11-25](https://modelcontextprotocol.io/specification/2025-11-25/server/tools)
- [MCP Schema: instrucciones del servidor](https://modelcontextprotocol.io/specification/2025-11-25/schema)
- [MCP Server overview: tools, resources y prompts](https://modelcontextprotocol.io/specification/2025-11-25/server/index)
- [Documentación del SDK oficial de Python sobre tools y schemas](https://github.com/modelcontextprotocol/python-sdk/blob/main/docs/servers/tools.md)
- [Server instructions, blog oficial de MCP](https://blog.modelcontextprotocol.io/posts/2025-11-03-using-server-instructions/)
