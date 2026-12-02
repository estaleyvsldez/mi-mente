# Base de datos — STANLEY IA backend

**Motor actual:** SQLite (archivo local) · **Futuro:** PostgreSQL · **ORM:** SQLAlchemy 2.1 · **Migraciones:** Alembic · **Esquema:** `0003_misiones` (`0001_inicial` + memoria del Bloque 9 + misiones del Bloque 10)

## 1. Ubicación y configuración

| Variable | Por defecto | Notas |
|---|---|---|
| `STANLEY_DATABASE_URL` | `sqlite:///<STANLEY_HOME>/stanley-backend.db` | Ruta absoluta. Con PostgreSQL: `postgresql+psycopg://usuario@host/stanley` (requiere `pip install .[postgres]`) |
| `STANLEY_AUTO_MIGRATE` | `1` | Si es `0`, el backend **no arranca** con migraciones pendientes y pide `stanley backend migrate` |

SQLite se configura en cada conexión con:
- `foreign_keys=ON`: las claves foráneas se respetan;
- `journal_mode=WAL`: lecturas concurrentes y más resistencia a cortes;
- `busy_timeout=5000`: espera ante bloqueos.

> **STANLEY CYBER** guarda sus autorizaciones, ejecuciones, hallazgos y conocimiento en `STANLEY_HOME/cyber/cyber.db` (`DocumentStore` del núcleo), para ser independiente del backend.
>
> **Permisos (desde 0.5.0, POSIX):** `STANLEY_HOME` 0700; `stanley-backend.db`, `stanley.db`, `cyber.db` y la auditoría se crean con 0600.

> **Sobre el núcleo:** `~/.stanley/stanley.db` (el `DocumentStore` del Bloque 3, con las instantáneas de herramientas) es **otra base de datos** que gestiona el núcleo. Se mantienen separadas por ahora para no mezclar migraciones. Con PostgreSQL convivirán en la misma base de datos (ver la sección 8).

## 2. Tablas (32 + `alembic_version` + índice `memory_fts`)

```mermaid
erDiagram
  users ||--o| user_profiles : "1:1 (CASCADE)"
  users ||--o{ projects : "owner (SET NULL)"
  projects ||--o{ tasks : "RESTRICT"
  projects ||--o{ execution_runs : "RESTRICT"
  tasks ||--o{ execution_runs : "RESTRICT"
  execution_runs ||--o{ run_results : "CASCADE"
  projects ||--o{ memories : "SET NULL"
  memories ||--o{ memory_links : "CASCADE (origen y destino)"
  projects ||--o| dev_projects : "CASCADE"
  dev_projects ||--o{ dev_tasks : "CASCADE"
  dev_projects ||--o{ dev_runs : "CASCADE"
  dev_projects ||--o{ dev_issues : "CASCADE"
  dev_runs ||--o{ dev_issues : "SET NULL"
```

| Tabla | Contenido | Clave | Restricciones e índices |
|---|---|---|---|
| `system_settings` | Configuración del sistema (clave → valor JSON) | `key` | — |
| `users` | Usuarios | `id` (UUID) | `username` único, `email` único, `role` ∈ {owner, member, viewer} (CHECK) |
| `user_profiles` | Perfil 1:1 (idioma, zona horaria, preferencias JSON) | `user_id` → `users.id` | FK con `ON DELETE CASCADE` |
| `projects` | Proyectos | `id` (UUID) | `slug` único; `status` ∈ {active, paused, archived} (CHECK); `owner_id` → `users` (`SET NULL`); índices `owner_id` y `(status, deleted_at)` |
| `tasks` | Tareas de un proyecto | `id` (UUID) | `project_id` → `projects` (`RESTRICT`); `priority BETWEEN 1 AND 5` (CHECK); `status` (CHECK); índice `(project_id, status)` |
| `execution_runs` | Historial de ejecuciones | `id` (UUID) | FK a `projects` y `tasks` (`RESTRICT`); `status` (CHECK); `finished_at >= started_at` (CHECK); índices `status`, `task_id` y `(project_id, created_at)` |
| `run_results` | Resultados de cada ejecución | `id` (UUID) | `run_id` → `execution_runs` (`CASCADE`); `outcome` (CHECK); índice `run_id` |
| `activity_log` | Registro de actividad (solo añadir) | `id` (autoincremental) | Índices `ts` y `(entity_type, entity_id)` |
| `model_configs` | Configuración de modelos de IA (sin claves) | `id` (UUID) | `name` único |
| `system_events` | Información operativa: arranques, paradas, errores | `id` (autoincremental) | Índices `ts` y `kind` |
| `memories` (Bloque 9) | Recuerdos de STANLEY MEMORY: ámbito, subcategoría, contenido, hash, importancia, confianza, estado, sensible/no fiable, origen, vectores | `id` (UUID) | `scope` y `status` (CHECK); `importance BETWEEN 1 AND 5`, `confidence` 0–1 (CHECK); `project_id` → `projects` (`SET NULL`); índices `content_hash`, `project_id`, `(scope, status)`, `(scope, subject_key)` |
| `memory_links` (Bloque 9) | Relaciones entre recuerdos (related, updates, contradicts, same_project) | `id` (autoincremental) | FK a `memories` (`CASCADE`); único `(source_id, target_id, relation)` |
| `memory_history` (Bloque 9) | Historial de cambios de cada recuerdo | `id` (autoincremental) | Sin FK (sobrevive al borrado, sin contenido); índices `memory_id` y `ts` |
| `agents` (Bloque 10) | Agentes: identidad, especialidad, instrucciones, modelo, herramientas, límites, estado, contadores | `id` (texto) | — |
| `missions` (Bloque 10) | Misiones: objetivo, resultado esperado, estado, prioridad, complejidad, riesgos, recursos, límites, entradas, resultado, tokens, modelos, tiempos | `id` (UUID) | `priority BETWEEN 1 AND 5`; `project_id` → `projects` (`SET NULL`); índices `status`, `(status, created_at)` |
| `mission_tasks` (Bloque 10) | Tareas: objetivo, agente, acción, parámetros, criterios, estado, nivel, intentos, resultado, revisión, error, tokens, modelo | `id` (UUID) | `mission_id` → `missions` (`CASCADE`); único `(mission_id, key)`; `level BETWEEN 1 AND 3` |
| `mission_task_deps` (Bloque 10) | Dependencias entre tareas | `(task_id, depends_on_id)` | FK a `mission_tasks` (`CASCADE`) |
| `mission_assignments` (Bloque 10) | Qué agente recibió cada tarea y por qué | `id` | FK `CASCADE` |
| `mission_runs` (Bloque 10) | Cada intento: estado, tiempos, modelo, tokens, error | `id` | FK `CASCADE` |
| `mission_events` (Bloque 10) | Historial de la misión | `id` | FK `CASCADE` |
| `mission_approvals` (Bloque 10) | Autorizaciones de nivel 2/3: explicación, estado, caducidad, quién decidió, uso único | `id` (UUID) | FK `CASCADE` |
| `computer_tasks` (Bloque 11) | Tareas del ordenador: objetivo, pasos (JSON), herramientas, permisos, estado, resultado, errores, límite | `id` (UUID) | — |
| `computer_actions` (Bloque 11) | Registro de actividad: solicitado, ejecutado, herramienta, nivel, resultado, error, duración, amenazas | `id` | FK `CASCADE` |
| `computer_approvals` (Bloque 11) | Autorizaciones de nivel 2/3, ligadas a los parámetros, un solo uso, caducidad | `id` (UUID) | FK `CASCADE` |
| `computer_processes` (Bloque 11) | Procesos gestionados: orden, PID, puerto, estado, registro | `id` (UUID) | FK `SET NULL` |
| `auth_sessions` (Bloque 12) | Sesiones: **solo el SHA-256 del token**, caducidad, última actividad, revocación | `id` (UUID) | FK a `users` (`CASCADE`) |
| `user_permissions` (Bloque 12) | Nivel concedido a un usuario en un módulo | `id` | `(user_id, module)` único |
| `security_events` (Bloque 12) | Auditoría de seguridad sin secretos | `id` | — |
| `dev_projects` (Bloque 13) | Proyecto de STANLEY DEV: idea, tipo, origen (generado o importado), ruta, etapa, estado, motivo del bloqueo, etapas hechas, especificación, arquitectura, preguntas y respuestas, notas, **huellas de los archivos generados**, informe y dueño | `id` (UUID) | `project_id` → `projects` (`CASCADE`, único): la memoria del proyecto usa ese enlace; índice `status` |
| `dev_tasks` (Bloque 13) | Plan: clave jerárquica, nivel, título, etapa, estado, dependencias, pruebas, entregables, resultado, error e intentos | `id` | FK `CASCADE`; único `(dev_project_id, key)` |
| `dev_runs` (Bloque 13) | Ejecuciones (pruebas, depuración, revisión, verificación) con resumen, detalle, commit y quién | `id` | FK `CASCADE`; índices `dev_project_id`, `ts` |
| `dev_issues` (Bloque 13) | Errores: prueba, categoría, excepción, archivo, línea, causa raíz, estado, corrección y commit | `id` | FK `CASCADE`; `run_id` → `dev_runs` (`SET NULL`) |
| `quant_instruments` (Bloque 14) | Instrumentos: símbolo, tick, valor del punto, divisa, zona | `id` | `symbol` único |
| `quant_datasets` (Bloque 14) | Conjunto de datos con **procedencia**: tipo, temporalidad, fuente, origen, archivo, SHA-256, zona de la fuente, frescura (`historical`/`delayed`), sintético, periodo, filas, informe de calidad y quién lo importó | `id` (UUID) | FK a `quant_instruments` |
| `quant_bars` / `quant_ticks` (Bloque 14) | Barras OHLCV (con volumen comprador/vendedor si lo hay) y ticks (precio, tamaño, bid, ask, lado) en UTC | `id` | FK `CASCADE`; índice `(dataset_id, ts)` |
| `quant_option_quotes` (Bloque 14) | Cotizaciones de opciones: vencimiento, strike, tipo, bid/ask, volumen, OI, IV de la fuente, subyacente | `id` | FK `CASCADE` |
| `quant_macro_events` (Bloque 14) | Calendario importado: código, fecha UTC, real, previsto, anterior, **fuente obligatoria** | `id` | — |
| `quant_strategies` (Bloque 14) | Especificación validada y su huella SHA-256 | `id` (UUID) | — |
| `quant_runs` (Bloque 14) | Backtests, walk-forward y estudios **reproducibles**: especificación, conjuntos con SHA-256, versión del código, resultado, avisos, sintético | `id` (UUID) | FK `SET NULL` a la estrategia |
| `quant_journal_entries` (Bloque 14) | Diario de trading: operación, riesgo, resultado, contexto, emociones, errores y capturas | `id` (UUID) | índice `(owner, ts)` |
| `quant_alert_rules` / `quant_alerts` (Bloque 14) | Reglas y alertas con condición, evidencia, instante del dato, entregas por canal y leída | `id` | FK `CASCADE`; sin duplicar `(regla, dato)` |
| `quant_risk_limits` (Bloque 14) | Límites de riesgo por usuario | `owner` | — |
| `quant_orders` / `quant_positions` (Bloque 14) | Órdenes **simuladas** con su control de riesgo, ejecución y nota; posiciones netas con P&L realizado | `id` | — |
| `media_projects` / `media_campaigns` (Bloque 15) | Proyecto multimedia (objetivos, audiencias, categorías, plataformas, frecuencia, idioma, glosario, marca, proyecto de memoria) y campañas | `id` (UUID) | `slug` único; FK `CASCADE` |
| `media_contents` / `media_content_events` (Bloque 15) | Piezas con título, descripción, plataforma, formato, estado, fecha prevista, objetivo, resultados y origen (pieza madre); historial de estados | `id` | FK `CASCADE`; índices `status`, `scheduled_at` |
| `media_assets` / `media_asset_links` (Bloque 15) | Recursos: tipo, ruta relativa, SHA-256, MIME, metadatos de ffprobe, **origen** (upload/derived/local_tts/provider), operación, padre, versión, licencia, titular, atribución, consentimiento, etiquetas; relación con piezas | `id` | `parent_id` → `media_assets` (`SET NULL`); borrado lógico |
| `media_sources` / `media_claims` (Bloque 15) | Fuentes de investigación y afirmaciones con tipo (hecho, opinión o hipótesis), fuente y verificación | `id` | FK `CASCADE` / `SET NULL` |
| `media_scripts` / `media_timelines` / `media_subtitles` (Bloque 15) | Guiones, líneas de tiempo y pistas de subtítulos **versionados** (JSON), con su origen | `id` | FK `CASCADE` |
| `media_brands` (Bloque 15) | Identidad de marca: logotipo, paleta, tipografías, estilo, voz, referencias y plantillas | `id` | — |
| `media_posts` (Bloque 15) | Paquetes de publicación: texto, hashtags, archivos, comprobaciones, estado y respuesta real de la API o URL manual | `id` | FK `CASCADE` |
| `media_metrics` / `media_ledger` (Bloque 15) | Métricas importadas (con archivo y SHA-256 de origen) e ingresos y gastos por divisa | `id` | único `(proyecto, plataforma, id externo, fecha)` |
| `media_jobs` (Bloque 15) | Trabajos de ffmpeg: operación, parámetros, entradas, comando, tarea del COMPUTER ENGINE, estado, error y duración | `id` | FK `CASCADE` |
| `memory_fts` (Bloque 9, solo SQLite) | Índice FTS5 de palabras clave (`unicode61`, sin diacríticos) | `memory_id` | Lo mantiene el servicio en la misma transacción |

Decisiones de diseño:
- **UUID como texto de 36 caracteres:** portable a PostgreSQL; las URL no revelan cuántos registros hay.
- **Fechas en UTC con zona:** tipo `UTCDateTime`, porque SQLite no guarda zonas; se normaliza al escribir y al leer.
- **Enums como texto + CHECK:** portables; la base de datos rechaza valores inválidos aunque se salte la API.
- **Convención de nombres** de restricciones (`pk_`, `fk_`, `uq_`, `ck_`, `ix_`): migraciones deterministas.
- **`users` (Bloque 12):** `password_hash` (scrypt; nunca la contraseña), `is_service`, `failed_logins`, `locked_until`, `last_login_at`, `password_changed_at` (migración `0005_seguridad`).
- **STANLEY QUANT (Bloque 14)** guarda sus 14 tablas aquí (migración aditiva `0007_quant`).
- **STANLEY MEDIA (Bloque 15)** guarda sus 16 tablas aquí (migración aditiva `0008_media`). Los archivos multimedia no van en la base de datos: viven en `workspace/media/<proyecto>/` y la tabla guarda su ruta relativa y su SHA-256. En total, 62 tablas del backend más el índice FTS.
- **STANLEY DEV (Bloque 13)** guarda sus tablas aquí (migración aditiva `0006_desarrollo`). Las bases de datos de las **aplicaciones generadas** son otras: cada una tiene la suya dentro de su proyecto, con sus propias migraciones.
- **La memoria (Bloque 9) usa esta misma base de datos** (migración `0002_memoria`): no hay bases paralelas. Su configuración está en `system_settings` (clave `memory`). Ver [docs/memory/MEMORY_ARCHITECTURE.md](docs/memory/MEMORY_ARCHITECTURE.md).

## 3. Operaciones de persistencia

| Operación | Cómo |
|---|---|
| Crear tablas | Migraciones Alembic `0001_inicial`, `0002_memoria` y `0003_misiones` (automática al arrancar o con `stanley backend migrate`) |
| Leer / escribir / actualizar | Servicios → repositorios (expresiones de SQLAlchemy con parámetros enlazados; **sin SQL concatenado**) |
| **Borrado controlado** | **Lógico** (`deleted_at`) en usuarios, proyectos y tareas: deja de verse pero se conserva. Proyecto con tareas abiertas → 409 salvo `cascade`. Historial de ejecuciones: **sin borrado**. Configuración y configuración de modelos: borrado físico |
| Transacciones | Una por petición. Se confirma **antes** de responder; cualquier error → `rollback` completo. La entrada de actividad va en la misma transacción |
| Errores de conexión | `OperationalError` → 503 `database_unavailable`; `/health` pasa a `degraded`; el arranque y la parada toleran la caída de la base de datos |
| Integridad | Unicidad, claves foráneas o CHECK violados → 409 `conflict` (sin exponer valores) |

**Por qué el commit no está en una dependencia de FastAPI:** comprobado en FastAPI 0.165, el cierre de una dependencia con `yield` se ejecuta **después** de enviar la respuesta. Un commit fallido devolvería un 200 falso. Por eso cada endpoint usa `with uow.transaction() as session:` y el commit ocurre antes de construir la respuesta.

## 4. Migraciones

```bash
stanley backend migrate                  # hasta la última (head)
stanley backend migrate --revision base  # deshace todo (¡borra las tablas!)
stanley backend status                   # revisión actual frente a head
```

**Crear una migración nueva** (tras cambiar `src/stanley/backend/db/models.py`):

```python
from alembic import command
from stanley.backend.db.migrate import alembic_config

command.revision(
    alembic_config("sqlite:///ruta/temporal.db"),
    message="descripción",
    autogenerate=True,
    rev_id="0002_descripcion",
)
```

Después:
1. **Revisa el archivo generado.** Sustituye los tipos propios por los estándar (por ejemplo, `UTCDateTime` → `sa.DateTime(timezone=True)`).
2. Pruébalo con `test_migrations_up_and_down`.
3. **Nunca edites una migración ya publicada:** se añade otra.

## 5. Copias de seguridad y recuperación

| Situación | Procedimiento |
|---|---|
| Copia de seguridad | **Con el backend detenido**, copia `stanley-backend.db` (y, si existen, `-wal` y `-shm`). En caliente: `sqlite3 stanley-backend.db ".backup copia.db"` o la API `backup()` del módulo `sqlite3` de Python |
| Restaurar | Detén el backend, sustituye el archivo y ejecuta `stanley backend status` |
| Esquema desactualizado | `stanley backend migrate` |
| Archivo corrupto | Restaura la copia. SQLite: `PRAGMA integrity_check;` |

## 6. Pruebas que lo verifican

`tests/backend/test_persistence.py`, `test_server_process.py`, `test_crud.py`, `test_validation_errors.py`, `test_memory_api.py`, `test_missions_api.py`, `tests/memory/` y `tests/missions/`:
- persistencia tras reiniciar (en el mismo proceso **y con el servidor real en procesos separados**);
- *rollback* ante un error a mitad de la transacción;
- claves foráneas y CHECK aplicadas por la base de datos;
- migraciones en ambos sentidos;
- fechas UTC;
- 503 con la base de datos caída;
- borrado controlado.

## 7. Seguridad de los datos

- **Sin secretos en la base de datos:** la validación rechaza claves con nombre de secreto.
- El archivo de la base de datos está en `STANLEY_HOME`, excluido de Git (`*.db` en `.gitignore` y comprobado por `stanley dev verify`).
- Los errores de integridad no devuelven valores; la actividad registra nombres de campos, no valores.

## 8. Paso a PostgreSQL (futuro)

1. Instala PostgreSQL y el driver: `pip install .[postgres]`.
2. Define `STANLEY_DATABASE_URL=postgresql+psycopg://stanley@localhost/stanley`, con la contraseña en `.env` o, mejor, en `~/.pgpass`.
3. Ejecuta `stanley backend migrate`: el mismo esquema, sin cambios de código.
4. Migra los datos de SQLite con un script de exportación e importación, que se hará en el bloque que active PostgreSQL.

**No se ha probado contra un servidor PostgreSQL real** en este bloque: es un pendiente.
