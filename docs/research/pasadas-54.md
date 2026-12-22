# Quincuagésima cuarta pasada

Notas del 2026-12-22. Sigue a [pasadas-53.md](pasadas-53.md) y completa la nota sobre
NASA POWER de [pasadas-45-52.md](pasadas-45-52.md), que quedó sin contrastar con
estaciones.

## Quincuagésima cuarta pasada — lluvia de NASA POWER contra el INAMHI (2026-12-22)

### Qué se midió

Milímetros acumulados. "NASA" es `PRECTOTCORR` diaria en la celda de la estación
(consultada el 2026-12-22, con dato hasta el 12-18).

**Días provisionales (GEOS-IT, desde el 2026-12-01):**

| Lugar y período | NASA | INAMHI | NASA / INAMHI |
|---|---|---|---|
| Quito, 1-10 dic. | 321,8 | Iñaquito 86; Bicentenario 81; Izobamba 98 | 3,7; 4,0; 3,3 |
| Pichilingue, 1-10 dic. | 509,1 | 215 | 2,4 |
| La Concordia, 1-10 dic. | 299,8 | 240 | 1,2 |
| Guayaquil (aeropuerto), 1-15 dic. | 206,9 | 101,7 | 2,0 |

**Días definitivos (MERRA-2, hasta el 2026-11-30):**

| Lugar y período | NASA | INAMHI | NASA / INAMHI |
|---|---|---|---|
| Guayaquil (aeropuerto), sep. | 96,9 | 173,2 | 0,56 |
| Guayaquil (aeropuerto), oct. | 246,6 | 532,6 | 0,46 |
| Guayaquil (aeropuerto), nov. | 438,8 | 548,4 | 0,80 |
| Quito, 1-26 oct. | 66,3 | norte 207; sur 152; Tababela 96 | 0,32; 0,44; 0,69 |

- **El reemplazo se vio.** En la celda de Quito, el promedio del 1 al 21 de
  noviembre era 23,0 mm/día el 2026-11-24 (GEOS-IT) y es 5,2 ahora (MERRA-2). En la
  del centroide de Guayaquil pasó de 29,5 a 16,9.
- **El corte sigue cayendo a fin de mes.** Una consulta de un solo día nombra solo
  su producto: el 30 de noviembre, `MERRA2`; el 1 de diciembre, `GEOSIT`.
- **La lluvia de septiembre a noviembre en Guayaquil es real.** El normal del
  aeropuerto es 0,7, 5,9 y 22,2 mm para esos tres meses.

### Fuentes de las estaciones

- Boletín agroclimático decadal del INAMHI del 1 al 10 de diciembre
  (`servicios.inamhi.gob.ec/wp-content/uploads/2026/12/BAD_34.pdf`): Quito,
  Pichilingue y La Concordia.
- Prensa que cita datos del INAMHI, preliminares: El Comercio y El Universo
  (Guayaquil, 1-15 de diciembre), Primicias (Guayaquil, septiembre a noviembre, y
  Quito, octubre). Para octubre en Guayaquil otras notas dan 551,6 y 564,4 mm.

### Qué no se sabe

- Por qué GEOS-IT da más lluvia que MERRA-2 en Ecuador.
- Cuánto de la diferencia es punto contra celda. El 16 de diciembre las estaciones
  de Guayaquil fueron de 1,2 a 72,4 mm el mismo día, y la celda de Quito incluye la
  vertiente occidental. Eso no explica el cambio de noviembre: es la misma celda y
  son los mismos días.
- Si el factor de 1,2 a 4 vale para otros meses: es un solo período, en pleno El Niño.

### Qué se cambió

- `get_clima_nasa_power` marca los días provisionales de lluvia, los resume aparte
  y corrige la advertencia, que decía que la serie salta "sin que haya llovido más".
