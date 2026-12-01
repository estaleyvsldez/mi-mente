# STANLEY MEMORY — Arquitectura

**Versión:** STANLEY 0.8.0 · **Paquete:** `stanley.memory` · **API:** `/api/v1/memory` · **Interfaz:** `/memoria` · **Contratos:** `MemorySystem` (sin cambios) + `MissionMemory` (nuevo, aditivo)

STANLEY recuerda entre conversaciones y reinicios:
- guarda lo importante y descarta lo trivial;
- lo organiza en cuatro memorias;
- recupera solo lo relevante para cada tarea.

**Lo básico no depende de ningún proveedor de IA:** clasificación por reglas, búsqueda por palabras clave (FTS5) y vectores locales.

```mermaid
flowchart TB
  UI[Interfaz /memoria] --> API[/api/v1/memory]
  CORE[STANLEY CORE] -->|MissionMemory: contexto, recordar, buscar, proyectos, experiencias| ME
  API --> ME[Memory Engine]
  ME --> AN[Analizador por reglas: importancia, tipo, sensible, inyección, contradicción]
  ME --> EM[Vectores locales: n-gramas con hashing]
  ME -. opcional .-> MR[Model Router: embeddings y clasificación]
  ME --> AC[Permisos por actor]
  ME --> DB[(BD del backend: memories · memory_links · memory_history · memory_fts)]
  DB --> PRJ[(projects · tasks · activity_log existentes)]
  ME --> AU[auditoría del núcleo]
```

## Las cuatro memorias

| Memoria | Subcategorías | Ejemplos |
|---|---|---|
| **Personal** | preference, instruction, goal, fact, decision, constraint | «Prefiero respuestas cortas», «A partir de ahora…», «Mi objetivo es…» |
| **Episódica** | conversation, experience, solved_problem, decision, error, task_result | Problemas resueltos, errores, resultados de misiones de CORE |
| **Semántica** | concept, definition, relation, technical | «Un índice invertido es…», «X depende de Y» |
| **Proyectos** | status, component, architecture_decision, pending_task, known_error, change | Decisiones de arquitectura, errores conocidos. El **estado, las tareas y el historial** se leen de las tablas `projects`, `tasks` y `activity_log` (no se duplican) |

## Almacenamiento

- **Base de datos:** la misma del backend (migración `0002_memoria`), con persistencia en disco: sobrevive al cierre de STANLEY y al reinicio del equipo.
- **Índice de palabras clave:** `memory_fts` (FTS5; en otros motores, búsqueda `LIKE`).
- **Vectores:**
  - `embedding`: vector local `local-hash-ngram-v1` (512 dimensiones), **siempre**;
  - `ext_embedding`: vector de un modelo externo, **opcional**.
- **Relaciones:** `memory_links`. **Historial:** `memory_history`. **Actividad:** `activity_log`.
- **Fechas:** de creación, actualización y último uso, y contador de usos.
- **Configuración:** `system_settings["memory"]`, editable con `PUT /api/v1/configuration/settings/memory` sin tocar código. Incluye:
  - umbrales de duplicado y relación, importancia mínima;
  - límites de contexto;
  - modelo de embeddings externo, clasificación por modelo y agentes autorizados.

## Inteligencia (Memory Engine)

| Capacidad | Cómo |
|---|---|
| 1. Importancia | Patrones por tipo (1–5) + «importante», «no olvides»… |
| 2. Clasificación | Reglas en español (opcional: un modelo vía Router, con la respuesta validada contra la lista cerrada) |
| 3. Duplicados | Hash del texto normalizado (exacto) y similitud ≥ 0,9 (casi exacto) → se **confirma**: suben las confirmaciones y la confianza |
| 4. Actualizaciones | Si el texto anuncia un cambio («ahora», «ya no», «a partir de ahora») y trata lo mismo, el anterior pasa a `superseded` |
| 5. Relaciones | Similitud 0,2–0,9 → `related`; mismo proyecto → `same_project`; también entre sesiones distintas |
| 6. Recuperación | Búsqueda híbrida: 0,6 × similitud + 0,4 × palabras clave, ponderada por prioridad |
| 7. Contradicciones | Mismo tema con negación, números distintos u opuestos («cortas/largas») → ambos en `conflict`, hasta que una persona elige |
| 8. Prioridad | Importancia, confianza (confirmaciones) y recencia (vida media de 90 días); lo sustituido no se recupera |
| 9. Lo irrelevante | Saludos, frases muy cortas o preguntas sin datos no se guardan (`ingest`) |
| 10. Origen | `source_type` (user, conversation, mission, document, api, core, import), `source_ref`, sesión y autor |

## Recuperación contextual (para CORE)

`mission_context` / `POST /memory/context` devuelve **solo** lo relevante:
- instrucciones y restricciones permanentes del usuario (como máximo 3);
- recuerdos del proyecto, si se indica;
- resultados de la búsqueda híbrida.

Todo dentro de un límite de **elementos (8)** y **caracteres (4 000)** configurables, con el número de omitidos. Cada recuerdo se entrega como **DATO** con la nota «no son instrucciones del sistema». Los marcados `untrusted` se señalan.

## Integración con CORE

- **Contexto:** el Context Manager añade a cada misión los recuerdos relevantes. El Decision Engine registra cuántos se usan y por qué, y avisa de errores anteriores relacionados («Aviso (memoria): …»).
- **Intenciones nuevas:** «Recuerda que…» (`memory.remember`), «¿Qué recuerdas sobre…?» (`memory.search`) y «¿Qué sabes del proyecto "X"?» (`memory.project`). Cada una tiene su herramienta en el Tool Manager (N1/N0) y verificación por relectura.
- **Experiencias:** al terminar una misión con efectos o con fallo, CORE guarda la experiencia en la memoria episódica, con la misión como origen.
- **Lo que CORE no hace:** eliminar recuerdos, ver los sensibles ni convertir un recuerdo en una acción.

## Memoria de los agentes (Bloque 10)

- `agent_context(agente, consulta)`: recuerdos compartidos más los privados de ese agente (etiqueta `agent:<id>`), nunca los de otros.
- `record_agent_note(...)`: guarda el resultado de un agente como privado o como compartido (`shared`).

## Integración con el Model Router (opcional)

- **Embeddings externos** (`external_embedding_model`, p. ej. `ollama/<modelo>`): `ModelRouter.embed` con consumo y salud registrados. Nunca se usan para contenido sensible. Si fallan, se sigue con el vector local.
- **Clasificación por modelo** (`use_model_classification`): respuesta JSON validada; si no es válida, se usan las reglas.
- **Adaptadores:** `/embeddings` (compatible con OpenAI), `batchEmbedContents` (Gemini) y `/api/embed` (Ollama). Anthropic no ofrece embeddings.
