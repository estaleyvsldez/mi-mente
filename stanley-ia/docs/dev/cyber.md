# STANLEY CYBER — documentación técnica

**Versión del módulo:** 0.1.0 · **Paquete:** `stanley.cyber` · **API:** `/api/v1/cyber` · **Estado:** implementación inicial (fases 1–3 completas; 4 y 8 parciales; 5–7 pendientes)

STANLEY CYBER es el módulo de **defensa y auditoría autorizada**. No es un chatbot: integra comprobaciones reales, guarda lo que hace y genera informes. **Solo actúa sobre activos propios o con autorización expresa**, y nunca realiza operaciones ofensivas (ver §5).

## 1. Arquitectura

```mermaid
flowchart LR
  CORE[STANLEY CORE / futuro] -->|contrato CyberModule| SVC
  API[/api/v1/cyber/] --> SVC
  CLI[stanley cyber] --> SVC
  subgraph CYBER[stanley.cyber — independiente del backend]
    SVC[CyberService] --> AUTH[AuthorizationService]
    AUTH --> POL[kernel.PermissionPolicy]
    SVC --> REG[CheckRegistry: 7 comprobaciones]
    REG --> RUN[SafeCommandRunner + IsolationProvider]
    SVC --> AN[analysis: riesgo + correlación]
    SVC --> AI[CyberAnalyst: interfaz IA, solo lectura]
    SVC --> REP[reports: JSON + Markdown]
    SVC --> KB[KnowledgeBase: CWE/OWASP/ATT&CK/CVE]
    SVC --> STO[(cyber.db: DocumentStore del núcleo)]
    SVC --> AUD[auditoría del núcleo]
  end
```

- **Desacoplado:** `stanley.cyber` solo depende del núcleo (`stanley.kernel`). El backend lo adapta a HTTP (`backend/api/routers/cyber.py`) y lo registra en `ModuleRegistry` como implementación real del contrato `CyberModule`. Por eso `/api/v1/modules` lo muestra como `available`.
- **Datos propios:**
  - `STANLEY_HOME/cyber/cyber.db`: autorizaciones, ejecuciones, hallazgos y conocimiento.
  - Cada decisión y cada ejecución también se anota en la auditoría encadenada del núcleo.
- **Integración futura** con CORE, DEV, BRAIN LAB, MEMORY y MISSION ENGINE: a través de `CyberService` (API interna) o del contrato `CyberModule`. Los resultados son estructurados e incluyen `actions` (qué se hizo) y `explanation`.

## 2. Estructura de carpetas

```
src/stanley/cyber/
├── __init__.py        CyberService, CyberError, VERSION
├── config.py          CyberSettings (datos en STANLEY_HOME/cyber, límites y tiempos)
├── models.py          OperationClass, FORBIDDEN_OPERATIONS, Severity, Authorization, FindingDraft…
├── targets.py         análisis, validación y alcance de objetivos (local/host/cidr/url/path)
├── authorization.py   autorizaciones, integridad SHA-256, confirmación humana de un solo uso
├── store.py           almacén propio sobre el DocumentStore del núcleo
├── runner.py          SafeCommandRunner (lista blanca) + IsolationProvider (niveles de aislamiento)
├── checks/            base.py (CheckSpec, CheckContext, CheckRegistry), common.py,
│                      services.py, permissions.py, logs.py, config_review.py, web.py, ports.py
├── knowledge/         kb.py (KnowledgeBase) + seed.json (54 entradas con fuente)
├── analysis.py        riesgo, priorización, postura, correlación
├── ai.py              CyberAnalyst (Protocol) + RuleBasedAnalyst (sin IA)
├── reports.py         informes JSON y Markdown
├── tools.py           inventario real de herramientas externas (ToolDiscovery del Bloque 3)
└── service.py         CyberService: orquestación y registro de acciones
```

## 3. Comprobaciones implementadas (7)

| ID | Fase | Dominio | Operación | Objetivo | Qué hace (de verdad) | Plataformas |
|---|---|---|---|---|---|---|
| `exposed_services` | 3 | defensa | pasiva local | `local` | Lee `/proc/net/{tcp,tcp6,udp,udp6}` (Linux) o `netstat -ano` (Windows, independiente del idioma) y clasifica cada escucha: loopback, todas las interfaces o una interfaz concreta. Puertos de riesgo (SMB, RDP, BD, Redis, API de Docker…) | Linux, Windows |
| `file_permissions` | 3 | defensa | pasiva local | `path:` | Recorre sin seguir enlaces simbólicos: archivos escribibles por todos, archivos sensibles legibles por otros, setuid/setgid. Usa **permisos efectivos**: tiene en cuenta si una carpeta del camino impide el paso | Linux, macOS (Windows/ACL: pendiente) |
| `log_analysis` | 3 | registros | pasiva local | `path:` | `auth`: fuerza bruta en ventana deslizante, acceso tras fallos (crítico), root, enumeración. `web`: SQLi, XSS, traversal, rutas sensibles, escáneres, barridos de 404. `stanley_audit`: integridad de la cadena y fuerza bruta de token. En todos, picos anómalos (media + 3σ) | Todas |
| `ssh_config_review` | 3 | configuración | pasiva local | `path:` | `sshd_config`: contraseñas vacías, protocolo 1, root, autenticación por contraseña, X11, MaxAuthTries (primera aparición, como OpenSSH) | Todas |
| `stanley_config_review` | 3 | configuración | pasiva local | `local` | Configuración efectiva de STANLEY: exposición del backend, CORS sin HTTPS, límite de peticiones, permisos de `.env` | Todas |
| `web_headers` | 4 | web | pasiva remota | `url:` | **Una** petición GET sin seguir redirecciones: HTTPS, HSTS, nosniff, clickjacking, CSP, Referrer-Policy, divulgación de versiones, cookies (HttpOnly, Secure, SameSite), CORS (incluido el reflejo de un origen ficticio) | Todas |
| `tcp_ports` | 4 | red | **activa** | `host:` | Conexión TCP a una lista limitada de puertos (máximo `max_ports` de la autorización), de una en una, con pausa; sin enviar datos ni identificar versiones. **Requiere confirmación humana** | Todas |

Cada hallazgo incluye:
- severidad (`info`–`critical`) y riesgo de 0 a 10 (severidad × exposición);
- referencias CWE, OWASP o ATT&CK, enriquecidas con título y URL desde la base de conocimientos;
- evidencia y recomendación;
- huella SHA-256 para deduplicar entre ejecuciones (`occurrences`).

Si una nueva ejecución de la misma comprobación sobre el mismo objetivo ya no lo reproduce, el hallazgo pasa solo a **`fixed`**.

## 4. Herramientas externas

Se inventarían **de verdad** con `ToolDiscovery`, que ejecuta el comando de versión si la herramienta existe (`GET /cyber/tools`, `stanley cyber tools`).

| Herramienta | Estado en el contenedor de desarrollo | Integración prevista |
|---|---|---|
| Nmap, OWASP ZAP, tshark (Wireshark), Greenbone/OpenVAS, Nikto | no instaladas | `pending`: adaptadores cuando exista el sandbox |
| YARA, ClamAV | no instaladas | `pending` (Fase 5) |
| Burp Suite | no instalada | `manual` (herramienta gráfica) |
| Metasploit Framework | no instalada | `limited`: solo módulos auxiliares de verificación; **la explotación está prohibida** |
| Kali Linux | — | Recomendado como **máquina virtual** aparte, nunca en el sistema principal |
| `file`, `strings`, `lsof` | instaladas | `helper` |

**No se ha instalado ninguna herramienta.** Instalar escáneres activos en el Dell requiere evaluar consumo, calor y riesgo, y disponer antes del sandbox (Bloque 3, E2).

## 5. Sistema de autorizaciones (obligatorio)

1. **Objetivo identificado:** `local`, `host:`, `cidr:` (como máximo /24 en IPv4 y /120 en IPv6), `url:` (solo http/https, sin credenciales) o `path:` (ruta real resuelta). Se rechazan `0.0.0.0/0`, las direcciones sin especificar, de difusión, de multidifusión o reservadas, y los comodines.
2. **Propiedad o autorización:**
   - base `own_asset` o `written_authorization` (esta última exige referencia);
   - **los objetivos públicos** (IP global o nombre externo) **exigen referencia documental**;
   - declaración escrita obligatoria (`acknowledgement`).
3. **Alcance:** cada ejecución comprueba que el objetivo está cubierto. Las URL se comparan por origen y prefijo de ruta, y las rutas por contención real, de modo que un enlace simbólico no puede salir de la carpeta autorizada.
4. **Operaciones permitidas:** `passive_local`, `passive_remote` y `active`. `intrusive` está **bloqueada** mientras no exista la verificación de vulnerabilidades.
5. **Límites:** vigencia de 1 a 30 días, `max_ports` (1–100) y `max_requests` (1–1000).
6. **Registro:** almacén propio y auditoría del núcleo. La autorización lleva una **huella SHA-256**: si alguien amplía el alcance a mano, se rechaza por estar «alterada».
7. **Confirmación de las operaciones activas:**
   - cada ejecución activa devuelve `confirmation_required` (HTTP 202) con un `confirmation_id` que **caduca a los 10 minutos** y está **ligado a la comprobación, el objetivo y los parámetros exactos**;
   - una persona confirma (`POST /cyber/confirmations/{id}`), lo que concede en el `PermissionPolicy` del núcleo una aprobación N2 **de un solo uso**;
   - **un actor de IA (`ai`, `model`, `stanley-ai`) no puede confirmar**, y sus peticiones se tratan como de origen no confiable.

**Operaciones prohibidas siempre**, registradas como `FORBIDDEN` en el núcleo y sin comprobación que las implemente:
- explotación;
- denegación de servicio;
- ataques a credenciales;
- exfiltración;
- persistencia;
- propagación;
- acciones destructivas;
- ataques a terceros.

El registro rechaza cualquier comprobación cuyo identificador corresponda a una de ellas.

## 6. Aislamiento (Cyber Sandbox)

| Nivel | Qué es | Estado |
|---|---|---|
| `trusted_readonly` | Comandos de lectura en **lista blanca** (hoy solo `netstat -ano`/`-an`), sin shell, con tiempo límite, salida máxima de 5 MB, entorno mínimo y directorio temporal que se elimina al terminar. Todas las comprobaciones actuales usan este nivel | **Implementado** |
| `namespaced` | Sin red, sistema de archivos restringido, límites de CPU y memoria (bubblewrap o espacios de nombres en Linux/WSL2) | **Pendiente:** Bloque 3, E2 |
| `virtual_machine` | VM desechable para el análisis dinámico de malware | **Pendiente:** Fase 5 |

`IsolationProvider.require()` **rechaza** cualquier herramienta que pida un nivel no disponible (`unsupported`, probado). **Nada de alto riesgo se ejecuta en el sistema principal.**

## 7. Inteligencia artificial

- **Hoy:** `RuleBasedAnalyst`. Es **determinista y no es IA**: resume, prioriza (riesgo, severidad), correlaciona IP entre fuentes y recomienda.
- **Fase 7:** un `ModelAnalyst` que use el futuro Model Router implementará el mismo `Protocol CyberAnalyst`.
- **Garantía de diseño:** el analista solo recibe **copias** de los datos y devuelve texto; no tiene acceso al servicio, al ejecutor ni a las autorizaciones. Cualquier acción que proponga pasaría por `AuthorizationService` como actor no confiable y, si es activa, por una confirmación humana.

## 8. Base de conocimientos

- **Tipos:** `cwe`, `owasp`, `attack`, `cve`, `tool`, `defense`, `procedure` y `report`.
- **Semilla:** 54 entradas (10 OWASP Top 10 2021, 18 CWE, 10 técnicas ATT&CK, 9 herramientas, 5 defensas y 2 procedimientos). Todas tienen `source` (nombre + URL) y **`verified: false`**: las redacté sin acceso a las fuentes en línea y hay que contrastarlas. La semilla **no pisa** entradas ya existentes.
- **CVE:** `import_nvd_json()` importa documentos **NVD JSON 2.0** descargados por el usuario (`verified: true`, con la URL de la NVD y las CWE asociadas). **No se incluye ningún CVE inventado.**
- **Actualización:** `upsert()` exige siempre una fuente.

## 9. API

Base: `/api/v1/cyber`. Usa el sobre `{data, meta}` y los errores `{error, meta}` del Bloque 5.

| Método | Ruta | Descripción |
|---|---|---|
| GET | `/status` | Postura (riesgo, hallazgos abiertos por severidad), correlaciones, ejecuciones recientes, autorizaciones activas |
| GET | `/checks` | Comprobaciones implementadas y si están soportadas en este sistema |
| GET | `/tools` | Inventario real de herramientas externas |
| POST | `/authorizations` | Crear una autorización (201; 403 si no es válida; 422 si el formato es incorrecto) |
| GET | `/authorizations`, `/authorizations/{id}` | Listar y consultar (verifica la integridad) |
| POST | `/authorizations/{id}/revoke` | Revocar |
| POST | `/runs` | Ejecutar: **201** ejecutada · **202** pendiente de confirmación · **403** denegada (`details.run_id`) |
| POST | `/confirmations/{id}` | Confirmación humana de una operación activa |
| GET | `/runs`, `/runs/{id}` | Historial de investigaciones, con acciones, inventario, limitaciones y explicación |
| GET | `/findings` | Hallazgos priorizados (`severity`, `status`, `check_id`) |
| PATCH | `/findings/{id}` | Estado: `open`, `accepted`, `fixed`, `false_positive` |
| GET | `/report?run_id=&format=json\|markdown` | Informe técnico |
| GET | `/kb?type=&q=`, `/kb/{type}/{id}` | Base de conocimientos |

**CLI (solo lectura):** `stanley cyber status | checks | tools`.

**Preparado para la interfaz futura:** estado de seguridad, auditorías, vulnerabilidades, nivel de riesgo, actividad, informes, historial y herramientas ya se sirven por esta API. La interfaz gráfica no se ha construido.

## 10. Limitaciones conocidas

- **Confirmación «humana» por API:** hoy la da quien llama a la API local (`127.0.0.1`), identificado por `approved_by`. Solo se bloquean los actores de IA declarados. Ligarla a un usuario autenticado y con segundo factor llegará con la autenticación (bloque del frontend o del acceso remoto).
- Las confirmaciones pendientes viven en memoria: si el backend se reinicia, caducan. Es el fallo seguro.
- `web_headers` resuelve el nombre una vez para registrarlo y `urllib` lo vuelve a resolver al conectar; queda una pequeña ventana TOCTOU ante DNS rebinding. Mitigación: para objetivos propios, usar IP.
- `tcp_ports`: solo `host:` (sin barridos de redes CIDR) y solo TCP connect, sin detección de versiones.
- Los permisos de Windows (ACL), los bloques `Match` e `Include` de sshd y el registro de eventos de Windows no se evalúan todavía.
- La semilla de conocimiento está sin verificar (`verified: false`).
- La IA no está conectada (Fase 7).

## 11. Fases

| Fase | Estado |
|---|---|
| 1. Arquitectura y estructura | **Hecha** |
| 2. Seguridad interna y permisos | **Hecha** |
| 3. Herramientas defensivas | **Hecha:** servicios expuestos, permisos, registros con anomalías y configuración |
| 4. Auditoría web y de redes | **Parcial:** cabeceras HTTP (pasiva) y puertos TCP (activa, confirmada). Pendiente: adaptadores de Nmap, ZAP, Nikto y tshark (requieren instalación + sandbox) |
| 5. Malware en aislamiento | **Pendiente:** requiere el nivel `namespaced`/`virtual_machine`. Solo análisis estático y dinámico en VM; nunca en el sistema principal |
| 6. Informática forense | **Pendiente:** preservación (hash + copia de trabajo + cadena de custodia), metadatos y líneas de tiempo |
| 7. Integración de IA | **Pendiente:** interfaz lista (`CyberAnalyst`); falta el Model Router |
| 8. Integración con CORE | **Parcial:** contrato `CyberModule`, registro en `ModuleRegistry` y API HTTP. CORE no existe todavía |
