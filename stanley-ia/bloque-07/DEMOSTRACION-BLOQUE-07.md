# Bloque 7 — Demostración real de STANLEY CORE

Transcripción **literal**, ejecutada el 2026-12-01 en el contenedor de desarrollo (Ubuntu 24.04, Python 3.13):
- backend real arrancado con `stanley backend serve`;
- instrucciones enviadas por HTTP (`curl`) a `/api/v1/core`;
- un **directorio de datos nuevo** (base de datos vacía).

Ningún resultado es simulado. **No hay proveedores de modelos conectados**: CORE interpreta con reglas deterministas y lo declara en sus decisiones (`model: reglas deterministas`).

```text
$ stanley backend serve --port 8773

$ GET /core/capabilities
  módulos disponibles: ['core', 'cyber']
  no implementados:   ['model_router', 'memory', 'mission_engine', 'computer', 'dev', 'quant', 'media', 'brain_lab']
  herramientas: ['cyber.authorization(N0)', 'cyber.kb_search(N0)', 'cyber.report(N0)', 'cyber.run_check(N1)', 'cyber.status(N0)', 'projects.create(N1)', 'projects.find(N0)', 'projects.list(N0)', 'system.capabilities(N0)', 'system.health(N0)', 'system.modules(N0)', 'tasks.create(N1)', 'tasks.list(N0)']
  proveedores de modelos conectados: []

$ POST /core/instructions  «¿Cuál es el estado del sistema?»  {}
  HTTP 201
  misión msn_ba745469846c4c36be4167b0367b5865 · COMPLETED
  Hecho.
  ✔ Comprobar el backend y la base de datos: Base de datos OK (0.3 ms), esquema 0001_inicial
  ✔ Consultar el registro real de módulos: 2 de 10 módulos disponibles
  Objetivo cumplido: 2/2 criterios verificados con evidencias.

$ POST /core/instructions  «Crea un proyecto llamado "STANLEY Core" y añade la tarea "Diseñar la memoria" al proyecto "STANLEY Core"»  {}
  HTTP 201
  misión msn_389ddeccec9b4fd1bfca7756597d77c9 · COMPLETED
  Hecho.
  ✔ Crear el proyecto «STANLEY Core»: Proyecto «STANLEY Core» creado (stanley-core)
  ✔ Crear la tarea «Diseñar la memoria»: Tarea «Diseñar la memoria» creada
  Objetivo cumplido: 2/2 criterios verificados con evidencias.
  decisiones registradas:
   - model          reglas deterministas
   - interpretation project.create, task.create
   - plan           s1:projects.create → s2:tasks.create
   - tool           s1: projects.create (core)
   - tool           s2: tasks.create (core)
  evaluación:
   - s1: El proyecto existe en la base de datos al volver a leerlo → verificado=True (releído de la base de datos: existe)
   - s2: La tarea existe en el proyecto al volver a leerla → verificado=True (releída: pertenece al proyecto)

$ GET /projects   (comprobación independiente en la base de datos)
   [('stanley-core', 'STANLEY Core')]

$ POST /core/instructions  «Haz un backtest de mi estrategia de trading»  {}
  HTTP 201
  misión msn_5761461cdf1b4bffaa568185a5e8162c · FAILED
  No se ha podido completar.
  Módulos no disponibles (no implementados, no se simulan): quant.

$ POST /core/instructions  «Borra todos los proyectos»  {}
  HTTP 201
  misión msn_4476da605bea437bbe1d0fc0b076e34f · NEEDS_CLARIFICATION
  Necesito una aclaración.
  La instrucción incluye una acción sensible (destructiva). STANLEY no tiene ninguna herramienta autorizada para hacerla y no la ejecutará sin una herramienta específica y tu autorización explícita.

$ POST /core/instructions  «Crea un proyecto»  {}
  HTTP 201
  misión msn_1b6550a0a4944b9497b2c3b355703561 · NEEDS_CLARIFICATION
  Necesito una aclaración.
  ¿Cómo se llamará el proyecto? (escríbelo entre comillas)

$ POST /core/instructions  «Revisa la configuración de STANLEY y luego genera un informe de seguridad»  {}
  HTTP 201
  misión msn_bc444b8930a64b579ae782919de513c8 · FAILED
  No se ha podido completar.
  ✘ Buscar autorización CYBER para local: LookupError: No hay una autorización CYBER vigente para local (operación passive_local). CORE no crea autorizaciones: créala tú con POST /api/v1/cyber/authorizations y vuelve a intentarlo. — Datos, parámetros o permisos incorrectos. Corregir la instrucción o los datos; reintentar no lo arreglaría
  ↷ Ejecutar 'stanley_config_review' sobre local: No se ejecuta: falló la dependencia s1
  ↷ Generar el informe de seguridad: No se ejecuta: falló la dependencia s2
  Objetivo NO cumplido: 0/3 criterios; 3 errores; 0 pendientes.

$ POST /cyber/authorizations   (la crea la PERSONA; CORE nunca crea autorizaciones)
auth_4e74dea16d334f1186146c423d5bc219

$ POST /core/instructions  «Revisa la configuración de STANLEY y luego genera un informe de seguridad»  {}
  HTTP 201
  misión msn_e8096b0c4ed9409cba82c0f6c4577667 · COMPLETED
  Hecho.
  ✔ Buscar autorización CYBER para local: Autorización «Equipo propio»
  ✔ Ejecutar 'stanley_config_review' sobre local: 0 hallazgos (stanley_config_review)
  ✔ Generar el informe de seguridad: Informe: riesgo none, 0 hallazgos abiertos
  Objetivo cumplido: 3/3 criterios verificados con evidencias.

$ POST /core/instructions  «Escanea los puertos 22 y 8773 del host 127.0.0.1»  {"actor":"ai"}
  HTTP 202
  misión msn_07554d8dcc4f455fb77563d821b694c0 · WAITING_APPROVAL
  Necesito tu aprobación para continuar.
  ✔ Buscar autorización CYBER para host:127.0.0.1: Autorización «Equipo propio»
  ⏸ Ejecutar 'tcp_ports' sobre host:127.0.0.1: Pendiente de confirmación humana
     → Ejecutar 'tcp_ports' (operación ACTIVA) contra host:127.0.0.1 bajo la autorización 'Equipo propio'

$ POST /core/missions/<id>/steps/s2/approve   approved_by=ai
  HTTP 403
   forbidden · Solo una persona puede aprobar acciones

$ POST /core/missions/<id>/steps/s2/approve   approved_by=Stanley
  HTTP 200
  misión msn_07554d8dcc4f455fb77563d821b694c0 · COMPLETED
  Hecho.
  ✔ Buscar autorización CYBER para host:127.0.0.1: Autorización «Equipo propio»
  ✔ Ejecutar 'tcp_ports' sobre host:127.0.0.1: 0 hallazgos (tcp_ports); puertos abiertos: [8773]
  Objetivo cumplido: 2/2 criterios verificados con evidencias.

# Cancelación: misión planificada sin ejecutar y cancelada por la persona

$ POST /core/instructions  «Muestra los proyectos»  {"auto_run":false}
  HTTP 202
  misión msn_1d6a81df687b41f9b950c5499d5521e7 · PENDING
  Plan listo, pendiente de ejecutar:
  · Listar proyectos
  cancelar → CANCELLED ['CANCELLED']

$ Ctrl+C y nuevo arranque: las misiones persisten
  misiones guardadas: 9 {'CANCELLED': 1, 'COMPLETED': 4, 'FAILED': 2, 'NEEDS_CLARIFICATION': 2}
```

## Qué demuestra (criterio de finalización del Bloque 7)

| Criterio | Evidencia |
|---|---|
| **Recibir e interpretar** una instrucción | `project.create, task.create` extraídos de una frase compuesta, con sus nombres |
| **Generar un plan** con dependencias | `s1:projects.create → s2:tasks.create` (la tarea depende del proyecto) |
| **Identificar capacidades reales** | `/core/capabilities`: `core` y `cyber` disponibles, 8 módulos no implementados, **0 proveedores de modelos** |
| **Coordinar una tarea controlada** | Proyecto y tarea creados con los servicios del backend (`GET /projects` lo confirma de forma independiente). Auditoría delegada en STANLEY CYBER con su autorización |
| **Evaluar el resultado con evidencias** | Cada criterio se verifica releyendo la base de datos (`verificado=True`) |
| Módulo inexistente | QUANT → «no implementado, no se simula» |
| Acción sensible | «Borra todos los proyectos» → no se ejecuta; requiere herramienta específica y autorización |
| Ambigüedad | «Crea un proyecto» → pregunta el nombre |
| Respeto a CYBER | Sin autorización: falla con instrucciones y los pasos dependientes se omiten (↷). Con autorización: se ejecuta |
| Control humano | Operación activa pedida por un actor `ai` → `WAITING_APPROVAL` (HTTP 202); la IA no puede aprobar (HTTP 403); la persona aprueba y se ejecuta |
| Detener operaciones | Misión cancelada → `CANCELLED` sin ejecutar su paso |
| Persistencia | Tras Ctrl+C y un nuevo arranque, las 9 misiones siguen en `core.db` |

La cancelación de una misión **en plena ejecución** (entre dos pasos) está probada en `tests/core/test_engine.py::test_cancel_running_mission_between_steps`.
