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
   origen, los orígenes que la sirven en orden de preferencia. Una herramienta
   que no aparece corre localmente en todas las copias.
2. Al arrancar, una copia con `ECUADOR_MCP_ORIGIN` y `ECUADOR_MCP_PEERS`
   registra todas las herramientas con su esquema habitual y cambia el cuerpo de
   las que no le corresponden por una llamada al par. El cliente ve las mismas
   herramientas, con los mismos parámetros, en cualquier copia.
3. Una llamada reenviada abre una sesión MCP contra el `/mcp` del par y
   devuelve su resultado sin cambios. En `metadatos.origen` queda el nombre del
   origen que respondió.
4. **Failover.** Solo pasa al siguiente par si no hubo respuesta: error de
   conexión, tiempo agotado o error HTTP (incluido el 503 "servidor ocupado").
   Un resultado que el par marca como error (un RUC que no existe, una fuente
   caída) vuelve tal cual, porque preguntar a otro origen repetiría lo mismo. Un
   par que falló se salta 30 s; si todos están en pausa se prueban igualmente.
5. **Sin bucles.** Toda llamada reenviada lleva la cabecera
   `X-Ecudata-Forwarded`; una copia que la recibe nunca reenvía otra vez.
6. Las herramientas bloqueadas que ninguna ruta lista (las dos de infoMIES) se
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
| `get_cenace_tablero`, `get_cenace_boletin` | `render` |

Cada copia reenvía lo que no está en su propio origen: `oracle` reenvía 4
herramientas a `render` y `render` reenvía 9 a `oracle`.

**SERCOP no tiene ruta.** `search_contratos`, `get_contrato_info` y
`get_resumen_compras` quedan ocultas en las copias alojadas mientras el
enrutamiento está activo (están en `GEOBLOCKED_TOOLS`). El 2026-12-14 el host de
la API no abrió la conexión desde Render ni desde la VM de Bogotá, aunque el
2026-10-07 Render sí lo alcanzaba; desde Quito responde, lento (24 a 45 s). Un
servidor local desde Ecuador las sigue mostrando y funcionando.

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

Aún no cambia el enrutamiento: `ROUTES` sigue siendo estática. El siguiente paso
es que cada copia lea el `sources` de sus pares y envíe cada herramienta al
origen donde su fuente está `ok`, y que elija entre dos `ok` el más rápido.

## Límites

- **Parámetros, no herramientas.** La ruta es por herramienta. Una herramienta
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
- **Tabla estática.** `ROUTES` sale de las mediciones del 2026-12-14. `/health`
  ya muestra el estado vivo de cada fuente, pero el enrutamiento todavía no lo
  usa: si una fuente cambia de alcance (Oracle llegó a SEPS y Trabajo en
  diciembre, no en noviembre), hay que editar `ROUTES`.
- **Google Santiago.** Alcanza lo mismo que Oracle y Render entre los dos;
  añadirlo solo daría un segundo origen para el SRI, Trabajo y Superbancos y
  cuesta unos 9-13 USD al mes (sin verificar el IPv4 ni el tráfico).
