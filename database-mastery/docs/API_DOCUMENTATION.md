# API_DOCUMENTATION — Contrato de API (borrador de diseño)

> Borrador. La fuente de verdad será el esquema OpenAPI generado por FastAPI a partir de la Fase 1.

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
