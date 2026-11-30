# Bloque 3 · Etapa E1 — Informe verificable

**Fecha:** 2026-11-30 · **Versión:** 0.2.0 · **Rama:** `claude/stanley-ia-diagnostico-arquitectura-hxb7ms`

## Qué se ha construido

| Componente | Archivo(s) | Estado |
|---|---|---|
| Descripción de herramientas (`ToolSpec`, 12 roles) | `src/stanley/tools/spec.py` | Real y probado |
| Descripción de lenguajes (`LanguageSpec`, niveles A/B/C) | `src/stanley/languages/spec.py` | Real y probado |
| Catálogo (registro, detección por ruta, validación) | `src/stanley/catalog.py` | Real y probado |
| 16 lenguajes y 59 herramientas de serie | `src/stanley/languages/builtin/*.py` | Real y probado (catálogo consistente) |
| Plugins (*entry points* y `STANLEY_PLUGINS`) | `src/stanley/plugins.py` | Real y probado con un plugin externo (Zig) |
| Detección real de herramientas | `src/stanley/tools/discovery.py` | Real y probado (ejecutables falsos y sistema real) |
| Capacidades por lenguaje | `src/stanley/languages/capabilities.py` | Real y probado |
| Servicio autorizado, auditado y con instantáneas | `src/stanley/tools/service.py` | Real y probado |
| CLI `stanley dev languages` / `stanley dev tools` | `src/stanley/cli.py` | Real y probado |
| Documentación | `docs/dev/lenguajes.md`, `docs/dev/nuevo-lenguaje.md` | Hecha |

Sin dependencias nuevas. **No se ha modificado `stanley.kernel`.**

## Evidencia (reproducible)

```bash
cd stanley-ia
python -m ruff check .            # All checks passed!
python -m ruff format --check .   # 46 files already formatted
python -m mypy                    # Success: no issues found in 29 source files
python -m pytest -q               # 82 passed
stanley dev languages             # tabla de capacidades reales
```

Resultado real de `stanley dev languages` en el contenedor de desarrollo:

```
  Lenguaje    Nivel  Estado           Roles sin herramienta
✔ JavaScript  A      completo         -
✔ Python      A      completo         -
◐ SQL         A      parcial          formatter, linter
✔ TypeScript  A      completo         -
◐ Bash        B      parcial          formatter, linter
✔ C           B      completo         -
✔ C++         B      completo         -
✘ C#          B      sin herramienta  build, compiler, package_manager, test_runner
✔ Go          B      completo         -
✔ Java        B      completo         -
✔ Rust        B      completo         -
✘ Kotlin      C      sin herramienta  compiler, linter
✔ PHP         C      completo         -
✘ PowerShell  C      sin herramienta  interpreter
✘ R           C      sin herramienta  interpreter
✘ Swift       C      sin herramienta  build, compiler, test_runner
```

Prueba manual del plugin externo (`STANLEY_PLUGINS`): Zig aparece en la tabla, y un plugin roto se informa como `ERROR (RuntimeError: …)` sin detener el resto.

### Pruebas clave

| Prueba | Qué demuestra |
|---|---|
| `test_all_requested_languages_registered` | Los 16 lenguajes pedidos están registrados |
| `test_builtin_catalog_is_consistent` | Ninguna referencia rota; todo rol esperado tiene al menos una herramienta declarada |
| `test_plugin_from_env_adds_language_without_touching_core` / `test_entry_point_plugins` | Se añade un lenguaje desde fuera del paquete, por ambas vías |
| `test_broken_plugin_is_reported_not_fatal` | Un plugin defectuoso no tumba STANLEY |
| `test_falls_back_to_next_candidate` | Si un ejecutable existe pero no funciona (alias de la Microsoft Store), se usa el siguiente |
| `test_timeout_marks_broken` | Una herramienta colgada no bloquea la detección |
| `test_java_noise_lines_are_ignored` | Los avisos `Picked up JAVA_TOOL_OPTIONS` no se confunden con versiones |
| `test_real_current_interpreter_is_detected` | La detección funciona contra el sistema real |
| `test_broken_tools_do_not_count` | Una herramienta rota no da capacidades |
| `test_discover_service_stores_snapshot_and_audits` | Permiso + auditoría + instantánea en cada detección |

## Resultado de la CI

Ejecución `stanley-ci` id `46522415044` (commit `588087e`): **success**.

| Trabajo | Resultado |
|---|---|
| ubuntu-latest · Python 3.13 | success |
| ubuntu-latest · Python 3.12 | success |
| windows-latest · Python 3.12 | success |
| windows-latest · Python 3.13 | success |

## Correcciones respecto al plan

- El plan decía "18 lenguajes"; la lista pedida contiene **16** (Bash y PowerShell iban en un mismo punto). Están todos registrados.
- C# no declara `.csproj`/`.sln` como nombres de archivo: son extensiones de archivos de proyecto, no nombres exactos. Se tratarán como manifiestos de proyecto en la etapa E3.

## Límites conocidos

- Las herramientas que son módulos de Python (pytest, pip, sqlfluff, sqlite) se detectan en el intérprete de STANLEY, no en el entorno virtual del proyecto analizado. Se abordará con los entornos por proyecto (E2 y E4).
- `tree_sitter` es un nombre declarado, **todavía sin verificar**; la etapa E3 lo comprobará al instalar las gramáticas.
- La detección ejecuta `--version` de herramientas del sistema. Se consideran de confianza (nivel N0), pero no van en sandbox; el sandbox llega en E2.

## Compatibilidad

- Comandos de E0 sin cambios de comportamiento (sus pruebas siguen pasando).
- No se han tocado `bloque-01/`, `bloque-02/` ni `frente-de-ceniza/`.

## Siguiente etapa propuesta (pendiente de autorización)

**E2 — Motor de ejecución y sandbox:**
- `ExecutionPolicy` y `Runner`;
- motores `bwrap`, `docker` y `local`;
- límites de CPU, memoria, procesos, red, archivos y salida;
- batería de pruebas de escape.

Requiere instalar **bubblewrap** en el contenedor de desarrollo (decisión D2, ya autorizada).
