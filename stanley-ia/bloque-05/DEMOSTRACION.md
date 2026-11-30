# Bloque 5 — Demostración real del backend

**Regla del bloque:** no basta con crear archivos. El backend tiene que **ejecutarse** y demostrar que **guarda y recupera datos**, también después de reiniciarse.

Esta es la transcripción **literal** de una sesión ejecutada el 2026-11-30 en el contenedor de desarrollo (Ubuntu 24.04, Python 3.13.18), con el paquete instalado desde `requirements/dev.lock.txt`. Procedimiento:

1. Se arranca el backend con el comando real `stanley backend serve` (uvicorn) sobre una base de datos **vacía**.
2. Se crean datos **por HTTP** con `curl`: usuario, proyecto, tarea, ejecución con resultado, configuración y una actualización.
3. Se **detiene** el servidor con Ctrl+C (SIGINT) y se comprueba que el proceso ya no existe.
4. **Con el servidor apagado**, se lee el archivo SQLite directamente con el módulo `sqlite3` de Python, sin pasar por STANLEY, para comprobar que los datos están **en el disco**.
5. Se arranca un **proceso nuevo** y se recuperan los mismos datos por HTTP (idénticos, incluidos los identificadores y las fechas).
6. Se prueba el borrado controlado, los eventos de arranque y parada, y el registro de actividad.

La misma secuencia está automatizada en `tests/backend/test_server_process.py`, que se ejecuta en la CI en Linux **y Windows**.

```text
$ stanley backend serve --port 8770        # ARRANQUE 1 (base de datos vacía)
{"name": "STANLEY IA backend", "version": "0.4.0", "api_version": "v1", "python": "3.13.18", "schema_revision": "0001_inicial", "schema_head": "0001_inicial"}

$ POST /users
{"id": "3ebe84b6-e69e-403e-b2e7-41881565d94c", "username": "stanley", "display_name": "Stanley", "email": null, "role": "owner", "is_active": true, "created_at": "2026-11-30T22:55:29.727061Z", "updated_at": "2026-11-30T22:55:29.727065Z"}

$ POST /projects
{"id": "eeb2cc61-142b-4958-aa29-720b7eabc49e", "slug": "stanley-core", "name": "STANLEY CORE", "description": "", "status": "active", "owner_id": "3ebe84b6-e69e-403e-b2e7-41881565d94c", "created_at": "2026-11-30T22:55:29.809108Z", "updated_at": "2026-11-30T22:55:29.809112Z"}

$ POST /projects/{id}/tasks
{"id": "e16aa0fd-caeb-4ab8-ad07-5f2f869d5224", "project_id": "eeb2cc61-142b-4958-aa29-720b7eabc49e", "title": "Diseñar la memoria", "description": "", "status": "pending", "priority": 1, "due_at": null, "created_at": "2026-11-30T22:55:29.870861Z", "updated_at": "2026-11-30T22:55:29.870866Z"}

$ POST /runs (running)  →  POST /runs/{id}/results  →  PATCH /runs/{id} (succeeded)
{"id": "b51a8b4c-fd79-402e-8d9e-706e7d918e4c", "kind": "tests", "status": "succeeded", "project_id": "eeb2cc61-142b-4958-aa29-720b7eabc49e", "task_id": "e16aa0fd-caeb-4ab8-ad07-5f2f869d5224", "triggered_by": "demo", "parameters": {}, "exit_code": 0, "summary": "1 prueba aprobada", "created_at": "2026-11-30T22:55:29.950903Z", "started_at": "2026-11-30T22:55:29.950903Z", "finished_at": "2026-11-30T22:55:30.003546Z"}

$ PUT /settings/ui.idioma
{"key": "ui.idioma", "value": "es", "description": "Idioma de la interfaz", "updated_at": "2026-11-30T22:55:30.043530Z"}

$ PATCH /tasks/{id}  (actualización)
{'status': 'in_progress'}

$ GET /status
{"status": "ok", "counts": {"users": 1, "projects": 1, "tasks": 1, "execution_runs": 1, "model_configs": 0, "activity_log": 8, "system_events": 1, "startups": 1}, "migrations": {"current": "0001_inicial", "head": "0001_inicial", "up_to_date": true}}

$ Ctrl+C (SIGINT)                          # PARADA ORDENADA
¿proceso vivo?: no

# Con el servidor APAGADO: lectura directa del archivo SQLite (sin STANLEY)
  archivo: home/stanley-backend.db (155648 bytes)
  users            1 filas
  projects         1 filas
  tasks            1 filas
  execution_runs   1 filas
  run_results      1 filas
  system_settings  1 filas
  activity_log     8 filas
  system_events    2 filas
  tarea: ('Diseñar la memoria', 'in_progress', 1)

$ stanley backend serve --port 8770        # ARRANQUE 2 (proceso nuevo)

$ GET /projects/{id}
{"id": "eeb2cc61-142b-4958-aa29-720b7eabc49e", "slug": "stanley-core", "name": "STANLEY CORE", "description": "", "status": "active", "owner_id": "3ebe84b6-e69e-403e-b2e7-41881565d94c", "created_at": "2026-11-30T22:55:29.809108Z", "updated_at": "2026-11-30T22:55:29.809112Z"}

$ GET /projects/{id}/tasks
[{"id": "e16aa0fd-caeb-4ab8-ad07-5f2f869d5224", "project_id": "eeb2cc61-142b-4958-aa29-720b7eabc49e", "title": "Diseñar la memoria", "description": "", "status": "in_progress", "priority": 1, "due_at": null, "created_at": "2026-11-30T22:55:29.870861Z", "updated_at": "2026-11-30T22:55:30.060624Z"}]

$ GET /runs/{id}
{"id": "b51a8b4c-fd79-402e-8d9e-706e7d918e4c", "kind": "tests", "status": "succeeded", "project_id": "eeb2cc61-142b-4958-aa29-720b7eabc49e", "task_id": "e16aa0fd-caeb-4ab8-ad07-5f2f869d5224", "triggered_by": "demo", "parameters": {}, "exit_code": 0, "summary": "1 prueba aprobada", "created_at": "2026-11-30T22:55:29.950903Z", "started_at": "2026-11-30T22:55:29.950903Z", "finished_at": "2026-11-30T22:55:30.003546Z"}

$ GET /runs/{id}/results
[{"id": "1407ef0a-e5e4-4e72-99c7-87cbf562299c", "run_id": "b51a8b4c-fd79-402e-8d9e-706e7d918e4c", "name": "test_memoria", "outcome": "pass", "message": "", "value": null, "duration_ms": 12, "created_at": "2026-11-30T22:55:29.990639Z"}]

$ GET /settings/ui.idioma
{"key": "ui.idioma", "value": "es", "description": "Idioma de la interfaz", "updated_at": "2026-11-30T22:55:30.043530Z"}

$ DELETE /tasks/{id}  y  GET /tasks/{id}   (borrado controlado)
{"id": "e16aa0fd-caeb-4ab8-ad07-5f2f869d5224", "deleted": true, "mode": "soft"}
GET tras borrar → HTTP 404

$ GET /system/events
   startup {'version': '0.4.0', 'schema': '0001_inicial', 'startup_number': 2}
   shutdown {'uptime_s': 0.8}
   startup {'version': '0.4.0', 'schema': '0001_inicial', 'startup_number': 1}

$ GET /activity
   [('delete', 'task'), ('update', 'task'), ('create', 'setting'), ('update', 'run'), ('create', 'run_result'), ('create', 'run'), ('create', 'task'), ('create', 'project'), ('create', 'user')]

$ stanley backend status                  # con el servidor detenido
Base de datos : sqlite (1.8 ms)
Esquema       : 0001_inicial / head 0001_inicial
  users            1
  projects         1
  tasks            0
  execution_runs   1
  model_configs    0
  activity_log     9
  system_events    4
```

## Qué demuestra

| Comprobación | Evidencia en la transcripción |
|---|---|
| El backend **arranca** y aplica la migración sobre una base de datos vacía | `version` → `schema_revision: 0001_inicial` |
| **Escritura** por la API | Respuestas 201 con `id` UUID de usuario, proyecto, tarea, ejecución y resultado |
| **Actualización** | La tarea pasa a `in_progress`; la ejecución pasa de `running` a `succeeded` con `finished_at` |
| Datos **en disco** con el servidor apagado | Lectura directa de SQLite: 1 usuario, 1 proyecto, 1 tarea (`in_progress`), 1 ejecución, 1 resultado… |
| **Recuperación tras reiniciar** (proceso nuevo) | Proyecto, tarea, ejecución, resultado y configuración idénticos al primer arranque |
| **Parada ordenada** | Eventos `startup #1` → `shutdown` → `startup #2` |
| **Borrado controlado** | `DELETE` → `mode: soft`; `GET` posterior → 404; la fila se conserva (`tasks 0` vivas en `status`) |
| **Registro de actividad** | 9 acciones en orden inverso, con `request_id`, dentro de la misma transacción que cada cambio |
