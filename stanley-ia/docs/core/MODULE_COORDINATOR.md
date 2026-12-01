# Module Coordinator (`modules.py`)

CORE **consulta el registro real** (`ModuleRegistry`) antes de usar cualquier módulo. Si un módulo no está registrado:
- lo comunica (`unsupported` en la intención y en la respuesta);
- **no simula** su ejecución;
- las herramientas que lo necesitan se declaran no disponibles.

## Estado actual (registro real en el backend)

| Módulo | Estado | Uso por CORE |
|---|---|---|
| `core` | **available** | Implementación de `CoreAssistant` |
| `cyber` | **available** | Autorizaciones, comprobaciones, confirmación, informes, conocimiento |
| `dev`, `quant`, `media`, `brain_lab`, `memory`, `mission_engine`, `model_router`, `computer` | `not_implemented` | Se informa al usuario; nada se ejecuta |

## Cambio de contrato: `CyberModule` v0.1 → v0.2 (documentado y justificado)

| | v0.1 (desde el módulo CYBER) | v0.2 (Bloque 7) |
|---|---|---|
| Métodos | `checks()`, `run_check(...)`, `report(run_id)` | Los mismos **sin cambios** + `status()`, `find_authorization(target, operation)`, `confirm(confirmation_id, approved_by)`, `kb_search(query)` |

**Justificación:** sin estos métodos, CORE tendría que saltarse el contrato para respetar el flujo de seguridad de CYBER. En concreto, para:
- usar **autorizaciones existentes** sin crearlas;
- pedir la **confirmación humana** de las operaciones activas;
- consultar el estado y el conocimiento.

Es un cambio **aditivo**: lo ya implementado sigue funcionando. `CyberService` implementa los cuatro métodos (los dos nuevos de verdad: `find_authorization` y `kb_search`).

`CoreAssistant` **no cambia**.

## Comunicación

CORE habla con los módulos **solo a través de sus contratos** (`stanley.contracts`), nunca de su implementación interna. Cuando se implemente otro módulo (p. ej. MEMORY), bastará con:
1. registrarlo (`ModuleRegistry.register`, que verifica el contrato);
2. añadir sus herramientas al Tool Manager y sus reglas de intención y planificación.
