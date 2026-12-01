# STANLEY DEV — motor de ingeniería de software

**Versión:** STANLEY 0.12.0 · **Paquete:** `stanley.dev` · **API:** `/api/v1/dev` · **Interfaz:** `/desarrollo` · **Contratos:** `DevService` (`analyze`, `run_tests`) y `DevProjects` (`request_project`, aditivo)

STANLEY DEV convierte una idea en software funcional y **verificado**. Analiza la idea, diseña la arquitectura y te pregunta lo importante. Después genera el código, lo prueba, corrige los errores reproducibles, revisa la calidad, comprueba que la aplicación arranca y lo entrega todo con su historial Git.

Lo que no puede hacer, lo dice y se detiene; no entrega algo que no funciona.

## 1. Lo que hace hoy (y lo que no)

| Capacidad | Estado real |
|---|---|
| **Aplicaciones web de datos** (usuarios y roles, entidades, flujos de estados, panel de administración) | **Generación completa y verificada:** backend, base de datos con migraciones, interfaz, pruebas, documentación y Git |
| Proyectos existentes (cualquier lenguaje) | Importar, analizar, editar, probar, depurar, revisar, renombrar (Python), historial y terminal |
| Móvil, videojuegos, ML, escritorio, extensiones, sistemas distribuidos, automatización, ciencia | **Declarados sin generador:** se indican las tecnologías recomendadas y lo que faltaría, y no se genera nada |
| Modelos de IA | **0 proveedores conectados.** Todo funciona con reglas y generadores deterministas. Con un modelo conectado, se usa para requisitos y correcciones, **siempre validados por las pruebas** |

Las ideas que sí entiende sin modelo son arquetipos con preguntas y supuestos explícitos: viajes tipo Uber, diario de trading, inventario, reservas, pedidos y tareas. Para cualquier otra, extrae las entidades del texto o te las pregunta.

## 2. Arquitectura

```
idea ─► Requirements Analyzer ─► ProductSpec ─► Software Architect ─► ArchitectureDesign
            (reglas | modelo validado)              (stack según necesidades y herramientas)
                    │                                              │
                    └──────────────► Project Planner ◄─────────────┘   fases → … → subtareas (dev_tasks)
                                            │
      Code Engine (generadores + edición) ─► Test Engine ─► Debug Engine ─► Code Review Engine
                                            │
               ComputerRunner ─► COMPUTER ENGINE ─► SECURITY ENGINE  (todo archivo, orden o servidor)
                                            │
            Git (checkpoints, diffs, recuperación) · Project Memory (MEMORY) · DevModels (MODEL ROUTER)
                                            │
         DevEngine: pipeline por etapas, reanudable, con pausas · API /api/v1/dev · interfaz /desarrollo · CORE
```

| Componente | Archivo | Responsabilidad |
|---|---|---|
| Especificación | `spec.py`, `formula.py` | Modelo validado del producto: roles, entidades, campos, estados, transiciones, campos calculados con fórmulas aritméticas seguras, preguntas y supuestos |
| Requirements Analyzer | `requirements.py`, `knowledge.py` | Idea → especificación; arquetipos registrables; con modelo, JSON validado contra el esquema (si no valida, se usan las reglas) |
| Software Architect | `architect.py` | Stack elegido **entre los que tienen generador y herramientas instaladas**; deja constancia de la diferencia con el recomendado. También: módulos, patrones, esquema de BD, API, riesgos, escalabilidad, seguridad, ADR y diagramas Mermaid |
| Project Planner | `planner.py` | Jerarquía con dependencias, pruebas y entregables; 7 estados (`pending`, `planning`, `running`, `testing`, `completed`, `failed`, `blocked`) |
| Code Engine | `code.py`, `generators/webapp/` | Análisis de proyectos: lenguajes, dependencias y símbolos. Renombrado por tokens validado con `ast`. Generador web: Python estándar + SQLite + SPA sin dependencias |
| Database Engine | `database.py`, `generators/webapp/app/db.py` | Migraciones versionadas con copia previa. **Las destructivas se rechazan** salvo `--permitir-destructivas`, que se aplica después de la copia |
| Test Engine | `testing.py` | Unitarias, integración, E2E, rendimiento (p95 e índices), regresión (comparación con la ejecución anterior), compilación, lint, tipos, JavaScript, TypeScript, Java, C/C++ y SQL, **según las herramientas instaladas** |
| Debug Engine | `debugger.py` | Ver §4 |
| Code Review Engine | `review.py` | Complejidad, longitud, parámetros, anidamiento, duplicados, seguridad (`eval`, shell, pickle, MD5/SHA1, SQL con f-strings, secretos), excepciones silenciadas y documentación. Cada observación dice **por qué** importa y qué recomienda. **No modifica código** |
| Git | `git.py` | `init`, checkpoints, historial, diffs, ramas y recuperación sin pérdidas (antes de recuperar, guarda el estado actual); búsqueda del primer commit que rompió las pruebas |
| Project Memory | `memory.py` | Guarda en MEMORY (ámbito proyecto): requisitos, arquitectura, decisiones, estructura, problemas, soluciones y progreso. **Se recupera antes de cada modificación** |
| Multimodelo | `models.py` | Rol → `task_type` del Router (requisitos y arquitectura → `reasoning`; programación y depuración → `programming`; revisión → `analysis`). Fallback solo entre modelos configurados y autorizados. `compare()` se queda con la respuesta que **supera la validación** |
| Tipos de proyecto | `kinds.py` | Registro extensible de tipos y generadores (ver [`EXTENDING.md`](EXTENDING.md)) |
| ComputerRunner | `runner.py` | Único camino al ordenador: cada acción es una tarea del COMPUTER ENGINE |
| DevEngine | `engine.py` | Pipeline, persistencia, reanudación, pausas, operaciones y contratos |

## 3. El pipeline y sus pausas

`analyze → design → plan → generate → test → debug → review → verify → deliver`

Cada etapa guarda su resultado en `dev_projects`, `dev_tasks`, `dev_runs` y `dev_issues` (migración `0006_desarrollo`).

| Pausa (`blocked_reason`) | Cuándo | Cómo se sigue |
|---|---|---|
| `questions` | Falta una respuesta imprescindible (p. ej. qué información gestionar) | `POST …/answers` (se rehace el análisis) |
| `design_review` | Antes de escribir código (por defecto) | Revisar en la pestaña **Diseño** y `POST …/approve {"decision": "design"}` |
| `conflict` | Regenerar sobrescribiría archivos que has modificado | `approve "overwrite"`: antes se guarda un checkpoint Git, así que tus cambios siguen recuperables |
| `approval` | El COMPUTER ENGINE pide autorización (nivel 2/3) | Autorizar en `/ordenador` y reanudar |
| `no_generator` | Tipo de proyecto o stack sin generador | — (se informa; no se finge) |
| `interrupted` | El servidor se apagó a mitad de una etapa | `POST …/run` reanuda desde la primera etapa sin terminar |
| `tests_failing` (estado `failed`) | Quedan errores sin corrección verificada | Ver **Errores**; editar y volver a depurar |

## 4. Depuración obligatoria en 8 pasos

1. **Detectar:** el Test Engine ejecuta todas las comprobaciones y atribuye cada fallo a su prueba. También cuando la aplicación escribe en la salida a mitad de la línea de resultado.
2. **Reproducir:** se vuelve a ejecutar *esa* prueba. Si no falla igual, se marca `flaky` y no se toca nada.
3. **Causa raíz:** excepción, archivo y línea del propio proyecto (no de la biblioteca) y archivos afectados.
4. **Proponer** una corrección.
   - Deterministas: import que falta (de la biblioteca estándar o del propio proyecto), `:` que falta y tabuladores mezclados.
   - Con modelo, si hay alguno: solo el archivo con la causa, que además debe ser Python válido.
5. **Aplicar** tras un checkpoint Git.
6. **Verificar** que *esa* causa desapareció; si no, **se revierte**.
7. **Regresión:** suite completa. Si alguna prueba que pasaba ahora falla, **se revierte**.
8. **Registrar** el issue (`dev_issues`), el commit de la corrección y el recuerdo en memoria (`problema` o `solucion`).

Nunca se modifican pruebas para que pasen. Sin corrección conocida, el issue queda `needs_model` o `not_fixed`, y así se muestra.

## 5. La aplicación web generada

| Capa | Contenido |
|---|---|
| Backend | `http.server` multihilo; validación; roles; visibilidad (todos, propios, propios o abiertos); transiciones atómicas (`UPDATE … WHERE estado IN …`); estadísticas; limpieza de sesiones; CSP y cabeceras de seguridad |
| BD | SQLite con WAL y claves foráneas, migraciones versionadas con copia, índices en referencias y estados. Cada petición usa su conexión y **la cierra al terminar** |
| Seguridad | PBKDF2 para contraseñas, tokens aleatorios (solo se guarda su hash), sesiones que caducan, sin SQL con datos de la petición |
| Interfaz | SPA sin dependencias generada desde `/api/meta`: registro, inicio de sesión, tablas, formularios, acciones de flujo y panel de administración |
| Pruebas | 34–43 según el dominio: autenticación, cada entidad (CRUD, validación, permisos, aislamiento entre usuarios), cada transición, BD (claves foráneas, migraciones, copia, liberación de conexiones), E2E por HTTP y rendimiento |
| Documentación | `README.md`, `ARCHITECTURE.md` (con diagramas), `API.md` y `spec.json` |

```bash
python servidor.py --crear-admin correo@ejemplo.com   # crea el administrador (pide la contraseña)
python servidor.py --port 8080                         # http://127.0.0.1:8080
python -m unittest                                     # todas las pruebas
```

## 6. API `/api/v1/dev`

| Método y ruta | Permiso | Qué hace |
|---|---|---|
| `GET /capabilities` | READ | Tipos de proyecto, generadores y modelos realmente disponibles |
| `GET /projects` · `GET /projects/{id}` | READ | Lista y detalle (incluye especificación y arquitectura) |
| `POST /projects` `{idea, name?, answers?, confirm_design=true, start=true}` | EXECUTE | Crea el proyecto y lo pone en marcha |
| `POST /projects/import` `{path}` | WRITE | Registra un proyecto existente (dentro de las raíces autorizadas) |
| `POST /projects/{id}/answers` | WRITE | Responde a las preguntas (se rehace el análisis) |
| `POST /projects/{id}/approve` `{decision: design\|overwrite}` | EXECUTE | Aprueba el diseño o la sobrescritura |
| `POST /projects/{id}/run` | EXECUTE | Ejecuta o reanuda el pipeline en segundo plano |
| `GET /projects/{id}/tasks` · `runs?kind=` · `issues` · `memory` | READ | Plan, ejecuciones, errores, memoria |
| `GET /projects/{id}/files` · `GET …/file?path=` | READ | Explorador y lectura (con `redacted` y `sha256`) |
| `PUT /projects/{id}/file` `{path, content, base_sha256?}` | WRITE | Guarda el archivo, con checkpoint Git antes y después |
| `POST /projects/{id}/test` · `debug` · `review` | EXECUTE | Pruebas, depuración, revisión |
| `POST /projects/{id}/rename` `{old, new}` | EXECUTE | Renombra un símbolo; si aparece una regresión, se revierte |
| `GET …/git/log` · `GET …/git/diff?commit=` | READ | Historial y cambios |
| `POST …/git/restore` `{commit, paths}` | EXECUTE | Recupera archivos sin perder el estado actual |
| `POST …/terminal` `{command: [...]}` | EXECUTE | Orden sin shell, con la política del COMPUTER ENGINE |

Errores:
- **403:** IA o agente, proyecto de otra persona, ruta fuera del proyecto u orden rechazada por seguridad.
- **409:** el proyecto está trabajando o espera una decisión, o una acción espera autorización en `/ordenador`.
- **404** y **422:** recurso inexistente o datos no válidos.

## 7. Interfaz `/desarrollo`

Integrada en la interfaz existente: usa la misma sesión y aparece en la navegación de todas las páginas.

- **Panel lateral:** proyectos, nuevo proyecto, importar y capacidades reales.
- **Detalle del proyecto:** etapas del pipeline, decisiones pendientes (preguntas, aprobar el diseño o la sobrescritura, reanudar) y estas pestañas:
  - Resumen;
  - Diseño (especificación, supuestos, arquitectura, ADR, riesgos);
  - Tareas, con su progreso;
  - Archivos (explorador y editor);
  - Pruebas: comprobaciones, por tipo, fallos e historial;
  - Errores: causa y corrección;
  - Revisión;
  - Versiones: historial, diff y recuperar;
  - Terminal;
  - Memoria.

## 8. Desde CORE

«Crea una aplicación para gestionar las reservas de un gimnasio» → herramienta `dev.request` → STANLEY DEV crea el proyecto y lo analiza. **Se detiene a que la persona apruebe el diseño:** CORE no aprueba por ella.

La regla del Bloque 11 «aplicación … inventario» → COMPUTER ENGINE se mantiene por compatibilidad.

## 9. Seguridad

Ver [`DEV_SECURITY.md`](DEV_SECURITY.md).
