# Inflación personal con el IPC del INEC

`ipc_indice_personal` responde cuánto subió el costo de lo que gasta una persona. Es un cálculo informativo de un
proyecto independiente, no una estadística oficial.

## Método

1. La persona da su gasto actual por rubro del IPC (13 divisiones o 43 grupos).
2. Cada monto se divide para el índice del rubro en el mes final. El resultado es la cantidad que compra.
3. Esas mismas cantidades se valoran con los índices del mes inicial y del mes final.
4. La inflación personal es el cambio entre los dos costos.

Ejemplo: hoy gastas USD 100 en comida y USD 100 en ropa. Si la comida costaba la mitad hace un año y la ropa no cambió,
la misma compra costaba 50 + 100 = 150. Tu inflación es 200 / 150 - 1 = 33,3 %. Aplicar los pesos de hoy, 50 % y 50 %,
a las variaciones daría 50 %, porque contaría dos veces la subida de la comida.

Las ponderaciones oficiales están a precios del año base (julio 2025 - junio 2026), no a precios de hoy. Por eso no se
pasan como `gasto`: con `gasto` vacío, la herramienta las usa directamente.

## Comprobación

Con las ponderaciones oficiales el método debe dar el IPC publicado. Se comprobó el 2026-12-31 con los libros de
noviembre de 2026:

| Comparación, julio a noviembre de 2026 | Lugares comprobados | Diferencia con el INEC |
|---|---|---|
| Índice mensual, con 13 divisiones o 43 grupos | Nacional y las 9 ciudades | Ninguna |
| Variación de 12 meses | Nacional | Hasta 0,10 puntos |
| Variación de 12 meses | Quito | Hasta 0,12 puntos |
| Variación de 12 meses | Santo Domingo | Hasta 0,06 puntos |
| Variación de 12 meses | Esmeraldas | Hasta 0,18 puntos |

Costa, Sierra y las series empalmadas de las otras seis ciudades no se comprobaron a mano.

La variación de 12 meses no es exacta porque el mes inicial se midió con la canasta de 2014. El INEC publica series
empalmadas para esos meses y advierte que ya no suman exacto. Cada respuesta trae en `verificacion` la diferencia de su
propio periodo. Desde julio de 2027, los dos meses usarán la canasta actual y la diferencia desaparece.

Cada lectura vuelve a comprobar que las divisiones y los grupos dan el total publicado. Si no, devuelve un error y
ninguna cifra.

## Límites

- Usa los precios promedio que mide el INEC en la ciudad elegida, no los que paga la persona.
- La canasta es fija: no recoge que alguien compre menos de lo que sube.
- El IPC cubre consumo. Quedan fuera el ahorro, el impuesto a la renta y los pagos de deudas, como una hipoteca.
- El INEC toma los precios en nueve ciudades. Para otro lugar, el índice nacional o regional es una aproximación.
- Las comparaciones empiezan en julio de 2025, el primer mes con índice para las 13 divisiones.

## Fuentes

- [Índice de Precios al Consumidor](https://www.ecuadorencifras.gob.ec/indice-de-precios-al-consumidor-ipc/): tabulados del
  mes en Excel (hoja `1.Índice` de cada ciudad) y series empalmadas de julio de 2026. Se lee el Excel porque el CSV faltó
  en septiembre de 2026.
- Ponderaciones: ENIGHUR 2024-2025.
