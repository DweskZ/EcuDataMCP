# Benchmark: ¿cuánto ayuda EcuDataMCP a responder preguntas sobre datos de Ecuador?

Comparamos cuatro formas de responder las mismas 25 preguntas sobre datos públicos
de Ecuador (SERCOP, INEC, BCE, Supercías, IG-EPN, SNGR, SRI, IESS, CENACE, ANT y gob.ec):

| Condición | Qué puede usar el modelo |
|---|---|
| A. Modelo sin herramientas | Solo lo que sabe de memoria |
| B. Agente con búsqueda web | Búsqueda web y lectura de páginas |
| C. Agente con EcuDataMCP alojado | Solo las tools de EcuDataMCP, servidor alojado en Bogotá (Oracle) |
| D. Agente con EcuDataMCP local | Solo las tools de EcuDataMCP, servidor corriendo en una computadora con acceso a las fuentes ecuatorianas (`datosabiertos.gob.ec` le respondió) |

Corrida del 15 de diciembre de 2026, con EcuDataMCP v0.16.0.

## Resultados

| Condición | Correctas | Parciales | Sin dato | Incorrectas | Puntaje | Cita fuente oficial | Llamadas por pregunta |
|---|---|---|---|---|---|---|---|
| A. Sin herramientas | 1 | 3 | 20 | 1 | 10% | 0 de 25 | 0 |
| B. Búsqueda web | 10 | 9 | 6 | 0 | 58% | 5 de 25 | 3,8 |
| C. EcuDataMCP alojado (Bogotá) | 14 | 3 | 7 | 1 | 62% | 17 de 25 | 3,3 |
| D. EcuDataMCP local | 16 | 4 | 4 | 1 | 72% | 20 de 25 | 3,2 |

Puntaje: correcta = 2 puntos, parcial = 1, sin dato o incorrecta = 0, sobre 50 posibles.
En las 20 preguntas con respuesta de referencia verificada, los puntajes son 12,5%, 70%,
75% y 85%. El detalle por categoría está en [summary.md](summary.md).

Lo que muestran los números:

1. **Sin herramientas el modelo casi no sirve para datos recientes.** Dijo con honestidad
   que no tenía el dato en 20 de 25 preguntas, y en una (costo de la licencia de conducir)
   dio una cifra equivocada.
2. **La búsqueda web encuentra mucho, pero casi nunca en la fuente oficial.** Respondió 19
   de 25 de forma completa o parcial, pero citó una fuente oficial en solo 5: la mayoría
   de cifras vienen de prensa (Primicias, Expreso, El Comercio). No llegó a las bases de
   Supercías, del SRI ni a las tablas del BCE.
3. **Con EcuDataMCP las respuestas salen de la fuente oficial y con más detalle.** La
   condición D citó la fuente oficial en 20 de 25 preguntas y dio datos que la web no
   encontró: utilidad neta de El Rosado, representante legal de PRONACA, balanza comercial
   enero-octubre 2026 con desglose petrolero, afiliados del IESS a noviembre de 2026,
   catastro del SRI de Banco Pichincha. En Supercías, las dos condiciones con EcuDataMCP sacaron 100%.
4. **El geobloqueo le cuesta al servidor alojado 10 puntos (72% contra 62%).** Las
   preguntas que el local respondió y el alojado no: los procesos de EPMAPS (SERCOP), el
   RUC y el catastro del SRI, y los afiliados del IESS (`datosabiertos.gob.ec`).
5. **Ninguna condición resolvió bien SERCOP.** El local llegó a la base OCDS pero la
   búsqueda por texto cubre poco (EPMAPS parcial, IESS casi vacío), y no hay una tool con
   agregados nacionales ni con el monto de ínfima cuantía.

## Qué falló por geobloqueo o por la fuente

| Fuente | EcuDataMCP alojado (Bogotá) | EcuDataMCP local |
|---|---|---|
| SERCOP (OCDS) | `search_contratos`, `get_contrato_info` y `get_resumen_compras` no aparecen en el servidor alojado; la sección de contratos de `search_ecuador` agotó los 20 s | Responde (Q02 parcial) |
| `datosabiertos.gob.ec` (CKAN nacional) | 403 "fuera de Latinoamérica" aunque el servidor está en Bogotá | Responde (Q25) |
| SRI (`get_sri_ruc_info`, `search_sri_ruc`) | "depende de otro origen y ninguno respondió: render" en todos los intentos | Responde (Q20, Q21) |
| Portal de datos de Cuenca | ConnectTimeout | No se probó |
| Archivo de informes del IG-EPN (`search_informes_igepn`) | ConnectTimeout | "All connection attempts failed" |
| SGR, sección de riesgos de `search_ecuador` | Timeout de 20 s | Timeout de 20 s |
| `ant.gob.ec`, `ecu911.gob.ec` | La tool avisa que cortan el TLS; el dato se obtuvo vía INEC | Igual |
| BCE `search_indicadores_bce` | Un 503 aislado | Sin fallas |

Las fallas del IG-EPN y de la SGR ocurrieron en las dos condiciones, así que no son
atribuibles al alojamiento.

## Huecos de cobertura que encontró el benchmark

- Monto de ínfima cuantía 2026 y agregados nacionales de compras públicas (Q01, Q04).
- Ranking de proveedores por entidad en SERCOP: la búsqueda OCDS por texto casi no cubre al IESS (Q03).
- El campo costo de las fichas de trámites de gob.ec solo dice "Sí", sin monto (Q23).
- (Resuelto) `lookup_ubicacion` da una población cantonal que no es la del Censo 2022 y no dice de dónde sale; no hay tabulados cantonales del censo (Q08).
- El feed de sismos del IG-EPN solo cubre el último mes, así que no sirve para "el mayor sismo del año" (Q17).
- La lista de unidades que devuelve `get_indicador_bce` viene mal separada.

### Cambios desde la corrida (2026-12-28)

El puntaje de arriba no se ha vuelto a medir. Estos huecos ya tienen respuesta, comprobada
llamando a las tools, no con un modelo:

- **Q02 y Q03:** con el archivo anual de compras armado, `get_resumen_compras` da los procesos
  de EPMAPS de julio a septiembre de 2026 (el mayor, de USD 19.959.016,26) y los proveedores del
  IESS en 2025. A ese archivo le faltan meses de catálogo electrónico, y la respuesta lo dice.
- **Q08:** `lookup_ubicacion` da la población y las viviendas del Censo 2022. El tabulado del INEC
  trae 242.491 viviendas en Cuenca, no las 242.542 de la prensa que usa la referencia.
- **Q18:** el archivo de informes del IG-EPN volvió a responder.
- **Todas:** `search_ecuador` dice qué tool tiene la cifra, y un parámetro mal escrito da error.

- **Q01:** `search_ecuador` lleva al informe de rendición de cuentas 2025 del SERCOP, que
  `read_pdf` lee: USD 7.318,7 millones adjudicados en 2025, dato provisional.
- **Q04:** `search_ecuador` lleva al artículo 50 de la ley de contratación pública: hasta
  USD 10.000 desde la reforma del 7 de octubre de 2025.
- **Q17:** `search_sismos(fuente="usgs", desde=..., orden="magnitud")` ordena los sismos del año
  por magnitud. Es el catálogo del USGS, no el del IG-EPN, e incluye zonas de Perú y Colombia.
- **Q23:** `get_tramite_info` trae el costo del trámite en `costo_detalle`.
- **Unidades del BCE:** `get_indicador_bce` pone cada unidad entre comillas en su lista de válidas.

Q01 y Q04 dependen de que el servidor llegue a `portal.compraspublicas.gob.ec`, que no responde
desde algunas redes fuera de Ecuador. La sugerencia de `search_ecuador` ya trae la cifra.

## Cómo se hizo

1. **Preguntas.** Un agente aislado, sin herramientas y sin conocer el servidor, escribió
   las 25 preguntas ([questions.json](questions.json)) con la fuente esperada, la
   dificultad y lo que debe contener una buena respuesta.
2. **Respuestas.** Cada condición corrió como un agente de Claude Opus 5.5 (subagentes de
   Claude Code), con el mismo modelo en las cuatro para que la diferencia venga solo de las
   herramientas. A no tenía herramientas de consulta; B solo búsqueda y lectura web; C solo
   las tools del conector EcuDataMCP alojado en Bogotá; D solo las tools del servidor
   EcuDataMCP local. Tope de unas 8 llamadas por pregunta. Respuestas crudas, con fuentes,
   herramientas usadas y errores, en [results/](results/).
3. **Calificación.** Para cada pregunta se armó una respuesta de referencia con la fuente
   oficial (cuando dos condiciones llegaron por caminos distintos a la misma cifra, o con
   el documento oficial citado). Cada respuesta se calificó en exactitud (correcta,
   parcial, sin dato, incorrecta), si cita la fuente oficial y si da datos concretos. Todo
   está en [grades.json](grades.json); [score.py](score.py) lo resume en
   [summary.md](summary.md) y [summary.json](summary.json).

Limitaciones:

- Una sola corrida por condición; los resultados de agentes varían entre corridas.
- La calificación la hizo la misma sesión que organizó el benchmark, sin ocultar qué condición
  dio cada respuesta. Las referencias y las notas están en `grades.json` para revisarlas.
- Cinco preguntas no tienen referencia verificada (Q02, Q03, Q04, Q17, Q18); por eso se
  reporta también el puntaje sobre las 20 restantes.
- "Sin dato" no se castiga como incorrecta: un sistema que dice "no lo encontré" es mejor
  que uno que inventa. Solo hubo 3 respuestas incorrectas en total (Q08 en C y D advirtieron
  que no podían confirmar la cifra; Q23 en A).

## Correr de nuevo

`score.py` no necesita dependencias:

```bash
python benchmarks/score.py
```

[run_benchmark.py](run_benchmark.py) corre las condiciones A, B y C contra la API de Claude
(sin herramientas, con la herramienta de búsqueda web del servidor y con el conector MCP
apuntando a un EcuDataMCP remoto). Escribe `results/api_<condición>.json` en el mismo
formato; luego hay que calificar esas respuestas en un `grades.json` propio y resumirlas con
`score.py --prefijo api_ --calificaciones <tu grades.json>`, que escribe `api_summary.md` y
`api_summary.json` sin tocar el resumen publicado.

```bash
ant auth login                      # o exporta ANTHROPIC_API_KEY
export ECUDATAMCP_URL=https://<servidor>/mcp
uv run benchmarks/run_benchmark.py --condiciones A B C
```

El geobloqueo depende de dónde corre el servidor EcuDataMCP, no de dónde corre el modelo.
Con la URL del servidor de Bogotá se mide la condición C. Para medir la D con este script,
`ECUDATAMCP_URL` tiene que apuntar a un servidor en Ecuador expuesto por HTTPS, porque la
API lo llama por internet.
