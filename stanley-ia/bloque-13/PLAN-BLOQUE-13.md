# Bloque 13 — STANLEY DEV · Plan técnico (antes de implementar)

## 1. Lo que ya existe y se reutiliza (no se reconstruye)

| Necesidad de STANLEY DEV | Componente existente que se reutiliza |
|---|---|
| Ejecutar comandos, pruebas y servidores; crear archivos | **COMPUTER ENGINE** (B11): tareas, sandbox, política de comandos, procesos gestionados, autorizaciones, registro de actividad |
| Permisos, secretos, auditoría, aislamiento | **SECURITY ENGINE** (B12): sesión, niveles por módulo, `ToolGuard`, Output Validator, sandbox |
| Modelos de IA por tarea, fallback, presupuesto | **MODEL ROUTER** (B8): `route()` con `task_type` (`programming`, `reasoning`, `analysis`, `json`), fallback solo entre modelos configurados y autorizados |
| Recordar por proyecto | **MEMORY** (B9): recuerdos con `project_id`, contexto de proyecto |
| Proyectos y su registro | Tabla `projects` del backend (B5): cada proyecto de DEV es también un proyecto del backend (la memoria lo enlaza) |
| Detección de lenguajes y herramientas | Catálogo de 16 lenguajes y descubrimiento de herramientas (B3 E1) |
| Contrato del módulo | `DevService` (`analyze`, `run_tests`), ya declarado en `stanley.contracts` como `not_implemented` |
| Intención de CORE | `dev.request` ya existe en CORE (hoy responde «no implementado») |

## 2. Limitación real que condiciona el diseño

**El Model Router tiene 0 proveedores conectados** (no hay claves). Sin un modelo de lenguaje, ningún sistema puede escribir código *arbitrario* para *cualquier* idea. Por eso STANLEY DEV tendrá dos caminos, y siempre dirá cuál usa:

1. **Determinista (funciona hoy, sin modelos).**
   - Para aplicaciones **orientadas a datos**: entidades, roles, flujos de estado y panel de administración (p. ej. tipo Uber, registro de operaciones de trading, inventario, reservas, pedidos).
   - El análisis de requisitos por reglas produce una **especificación de producto**, y un **generador revisado** construye una aplicación completa:
     - backend con API REST;
     - autenticación (contraseñas con hash), usuarios, permisos por rol y lógica de flujos;
     - base de datos con migraciones e índices;
     - frontend con formularios, validación, navegación, panel administrativo y diseño adaptable;
     - pruebas unitarias, de integración y de extremo a extremo de la API;
     - documentación.
   - Después se ejecutan las pruebas, se corrigen los errores reproducibles con correcciones deterministas, se revisa la seguridad, se arranca y se verifica.
2. **Con modelos (cuando se conecte un proveedor).**
   - Requisitos abiertos, código nuevo fuera del catálogo, correcciones de errores lógicos y revisión asistida.
   - Siempre **validados con pruebas** antes de aceptarse.
   - Sin proveedor, esas etapas se marcan **«requiere modelo»**: no se simulan.

Además, lo que DEV no pueda decidir con responsabilidad (por ejemplo, pagos reales o mapas con APIs de terceros) se **pregunta al usuario**: el proyecto queda en `needs_input` con preguntas concretas.

## 3. Arquitectura del módulo `stanley.dev`

```
idea ─► Requirements Analyzer ─► ProductSpec ─► Software Architect ─► ArchitectureDesign (+ diagramas, ADR)
                                     │                                        │
                                     └─────────────► Project Planner ◄────────┘  (fases→módulos→componentes→tareas→subtareas)
                                                         │  (estado guardado; se reanuda)
             Code Engine (generadores por stack + edición de proyectos existentes)
                                                         │   todo a través de ComputerRunner → COMPUTER ENGINE → SECURITY ENGINE
             Test Engine ─► Debug Engine (detectar→reproducir→causa→corregir→verificar→regresión) ─► Code Review Engine
                                                         │
             Git (checkpoints, ramas, historial, diffs, recuperación) · Project Memory (MEMORY) · Multi-model (MODEL ROUTER)
                                                         │
                     DevEngine (pipeline autónomo por etapas, pausa para preguntas) · API /api/v1/dev · interfaz /desarrollo
```

| Componente | Archivo | Responsabilidad |
|---|---|---|
| Requirements Analyzer | `requirements.py` | Idea → roles, entidades, campos, flujos, funcionalidades, supuestos y **preguntas** (reglas; con modelo, JSON validado) |
| Software Architect | `architect.py` | Elige el stack **según necesidades y herramientas instaladas** (catálogo de stacks con criterios); patrones; esquema de BD; diseño de API; riesgos; escalabilidad; diagramas Mermaid; ADR |
| Project Planner | `planner.py` | Jerarquía de tareas con 7 estados (`pending/planning/running/testing/completed/failed/blocked`), dependencias, pruebas y entregables; persistente y reanudable |
| Code Engine | `code.py` + `generators/` | Leer y entender proyectos existentes (estructura, lenguajes, dependencias, símbolos); crear y modificar archivos; refactorizar (renombrar símbolos en Python), dependencias, documentación; generadores registrables por stack |
| Frontend / Backend / Database Engines | `generators/webapp/` | Las tres capas de la aplicación generada; migraciones versionadas y **nunca destructivas sin autorización y copia** |
| Test Engine | `testing.py` | Unitarias, integración, E2E (API), regresión (comparación con la ejecución anterior), API, rendimiento, tipos, lint y build, por lenguaje (Python, JS, TS, Java, C++, SQL) según las herramientas instaladas |
| Debug Engine | `debugger.py` | Clasificación del error, reproducción, causa raíz (archivo y línea), archivos afectados, corrección (determinista o con modelo), verificación y regresión; **revierte** si empeora |
| Code Review Engine | `review.py` | Complejidad, duplicación, seguridad, legibilidad, mantenibilidad y buenas prácticas, con explicación de *por qué*; solo recomienda, no modifica |
| Git | `git.py` | Historial, cambios, commits, ramas, diffs, recuperación, checkpoints y búsqueda del commit que rompió las pruebas. **Nunca sobrescribe trabajo sin confirmar del usuario** |
| Multi-model | `models.py` | Rol → `task_type` del Router; comparación de resultados validada con pruebas; sin inventar disponibilidad |
| Project Memory | `memory.py` | Requisitos, arquitectura, lenguajes, dependencias, estructura, decisiones, problemas, soluciones, pendientes y progreso; se recupera **antes** de modificar |
| ComputerRunner | `runner.py` | Puente único con COMPUTER ENGINE: todo archivo, comando, servidor o prueba pasa por sus tareas (seguridad, aprobaciones, registro) |
| DevEngine | `engine.py` | Pipeline autónomo de 12 etapas; contrato `DevService`; reanudación tras reinicio |
| Extensibilidad | `kinds.py` | Tipos de proyecto (web, móvil, videojuego, ML, escritorio, extensión, distribuido, automatización, financiero, científico) y registro de generadores. **Solo «web de datos» tiene generador hoy**; el resto queda declarado como pendiente |

## 4. Base de datos (migración `0006_desarrollo`, aditiva)

| Tabla | Contenido |
|---|---|
| `dev_projects` | Enlace a `projects`, idea, tipo, etapa, estado, ruta, especificación, arquitectura, preguntas y respuestas, stack, informe |
| `dev_tasks` | Jerarquía del plan, con estados, dependencias, pruebas, entregables, resultado, error e intentos |
| `dev_runs` | Ejecuciones de pruebas, revisiones y depuraciones, con su resumen |
| `dev_issues` | Errores detectados: tipo, archivo, línea, causa, estado y corrección |

## 5. Seguridad y compatibilidad

- Todo se ejecuta mediante COMPUTER ENGINE, es decir, con sandbox, política de comandos, aprobaciones y auditoría. **Nada con privilegios administrativos.**
- **Cambio necesario en la política de comandos (B12).** Se añaden las herramientas de compilación y prueba como nivel 1:
  - `node --check/--test`, `tsc --noEmit`, `javac`, `g++ -fsyntax-only`;
  - `git -c` solo con claves de identidad o configuración inocuas (`user.name`, `user.email`, `core.hooksPath`, `init.defaultBranch`, `commit.gpgsign`). **Se rechazan** las claves que ejecutan órdenes (`core.sshCommand`, `core.pager`, `alias.*`…).
  - `npm install` es nivel 2.
- **Permisos:** nuevo módulo `dev` en el mapa de rutas. Leer es READ; editar archivos es WRITE; construir, probar, depurar, terminal y git es EXECUTE.
- **Compatibilidad:** sin cambios en APIs ni contratos anteriores. `dev` pasa a `available`; CORE `dev.request` deja de responder «no implementado» y crea el proyecto.

## 6. Conflictos identificados

1. **`git` dentro del sandbox:** el `HOME` es temporal y no hay identidad para los commits. Se resuelve con `-c user.name/email` (de ahí el cambio en la política).
2. **Proyectos fuera del espacio de trabajo:** solo si están en `STANLEY_COMPUTER_ROOTS` (raíces autorizadas, B11).
3. **Estados de tarea distintos** de los de `tasks` del backend (B5): DEV usa su propia tabla `dev_tasks` y no altera la de B5.
4. **La plantilla de inventario (B11)** queda intacta. El generador de DEV es más general y no la sustituye.

## 7. Orden de implementación (con checkpoints Git)

1. Política de comandos + pruebas.
2. Especificación, análisis de requisitos, arquitecto y planificador.
3. Generador web (backend, BD, frontend, pruebas, documentación) y validación real de lo generado.
4. Runner, Test Engine, Debug Engine, revisión y Git.
5. Memoria, modelos y `DevEngine` (pipeline, reanudación, preguntas).
6. Migración, API, interfaz `/desarrollo`, CORE y permisos.
7. Pruebas de integración y regresión, demostración real con navegador, documentación, CI e informe.
