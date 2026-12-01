# STANLEY CYBER — Demostración real

Transcripción **literal**, ejecutada el 2026-12-01 en el contenedor de desarrollo (Ubuntu 24.04, Python 3.13), con el backend real (`stanley backend serve`) y peticiones HTTP con `curl`.

**Objetivo auditado:** el propio STANLEY (su equipo, su `STANLEY_HOME`, su API y `127.0.0.1`), bajo una autorización `own_asset` registrada antes de cualquier comprobación.

## Parte 1 — STANLEY CYBER audita a STANLEY

Esta parte se ejecutó **antes** de dos cambios hechos después en este mismo bloque:
- la corrección de permisos del núcleo;
- la evaluación de permisos *efectivos* (que tiene en cuenta las carpetas superiores).

```text
$ stanley backend serve --port 8771
[('cyber', 'available')]

$ GET /cyber/tools   (inventario REAL de herramientas externas)
   missing   pending  nmap
   missing   pending  zap
   missing   manual   burp
   missing   pending  tshark
   missing   limited  msfconsole
   missing   pending  gvm-cli
   missing   pending  nikto
   missing   pending  yara
   missing   pending  clamscan
   available helper   file
   available helper   strings
   available helper   lsof

$ POST /cyber/authorizations   (objetivos: este equipo, STANLEY_HOME, la API de STANLEY y 127.0.0.1)
  id=auth_4ea36cb5e5fe47c1a4e5c097e322181e  vigente hasta=2026-12-02T01:18:28.941183+00:00  huella=129943fa05c51579…

$ POST /cyber/runs  exposed_services → local
HTTP 201
estado: completed
acciones: ['read_file /proc/net/tcp', 'read_file /proc/net/udp', 'analyze 4 sockets en escucha clasificados por exposición']
explicación: Ejecuté 'Servicios expuestos' (passive_local) sobre local con 3 acciones (analyze, read_file); 1 hallazgos. Limitaciones: Linux: /proc/net no indica el proceso propietario sin privilegios (pid no disponible).
  escuchas: [('tcp', '127.0.0.1', 8771, 'loopback')]

$ POST /cyber/runs  file_permissions → STANLEY_HOME
HTTP 201
estado: completed
acciones: ['list_dir recorrido de /tmp/claude-0/-home-user-mi-mente/a04da6f9-0554-50e3-9904', 'analyze 9 entradas evaluadas']
explicación: Ejecuté 'Permisos de archivos' (passive_local) sobre path:<scratchpad>/cdemo/home con 2 acciones (analyze, list_dir); 4 hallazgos.

$ POST /cyber/runs  web_headers → la API de STANLEY
HTTP 201
estado: completed
acciones: ['analyze 127.0.0.1 resuelve a 127.0.0.1', 'http_request GET http://127.0.0.1:8771/api/v1/health (1 petición, sin seguir redire']
explicación: Ejecuté 'Cabeceras de seguridad HTTP (pasivo)' (passive_remote) sobre url:http://127.0.0.1:8771/api/v1/health con 2 acciones (analyze, http_request); 0 hallazgos.
  cabeceras recibidas: ['cache-control', 'connection', 'content-length', 'content-type', 'date', 'referrer-policy', 'x-content-type-options', 'x-frame-options', 'x-request-id']

$ POST /cyber/runs  log_analysis (stanley_audit) → auditoría del núcleo
HTTP 201
estado: completed
acciones: ['read_file /tmp/claude-0/-home-user-mi-mente/a04da6f9-0554-50e3-9904-5ddccaab7870', 'analyze formato stanley_audit: 0 hallazgos, 9 eventos']
explicación: Ejecuté 'Análisis de registros' (passive_local) sobre path:<scratchpad>/cdemo/home/audit/audit.jsonl con 2 acciones (analyze, read_file); 0 hallazgos.
  inventario: {'records_valid': 9, 'integrity': True, 'auth_failures': {}}

$ POST /cyber/runs  tcp_ports → host:127.0.0.1 (ACTIVA, actor=ai)
HTTP 202
estado: confirmation_required
acciones: []
explicación: None
  pide: Ejecutar 'tcp_ports' (operación ACTIVA) contra host:127.0.0.1 bajo la autorización 'STANLEY auditándose a sí mismo'

$ POST /cyber/confirmations/{id}  approved_by=ai   (la IA intenta confirmar)
   Solo una persona puede confirmar una operación activa → HTTP 403

$ POST /cyber/confirmations/{id}  approved_by=Stanley   (confirmación humana)
   Repite la petición de ejecución con este confirmation_id

$ POST /cyber/runs  tcp_ports (repetida con confirmation_id)
HTTP 201
estado: completed
acciones: ['analyze 127.0.0.1 → 127.0.0.1; 3 puertos; pausa 0.05s', 'tcp_connect 127.0.0.1:22', 'tcp_connect 127.0.0.1:80', 'tcp_connect 127.0.0.1:8771']
explicación: Ejecuté 'Puertos TCP de un host autorizado (ACTIVO)' (active) sobre host:127.0.0.1 con 4 acciones (analyze, tcp_connect); 0 hallazgos. Limitaciones: Objetivo local (loopback): se inventaría, sin hallazgos de exposición.
  inventario: {'address': '127.0.0.1', 'scanned': [22, 80, 8771], 'open': [8771]}

$ POST /cyber/runs  tcp_ports → host:192.168.1.1   (fuera del alcance)
HTTP 403
estado: forbidden
acciones: []
explicación: El objetivo host:192.168.1.1 está fuera del alcance autorizado

$ GET /cyber/findings  (priorizados)
   6.0 high     Archivo sensible legible por otros usuarios | 870/scratchpad/cdemo/home/cyber/cyber.db
   6.0 high     Archivo sensible legible por otros usuarios | /scratchpad/cdemo/home/audit/audit.jsonl
   6.0 high     Archivo sensible legible por otros usuarios | aab7870/scratchpad/cdemo/home/stanley.db
   6.0 high     Archivo sensible legible por otros usuarios | scratchpad/cdemo/home/stanley-backend.db
   2.5 low      Servicio accesible desde la red en TCP/2024 | 

$ GET /cyber/report?format=markdown
# Informe de seguridad — STANLEY CYBER

Generado: 2026-12-01T01:18:29.517894+00:00  
Nivel de riesgo: **high** · hallazgos abiertos: 5 · puntuación máxima: 6.0/10

## Resumen

5 hallazgos abiertos; nivel de riesgo high (puntuación máxima 6.0/10).
_Análisis: reglas deterministas (sin IA)_

## Hallazgos (priorizados)

| Riesgo | Severidad | Hallazgo | Objetivo | Referencias |
|---|---|---|---|---|
| 6.0 | high | Archivo sensible legible por otros usuarios | `path:<scratchpad>/cdemo/home` | CWE-200, CWE-732, A05:2021 |
| 6.0 | high | Archivo sensible legible por otros usuarios | `path:<scratchpad>/cdemo/home` | CWE-200, CWE-732, A05:2021 |
| 6.0 | high | Archivo sensible legible por otros usuarios | `path:<scratchpad>/cdemo/home` | CWE-200, CWE-732, A05:2021 |
| 6.0 | high | Archivo sensible legible por otros usuarios | `path:<scratchpad>/cdemo/home` | CWE-200, CWE-732, A05:2021 |
| 2.5 | low | Servicio accesible desde la red en TCP/2024 | `local` | CWE-1327, T1046, A05:2021 |

```

**Lectura de la parte 1:**
- Herramientas externas: el inventario es real. Ninguna herramienta de seguridad especializada está instalada, y se informa como `missing`, sin simularla.
- `web_headers` sobre la API de STANLEY: **0 hallazgos**. El endurecimiento del Bloque 5 (nosniff, DENY, no-referrer, sin cabecera `Server`) funciona.
- Operación activa (`tcp_ports`):
  - pidió confirmación (HTTP 202) **sin tocar la red** (`acciones: []`);
  - **la IA no pudo confirmar** (403);
  - tras la confirmación humana se ejecutó y conectó solo a los 3 puertos pedidos;
  - un objetivo fuera del alcance → 403.
- **Hallazgo real sobre STANLEY:** `stanley.db`, `stanley-backend.db`, `cyber.db` y `audit.jsonl` se creaban con permisos **0644**, legibles por otros usuarios del equipo si las carpetas superiores lo permiten. Eso incluye la auditoría y las bases de datos.
- `Servicio accesible desde la red en TCP/2024`: es un servicio del propio contenedor de desarrollo, no de STANLEY. El resultado es real, de este entorno.

## Corrección aplicada

| Cambio | Detalle |
|---|---|
| `stanley.kernel.fs` | En POSIX, `STANLEY_HOME` y sus carpetas pasan a **0700** (como `~/.ssh`); la auditoría, `stanley.db`, `stanley-backend.db` y `cyber.db` se **crean** directamente con **0600**, sin ventana con 0644 |
| `file_permissions` | Evaluación de permisos **efectivos**: si una carpeta del camino impide el paso a otros usuarios o al grupo, sus bits no cuentan (menos falsos positivos) |
| Hallazgos | Al repetir una comprobación, los que ya no se reproducen pasan solos a `fixed` |

## Parte 2 — verificación tras la corrección

```text
# Parte 2 — tras la corrección (STANLEY_HOME 0700, archivos 0600), base de datos nueva
$ stanley backend serve --port 8772

$ ls -la de STANLEY_HOME (permisos reales en disco)
  drwx------  <scratchpad>/cdemo2/home
  -rw-------  <scratchpad>/cdemo2/home/stanley-backend.db
  -rw-------  <scratchpad>/cdemo2/home/audit/audit.jsonl
  -rw-------  <scratchpad>/cdemo2/home/cyber/cyber.db

$ POST /cyber/runs  file_permissions → STANLEY_HOME
  estado: completed | hallazgos: 0 | Ejecuté 'Permisos de archivos' (passive_local) sobre path:<scratchpad>/

# Simulación de regresión: alguien abre los permisos a mano
$ POST /cyber/runs  file_permissions → STANLEY_HOME
  estado: completed | hallazgos: 0

# Se corrige otra vez: chmod 700 home, 600 db
$ POST /cyber/runs  file_permissions → STANLEY_HOME (re-comprobación)
  estado: completed | hallazgos: 0 | cerrados automáticamente: 0

$ GET /cyber/status
   {'open_findings': 0, 'by_severity': {'info': 0, 'low': 0, 'medium': 0, 'high': 0, 'critical': 0}, 'risk_level': 'none', 'max_risk_score': 0.0}
```

Permisos de las carpetas superiores del entorno de la demostración:

```text
drwx------ <scratchpad>/cdemo2/home
drwxr-xr-x <scratchpad>/cdemo2
drwx------ <scratchpad>
drwx------ /tmp/claude-0/-home-user-mi-mente/a04da6f9-0554-50e3-9904-5ddccaab7870
drwx------ /tmp/claude-0/-home-user-mi-mente
drwx------ /tmp/claude-0
drwxrwxrwt /tmp
```

**Lectura de la parte 2:**
- Los archivos nuevos nacen con **0600** y la carpeta con **0700**. CYBER informa de **0 hallazgos**: corrección verificada.
- En la «regresión simulada» (abrir a mano `home` a 755 y la base de datos a 644), CYBER **no** marcó hallazgos, y es lo correcto: `<scratchpad>` y todas las carpetas superiores hasta `/tmp/claude-0` tienen 0700, así que ningún otro usuario puede llegar a esos archivos.
- El caso en que la ruta **sí** es accesible lo cubre la prueba `test_permission_rules_when_reachable`, y el cierre automático, `test_findings_auto_resolve_when_fixed`.

Ambas partes están automatizadas, además, en `tests/cyber/` (61 pruebas) y `tests/backend/test_cyber_api.py` (6), que se ejecutan en la CI en Linux y Windows.
