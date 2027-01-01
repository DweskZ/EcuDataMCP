# EcuDataMCP — sitio web

Landing page del proyecto, construida con un pequeño generador estático en Python (Jinja2). Vive en `web/`
para que un solo PR pueda actualizar el README del servidor y el sitio a la vez.

## Estructura

- `build.py` — el generador. Lee `data/*.json` y `en/data/*.json`, renderiza `templates/{es,en}/*.html`
  con Jinja2, y escribe todo a `_site/` (`_site/en/` para inglés). Sin dependencias fuera de Python +
  Jinja2 — no hace falta R ni Node para nada.
- `templates/base.html` — el navbar y footer compartidos (una sola plantilla, parametrizada por idioma).
- `templates/{es,en}/*.html` — una plantilla por página por idioma (`index`, `atlas`, `examples`,
  `releases`, `about`, `colaborar`). Igual que antes, mantener los dos idiomas sincronizados es manual:
  un cambio de copy en español necesita el mismo cambio portado a mano en `templates/en/`.
- `data/*.json` / `en/data/*.json` — fuentes, clientes MCP, tools, preguntas de ejemplo y releases.
  Editar estos archivos no requiere saber Python — es solo JSON.
- `data/tool_signatures.json` — extracción cruda en inglés (nombre, parámetros con tipo/default,
  descripción del decorador y docstring) de todos los tools públicos registrados en `../tools/*.py`
  (no incluye las de mantenimiento), generada por `scripts/extract_tool_signatures.py` (un script `ast`,
  no a mano; el workflow de Pages lo corre en cada build). Es la fuente de verdad de qué tools existen y
  qué parámetros tienen: `build.py` descarta de `tools.json` los tools que ya no existen, sincroniza sus
  parámetros con el código y muestra los tools nuevos en una categoría aparte, en inglés, hasta que se
  traduzcan a mano `description`/`long_description`/`params` en `data/tools.json` y `en/data/tools.json`.
- `assets/og-image.png` — imagen social, regenerada con los conteos de `data/` por `scripts/make_og_image.py` (`uv run --with pillow python scripts/make_og_image.py`).
- `assets/site.css` (global: paleta blanca + acentos de la bandera, header, footer, páginas internas),
  `assets/home.css` (solo la home) y `assets/atlas.css` (solo la Referencia): CSS propio en texto plano;
  edítalos directamente. No hay Bootstrap ni modo oscuro. Las fuentes de Google Fonts (Inter, Playfair
  Display, Source Serif 4, IBM Plex Mono) se cargan con un `<link>` en `templates/base.html`.
- `assets/home.js` — comportamiento de la home (mapa, búsqueda real sobre el catálogo, terminal con
  transcripts, explorador de fuentes, respuestas guardadas, tabs de clientes, carrusel). Lee todo de un
  JSON embebido (`#home-data`) que arma `build.py` desde `data/*.json`; no tiene datos propios.
- `assets/site.js` — navbar móvil, panel de búsqueda del sitio y botón de copiar; `assets/fuse.min.js`
  (vendored) es el motor de esa búsqueda.

### Datos de la home

- `data/sources.json` — fuentes por tema/institución; cada tema lleva su `color` (el del punto en el mapa).
  De aquí salen los conteos (fuentes, temas, en línea), el mapa y el explorador.
- `data/ecuador_provinces.json` — geometría de las provincias continentales (rutas SVG ya proyectadas;
  fuente: geoBoundaries, CC BY 4.0, simplificada, sin Galápagos). `build.py` dibuja el mapa y reparte un
  punto por fuente de forma determinista; la posición es ilustrativa.
- `data/stored_answers.json` (+ `en/data/`) — preguntas con respuestas reales guardadas, con
  `extracted_at` y `server_version`. Se regeneran con `scripts/refresh_answers.py` (ver abajo); si las
  editas a mano, no cambies cifras al traducir.
- `data/transcripts.json` (+ `en/data/`) — los ejemplos del chat de la home (llamadas reales a tools). Un paso
  con `"kind": "reason"` no es una llamada a una tool y se muestra en cursiva gris.
- `data/clients.json` — snippets por cliente MCP; los `featured` son las pestañas de la home, el resto
  va en "Otros clientes". `alt` documenta la variante remota/HTTP por separado.
- `data/org_logos.json` — logos del carrusel del backstage.

## Refrescar las respuestas guardadas

Las 8 respuestas de la home y los 3 transcripts envejecen (cifras de remesas, sismos, compras, cortes...).
`scripts/refresh_answers.py` vuelve a ejecutar **las mismas llamadas a los tools**, en proceso (importa
`tools/`, no necesita un servidor corriendo), y regenera ES y EN desde plantillas pequeñas con los valores
extraídos. También actualiza `extracted_at` y `server_version` (de `pyproject.toml`).

```bash
# desde la raíz del repo, con el entorno del servidor (uv sync)
uv run python web/scripts/refresh_answers.py --dry-run   # muestra el diff, no escribe
uv run python web/scripts/refresh_answers.py             # escribe los 4 JSON
```

- Cada respuesta define sus llamadas, el parseo y sus plantillas ES/EN en el propio script. Las cifras
  salen con el formato de cada idioma (`US$ 7.728 millones, 18,2 %` / `US$ 7,728 million, 18.2%`).
- **Nunca escribe una respuesta a medias.** Si una llamada falla o un valor no se puede interpretar, esa
  respuesta (y su transcript) queda exactamente como estaba, se avisa en el resumen (`kept-previous`) y
  conserva su propio `extracted_at` por respuesta para que la fecha global no prometa más de lo verificado.
- Las dos respuestas del Censo son estáticas: el script solo verifica que `search_archivos` siga devolviendo
  `03_2022_CPV_TIC` y que los enlaces del INEC sigan ahí.
- Los sismos se filtran por el texto del lugar (provincia ecuatoriana); las coordenadas solo deciden si el
  texto no trae región. Los avisos de la EEASA muestran los dos próximos que aún no terminaron.
- Código de salida: `0` refresco completo o parcial; `2` error inesperado (JSON roto, ES/EN desalineados);
  `3` no se pudo refrescar nada.
- Pruebas: `cd web && uv run --with pytest pytest -q tests` (con las llamadas simuladas, sin red).

### Automatización y revisión humana

`.github/workflows/refresh-answers.yml` corre cada lunes (12:00 UTC) y a demanda (`workflow_dispatch`),
ejecuta el script y, si cambió algún archivo, abre o actualiza el PR `chore/refresh-stored-answers`
(acción fijada por SHA). **No hay auto-merge: ese PR es la compuerta de revisión humana.** Quien lo revisa
debe contrastar las cifras que cambiaron con la fuente oficial antes de aprobar; el cuerpo del PR lista qué
respuestas se actualizaron y cuáles se quedaron con su versión anterior. Los PR abiertos con el
`GITHUB_TOKEN` por defecto no disparan `ci.yml`: cierra y reabre el PR para correrlo.

## Ecuador en datos (`datos.html`)

Una sola página con cifras oficiales que se ven sin IA: la economía (PIB, actividad mensual, precios, empleo,
comercio, remesas, petróleo, riesgo país, crédito y finanzas públicas), la mezcla eléctrica del CENACE, los
cortes de luz programados, los sismos de 30 días en el mapa y el pronóstico del INAMHI.

- `scripts/snapshot_datos.py` llama a los tools en proceso (como `refresh_answers.py`) y escribe
  `data/datos.json`: por cada dato, los valores, la llamada exacta (`llamada`), el enlace a la fuente y
  `consultado`. Si una llamada falla, ese dato conserva su versión anterior con su propia fecha.
- `build.py` (`build_datos`) arma las tarjetas de electricidad, cortes, sismos y clima, con los textos por
  idioma en `DATOS_TEXT` y los sismos proyectados sobre `ecuador_provinces.json`.
  Copia `datos.json` a la raíz del sitio para descargarlo.
- El workflow de Pages corre el script cada día a las 06:00 de Ecuador (11:00 UTC) antes de construir,
  con la copia publicada en el sitio como versión anterior. No hace commit: `data/datos.json` en el repo
  es solo la semilla para builds locales y el primer despliegue.

```bash
uv run python web/scripts/snapshot_datos.py   # desde la raíz, con el entorno del servidor
```

### La parte de economía

- `scripts/snapshot_economia.py` trae las series. `snapshot_datos.py` lo ejecuta junto con lo suyo y
  las guarda en la tarjeta `monitor` de `data/datos.json`. Una fuente que falla, o que entrega un
  archivo más viejo que el guardado, no reemplaza nada.
- `economia.py` arma cada frase, gráfico y tabla con esas cifras, sin IA ni librerías de JavaScript, y
  `templates/datos_economia.html` los coloca en los dos idiomas. Si una fuente cambia de forma,
  solo su sección queda sin datos y el build lo avisa.
- El cambio del PIB en un año sale de encadenar los cuatro últimos cambios trimestrales (grupo 95 de
  BCEData), porque el BCE los publica antes de actualizar su archivo de cambios interanuales.

### La parte por provincia

- `scripts/snapshot_provincias.py` trae las cifras (tarjeta `provincias`): producción y población del
  BCE, empleo y pobreza anuales del INEC, afiliados del IESS e impuestos del SRI. Si a una tabla le
  falta una provincia, es un error y queda la anterior.
- Las direcciones de los archivos del BCE, el SRI y el INEC se buscan en cada corrida, así que un año
  nuevo entra solo mientras conserven el nombre de sus hojas.
- `provincias.py` arma los 24 cuadros y `site.js` muestra uno a la vez; sin JavaScript se ven todos.
  `datos.html#provincia-loja` abre una provincia.

## Cómo se genera

```bash
cd web
uv sync
uv run python build.py
```

Esto regenera `_site/` completo (español + inglés) a partir de `data/*.json` y las plantillas. No hace
falta ningún paso adicional ni ninguna dependencia fuera de Python — a diferencia del setup anterior,
editar un `data/*.json` y correr `build.py` ya refleja el cambio en el HTML.

## Cómo se publica

El workflow [`.github/workflows/pages.yml`](../.github/workflows/pages.yml) construye `web/_site/` y lo
publica en GitHub Pages en cada push a `main` que toque `web/` (también se puede disparar a mano con
`workflow_dispatch`).

URL del sitio: <https://dweskz.github.io/EcuDataMCP/>

El workflow no usa el despliegue de "GitHub Actions" de Pages: publica el contenido de `_site/` en la rama
`gh-pages` y Pages la sirve con **Settings → Pages → Source → Deploy from a branch** (`gh-pages`, raíz).
No borres la rama `gh-pages`.

## Búsqueda

El panel de búsqueda (ícono en el navbar) usa [Fuse.js](https://www.fusejs.io/) contra un `search.json`
que `build.py` genera automáticamente a partir del texto visible de cada página (`<main>` únicamente, sin
navbar/footer). No requiere ningún paso manual.

## Desarrollo local

```bash
cd web
./preview.sh
```

Abre `http://127.0.0.1:8765/`. Sirve el sitio como HTTP real (no `file://`) porque la
búsqueda hace `fetch()` contra `search.json`.

Alternativa manual:

```bash
cd web
uv sync
uv run python build.py
cd _site && python -m http.server 8000
```

