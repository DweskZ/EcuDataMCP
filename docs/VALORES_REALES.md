# Valores reales con el IPC del INEC

`ipc_valores_reales` lleva montos en dólares de distintos periodos a los precios de uno solo. Así se ve cuánto de un
aumento fue inflación. Es un cálculo de un proyecto independiente a partir de un índice oficial.

## Método

`monto real = monto nominal × IPC del periodo elegido / IPC del periodo del monto`

1. Cada monto lleva su periodo: un año (`2015`), un mes (`2015-03`) o un trimestre (`2015-T1`).
2. El IPC de un año o trimestre es el promedio simple de sus meses. Si falta alguno por publicar, la herramienta lo dice y
   no calcula.
3. `precios_de` es el periodo cuyos precios se usan. Si no se da, es el último de los montos. `ultimo` es el último mes
   publicado.

Ejemplo: el salario básico era de USD 354 en 2015 y de USD 482 en 2026. El IPC nacional promedió 89,73 en 2015 y fue de
101,64 en noviembre de 2026. Los USD 354 equivalen a 354 × 101,64 / 89,73 = USD 400,96 de noviembre de 2026. El salario
subió 36,2 % en dólares corrientes y 20,2 % en dólares constantes.

El cambio real entre dos periodos es el mismo con cualquier `precios_de`.

## Qué índice usa

| Periodo | Serie del INEC | Lugares |
|---|---|---|
| Desde julio de 2026 | Tabulados del mes, base julio 2025 - junio 2026 = 100 | Nacional, 2 regiones y 9 ciudades |
| 2005 a junio de 2026 | Series empalmadas de julio de 2026, en la misma base | Los mismos; Santo Domingo desde 2015 |
| 2000 a 2004 | Serie histórica de junio de 2026, base 2014 = 100 | Nacional |

La serie histórica y la empalmada son la misma en dos escalas. La herramienta pasa de una a otra con su cociente, y
comprueba en cada lectura que sea igual en todos los meses que comparten. Si no lo es, devuelve un error.

## Montos en sucres

La serie histórica empieza en 1969, pero la herramienta rechaza los periodos anteriores a enero de 2000. Esos montos
estaban en sucres, y pasarlos a dólares exige además un tipo de cambio que se movió tanto como los precios. Con la
dolarización de enero de 2000 el cambio quedó en 25.000 sucres por dólar, así que el índice sirve para montos en dólares. En ese año los
precios casi se duplicaron, y el promedio anual es poco preciso: la respuesta lo advierte.

## Comprobación

Se hizo el 2026-12-31 con los archivos del INEC:

- Las 80 variaciones anuales publicadas para enero, junio y diciembre de 2000 a junio de 2026 salen iguales, con dos
  decimales.
- También las que cruzan el cambio de base: -0,09 % de junio a julio de 2026 y 2,00 % de noviembre de 2025 a noviembre de
  2026.
- El cociente entre la serie histórica y la empalmada es el mismo en los 258 meses que comparten.

## Límites

- El IPC mide precios de consumo de los hogares. Sirve para salarios e ingresos. Para ventas, recaudación o presupuesto es
  una aproximación: sus precios pueden variar distinto.
- La herramienta no busca ni comprueba los montos. Hay que tomarlos antes de su fuente.
- No desestacionaliza: compara el mismo mes o trimestre de cada año.

## Fuentes

- [Índice de Precios al Consumidor](https://www.ecuadorencifras.gob.ec/indice-de-precios-al-consumidor-ipc/): tabulados del
  mes y series empalmadas.
- Serie histórica: `SERIE HISTORICA IPC_06_2026.xls`, dentro de los tabulados en Excel de junio de 2026.
