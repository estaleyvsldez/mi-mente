# API_DOCUMENTATION — Contrato de API (borrador de diseño)

> Borrador. La fuente de verdad será el esquema OpenAPI generado por FastAPI a partir de la Fase 1.

## Implementado en el MVP 2.0, etapas 1 y 2 (`services/api`)
Esquema OpenAPI vivo en `GET /openapi.json` y `/docs` al arrancar la API. Todas las rutas salvo `/health` y `/v1/auth/*` requieren `Authorization: Bearer <access_token>`.

| Método y ruta | Descripción |
|---|---|
| `GET /health` | Comprobación de vida |
| `POST /v1/auth/register` · `login` · `guest` · `refresh` · `upgrade` | Cuenta, invitado y rotación de tokens (reutilizar un refresh revoca su familia) |
| `GET /v1/me` · `DELETE /v1/me` · `POST /v1/me/onboarded` | Perfil, borrado de cuenta y datos, tutorial visto |
| `GET /v1/map` | Distritos, nodos, estado y requisitos de desbloqueo |
| `POST /v1/labs` · `GET /v1/labs/{id}/schema` · `POST /v1/labs/{id}/execute` · `POST /v1/labs/{id}/reset` · `DELETE /v1/labs/{id}` | Laboratorio PostgreSQL propio (máx. 3 abiertos; caduca a los 30 min sin uso) |
| `GET /v1/lessons/{id}` · `POST /v1/lessons/{id}/check` · `POST /v1/lessons/{id}/complete` | Lección y comprobación de cada paso en el servidor |
| `POST /v1/missions/{id}/start` · `POST /v1/missions/attempts/{id}/meeting` · `.../hint` · `.../submit` | Misión: variante, reunión, pistas con coste y entrega corregida con datos ocultos |
| `POST /v1/exams/{id}/start` | Examen: sortea las tareas del intento y abre su laboratorio. 403 `locked` si faltan las lecciones |
| `POST /v1/exams/attempts/{id}/answer` `{task_id, sql}` | Corrige una tarea (resultado o estado) sin pistas: `{task_id, correct, checks}`. 30/min; 409 `time_over` pasado el tiempo + 15 s; 409 `attempt_finished` |
| `POST /v1/exams/attempts/{id}/finish` | Cierra el examen: nota, XP, dominio de las competencias del rango, ascenso y logros |

El contrato de abajo sigue siendo el diseño objetivo de la plataforma completa.

## Convenciones
- Base: `https://api.<dominio>/v1` · JSON · `Authorization: Bearer <access_token>`.
- Mutaciones con `Idempotency-Key: <uuidv7>`.
- Errores RFC 9457 (`application/problem+json`) con `code` estable.
- Paginación por cursor: `?cursor=…&limit=…` → `{ items, next_cursor }`.

## Recursos principales

| Método y ruta | Descripción |
|---|---|
| `POST /auth/apple` · `POST /auth/passkey/*` · `POST /auth/refresh` · `POST /auth/logout` | Autenticación |
| `GET /me` · `PATCH /me` · `DELETE /me` | Perfil y borrado de cuenta |
| `GET /catalog/releases/current` | Versión de contenido vigente y manifiesto |
| `GET /catalog/areas` · `GET /catalog/modules/{code}` · `GET /catalog/competencies/{code}` | Currículo |
| `GET /offline/bundles/{module_code}` | URL firmada del bundle offline |
| `POST /attempts` | Iniciar intento (`exercise_code`, `context`, `mode`) → variante asignada |
| `POST /attempts/{id}/hints` | Solicitar pista de nivel N (registra penalización) |
| `POST /attempts/{id}/submit` | Enviar solución → `grader_result` (síncrono ≤ 10 s o `202` + evento) |
| `GET /mastery` · `GET /mastery/{competency}` | Estado de dominio |
| `GET /reviews/due` | Cola de repaso espaciado |
| `GET /mistakes` | Revisión de errores |
| `POST /assessments/{code}/sessions` · `POST /assessment-sessions/{id}/submit` | Exámenes |
| `GET /progression` · `GET /progression/ranks` | Rango, requisitos pendientes, siguiente acción |
| `GET /missions` · `POST /missions/{scenario}/runs` · `GET /mission-runs/{id}` · `POST /mission-runs/{id}/decisions` · `POST /mission-runs/{id}/complete` | Simulaciones |
| `GET /projects` · `POST /projects/{code}/runs` · `POST /project-runs/{id}/milestones/{m}/submit` | Proyectos |
| `POST /labs/sessions` · `GET /labs/sessions/{id}` · `POST /labs/sessions/{id}/reset` · `POST /labs/sessions/{id}/snapshots` · `DELETE /labs/sessions/{id}` | Ciclo de vida de labs (devuelve `gateway_url` y `lab_token`) |
| `POST /sync/events` | Lote de eventos offline idempotentes |
| `GET /entitlements` · `POST /billing/app-store/notifications` (servidor-a-servidor) | Derechos de suscripción |

## Protocolo del Lab Gateway (WSS)
`wss://lab-gw.<dominio>/v1/sessions/{id}?token=<lab_token>` (token también aceptado en subprotocolo).

| Canal | Mensajes cliente → servidor | Servidor → cliente |
|---|---|---|
| `sql` | `execute {stmt_id, sql, session_slot}` · `cancel {stmt_id}` | `columns`, `rows` (en bloques), `notice`, `error {sqlstate, message, position}`, `complete {rowcount, duration_ms, truncated}` |
| `pty` | `input`, `resize {cols, rows}` | `output` |
| `metrics` | `subscribe {series}` | `points` |
| `logs` | `tail {source}` | `lines` |
| `mission` | — | `npc_message`, `alert`, `objective_update` (solo modo práctica), `budget_update` |

`session_slot` permite varias sesiones de BD simultáneas en labs de concurrencia.
