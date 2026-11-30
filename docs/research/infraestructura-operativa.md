# Research — Infraestructura operativa

Parte de [RESEARCH.md](../RESEARCH.md), el índice de las notas de investigación.

## Infraestructura operativa

### Smoke test diario end-to-end (`.github/workflows/smoke.yml`, construido 2026-08-31)

`.github/workflows/smoke.yml` ejecuta diariamente `scripts/smoke_e2e.py`
(~39 de 68 tools cubiertos, antes 13, más 3 cadenas dinámicas list→get que
descubren un ID real en vivo para SUT/Superbancos/IG-EPN en vez de fijar
uno que pueda quedar obsoleto) contra un servidor recién levantado,
separado de `ci.yml` (que solo corre tests unitarios con HTTP mockeado en
cada push). GitHub avisa por correo a quienes ven el repo cuando una
ejecución programada falla — sin infraestructura de alertas nueva. Desde
2026-08-31 reintenta fuentes externas conocidas y distingue `degraded`
(CKAN con bloqueo regional o TLS de CENACE) de un fallo duro del servidor;
el resumen de Actions muestra las fuentes afectadas. Pendiente: alertas
específicas de cambio de esquema.

### `helpers/tls.py` — fallback "OS trust store" reemplazado por CA intermedia embebida (2026-09-02)

El smoke test diario falló en vivo (`get_cenace_tablero`, ejecución del
2026-09-02T13:38 en GitHub Actions) con `CERTIFICATE_VERIFY_FAILED`.
Diagnóstico con `openssl s_client`: `cenace.gob.ec`/`censoecuador.gob.ec`
(Sectigo "Public Server Authentication CA DV R36") y `superbancos.gob.ec`
(mismo emisor, variante "OV R36") nunca envían su CA intermedia en el
handshake — un error real de configuración del servidor, no un
certificado roto. El fallback anterior (`ssl.create_default_context()` sin
`cafile`, "OS trust store") funcionaba en una máquina de desarrollo
(Windows/macOS completan la cadena automáticamente vía la extensión AIA)
pero fallaba igual en un runner Linux limpio de GitHub Actions, que no
hace ese fetch. Corregido: las dos CAs intermedias (confirmado que ambas
encadenan a la misma raíz ya confiable en certifi, "Sectigo Public Server
Authentication Root R46") se descargaron y se embebieron en
`helpers/certs/sectigo_public_server_auth_intermediates.pem`;
`os_trust_context()` ahora construye el contexto desde `certifi.where()` +
ese bundle, determinista en cualquier plataforma. Verificado en vivo
contra los tres hosts tras el cambio. `certifi` pasó a dependencia
explícita (antes solo transitiva vía `httpx`).

