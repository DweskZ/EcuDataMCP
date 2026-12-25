# Quincuagésima sexta pasada

Notas del 2026-12-23. Son anteriores a [pasadas-55.md](pasadas-55.md) y corrigen lo que
[pasadas-45-52.md](pasadas-45-52.md) dice de Quito Cómo Vamos y la EPMMOP.

## Quincuagésima sexta pasada — Quito Cómo Vamos y EPMMOP desde Ecuador (2026-12-23)

### Quito Cómo Vamos

- No publica solo PDF. El visor de la encuesta (`datos.quitocomovamos.org`) enlaza una
  carpeta pública de Google Drive con las bases de la Encuesta de Percepción
  Ciudadana, 2020 a 2024: un ZIP por año, de 0,5 a 2,2 MB.
- 2020 tiene dos rondas (agosto y octubre). Hay ponderador (`wp` o "Ponderación") en
  2020, 2021 y 2022; en 2023 y 2024 no se encontró uno. 2023 no trae archivo SPSS.
- El informe de 2024 permite el uso no comercial citando a Quito Cómo Vamos.

### EPMMOP

- `epmmop.quito.gob.ec` responde desde una conexión en Ecuador y, desde el 2026-12-25,
  también a Render (Oregon). La VM de Bogotá agota el tiempo de conexión, así que
  reenvía esas consultas a Render ([MULTI_ORIGIN.md](../MULTI_ORIGIN.md)).
- Hasta abril de 2025 los archivos están en tablas HTML (`/transparencia-2024/`,
  `/lotaip-abril-2025/`). Desde mayo de 2025 hay una página por mes y tema, y la lista
  sale de `POST /wp-json/filebird/v1/get-attachments` con la petición que la página
  lleva en `data-json`. Las 133 páginas probadas (7 temas, mayo de 2025 a noviembre de
  2026) existen.
- El índice de 2025 enlaza julio como `/lotaip-julio/`, sin el año.
- El formato de las cifras cambia entre meses del mismo archivo: `6.735.455,39` (enero
  de 2025), `6,735,455.39` (febrero), `6735455,39` (abril), `6768556.06` (desde abril
  de 2026). Leído con el separador de cada mes, el devengado crece todos los meses y
  llega a 170,4 millones en noviembre de 2026, sobre 294,4 millones codificados.
- Octubre de 2023 solo está en PDF para el presupuesto.

### EPMAPS

- `www.aguaquito.gob.ec` devuelve 403 con una página de protección contra bots también
  desde Ecuador. No se intentó evitarla. `agua.quito.gob.ec/transparencia` no lista
  archivos.
