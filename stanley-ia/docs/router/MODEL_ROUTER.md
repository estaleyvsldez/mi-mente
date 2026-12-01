# STANLEY MODEL ROUTER — Arquitectura

**Versión:** STANLEY 0.7.0 · **Paquete:** `stanley.router` · **API:** `/api/v1/router` · **CLI:** `stanley router …` · **Contrato:** `ModelRouter` (sin cambios)

El router conecta, administra, selecciona y coordina modelos de IA de varios proveedores:
- STANLEY no depende de un único proveedor;
- cada tarea usa el modelo adecuado según capacidad, disponibilidad, velocidad, calidad y costo.

**Estado honesto:** la infraestructura está completa y probada. Hoy hay **0 proveedores realmente conectados**:
- STANLEY no tiene claves configuradas;
- la red de este entorno de desarrollo bloquea los proveedores;
- Ollama no está instalado aquí.

Nada de eso se simula fuera de las pruebas. Ver [PROVIDERS.md](PROVIDERS.md).

```mermaid
flowchart TB
  CORE[STANLEY CORE · Reasoning Coordinator] -->|RouterModelProvider| RE
  API[/api/v1/router · CLI/] --> RE[Routing Engine]
  RE --> CA[Capability Analyzer]
  RE --> SEL[Model Selector]
  SEL --> REG[(Model Registry · router.db)]
  SEL --> HM[Health Monitor]
  SEL --> RL[Rate Limit Manager]
  RE --> CM[Cost Manager]
  CM --> UT[(Token Usage Tracker · router.db)]
  RE --> CTX[Transferencia de contexto]
  RE --> PM[Provider Manager]
  PM --> CFG[Provider Configuration Manager · router.json]
  PM --> AD[Adaptadores: OpenAI-compatible · Anthropic · Gemini · Ollama]
  AD --> NET((APIs oficiales))
  RE --> FB[Fallback Manager]
  RE --> EV[Model Response Evaluator]
  RE --> AU[auditoría del núcleo]
```

## Componentes (un módulo por responsabilidad)

| Componente | Módulo | Responsabilidad |
|---|---|---|
| Model Registry | `registry.py` | Registro central y actualizable: datos del proveedor, del usuario y medidos, con su origen; retirada de modelos descontinuados |
| Provider Manager | `provider_manager.py` | Crea adaptadores solo para proveedores habilitados y con clave |
| Model Selector | `selector.py` | Filtra (con motivo) y puntúa candidatos; estrategias |
| Routing Engine | `engine.py` | Ciclo completo de una petición; contrato `ModelRouter` |
| Fallback Manager | `fallback.py` | Reintentar, cambiar de modelo o parar, con límites |
| Rate Limit Manager | `ratelimit.py` | Límites conocidos, enfriamiento ante 429 o cuota, recuperación automática |
| Token Usage Tracker | `usage.py` | Tokens (informados o estimados), latencia, estado y costo de cada llamada |
| Cost Manager | `costs.py` | Costo real o estimado, presupuestos diario y mensual, ampliación humana |
| Health Monitor | `health.py` | Estado por proveedor, comprobaciones sin tokens, cortacircuitos, historial |
| Capability Analyzer | `capabilities.py` | Perfil de la tarea (capacidades, complejidad, contexto) y encaje de cada modelo |
| Model Response Evaluator | `evaluator.py` | Validez, formato, truncado, código, negativas; comparación entre modelos |
| Provider Configuration Manager | `config.py` | Preferencias del usuario sin tocar código (`router.json`, API) |
| Transferencia de contexto | `context.py` | Paquete de contexto adaptado a cada ventana; continuidad al cambiar de proveedor |
| Adaptadores | `providers/` | Traducción a cada API oficial |
| Transporte | `transport.py` | HTTP con la biblioteca estándar (sin dependencias nuevas) |

## Ciclo de una petición

```
RouteRequest (prompt | messages | packet, task_type, strategy, model?, max_tokens, response spec)
 → validación (Pydantic, tamaños máximos) → ¿contexto sensible o con secretos?
 → Capability Analyzer: capacidades, complejidad, tokens estimados
 → Model Selector: filtros (motivo por cada excluido) + puntuación + estrategia
 → para cada candidato, en orden:
     adaptar contexto a SU ventana → presupuesto (costo máximo) → límites conocidos
     → llamada a la API oficial (tiempo límite)
        éxito: consumo, costo, salud, límites, registro medido → evaluación
               (respuesta incompatible → fallback)
        error: clasificación → Fallback Manager: retry (espera acotada) | switch | stop
 → resultado: modelo, proveedor, motivo, estado, consumo, costo, presupuesto, intentos,
   cambios, errores, selección (incluidos los excluidos con su motivo)
 → auditoría (sin contenido ni claves)
```

## Integración con STANLEY CORE

- `RouterModelProvider` (`core_bridge.py`) implementa `ModelProvider` de CORE.
- Sus `capabilities` son **dinámicas**: solo las de los modelos utilizables en ese momento. Sin ninguno, CORE sigue con reglas deterministas.
- CORE puede pedir por `ModelRequest` (cambio **aditivo** en `strategy`, `model` e `important`):
  - modelo específico, recomendado, más económico compatible, más rápido compatible o de mayor capacidad;
  - estrategia multimodelo.
- Recibe en `ModelResponse.metadata` (también aditivo): el modelo y proveedor, el motivo, el estado, el costo, el presupuesto, los cambios de modelo y los errores.
- Si el router falla, `ReasoningCoordinator.request` devuelve `None` y CORE sigue con reglas. Nunca se inventa una respuesta.

## API (`/api/v1/router`, 15 endpoints)

| Método | Ruta | Uso |
|---|---|---|
| GET | `/status` | Proveedores, modelos utilizables, capacidades, salud, enfriamientos, presupuesto |
| GET | `/providers` | Proveedores compatibles: habilitado, clave configurada (sí/no), salud |
| GET | `/models` · `/models/{proveedor/id}` | Model Registry (`?provider=`, `?eligible=true`) |
| POST | `/models/refresh` | Descubrir modelos (listado oficial, sin consumir tokens) |
| GET | `/health` · `/health/history` | Estado y su historial |
| POST | `/health/check` | Comprobación activa sin tokens |
| GET | `/usage` · `/usage/history` | Consumo por proveedor y modelo (`?day=`, `?month=`) |
| GET | `/budget` | Gastado, límites y restante |
| POST | `/budget/approve` | Ampliar el presupuesto (**403 si lo pide una IA**) |
| GET · PUT | `/config` | Configuración (validada; rechaza claves) |
| POST | `/complete` | Petición enrutada: 200 completada · 202 necesita aprobación · 413 demasiado grande · 503 sin modelo disponible o todos fallaron |

## Documentos

[PROVIDERS](PROVIDERS.md) · [MODEL_REGISTRY](MODEL_REGISTRY.md) · [FALLBACK_SYSTEM](FALLBACK_SYSTEM.md) · [COST_MANAGEMENT](COST_MANAGEMENT.md) · [MODEL_SECURITY](MODEL_SECURITY.md)
