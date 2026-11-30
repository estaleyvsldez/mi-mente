# Guía de desarrollo de STANLEY IA

Estándares, flujo de trabajo y procedimientos que se respetan durante todo el proyecto.

## 1. Comandos de uso diario

Desde `stanley-ia/`, con `.venv` activado:

| Comando | Qué hace |
|---|---|
| `python -m ruff check .` | Análisis estático: errores, imports, nombres, seguridad, complejidad |
| `python -m ruff format .` | Formatea el código (`--check` solo comprueba) |
| `python -m mypy` | Comprobación de tipos en modo estricto |
| `python -m pytest` | Pruebas |
| `python -m pytest --cov` | Pruebas con cobertura (mínimo **85 %**) |
| `python -m pytest --cov --cov-report=html` | Informe HTML en `htmlcov/` |
| `python -m pytest --junitxml=reports/junit.xml` | Informe JUnit (el mismo que guarda la CI) |
| `stanley dev verify [--full] [--report reports/verify.md]` | Validación completa del entorno |
| `python -m pre_commit run --all-files` | Ejecuta todos los hooks a mano |
| `python -m pip_audit --strict --require-hashes -r requirements/dev.lock.txt` | Vulnerabilidades conocidas en las dependencias (también `runtime.lock.txt`) |
| `stanley backend serve` | Arranca el backend en `127.0.0.1:8765` (**Ctrl+C** para detenerlo de forma ordenada) |
| `stanley backend migrate` / `status` | Migraciones / estado del esquema y filas por tabla |
| `python -m pytest tests/backend/test_server_process.py` | Prueba con el **servidor real**: guarda, reinicia y recupera |

## 2. Estándares de código

| Tema | Norma | Cómo se comprueba |
|---|---|---|
| Formato | ruff format (estilo Black), líneas de 100 caracteres, UTF-8, LF | `ruff format --check`, `.editorconfig` |
| Imports | Ordenados automáticamente (estándar → terceros → `stanley`) | ruff `I` |
| Nombres | `snake_case` para funciones, variables y módulos; `PascalCase` para clases; `MAYÚSCULAS` para constantes | ruff `N` |
| Identificadores | En inglés (convención del ecosistema) | Revisión |
| Textos, docstrings y documentación | En español | Revisión |
| Tipos | Anotaciones obligatorias; `mypy --strict` sin errores | mypy |
| Seguridad | Sin `shell=True`, sin `eval`, sin secretos en el código, SQL con parámetros | ruff `S` y detect-secrets |
| Complejidad | Complejidad ciclomática ≤ 10 por función | ruff `C90` |
| Pruebas | Toda funcionalidad nueva lleva pruebas; cobertura total ≥ 85 % | pytest-cov (`fail_under`) |
| Recursos | Archivos y conexiones se cierran (`with`); un `ResourceWarning` hace fallar las pruebas | pytest `filterwarnings` |
| Documentación | Docstring en cada módulo; documento en `docs/dev/` por cada subsistema; entrada en `CHANGELOG.md` en cada cambio | Revisión |

Excepciones justificadas en `pyproject.toml`:
- `N818`: los nombres `PermissionDenied` y `ApprovalRequired` son API pública desde E0.
- `RUF001`–`RUF003`: tildes y caracteres del español.

**Regla de oro:** nada se marca como terminado sin pruebas que lo demuestren y sin la CI en verde.

## 3. Git: ramas, commits y versiones

### Ramas

| Rama | Uso |
|---|---|
| `main` | Versión estable. Solo recibe cambios revisados mediante pull request |
| `claude/<tema>` / `feature/<tema>` | Trabajo en curso de un bloque o una etapa |
| `fix/<tema>` | Correcciones |

**Protección de `main` (recomendada, la activas tú en GitHub):** *Settings → Branches → Add rule* para `main`, marcando:
- *Require a pull request before merging*;
- *Require status checks to pass* (trabajos `quality`, `security` y `setup` de `stanley-ci`);
- *Do not allow force pushes*.

No se ha activado automáticamente porque cambia la configuración del repositorio remoto.

### Commits

- Un commit = un cambio coherente que deja las pruebas en verde.
- Mensaje en español: `STANLEY IA Bloque N · Etapa: resumen` en la primera línea y, si hace falta, un párrafo explicativo.
- Los hooks bloquean el commit si hay secretos o fallos de lint, formato o tipos, y bloquean el push si fallan las pruebas. **No uses `--no-verify`** salvo emergencia documentada.

### Versiones

- Versionado semántico en `pyproject.toml` y `src/stanley/__init__.py`. Mientras sea `0.x`, puede haber cambios incompatibles.
- Cada versión tiene su entrada en `CHANGELOG.md`.
- Al integrar en `main`, se etiqueta: `git tag -a v0.3.0 -m "Bloque 4"` y `git push origin v0.3.0`.

## 4. Gestión de dependencias

- `pyproject.toml` declara los **rangos**: `dependencies` para ejecución (FastAPI, Pydantic, SQLAlchemy, Alembic, Uvicorn desde el Bloque 5), `[dev]` para desarrollo y `[postgres]` para el driver futuro.
- `requirements/dev.lock.txt` (todo) y `requirements/runtime.lock.txt` (solo ejecución) fijan **versiones exactas y hashes** para Windows, Linux y macOS. El de desarrollo es el que instalan la CI y los scripts.

Para añadir o actualizar una dependencia:

```bash
# 1. Edita pyproject.toml.
# 2. Regenera los locks (uv, solo hace falta para este paso):
uv pip compile pyproject.toml --extra dev --universal --python-version 3.12 --generate-hashes -o requirements/dev.lock.txt
uv pip compile pyproject.toml --universal --python-version 3.12 --generate-hashes -o requirements/runtime.lock.txt
# 3. Restaura las 4 líneas de cabecera del lock (instrucciones de uso) si se perdieron.
# 4. Comprueba vulnerabilidades e instala:
python -m pip_audit --strict --require-hashes -r requirements/dev.lock.txt
python -m pip install --require-hashes -r requirements/dev.lock.txt
# 5. Ejecuta stanley dev verify --full y registra el cambio en CHANGELOG.md.
```

Criterio: **no se añade ninguna dependencia** que la biblioteca estándar resuelva razonablemente.

## 5. Variables de entorno y secretos

- La plantilla es `.env.example`, que se sube al repositorio y **nunca** lleva valores reales.
- `.env` contiene la configuración local y está excluido de Git en **todo** el repositorio (`.gitignore` de la raíz).
- `stanley` carga `.env` del directorio actual (o de la ruta en `STANLEY_ENV_FILE`). **Nunca sobrescribe** variables ya definidas en el entorno y no interpola valores.
- La auditoría oculta como `***` los campos con nombres de secreto (`token`, `api_key`, `password`…).
- Capas de protección:
  1. `.gitignore` (raíz y proyecto);
  2. hook `detect-secrets` en cada commit;
  3. trabajo `security` en la CI;
  4. `stanley dev verify`, que comprueba que no hay archivos sensibles rastreados.
- Un falso positivo de `detect-secrets` se marca en la línea con `# pragma: allowlist secret`. **Jamás** se añade un secreto real a `.secrets.baseline`.
- **Si un secreto llega a subirse:** revócalo de inmediato en el servicio correspondiente. Borrarlo del historial no basta, porque el repositorio es público y puede haberse copiado.

## 6. Pruebas

| Tipo | Dónde | Notas |
|---|---|---|
| Unitarias | `tests/<subsistema>/` | Rápidas, sin red |
| Integración | Mismos directorios | Usan SQLite temporal, repositorios Git temporales y ejecutables falsos multiplataforma |
| Regresiones | CI en cada push | Cualquier prueba que pasaba y falla bloquea el cambio (el historial de resultados llegará en el Bloque 3, E4) |
| Compatibilidad | CI: Ubuntu y Windows × Python 3.12 y 3.13 | Los scripts de instalación también se ejecutan en Windows y Linux |
| Informes | Artefactos de la CI | `junit.xml`, `coverage.xml` y `verify.md` (30 días) |

Las pruebas **nunca** escriben en el `~/.stanley` real: `tests/conftest.py` redirige `STANLEY_HOME` a un directorio temporal.

**Backend (Bloque 5):**
- `tests/backend/` usa `TestClient` (con arranque y parada de la aplicación) sobre una base SQLite temporal por prueba.
- `test_server_process.py` arranca **uvicorn de verdad** en un proceso aparte, guarda por HTTP, lo detiene (SIGINT / Ctrl+Break), lo vuelve a arrancar y comprueba que los datos siguen ahí.
- Regla del proyecto: **el backend solo se da por bueno si se demuestra que guarda y recupera datos con el servidor en marcha**.

## 7. Depuración

- **VS Code:** `F5` con las configuraciones *STANLEY: dev doctor*, *STANLEY: dev verify*, *Pytest: archivo actual* y *Python: archivo actual*.
- **Terminal:** `python -m pdb -m stanley dev doctor`, o `breakpoint()` en el código (no lo dejes en un commit).
- **Pruebas:** `python -m pytest -x --pdb` (se detiene en el primer fallo y abre el depurador).
- **Auditoría:** `~/.stanley/audit/audit.jsonl` registra cada decisión de permisos y cada detección; `stanley audit verify` comprueba su integridad.

## 8. Procedimientos de recuperación

| Situación | Procedimiento |
|---|---|
| Deshacer cambios no confirmados de un archivo | `git restore <archivo>` |
| Recuperar un archivo de un commit anterior | `git restore --source=<commit> <archivo>` |
| Deshacer un commit ya subido (sin reescribir historia) | `git revert <commit>` |
| Volver a una versión etiquetada (solo lectura) | `git switch --detach v0.3.0` |
| "Perdí commits" tras un reset o rebase | `git reflog` → `git branch rescate <hash>` |
| Repositorio corrupto | `git fsck --full`; si falla, vuelve a clonar desde GitHub (copia remota) |
| Entorno virtual roto | Borra `.venv` y ejecuta `scripts/setup-dev.ps1` (o `.sh`) |
| Dependencias incoherentes | `python -m pip check` y reinstala desde el lock |
| Base de datos del backend | Ver [DATABASE.md §5](DATABASE.md): copia con el backend detenido; `stanley backend migrate` si el esquema está desactualizado |
| Datos locales (`~/.stanley`) | Con STANLEY detenido, copia la carpeta entera (auditoría + `stanley.db`) a un disco externo. Para restaurar, cópiala de vuelta y ejecuta `stanley audit verify` |
| Auditoría alterada | `stanley audit verify` indica la línea del fallo; conserva el archivo como evidencia y restaura la copia de seguridad |

**Prohibido sin autorización explícita:** `git push --force` a ramas compartidas, `git reset --hard` sobre trabajo no respaldado y borrar ramas remotas.
