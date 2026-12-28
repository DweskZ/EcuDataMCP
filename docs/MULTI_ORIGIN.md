# Enrutamiento multiorigen

Cada copia alojada del servidor ve una parte distinta de las fuentes
ecuatorianas. Con el enrutamiento activo, cada copia lista **todas** las
herramientas y reenvía la llamada a la copia que sí alcanza la fuente, así que
un cliente conectado a cualquiera de las dos obtiene la unión. Sin configurar
nada, el servidor se comporta como antes: cada herramienta corre donde se llamó.

Código: `helpers/routing.py`. Pruebas: `tests/test_routing.py`.

## Por qué

La encuesta del 2026-12-14 (29 URLs, una petición por URL y origen,
[ORACLE_INSTANCE.md](ORACLE_INSTANCE.md)) dejó dos orígenes que se
complementan y ninguna nube que añada fuentes:

| Origen | Alcanza | No alcanza |
|---|---|---|
| Oracle Bogotá (`oracle`) | Supercías, ANDA, Superbancos, SEPS, Trabajo, IG-EPN | SRI (conecta y no responde) |
| Render (`render`) | SRI, CENACE, IG-EPN | Supercías (salvo el listado de auditores), ANDA |

El CKAN nacional, infoMIES, MINEDEC y `www.compraspublicas.gob.ec` no responden
desde ninguna nube probada. Eso necesita una salida con IP ecuatoriana
([GEOBLOCK_PLAN.md](GEOBLOCK_PLAN.md)) y este enrutamiento no lo resuelve.

## Cómo funciona

1. `ROUTES` (en `helpers/routing.py`) lista, para cada herramienta atada a un
   origen, los orígenes que **pueden** servirla, en orden de preferencia. Una
   herramienta que no aparece corre localmente en todas las copias. Un origen
   que no está en la lista no la sirve nunca, aunque mida bien su fuente (el
   directorio de compañías, de 37 MB, no debe correr en Render).
2. Al arrancar, una copia con `ECUADOR_MCP_ORIGIN` y `ECUADOR_MCP_PEERS`
   registra todas las herramientas con su esquema habitual y pone cada
   herramienta de `ROUTES` detrás del router, conservando su código como la
   rama local. El cliente ve las mismas herramientas, con los mismos
   parámetros, en cualquier copia.
3. **Dónde corre cada llamada.** En cada llamada el router ordena los orígenes
   permitidos con lo que mide cada uno sobre la fuente de esa herramienta
   (`SOURCE_FOR` la nombra; las lee de su propio `/health` y del de cada par,
   con una caché de un minuto): descarta los que miden `blocked`, `tls`,
   `unreachable` o `down`, o que ocultan la herramienta; entre los demás va
   primero `ok`, luego los sin medir y luego `slow`, y a igualdad se prefiere
   esta copia (sin salto), luego la medición más rápida y luego el orden de
   `ROUTES`. Una medición de más de 30 minutos cuenta como sin medir. Si no
   queda ningún origen, se prueban todos los permitidos en el orden de `ROUTES`:
   una medición equivocada no debe dejar a una herramienta sin dónde correr.
4. Una llamada reenviada abre una sesión MCP contra el `/mcp` del par y
   devuelve su resultado sin cambios. En `metadatos.origen` queda el nombre del
   origen que respondió; si corrió en la copia que la recibió, no se añade.
5. **Failover.** Solo pasa al siguiente origen si no hubo respuesta: error de
   conexión, tiempo agotado o error HTTP (incluido el 503 "servidor ocupado").
   Un resultado que el par marca como error (un RUC que no existe, una fuente
   caída) vuelve tal cual, porque preguntar a otro origen repetiría lo mismo. Un
   par que falló se salta 30 s; si todos están en pausa se prueban igualmente.
6. **Sin bucles.** Toda llamada reenviada lleva la cabecera
   `X-Ecudata-Forwarded`; una copia que la recibe la corre aquí, si `ROUTES`
   la permite, y nunca la reenvía otra vez.
7. Las herramientas bloqueadas que ninguna ruta lista (infoMIES y SERCOP) se
   ocultan solas mientras el enrutamiento está activo.

## Variables

| Variable | Descripción |
|---|---|
| `ECUADOR_MCP_ORIGIN` | Nombre de esta copia (`oracle` o `render`). Vacío desactiva el enrutamiento |
| `ECUADOR_MCP_PEERS` | Pares `nombre=url` separados por comas, con la URL completa del `/mcp`. Sin pares el enrutamiento está inactivo |
| `ECUADOR_MCP_PEER_TOKEN` | Token Bearer que se envía a los pares si tienen `MCP_AUTH_TOKEN` |

Con el enrutamiento activo, `ECUADOR_MCP_HIDE_GEOBLOCKED` deja de ocultar
herramientas: las cubre el par. `ECUADOR_MCP_HIDE_TOOLS` sigue funcionando y
debe listar solo lo que ningún origen alcanza.

`GET /health` informa de `origin`, `peers` y `forwarded_tools`.

## Rutas

| Herramientas | Orígenes |
|---|---|
| `search_companias`, `get_compania_info`, `search_ranking`, `get_financials` | `oracle` |
| `search_auditores`, `get_auditor_info` | `oracle`, `render` |
| `search_anda`, `get_anda_survey_info`, `get_anda_materiales`, `download_anda_microdata`, `get_estadistica_electrica` | `oracle` |
| `get_sri_ruc_info`, `search_sri_ruc` | `render` |
| `get_cenace_tablero`, `get_cenace_boletin` | `oracle`, `render` |
| `search_archivos` solo con `fuente="epmmop"` | `render` |

`get_ficha_ruc` no tiene ruta propia: cada sección usa la de su herramienta.

Cada copia reenvía siempre lo que su origen no puede servir (`oracle` reenvía 2
herramientas a `render` y `render` reenvía 9 a `oracle`) y decide en cada
llamada las que pueden correr en ambas (los auditores y CENACE).

La columna de orígenes es lo permitido, no lo medido. CENACE estaba solo en
`render` porque la columna de Oracle de la encuesta seguía "pendiente", no
porque se hubiera medido; la herramienta real corre desde la VM en 0,2 s.

**Rutas por valor.** `VALUE_ROUTES` reenvía un solo valor de un parámetro y deja los
demás en la copia que recibió la llamada. Hoy tiene uno: el sitio de la EPMMOP
responde a Render (cuatro consultas, de 1 a 7 s) y no abre la conexión desde la VM de
Bogotá (2026-12-25). `forwarded_values`, en `GET /health`, los lista.

`GET /health` incluye `route_orders`: dónde se probó cada herramienta en su
última llamada, el mejor origen primero.

**SERCOP no tiene ruta.** `search_contratos`, `get_contrato_info` y
`get_resumen_compras` quedan ocultas en las copias alojadas mientras el
enrutamiento está activo (están en `GEOBLOCKED_TOOLS`). El 2026-12-14 el host de
la API no abrió la conexión desde Render ni desde la VM de Bogotá, aunque el
2026-10-07 Render sí lo alcanzaba; desde Quito responde, lento (24 a 45 s). Un
servidor local desde Ecuador las sigue mostrando y funcionando.

**Valores de parámetros sin origen.** Con el enrutamiento activo (o con
`ECUADOR_MCP_HIDE_GEOBLOCKED`) y sin `ECUADOR_MCP_GEO_PROXY`, las herramientas
rechazan de entrada los valores que ningún origen alcanza
(`GEOBLOCKED_SOURCES` en `helpers/geo_proxy.py`): `source="nacional"` en las
herramientas CKAN (datosabiertos.gob.ec responde 403 desde Render y desde Bogotá)
y `fuente="minedec"` o `"minedec_bases"` en `search_archivos` (educacion.gob.ec no
abre la conexión desde ninguno). El error nombra los valores que sí funcionan. El
esquema y los valores por defecto no cambian, y un servidor local o con proxy
sigue igual. Si un origen llega a alguno de estos hosts, hay que quitarlo de la
lista.

## Despliegue

Orden: primero el código en las dos copias (sin variables todo sigue igual),
después las variables.

**Oracle** (`/etc/systemd/system/ecuador-mcp.service.d/`): en
`20-hide-tools.conf` dejar `ECUADOR_MCP_HIDE_TOOLS` vacío (el enrutamiento oculta
infoMIES) y añadir

```ini
Environment=ECUADOR_MCP_ORIGIN=oracle
Environment=ECUADOR_MCP_PEERS=render=https://ecuador-mcp-lb0s.onrender.com/mcp
```

y `sudo systemctl daemon-reload && sudo systemctl restart ecuador-mcp`.

**Render** (panel del servicio, Environment): `ECUADOR_MCP_ORIGIN=render` y
`ECUADOR_MCP_PEERS=oracle=https://129-38-110-203.sslip.io/mcp`. Quitar
`ECUADOR_MCP_HIDE_TOOLS`. `search_companias` y `get_compania_info` dejan de
cargar el directorio de 37 MB en Render porque corren en Oracle.

Para volver atrás, borrar `ECUADOR_MCP_ORIGIN` en cada copia.

## Estado de cada fuente

`GET /health` incluye `sources`: lo que cada fuente respondió la última vez que
esta copia la consultó (`helpers/source_health.py`). Cada copia mide desde su
propia red, así que el mismo host puede estar `ok` en Oracle y `blocked` en
Render, y esa diferencia es la que decide dónde correr cada herramienta.

| Estado | Significa | Ejemplo |
|---|---|---|
| `ok` | Respondió 2xx o 3xx en menos de 10 s | SRI desde Render |
| `slow` | Responde, pero tarda 10 s o más, o abrió la conexión y no contestó en 45 s | SERCOP el 2026-12-14 (24-31 s, a veces sin respuesta) |
| `blocked` | Rechaza esta IP: 401, 403 o 451 | CKAN nacional desde cualquier nube |
| `tls` | El certificado no valida, ni con la escalera de `with_tls_fallback` | |
| `unreachable` | No abre la conexión: tiempo agotado, rechazada o reiniciada | infoMIES desde las nubes |
| `down` | El host contesta pero el servicio no: 404 o 5xx | SGR (ArcGIS) |

La sonda pide la portada de cada host por la misma escalera de TLS que usan las
herramientas (cifrados antiguos, CA intermedia ausente), así que un host que las
herramientas sí alcanzan no sale como `tls`. Corre en segundo plano, como
máximo cada 10 minutos, lanzada por el primer `/health` pasado ese plazo; el
endpoint nunca espera a un portal. La primera respuesta trae `sources` vacío.
`ECUADOR_MCP_SOURCE_PROBES=0` la apaga.

El enrutamiento usa este `sources` (ver "Cómo funciona"): cada copia lee el de
sus pares, `SOURCE_FOR` dice de qué fuente depende cada herramienta, y una
herramienta sin fuente medida (`get_estadistica_electrica`) sigue el orden de
`ROUTES`.

## Límites

- **Parámetros, no herramientas.** Salvo los valores de `VALUE_ROUTES`, la ruta es
  por herramienta. Una herramienta
  que lee fuentes de varios hosts según su argumento (`aggregate_csv`,
  `download_resource`, `search_archivos`, `get_archivo_seccion`) corre en la
  copia que se llamó: con un archivo del SRI funciona en `render`, con uno de
  Superbancos en `oracle`.
- **Una copia caída.** Si `render` cae, `oracle` sigue listando las herramientas
  del SRI y devuelve "ninguno respondió". No hay un tercer origen todavía.
- **Límite de tasa.** Las llamadas reenviadas llegan al par desde una IP de la
  otra copia y cuentan para su límite por cliente (`MCP_RATE_LIMIT_REQUESTS`,
  120 por minuto).
- **Latencia.** Una llamada reenviada abre su propia sesión MCP: tres peticiones
  HTTP más el tiempo de la fuente. Tras un despliegue del par el `/mcp` responde
  503 durante cerca de un minuto.
- **Lo permitido es estático.** El estado de las fuentes se mide en vivo, pero
  `ROUTES` (qué origen puede servir qué herramienta) sale de las mediciones del
  2026-12-14 y de lo que cada copia aguanta. Un origen nuevo para una
  herramienta hay que añadirlo a mano, con la herramienta probada ahí.
- **Una medición es la portada del host.** Un `ok` dice que el host responde, no
  que el endpoint exacto de la herramienta funcione; para eso el failover
  repite en otro origen cuando no hay respuesta.
- **Un `/health` más por minuto y par.** Cada copia lee el de sus pares con una
  caché de 60 s, en la primera llamada enrutada pasado ese plazo (5 s de tope).
- **Google Santiago.** Alcanza lo mismo que Oracle y Render entre los dos;
  añadirlo solo daría un segundo origen para el SRI, Trabajo y Superbancos y
  cuesta unos 9-13 USD al mes (sin verificar el IPv4 ni el tráfico).
