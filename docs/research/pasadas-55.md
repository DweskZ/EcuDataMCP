# Quincuagésima quinta pasada

Notas del 2026-12-25. Sigue a [pasadas-54.md](pasadas-54.md).

## Quincuagésima quinta pasada — fuentes ampliadas (2026-12-25)

### Compras públicas: archivos anuales de Open Contracting

- `https://data.open-contracting.org/en/publication/110/download?name={año}.jsonl.gz`,
  2015 a 2026, de 57 a 141 MB, actualizados al 2026-11-09, licencia CC BY 3.0 EC.
- Se leyeron 9 años (no 2016, 2018 ni 2020): una versión por OCID, adjudicaciones en USD
  y RUC de comprador utilizable.
- **Faltan meses:** junio de 2021 y febrero a abril de 2019; en 2022 las órdenes de
  catálogo aparecen en 4 meses. La fuente no lo avisa.
- `contracts.value` no sirve: en 2026 suma USD 115.786 millones frente a 5.024 adjudicados.
  Solo se suman adjudicaciones. No hay estado "cancelado".
- Comprobado con un cálculo aparte sobre el archivo: Municipio de Manta 2021 (67 procesos,
  USD 4.887.369,73) e IESS 2015 (1.794; USD 48.557.459,70). Sin comparar con SERCOP, que
  corta la conexión desde fuera de Ecuador.

### Supercías: ceros y valores imposibles en el Ranking de Compañías

- Los montos de 2010 y 2011, y las utilidades y los ingresos totales de 2014, son 0 en 90-99%
  de los balances. `ranking_2010.xlsx` trae los mismos ceros: es la fuente, no la lectura.
  Afecta a 155.827 compañías-año, que ahora salen como dato desconocido.
- Hay valores imposibles (una utilidad de 488 billones de USD en 2014; 1.700 millones de
  empleados en 2025). Los totales los excluyen y cuentan con un corte elegido por el
  proyecto: 10 veces el tamaño de la propia compañía, o un millón de empleados.
- `utilidad_neta` y `utilidad_an_imp` de 2020-2021 parecen poco confiables; se advierte.
- Control: ventas de la sección C en 2024, USD 30.408.328.467,40 (9.319 compañías).

### Geoportales municipales

- Quito: `geoquito.quito.gob.ec/server` (el de "Tu Ciudad en Línea"); las carpetas cerradas
  piden token y no se tocan. Ambato y Riobamba: ArcGIS Online de cada GAD.
- Fuera a propósito: catastro, formularios y capas con propietarios, cédulas, placas o
  celulares.
- No respondieron: el visor de Portoviejo (sin DNS) y `ide.` de Cuenca (503); el de Manta
  pide login.
- **Orden de ejes en WFS:** con `urn:ogc:def:crs:EPSG::4326` la latitud va primero. Al revés,
  IGM, INAMHI y MAG devuelven 0 objetos sin error.

### Sector eléctrico

- EEASA: 17 archivos de estadística anual (2008-2024) y 21 PDFs de cortes de abril y del 22 de
  septiembre al 24 de noviembre de 2024. No se pueden enumerar: la lista es fija.
- EEQ: 12 PDFs más (38). Centrosur: 18 de `CortesEstiaje/` (26); nada de oct-dic 2024.
- CNEL: `/intranet-indicadores/` responde 404.
