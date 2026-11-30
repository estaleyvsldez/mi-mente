# Arquitectura del núcleo (`stanley.kernel`)

**Etapa:** Bloque 3 · E0 · **Estado:** implementado y probado

El núcleo es la base mínima que necesitan las herramientas de desarrollo del Bloque 3. Sigue el diseño del Bloque 1 para que **STANLEY CORE lo reutilice** después en lugar de duplicarlo. No contiene nada específico de ningún lenguaje ni de ningún departamento.

## Componentes

| Módulo | Responsabilidad | Dependencias |
|---|---|---|
| `config.py` | Rutas y opciones (`Settings`) | Biblioteca estándar (`tomllib`) |
| `errors.py` | Jerarquía de errores (`StanleyError` y derivadas) | — |
| `ids.py` | Identificadores con prefijo y hora UTC | — |
| `permissions.py` | Niveles N0–N3 y PROHIBIDO, aprobaciones, interruptor de parada, `PermissionGuard` | `audit` |
| `audit.py` | Registro de solo añadir encadenado con SHA-256 y ocultación de secretos | — |
| `storage.py` | Interfaz `DocumentStore` + implementación `SQLiteStore` | `sqlite3` (biblioteca estándar) |
| `runtime.py` | `Kernel.open()`: abre todo lo anterior con la configuración | todos |

```mermaid
flowchart LR
  CLI[stanley CLI] --> K[Kernel]
  K --> S[Settings]
  K --> G[PermissionGuard]
  G --> P[PermissionPolicy]
  G --> A[AuditLog]
  K --> D[(DocumentStore / SQLite)]
```

## Configuración

| Origen (de mayor a menor prioridad) | Ejemplo |
|---|---|
| Variables de entorno | `STANLEY_HOME`, `STANLEY_LOG_LEVEL` |
| `config.toml` dentro de `STANLEY_HOME` | `[kernel]` → `log_level = "INFO"` |
| Valores por defecto | `~/.stanley` (en Windows: `C:\Users\<usuario>\.stanley`) |

Contenido de `STANLEY_HOME` (datos locales que **nunca** se suben al repositorio):

```
.stanley/
├── audit/audit.jsonl   # auditoría
├── stanley.db          # SQLite
└── workspaces/         # espacios de trabajo (se usarán desde E2)
```

## Permisos

| Nivel | Comportamiento |
|---|---|
| N0 | Automático |
| N1 | Automático (queda auditado si se pasa por `PermissionGuard`) |
| N2 | Requiere aprobación. Admite aprobaciones permanentes revocables, **salvo** si la petición tiene `untrusted_origin=True`: entonces exige una aprobación de un solo uso para ese objetivo exacto |
| N3 | Aprobación de **un solo uso**, **objetivo exacto**, **segundo factor** y **caducidad**. La aprobación se consume al usarla |
| PROHIBIDO | Siempre se deniega; ni siquiera admite aprobaciones |

Reglas transversales:
- Una **acción no registrada se deniega** (denegar por defecto).
- **El nivel de una acción no puede cambiarse** después de registrarla.
- **Interruptor de parada** (`freeze()`): mientras está activo, solo se permiten acciones N0.
- `PermissionGuard.authorize()` registra **cada decisión** en la auditoría; `require()` además lanza `ApprovalRequired` o `PermissionDenied`.

Acciones registradas por defecto (`stanley permissions`): `code.read`, `code.analyze` (N0); `workspace.write`, `code.execute.sandboxed`, `git.commit.local` (N1); `deps.install`, `fs.write.outside_workspace`, `code.execute.unsandboxed` (N2); `git.push`, `github.write` (N3); `fs.delete.bulk`, `system.disable_security` (PROHIBIDO). Las etapas posteriores registrarán las suyas.

**Garantía probada:** `test_exhaustive_truth_table_n3_never_without_valid_approval` recorre las 64 combinaciones de estas seis condiciones:
- existe aprobación;
- mismo objetivo;
- segundo factor;
- caducada;
- origen no confiable;
- interruptor de parada activo.

La prueba comprueba que una acción N3 solo se permite en la única combinación válida.

**Limitación actual:** las aprobaciones viven en memoria. Se perderán al reiniciar, lo cual es seguro: el fallo es denegar. Su persistencia y la interfaz para aprobar llegarán con el backend y el frontend.

## Auditoría

- Formato JSONL: un registro por línea con `seq`, `ts`, `event`, `actor`, `data`, `prev_hash` y `hash`.
- `hash = SHA-256(JSON canónico del registro sin el campo hash)`. Cada registro apunta al anterior; el primero apunta a `000…0`.
- `verify()` detecta contenido modificado, registros borrados, reordenados o insertados, y líneas ilegibles. Indica la línea del fallo (`stanley audit verify`).
- **Ocultación de secretos:** las claves que parecen secretos (`password`, `token`, `api_key`, `authorization`, `cookie`, `private_key`, `credential`, `secret`) se guardan como `***`.
- No existe ninguna operación de modificación ni de borrado (lo comprueba una prueba).

**Límites conocidos:**
1. Quien controle el archivo puede regenerar la cadena entera. La protección fuerte (guardar periódicamente el último hash fuera del equipo) llegará con el backend.
2. Un único proceso escritor: hay bloqueo entre hilos, no entre procesos.

## Almacenamiento

`DocumentStore` es la interfaz estable: `put`, `get`, `find` (filtros de igualdad sobre campos JSON, orden por fecha, límite), `delete` y `close`.

- `SQLiteStore` la implementa con la biblioteca estándar. Usar `":memory:"` en pruebas.
- **Migraciones versionadas** (tabla `schema_version`). Nunca se edita una migración publicada: se añade otra.
- Nombres de colección y de campo validados con expresiones regulares; los valores siempre van como parámetros (sin inyección SQL, también probado).
- Cuando exista el backend, un `PostgresStore` (`jsonb`) implementará la misma interfaz (decisión D3).

## Calidad y CI

- `ruff` (incluye reglas de seguridad `S` y complejidad máxima 10), `ruff format`, `mypy --strict` y `pytest`.
- CI: `.github/workflows/stanley-ci.yml` → Ubuntu y Windows × Python 3.12 y 3.13.
