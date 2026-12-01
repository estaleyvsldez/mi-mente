# Bloque 12 — SECURITY ENGINE · Informe final

**Versión:** STANLEY 0.11.0 · **Fecha:** 2026-12-01 · **Entorno de prueba:** contenedor Ubuntu en la nube y CI de GitHub en Ubuntu y Windows. **No probado todavía en el Dell Latitude 5420.**

Detalle técnico: [docs/security/SECURITY_ENGINE.md](../docs/security/SECURITY_ENGINE.md) · Demostración: [DEMOSTRACION-BLOQUE-12.md](DEMOSTRACION-BLOQUE-12.md)

## 1. Componentes implementados

| Componente | Estado |
|---|---|
| Authentication Manager | ✔ scrypt, política de contraseñas, sesiones (hash del token), caducidad absoluta y por inactividad, cierre, cambio de contraseña, bloqueo por intentos, mensajes genéricos, propietario inicial solo local |
| Authorization Manager | ✔ Sesión y nivel en **cada** ruta de la API (backend); identidad derivada de la sesión |
| Permission System | ✔ READ/WRITE/EXECUTE/ADMIN por módulo, roles, concesiones, cuentas de servicio limitadas, mapa de rutas cerrado por defecto y comprobado sobre las 142 operaciones reales |
| Secrets Manager | ✔ Solo `STANLEY_*`/`.env`, inventario sin valores, ocultación en registros, respuestas, errores, auditoría y salida de comandos |
| Input Validator | ✔ Rutas, comandos y paquetes |
| Output Validator | ✔ Respuestas JSON sin secretos; contenido externo marcado como no confiable |
| Threat Detector | ✔ Inyección de instrucciones, SQL, path traversal, comandos, secretos, escalada, dependencias (por reglas) |
| Audit Logger | ✔ `security_events` + auditoría encadenada del núcleo, sin secretos |
| Sandbox Manager | ✔ Límites de recursos, red aislada real (Linux, comprobada), entorno sin secretos, tiempo, cancelación, limpieza. **Sin aislamiento del sistema de archivos; sin red aislada en Windows** |
| Security Monitor | ✔ API y página `/seguridad` |
| Protección de herramientas | ✔ `ToolGuard`: identificar → validar → permisos → riesgo → confirmar → ejecutar → registrar |

## 2. Archivos

**Nuevos:**

- `src/stanley/security/`:
  - `auth.py`, `permissions.py`, `secrets.py`, `validation.py`, `commands.py`, `threats.py`; <!-- pragma: allowlist secret -->
  - `audit.py`, `sandbox.py`, `netns_launch.py`, `guard.py`, `engine.py`, `cli.py`, `actors.py`.
- `src/stanley/kernel/actors.py`
- `src/stanley/backend/migrations/versions/0005_seguridad.py`
- `backend/api/routers/{auth,security}.py`
- `backend/ui/{acceso.html,acceso.js,seguridad.html,seguridad.js,seguridad.css,sesion.js}`
- Pruebas: `tests/security/`, `tests/backend/test_security_engine.py`
- Documentación: `docs/security/SECURITY_ENGINE.md`

**Modificados:**

- `backend/api/middleware.py`: sesión, permisos, Output Validator, 503 si la BD falla.
- `backend/config.py`: política y secretos de la misma fuente.
- `backend/api/deps.py`: `acting()`.
- Routers: `memory`, `missions`, `core`, `cyber` y `model_router` (identidad de la sesión), `memory` (detección de inyección) y `users` (sin auto-bloqueo).
- `backend/db/models.py`: columnas de `users` y 3 tablas.
- `core/tools.py`, `core/engine.py`, `cyber/authorization.py`, `router/costs.py`, `memory/access.py` y `missions/engine.py`: identidad central.
- `cli.py`.
- Páginas `memoria`, `misiones` y `ordenador`: sesión compartida en lugar de «Actuar como».
- Pruebas existentes: inician sesión.

## 3. Protecciones implementadas

- **Nadie accede a los datos sin sesión.** El nivel necesario se comprueba en el backend en cada ruta.
- **Una solicitud de un modelo nunca es una autorización del usuario:**
  - la identidad sale de la sesión;
  - las cabeceras y campos solo pueden declarar un actor no humano;
  - las aprobaciones exigen una persona;
  - las cuentas de IA no pueden ejecutar, aprobar ni administrar.
- **Contraseñas:**
  - solo como hash scrypt;
  - tokens de sesión solo como SHA-256;
  - intentos de contraseña nunca registrados;
  - bloqueo tras intentos fallidos.
- **Secretos ocultos en todas las salidas;** su inventario se muestra sin valores.
- **Datos externos tratados como no confiables:** marcados, auditados y nunca ejecutados.
- **Herramientas del ordenador** protegidas por el recorrido completo y el sandbox.
- **Sin auto-bloqueo:** nadie cambia su propio rol, se desactiva ni se elimina.
- **Recuperación local** con `stanley security`.

## 4. Pruebas de seguridad

| Prueba obligatoria | Dónde | Resultado |
|---|---|---|
| 1 Autenticación correcta | `test_1_correct_authentication` | ✔ |
| 2 Autenticación incorrecta | `test_2_incorrect_authentication_and_lockout` (mensajes iguales, bloqueo, desbloqueo) | ✔ |
| 3 Protección de sesiones | `test_3_*` (sin sesión, falsificada, solo el hash en la BD, cierre, cambio de contraseña, primer arranque) + caducidad en `test_auth.py` | ✔ |
| 4 READ/WRITE/EXECUTE/ADMIN | `test_4_read_write_execute_admin` + mapa de rutas exhaustivo | ✔ |
| 5 Bloqueo de accesos no autorizados | `test_5_*` (403/401 auditados, sin auto-elevación) | ✔ |
| 6 Inyección SQL | `test_6_sql_injection` | ✔ |
| 7 Path traversal | `test_7_*` (5 variantes por API, recursos estáticos) + 11 en `test_foundations.py` | ✔ |
| 8 Validación de comandos | `test_8_command_validation` (7 casos) + 27 en `test_foundations.py` | ✔ |
| 9 Protección de secretos | `test_9_*` (respuesta, auditoría, registros, usuarios, intentos de contraseña) | ✔ |
| 10 Detección de prompt injection | `test_10_prompt_injection_detection` (análisis, memoria marcada, CORE no obedece) | ✔ |
| 11 Registro de auditoría | `test_11_audit_log` (quién, qué, permiso, herramienta, resultado, amenaza; cadena íntegra) | ✔ |
| 12 Aislamiento de operaciones | `test_12_operation_isolation` (sin secretos en el proceso, sin red exterior, límites, limpieza) | ✔ |
| 13 Integración con el COMPUTER ENGINE | `test_13_computer_engine_integration` (cuenta de IA no ejecuta ni aprueba; persona sí) | ✔ |
| 14 Compatibilidad con bloques anteriores | `test_14_*` + suite completa | ✔ |

En total: 115 pruebas en `tests/security/` y 29 en `test_security_engine.py`.

## 5. Resultados

- **Suite completa:** 606 pruebas, 0 fallos, cobertura 91 %. mypy estricto y ruff limpios. Detección de secretos limpia.
- **Demostración real** (servidor y navegador): ver [DEMOSTRACION-BLOQUE-12.md](DEMOSTRACION-BLOQUE-12.md).

**Errores encontrados y corregidos** (todos con prueba):

1. **El bloqueo por intentos nunca se activaba:** el error se lanzaba dentro de la transacción y deshacía el contador.
2. Un usuario sin permiso en `security` no podía cargar **ninguna** página (`/auth/me` mal clasificado).
3. 10 rutas (`/status`, `/version`, `/model-configs`) caían por olvido en «solo ADMIN».
4. Con la base de datos caída, la comprobación de sesión daba 500 en lugar de 503.
5. El Secrets Manager no leía la misma configuración que el backend.
6. La contraseña de una cuenta de servicio se ocultaba en la única respuesta que debía mostrarla.
7. Una raíz igual al área protegida abría toda el área (validador de rutas).

**CI de GitHub Actions** (`stanley-ci`, ejecución 46648590384, commit `5fb80c5`): **7/7 trabajos en verde**.

| Trabajo | Resultado |
|---|---|
| Ubuntu, Python 3.12 y 3.13 | 604 pasadas, 2 omitidas (las pruebas de red aislada se omiten si el ejecutor no permite `unshare`; en local se ejecutan) |
| Windows, Python 3.12 y 3.13 | 599 pasadas, 7 omitidas (las propias de POSIX) |
| Seguridad (pip-audit + detect-secrets) e instalación | En verde |

Antes de este resultado, dos ejecuciones fallaron:

- **daf9b2c:** la prueba del fin de línea de Windows.
- **8575ffc:** una prueba de tiempo del Bloque 10 en un ejecutor de Windows cargado. Las tareas sí iban en paralelo; ahora la prueba mide el solape real.

Ambas se corrigieron (ver CHANGELOG).

## 6. Vulnerabilidades y límites pendientes

1. **Sandbox:** sin aislamiento del sistema de archivos; sin aislamiento de red en Windows; ventana breve antes del Job Object en Windows.
2. **Detección por reglas:** no detecta ataques nuevos o disfrazados. Por eso nunca es la única defensa.
3. **Sin 2FA** ni recuperación por correo (la recuperación es local con la CLI).
4. **Bloqueo por cuenta:** permite bloquear 15 min una cuenta conocida (lo mitiga el límite de peticiones por IP).
5. **Sin cifrado en reposo** de la base de datos y sin TLS propio (fuera de 127.0.0.1 hace falta un proxy HTTPS).
6. **Sin CSP estricta;** el token de sesión está en `sessionStorage` (mitigado con `textContent` y sin dependencias externas).
7. **No probado en el Dell** (solo la CI de Windows).
