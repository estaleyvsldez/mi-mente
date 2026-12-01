# MISSION ENGINE — Arquitectura

**Versión:** STANLEY 0.9.0 (sin cambios funcionales en 0.11.0; desde el Bloque 12 la identidad sale de la sesión) · **Paquete:** `stanley.missions` · **API:** `/api/v1/missions`, `/api/v1/agents` · **Interfaz:** `/misiones` · **Contrato:** `MissionEngine` (sin cambios)

El Mission Engine recibe objetivos complejos en lenguaje natural y los resuelve con agentes especializados:
- los convierte en un **plan** con dependencias, criterios de aceptación y riesgos;
- reparte las tareas entre los **agentes**;
- ejecuta en secuencia y en paralelo, y supervisa el progreso;
- verifica los resultados con un **Review Agent** independiente;
- guarda todo en la base de datos del backend.

**Diferencia con CORE:**
- **CORE** (Bloque 7) atiende instrucciones de un solo paso.
- **El Mission Engine** atiende trabajos completos. CORE le delega las misiones («Crea una misión para…»).

```mermaid
flowchart TB
  U[Persona: /misiones · API] --> ME[Mission Engine]
  CORE[STANLEY CORE: «Crea una misión…»] -->|contrato MissionEngine| ME
  ME --> PL[Planificador: análisis, plantillas, riesgos, recursos]
  ME --> OR[Orchestrator: agentes, autorizaciones, consolidación]
  ME --> EX[Coordinador por misión: tareas en paralelo, pausa, límites]
  EX --> AG[Agentes: Research · Programming · Trading · Media · Security · Review]
  AG --> TL[Herramientas con nivel 1/2/3]
  AG --> MR[Model Router: modelo según tarea, fallback]
  AG --> MM[STANLEY MEMORY: compartida + privada por agente]
  ME --> DB[(BD del backend: missions, mission_tasks, mission_task_deps, agents, mission_assignments, mission_runs, mission_events, mission_approvals)]
```

## Componentes

| Componente | Módulo | Responsabilidad |
|---|---|---|
| Mission Engine | `engine.py` | Persistencia, estados, coordinador por misión, control, límites, recuperación, monitor, contrato |
| Planificador | `planner.py` | Resultado esperado, complejidad, riesgos, recursos; plantillas extensibles (`register_template`) |
| Agentes | `agents.py` | 6 especialidades extensibles (`register_agent`) |
| Herramientas | `tools.py` | Herramientas reales con nivel y esquema (`register_tool`) |
| Espacio de trabajo | `workspace.py` | Lectura y escritura seguras por misión |
| Orchestrator | `orchestrator.py` | Selección de agentes, explicación de autorizaciones, consolidación |
| Ejecución de agentes | `runtime.py` | Memoria del agente, herramienta o modelo, resultado |
| Review Agent | `review.py` | Criterios de aceptación, evidencias (SHA-256), contradicciones |
| Almacén | `store.py` | Serialización y eventos |

## Ciclo de una misión

```
crear → planificar (plantilla + riesgos + recursos) → asignar agentes (con motivo) → PLANNED
start → RUNNING → coordinador:
   bloquear o omitir tareas cuya dependencia obligatoria falló
   tareas listas → nivel 2/3: autorización (explicada) | ejecutar en paralelo (máx. max_parallel)
   resultado: COMPLETED (con criterios comprobados) | reintento (si es recuperable y quedan intentos)
              | FAILED | BLOCKED (sin modelo, herramienta o presupuesto)
   el informe y la revisión consolidan con lo que haya terminado
sin tareas en curso: WAITING_APPROVAL (espera a una persona) o fin:
   COMPLETED · PARTIAL (bloqueos, rechazos o revisión con problemas) · FAILED · CANCELLED
   → resultado consolidado, informes/resultado-final.md, memoria (experiencia + notas privadas)
```

## Plantillas de plan

| Plantilla | Se activa con | Tareas |
|---|---|---|
| `code_audit` | «revisa, analiza o audita el código, proyecto…» + una ruta | Inventario → revisión de código ∥ seguridad → pruebas (nivel 2, si hay) ∥ memoria ∥ interpretación (modelo) → informe → revisión |
| `data_trading` | «datos, precios, backtest…» + un CSV | Estadística ∥ backtest SMA ∥ memoria → interpretación (modelo) → informe → revisión |
| `software` | «desarrolla una aplicación…» | Las 10 fases del ejemplo del enunciado (requisitos → arquitectura → BD → backend ∥ interfaz → datos → indicadores → pruebas → seguridad → entrega) |
| `media` | «YouTube, TikTok, contenido…» | Memoria → análisis del texto → estrategia (modelo) → informe → revisión |
| `research` | «investiga, compara…» | Memoria → búsqueda en documentos → síntesis (modelo) → informe → revisión |
| `simple` | el resto | Una tarea con el agente adecuado; sin revisión (no se usan agentes de más) |
| `model_plan` | objetivo largo sin plantilla, con modelo disponible | Plan JSON del modelo, validado |

`∥` = en paralelo. Las acciones de nivel 3 sin herramienta (publicar, enviar, dinero, trading real) se registran como riesgo y como tarea **bloqueada que lo explica**.

## Control y límites

- **Pausar:** termina las tareas en curso y no empieza más. **Reanudar:** continúa donde estaba. **Cancelar:** detiene también los procesos de pruebas o scripts.
- **Reintentos:**
  - automáticos solo ante errores recuperables, como máximo `max_attempts` (1–5);
  - manuales por una persona, que rehacen también las tareas bloqueadas por esa tarea, el informe y la revisión.
- **Límites por misión:**
  - `max_duration_s` (900 por defecto);
  - `token_budget` (20 000);
  - `max_attempts` (2);
  - `max_parallel` (2; pensado para el Dell);
  - `max_tasks` (20);
  - `task_timeout_s` (300).
- **Recuperación:**
  - al cerrar STANLEY, las misiones en curso quedan en pausa;
  - tras una caída, al arrancar se recuperan en pausa con el progreso intacto;
  - las tareas interrumpidas vuelven a pendientes y lo terminado no se repite;
  - `auto_resume` reanuda las interrumpidas, no las que pausó una persona.

## Mission Monitor

`GET /api/v1/missions/monitor` y la pestaña «Monitor» muestran:
- misiones por estado y misiones activas, con tiempo y tokens;
- tareas pendientes;
- agentes trabajando y disponibles;
- errores y bloqueos recientes;
- tokens, modelos usados y resultados parciales.

El historial completo está en `/missions/{id}/history`; los intentos, con su tiempo, modelo, tokens y error, en `/missions/{id}/runs`.

## API (16 endpoints)

| Método | Ruta | Uso |
|---|---|---|
| POST | `/missions` | Crear (planifica e inicia) · 201 · 422 |
| POST | `/missions/plan` | Ver el plan sin crear |
| GET | `/missions` · `/missions/{id}` | Lista · plan, agentes, asignaciones, progreso, resultados, autorizaciones |
| GET | `/missions/{id}/history` · `/runs` · `/report` | Historial · intentos · resultado final (Markdown) |
| POST | `/missions/{id}/start` · `pause` · `resume` · `cancel` | Control · 409 si el estado no lo permite |
| POST | `/missions/{id}/tasks/{key}/retry` | Reintentar una tarea |
| GET | `/missions/monitor` · `/missions/approvals` | Monitor · autorizaciones pendientes |
| POST | `/missions/approvals/{id}/approve` · `reject` | Solo una persona (**403** para IA, CORE o agentes) |
| GET · PATCH | `/agents` · `/agents/{id}` | Ver agentes; activar o desactivar, modelo y estrategia |
