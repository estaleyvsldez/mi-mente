# Bloque 3 · Etapa E0 — Informe verificable

**Fecha:** 2026-11-30 · **Commit:** `7268fef` · **Rama:** `claude/stanley-ia-diagnostico-arquitectura-hxb7ms`

## Qué se ha construido

| Componente | Archivo | Estado |
|---|---|---|
| Configuración | `src/stanley/kernel/config.py` | Real y probado |
| Permisos N0–N3, PROHIBIDO, aprobaciones, interruptor de parada | `src/stanley/kernel/permissions.py` | Real y probado (aprobaciones en memoria; ver límites) |
| Auditoría encadenada SHA-256 con ocultación de secretos | `src/stanley/kernel/audit.py` | Real y probado |
| Almacenamiento (`DocumentStore` + SQLite + migraciones) | `src/stanley/kernel/storage.py` | Real y probado |
| Punto de entrada `Kernel` | `src/stanley/kernel/runtime.py` | Real y probado |
| CLI (`doctor`, `audit verify`, `permissions`, `--version`) | `src/stanley/cli.py` | Real y probado |
| CI Linux + Windows | `.github/workflows/stanley-ci.yml` | Ver resultado abajo |
| Documentación | `docs/dev/arquitectura.md`, `README.md`, `CHANGELOG.md` | Hecha |

Sin dependencias de ejecución: solo la biblioteca estándar de Python.

## Evidencia (reproducible)

```bash
cd stanley-ia
python -m pip install -e ".[dev]"
python -m ruff check .          # All checks passed!
python -m ruff format --check . # 18 files already formatted
python -m mypy                  # Success: no issues found in 11 source files
python -m pytest -q             # 46 passed
stanley dev doctor              # Almacenamiento: OK · Auditoría: OK
```

Resultados obtenidos en el contenedor de desarrollo (Ubuntu 24.04):

| Comprobación | Python 3.13.18 | Python 3.12.3 |
|---|---|---|
| Instalación limpia en un entorno virtual (`pip install -e .[dev]`) | OK | OK |
| pytest | 46 aprobadas, 0 fallidas | 46 aprobadas, 0 fallidas |
| `stanley dev doctor` | OK | OK |
| ruff + formato + mypy estricto | OK | — (la CI lo ejecuta) |

### Pruebas clave

| Prueba | Qué demuestra |
|---|---|
| `test_exhaustive_truth_table_n3_never_without_valid_approval` | Recorre las 64 combinaciones de condiciones: una acción N3 **solo** pasa con una aprobación válida, de un solo uso, del objetivo exacto, con segundo factor y sin el interruptor de parada |
| `test_unknown_action_is_denied` | Denegar por defecto |
| `test_n2_untrusted_origin_ignores_standing_grant` | El contenido no confiable no puede aprovechar aprobaciones permanentes |
| `test_action_level_cannot_be_changed` | Nadie puede rebajar el nivel de una acción |
| `test_kill_switch_only_allows_n0` | El interruptor de parada funciona |
| `test_detects_modified_content`, `test_detects_structural_tampering` (borrar, reordenar, insertar) | La auditoría detecta alteraciones |
| `test_secrets_are_redacted` | Las claves y contraseñas no llegan al disco |
| `test_has_no_mutation_api` | La auditoría no tiene operaciones para modificar ni borrar |
| `test_rejects_injection_in_field_names` | Sin inyección SQL en los filtros |
| `test_cli_audit_verify_detects_tampering` | El CLI informa de una auditoría alterada (código de salida 2) |

## Resultado de la CI (GitHub Actions)

Ejecución `stanley-ci` nº 1 (id `46521135605`, commit `7268fef`): **success**.

| Sistema | Python 3.12 | Python 3.13 |
|---|---|---|
| ubuntu-latest | success | success |
| windows-latest | success | success |

Cada trabajo ejecutó: instalación, `ruff check`, `ruff format --check`, `mypy` estricto, `pytest` y `stanley dev doctor`. **La compatibilidad con Windows queda verificada en la CI.**

## Incidencias durante la etapa

1. **`ruff format` modificó por error `bloque-02/PENSUM-BLOQUE-02.md`** (reformateó el código Python que hay dentro del Markdown). **Se restauró el archivo original con git antes del commit** y se excluyeron los directorios `bloque-*` del formateador. El pensum no ha cambiado.
2. Dos avisos de lint (un `if` anidado y una directiva `noqa` innecesaria) corregidos.

## Límites conocidos (no son errores críticos)

- Las aprobaciones viven en memoria: se pierden al reiniciar, y entonces se deniega, que es el fallo seguro. Se harán persistentes con el backend y el frontend.
- La auditoría protege frente a alteraciones simples; quien controle el archivo puede regenerar toda la cadena. El anclaje externo del hash llegará con el backend.
- La auditoría admite un único proceso escritor.
- La compatibilidad con Windows se verifica en la CI; **aún no se ha probado en tu Dell** (diagnóstico pendiente).

## Compatibilidad con bloques anteriores

- No se ha modificado ningún archivo de `bloque-01/`, `bloque-02/` ni `frente-de-ceniza/`.
- El diseño de permisos, auditoría y almacenamiento sigue la arquitectura del Bloque 1. La única desviación es SQLite en lugar de PostgreSQL, que es temporal y está aprobada (D3).

## Siguiente etapa propuesta (pendiente de autorización)

**E1 — Registro de lenguajes y adaptadores de herramientas:**
- descripciones de los 18 lenguajes;
- detección real de las herramientas instaladas;
- comando `stanley dev languages`;
- incorporación de lenguajes nuevos sin tocar el núcleo.
