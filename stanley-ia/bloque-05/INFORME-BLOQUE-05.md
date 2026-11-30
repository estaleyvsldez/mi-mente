# STANLEY IA — Bloque 5: backend y sistema de bases de datos

**Informe final** · **Fecha:** 2026-11-30 · **Versión:** 0.4.0
**Commit verificado:** `3b004a6` · **CI:** ejecución `46532113091`, **7/7 en verde** (Linux y Windows)

> **Criterio de finalización: cumplido y demostrado.** El backend **se inicia, responde, se conecta a la base de datos, guarda y recupera**, incluso **después de detenerse y volver a arrancar en un proceso nuevo**. Hay dos evidencias:
> 1. una ejecución manual con el servidor real y `curl`, transcrita literalmente en [`DEMOSTRACION.md`](DEMOSTRACION.md);
> 2. una prueba automática (`tests/backend/test_server_process.py`) que hace lo mismo y pasa en la CI en **Linux y Windows**.
>
> **Límite:** todo se ha ejecutado en el contenedor de desarrollo y en GitHub Actions. **Tu Dell sigue sin conectar**, así que en el equipo físico no se ha probado nada.

## Inspección inicial

| Elemento | Situación | Decisión |
|---|---|---|
| Núcleo (`kernel`): `Settings`, `.env`, `AuditLog`, `PermissionPolicy` | Existían | **Reutilizados:** el backend usa el mismo `STANLEY_HOME`, carga `.env` y registra arranques, paradas, migraciones y fallos de token en la auditoría del núcleo |
| `DocumentStore` (SQLite del núcleo) | Existía | **Conflicto identificado:** dos mecanismos de persistencia. Se mantienen **en archivos separados** para no mezclar migraciones; se unificarán al pasar a PostgreSQL (DATABASE.md §1 y §8) |
| `stanley dev verify` | Existía | **Ampliado** con la comprobación «Backend (migraciones + escritura/lectura)» |
| Dependencias | El paquete no tenía dependencias de ejecución; FastAPI y SQLAlchemy no estaban instalados | Añadidas al lock con hashes; nuevo `runtime.lock.txt` |
| Arquitectura del Bloque 1 | FastAPI + Pydantic + SQLAlchemy + Alembic + SQLite→PostgreSQL | Seguida tal cual |

## 1. Arquitectura implementada

```
stanley/backend/
├── config.py           BackendSettings (sobre kernel.Settings + .env), vista pública sin secretos
├── errors.py           Errores de dominio → HTTP (404, 409, 422, 503)
├── db/                 base.py (UUID, UTCDateTime, enums con CHECK), models.py (10 tablas),
│                       session.py (Database, transacciones, errores de conexión), migrate.py (Alembic)
├── migrations/         env.py + versions/0001_inicial.py
├── repositories/       Repository genérico (sin SQL manual; integridad → 409)
├── schemas/            Pydantic: validación, rechazo de secretos y de campos desconocidos
├── services/           Lógica de negocio: borrado controlado, estados, actividad en la misma transacción
├── api/                app.py (fábrica + arranque y parada), middleware.py, errors.py, deps.py,
│                       responses.py, state.py, routers/ (system, users, projects, runs, configuration)
└── server.py           uvicorn (stanley backend serve)
stanley/contracts/      Protocol de los 9 módulos + ModuleRegistry (todos not_implemented)
```

Flujo de una petición:

```
HTTP → request_id → límite de peticiones → token (si está configurado) → límite de tamaño → router (Pydantic) →
servicio → repositorio → SQLAlchemy → SQLite → commit ANTES de responder → {"data", "meta"}
                                                     └─ error → rollback → {"error", "meta"}
```

**Decisión clave, comprobada experimentalmente:** en FastAPI 0.165 el cierre de una dependencia con `yield` se ejecuta **después** de enviar la respuesta. Lo verifiqué con un caso mínimo: un commit fallido en la dependencia devolvió **200**. Por eso el commit se hace dentro de cada endpoint, antes de responder; así un fallo al guardar nunca produce un falso éxito.

## 2. Tecnologías utilizadas

| Tecnología | Versión bloqueada | Uso |
|---|---|---|
| Python | 3.12 / 3.13 | Lenguaje |
| FastAPI (+ Starlette 1.10) | 0.165.0 | API REST, OpenAPI |
| Pydantic | 2.14.4 | Validación |
| SQLAlchemy | 2.1.9 | ORM y consultas |
| Alembic | 1.20.1 | Migraciones |
| Uvicorn | 0.55.0 | Servidor ASGI |
| SQLite | 3.53 (incluido en Python) | Base de datos de desarrollo |
| tzdata | 2026.6 (**solo Windows**) | Zonas horarias IANA |
| httpx | 0.29.0 (desarrollo) | Cliente de pruebas |
| PostgreSQL | — | Preparado (`[postgres]`, `postgresql+psycopg://`), **sin probar** |

No se añadieron Redis, Docker, ORM adicionales ni frameworks de autenticación. El paquete de ejecución completo son 18 paquetes (`runtime.lock.txt`).

## 3. Archivos creados y modificados

Desde el cierre del Bloque 4 (`bab2c14`): **54 archivos nuevos, 12 modificados**.

**Creados:**
- Backend:
  - `src/stanley/backend/`: `__init__`, `config`, `errors`, `server`;
  - `db/`: `__init__`, `base`, `models`, `session`, `migrate`;
  - `migrations/`: `env.py`, `script.py.mako`, `versions/0001_inicial.py`;
  - `repositories/`: `__init__`, `base`;
  - `schemas/`: `__init__`, `common`, `users`, `projects`, `runs`, `system`;
  - `services/`: `__init__`, `context`, `users`, `projects`, `runs`, `system`;
  - `api/`: `__init__`, `app`, `deps`, `errors`, `middleware`, `responses`, `state`;
  - `api/routers/`: `__init__`, `system`, `users`, `projects`, `runs`, `configuration`.
- Contratos: `src/stanley/contracts/__init__.py`.
- Pruebas (`tests/backend/`): `conftest`, `test_system`, `test_crud`, `test_validation_errors`, `test_security`, `test_persistence`, `test_contracts`, `test_cli_backend`, `test_server_process`.
- Dependencias y documentación: `requirements/runtime.lock.txt`, `API_DOCUMENTATION.md`, `DATABASE.md`, `bloque-05/INFORME-BLOQUE-05.md`, `bloque-05/DEMOSTRACION.md`.

**Modificados:**
- `pyproject.toml` (dependencias, extras, filtros de pytest), `requirements/dev.lock.txt`.
- `src/stanley/__init__.py` (0.4.0), `src/stanley/cli.py` (`backend serve/migrate/status`), `src/stanley/devenv/verify.py` (comprobación del backend).
- `.env.example`, `README.md`, `ARCHITECTURE.md`, `DEVELOPMENT.md`, `INSTALLATION.md`, `CHANGELOG.md`.
- Raíz: `.github/workflows/stanley-ci.yml` (pip-audit también del lock de ejecución) y `.pre-commit-config.yaml` (el formato revisa también Markdown).

**Sin tocar:** `stanley.kernel` (solo se usa), bloques 1–4 y `frente-de-ceniza/`.

## 4. Endpoints disponibles (39)

| Grupo | Endpoints |
|---|---|
| Sistema | `GET /api`, `GET /health`, `GET /version`, `GET /status`, `GET /modules`, `GET /activity`, `GET /system/events` |
| Usuarios | `POST/GET /users`, `GET/PATCH/DELETE /users/{id}`, `GET/PUT /users/{id}/profile` |
| Proyectos | `POST/GET /projects`, `GET/PATCH/DELETE /projects/{id}` (`?cascade=`) |
| Tareas | `POST/GET /projects/{id}/tasks`, `GET/PATCH/DELETE /tasks/{id}` |
| Ejecuciones | `POST/GET /runs`, `GET/PATCH /runs/{id}`, `POST/GET /runs/{id}/results` |
| Configuración | `GET /settings`, `GET/PUT/DELETE /settings/{key}` |
| Configuración de modelos | `POST/GET /model-configs`, `GET/PATCH/DELETE /model-configs/{id}` |

Todos van bajo `/api/v1` (salvo `/api`). Documentación interactiva en `/api/docs`. Detalle completo en [`API_DOCUMENTATION.md`](../API_DOCUMENTATION.md).

## 5. Tablas creadas (10 + `alembic_version`)

`system_settings`, `users`, `user_profiles`, `projects`, `tasks`, `execution_runs`, `run_results`, `activity_log`, `model_configs` y `system_events`.

- Relaciones con `CASCADE`, `RESTRICT` o `SET NULL` según el caso.
- Unicidad: `username`, `email`, `slug`, `name`.
- CHECK: enums, prioridad 1–5, `finished_at ≥ started_at`.
- 13 índices.

Detalle y diagrama en [`DATABASE.md`](../DATABASE.md).

Comprobado **directamente en SQLite**, saltándose la API:
- un rol inválido → `CHECK constraint failed: ck_users_user_role`;
- una tarea sin proyecto → `FOREIGN KEY constraint failed`;
- prioridad 9 → `CHECK constraint failed: ck_tasks_priority_range`.

## 6. Funcionamiento de la persistencia

| Requisito | Implementación | Demostrado por |
|---|---|---|
| Creación de tablas | Alembic `0001_inicial` (automática al arrancar o con `stanley backend migrate`); reversible | `test_migrations_up_and_down`, demostración (base de datos vacía → esquema) |
| Lectura / escritura / actualización | Servicios + repositorios | `test_crud.py` (8 pruebas), demostración |
| Eliminación controlada | Borrado lógico en usuarios, proyectos y tareas; 409 si hay tareas abiertas sin `cascade`; el historial no se borra | `test_controlled_project_deletion`, demostración (`DELETE` → 404 en `GET`, fila conservada) |
| Transacciones | Una por petición, commit antes de responder, *rollback* ante cualquier error; la actividad va en la misma transacción | `test_transaction_rolls_back_on_error`, `test_activity_log_records_every_mutation` |
| Migraciones | Programáticas y deterministas (convención de nombres) | `test_migrations_up_and_down`, `test_startup_fails_if_schema_outdated…` |
| Errores de conexión | → 503 `database_unavailable`; `/health` pasa a `degraded`; arranque y parada tolerantes | `test_database_unavailable_returns_503` |
| **Persistencia tras reiniciar** | Archivo SQLite con WAL | `test_data_survives_restart` (misma base de datos, dos instancias), **`test_server_process.py` (uvicorn real, dos procesos)**, **demostración manual** |

## 7. Pruebas ejecutadas

| Conjunto | Pruebas | Qué cubre |
|---|---|---|
| `test_system.py` | 7 | Arranque, salud, versión, estado, módulos `not_implemented`, OpenAPI, cabeceras, evento de arranque |
| `test_crud.py` | 8 | Usuarios y perfiles, proyectos (paginación, filtros), tareas, ejecuciones y resultados, configuración, configuración de modelos, actividad |
| `test_validation_errors.py` | 13 | Validación sin eco de datos, campos desconocidos, secretos rechazados, 404/405, conflictos, borrado controlado, máquina de estados, 503, 500 sin fugas |
| `test_security.py` | 8 | CORS, `*` prohibido, límite de peticiones, límite de tamaño, token, exposición en red sin token, token nunca expuesto, inyección SQL inerte |
| `test_persistence.py` | 6 | Reinicio, *rollback*, restricciones en la base de datos, migraciones en ambos sentidos, UTC, esquema desactualizado |
| `test_contracts.py` | 2 | Registro vacío; un contrato incumplido se rechaza |
| `test_cli_backend.py` | 1 | `backend migrate` / `status` |
| **`test_server_process.py`** | 1 | **Servidor real: guardar → detener → arrancar → recuperar** |
| **Backend** | **46** | |
| Resto (bloques 3 y 4) | 104 | Sin cambios; siguen pasando |

Además:
- **Demostración manual** con `stanley backend serve` + `curl` ([`DEMOSTRACION.md`](DEMOSTRACION.md)).
- Repetición de la prueba del servidor real **5 veces seguidas** (5/5), para descartar fallos intermitentes.
- `stanley dev verify --full`.
- Hooks de pre-commit.
- pip-audit sobre los dos locks.

## 8. Resultados

| Verificación | Resultado |
|---|---|
| pytest local | **150 aprobadas**, 0 fallidas, 0 advertencias; cobertura **93,6 %** (mínimo 85 %) |
| mypy estricto | Sin errores (73 módulos) |
| ruff lint y formato (incluido Markdown) | Sin errores |
| pip-audit (`dev` y `runtime`) | *No known vulnerabilities found* |
| `stanley dev verify --full` | 15 OK, 2 avisos (no hay VS Code ni hooks instalados en el contenedor), **0 fallos** tras la corrección del punto 9.9 |
| Demostración manual | Datos idénticos tras el reinicio; eventos `startup → shutdown → startup` |
| **CI `46532113091`** | **7/7 success.** Ubuntu 3.12 y 3.13: 150 aprobadas. Windows 3.12 y 3.13: 149 aprobadas + 1 omitida a propósito (permisos POSIX). `setup` en Windows y Linux: success. `security`: success |

## 9. Errores encontrados y corregidos

| # | Error | Cómo se detectó | Corrección |
|---|---|---|---|
| 1 | **Commit después de responder** (falso 200 si falla el guardado) | Experimento previo con FastAPI 0.165 | Commit en el endpoint antes de responder; documentado en `deps.py` y DATABASE.md |
| 2 | Migración autogenerada con un tipo propio sin importar | Revisión manual | `sa.DateTime(timezone=True)` |
| 3 | Métodos `list` que tapaban el tipo `list` | mypy | Renombrados a `page` y `list_page` |
| 4 | Tipado de `Select` incompatible con SQLAlchemy 2.1 | mypy | Anotación corregida; requisito `sqlalchemy>=2.1` |
| 5 | Prueba de 503 mal planteada (no ejercitaba la conversión real) | Fallo de la prueba | Ahora falla la conexión del motor |
| 6 | Conexiones SQLite abiertas si el arranque fallaba; apagado frágil con la base de datos caída | `ResourceWarning` | Arranque y parada tolerantes; `dispose()` siempre |
| 7 | Orden de los listados sin desempate (posible fallo intermitente en Windows) | Revisión | Criterios de desempate deterministas |
| 8 | `started_at` anterior a `created_at` | Lectura de la transcripción de la demostración | Mismo instante para ambos |
| 9 | **Windows rechazaba zonas horarias como `Europe/Madrid`** (afectaba a tu Dell) | **CI de Windows** | Dependencia `tzdata` solo para Windows (PEP 615) |
| 10 | Ejemplo de Python sin formatear en DATABASE.md (ruff 0.17 formatea Markdown) | `stanley dev verify --full` | Formateado; el hook de pre-commit ahora revisa Markdown |

**Bloqueado por el sistema de permisos, y correctamente:** el intento de instalar `httpx2`, que Starlette recomienda en un aviso de obsolescencia. Es un paquete que no he verificado, así que se mantiene `httpx` y el aviso queda filtrado y documentado.

## 10. Problemas pendientes

| Pendiente | Impacto | Propuesta |
|---|---|---|
| **No probado en tu Dell** | Medio | Ejecutar `scripts\setup-dev.ps1` y `stanley backend serve` en el equipo (INSTALLATION.md, «Probar el backend») |
| **PostgreSQL sin probar contra un servidor real** | Bajo por ahora | Probarlo en el bloque que lo active (driver y URL ya preparados) |
| Dos bases de datos (núcleo y backend) | Bajo | Unificar al pasar a PostgreSQL |
| El límite de peticiones vive en memoria (un solo proceso) | Bajo (un solo usuario y un solo proceso) | Pasarlo a la base de datos o a un servicio externo si algún día hay varios procesos |
| Sin autenticación de usuarios (solo token opcional y escucha en `127.0.0.1`) | Medio cuando haya acceso desde el iPhone | Autenticación propiamente dicha en el bloque del frontend o del acceso remoto |
| Aviso de obsolescencia de Starlette (`httpx` → `httpx2` en `TestClient`) | Ninguno funcional | Revisar `httpx2` cuando esté consolidado y verificado |
| Bloque 3, etapas E2–E8 | — | Siguen pendientes de autorización |
| Repositorio público; protección de `main` | — | Decisiones tuyas (Bloque 4) |

*Bloque 5 terminado y verificado. No se ha comenzado el Bloque 6: espero tu autorización.*
