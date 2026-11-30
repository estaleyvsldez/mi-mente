# STANLEY IA — Bloque 4: herramientas de desarrollo e infraestructura

**Informe final** · **Fecha:** 2026-11-30 · **Versión:** 0.3.0 · **Commit verificado:** `32b309f`
**Rama:** `claude/stanley-ia-diagnostico-arquitectura-hxb7ms` · **CI:** ejecución `46524277271`, **7/7 en verde**

> **Alcance real.** Todo se ha configurado y verificado en el repositorio, en el contenedor Linux de desarrollo y en GitHub Actions (Windows y Ubuntu). **Tu Dell no está conectado a esta sesión**: allí no se ha instalado ni ejecutado nada. El script `setup-dev.ps1` está probado en Windows en la CI y es lo que tendrás que ejecutar tú en el equipo.

## Diagnóstico inicial (antes de modificar nada)

| Área | Situación encontrada |
|---|---|
| Proyecto | Paquete `stanley` 0.2.0 (Bloque 3: E0 y E1 terminadas, E2–E8 pendientes), 82 pruebas, CI básica, ruff y mypy |
| Git | Repositorio público; ramas `main` y de trabajo; `git fsck` correcto; sin hooks |
| **Riesgo de seguridad** | **No había `.gitignore` en la raíz**: un `.env`, `diagnostico.txt`, `id_rsa` o `*.pem` fuera de `stanley-ia/` se habría subido al repositorio público |
| Fin de línea | Solo `* text=auto`: el `.bat` del juego y los `.ps1` se extraían con LF |
| Dependencias | Rangos en `pyproject.toml`, sin versiones bloqueadas ni hashes; sin auditoría de vulnerabilidades |
| Entorno | Sin `.env.example`, sin configuración de editor ni scripts de instalación |
| Documentación | Faltaban `DEVELOPMENT.md`, `INSTALLATION.md` y `ARCHITECTURE.md` |

## 1. Herramientas detectadas

**Contenedor de desarrollo (Ubuntu 24.04):** Python 3.13.18, uv 0.11, Git 2.43, gh 2.89, Node 22.23 / npm 10.9, ruff, mypy, pyright, pytest, ESLint y tsc, además de los toolchains de C/C++, Java, Go, Rust y PHP (detalle en `stanley dev tools`). **No hay VS Code ni Docker funcional.**

**Tu Dell:** **sin verificar** (no está conectado y el diagnóstico del Bloque 1 sigue pendiente).

## 2. Herramientas instaladas

**En el sistema: ninguna.** No se ha instalado CUDA, Docker ni ningún programa del sistema, y no se ha usado ningún permiso de administrador.

Se han añadido **dependencias de desarrollo de Python** dentro de entornos virtuales, fijadas en `requirements/dev.lock.txt` con hash:

| Paquete | Versión bloqueada | Para qué |
|---|---|---|
| pytest | 9.2.0 | Pruebas |
| pytest-cov (coverage 7.18.0) | 7.1.0 | Cobertura |
| ruff | 0.17.6 | Lint, formato, imports, nombres, seguridad |
| mypy | 2.4.1 | Tipos (modo estricto) |
| pip-audit | 2.10.1 | Vulnerabilidades conocidas |
| pre-commit | 4.7.0 | Hooks de Git |
| detect-secrets | 1.5.0 | Detección de secretos |

El paquete `stanley` sigue **sin dependencias de ejecución**.

## 3. Configuraciones realizadas

| Configuración | Detalle |
|---|---|
| Exclusión de secretos | `.gitignore` en la raíz (secretos, claves, `.env`, datos locales, diagnósticos, sistema operativo y editores) + `reports/` en el proyecto |
| Fin de línea | `.gitattributes`: CRLF para `.bat`/`.cmd`/`.ps1`, LF para `.sh`, binarios marcados |
| Editor | `.editorconfig` en la raíz; `.vscode/` con ruff como formateador, mypy, pytest, extensiones recomendadas y 4 configuraciones de depuración |
| Variables de entorno | `.env.example` + cargador `stanley.kernel.env` (nunca sobrescribe el entorno real ni interpola valores) |
| Calidad | ruff con nuevas reglas `N` (nombres), `PT` (pytest) y `RET`; mypy estricto; complejidad ≤ 10 |
| Pruebas | `--strict-config`, `ResourceWarning` como error, cobertura mínima del 85 % |
| Hooks | pre-commit (commit: secretos, lint, formato, tipos; push: pruebas). Solo hooks locales, sin descargar código de terceros |
| CI | `quality` (4 combinaciones) + `security` + `setup` (2 sistemas); artefactos JUnit, coverage y verify durante 30 días |
| Empaquetado | Licencia como expresión SPDX; `setuptools>=77` (eliminada una advertencia de obsolescencia) |

**No realizado, porque requiere tu autorización o se hace en tu equipo:**
- Protección de la rama `main` en GitHub (pasos en `DEVELOPMENT.md §3`).
- Configuración global de Git en el Dell (nombre y correo).
- `.wslconfig`.
- Cambiar la visibilidad del repositorio a privado.

## 4. Archivos creados o modificados

**Creados (raíz):** `.gitignore`, `.editorconfig`, `.pre-commit-config.yaml`, `.secrets.baseline`.

**Creados (`stanley-ia/`):**
- Documentos: `INSTALLATION.md`, `DEVELOPMENT.md`, `ARCHITECTURE.md`, `bloque-04/INFORME-BLOQUE-04.md`.
- Entorno: `.env.example`, `.vscode/{settings,extensions,launch}.json`, `requirements/dev.lock.txt`.
- Scripts: `scripts/setup-dev.ps1`, `scripts/setup-dev.sh`, `scripts/in_project.py`.
- Código: `src/stanley/devenv/{__init__,verify}.py`, `src/stanley/kernel/env.py`.
- Pruebas: `tests/devenv/test_verify.py`, `tests/kernel/test_env.py`.

**Modificados:**
- Raíz: `.gitattributes` (se añadieron reglas y se conservó la original), `README.md` (se añadió un índice y se conservó el texto original), `.github/workflows/stanley-ci.yml`.
- Proyecto: `stanley-ia/{pyproject.toml, .gitignore, README.md, CHANGELOG.md}`, `src/stanley/{__init__,cli}.py`.
- Pruebas: 6 archivos ajustados a las nuevas reglas, sin cambiar su comportamiento.
- Informes: `bloque-03/INFORME-E1.md` (se añadió el resultado de la CI de E1).

**No tocados:** `bloque-01/`, `bloque-02/`, `frente-de-ceniza/` (solo cambia cómo Git extrae su `.bat`, ahora con CRLF) y `stanley.kernel` salvo el nuevo módulo `env.py`.

## 5. Pruebas ejecutadas

| Validación | Dónde |
|---|---|
| `stanley dev verify --full` (16 comprobaciones) | Contenedor, entorno virtual instalado desde el lock |
| `pre-commit run --all-files` (fases commit y push) | Contenedor |
| `pip-audit` sobre el lock | Contenedor y CI |
| `scripts/setup-dev.sh` completo en una copia del repositorio | Contenedor |
| `scripts/setup-dev.ps1` completo (Windows PowerShell 5.1) | CI `windows-latest` |
| `scripts/setup-dev.sh` completo | CI `ubuntu-latest` |
| ruff + formato + mypy + pytest con cobertura + verify | CI: Ubuntu y Windows × Python 3.12 y 3.13 |
| detect-secrets sobre todos los archivos rastreados | Contenedor y CI |
| Prueba manual: un secreto falso nuevo **se bloquea** en el commit | Contenedor |

## 6. Resultados

| Resultado | Valor |
|---|---|
| Pruebas | **104 aprobadas**, 0 fallidas, 0 advertencias |
| Cobertura | **93 %** (mínimo exigido: 85 %) |
| ruff / formato / mypy estricto | Sin errores (58 archivos, 32 módulos tipados) |
| `stanley dev verify --full` | **13 OK, 3 avisos, 0 fallos** |
| Hooks pre-commit / pre-push | Todos *Passed* |
| pip-audit | *No known vulnerabilities found* |
| detect-secrets | 0 secretos en el repositorio |
| CI `46524277271` | **7/7 success** |

CI por trabajo:

| Trabajo | Resultado |
|---|---|
| quality · ubuntu-latest · Python 3.12 / 3.13 | success / success |
| quality · windows-latest · Python 3.12 / 3.13 | success / success |
| security · dependencias y secretos | success |
| setup · ubuntu-latest (`setup-dev.sh`) | success |
| setup · windows-latest (`setup-dev.ps1`) | success |

Artefactos guardados: `informes-{ubuntu,windows}-latest-py{3.12,3.13}` (junit.xml, coverage.xml, verify.md).

Los 3 avisos de `verify` en el contenedor son esperables:
- VS Code (`code`) no existe aquí;
- había cambios sin confirmar en el momento de la ejecución;
- no se instalaron hooks en el repositorio de trabajo del contenedor, a propósito. Sí se probaron en una copia.

## 7. Errores encontrados y corregidos

| # | Problema | Corrección |
|---|---|---|
| 1 | Sin `.gitignore` en la raíz (riesgo de publicar secretos) | `.gitignore` de raíz; verificado con `git check-ignore` y con `stanley dev verify` |
| 2 | La fixture `store` no cerraba las conexiones SQLite (10 `ResourceWarning`) | Fixture con `yield` + `close()`; ahora `ResourceWarning` hace fallar las pruebas |
| 3 | `project.license` en formato obsoleto (advertencia de setuptools, que dejará de admitirlo en 2027) | Expresión SPDX y `setuptools>=77` |
| 4 | detect-secrets marcaba la clave falsa de una prueba | Marcada explícitamente con `pragma: allowlist secret`; línea base vacía |
| 5 | 18 avisos con las nuevas reglas (`PT018`, `PT011`, `N818`) | Pruebas reescritas; `N818` ignorada de forma justificada (API pública) |
| 6 | `.bat`/`.ps1` se habrían extraído con LF en Windows | Reglas `eol=crlf` en `.gitattributes` |

## 8. Problemas pendientes

| Pendiente | Responsable | Impacto |
|---|---|---|
| **Diagnóstico real del Dell** (`diagnostico.txt`, Bloque 1) | Tú | Sin él no se puede confirmar la compatibilidad térmica ni el software instalado |
| **Ejecutar `scripts\setup-dev.ps1` en el Dell** | Tú | Primera prueba del entorno en el equipo real |
| Proteger `main` en GitHub | Tú (DEVELOPMENT.md §3) | Evita cambios sin revisión |
| Repositorio público | Decisión tuya | STANLEY manejará datos personales en el futuro |
| Integrar la rama de trabajo en `main` | Requiere tu petición de PR | `main` aún no contiene STANLEY |
| **Bloque 3, etapas E2–E8** (sandbox, análisis, pruebas, edición, depuración, evaluación, modelos) | Pendiente de autorización | El Bloque 4 no las sustituye |
| `.vscode/` solo probado en cuanto a sintaxis (no hay VS Code aquí) | Verificar en el Dell | Menor |

## 9. Estado general del entorno

**Configurado, documentado y verificado** en el repositorio, en Linux y en Windows (CI):
- dependencias reproducibles con hashes;
- calidad y seguridad automáticas en cada commit, push y ejecución de la CI;
- validación con un solo comando (`stanley dev verify`);
- instalación sin permisos de administrador.

**Falta solo la verificación en tu equipo físico**, que depende de que ejecutes el script allí.

## 10. Recomendaciones para el siguiente bloque

1. **Antes de nada:** ejecuta en el Dell el diagnóstico del Bloque 1 y `scripts\setup-dev.ps1`, y comparte las dos salidas.
2. **Retomar el Bloque 3 (E2–E8) antes de construir el backend:** el sandbox (E2) es requisito de seguridad para cualquier agente que ejecute código.
3. Abrir un PR de la rama de trabajo hacia `main` y activar la protección de rama, de modo que la CI sea obligatoria.
4. Mantener la política de hardware: nada de Docker, CUDA ni modelos locales grandes en el Dell sin una necesidad demostrada.
5. Decidir la visibilidad del repositorio antes de que STANLEY empiece a manejar memoria o datos personales.

*Bloque 4 terminado. No se ha comenzado el Bloque 5.*
