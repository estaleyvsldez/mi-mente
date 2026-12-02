# Documentación de la API — STANLEY IA backend

**Versión de la API:** `v1` · **Paquete:** 0.12.0 · **Base:** `http://127.0.0.1:8765/api/v1`

La documentación interactiva se genera sola desde el código:
- **Swagger UI:** `http://127.0.0.1:8765/api/docs`
- **Esquema OpenAPI:** `http://127.0.0.1:8765/api/openapi.json`

Este documento resume las convenciones. La tabla de endpoints se generó a partir de ese esquema OpenAPI.

## 1. Iniciar, detener y comprobar

```bash
stanley backend serve                 # http://127.0.0.1:8765 (Ctrl+C para detener)
stanley backend serve --port 9000     # otro puerto
stanley backend migrate               # aplica migraciones (también se hace al arrancar)
stanley backend status                # esquema y filas por tabla (con el servidor parado o en marcha)
curl http://127.0.0.1:8765/api/v1/health
```

Ctrl+C hace una **parada ordenada**: registra el evento `shutdown` en la base de datos y cierra las conexiones.

## 2. Convenciones

### Versionado
- Todas las rutas van bajo `/api/v1`. `GET /api` lista las versiones disponibles.
- Un cambio incompatible creará `/api/v2` sin romper `v1`.

### Respuestas correctas

```json
{
  "data": { "...": "..." },
  "meta": { "request_id": "8653aade…", "api_version": "v1", "total": 12, "limit": 50, "offset": 0 }
}
```

`total`, `limit` y `offset` solo tienen valor en los listados.

### Errores (siempre la misma forma)

```json
{
  "error": { "code": "not_found", "message": "Proyecto no encontrado", "details": { "id": "…" } },
  "meta": { "request_id": "266deb86…", "api_version": "v1" }
}
```

| HTTP | `code` | Cuándo |
|---|---|---|
| 401 | `unauthorized` | Token ausente o inválido (solo si hay `STANLEY_API_TOKEN`) |
| 404 | `not_found` | Recurso o ruta inexistente (los registros borrados también devuelven 404) |
| 405 | `method_not_allowed` | Método no admitido en esa ruta |
| 409 | `conflict` | Duplicado, borrado con dependencias, transición de estado no permitida, proyecto archivado |
| 411 | `length_required` | Cuerpo sin `Content-Length` (*chunked*) |
| 413 | `payload_too_large` | Cuerpo mayor que `STANLEY_MAX_BODY_BYTES` (1 MB por defecto) |
| 422 | `validation_error` | Datos inválidos; `details.errors` = `[{loc, msg, type}]`, **sin repetir el valor enviado** |
| 429 | `rate_limited` | Más de `STANLEY_RATE_LIMIT_PER_MINUTE` peticiones por minuto; incluye la cabecera `Retry-After` |
| 500 | `internal_error` | Error inesperado: mensaje genérico, sin trazas. El detalle queda en el registro del servidor con el `request_id` |
| 503 | `database_unavailable` | La base de datos no responde |

### Cabeceras
- **`X-Request-ID`:** si envías uno válido (`[A-Za-z0-9-]{1,64}`) se respeta; si no, se genera. Aparece en la respuesta, en `meta.request_id`, en el registro del servidor y en `activity_log`.
- **Seguridad**, en todas las respuestas: `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer` y `Cache-Control: no-store`.
- **Paginación:** `?limit=` (1–200, 50 por defecto) y `?offset=` (0 o más).

### Autenticación
- **Desde el Bloque 12, toda ruta de `/api` exige una sesión**: `POST /api/v1/auth/login` → cabecera `X-Stanley-Session: <token>`. Públicas: `/api`, `/api/v1/health`, `/api/v1/auth/{status,login,bootstrap}` y la documentación. Además, cada ruta exige un nivel (READ/WRITE/EXECUTE/ADMIN) en su módulo: 401 sin sesión, 403 sin nivel. Ver [docs/security/SECURITY_ENGINE.md](docs/security/SECURITY_ENGINE.md).
- La API solo escucha en `127.0.0.1` por defecto.
- Si defines `STANLEY_API_TOKEN` (mínimo 24 caracteres, en `.env`), todas las rutas salvo `/api` y `/api/v1/health` exigen `Authorization: Bearer <token>`. Cada fallo queda en la auditoría del núcleo, sin el token.
- **Escuchar en otra interfaz** (por ejemplo, `0.0.0.0`) **sin token está prohibido**: el backend no arranca.

### CORS
Desactivado por defecto. `STANLEY_CORS_ORIGINS=http://localhost:5173` habilita orígenes concretos. `*` está prohibido.

### Datos que la API NO acepta ni expone
- **No acepta:** claves con nombre de secreto (`api_key`, `token`, `password`, `secret`, `authorization`, `credential`, `private_key`), a cualquier profundidad, en configuración, parámetros, preferencias o resultados. Devuelve 422: los secretos van en `.env`.
- **No expone:** la ruta de la base de datos, `STANLEY_HOME`, el token ni trazas internas. `GET /status` solo muestra la configuración pública: motor de base de datos, si se exige token, límite de peticiones y orígenes CORS.

## 3. Endpoints (39)

| Método | Ruta | Grupo | Parámetros de consulta | Cuerpo |
|---|---|---|---|---|
| `GET` | `/api` | sistema | | |
| `GET` | `/api/v1/health` | sistema | | |
| `GET` | `/api/v1/version` | sistema | | |
| `GET` | `/api/v1/status` | sistema | | |
| `GET` | `/api/v1/modules` | sistema | | |
| `GET` | `/api/v1/activity` | sistema | entity_type, entity_id, limit, offset | |
| `GET` | `/api/v1/system/events` | sistema | kind, limit, offset | |
| `POST` | `/api/v1/users` | usuarios | | sí |
| `GET` | `/api/v1/users` | usuarios | limit, offset | |
| `GET` | `/api/v1/users/{user_id}` | usuarios | | |
| `PATCH` | `/api/v1/users/{user_id}` | usuarios | | sí |
| `DELETE` | `/api/v1/users/{user_id}` | usuarios | | |
| `GET` | `/api/v1/users/{user_id}/profile` | usuarios | | |
| `PUT` | `/api/v1/users/{user_id}/profile` | usuarios | | sí |
| `POST` | `/api/v1/projects` | proyectos y tareas | | sí |
| `GET` | `/api/v1/projects` | proyectos y tareas | status, limit, offset | |
| `GET` | `/api/v1/projects/{project_id}` | proyectos y tareas | | |
| `PATCH` | `/api/v1/projects/{project_id}` | proyectos y tareas | | sí |
| `DELETE` | `/api/v1/projects/{project_id}` | proyectos y tareas | cascade | |
| `POST` | `/api/v1/projects/{project_id}/tasks` | proyectos y tareas | | sí |
| `GET` | `/api/v1/projects/{project_id}/tasks` | proyectos y tareas | status, limit, offset | |
| `GET` | `/api/v1/tasks/{task_id}` | proyectos y tareas | | |
| `PATCH` | `/api/v1/tasks/{task_id}` | proyectos y tareas | | sí |
| `DELETE` | `/api/v1/tasks/{task_id}` | proyectos y tareas | | |
| `POST` | `/api/v1/runs` | ejecuciones | | sí |
| `GET` | `/api/v1/runs` | ejecuciones | project_id, task_id, status, limit, offset | |
| `GET` | `/api/v1/runs/{run_id}` | ejecuciones | | |
| `PATCH` | `/api/v1/runs/{run_id}` | ejecuciones | | sí |
| `POST` | `/api/v1/runs/{run_id}/results` | ejecuciones | | sí |
| `GET` | `/api/v1/runs/{run_id}/results` | ejecuciones | limit, offset | |
| `GET` | `/api/v1/settings` | configuración | limit, offset | |
| `GET` | `/api/v1/settings/{key}` | configuración | | |
| `PUT` | `/api/v1/settings/{key}` | configuración | | sí |
| `DELETE` | `/api/v1/settings/{key}` | configuración | | |
| `POST` | `/api/v1/model-configs` | configuración | | sí |
| `GET` | `/api/v1/model-configs` | configuración | limit, offset | |
| `GET` | `/api/v1/model-configs/{config_id}` | configuración | | |
| `PATCH` | `/api/v1/model-configs/{config_id}` | configuración | | sí |
| `DELETE` | `/api/v1/model-configs/{config_id}` | configuración | | |

`POST` devuelve **201**. `PUT /settings/{key}` devuelve **201** si crea y **200** si actualiza. Los `DELETE` devuelven 200 con `{"id": …, "deleted": true, …}`.

## 4. Reglas de negocio

| Recurso | Regla |
|---|---|
| Usuarios | `username` único (`[a-z0-9_.-]{3,50}`), `email` único. `DELETE` = borrado lógico (`deleted_at` + `is_active=false`) |
| Perfiles | Relación 1:1 con el usuario; `timezone` debe existir (IANA); `language` del tipo `es` o `es-ES` |
| Proyectos | `slug` único (`[a-z0-9-]`). `DELETE` se **niega (409)** si hay tareas abiertas, salvo `?cascade=true` (borra también sus tareas). Borrado lógico |
| Tareas | Prioridad 1–5 (validada también por la base de datos). No se crean en proyectos archivados (409). Borrado lógico |
| Ejecuciones | Máquina de estados: `queued → running → succeeded / failed / cancelled` (o `queued → cancelled`). Los estados finales son inmutables (409). `started_at` y `finished_at` se rellenan solos. **No se borran** (historial) |
| Resultados | `outcome`: `pass`, `fail`, `error`, `skip` o `info`. Se borran solo con su ejecución |
| Configuración | Clave `[a-z][a-z0-9_.]{1,99}`; el valor es JSON (máximo 64 KB); sin secretos |
| Configuración de modelos | **Solo configuración**: no conecta ni ejecuta ningún modelo (bloque posterior). `enabled=false` por defecto |
| Actividad | Cada creación, modificación o borrado añade una entrada **en la misma transacción**. Registra nombres de campos, nunca valores |
| Módulos | `GET /modules` informa de los 9 contratos (CORE, Model Router, Memory, Mission Engine, COMPUTER, DEV, QUANT, MEDIA, BRAIN LAB) como **`not_implemented`**: no se simula ninguno |

## 5. Ejemplos

```bash
B=http://127.0.0.1:8765/api/v1
curl -s -X POST $B/projects -H 'Content-Type: application/json' \
     -d '{"slug":"stanley-core","name":"STANLEY CORE"}'
curl -s -X POST $B/projects/<id>/tasks -H 'Content-Type: application/json' \
     -d '{"title":"Diseñar la memoria","priority":1}'
curl -s -X POST $B/runs -H 'Content-Type: application/json' \
     -d '{"kind":"tests","triggered_by":"stanley","task_id":"<task_id>","status":"running"}'
curl -s -X PATCH $B/runs/<run_id> -H 'Content-Type: application/json' \
     -d '{"status":"succeeded","exit_code":0}'
curl -s "$B/activity?entity_type=project&limit=10"
```

En PowerShell, usa `Invoke-RestMethod` (o `curl.exe`, no el alias `curl`):

```powershell
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8765/api/v1/projects `
  -ContentType 'application/json' -Body '{"slug":"demo","name":"Demo"}'
```

## 6. Contratos para los módulos futuros

Están en `src/stanley/contracts/__init__.py`, versión **0.1**. Son `Protocol` de Python, independientes de FastAPI:

| Módulo | Contrato | Métodos |
|---|---|---|
| core | `CoreAssistant` | `handle_message(conversation_id, text) -> AssistantReply` (**`available`**: `stanley.core.CoreEngine`) |
| model_router | `ModelRouter` | `complete(CompletionRequest) -> CompletionResult`, `available_models()` (**`available`**: `stanley.router.ModelRouter`, Bloque 8) |
| memory | `MemorySystem` (+ `MissionMemory`, aditivo) | `remember(MemoryItem) -> id`, `recall(query, limit)`, `forget(id)` (lanza `MemoryPermissionError`: solo una persona elimina, por la API) (**`available`**: `stanley.memory.MemoryEngine`, Bloque 9) |
| mission_engine | `MissionEngine` | `submit(MissionSpec) -> id`, `status(id)`, `cancel(id)` (**`available`**: `stanley.missions.MissionEngine`, Bloque 10) |
| computer | `ComputerAgent` | `execute(ComputerAction) -> ActionResult` |
| dev | `DevService` (+ `DevProjects`, aditivo) | `analyze(path) -> Report`, `run_tests(path) -> Report`; `request_project(idea, actor) -> Report` — **implementado** (Bloque 13) |
| quant | `QuantService` (+ `QuantLab`, aditivo) | `backtest(strategy, parameters) -> Report`; `lab_summary(question) -> Report` — **implementado** (Bloque 14) |
| media | `MediaService` (+ `MediaStudio`, aditivo) | `research(topic) -> Report`; `studio_summary(request) -> Report` — **implementado** (Bloque 15) |
| brain_lab | `BrainLabService` | `evaluate(model_name, suite) -> Report` |

Cada módulo se conectará con `ModuleRegistry.register(nombre, implementación)`, que **comprueba que cumple el contrato**. Entonces `/modules` lo mostrará como `available`. Los endpoints propios de cada módulo se añadirán en su bloque.

| Módulo | Contrato | Métodos | Estado |
|---|---|---|---|
| cyber | `CyberModule` v0.2 | `checks()`, `run_check(check_id, target, authorization_id, *, actor, params, confirmation_id)`, `report(run_id)` + (v0.2, aditivo, para CORE) `status()`, `find_authorization(target, operation)`, `confirm(confirmation_id, approved_by)`, `kb_search(query)` | **`available`**: implementado por `stanley.cyber.CyberService` |

## 7. STANLEY CYBER (`/api/v1/cyber`)

16 endpoints adicionales: estado, comprobaciones, herramientas, autorizaciones, ejecuciones (201 ejecutada · **202 pendiente de confirmación** · **403 denegada**), confirmaciones, hallazgos, informes JSON/Markdown y base de conocimientos. Referencia completa, flujo de autorización y confirmación, y limitaciones: [docs/dev/cyber.md §9](docs/dev/cyber.md).

## 8. STANLEY CORE (`/api/v1/core`)

7 endpoints: enviar instrucciones (201 terminada · **202** pendiente, en curso o esperando aprobación), listar y consultar misiones (plan, decisiones, eventos, evaluación), ejecutar, cancelar, aprobar un paso (**403 si aprueba una IA**) y capacidades reales. Referencia completa: [docs/core/CORE_ENGINE.md](docs/core/CORE_ENGINE.md).

## 9. STANLEY MODEL ROUTER (`/api/v1/router`)

15 endpoints:
- estado, proveedores (sin claves) y Model Registry;
- descubrimiento real de modelos y salud (ambos sin consumir tokens);
- consumo, presupuesto (ampliarlo: **403 si lo pide una IA**) y configuración (`PUT` validado; **rechaza claves**);
- `POST /complete`: 200 completada · 202 necesita aprobación de presupuesto · 413 entrada demasiado grande · 503 sin modelo disponible o todos fallaron.

El contrato `ModelRouter` (`complete`, `available_models`) no cambia y pasa a `available`. Referencia completa: [docs/router/MODEL_ROUTER.md](docs/router/MODEL_ROUTER.md).

## 10. STANLEY MEMORY (`/api/v1/memory`)

15 endpoints:
- crear, listar, ver, corregir, confirmar, resolver contradicciones y eliminar recuerdos (eliminar solo una persona: **403** para `ai`, `core` y agentes);
- historial;
- búsqueda por palabras clave, semántica o híbrida;
- contexto para una misión, ingesta de texto, memoria por proyecto, contradicciones y estadísticas.

El actor se indica con la cabecera `X-Stanley-Actor`. Interfaz web: `GET /memoria`. Referencia: [docs/memory/MEMORY_API.md](docs/memory/MEMORY_API.md).

El Model Router ofrece además vectores (embeddings) para la memoria mediante `ModelRouter.embed` (uso interno, sin endpoint propio).

## 11. MISSION ENGINE (`/api/v1/missions`, `/api/v1/agents`)

16 endpoints:
- crear (planifica e inicia) y ver el plan antes de crear;
- listar, detalle, historial, intentos y resultado final;
- iniciar, pausar, reanudar y cancelar;
- reintentar una tarea;
- monitor;
- autorizaciones pendientes, autorizar y rechazar (**403** si no lo hace una persona; nivel 3 exige `CONFIRMO <acción>`);
- agentes: ver y configurar.

Interfaz web: `GET /misiones`. Referencia: [docs/missions/MISSION_ENGINE.md](docs/missions/MISSION_ENGINE.md).

## 12. COMPUTER ENGINE (`/api/v1/computer`)

18 endpoints: estado y capacidades, catálogo de acciones, tareas (crear, listar, detalle, iniciar, pausar, reanudar, cancelar), autorizaciones (listar, autorizar, rechazar; **403** si no es una persona), historial de actividad, procesos (listar, registro, detener), archivos y comprobación de comandos. Interfaz web: `GET /ordenador`. Referencia: [docs/computer/COMPUTER_ENGINE.md](docs/computer/COMPUTER_ENGINE.md).

## 13. SECURITY ENGINE (`/api/v1/auth`, `/api/v1/security`)

- `auth`: estado, primer propietario (solo local), inicio y cierre de sesión, identidad y cambio de contraseña.
- `security`: monitor, auditoría, sesiones, usuarios y permisos, contraseñas, desbloqueo, cuentas de servicio y análisis de amenazas.

Interfaz web: `GET /acceso` y `GET /seguridad`. Referencia: [docs/security/SECURITY_ENGINE.md](docs/security/SECURITY_ENGINE.md).

## 14. STANLEY DEV (`/api/v1/dev`)

23 endpoints:
- capacidades reales;
- proyectos: crear a partir de una idea, importar, listar y ver el detalle con especificación y arquitectura;
- decisiones: respuestas, aprobar el diseño o la sobrescritura, ejecutar o reanudar el pipeline;
- plan, ejecuciones, errores y memoria;
- archivos: explorar, leer (con `redacted` y `sha256`) y guardar (`base_sha256`, checkpoint Git);
- pruebas, depuración, revisión y renombrado;
- Git: historial, diff y recuperación;
- terminal.

Permisos del módulo `dev`:
- **READ** para consultar;
- **WRITE** para importar, editar y responder;
- **EXECUTE** para crear, aprobar y ejecutar.

Solo una persona dirige un proyecto, y únicamente la dueña lo modifica. Una acción que espera autorización devuelve **409**, y una rechazada por la política, **403**.

Interfaz web: `GET /desarrollo`. CORE: herramienta `dev.request`, del contrato aditivo `DevProjects`. Referencia: [docs/dev-engine/DEV_ENGINE.md](docs/dev-engine/DEV_ENGINE.md).

## 15. STANLEY QUANT (`/api/v1/quant`)

48 endpoints:
- **estado real:** `status` (tiempo real: no; ejecución real: deshabilitada; IA), `providers` e `instruments`;
- **datos:**
  - `POST data/import`: CSV en el cuerpo, con `kind`, `symbol`, `timezone`, `source` y `label` como parámetros;
  - `POST data/import-file`: ruta de una carpeta autorizada por el COMPUTER ENGINE;
  - `POST data/fetch`: descarga **real** por red, validada como un archivo, con `provider` (`yahoo`: barras 1m-1h y 1d, retrasadas; `dukascopy`: ticks FX históricos, ≤ 72 h), `symbol`, `remote_symbol` opcional (p. ej. `EURUSD=X`), `start`, `end` (UTC), `timeframe` y `price_scale` (Dukascopy, fuera de divisas). La misma descarga → **409**; el proveedor no responde tras 3 intentos → **502**; su mensaje de error (símbolo inexistente, rango no válido) → **422**;
  - `POST data/synthetic`: solo pruebas, marcado;
  - `datasets` (listar y borrar), con `bars`, `overview`, `technical`, `sessions` y `orderflow` por conjunto;
- **análisis:** `analysis/mtf`, `analysis/correlations`, `analysis/indicator` (lenguaje seguro), `options/{id}`, `macro` y `macro/reaction`;
- **estrategias y ejecuciones:**
  - `strategies`;
  - `backtests` (con `train_fraction`, entrenamiento/validación);
  - `walkforward`, `research`, `runs`, `runs/{id}` y `runs/compare`;
  - `runs/{id}/interpret` (cifras verificadas);
- **diario:** `journal`, `journal/stats` y `journal/screenshots` (PNG/JPEG en el cuerpo, ≤ 5 MB);
- **alertas:** `alerts`, `alerts/rules`, `alerts/evaluate` y `alerts/read`;
- **riesgo y órdenes:** `risk/limits` (PUT solo ADMIN), `risk/size`, `orders` (**simuladas**; `mode: "live"` → 403) y `positions`;
- **memoria:** `memory` (investigación reproducible).

Permisos del módulo `quant`:
- **READ** para consultar y calcular sin guardar;
- **WRITE** para importar o descargar datos, guardar estrategias, el diario y las reglas;
- **EXECUTE** para backtests, walk-forward, estudios, órdenes simuladas y evaluar alertas;
- **ADMIN** para fijar los límites de riesgo.

Solo una persona importa o descarga datos, o envía órdenes: los actores IA, `core:`, `agent:` y `service:` reciben **403**.

Interfaz web: `GET /quant`. CORE: herramienta `quant.request`, del contrato aditivo `QuantLab`, que responde con el estado real del laboratorio. Referencia: [docs/quant/QUANT_ENGINE.md](docs/quant/QUANT_ENGINE.md).

## 16. STANLEY MEDIA (`/api/v1/media`)

64 endpoints:
- **estado real:** `status` (capacidades de ffmpeg detectadas en este equipo, voces, fuentes, proveedores y modelo de texto);
- **proyectos y planificación:** `projects` (crear, ver con su contexto de memoria, actualizar), `glossary`, `campaigns`, `calendar`, `memory`, `jobs`; piezas (`contents`) y su estado (`contents/{id}/status`; `published` exige evidencia);
- **marca:** `brands` (con contraste WCAG y fuentes instaladas);
- **biblioteca:**
  - alta: `projects/{id}/assets` (cuerpo, con `filename`) o `assets/import-file` (ruta autorizada por el COMPUTER ENGINE);
  - consulta: `assets/{id}`, `file`, `lineage`;
  - cambios: derechos y etiquetas (PUT), `hide` (confirmación «OCULTAR nombre»), `link`;
  - procesado: `process` (12 operaciones) y `silences`;
- **investigación:** `sources`, `claims`, `claims/{id}/verify`, `research`, `audience`;
- **guiones:** `contents/{id}/scripts`, `scripts/{id}` (PUT = versión nueva), `markdown` y `narrate` (voz local flite, solo en inglés);
- **subtítulos:** importar, sincronizar con la narración (`from-narration`), corregir (PUT) y exportar SRT/VTT;
- **edición:** `contents/{id}/timelines`, `timelines/{id}`, `render` (`preview`), `thumbnails`, `repurpose`, `carousel`;
- **SEO e idiomas:** `seo`, `languages`, `translation/check`;
- **redes:** `contents/{id}/posts` (paquete y carpeta exportada), `posts/{id}/publish` (**409**: no hay adaptadores) y `posts/{id}/manual` (URL de una publicación hecha a mano);
- **analítica y monetización:** `metrics` (CSV en el cuerpo), `analytics`, `ledger`, `monetization`.

Permisos del módulo `media`:
- **READ** para consultar y analizar sin guardar;
- **WRITE** para crear y editar;
- **EXECUTE** para procesar con ffmpeg, narrar, renderizar, componer, reutilizar y publicar;
- **ADMIN** para ocultar recursos.

Solo una persona declara derechos, verifica hechos, registra publicaciones o borra ingresos: los actores IA, `core:`, `agent:` y `service:` reciben **403**.

Interfaz web: `GET /media`. CORE: herramienta `media.request`, del contrato aditivo `MediaStudio`, que responde con el estado real del estudio. Referencia: [docs/media/MEDIA_ENGINE.md](docs/media/MEDIA_ENGINE.md).
