# Quincuagésima tercera pasada

Notas del 2026-12-14. Sigue a [pasadas-45-52.md](pasadas-45-52.md).

## Quincuagésima tercera pasada — SERCOP desde Ecuador y desde las nubes (2026-12-14)

### Qué falló

`search_contratos`, `get_contrato_info` y `get_resumen_compras` fallaban tras unos
dos minutos y diez segundos. El cliente esperaba 30 s por intento y reintentaba, y la
API OCDS (`datosabiertos.compraspublicas.gob.ec/PLATAFORMA/api/search_ocds`) tardó de
24 a 45 s en responder desde una conexión en Quito: cada intento agotaba el tiempo
de lectura aunque el portal estaba arriba.

### Qué se midió

- **Desde Quito**, la API respondió 200 en 24-45 s; una búsqueda de "ambulancia"
  devolvió datos en 45 s. `www.compraspublicas.gob.ec` también responde.
- **Desde las nubes**, en una ronda de 29 URLs con una petición por URL y origen,
  `www.compraspublicas.gob.ec` no abrió la conexión desde Azure (Chile Central),
  Google Cloud (Santiago), una VM en Bogotá ni Render.
- **La sonda de `/health` (`sources`)** midió la API de SERCOP como `unreachable`
  (sin conexión en 10 s) desde la VM de Bogotá y desde Render. El 2026-10-07 Render
  sí la alcanzaba, así que el estado cambió entre octubre y diciembre.
- En la misma ronda, el CKAN nacional dio 403 desde todas las nubes, e infoMIES y
  MINEDEC no abrieron la conexión desde ninguna; las tres solo respondieron desde
  Ecuador.

### Qué no se sabe

- Si el corte es geográfico o un límite a los rangos de centros de datos. Los 24-45 s
  desde Quito sugieren además un servidor cargado, pero no se midió a otras horas.
- Cada origen tuvo una sola medición ese día.

### Qué se cambió

- El cliente de SERCOP usa `SLOW_HOST_TIMEOUT` (60 s de lectura), como las páginas del
  SRI (PR 201).
- `/health` informa el estado de cada fuente y las tres herramientas de SERCOP se
  ocultan con `ECUADOR_MCP_HIDE_GEOBLOCKED`, porque en una copia alojada que no llega
  al host solo devolverían un error de conexión (PR 203). Un servidor local en
  Ecuador las sigue mostrando.
