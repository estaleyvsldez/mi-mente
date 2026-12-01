# STANLEY CORE — Arquitectura

**Versión:** STANLEY 0.6.0 · **Paquete:** `stanley.core` · **API:** `/api/v1/core` · **Contrato:** `CoreAssistant` (sin cambios)

STANLEY CORE es el cerebro central:
- interpreta instrucciones y planifica;
- decide qué herramienta y qué módulo usar;
- coordina los módulos **realmente registrados**;
- supervisa la ejecución, se recupera de errores con límites y evalúa el resultado con evidencias.

Funciona con **reglas deterministas** y, desde el Bloque 8, puede consultar modelos de IA a través de **STANLEY MODEL ROUTER** ([docs/router](../router/MODEL_ROUTER.md)). El router solo ofrece las capacidades de modelos realmente utilizables. Hoy no hay ninguno conectado (no hay claves), así que CORE sigue con reglas y no simula modelos.

```mermaid
flowchart TB
  U[Persona: API /api/v1/core o CLI] --> E[Core Engine]
  E --> IA[Intent Analyzer]
  IA -. solo si no entiende y hay proveedor .-> RC[Reasoning Coordinator]
  E --> CM[Context Manager]
  E --> DE[Decision Engine]
  E --> TP[Task Planner]
  E --> EM[Execution Monitor]
  EM --> TM[Tool Manager]
  TM --> POL[kernel.PermissionPolicy]
  TM --> T1[herramientas CORE: sistema, CYBER]
  TM --> T2[herramientas backend: proyectos, tareas, salud]
  T1 --> MC[Module Coordinator → ModuleRegistry real]
  MC --> CY[STANLEY CYBER]
  EM --> ER[Error Recovery]
  EM --> RE[Result Evaluator]
  E --> RG[Response Generator]
  E --> ST[(core.db)]
  E --> AU[auditoría del núcleo]
```

## Componentes (un archivo por responsabilidad)

| Componente | Archivo | Responsabilidad |
|---|---|---|
| Core Engine | `engine.py` | Ciclo completo: recibir → interpretar → planificar → ejecutar → evaluar → responder; aprobación, cancelación, persistencia |
| Intent Analyzer | `intent.py` | Objetivos, entidades, módulos, restricciones, resultado esperado, acciones sensibles y aclaraciones |
| Context Manager | `context.py` | Contexto **temporal** por misión: instrucción, conversación, objetivo, estado, resultados, restricciones y memoria (si existiera) |
| Reasoning Coordinator | `reasoning.py` | Interfaz `ModelProvider` y peticiones por capacidad. Proveedor registrado: el Model Router (Bloque 8) |
| Task Planner | `planner.py` | Objetivos → pasos con dependencias, prioridad, responsable y criterio de éxito; orden topológico; actualización ante fallos |
| Decision Engine | `decisions.py` | Decide y **registra** con motivo: modelo, interpretación, plan, herramienta, módulo, aclaración, aprobación, reintento, parada |
| Tool Manager | `tools.py` | Registro, esquema, validación, permisos, aprobación humana y ejecución con tiempo límite |
| Module Coordinator | `modules.py` | Consulta el registro real de módulos; nunca supone que un módulo exista |
| Execution Monitor | `monitor.py` | Estados y transiciones válidas, eventos, tiempos y cancelación |
| Error Recovery | `recovery.py` | Clasifica errores (recuperable o no), propone solución y limita los reintentos |
| Result Evaluator | `evaluator.py` | Objetivo frente a plan, resultados, criterios, errores y pendientes; exige evidencias |
| Response Generator | `response.py` | Respuesta en español basada en el estado real |
| Almacén | `store.py` | Misiones en `STANLEY_HOME/core/core.db` (permisos 0600 en POSIX) |

## Integración con lo existente

| Sistema | Uso por CORE |
|---|---|
| `stanley.kernel` | `PermissionPolicy` (cada herramienta es la acción `core.tool.<id>`), `AuditLog`, `DocumentStore` |
| Backend (Bloque 5) | Servicios de proyectos y tareas, con su transacción y registro de actividad (actor `core:<actor>`); `Database.ping` |
| `stanley.contracts` | Implementa `CoreAssistant.handle_message`; usa `CyberModule` (ampliado a v0.2, ver MODULE_COORDINATOR.md) |
| STANLEY CYBER | Autorizaciones existentes, comprobaciones, confirmación humana de operaciones activas, informes y conocimiento |

## Interfaz de usuario

**No existe frontend:** el Bloque 6 no se construyó. La interfaz real es la API `/api/v1/core`, con documentación interactiva en `/api/docs`. Desde ella se puede:
- enviar instrucciones;
- consultar planes, tareas, estados y resultados;
- detener operaciones;
- aprobar acciones pendientes.

Ver [CORE_ENGINE.md](CORE_ENGINE.md).

## Documentos

[CORE_ENGINE](CORE_ENGINE.md) · [TASK_PLANNER](TASK_PLANNER.md) · [TOOL_MANAGER](TOOL_MANAGER.md) · [MODULE_COORDINATOR](MODULE_COORDINATOR.md) · [EXECUTION_ENGINE](EXECUTION_ENGINE.md) · [SECURITY_MODEL](SECURITY_MODEL.md)
