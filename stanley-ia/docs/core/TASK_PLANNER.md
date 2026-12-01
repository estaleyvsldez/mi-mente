# Task Planner (`planner.py`)

1. **Analiza** los objetivos que entrega el Intent Analyzer.
2. **Divide** cada objetivo en pasos (`PlanStep`).
3. **Identifica dependencias:**
   - una tarea para un proyecto creado en la misma instrucción depende de ese paso;
   - una comprobación de CYBER depende de encontrar la autorización;
   - el informe depende de las comprobaciones.
4. **Prioridad:** el orden en que se expresaron los objetivos.
5. **Orden de ejecución:** topológico estable (`order()`); rechaza ciclos y dependencias inexistentes.
6. **Responsable:** el campo `module` (`core` o `cyber`).
7. **Criterio de éxito:** el campo `success_criteria`; el evaluador lo comprueba con evidencias.
8. **Supervisión y actualización:** `skip_dependents()` marca `SKIPPED` (de forma transitiva) los pasos que dependen de uno fallido, y el Decision Engine registra la actualización del plan.

## Paso

`id`, `title`, `tool`, `params` (pueden ser referencias `{"$from": "s1", "key": "id"}`), `depends_on`, `priority`, `module`, `success_criteria`, `required`, `status`, `attempts`, `result`, `evidence`, `error`, `approval`, `started_at`, `finished_at` y `duration_ms`.

Las referencias se resuelven **al ejecutar**. Si el paso de origen no se completó o falta el dato, el paso falla con un error claro, nunca con un valor inventado.

## Ejemplo

`Crea un proyecto llamado "Gamma" y añade la tarea "T1" al proyecto "Gamma"`

| Paso | Herramienta | Parámetros | Depende de | Criterio |
|---|---|---|---|---|
| s1 | `projects.create` | `{name: "Gamma", slug: "gamma"}` | — | Existe en la BD al releerlo |
| s2 | `tasks.create` | `{project_id: $from s1.id, title: "T1"}` | s1 | Existe en el proyecto al releerla |

Si el proyecto **no** se crea en la misma instrucción, se añade antes un paso `projects.find`.

## Límites actuales

- Los planes salen de reglas (catálogo cerrado de intenciones). Sin un proveedor de modelos no hay planificación abierta de objetivos arbitrarios.
- Una intención sin herramienta (p. ej. un módulo que se registre en el futuro) produce `PlanError` y se pide aclaración: no se improvisa.
