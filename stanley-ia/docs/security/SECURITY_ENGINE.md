# SECURITY ENGINE (Bloque 12)

**Versión:** STANLEY 0.11.0 · **Paquete:** `stanley.security` · **API:** `/api/v1/auth`, `/api/v1/security` · **Interfaz:** `/acceso`, `/seguridad` · **CLI:** `stanley security`

La protección se aplica **en el backend**, no depende de la interfaz. Cubre:

- CORE, Model Router, Memoria, Mission Engine, Computer Engine y el resto de módulos de la API;
- todas las herramientas de acción.

## 1. Componentes

| Componente | Implementación | Qué hace de verdad |
|---|---|---|
| Authentication Manager | `auth.py` | Contraseñas scrypt (N=2^15, r=8, p=1, sal de 16 bytes), política (≥ 12 caracteres, no comunes), sesiones con token de 256 bits del que **solo se guarda el SHA-256**, caducidad absoluta (12 h) y por inactividad (60 min), cierre de sesión, bloqueo tras 5 fallos durante 15 min, mensajes genéricos |
| Authorization Manager | middleware `session_auth` + `SecurityEngine.permission_check` | Comprueba sesión y nivel en **cada** petición de la API; la identidad sale de la sesión |
| Permission System | `permissions.py` | Niveles READ ⊂ WRITE ⊂ EXECUTE ⊂ ADMIN por módulo; roles y concesiones por usuario; mapa de rutas cerrado por defecto |
| Secrets Manager | `secrets.py` | Secretos solo en variables `STANLEY_*` (o `.env` 0600); inventario sin valores; ocultación en registros (`logging`), respuestas, auditoría, errores y salida de comandos |
| Input Validator | `validation.py` | Rutas (`..`, byte nulo, UNC, dispositivos de Windows, flujos alternativos, enlaces simbólicos, credenciales, datos internos) |
| Command Policy | `commands.py` | Comandos sin shell, lista de programas, niveles 1-3, dependencias sospechosas |
| Output Validator | `validation.py` + middleware | Ninguna respuesta JSON sale con secretos; el contenido externo se marca como no confiable |
| Threat Detector | `threats.py` | Reglas para inyección de instrucciones, SQL, path traversal, comandos maliciosos, fuga de secretos, escalada de privilegios y dependencias maliciosas |
| Audit Logger | `audit.py` | Tabla `security_events` + auditoría encadenada del núcleo; sin secretos |
| Sandbox Manager | `sandbox.py`, `netns_launch.py` | Límites de recursos, red aislada (Linux), entorno sin secretos, tiempo máximo, cancelación, limpieza |
| Security Monitor | `engine.py` (`status`) + `/seguridad` | Sesiones, bloqueos, eventos y amenazas de 24 h, sandbox y secretos configurados |
| Protección de herramientas | `guard.py` (`ToolGuard`) | identificar → validar → permisos → riesgo → confirmar → ejecutar → registrar |

## 2. Autenticación

1. **Primer propietario**, una sola vez y solo desde este equipo:
   - desde la página `/acceso`;
   - o con `stanley security bootstrap <usuario>` (la contraseña se pide con `getpass` o se lee de `--password-env VARIABLE`).
2. **Iniciar sesión:** `POST /api/v1/auth/login` devuelve el token **una vez**.
   - El cliente lo envía en la cabecera `X-Stanley-Session`.
   - No se usan cookies, así que no hay riesgo de CSRF.
   - La interfaz lo guarda en `sessionStorage`, que se borra al cerrar la pestaña.
3. **Recuperar el acceso:**
   - `stanley security set-password <usuario>` cambia la contraseña y cierra sus sesiones;
   - `stanley security unlock <usuario>` desbloquea la cuenta.
4. **Sin sesión no hay datos.** Toda ruta de `/api` exige sesión salvo: `/api`, `/api/v1/health`, `/api/v1/auth/{status,login,bootstrap}` y la documentación.
   - Antes de configurar el propietario, la API responde `401 setup_required`.
5. El token opcional `STANLEY_API_TOKEN` (`Authorization: Bearer`, Bloque 5) sigue funcionando como **capa adicional** para exponer la API fuera de 127.0.0.1.

Variables de configuración:

| Variable | Por defecto |
|---|---|
| `STANLEY_SESSION_HOURS` | 12 |
| `STANLEY_SESSION_IDLE_MINUTES` | 60 |
| `STANLEY_LOGIN_MAX_FAILED` | 5 |
| `STANLEY_LOGIN_LOCKOUT_MINUTES` | 15 |
| `STANLEY_SCRYPT_N` | 32768 (mínimo 16384, potencia de 2) |

## 3. Permisos

| Rol | Por defecto |
|---|---|
| `owner` | ADMIN en todo |
| `member` | EXECUTE en todo salvo `users`, `configuration` y `security` (READ) |
| `viewer` | READ en todo salvo `security` (NONE) |
| cuenta de servicio | WRITE salvo `users`, `configuration` y `security` (NONE). **Nunca** EXECUTE ni ADMIN, aunque se intente conceder |

Desde el Bloque 13 existe el módulo **`dev`** (STANLEY DEV). Sus niveles:
- READ para consultar;
- WRITE para importar proyectos, editar archivos y responder preguntas;
- EXECUTE para crear, aprobar, ejecutar el pipeline, probar, depurar, usar el terminal y recuperar versiones.

Ver [docs/dev-engine/DEV_SECURITY.md](../dev-engine/DEV_SECURITY.md).

Desde el Bloque 14 existe el módulo **`quant`** (STANLEY QUANT). Sus niveles:
- READ para consultar y calcular sin guardar (indicadores, tamaño de posición, comparar, interpretar);
- WRITE para importar datos, guardar estrategias, el diario y las reglas de alerta;
- EXECUTE para backtests, walk-forward, estudios, órdenes **simuladas** y evaluar alertas;
- ADMIN para fijar los límites de riesgo.

Importar y enviar órdenes exige además un actor humano. La ejecución real está deshabilitada (no hay ningún adaptador de broker). Ver [docs/quant/QUANT_ENGINE.md §8](../quant/QUANT_ENGINE.md).

Desde el Bloque 15 existe el módulo **`media`** (STANLEY MEDIA). Sus niveles:
- READ para consultar y analizar sin guardar (SEO, público, comprobar traducciones);
- WRITE para proyectos, piezas, recursos, guiones, subtítulos, marca, métricas e ingresos;
- EXECUTE para procesar con ffmpeg, narrar, renderizar, componer miniaturas, reutilizar y publicar;
- ADMIN para ocultar recursos (además, con confirmación escrita).

Declarar derechos, verificar hechos, registrar publicaciones y borrar ingresos exige un actor humano.

La política de comandos incluye un **validador para `ffmpeg` y `ffprobe`**, que vale también para el terminal. Solo admite rutas relativas sin `..` y rechaza:
- URL y protocolos;
- el demuxer `concat`;
- los filtros que leen archivos o cargan código (`movie`, `sendcmd`, `ladspa`…);
- las opciones que leen o escriben sin control.

Ver [docs/media/MEDIA_ENGINE.md §4](../media/MEDIA_ENGINE.md).

Cómo se aplican:

- `PUT /security/users/{id}/permissions` concede un nivel en un módulo, que sustituye al del rol solo en ese módulo.
- Cada ruta tiene su módulo y nivel (`route_permission`); una ruta desconocida exige ADMIN.
- Nadie puede cambiar su propio rol, desactivarse ni eliminarse (evita quedarse sin acceso).
- **Una solicitud de un modelo nunca es una autorización del usuario.** La cabecera `X-Stanley-Actor` y los campos `actor`/`approved_by` solo pueden *declarar* un actor no humano (`ai`, `agent:…`); nunca suplantar a otra persona. Las aprobaciones exigen una persona con sesión.
- La identidad de los actores tiene **una única definición**: `stanley.kernel.actors`. Sustituye a las cinco listas distintas de «actores IA» que había en CORE, CYBER, Router, Memoria y Mission Engine.

## 4. Amenazas

| Amenaza | Defensa |
|---|---|
| Inyección de instrucciones | El contenido externo (documentos, archivos, páginas, respuestas de modelos) es **dato, nunca orden**: los modelos no invocan herramientas, CORE usa un catálogo cerrado y el Computer Engine planifica por reglas. El detector marca y audita lo sospechoso (memoria: etiqueta `amenaza-inyeccion`; archivos: `threats` en el resultado) |
| Inyección SQL | Todas las consultas con parámetros (SQLAlchemy); el detector la registra |
| Path traversal | `InputValidator.safe_path` en el File Manager, los argumentos de comandos y los recursos de la interfaz (lista cerrada) |
| Comandos maliciosos | `CommandPolicy` sin shell + sandbox |
| Acceso no autorizado y escalada de privilegios | Sesión + nivel por ruta; cuentas de servicio limitadas; sin auto-cambio de rol |
| Fuga de secretos | Secrets Manager + Output Validator + ocultación en registros |
| Manipulación de archivos | Raíces autorizadas, rutas protegidas, archivos críticos de nivel 2, borrados de nivel 2/3 |
| Dependencias maliciosas | Sin índices alternativos ni orígenes no verificados; typosquatting conocido; lista autorizada |
| Abuso de herramientas y acciones destructivas accidentales | Niveles, autorizaciones de un solo uso, límites de tiempo y recursos, cancelación |

## 5. Sandbox: qué aísla y qué no

| Control | Linux | Windows |
|---|---|---|
| Tiempo máximo y cancelación | Sí (mata el grupo de procesos) | Sí (Job Object) |
| Memoria / CPU / tamaño de archivo / descriptores | `RLIMIT_DATA` en Linux (memoria realmente usada; desde 0.12.0, porque con `RLIMIT_AS` Node.js y la JVM no arrancaban al reservar espacio de direcciones), `RLIMIT_AS` en otros POSIX, `RLIMIT_CPU`, `RLIMIT_FSIZE`, `RLIMIT_NOFILE` | Job Object (memoria, CPU, nº de procesos) |
| Red | Espacio de nombres propio con solo 127.0.0.1 (`unshare -rn` + lanzador que enciende `lo`), **si el sistema lo permite**; se comprueba al arrancar y se declara | **No** |
| Sistema de archivos | **No hay aislamiento real** (solo comprobación de rutas y directorio de trabajo) | **No** |
| Variables de entorno | Mínimas, sin `STANLEY_*` | Mínimas, sin `STANLEY_*` |
| Limpieza | Directorio temporal propio eliminado | Igual |

## 6. Auditoría

`security_events` registra:

- quién y qué operación;
- permiso utilizado, herramienta y resultado;
- gravedad, amenaza detectada, cliente e id de petición.

Eventos: `login_ok`, `login_failed`, `account_locked`, `logout`, `access_denied`, `tool_executed`, `tool_denied`, `threat_detected`, `secret_redacted`, `approval`, `permission_change`, `password_set`, `password_change`, `session_revoked`, `service_account`, `bootstrap`.

Además:

- Todo pasa antes por el Secrets Manager.
- Se replica en la auditoría encadenada del núcleo (`stanley audit verify`).
- Los intentos de contraseña **no** se registran.

## 7. API

| Ruta | Permiso |
|---|---|
| `GET /auth/status`, `POST /auth/bootstrap` (solo local), `POST /auth/login` | pública |
| `GET /auth/me`, `POST /auth/logout`, `POST /auth/password` | cualquier sesión |
| `GET /security/status`, `POST /security/scan` | READ en `security` |
| `GET /security/events`, `GET /security/sessions`, `POST /security/sessions/{id}/revoke`, `GET /security/users`, `PUT/DELETE /security/users/{id}/permissions[/{módulo}]`, `POST /security/users/{id}/password`, `POST /security/users/{id}/unlock`, `POST /security/service-accounts` | ADMIN en `security` |

## 8. Pruebas

| Archivo | Pruebas |
|---|---|
| `tests/backend/test_security_engine.py` | Las 14 obligatorias, por la API real |
| `tests/security/test_auth.py` | Hashes, sesiones, caducidad, bloqueo, roles, cuentas de servicio y mapa de rutas |
| `tests/security/test_foundations.py` | Actores, amenazas, rutas, comandos, secretos y sandbox real (red, memoria, tiempo, limpieza) |
| `tests/security/test_guard.py` | Recorrido de protección |
| `tests/security/test_cli.py` | CLI |

## 9. Vulnerabilidades y límites pendientes (dichos claramente)

1. **Sin aislamiento del sistema de archivos** en el sandbox, y **sin aislamiento de red en Windows** (ver la tabla del punto 5).
2. **Detección de amenazas por reglas:**
   - encuentra patrones conocidos, no ataques nuevos ni disfrazados (otros idiomas, codificaciones, sinónimos);
   - por eso nunca es la única defensa.
3. **Sin segundo factor (2FA)** ni recuperación de contraseña por correo; la recuperación es local con la CLI.
4. **Bloqueo por cuenta, no por origen:** un atacante puede bloquear una cuenta conocida con intentos fallidos (denegación de servicio limitada a 15 min). El límite de peticiones por IP mitiga los intentos masivos.
5. **Sin cifrado en reposo:** la base de datos SQLite no se cifra (las contraseñas y tokens sí están protegidos por hash). Sin HTTPS propio: fuera de 127.0.0.1 hace falta un proxy con TLS.
6. **Ventana breve en Windows:** el proceso corre unos instantes antes de asignarse al Job Object.
7. **Sesiones e interfaz:** el token en `sessionStorage` es accesible a JavaScript de la propia página. Se mitiga con `textContent` (sin `innerHTML`), sin dependencias externas y con las cabeceras de seguridad, pero no hay CSP estricta todavía.
8. Sin probar en el Dell Latitude 5420 (Windows): solo la CI de Windows.
