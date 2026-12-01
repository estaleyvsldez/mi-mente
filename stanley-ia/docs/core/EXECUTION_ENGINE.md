# Execution Engine: supervisión, recuperación y evaluación

## Estados

**Misión:** `PENDING`, `PLANNING`, `RUNNING`, `WAITING_APPROVAL`, `COMPLETED`, `FAILED`, `CANCELLED`, más `NEEDS_CLARIFICATION` (final: se pidió una aclaración y no se ejecutó nada).

Transiciones permitidas (`MISSION_TRANSITIONS`; cualquier otra lanza `TransitionError`):

```
PENDING → PLANNING | RUNNING | CANCELLED | FAILED
PLANNING → PENDING | FAILED | CANCELLED | NEEDS_CLARIFICATION
RUNNING → WAITING_APPROVAL | COMPLETED | FAILED | CANCELLED
WAITING_APPROVAL → RUNNING | CANCELLED | FAILED
COMPLETED, FAILED, CANCELLED, NEEDS_CLARIFICATION: finales
```

**Paso:** `PENDING`, `RUNNING`, `WAITING_APPROVAL`, `COMPLETED`, `FAILED`, `CANCELLED`, `SKIPPED`.

## Execution Monitor (`monitor.py`)

Registra en `mission.events`, con fecha:
- cambios de estado de la misión y de cada paso (herramienta, módulo, intento);
- incidentes (error, causa, si es recuperable, propuesta);
- aprobaciones y peticiones de cancelación.

Cada paso guarda `started_at`, `finished_at`, `duration_ms`, `attempts`, `result`, `evidence` y `error`. La misión se guarda **tras cada paso** y al pasar a RUNNING, así que la API refleja el progreso real.

**Cancelación:** `cancel()`.
- Si la misión no se está ejecutando, se cancela en el acto.
- Si se está ejecutando (se comprueba con el cerrojo de la misión, no con el estado guardado), se pide la parada: el paso en curso termina y los siguientes pasan a `CANCELLED`.
- **Corrección hecha en este bloque:** antes, cancelar justo al arrancar podía sobrescribirse con `COMPLETED`.

## Error Recovery (`recovery.py`)

| Error | ¿Recuperable? | Acción |
|---|---|---|
| `TimeoutError` / `ToolTimeout`, `ConnectionError`, BD no disponible | Sí | Reintentar tras una pausa creciente |
| `ToolError`, `ValueError`, `LookupError`, `PermissionError` | No | Fallar con la causa y la propuesta («corregir los datos; reintentar no lo arreglaría») |
| `ModuleUnavailable` | No | «Requiere implementar el módulo» |
| Cualquier otro | No | No se reintenta a ciegas |

**Límites (`RetryPolicy`):**
- 3 intentos por paso;
- pausa 0,1 → 0,2 → 0,4 s (máximo 1 s);
- **120 s por misión**;
- no se reintenta si se pidió cancelar.

Cada reintento y cada parada se registran como decisión. Nunca se modifican archivos para «arreglar» un error.

## Result Evaluator (`evaluator.py`)

Compara el objetivo original, el resultado esperado, el plan ejecutado (estado de cada paso), los criterios de éxito con su evidencia, los errores y los pendientes.

**COMPLETED solo si** todos los pasos obligatorios están completados **y** ninguna verificación es `False`. Una herramienta que responde «ok» pero cuya verificación falla deja la misión en **FAILED** (probado: `test_answer_without_evidence_is_not_success`).

## Límites de recursos

- Instrucción de hasta 2 000 caracteres.
- Tiempo límite por herramienta (como máximo 120 s) y por misión (120 s).
- Como máximo 2 misiones en paralelo y 4 herramientas simultáneas.
- Presupuesto de llamadas a modelos (20 por coordinador), además del presupuesto en USD del Model Router.
