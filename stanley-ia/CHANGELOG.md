# Registro de cambios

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
