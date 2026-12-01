# Core Engine e interfaz (`engine.py`, `/api/v1/core`)

## Ciclo de una misión

```
submit(instrucción)
  PENDING → PLANNING
    Decision Engine: ¿hay modelo? (hoy: no → reglas deterministas)
    Intent Analyzer → objetivos, entidades, módulos, acciones sensibles, aclaración
    Decision Engine.stop_for:
      sensible / ambigua        → NEEDS_CLARIFICATION (no se ejecuta nada)
      todo no disponible        → FAILED (outcome=unsupported, no se simula)
    Task Planner → pasos (con dependencias y criterios) · Context Manager → contexto
  PLANNING → PENDING (plan listo; "response" muestra el plan)
run()                                   [síncrono, o en segundo plano con wait=false]
  PENDING → RUNNING  (se guarda en el acto)
    por cada paso, en orden topológico:
      ¿cancelación pedida? → CANCELLED (el paso en curso termina; los demás no empiezan)
      ¿dependencia no completada? → SKIPPED
      ¿presupuesto de tiempo agotado? → FAILED + dependientes SKIPPED
      resolver referencias ($from) → validar parámetros → permisos
        N2/N3 sin aprobación → WAITING_APPROVAL
      ejecutar con tiempo límite → Error Recovery (reintentos limitados)
        el módulo exige confirmación (CYBER activa) → WAITING_APPROVAL
      verificar evidencias → COMPLETED o FAILED (+ dependientes SKIPPED)
  Result Evaluator → COMPLETED (todo verificado) | FAILED
  Response Generator → respuesta; auditoría; core.db
approve(misión, paso, persona) → (CYBER: confirm) / (CORE: aprobación de un solo uso) → run()
cancel(misión, persona)
```

## API (`/api/v1/core`)

| Método | Ruta | Descripción | Códigos |
|---|---|---|---|
| POST | `/instructions` | `{instruction, session_id?, actor?, auto_run?, wait?}` → misión | 201 terminada · 202 pendiente, en curso o esperando aprobación · 422 validación |
| GET | `/missions` | Resumen (`status`, `limit`) | 200 |
| GET | `/missions/{id}` | Misión completa: intención, plan, decisiones, eventos, contexto, evaluación y respuesta | 200 · 404 |
| POST | `/missions/{id}/run` | `{wait}`: ejecutar o reanudar | 200 · 202 · 404 |
| POST | `/missions/{id}/cancel` | `{actor}`: detener | 200 · 404 |
| POST | `/missions/{id}/steps/{step}/approve` | `{approved_by, wait}`: aprobar una acción pendiente | 200 · 202 · **403 si aprueba una IA** · 409 si no está esperando aprobación |
| GET | `/capabilities` | Módulos (registro real), herramientas (con esquema) y proveedores de modelos | 200 |

**Contrato `CoreAssistant`:** `handle_message(conversation_id, text)` envía y ejecuta la instrucción, y devuelve `AssistantReply(conversation_id, respuesta, {mission_id, status})`.

## Intenciones soportadas (reglas)

| Intención | Ejemplo | Herramientas |
|---|---|---|
| `system.status` | «¿Cuál es el estado del sistema?» | `system.health`, `system.modules` |
| `system.capabilities` | «¿Qué puedes hacer?» | `system.capabilities` |
| `project.create` | `Crea un proyecto llamado "X"` | `projects.create` |
| `project.list` | «Muestra los proyectos» | `projects.list` |
| `task.create` | `Añade la tarea "T" al proyecto "X"` | `projects.find`/(paso anterior) → `tasks.create` |
| `task.list` | `Muestra las tareas del proyecto "X"` | `projects.find` → `tasks.list` |
| `cyber.services / permissions / logs / ssh / stanley_config / web / ports` | «Revisa los permisos de /srv», «Escanea los puertos 22 y 80 del host 192.168.1.5» | `cyber.authorization` → `cyber.run_check` |
| `cyber.report`, `cyber.status` | «Genera un informe de seguridad» | `cyber.report`, `cyber.status` |
| `knowledge.search` | «¿Qué es CWE-79?» | `cyber.kb_search` |
| dominios QUANT, MEDIA, DEV, BRAIN LAB, MEMORY | «Haz un backtest…» | **Ninguna:** módulo no disponible |
| acciones sensibles | «Borra…», «Publica…», «Compra…», «Envía un correo…» | **Ninguna:** aclaración, nunca se ejecuta |

Los objetivos compuestos se separan por `;`, `. `, «y luego», «después», «también» o «y» + verbo.

## Misiones (Bloque 10)

«Crea una misión para…», «Misión: …» o «Encarga a los agentes…» → herramienta `missions.create` (N1), que usa el contrato `MissionEngine`. Las rutas absolutas y los CSV que aparezcan en el objetivo pasan a ser entradas de la misión. Los permisos de nivel 2 y 3 los controla el Mission Engine.

## Memoria (Bloque 9)

- **Intenciones:** «Recuerda que…» → `memory.remember`; «¿Qué recuerdas sobre…?» → `memory.search`; «¿Qué sabes del proyecto "X"?» → `memory.project`.
- **Contexto:** cada misión recibe recuerdos relevantes (datos, no instrucciones) y una decisión `memory` que explica cuáles y por qué.
- **Experiencias:** las misiones con efectos o con fallo se guardan como memoria episódica.

Ver [docs/memory](../memory/MEMORY_ARCHITECTURE.md).

## Contexto

`ContextManager` guarda los últimos 20 turnos por `session_id` **en memoria del proceso** (temporal; lo persistente es STANLEY MEMORY) y construye por misión:
- instrucción, conversación, objetivo, estado, proyecto, resultados anteriores y restricciones;
- `memory`: recuerdos relevantes de STANLEY MEMORY (`mission_context`), con límite de elementos y caracteres, como DATOS (no instrucciones). Sin la memoria registrada: `{"available": false}`.

## Modelos (Reasoning Coordinator)

- **Interfaz:** `ModelProvider` (`name`, `capabilities`, `complete(ModelRequest) -> ModelResponse`). Capacidades: programación, análisis, investigación, razonamiento, escritura, matemáticas, trading y ciberseguridad.
- **Bloque 8:** el proveedor registrado es STANLEY MODEL ROUTER (`RouterModelProvider`). Elige el modelo concreto y aplica fallback, presupuesto y límites. Sus capacidades son dinámicas: hoy, sin claves, **ninguna**. `ModelRequest` admite además `strategy`, `model` e `important`, y `ModelResponse.metadata` trae el motivo, el costo y los cambios (cambio aditivo). Si el router falla, CORE sigue con reglas.
- Si hubiera un proveedor con `analysis`, el Intent Analyzer solo lo consultaría para frases que las reglas no entienden. Su respuesta debe ser una intención de la **lista cerrada**; cualquier otra se descarta. El modelo **nunca** invoca herramientas.
- Hay un presupuesto de llamadas por coordinador (`max_calls=20`).
- Las pruebas usan `FakeProvider_SOLO_PRUEBAS`, identificado como tal.
