# Registro de cambios

## [0.3.0] — 2026-11-30 · Bloque 4: herramientas de desarrollo e infraestructura

### Añadido
- **Protección de Git:**
  - `.gitignore` en la **raíz** del repositorio: secretos, claves, `.env`, datos locales y diagnósticos en todo el repositorio.
  - `.gitattributes`: CRLF para `.bat`/`.ps1`, LF para `.sh`, binarios.
  - `.editorconfig`.
- **Variables de entorno:**
  - `.env.example`.
  - `stanley.kernel.env`: cargador de `.env` sin dependencias, que nunca sobrescribe el entorno real; la CLI lo carga al arrancar.
- **Dependencias reproducibles:** `requirements/dev.lock.txt` (versiones exactas + hashes SHA-256, multiplataforma, generado con uv).
- **Nuevas dependencias de desarrollo:** pytest-cov, pip-audit, pre-commit y detect-secrets.
- **Hooks de Git** (`.pre-commit-config.yaml`, solo locales):
  - en cada commit: detect-secrets, ruff, ruff format y mypy;
  - en cada push: pytest.
- `.secrets.baseline` (vacío: no hay secretos en el repositorio).
- **`stanley dev verify [--full] [--json] [--report]`:** valida Python, entorno virtual, dependencias, `pip check`, herramientas, archivos obligatorios, integridad de Git, exclusión de secretos, archivos sensibles rastreados, hooks, permisos de `.env` y núcleo; con `--full`, también lint, formato, tipos y pruebas con cobertura.
- `scripts/setup-dev.ps1` (Windows, sin administrador) y `scripts/setup-dev.sh` (Linux/WSL).
- **VS Code:** configuración compartida, extensiones recomendadas y configuraciones de depuración (`.vscode/`).
- **CI:**
  - trabajos `quality` (lock + `pip check` + cobertura + artefactos JUnit, coverage y verify), `security` (pip-audit + detect-secrets) y `setup` (ejecuta los scripts de instalación en Windows y Linux);
  - se dispara también con cambios en los archivos de la raíz.
- **Documentación:** `INSTALLATION.md`, `DEVELOPMENT.md`, `ARCHITECTURE.md`, `bloque-04/INFORME-BLOQUE-04.md`.

### Cambiado
- **ruff:** nuevas reglas `N` (nombres), `PT` (estilo pytest) y `RET` (retornos); `N818` ignorada de forma justificada.
- **pytest:** `--strict-config` y `ResourceWarning` como error.
- **Cobertura:** mínimo del 85 % (`fail_under`).
- `project.license` como expresión SPDX (`LicenseRef-Propietario`); `setuptools>=77`.
- Pruebas reescritas según las reglas `PT018`/`PT011` (sin cambio de comportamiento).

### Corregido
- La fixture `store` de las pruebas de almacenamiento no cerraba la conexión SQLite (`ResourceWarning`).
- Prueba de ocultación de secretos: la clave falsa se marca como permitida para detect-secrets.

## [0.2.0] — 2026-11-30 · Bloque 3, etapa E1

### Añadido
- `stanley.tools.spec`: `ToolSpec`, `ToolRole` (12 roles) y los atajos `tool()` y `py_module()`.
- `stanley.languages.spec`: `LanguageSpec` y `Tier` (A, B, C).
- `stanley.catalog.Catalog`: registro de lenguajes y herramientas, detección de lenguajes por ruta (`.h` → C y C++) y validación de consistencia (`problems()`).
- `stanley.languages.builtin`: los 16 lenguajes pedidos y 59 herramientas.
- `stanley.plugins`: plugins por *entry points* (`stanley.plugins`) o por la variable `STANLEY_PLUGINS`. Un plugin defectuoso se informa sin detener el resto.
- `stanley.tools.discovery.ToolDiscovery`: detección real (PATH + comando de versión, sin shell, con tiempo límite, en paralelo), estados `available`/`broken`/`missing` y paso al siguiente candidato si uno falla.
- `stanley.languages.capabilities`: estado de cada lenguaje (`completo`/`parcial`/`sin herramienta`).
- `stanley.tools.service`: detección autorizada (acción `tools.discover`, N0), auditada y guardada como instantánea en `tools.snapshots`.
- CLI: `stanley dev languages [--json]` y `stanley dev tools [--json]`.
- 36 pruebas nuevas (82 en total), entre ellas un plugin externo de ejemplo (Zig) y ejecutables falsos multiplataforma.
- Documentación: `docs/dev/lenguajes.md` y `docs/dev/nuevo-lenguaje.md`.

### Cambiado
- CLI: los manejadores reciben ahora los argumentos (`handler(kernel, args)`). Los comandos de E0 se comportan igual.

### Sin cambios
- `stanley.kernel` no se ha modificado: la acción `tools.discover` se registra desde el servicio de herramientas.

## [0.1.0] — 2026-11-30 · Bloque 3, etapa E0

### Añadido
- Paquete `stanley` (`pyproject.toml`, estructura `src/`, sin dependencias de ejecución).
- `stanley.kernel`:
  - `Settings`: configuración por entorno o `config.toml`.
  - `PermissionPolicy` y `PermissionGuard`: niveles N0–N3 y PROHIBIDO, aprobaciones, interruptor de parada, denegar por defecto.
  - `AuditLog`: auditoría JSONL de solo añadir con cadena SHA-256 y ocultación de secretos.
  - `DocumentStore` + `SQLiteStore`: con migraciones versionadas.
  - `Kernel`: punto de entrada único.
- CLI: `stanley --version`, `stanley dev doctor`, `stanley audit verify` y `stanley permissions`.
- 46 pruebas automáticas, ruff (con reglas de seguridad), mypy estricto.
- CI en GitHub Actions: Ubuntu y Windows × Python 3.12 y 3.13.
- Documentación: `docs/dev/arquitectura.md`.

### Decisiones
- D3: almacenamiento SQLite ahora; PostgreSQL con la misma interfaz cuando exista el backend.
- Los informes `bloque-*/` se excluyen del formateador para no alterarlos.
