# Quincuagésima séptima pasada

## Quincuagésima séptima pasada — proyectos de ley, proforma, combustibles, salario básico y datos del MSP (2026-12-26)

Todo se probó desde una conexión en Ecuador. El detalle de cada fuente está en el docstring de su cliente.

- **Asamblea** (`leyes.asambleanacional.gob.ec`): API JSON sin clave. Une dos sistemas con ids que se repiten
  entre sí para proyectos distintos (847 casos), por eso el id lleva el sistema: `ppless2-1155`. El filtro del
  sitio exige la frase exacta y su fase "Publicado" omite los proyectos en "REGISTRO OFICIAL": se baja la lista
  completa (1,6 MB) y se filtra aquí. Un archivo que no existe responde 429, no 404.
- **Proforma del PGE**: el índice `proforma-enviada` enlaza un post por envío, 2012-2027. 2019 y 2020 tienen dos.
  2021, 2024 y 2025 son presupuestos prorrogados, no proformas.
- **Combustibles**: los PDF mensuales tienen texto. El de septiembre de 2026 omite extra y diésel automotriz.
  Mayo de 2025 tiene dos documentos con precios distintos para las mismas fechas.
- **Salario básico**: es el grupo 64 de BCEData, "Remuneraciones Unificadas". El grupo 65 ("salario nominal
  promedio") suma los décimos: 562,25 en 2026 frente a 482. Para 2027 el Decreto 538 dispone USD 500 y no se
  encontró el acuerdo ministerial publicado.
- **MSP** (`almacenamiento.msp.gob.ec`): ocho carpetas públicas de Nextcloud. Consulta externa, casos COVID-19 y
  emergencias desde 2021 traen una fila por paciente y quedaron fuera. No responde desde Render ni desde la VM
  de Bogotá.
- **REESS**: el INEC sube los archivos meses antes de publicar la entrega. Los nombres son estables, así que se
  comprueban con HEAD después del último mes publicado.
- **EPMAPS**: sin construir. `agua.quito.gob.ec` no enlaza informes propios y `www.aguaquito.gob.ec` responde 403.
- **BCE**: siete páginas anuales del catálogo de índices usaban otro formato y se omitían sin aviso.
