# Bloque 9 — STANLEY MEMORY (Advanced Memory Engine) · Informe final

**Versión:** STANLEY 0.8.0 · **Fecha:** 2026-12-01 · **Entorno de prueba:** contenedor Ubuntu 24.04 en la nube, Python 3.12 y 3.13. **No probado todavía en el Dell Latitude 5420.**

## Criterios de finalización

| Criterio | Estado | Evidencia |
|---|---|---|
| El sistema de memoria funciona | ✔ | Motor, API e interfaz probados con el backend real |
| Los cuatro tipos de memoria están implementados | ✔ | Personal, episódica, semántica y de proyectos, con 22 subcategorías |
| Persistencia comprobada | ✔ | Prueba automática (app nueva, misma BD) + demostración con reinicio real del proceso |
| Recuperación contextual | ✔ | `context_for` / `POST /memory/context`, selectiva y con límites |
| Búsqueda semántica | ✔ (vectores locales; ver limitaciones) | Encuentra lo que la búsqueda por palabras exactas no encuentra |
| Integración con STANLEY CORE | ✔ | Pruebas de extremo a extremo y demostración |
| La interfaz funciona | ✔ | Chromium real: buscar, filtrar, detalle, proyecto, contradicciones, crear, eliminar; móvil |
| Las pruebas pasan | ✔ | 380/380 en local; CI en la sección 9 |
| La documentación está actualizada | ✔ | `docs/memory/`, `DATABASE.md`, `README`, `ARCHITECTURE`, `API_DOCUMENTATION`, `CHANGELOG`, docs de CORE y Router |
| Cambios guardados en Git | ✔ | Sección 9 |

## 1. Archivos creados

- **Memoria:**
  - `src/stanley/memory/`: `__init__.py`, `engine.py` (Memory Engine), `analyzer.py` (reglas), `embeddings.py` (vectores locales), `access.py` (permisos), `schemas.py`, `model_bridge.py` (Model Router).
  - `src/stanley/backend/migrations/versions/0002_memoria.py`: tablas e índice FTS5.
- **API e interfaz:**
  - `src/stanley/backend/api/routers/memory.py` (15 endpoints);
  - `src/stanley/backend/api/ui.py`;
  - `src/stanley/backend/ui/memoria.html`, `memoria.css` y `memoria.js` (sección Memoria).
- **Pruebas:** `tests/memory/` (`conftest.py`, `test_engine.py`, `test_offline_router.py`) y `tests/backend/test_memory_api.py`.
- **Documentación:**
  - `docs/memory/MEMORY_ARCHITECTURE.md`, `MEMORY_API.md` y `MEMORY_SECURITY.md`;
  - `bloque-09/DEMOSTRACION-BLOQUE-09.md`, este informe y `bloque-09/capturas/` (7 capturas reales).

## 2. Archivos modificados

| Archivo | Cambio |
|---|---|
| `backend/db/models.py` | Modelos `Memory`, `MemoryLink`, `MemoryHistory` (misma BD) |
| `backend/api/app.py` | Registra el módulo `memory`, su router y la interfaz |
| `backend/api/middleware.py` | `/memoria` y sus archivos estáticos son públicos (sin datos); la API sigue protegida |
| `contracts/__init__.py` | Contrato **aditivo** `MissionMemory`; `MemorySystem` sin cambios |
| `core/context.py` | Recuerdos relevantes en el contexto de cada misión |
| `core/engine.py` | Decisión `memory` en la planificación, avisos de errores anteriores, experiencias guardadas |
| `core/intent.py`, `planner.py`, `builtin_tools.py`, `modules.py`, `response.py` | Intenciones, planes y herramientas `memory.remember/search/project`; avisos en la respuesta |
| `router/engine.py`, `providers/*.py`, `transport.py` | `ModelRouter.embed` y embeddings (compatible con OpenAI, Gemini, Ollama) |
| `pyproject.toml`, `stanley/__init__.py` | Versión 0.8.0; archivos de la interfaz en el paquete |
| Pruebas anteriores (`test_cli_backend`, `test_system`, `test_core_api`) | Esperan el esquema `0002_memoria` y el módulo `memory` disponible (cambio esperado) |
| `README`, `ARCHITECTURE`, `API_DOCUMENTATION`, `DATABASE`, `CHANGELOG`, `docs/core/CORE_ENGINE.md`, `docs/router/PROVIDERS.md` | Documentación |

## 3. Arquitectura implementada

```
Interfaz /memoria ─┐                       ┌─ Analizador por reglas (importancia, tipo, sensible,
API /api/v1/memory ─┼─► Memory Engine ──────┤   inyección, contradicción)
CORE (MissionMemory)┘   │  permisos        ├─ Vectores locales (n-gramas con hashing, sin red)
                        │                  └─ Opcional: Model Router (embeddings, clasificación)
                        ▼
   BD del backend: memories · memory_links · memory_history · memory_fts (FTS5)
                   + projects · tasks · activity_log (reutilizados, no duplicados)
```

Detalle: [docs/memory/MEMORY_ARCHITECTURE.md](../docs/memory/MEMORY_ARCHITECTURE.md).

## 4. Tecnologías utilizadas

- **Sin dependencias nuevas.**
- **Datos:** SQLAlchemy 2.1 y Alembic (migración `0002_memoria`), SQLite con **FTS5** (búsqueda por palabras clave, sin diacríticos).
- **Vectores:** proyección con *hashing* de palabras, pares de palabras y n-gramas de caracteres (biblioteca estándar: `hashlib`, `array`), con similitud del coseno.
- **API:** FastAPI y Pydantic.
- **Interfaz:** HTML, CSS y JavaScript sin frameworks, tema claro y oscuro.
- **Pruebas:** pytest; la interfaz se verificó con Playwright y Chromium.

## 5. Funcionalidades terminadas

- **Las cuatro memorias**, con clasificación automática o manual.
- **Inteligencia** (los 10 puntos del enunciado):
  - importancia y descarte de lo irrelevante; clasificación;
  - duplicados exactos y casi exactos; actualizaciones; relaciones entre conversaciones;
  - recuperación por tarea; contradicciones (resueltas por una persona);
  - prioridad por recencia y confirmación; origen de cada recuerdo.
- **Búsqueda** por palabras clave, semántica (similitud) o híbrida.
- **Contexto selectivo** para misiones (límite de 8 elementos y 4 000 caracteres, configurable).
- **Memoria de proyectos:** estado, tareas pendientes e historial reales, más los recuerdos.
- **CORE:**
  - consulta la memoria, guarda («Recuerda que…»), busca, recupera proyectos;
  - usa el contexto histórico al planificar;
  - guarda sus experiencias;
  - el contexto puede compartirse con agentes autorizados (`share_context`; hoy no hay agentes).
- **Model Router:** embeddings y clasificación opcionales; la memoria básica no depende de ellos.
- **Seguridad:**
  - permisos por actor; secretos rechazados; datos sensibles separados;
  - instrucciones inyectadas marcadas;
  - historial de cambios; borrado real.
- **API** (15 endpoints) e **interfaz**: ver, categorías, buscar, proyectos, revisar, corregir, confirmar, resolver y eliminar los seleccionados.

## 6. Pruebas ejecutadas y resultados

**Suite completa:** 380 pruebas superadas (27 nuevas), cobertura del 93 % (memoria: 93–97 %). mypy estricto (151 archivos) y ruff sin errores.

**Las 11 pruebas obligatorias**, todas contra una base de datos SQLite **real** en disco y sin datos inventados:

| # | Prueba | Dónde | Resultado |
|---|---|---|---|
| 1–2 | Guardar, reiniciar y comprobar que sigue | `test_1_2_memory_survives_closing_and_reopening`, `test_1_2_memory_persists_after_app_restart` + demostración con reinicio real | ✔ 12 recuerdos tras el reinicio |
| 3 | Las cuatro categorías | `test_3_four_categories_are_classified_and_filtered` | ✔ 7 casos clasificados bien |
| 4 | Palabras clave | `test_4_keyword_search` (también sin acentos) | ✔ |
| 5 | Semántica | `test_5_semantic_search_finds_what_keywords_miss`: «configuraciones servidores» no da nada por palabras exactas; «configuraciones de seguridad» encuentra «configurar la seguridad del servidor» | ✔ |
| 6 | Duplicados | `test_6_duplicates_are_detected` (exacto y casi exacto → 1 recuerdo, ×3 confirmaciones) | ✔ |
| 7 | Actualizar | `test_7_updates_contradictions_and_history`: actualización anunciada, contradicción resuelta, corrección manual con antes/después, índice actualizado | ✔ |
| 8 | Contexto de un proyecto | `test_8_project_memory_and_context`, `test_8_project_memory_via_api` | ✔ |
| 9 | Permisos y eliminación | `test_9_permissions_and_deletion`, `test_api_permissions_validation_and_deletion`: IA, CORE y agentes no borran (403); el borrado quita el contenido de la tabla, el índice y el historial | ✔ |
| 10 | Integración con CORE | `test_10_core_uses_memory_end_to_end`: «Recuerda que…» → preferencia personal con origen `user` y misión; búsqueda; experiencia guardada y usada como contexto en la siguiente misión; memoria del proyecto | ✔ |
| 11 | Sin proveedores | `test_11_everything_works_without_providers`: con un modelo de embeddings configurado pero inalcanzable, todo funciona en local y **0** llamadas salen del equipo | ✔ |

**Otras pruebas:**
- secretos e instrucciones inyectadas;
- ingesta que descarta lo trivial;
- agentes autorizados;
- contexto acotado;
- relaciones;
- contrato `MemorySystem`;
- interfaz servida, sin `innerHTML` y sin acceso a otros archivos;
- interfaz pública pero datos con token;
- embeddings vía Router (Ollama simulado **solo en pruebas**; lo sensible no sale);
- clasificación por modelo validada.

**Demostración real:** ver [DEMOSTRACION-BLOQUE-09.md](DEMOSTRACION-BLOQUE-09.md), con la interfaz en Chromium (0 errores de JavaScript, móvil sin desplazamiento horizontal).

## 7. Errores encontrados y corregidos

1. **«Uso 3 monitores» y «Uso 2 monitores» se fusionaban como duplicados:** los números de una cifra se descartaban al vectorizar. Ahora se conservan, y antes de fusionar se comprueba si hay contradicción.
2. **«Ahora prefiero respuestas largas» no sustituía a «Prefiero respuestas cortas»:** la detección solo miraba negaciones y números. Se añadieron los opuestos frecuentes y la actualización anunciada («ahora», «ya no»…).
3. **Umbrales sin calibrar:** se midieron similitudes reales (no relacionados ≈ 0,02; relacionados 0,13–0,6) y se fijaron en relación 0,2 y búsqueda 0,1.
4. **Contexto poco selectivo:** una preferencia ajena a la misión («música clásica») entraba siempre. Ahora solo las instrucciones y restricciones permanentes son fijas; el resto entra por relevancia.
5. **Contraseña en los descartes:** al ingerir «Mi contraseña es 1234», el texto aparecía en la lista de descartes. Ahora los secretos se detectan primero y se omiten.
6. **Detalles de la interfaz y del entorno:**
   - el título repetía el contenido en textos cortos;
   - nombres de método que chocaban con `list` en las anotaciones de tipos;
   - el esquema subió a `0002_memoria`, así que se actualizaron 3 pruebas anteriores.

## 8. Limitaciones pendientes

1. **La búsqueda «semántica» local no es un modelo neuronal.** Usa similitud de subpalabras (raíces, plurales, erratas, palabras compartidas). **No relaciona sinónimos sin raíz común** («coche» y «automóvil»). Para eso está preparada la conexión con un modelo de embeddings vía el Model Router (p. ej. Ollama en el Dell), **no probada con un proveedor real** (no hay ninguno conectado).
2. **Clasificación, contradicciones y detección de sensibles e inyecciones por patrones en español:** pueden fallar con frases inusuales. La interfaz permite corregir y eliminar.
3. **La identidad** (`X-Stanley-Actor`) no está autenticada: falta el inicio de sesión del frontend completo (Bloque 6, sin construir).
4. **Sin cifrado en reposo** (la base de datos local tiene permisos 0600).
5. **No hay agentes:** `share_context` y `authorized_agents` existen y están probados, pero vacíos.
6. **Escala:** la búsqueda por similitud recorre hasta 5 000 recuerdos por consulta. Es suficiente para uso personal; con muchos más haría falta un índice vectorial.
7. **No se puede demostrar aquí un reinicio del ordenador:** se reinició el proceso; los datos están en disco.
8. **Sin probar en el Dell.** Siguen pendientes el diagnóstico real del Bloque 1, las etapas E2–E8 del Bloque 3 y el frontend completo del Bloque 6.

## 9. Estado de Git

Rama `claude/stanley-ia-diagnostico-arquitectura-hxb7ms` (repositorio `estaleyvsldez/mi-mente`).

- **Commit `0642ed8`:** todo el Bloque 9, enviado a GitHub. Los hooks pasaron antes del commit: detect-secrets, ruff, formato y mypy estricto.
- **CI (GitHub Actions `stanley-ci`), ejecución 46569856500:** **7/7 trabajos en verde**.
  - Calidad en Ubuntu y Windows con Python 3.12 y 3.13: 380 pruebas en Ubuntu; 376 + 4 omitidas propias de POSIX en Windows.
  - Seguridad: pip-audit + detect-secrets.
  - Instalación.
- **Árbol de trabajo limpio** después del envío. Este informe con el resultado de la CI va en un commit posterior de solo documentación.

**No se ha empezado el Bloque 10.**
