# Instancia pública en Oracle Cloud (Bogotá)

Notas de este fork (`dsanchezp18/EcuDataMCP`); el repositorio de origen no las
incluye. Salen de `docs/DEPLOYMENT.md` de la rama `deploy/oracle-bogota` (commits
`0aef351` y `2055803`, 2026-11-09), tal cual, sin cambios de contenido. Esa rama
también cambia `README.md` y `CHANGELOG.md`, archivos compartidos con el origen, así
que no se fusiona: este archivo es solo del fork y no choca con las fusiones del
origen.

La instancia pública corre desde el 2026-11-09 en una VM de Oracle Cloud
Always Free en Bogotá (`sa-bogota-1`): `https://129-38-110-203.sslip.io/mcp`
(`/health` para el estado). Está siempre encendida, sin arranque en frío, y
el disco guarda la base de financieros de Supercías entre reinicios.

- **VM:** Ampere A1 (ARM), 2 OCPU, 12 GB de RAM, 100 GB de disco, Ubuntu
  24.04. Usa cerca de 1 GB de RAM con el servidor en marcha.
- **Servicio:** `systemd` (`ecuador-mcp.service`) corre `main.py` desde un
  clon de la rama `main` del fork `dsanchezp18/EcuDataMCP` con
  `MCP_TRANSPORT=http`, `MCP_HOST=0.0.0.0`, `MCP_PORT=8000`,
  `MCP_PROFILE=public`, `MCP_REQUIRE_AUTH=0`, `MCP_RATE_LIMIT_REQUESTS=120`
  por 60 s, `FORWARDED_ALLOW_IPS=127.0.0.1` y `ECUADOR_MCP_USAGE_LOG=1`. Con un host distinto de
  loopback el SDK no aplica su filtro de `Host` (con `127.0.0.1` responde
  421 detrás del proxy).
- **Proxy:** Caddy con certificado de Let's Encrypt para el nombre de
  [sslip.io](https://sslip.io), que resuelve a la IP de la VM. Solo reenvía
  `/mcp`, `/health` y `/usage`; el resto responde 404. Para pasar a un dominio propio
  basta un registro A a `129.38.110.203` y cambiar el nombre en
  `/etc/caddy/Caddyfile`.
- **Red:** el firewall de la VCN y el `iptables` de la VM abren solo 22, 80 y
  443. El puerto 8000 no es accesible desde fuera.
- **Sin token:** los conectores personalizados de Claude y ChatGPT solo
  aceptan OAuth o ninguna autenticación, no un token Bearer fijo. El servidor
  solo lee datos públicos; el límite por IP queda activo.
- **Uso:** `https://129-38-110-203.sslip.io/usage` da llamadas, errores y
  latencia por herramienta desde el último reinicio. Cada llamada se añade
  además a `~/EcuDataMCP/data/usage.jsonl` (herramienta, resultado y
  duración, nunca argumentos), que sobrevive a reinicios y resume
  `uv run python scripts/usage_report.py`. Caddy guarda cada petición en
  `/var/log/caddy/ecudatamcp-access.log` (JSON, rota a 50 MB, 90 días); el
  `User-Agent` distingue Claude de ChatGPT.
- **Conectores:** "EcuDataMCP (Bogotá)" en la organización de Claude de LIDE
  (cada miembro pulsa Connect una vez; Claude no permite conexión automática
  para conectores personalizados sin OAuth) y en el espacio de ChatGPT de
  LIDE (instalado para todo el espacio).
- **Actualizar:** se actualiza sola cada hora desde `main` del fork
  ([Actualización automática](#actualización-automática-opcional)). Para no
  esperar: `sudo systemctl start ecuador-mcp-update.service`.

La instancia anterior en Render (plan gratuito, Oregon,
`https://ecuador-mcp-lb0s.onrender.com/mcp`) se suspendía tras unos 15
minutos sin tráfico y no tenía disco persistente.

**Alcance por origen (2026-11-04 y 2026-11-09).** Se probaron 57 URLs de
fuentes, una petición por URL y por origen. Cuenta como respuesta cualquier
código HTTP salvo 403. Resultados:

| Origen | URLs que respondieron (de 57) |
|---|---|
| VPN con salida en Ecuador | 52 |
| Render Oregon | 47 |
| Oracle Cloud Bogotá (2026-11-09) | 46 |
| Azure, las nueve regiones de EE. UU. | 44-45 |
| Azure Mexico Central y Chile Central | 44 |
| Conexión residencial en Canadá (Shaw, Edmonton) | 41 |
| Azure Canada Central y Canada East | 38-39 |
| Azure Brazil South | 34 |

Hallazgos:

- **Oracle Bogotá frente a Render y Canadá:** llega a las dos apps de
  Supercías, ANDA, `censoecuador.gob.ec`, SERCOP, EERSSA y a INEVAL BI (que
  falla desde todos los demás orígenes). No llega al CKAN de Cuenca,
  infoMIES, SEPS, el Ministerio del Trabajo, MINEDEC ni `www.sri.gob.ec`
  (conexión reiniciada), y CNE devuelve 403 como a Azure.
- **Render frente a Azure EE. UU.:** Render llega además a
  `www.igepn.edu.ec` y CNE, que devuelven 403 a todas las regiones de Azure.
- **IP de Canadá, residencial o de centro de datos:** no llegan a Supercías,
  SERCOP, SIGTIERRAS, el Ministerio del Trabajo ni el CKAN de Cuenca.
- **IP de Latinoamérica:** solo Mexico y Chile (y la VPN) llegan a ANDA y a
  `censoecuador.gob.ec`, pero desde ahí no responden el Ministerio del Trabajo
  ni el CKAN de Cuenca, y Emelnorte devuelve 418.
- **Brazil South** es el peor origen: además no llega a `www.gob.ec`, MSP, la
  SGR, ARCSA, MEF/MDEP, Ambiente y Energía ni CNIG.
- **Solo desde la VPN:** infoMIES, SEPS y MINEDEC. Hace falta
  `ECUADOR_MCP_GEO_PROXY` con salida en Ecuador.
- **Fallan desde todos los orígenes:** `reportes.arconel.gob.ec` responde
  "Error en runtime" (500) o no responde.

Una instancia en Azure Container Apps (Brazil South, luego East US) funcionó
el 2026-11-04 y se retiró el mismo día. Costaba unos 25-40 USD al mes y no
llegaba a más fuentes que Render.

**Segunda ronda en nubes de Azure y Google (2026-12-14).** Se probaron 29
URLs, una petición por URL y por origen (`curl`, 12 s de tope, User-Agent de
navegador), desde contenedores de Azure Container Instances y VMs e2-micro de
Google Compute Engine creados para la prueba y borrados después. Cuenta como
respuesta cualquier código HTTP salvo 403 y la falta de conexión (`000`). No se
probó Oracle ni Render en esta ronda; no son comparables con la tabla anterior
porque la lista de URLs es otra.

| Origen | URLs que respondieron (de 29) |
|---|---|
| PC local, sin proxy (referencia) | 26 |
| GCP Santiago (`southamerica-west1`) | 19 |
| Azure Chile Central | 18 |
| GCP Querétaro (`northamerica-south1`) | 17 |
| Azure Mexico Central | 16 |
| Azure East US | 14 |
| Azure Canada Central | 11 |
| GCP São Paulo (`southamerica-east1`) | 11 |
| Azure Brazil South y Brazil Southeast | 10 |

Códigos por host, solo donde los orígenes difieren (`-` = no conecta).
Columnas: PC local; GCP Santiago, Querétaro, São Paulo; Azure Chile, México,
East US, Canadá, Brasil (las dos regiones dieron lo mismo).

| Host | PC | GCP Scl | GCP Qro | GCP Sao | AZ Chi | AZ Mex | AZ EUS | AZ Can | AZ Bra |
|---|---|---|---|---|---|---|---|---|---|
| `www.datosabiertos.gob.ec` | 200 | 403 | 403 | 403 | 403 | 403 | 403 | 403 | 403 |
| `anda.inec.gob.ec` | 404 | 404 | 404 | 403 | 404 | 404 | 403 | 403 | 403 |
| `eerssa.gob.ec` | 301 | 301 | 403 | 301 | 301 | 403 | 403 | 403 | 301 |
| `mercadodevalores` / `appscvsmovil` / `www.supercias.gob.ec` | 200/302 | 200/302 | 200/302 | - | 200/302 | 200/302 | 200/302 | - | - |
| `www.salud.gob.ec`, `www.gestionderiesgos.gob.ec` | 200 | 200 | 200 | - | 200 | 200 | 200 | 200 | - |
| `www.superbancos.gob.ec` | 200 | 200 | 200 | - | 200 | 200 | - | - | - |
| `www.igepn.edu.ec` | 200 | 200 | 200 | 200 | 403 | 403 | 403 | 403 | 403 |
| `www.cne.gob.ec` | 200 | 403 | 403 | 403 | 403 | 403 | 403 | 403 | 403 |
| `www.seps.gob.ec` | 200 | 200 | 200 | 404 | 200 | 200 | 200 | 200 | 404 |
| `www.trabajo.gob.ec` | 200 | 200 | - | - | 200 | - | - | - | - |
| `reportes.arconel.gob.ec`, `www.compraspublicas.gob.ec`, `info.desarrollohumano.gob.ec`, `educacion.gob.ec`, `www.cenace.gob.ec` | 200/301 | - | - | - | - | - | - | - | - |

Sin diferencias entre orígenes: `www.ecuadorencifras.gob.ec`, `www.sri.gob.ec`,
`srienlinea.sri.gob.ec`, `www.bce.fin.ec`, `contenido.bce.fin.ec`,
`www.inamhi.gob.ec`, `www.iess.gob.ec` y `data.iadb.org` responden en todos;
`www.gob.ec`, `censoecuador.gob.ec` e `ide.ambiente.gob.ec` no conectan en
ninguno, la PC local incluida.

Hallazgos:

- **Ninguna región de Azure ni de Google sustituye a una IP en Ecuador.** El
  CKAN nacional da 403 en todas; infoMIES, MINEDEC, ARCONEL, compras públicas
  y CENACE no conectan desde ninguna, y CNE da 403 en todas.
- **Brasil es el peor origen** en ambas nubes (10 y 11 de 29): no llega a
  Supercías, Salud, la SGR ni Superbancos.
- **Santiago (GCP) fue el mejor origen en la nube:** además de lo que llegan
  Chile y México, llega a `www.igepn.edu.ec` (403 desde Azure) y a
  `www.trabajo.gob.ec`. Querétaro y São Paulo también llegan a IG-EPN.
- **Chile y México (Azure y GCP)** llegan a Supercías, Salud, la SGR y SEPS,
  lo mismo que Oracle Bogotá; no hay ganancia frente a la VM actual.
- Una sola petición por origen: un fallo aislado puede ser ruido de la red.
  Las VMs de GCP se crearon en el proyecto `hub-app-511108`; el proveedor
  `Microsoft.ContainerInstance` se registró en la suscripción personal de Azure.

**Tabla general por fuente (2026-12-14).** Mismas 29 URLs, con la mejor región
de cada nube (Santiago en GCP, Chile Central en Azure). "Local" es una PC en
Quito (Telconet), es decir, con IP ecuatoriana. Render se midió con `read_pdf`
(`ecuador-render`): distingue "conecta" de "no conecta", pero no el código HTTP,
así que `~` marca hosts donde conecta y el estado no se pudo confirmar. La
columna "VPN Canadá" no se midió en esta ronda. "Oracle Bogotá" se midió desde la
propia VM con el mismo script de `curl` (una petición por URL, 12 s de tope):
`000` en `curl` cuenta como "no".

| Fuente (host) | Local (Quito) | GCP Santiago | Azure Chile | Render | Oracle Bogotá | VPN Canadá |
|---|---|---|---|---|---|---|
| `www.datosabiertos.gob.ec` (CKAN) | sí | 403 | 403 | 403 | 403 | pendiente |
| `www.gob.ec` | no | no | no | conecta | no (HTTP/2 cerrado) | pendiente |
| `www.ecuadorencifras.gob.ec` | sí | sí | sí | sí | sí | pendiente |
| `anda.inec.gob.ec` | sí (404 en la ruta de prueba) | sí (404) | sí (404) | 403 | sí (404) | pendiente |
| `censoecuador.gob.ec` | no | no | no | certificado inválido | certificado inválido | pendiente |
| `reportes.arconel.gob.ec` | sí (11 s) | no | no | `~` | no con `curl` (falta la CA intermedia) | pendiente |
| `www.compraspublicas.gob.ec` | sí | no | no | no | no | pendiente |
| `eerssa.gob.ec` | sí | sí | sí | `~` | sí | pendiente |
| `mercadodevalores.supercias.gob.ec` | sí | sí | sí | sí | sí | pendiente |
| `appscvsmovil.supercias.gob.ec` | sí | sí | sí | sí | sí | pendiente |
| `www.supercias.gob.ec` | sí | sí | sí | sí | sí | pendiente |
| `info.desarrollohumano.gob.ec` (infoMIES) | sí | no | no | no | no | pendiente |
| `www.salud.gob.ec` | sí | sí | sí | sí | sí | pendiente |
| `www.gestionderiesgos.gob.ec` | sí | sí | sí | sí | sí | pendiente |
| `educacion.gob.ec` (MINEDEC) | sí | no | no | no | no | pendiente |
| `www.superbancos.gob.ec` | sí | sí | sí | no | sí | pendiente |
| `www.sri.gob.ec` | sí | sí | sí | sí | no (conecta, sin respuesta) | pendiente |
| `srienlinea.sri.gob.ec` | sí | sí | sí | sí | sí (2,1 s); en un reintento no respondió | pendiente |
| `www.bce.fin.ec` | sí | sí | sí | sí | sí | pendiente |
| `contenido.bce.fin.ec` | sí | sí | sí | sí | sí | pendiente |
| `www.igepn.edu.ec` | sí | sí | 403 | sí | sí | pendiente |
| `www.cne.gob.ec` | sí | 403 | 403 | `~` | 403 | pendiente |
| `www.inamhi.gob.ec` | sí | sí | sí | sí | sí | pendiente |
| `www.iess.gob.ec` | sí | sí | sí | sí | sí | pendiente |
| `www.seps.gob.ec` | sí | sí | sí | sí | sí | pendiente |
| `www.trabajo.gob.ec` | sí | sí | sí | no | sí | pendiente |
| `www.cenace.gob.ec` | sí | no | no | sí | no con `curl` (falta la CA intermedia) | pendiente |
| `data.iadb.org` | sí | sí | sí | sí | sí | pendiente |
| `ide.ambiente.gob.ec` | no | no | no | no | no | pendiente |
| **Total que responde (de 29)** | **26** | **19** | **18** | **20** | **18** | pendiente |

Notas: `censoecuador.gob.ec` falla en todos los orígenes por el certificado (en
Render el error dice "Hostname mismatch"), no por geobloqueo. `ide.ambiente.gob.ec`
no conecta en ninguno. Render confirmó con sus herramientas reales el 403 del
CKAN nacional y la respuesta de IG-EPN (`search_informes_igepn`).

Notas sobre la columna de Oracle (2026-12-14):

- **Cuenta 18 de 29 con `curl`, 20 con las herramientas.** ARCONEL y CENACE
  fallan en `curl` porque sus servidores no envían la CA intermedia
  ("unable to get local issuer certificate"). Las herramientas la resuelven con
  `with_tls_fallback` (`helpers/http_client.py`), y la sonda de `/health` las da
  `ok` desde la VM; `curl` no usa esa escalera, así que subestima esos dos hosts.
- **El SRI es intermitente desde la VM.** `www.sri.gob.ec` conectó y no
  respondió; `srienlinea.sri.gob.ec` respondió 200 en la primera pasada (2,1 s)
  y agotó el tiempo en un reintento de la misma tarde. Esa es la razón de que
  el SRI vaya a Render en `helpers/routing.py`.
- `www.gob.ec` cierra el flujo HTTP/2 con `PROTOCOL_ERROR` (la nota de octubre
  decía que lo reiniciaba). `censoecuador.gob.ec` sin `www` falla por el
  certificado, igual que desde Render; con `www` responde 200.
- Frente a Render, Oracle llega a Supercías (las tres URLs), ANDA, Superbancos
  y Trabajo, que Render no alcanza, y no llega al SRI. Ninguna de las dos llega
  al CKAN nacional (403), infoMIES, MINEDEC ni a `www.compraspublicas.gob.ec`.
- El estado vivo de cada fuente, por origen, está en `GET /health` (`sources`);
  esta tabla es la foto de la encuesta.

## Estado y mantenimiento (2026-11-17)

Lo que sigue describe cómo está la VM hoy y cómo reconstruirla. Las cifras salen
de mediciones del 2026-11-17 (hechas en la propia VM, o desde Render y Canadá
donde se indica).

### Parches y reinicios

- `unattended-upgrades` está activo, pero sin `Automatic-Reboot`: tras un
  parche de kernel o de `libc6` el servicio sigue con la versión vieja hasta que
  alguien reinicia. Revisar con
  `[ -f /var/run/reboot-required ] && cat /var/run/reboot-required.pkgs`.
- Reinicio: `sudo systemctl reboot`. El corte fue de unos 35 s el 2026-11-17.
  Antes de reiniciar hay que comprobar que `ssh.socket`, `ecuador-mcp`, `caddy`
  y `netfilter-persistent` están `enabled` y que las reglas guardadas en
  `/etc/iptables/rules.v4` incluyen 22, 80 y 443 (si no, los puertos 80 y 443
  desaparecen tras el reinicio). Después: `systemctl --failed` vacío y `/health`
  en `ok`.
- Último reinicio: 2026-11-17, kernel `7.0.0-1016-oracle`.

### Acceso SSH

- Solo con clave (`PasswordAuthentication no`). En los 7 días anteriores al
  2026-11-17 hubo 18 928 intentos fallidos desde Internet.
- `fail2ban` instalado el 2026-11-17 con la jaula `sshd` por defecto (5 fallos,
  bloqueo de 10 min): `sudo fail2ban-client status sshd`.

### Aislamiento del servicio (systemd)

El servicio corre como `ubuntu` y escribe solo en `~/EcuDataMCP/data` (base de
Supercías, `usage.jsonl`, estado y bloqueo de la reconstrucción). Los drop-ins
de `/etc/systemd/system/ecuador-mcp.service.d/`:

- `10-hardening.conf`: `NoNewPrivileges`, `PrivateTmp`, `PrivateDevices`,
  `ProtectSystem=strict`, `ProtectHome=read-only` con
  `ReadWritePaths=/home/ubuntu/EcuDataMCP/data`, `ProtectKernel*`,
  `ProtectControlGroups`, `ProtectClock`, `ProtectHostname`, `RestrictSUIDSGID`,
  `RestrictRealtime`, `RestrictNamespaces`, `LockPersonality`,
  `RestrictAddressFamilies=AF_INET AF_INET6 AF_UNIX`,
  `SystemCallArchitectures=native`, `SystemCallFilter=@system-service`,
  `CapabilityBoundingSet=` (vacío), `UMask=0027`.
- `20-hide-tools.conf`: `Environment=ECUADOR_MCP_HIDE_TOOLS=...` (ver más abajo).

`systemd-analyze security ecuador-mcp` pasó de 9.2 UNSAFE a 1.8 OK. Antes de
aplicarlo se probó con una unidad transitoria con las mismas propiedades: el
servidor, las llamadas a la red, la lectura de SQLite, la escritura del registro
de uso y la reconstrucción completa de la base de Supercías (3 min 44 s)
funcionan dentro. Si una versión futura necesita escribir en otra ruta, hay que
añadirla a `ReadWritePaths`. Para volver atrás: borrar los dos archivos y ejecutar
`sudo systemctl daemon-reload && sudo systemctl restart ecuador-mcp`.

### Cabeceras de Caddy

`Strict-Transport-Security`, `X-Content-Type-Options: nosniff`,
`Referrer-Policy: no-referrer` y sin cabecera `Server`. La copia anterior está
en `/etc/caddy/Caddyfile.bak-20261117`. Validar siempre como el usuario del
servicio (como `ubuntu` falla al abrir el registro):
`sudo -u caddy caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile`
y recargar con `sudo systemctl reload caddy`.

### Herramientas ocultas y fuentes que esta VM no alcanza

`20-hide-tools.conf` oculta `search_contratos`, `get_contrato_info`,
`get_resumen_compras`, `search_infomies_bases_mensuales` y
`search_infomies_boletines_zonales` (83 tools en vez de 88): SERCOP e infoMIES no
responden desde Oracle Bogotá, así que esas tools solo podían fallar.

Medido el 2026-11-17 desde esta VM:

| Fuente | Resultado |
|---|---|
| CKAN nacional (`www.datosabiertos.gob.ec`) | 403 de CloudFront para cualquier cliente fuera de Ecuador: igual con `www` o apex, cualquier User-Agent, cabeceras o versión de HTTP; también desde Render, GitHub Actions y Azure |
| CKAN `iadb` y `latacunga` | funcionan |
| CKAN `cuenca` | no conecta desde Bogotá (sí desde Render) |
| ANDA, Supercías, IESS | funcionan |
| SERCOP, infoMIES, MINEDEC | no responden |
| SRI (`www.sri.gob.ec`) | conexión reiniciada (también desde Canadá) |

La única salida para el CKAN nacional es un egress en Ecuador
(`ECUADOR_MCP_GEO_PROXY`, ver `docs/GEOBLOCK_PLAN.md`).

### Riesgo: recuperación por inactividad

Oracle puede recuperar una instancia Always Free inactiva. Según su
[página oficial](https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier_topic-Always_Free_Resources.htm),
una instancia se considera inactiva si, durante 7 días, el percentil 95 de CPU,
la red y (solo en A1) la memoria están todos por debajo del 20 %. Esta VM está
muy por debajo: CPU p95 de 0.71 % y memoria de 5.6 %. La página no menciona un
plazo de aviso ni una exención para cuentas de pago por uso (Pay As You Go); lo
segundo solo lo afirma un blog de terceros y no está verificado. Qué hacer:
vigilar el correo de la cuenta de Oracle, tener un chequeo externo de `/health` y,
si pasa, reconstruir con la lista siguiente. Como el nombre `sslip.io` lleva la
IP, una VM nueva cambia la URL y cada conector (Claude, ChatGPT) tendría que
volver a conectarse; con un dominio propio bastaría cambiar un registro A.

**2026-11-20:** la cuenta se pasó a Pay As You Go. Que eso exima de la
recuperación sigue sin estar verificado, así que el temporizador de abajo se
mantiene: no cuesta nada (solo CPU) y se puede quitar cuando se confirme la
exención. Las instancias dentro de los límites Always Free siguen sin costo; un
aviso de presupuesto bajo (p. ej. 1 USD) en la consola de Oracle avisaría si
alguna otra cosa empieza a facturar.

#### Temporizador `keep-active` (2026-11-20)

Para que Oracle no clasifique la VM como inactiva hay un temporizador de systemd,
`keep-active.timer`, que cada hora (más un retraso aleatorio de hasta 10 minutos)
lanza `keep-active.service`: un bucle ocupado por núcleo (2) durante 10 minutos.
Oracle solo la marca como inactiva si CPU, red y memoria están **todas** bajo el
20 % en el percentil 95 de 7 días, así que basta con superar una. Con 10 minutos
por hora (cerca del 17 % del tiempo al 100 %) el p95 de CPU queda muy por encima.

- Corre con `Nice=19`, `CPUSchedulingPolicy=idle`, `IOSchedulingClass=idle` y
  `DynamicUser`, así que el servicio MCP siempre tiene prioridad. Comprobado el
  2026-11-20 con la unidad real: durante la ráfaga la CPU marcó 100 % y `/health`
  siguió respondiendo en 0,1 s, igual que sin ella.
- Quitarlo: `sudo systemctl disable --now keep-active.timer && sudo rm
  /etc/systemd/system/keep-active.service /etc/systemd/system/keep-active.timer
  /usr/local/bin/keep-active.sh && sudo systemctl daemon-reload`.
- Límites: no hay forma de consultar cómo clasifica Oracle la instancia, así que
  no se ha visto aún su efecto; es una zona gris de los términos de Oracle y la
  decisión la tomó la persona titular de la cuenta. No sustituye el chequeo
  externo de `/health` ni vigilar el correo.

`/usr/local/bin/keep-active.sh` (modo 755):

```sh
#!/bin/sh
# Keeps the instance from looking idle to Oracle's Always Free reclaim check.
# Runs one busy loop per core for the given number of seconds (default 600).
# keep-active.timer starts it at idle priority, so the real service always wins.
seconds="${1:-600}"
for _ in $(seq "$(nproc)"); do
    timeout "$seconds" sh -c 'while :; do :; done' &
done
wait
exit 0
```

`/etc/systemd/system/keep-active.service`:

```ini
[Unit]
Description=CPU burst so the instance is not idle for Oracle's reclaim check

[Service]
Type=oneshot
ExecStart=/usr/local/bin/keep-active.sh 600
Nice=19
CPUSchedulingPolicy=idle
IOSchedulingClass=idle
DynamicUser=yes
NoNewPrivileges=yes
PrivateTmp=yes
ProtectSystem=strict
ProtectHome=yes
TimeoutStartSec=15min
```

`/etc/systemd/system/keep-active.timer`:

```ini
[Unit]
Description=Hourly CPU burst so the instance is not idle (see docs/ORACLE_INSTANCE.md)

[Timer]
OnCalendar=hourly
RandomizedDelaySec=10min

[Install]
WantedBy=timers.target
```

Para instalarlo: copiar los tres archivos, `sudo systemctl daemon-reload` y
`sudo systemctl enable --now keep-active.timer`.

### Reconstruir la VM desde cero

1. Región `sa-bogota-1`, forma `VM.Standard.A1.Flex` (2 OCPU, 12 GB), Ubuntu
   24.04, 100 GB de disco, IP pública. Abrir 22, 80 y 443 en la lista de
   seguridad de la VCN.
2. En la VM: abrir 22, 80 y 443 en `iptables` con regla final `REJECT` y
   guardarlas (`sudo netfilter-persistent save`).
3. `sudo apt-get install -y git caddy fail2ban` e instalar `uv`
   (`curl -LsSf https://astral.sh/uv/install.sh | sh`).
4. Clonar el fork y sincronizar:
   `git clone https://github.com/dsanchezp18/EcuDataMCP.git ~/EcuDataMCP`, luego
   `cd ~/EcuDataMCP && ~/.local/bin/uv sync --no-dev`. Crear también
   `mkdir -p ~/EcuDataMCP/data`: un clon nuevo no lo trae, y el drop-in de
   aislamiento lo lista en `ReadWritePaths`, así que systemd no arranca el
   servicio si no existe.
5. `/etc/systemd/system/ecuador-mcp.service`:

```ini
[Unit]
Description=EcuDataMCP (streamable HTTP)
After=network-online.target
Wants=network-online.target

[Service]
User=ubuntu
WorkingDirectory=/home/ubuntu/EcuDataMCP
Environment=MCP_TRANSPORT=http
Environment=MCP_HOST=0.0.0.0
Environment=MCP_PORT=8000
Environment=MCP_PROFILE=public
Environment=MCP_REQUIRE_AUTH=0
Environment=MCP_MAX_CONCURRENT_REQUESTS=8
Environment=MCP_RATE_LIMIT_REQUESTS=120
Environment=MCP_RATE_LIMIT_WINDOW_SECONDS=60
Environment=FORWARDED_ALLOW_IPS=127.0.0.1
Environment=LOG_LEVEL=INFO
Environment=ECUADOR_MCP_USAGE_LOG=1
ExecStart=/home/ubuntu/EcuDataMCP/.venv/bin/python main.py
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
```

6. Los dos drop-ins descritos arriba y `/etc/caddy/Caddyfile` (cambiar el nombre
   por `<IP con guiones>.sslip.io`):

```caddyfile
129-38-110-203.sslip.io {
	encode gzip
	header {
		Strict-Transport-Security "max-age=31536000"
		X-Content-Type-Options "nosniff"
		Referrer-Policy "no-referrer"
		-Server
	}
	log {
		output file /var/log/caddy/ecudatamcp-access.log {
			roll_size 50MiB
			roll_keep 10
			roll_keep_for 2160h
		}
		format json
	}
	@allowed path /mcp /mcp/* /health /usage
	handle @allowed {
		reverse_proxy 127.0.0.1:8000
	}
	handle {
		respond "EcuDataMCP: use /mcp (MCP endpoint), /health or /usage" 404
	}
}
```

7. `sudo systemctl daemon-reload && sudo systemctl enable --now ecuador-mcp
   caddy fail2ban`. La base de Supercías se reconstruye sola al arrancar (unos
   4 minutos, descarga de ~356 MB); `/health` muestra `construccion_en_curso`.
8. Comprobar desde fuera: solo 22, 80 y 443 abiertos, `/health` en `ok` y
   `tools/list` con 83 tools.
9. Reinstalar el temporizador `keep-active` (sección "Riesgo: recuperación por
   inactividad"), o una VM nueva volverá a quedar bajo el umbral de inactividad.
   Si se usaban, reinstalar también los de actualización y respaldo (abajo).

### Actualizar a mano, con comprobación y vuelta atrás

```bash
cd ~/EcuDataMCP && git rev-parse --short HEAD     # anotar: punto de vuelta atrás
git pull --ff-only && ~/.local/bin/uv sync --no-dev
.venv/bin/python -c "import main"                  # debe terminar sin error
sudo systemctl restart ecuador-mcp
curl -s http://127.0.0.1:8000/health               # status ok
git rev-parse HEAD                                 # debe ser el "commit" de /health
```

`/health` devuelve `commit` (el SHA del que arrancó el servicio) desde la versión
posterior a la 0.15.3; antes solo daba `version`, y dos instancias en la misma
versión podían estar en commits distintos sin que se notara. Para saber si la VM
quedó atrás del `main` de este fork, desde cualquier máquina:

```bash
git ls-remote https://github.com/dsanchezp18/EcuDataMCP.git refs/heads/main
curl -s https://129-38-110-203.sslip.io/health      # comparar "commit"
curl -s https://ecuador-mcp-lb0s.onrender.com/health # Render: se actualiza solo
```

Render toma el SHA de `RENDER_GIT_COMMIT`; la VM, de `git rev-parse HEAD` en el
clon. Si los tres no coinciden, la VM necesita el bloque de arriba.

Si falla: `git reset --hard <commit anotado>`, `uv sync --no-dev` y reiniciar. La
reconstrucción de la base se dispara sola cuando cambia la versión del esquema.

### Actualización automática (opcional)

Instalada en la VM desde el 2026-12-25; los pasos sirven para una VM nueva.
`ecuador-mcp-update.timer` lanza `deploy/update.sh` cada hora (con hasta 15
minutos de retraso aleatorio). El script:

1. No hace nada si el clon ya está en `origin/main`.
2. Avanza solo por fast-forward, corre `uv sync --no-dev --locked` y comprueba
   `import main` antes de tocar el servicio. Si algo de esto falla, deja el commit
   anterior sin haber reiniciado.
3. Reinicia y espera hasta 120 s a que `/health` devuelva el commit nuevo. Si no
   llega, vuelve al commit anterior y reinicia otra vez. Ese commit no se reintenta
   hasta que `main` avance, para no causar un corte cada hora.

Se detiene con un mensaje, sin cambiar nada, si hay archivos editados en el clon, si
no está en la rama `main` o si `origin/main` no desciende del commit local (historia
remota reescrita o commits locales). Ese último caso nunca se resuelve solo: alguien
tiene que mirar qué pasó.

**Antes de activarlo:** todo lo que llegue a `main` del fork correrá en la VM en
menos de hora y cuarto, sin que nadie lo revise allí y sin esperar a CI. Conviene
proteger la rama en GitHub (sin `force push` y con CI obligatorio), como está la del
fork desde el 2026-12-25.

Instalación, en la VM. La primera vez hay que actualizar a mano para tener
`deploy/`:

```bash
cd ~/EcuDataMCP && git status --short              # debe salir vacío
git pull --ff-only && ~/.local/bin/uv sync --no-dev
sudo systemctl restart ecuador-mcp

# Permiso para reiniciar solo este servicio, sin contraseña
sudo visudo -cf deploy/ecuador-mcp-update.sudoers
sudo install -m 440 -o root -g root deploy/ecuador-mcp-update.sudoers \
  /etc/sudoers.d/ecuador-mcp-update

deploy/update.sh                                   # "Al día: ..."

sudo install -m 644 deploy/ecuador-mcp-update.service \
  deploy/ecuador-mcp-update.timer /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl start ecuador-mcp-update.service    # prueba con systemd
journalctl -u ecuador-mcp-update -n 20
sudo systemctl enable --now ecuador-mcp-update.timer
```

El script corre como `ubuntu` y solo usa `sudo` para
`systemctl restart ecuador-mcp`. Muchas imágenes de Ubuntu en la nube ya dan a ese
usuario `sudo` sin contraseña para todo; en ese caso la regla no reduce permisos,
solo hace que el script siga funcionando si se quita ese acceso amplio
(`sudo -l` lo muestra).

Uso diario:

```bash
systemctl list-timers ecuador-mcp-update.timer
journalctl -u ecuador-mcp-update --since "2 days ago"
systemctl --failed                                 # un rechazo o una vuelta atrás sale aquí
UPDATE_RETRY=1 deploy/update.sh                    # reintentar un commit que ya falló
sudo systemctl disable --now ecuador-mcp-update.timer   # apagarlo
```

- Códigos de salida: `0` actualizado o al día; `1` se detuvo o volvió atrás; `2`
  tampoco arrancó el commit anterior y el servicio necesita atención; `75` ya hay
  otra actualización en curso.
- Si el servicio define `ECUADOR_MCP_COMMIT`, hay que quitarlo: `/health`
  devolvería siempre ese valor y cada actualización se desharía.
- Los archivos de `/etc` son copias. Si cambian en `deploy/`, hay que repetir los
  `install`; `update.sh` sí se actualiza con el clon.
- Si el puerto o el nombre del servicio son otros: `UPDATE_HEALTH_URL`,
  `UPDATE_SERVICE` y `UPDATE_HEALTH_TIMEOUT` (con otro servicio cambia también la
  regla de `sudoers`).

### Respaldo y restauración de los datos (opcional)

Instalado en la VM desde el 2026-12-25, a diario.

`scripts/backup_data.py` guarda `~/EcuDataMCP/data` en un `.tar.gz` con fecha y
conserva los 7 más recientes. Se puede correr con el servidor en marcha: las bases
SQLite se copian con la API de respaldo de SQLite y se comprueban antes de
archivarlas. El único dato que no se puede volver a descargar es `usage.jsonl`; las
bases de Supercías se reconstruyen solas, pero restaurarlas evita esperar. Con 477 MB
de datos, un respaldo de prueba ocupó 166 MB y tardó 19 s (en una máquina de
desarrollo, no en la VM). El `.env` no entra: está fuera de `data/`.

```bash
cd ~/EcuDataMCP
mkdir -p -m 700 ~/backups/ecuador-mcp              # la unidad falla si no existe
sudo install -m 644 deploy/ecuador-mcp-backup.service \
  deploy/ecuador-mcp-backup.timer /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl start ecuador-mcp-backup.service
journalctl -u ecuador-mcp-backup -n 20             # "Respaldo listo: ..."
sudo systemctl enable --now ecuador-mcp-backup.timer   # cada día, 03:40 en Bogotá
```

Estos respaldos están en el mismo disco: sirven ante un borrado o una base dañada, no
si Oracle recupera la VM. Para eso hay que copiarlos fuera, desde otra máquina:
`scp 'ubuntu@<IP>:backups/ecuador-mcp/*.tar.gz' .`

Para restaurar:

```bash
cd ~/EcuDataMCP
ls ~/backups/ecuador-mcp
sudo systemctl stop ecuador-mcp
.venv/bin/python scripts/backup_data.py restore \
  ~/backups/ecuador-mcp/<archivo>.tar.gz --overwrite
sudo systemctl start ecuador-mcp
```

Comprueba el archivo entero antes de reemplazar nada. Sin `--overwrite` se niega a
pisar archivos existentes; lo que no está en el respaldo se queda como estaba. Si
`usage.jsonl` tiene llamadas posteriores al respaldo, se pierden: conviene hacer un
respaldo nuevo antes.
