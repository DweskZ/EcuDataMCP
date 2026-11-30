# Research — Verificaciones técnicas y de cifras

Parte de [RESEARCH.md](../RESEARCH.md), el índice de las notas de investigación.

## Verificaciones técnicas de calidad

### Búsqueda semántica

`search_datasets` pasa directo a búsqueda por palabra clave de CKAN, que
en general es débil frente al catálogo completo (consultas de una sola
palabra sin sinónimos ni relación semántica con el contenido real).
**Corrección 2026-08-27:** el ejemplo original de este ítem ("cacao"
devuelve muy pocos resultados) no se reprodujo verificando de nuevo contra
el portal real — `search_datasets(query="cacao")` y
`search_datasets(query="MPCEIP")` devuelven correctamente los 3 y 8
datasets relevantes respectivamente, incluyendo el dataset de precios FOB
de cacao del MPCEIP. La afirmación de que esta consulta específica fallaba
había quedado desactualizada (o nunca se verificó correctamente) y de paso
se repitió sin verificar en las notas de `detect_series_pattern` — corregido
ahí también. El problema de fondo (búsqueda por palabra clave sin
comprensión semántica) sigue siendo real y motiva el ítem en ROADMAP.md,
solo que sin este ejemplo concreto.

### `detect_series_pattern` — verificación end-to-end

Agregado 2026-08-27: nuevo tool `detect_series_pattern`. Toma el grupo de
recursos con nombre de serie periódica que ya detecta
`list_dataset_resources` (`possible_periodic_series`), descarga los dos
más recientes (hasta 500 filas c/u), busca una columna de fecha/período
por nombre de encabezado (`fecha`, `mes`, `año`, `periodo`, `semana`, ...)
y compara qué valores de período aparecen en ambos archivos. Solapamiento
alto → `acumulado` (el archivo nuevo ya incluye los períodos del anterior,
basta con leer el más reciente); solapamiento casi nulo → `incremental`
(cada archivo cubre un período distinto, hay que combinarlos); si no hay
solapamiento claro o no se detecta ninguna columna de período, devuelve
`indeterminado` en vez de adivinar.

**Verificado 2026-08-27 contra el portal real**
(`base-de-datos-seguro-desempleo` de IESS) — encontrados y corregidos dos
bugs reales durante la verificación, no solo confirmación:

1. Los CSV de IESS traen 1-3 filas de título/banner antes del encabezado
   real (ej. `Monto pagado y numero de beneficiarios 2026` en la fila 1,
   encabezado real `Mes,Monto pagado,...` en la fila 2). `preview_csv`
   siempre trata la fila 0 como encabezado, así que la columna de período
   quedaba invisible. Nueva función `_locate_header_row` escanea las
   primeras filas buscando una que luzca a encabezado real y contenga una
   palabra clave de período.
2. **Hallazgo más serio:** recursos con nombre casi idéntico (`Pagos
   Desempleo Marzo/Abril/Mayo/Junio 2026`) cambian de formato interno
   entre meses sin aviso — unos meses traen el detalle por
   provincia/género (`Mes,Tipo Pago,Provincia,Genero,...`, mes como código
   numérico `"5"`), otros el resumen mensual acumulado
   (`Mes,Monto pagado,...`, mes como palabra `"junio"`). Comparar
   períodos entre dos archivos así da 0% de solapamiento — la heurística
   original lo hubiera reportado como `incremental` con confianza, una
   conclusión técnicamente calculada pero engañosa (el problema real es
   que no son el mismo tipo de reporte, no que cubran períodos
   distintos). Nueva función `_schema_mismatch` compara el conjunto de
   encabezados de ambos archivos antes de confiar en el solapamiento de
   períodos; si comparten menos de la mitad de sus columnas, la
   clasificación se fuerza a `indeterminado` con motivo
   `esquema_distinto_entre_archivos` en vez de adivinar.

**Verificado también contra MPCEIP cacao** (el otro caso motivador),
dataset `96f97d5c-394f-4be6-8046-3266d0cd5711` ("Precios referenciales FOB
para la exportación de cacao en grano"). **Nota de corrección:** durante
esta verificación se afirmó por error que `search_datasets` no encontraba
este dataset ni con "cacao" ni con "MPCEIP" — resultó ser un bug en el
script de diagnóstico usado (indexaba un `result` extra que no existe en
lo que ya devuelve `ckan_client.search_datasets`), no un problema real del
tool. Re-verificado: `search_datasets(query="cacao")` y
`search_datasets(query="MPCEIP")` encuentran este dataset correctamente
entre sus resultados. Comparando los recursos reales `MPCEIP_PRECIO
FOB_EXPORTACIONES CACAO_2023_AGOSTO.csv` vs `..._2023_SEPTIEMBRE.csv`:
`detect_series_pattern` encontró la columna de período compuesta (AÑO,
MES, SEMANA, FECHAS) y clasificó correctamente como `acumulado` (34/34
períodos de agosto = 100% también en septiembre) — coincide exactamente
con la nota de verificación e2e (el archivo de junio 2026 ya trae las 4
semanas de junio *y* los meses previos del año). Primera confirmación real
de que la clasificación en sí (no solo el rechazo seguro a adivinar)
acierta contra el portal real.

**Dos limitaciones reales de auto-detección, encontradas y corregidas en
la misma sesión de verificación:**

1. `detect_periodic_series` agrupaba solo por plantilla de dígitos, así
   que no agrupaba `..._AGOSTO.csv`/`..._SEPTIEMBRE.csv` (difieren en una
   palabra, no en un número) — hubo que pasar
   `resource_id_new`/`resource_id_old` explícitos en la primera
   verificación. Corregido: los nombres de mes en español ahora se
   normalizan al mismo placeholder que los dígitos antes de agrupar.
2. Con el agrupamiento ya corregido, `_pick_pair` (para elegir "los dos
   más recientes" del grupo) ordenaba por `last_modified` de CKAN, que
   resultó no ser confiable: el recurso de enero 2023 tenía un
   `last_modified` *posterior* al de septiembre 2023 (probable
   corrección/re-subida), así que el auto-pick elegía enero como "más
   reciente" — 8 meses al revés. Corregido: nueva función
   `period_sort_key` (en `list_dataset_resources.py`, pública para
   reutilizarse) extrae año/mes del propio nombre del recurso y ordena
   por eso primero, usando el timestamp de CKAN solo como desempate.

Con ambos fixes, `detect_series_pattern(dataset_id=...)` sin argumentos
adicionales ya funciona de punta a punta contra los dos datasets reales
que motivaron este tool: MPCEIP cacao (AGOSTO→SEPTIEMBRE 2023, `acumulado`,
34/34 períodos) e IESS desempleo (Junio→Julio 2026, `acumulado`, 13/13
períodos) — ambos auto-detectados y clasificados correctamente sin pasar
IDs a mano.

Sigue siendo una heurística de nombre de columna + solapamiento de
valores; no garantiza acierto en datasets con columnas de período con
nombres atípicos (ej. meses abreviados como "JUN"/"ABR" en vez de
"junio"/"abril", vistos en recursos MPCEIP más recientes y aún sin
cubrir), y no detecta cambios de esquema más sutiles que el umbral de 50%
de columnas en común.

---

## Verificación end-to-end de cifras (`www.datosabiertos.gob.ec`)

Cifras de referencia contra el portal, para confirmar que los tools
devuelven los números correctos, no solo que no truenan.

### SRI

`contribuyentes-activos-catastro-2025` → 2,904,355 contribuyentes en el
mes más reciente vía `sum(TOTAL)`, no `count(*)` (que da 405,794).
**Verificado 2026-08-16 contra el portal real (con VPN a LatAm, ver nota
de bloqueo geográfico):** cifras exactas — noviembre (mes más reciente)
`sum(TOTAL)` = 2,904,355, `count(*)` total = 405,794. **Hallazgo nuevo:**
el único recurso CSV del dataset (`sri_activos_2025.csv`) en realidad se
descarga como `sri_activos_2025.tar.gz` (5.4 MB comprimido) —
`preview_resource_data` ahora lo detecta correctamente (ver ítem `.tar.gz`
en ROADMAP.md), pero todavía no lo previsualiza como tabla, solo lo
ofrece vía `download_resource`.

### IESS

`base-de-datos-seguro-desempleo`, junio 2026 → 2,561 beneficiarios, USD
836,716.99, excluyendo la fila `TOTAL:` embebida en el archivo (incluirla
da exactamente el doble). **Verificado 2026-08-16:** cifras exactas.
**Hallazgo nuevo:** el dataset tiene *dos* recursos distintos con nombres
casi idénticos para el mismo mes ("Pagos Desempleo Junio 2026" y "Numero
de beneficiarios y montos pagados... a Junio 2026") — el primero es un
resumen mensual acumulado del año completo (una fila por mes desde enero),
el segundo es el detalle por provincia/género con la fila `TOTAL:` real.
Mismo tipo de ambigüedad de nombres que ya motivó el pendiente de
detección acumulado-vs-incremental — confirma que ese pendiente sigue
siendo necesario, no es un caso aislado.

### MPCEIP

Cacao → junio 2026, Grado 1 semanal: 174.77 / 168.15 / 166.28 / 188.07,
usando solo el archivo más reciente. **Verificado 2026-08-16:** cifras
exactas contra `6.-MPCEIP_PRECIO_FOB_EXPORTACIONES-CACAO_JUN_2026.xlsx`.
**Hallazgo nuevo:** ese recurso está declarado `format: CSV` en la
metadata de CKAN pero la URL real es `.xlsx`. **Corrección 2026-08-17:** a
pesar de lo que decía esta nota antes, `preview_resource_data` *no*
resolvía esto — el `format` declarado (`CSV`) se evaluaba antes que la
extensión de la URL, así que este recurso también terminaba en el parser
de CSV en vez del de XLSX. Mismo fix que el caso `.tar.gz` del SRI: ahora
la extensión de URL tiene prioridad. Confirma que confiar solo en el campo
`format` de CKAN no alcanza.

### `.xls`/`.zip` en vivo

**Verificado 2026-08-26 contra el portal real:** `.xls` funciona limpio —
`agrocalidad_centros-de-faenamiento-certificados-con-mabio_dd_2021.xls`
(resource `4d756998-8f91-4bf9-9edd-6395bac99dfe`) se previsualiza con
acentos correctamente decodificados (`ó` = `0xf3`, confirmado a nivel de
code point — lo que parecía verse mal era solo la consola de Windows, no
un bug de decodificación real). Tres hallazgos reales de `.zip` que
llevaron a fixes, no solo confirmación:

1. Un `.zip` real de 17 MB (`organizacion-territorial-cantonal.zip` y
   `mag_estimacionesprimerperiodo_2020.zip`) truncado a los 5 MB de
   descarga falla *por completo* al abrir (`zipfile.BadZipFile: File is
   not a zip file`), no de forma parcial — el directorio central de un
   `.zip` vive al final del archivo. Antes esto daba un genérico "está
   corrupto o incompleto"; ahora `preview_zip`/`preview_targz` detectan la
   verdad (`truncated=True` de la descarga) *antes* de intentar parsear y
   dan un mensaje específico apuntando a `download_resource`.
2. Un `.zip` real sin ningún archivo tabular
   (`mag_carbonoorganico_2021junio.zip`: solo `.lyr`/`.tif`/`.tif.aux.xml`,
   paquete GIS raster) hacía que `_pick_member` cayera de vuelta al primer
   archivo del `.zip` y lo forzara al parser de CSV, crasheando con un
   `csv.Error` crudo sin capturar. `_pick_member` ya no cae a "el primero
   que sea"; devuelve `None` cuando ningún miembro parece tabular, y ambos
   previews dan un mensaje claro listando los archivos reales
   encontrados.
3. `_parse_csv_bytes` no capturaba `csv.Error` en absoluto (repro real: un
   `\r` suelto sin comillas dentro de un campo) — ahora se captura y se
   traduce a un `ValueError` accionable en vez de una excepción cruda de
   Python.

### Degradación cuando el portal no responde

**Confirmado y corregido 2026-08-26:** un
`httpx.ConnectTimeout`/`ConnectError` real se puede stringificar como `""`
o `"timed out"`, sin mencionar el host — confirmado con
`str(httpx.ConnectTimeout(...))`. `helpers/ckan_client._fetch_json` ahora
distingue `HTTPStatusError` (ya trae URL+status vía `raise_for_status()`)
de `RequestError` (fallos de conexión/timeout), y en el segundo caso
levanta un `RuntimeError` que sí nombra el host y el tipo de fallo.

