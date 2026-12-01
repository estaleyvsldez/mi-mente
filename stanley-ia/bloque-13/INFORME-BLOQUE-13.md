# Informe final — Bloque 13: STANLEY DEV

**Versión:** 0.12.0 · **Rama:** `claude/stanley-ia-diagnostico-arquitectura-hxb7ms` · **Commits del bloque:** de `ffab274` a `f7d1a50` (16) · **CI:** 7/7 en verde en `d662bc6` y en `f7d1a50`, el último commit de código (Ubuntu y Windows × Python 3.12 y 3.13, seguridad e instalación)

Plan aprobado: [`PLAN-BLOQUE-13.md`](PLAN-BLOQUE-13.md) · Demostración real: [`DEMOSTRACION-BLOQUE-13.md`](DEMOSTRACION-BLOQUE-13.md) · Documentación: [`docs/dev-engine/`](../docs/dev-engine/DEV_ENGINE.md)

---

## 1. Arquitectura

STANLEY DEV es un **módulo del monolito** (`stanley.dev`), no una aplicación aparte. Implementa el contrato `DevService`, que existía desde el Bloque 5, y añade `DevProjects` como contrato aditivo.

```
idea ─► Requisitos ─► Especificación ─► Arquitecto ─► Planificador ─► Generador / edición
                                                                          │
   Test Engine ◄──────────────────────────────────────────────────────────┘
        │──► Debug Engine (8 pasos, revierte si no resuelve o rompe algo) ──► Code Review ──► Verificación ──► Entrega
        │
   ComputerRunner ─► COMPUTER ENGINE (B11) ─► SECURITY ENGINE (B12): todo archivo, orden, prueba o servidor
   Git (checkpoints) · Project Memory ─► MEMORY (B9) · DevModels ─► MODEL ROUTER (B8)
   DevEngine: pipeline reanudable con pausas · API /api/v1/dev · interfaz /desarrollo · CORE (B7) dev.request
```

**Decisión central:** STANLEY DEV no tiene ningún camino propio al sistema. Todo pasa por el COMPUTER ENGINE, así que hereda sin duplicarlos:
- la política de comandos, el sandbox, las autorizaciones humanas de nivel 2 y 3, y el registro de actividad;
- la auditoría.

El pipeline (`analyze → design → plan → generate → test → debug → review → verify → deliver`) guarda cada etapa en la base de datos: si el servidor se reinicia, se reanuda. Se detiene a preguntar en estos casos:
- faltan respuestas imprescindibles;
- antes de escribir código, para aprobar el diseño;
- si regenerar sobrescribiría trabajo del usuario;
- si una acción necesita autorización;
- si no hay generador (no lo finge).

## 2. Componentes

| Componente | Archivo | Estado |
|---|---|---|
| Software Architect | `architect.py` | Stack según escala, dependencias, uso sin conexión y **herramientas instaladas**; deja constancia de la diferencia con el recomendado. También módulos, patrones, esquema, API, riesgos, escalabilidad, seguridad, ADR y diagramas Mermaid |
| Requisitos y especificación | `requirements.py`, `knowledge.py`, `spec.py`, `formula.py` | 6 arquetipos con preguntas y supuestos explícitos y extracción genérica de entidades. Con modelo, JSON validado |
| Project Planner | `planner.py` | Fases, módulos, tareas y subtareas con dependencias, pruebas y entregables; 7 estados; persistente |
| Code Engine | `code.py` | Análisis multilenguaje (lenguajes, dependencias, símbolos) y renombrado por tokens validado con `ast` |
| Frontend / Backend / Database Engines | `generators/webapp/` | Aplicación web de datos completa: SPA sin dependencias, servidor estándar y SQLite con migraciones (las destructivas, solo con autorización y copia) |
| Debug Engine | `debugger.py` | Detectar → reproducir → causa (archivo y línea) → proponer → aplicar con checkpoint → verificar → regresión → registrar. **Revierte** si no resuelve la causa o causa regresiones |
| Test Engine | `testing.py` | Unitarias, integración, E2E, rendimiento, regresión, compilación, lint, tipos, JS, TS, Java, C/C++ y SQL, según las herramientas instaladas |
| Code Review Engine | `review.py` | Complejidad, duplicación, seguridad, legibilidad y documentación, con el *por qué* y la recomendación. **No modifica código** |
| Git | `git.py` | Checkpoints, historial, diff, ramas y recuperación sin pérdidas; primer commit que rompió las pruebas |
| Multimodelo | `models.py` | Rol → tipo de tarea del Router; fallback solo entre modelos autorizados; la respuesta elegida es la que pasa la validación |
| Project Memory | `memory.py` | 9 tipos de recuerdo en MEMORY; se recupera antes de modificar |
| Extensibilidad | `kinds.py` | 9 tipos de proyecto declarados; solo «web de datos» con generador |
| Motor, API e interfaz | `engine.py`, `routers/dev.py`, `ui/desarrollo.*` | Pipeline, operaciones, 23 endpoints, interfaz con 10 pestañas |

## 3. Archivos creados y modificados

91 archivos (+10 719 / −46 líneas), de ellos 8 282 líneas de código del módulo, la API y la interfaz.

**Creados**
- Código:
  - `src/stanley/dev/`: 18 módulos, más el generador `generators/webapp/`, con 6 archivos de runtime y 3 de interfaz;
  - `backend/api/routers/dev.py`;
  - `backend/ui/desarrollo.{html,css,js}`;
  - migración `0006_desarrollo.py`.
- Pruebas: `tests/dev/test_components.py`, `tests/dev/test_engine.py` y `tests/backend/test_dev_api.py`.
- Documentación: `docs/dev-engine/DEV_ENGINE.md`, `DEV_SECURITY.md` y `EXTENDING.md`.
- `bloque-13/`: plan, demostración, guion, resultados, 12 capturas y este informe.

**Modificados**
- Bloques anteriores:
  - `security/commands.py`: toolchains y git seguro;
  - `security/permissions.py`: módulo `dev`;
  - `security/sandbox.py`: `RLIMIT_DATA`;
  - `computer/actions.py`, `computer/engine.py` y `computer/terminal.py`: `keep_output` y valores de opciones;
  - `contracts`: `DevProjects`;
  - `core/intent.py`, `core/planner.py`, `core/builtin_tools.py` y `core/modules.py`: `dev.request`;
  - `backend/api/app.py`, `middleware.py` y `ui.py`;
  - `backend/db/models.py`;
  - navegación de las 4 páginas.
- Pruebas: `test_cli_backend.py`, `test_system.py` (revisión `0006`, `dev` disponible), `test_core_api.py`, `test_computer.py` (diagnóstico) y `test_foundations.py`.
- Documentación: README, ARCHITECTURE, API_DOCUMENTATION, DATABASE, CHANGELOG, COMPUTER_ENGINE, SECURITY_ENGINE; versión 0.12.0.

## 4. Tecnologías

- Python 3.12/3.13 con la biblioteca estándar (`ast`, `tokenize`, `difflib`, `sqlite3`, `http.server`).
- El stack ya existente: FastAPI, SQLAlchemy, Alembic, Pydantic.
- Git; Node.js, `tsc`, `javac` y `g++`/`gcc` si están instalados.
- **Ninguna dependencia nueva.**
- Las aplicaciones generadas solo necesitan Python: SQLite, un servidor estándar y una SPA sin bibliotecas.

## 5. Integraciones

| Con | Cómo |
|---|---|
| COMPUTER ENGINE (B11) | Toda ejecución es una tarea suya (`ComputerRunner`): archivos, órdenes, procesos y HTTP |
| SECURITY ENGINE (B12) | Sesión, módulo `dev` (READ/WRITE/EXECUTE), política de comandos, sandbox, ocultación de secretos en respuestas, solo personas |
| MEMORY (B9) | Memoria del proyecto (ámbito `project`, enlazada a `projects`), recuperada antes de modificar |
| MODEL ROUTER (B8) | `DevModels` por tipo de tarea, con fallback solo entre modelos autorizados. Hoy no hay ninguno conectado: se declara |
| CORE (B7) | Intención «crea una aplicación…» → herramienta `dev.request`. El proyecto espera la aprobación humana del diseño |
| Backend (B5) | Proyecto de `projects` por cada proyecto de desarrollo; migración aditiva `0006`; contrato `DevService` registrado |

## 6. Funcionalidades verificadas (con ejecución real)

- **Idea → software verificado:** «parecida a Uber» → 42/42 pruebas; compilación, ruff, mypy y JS correctos; revisión 91/100; la aplicación arranca y responde 200, en unos 11 s.
  - Probado también con trading, inventario, reservas y restaurante.
  - Los proyectos generados tienen entre 34 y 43 pruebas, y todas pasan.
- **Pausas:** preguntas imprescindibles, aprobación del diseño, conflicto con un archivo modificado por el usuario (que queda intacto), autorización de nivel 3 (`git push`) y tipo sin generador (videojuego).
- **Reanudación:** se paró el servidor durante la etapa de pruebas, se reinició y se reanudó hasta `completed`.
- **Depuración real:** un `NameError` y un `SyntaxError` inyectados se detectaron, reprodujeron, corrigieron y verificaron sin regresiones, con su commit.
- **Edición de proyectos:** editor con checkpoints, renombrado verificado con pruebas, historial, diff, recuperación sin pérdidas y terminal sin shell.
- **Proyectos existentes:** se importan, analizan y prueban.
- **Seguridad:**
  - una IA no puede dirigir un proyecto, ni una persona el de otra;
  - la lectora no ejecuta;
  - `rm -rf /` → 403;
  - lectura fuera del proyecto → 403;
  - los secretos nunca salen en las respuestas, y el editor no los destruye.
- **CORE → STANLEY DEV** desde una instrucción en español.
- **Interfaz** `/desarrollo` en navegador real, sin errores de consola.

## 7. Pruebas y resultados

| Conjunto | Resultado |
|---|---|
| Suite completa local | **684 pruebas**: 636 previas + 48 nuevas (25 de componentes, 15 del motor, 7 de API, 1 de sandbox). 683–684 pasan en cada ejecución; ver §9 |
| Cobertura | **89,8 %** (umbral 85 %); `stanley.dev` entre 75 % y 97 % por archivo |
| ruff, ruff format, mypy estricto (Linux y `--platform win32`) | Sin errores |
| pre-commit (detect-secrets, ruff, formato, mypy) sobre todo el repositorio | Correcto |
| **CI** (`d662bc6`) | **7/7**: calidad en Ubuntu y Windows × Python 3.12/3.13, seguridad (pip-audit y secretos) e instalación |
| Pruebas de los proyectos generados | Uber 42, trading 43, inventario 35, reservas 34: **todas pasan**, ruff limpio, y también dentro del sandbox |
| Pruebas de mutación | 5 de 7 errores inyectados en el generador fueron detectados por sus pruebas; los 2 restantes son equivalentes y se añadieron pruebas explícitas. Las pruebas nuevas de fuga de conexiones, BD de verificación, `\r\n` y V8 **fallan con el defecto y pasan sin él** |
| Demostración real | 16 pasos con servidor y navegador reales, sin errores de consola |

## 8. Errores corregidos (todos detectados durante el bloque)

1. **El editor destruía código:**
   - leer y guardar convertía `password: str` en `password: ***`, por la ocultación de secretos del B12;
   - ahora las líneas no editadas se reconstruyen y se rechaza editar una línea con un valor oculto.
2. **Fuga de conexiones SQLite** en la aplicación generada: cada petición abría una conexión y nunca la cerraba, lo que agotaba los descriptores.
3. **Sandbox (B12), error latente:** con `RLIMIT_AS`, Node.js (V8) abortaba al arrancar (SIGTRAP «Failed to reserve virtual memory for CodeRange») porque cuenta memoria reservada aunque no se use. Se pasó a `RLIMIT_DATA` en Linux, que sigue deteniendo el uso real excesivo.
4. **Windows:** las salidas con `\r\n` dejaban la cuenta de pruebas en 0, y el depurador no encontraba los fallos.
5. **Test Engine:**
   - no atribuía un fallo a su prueba si la aplicación escribía en la salida;
   - las comprobaciones fallidas no daban código de salida ni error;
   - la de JS perdía el detalle.
6. **Terminal:** devolvía 500 ante órdenes rechazadas o pendientes de autorización (ahora 403 o `waiting_approval`).
7. **La verificación dejaba `datos.db`** en el proyecto entregado.
8. **Política de git (B12):**
   - `checkout -- archivo`, `restore`, `reset` y `stash drop` eran de nivel 1 y descartaban trabajo del usuario; ahora son de nivel 2, y `clean` de nivel 3;
   - los mensajes de commit se validaban como si fueran rutas.
9. **Requisitos:** «clientes, facturas y pagos» creaba una sola entidad.
10. **Fórmulas:** `NaN` en vez de `None` al dividir por cero.
11. **Renombrado:** aceptaba palabras reservadas.
12. **Interfaz:**
    - se mostraba `[object HTMLElement]`;
    - la recarga periódica borraba el formulario;
    - aparecía «null»;
    - la CSP bloqueaba el icono;
    - en la app generada, los campos salían en rojo antes de escribir.
13. **Memoria:** el texto de la entrega se clasificaba como sensible y CORE no lo veía.
14. **Proceso de calidad:**
    - la puerta de pre-commit se ejecutaba desde un subdirectorio y no comprobaba los archivos;
    - después, un filtro con `grep` ocultó un fallo de detect-secrets.

    Ambos casos se detectaron en la CI, se corrigieron de inmediato y se cambió el procedimiento: ahora se ejecuta desde la raíz y se comprueba el código de salida del propio hook.

## 9. Errores pendientes

- **Prueba intermitente del Bloque 11:** `test_7b_port_in_use_is_recovered_automatically` falló **1 vez en 8 ejecuciones completas con cobertura**; la tarea seguía `running` a los 60 s.
  - No se reproduce aislada ni con la CPU saturada (15 intentos de unos 0,5 s), ni en la CI.
  - Sin causa demostrada no se cambió código funcional; la prueba ahora registra el estado de los pasos y la actividad para identificarla.
  - Observación relacionada, sin confirmar como causa: `wait_healthy` no comprueba si el proceso sigue vivo mientras espera.
- **`mypy --platform darwin`:** un error en `cyber/checks/services.py`, **anterior a este bloque**. La CI no comprueba macOS.

## 10. Limitaciones reales

- **Solo hay generador para aplicaciones web de datos** (usuarios y roles, entidades, flujos de estados, panel), con el stack `python-stdlib`:
  - para escala grande se recomienda otro stack, se dice y se documenta la diferencia;
  - móvil, videojuegos, ML, escritorio, extensiones, sistemas distribuidos, automatización y ciencia están **declarados sin generador**: el motor se detiene y explica qué haría falta.
- **No hay modelos de IA conectados** (0 proveedores):
  - los requisitos se analizan con reglas y 6 arquetipos; las ideas que no encajan se resuelven preguntando las entidades;
  - el depurador solo corrige de forma determinista: imports, `:` y tabuladores;
  - los errores de lógica quedan como `needs_model`, y así se muestran.
- **Funcionalidades pedidas pero no construidas:**
  - pagos reales, mapas o GPS, notificaciones y tiempo real;
  - aparecen como «pendiente» en la especificación.
- **Renombrado:** solo de Python.
- **Revisión de código:** sobre todo Python, más reglas básicas de JavaScript y de secretos.
- **Sandbox:** sin aislamiento real del sistema de archivos, que se sustituye por comprobación de rutas.
  - En Windows no hay aislamiento de red.
  - En Linux, el aislamiento de red depende de `unshare`.
- **CORE:** la regla del Bloque 11 «aplicación … inventario» sigue yendo al COMPUTER ENGINE, por compatibilidad.
- **El frontend completo (Bloque 6) sigue sin construirse:** `/desarrollo` es una página de la interfaz mínima existente.

## 11. Estado del build

- **CI: 7/7 en verde** en `d662bc6` y en `f7d1a50` (último commit de código).
- Local: suite completa, ruff, formato, mypy (Linux y win32) y pre-commit sobre todo el repositorio, correctos.
- Rama subida a `origin/claude/stanley-ia-diagnostico-arquitectura-hxb7ms`. **Sin PR**, porque no se ha pedido.

## 12. Compatibilidad con los Bloques 1–12

| Bloque | Compatibilidad |
|---|---|
| B5 backend | Migración **aditiva** `0006` (upgrade/downgrade probados; sin cambios en tablas existentes). API v1 sin cambios incompatibles; `DevService` intacto. Actualizadas las 2 pruebas que fijaban la revisión `0005` |
| B7 CORE | Nueva intención y herramienta; las reglas anteriores (incluida la del inventario) se mantienen |
| B8 Router | Sin cambios: solo se consume |
| B9 MEMORY | Sin cambios: solo se consume (ámbito de proyecto) |
| B10 Misiones | Sin cambios |
| B11 COMPUTER | Ampliación compatible: parámetro opcional `keep_output` y valores de opciones. Sin cambios en su API |
| B12 SECURITY | Cambios **más estrictos** (las órdenes de git que descartan trabajo suben de nivel) o correcciones (`RLIMIT_DATA`); nuevo módulo `dev` en el mapa de permisos, cerrado por defecto para lo desconocido |
| Suite previa | Las 636 pruebas previas siguen pasando, salvo la intermitente del §9; solo cambiaron 2 aserciones por la nueva revisión `0006` y la disponibilidad de `dev` |

---

STANLEY DEV no declara éxito por haber generado código. Cada proyecto se da por terminado solo cuando:
- sus pruebas pasan;
- se ha revisado;
- la aplicación ha arrancado y respondido;
- el resultado ha quedado en Git.

**Espero tu autorización antes de empezar el siguiente bloque.**
