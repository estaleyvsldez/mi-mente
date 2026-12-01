# Bloque 10 — MISSION ENGINE y sistema multiagente · Informe final

**Versión:** STANLEY 0.9.0 · **Fecha:** 2026-12-01 · **Entorno de prueba:** contenedor Ubuntu 24.04 en la nube, Python 3.12 y 3.13. **No probado todavía en el Dell Latitude 5420.**

## Criterios de finalización

| Criterio | Estado | Evidencia |
|---|---|---|
| El Mission Engine funciona | ✔ | Demostración real con el servidor y 28 pruebas |
| El planificador genera planes estructurados | ✔ | Dependencias, criterios, prioridad, agente, resultado esperado, riesgos y recursos |
| Los agentes pueden trabajar | ✔ **con herramientas reales** · ✘ **con modelos** | No hay ningún modelo conectado: esas tareas quedan bloqueadas y se explica |
| El Orchestrator coordina | ✔ | Asignación con motivo, paralelismo, autorizaciones, consolidación, revisión |
| Las tareas se ejecutan | ✔ | En secuencia, en paralelo, con reintentos |
| Hay supervisión | ✔ | Mission Monitor (API e interfaz), historial e intentos |
| Las misiones son persistentes | ✔ | Reinicio del servidor real y caída simulada en pruebas: se recuperan y continúan |
| Los agentes usan el Model Router | ✔ código · ⚠ **solo con proveedor simulado en pruebas** | Hoy no hay proveedor real conectado |
| Los agentes consultan la memoria | ✔ | Memoria compartida y privada por agente, continuidad entre misiones |
| Los permisos funcionan | ✔ | Niveles 1/2/3, explicación previa, 403 a IA, CORE y agentes, caducidad sin respuesta |
| Pruebas aprobadas | ✔ | 408/408 en local; CI en la sección 11 |
| Documentación actualizada | ✔ | `docs/missions/` (3 documentos) y documentos generales |
| Cambios en Git | ✔ | Sección 11 |

## 1. Arquitectura implementada

El paquete `stanley.missions` contiene:
- el **Mission Engine**: persistencia, estados, un coordinador por misión, control, límites, recuperación y monitor;
- el **Planificador**, con plantillas extensibles;
- el **Orchestrator**;
- 6 **agentes** extensibles;
- **herramientas** reales con nivel de autorización y validación;
- un **espacio de trabajo** seguro por misión;
- la **ejecución de agentes**, que integra el Model Router y la memoria;
- el **Review Agent**.

Todo vive en la **base de datos existente** del backend (migración `0003_misiones`, 8 tablas, mismas convenciones). Implementa el contrato `MissionEngine`, sin cambios. Detalle: [docs/missions/MISSION_ENGINE.md](../docs/missions/MISSION_ENGINE.md).

## 2. Archivos creados

- **Paquete `src/stanley/missions/`:** `__init__.py`, `models.py`, `agents.py`, `workspace.py`, `tools.py`, `planner.py`, `review.py`, `runtime.py`, `orchestrator.py`, `store.py` y `engine.py`.
- **Migración:** `src/stanley/backend/migrations/versions/0003_misiones.py`.
- **API:** `src/stanley/backend/api/routers/missions.py`.
- **Interfaz:** `src/stanley/backend/ui/misiones.html`, `misiones.css` y `misiones.js`.
- **Pruebas:**
  - `tests/missions/`: `conftest.py`, `extension.py` (extensión de prueba registrada con la API pública), `test_missions.py`, `test_router_integration.py` y `test_tools_planner.py`;
  - `tests/backend/test_missions_api.py`.
- **Documentación:**
  - `docs/missions/MISSION_ENGINE.md`, `AGENTS_AND_TOOLS.md` y `MISSION_SECURITY.md`;
  - `bloque-10/DEMOSTRACION-BLOQUE-10.md`, este informe y 7 capturas.

## 3. Archivos modificados

| Archivo | Cambio |
|---|---|
| `backend/db/models.py` | 8 modelos nuevos |
| `backend/migrations/env.py` | La autogeneración ignora el índice FTS5 de la memoria (antes intentaba borrarlo) |
| `backend/api/app.py`, `ui.py`, `middleware.py` | Registro del módulo, arranque tras las migraciones, cierre ordenado y ruta `/misiones` |
| `backend/ui/memoria.html`, `memoria.js` | Navegación entre secciones y el «null» del detalle |
| `contracts/__init__.py` | Documentación (contrato sin cambios) |
| `core/intent.py`, `planner.py`, `builtin_tools.py`, `modules.py` | CORE delega misiones (`mission.create` → `missions.create`) |
| `memory/engine.py` | `agent_context` y `record_agent_note` (memoria privada por agente) |
| `router/secrets.py` | **Corrección:** falsos positivos del detector de claves |
| Versión, `README`, `ARCHITECTURE`, `API_DOCUMENTATION`, `DATABASE`, `CHANGELOG`, docs de CORE y Memoria | Documentación |
| 3 pruebas anteriores | Esperan el esquema `0003_misiones` y el módulo `mission_engine` disponible (cambio esperado) |

## 4. Agentes implementados

| Agente | Herramientas reales hoy | Con un modelo (cuando haya uno conectado) |
|---|---|---|
| **Research** | Memoria, búsqueda en documentos, lectura | Síntesis y comparación de fuentes |
| **Programming** | Inventario, ast + ruff, pytest (nivel 2), scripts (nivel 2), crear o modificar archivos | Requisitos, arquitectura, código |
| **Trading** | Estadística de CSV, backtest SMA educativo | Interpretación y riesgos (nunca dinero real) |
| **Media** | Análisis de textos o guiones | Estrategia de contenido y monetización (nunca publica) |
| **Security** | Análisis de seguridad con CWE, revisión de código | Explicar y priorizar hallazgos |
| **Review** | Criterios de aceptación, evidencias SHA-256, contradicciones | (Opcional) crítica adicional |

**Extensibles** sin tocar el sistema: `register_agent`, `register_tool` y `register_template`. Las pruebas añaden así un agente de prueba y uno de limpieza.

## 5. Funcionalidades terminadas

- **Misiones:** ID, nombre, descripción, objetivo, resultado esperado, estado, prioridad, fecha, tareas, agentes, historial, resultados, errores y consumo (tokens, coste, tiempo, modelos).
- **Planificación:**
  - complejidad, riesgos con nivel, recursos estimados;
  - subtareas con dependencias, criterios de aceptación, agente, prioridad, estado y resultado esperado;
  - paralelismo de las tareas independientes.
- **Orchestrator:**
  - asigna solo los agentes necesarios (las misiones sencillas no llevan revisión) y explica cada asignación;
  - detecta contradicciones y solicita la revisión;
  - consolida el resultado y el informe final.
- **Ejecución:**
  - en secuencia y en paralelo;
  - pausar, reanudar, cancelar (detiene los procesos);
  - reintentos automáticos limitados y manuales;
  - errores registrados;
  - recuperación tras reinicio o caída y continuación;
  - límites de tiempo, tokens, intentos, paralelismo y tareas;
  - detección de tareas bloqueadas y reorganización: dependientes bloqueados u omitidos; el informe y la revisión consolidan con lo que haya.
- **Autonomía y seguridad:**
  - tres niveles, con explicación previa;
  - solo personas autorizan; nivel 3 con confirmación escrita;
  - el silencio no es consentimiento (caducidad);
  - acciones prohibidas registradas y nunca ejecutadas;
  - acceso a archivos restringido.
- **Supervisión:** Mission Monitor e historial completo.
- **Interfaz `/misiones`:**
  - crear misiones y ver el plan antes de crearlas;
  - plan, agentes, progreso, resultados e historial;
  - pausar, reanudar, cancelar, reintentar y autorizar;
  - vista de agentes y monitor.

## 6. Integraciones realizadas

| Con | Qué | Verificación |
|---|---|---|
| **CORE** (B7) | «Crea una misión para…» → contrato `MissionEngine` | Prueba con el backend real y demostración |
| **Model Router** (B8) | Modelo por agente, tipo de tarea y complejidad; modelo fijo opcional; fallback; presupuesto de tokens | Sin proveedores: bloqueo honesto (real). Con proveedor **simulado solo en pruebas**: modelo usado, tokens, cambio de proveedor ante cuota agotada, espera de cuota respetada, modelo fijo |
| **STANLEY MEMORY** (B9) | Contexto compartido y privado por agente; experiencia de la misión y notas privadas; continuidad | Pruebas y demostración (las misiones siguientes encuentran las anteriores) |
| **Base de datos** (B5) | Misma BD, Alembic, `activity_log`, auditoría encadenada | Pruebas de migración y reinicio |

## 7. Pruebas ejecutadas

Las 15 obligatorias, con base de datos SQLite real, archivos reales y herramientas reales:

| # | Prueba | Dónde |
|---|---|---|
| 1 | Misión sencilla (1 tarea, sin revisión) | `test_01_simple_mission` |
| 2–4 | Misión compleja, subtareas con dependencias, 4 agentes con motivo | `test_02_03_04_…` + API |
| 5–6 | Secuencial (orden por tiempos) y paralela (solape medido; < 1,5 s frente a > 1,6 s en serie) | `test_05_sequential_and_06_parallel` |
| 7 | Tarea fallida (CSV sin números) | `test_07_failed_task_and_08_manual_retry` |
| 8 | Reintento manual (tras corregir el CSV) y automático limitado (2 de 3 intentos; nunca más de 3) | ídem + `test_08_automatic_retry_is_bounded` |
| 9 | Pausar y reanudar sin repetir trabajo | `test_09_pause_and_resume` (+ API) |
| 10 | Reinicio de la aplicación (backend completo) y caída brusca: recuperación y continuación; `auto_resume` | `test_10_…` (3 pruebas) |
| 11 | Model Router: bloqueo honesto sin proveedores (real) e integración con proveedor **simulado solo en pruebas** | `test_11_…` (2 pruebas) |
| 12 | Memoria: recuerdo usado, experiencia guardada, privacidad entre agentes | `test_12_memory_is_used_and_kept` |
| 13 | Permisos: nivel 2 explicado, 403 a IA, CORE y agentes, rechazo; nivel 3 con confirmación; caducidad; acciones prohibidas; `.env` | `test_13_…` (3 pruebas) + API |
| 14 | Límites: duración, tokens, número de tareas | `test_14_limits` |
| 15 | Review Agent: aprueba con evidencias; detecta un informe manipulado y contradicciones | `test_15_…` |

**Además:**
- cada herramienta sobre archivos reales (incluido el análisis de seguridad con 7 CWE);
- las plantillas restantes y la validación de planes;
- el contrato `MissionEngine`;
- la API completa, la interfaz servida y la delegación desde CORE.

## 8. Resultados de las pruebas

- **Suite completa:** 408 superadas (28 nuevas), cobertura del 92 %; mypy estricto (164 archivos) y ruff sin errores.
- **Demostración real** (ver [DEMOSTRACION-BLOQUE-10.md](DEMOSTRACION-BLOQUE-10.md)):
  - auditoría del proyecto de demostración: 2 hallazgos altos (clave `sk-…`, `shell=True`); pytest **solo tras autorizar** (la IA recibió 403), «1 passed»; revisión aprobada;
  - auditoría del propio Mission Engine: 0 errores, 0 avisos de ruff, 0 hallazgos (tras la corrección), revisión aprobada;
  - datos de trading: estadística y backtest en paralelo, informe, revisión aprobada;
  - YouTube + publicar: publicar se bloquea con explicación; la estrategia, sin modelo, también; el informe se genera; la revisión señala lo que falta → **PARTIAL**;
  - CORE crea una misión;
  - reinicio del servidor a mitad de misión: recuperada en pausa, reanudada y completada sin repetir trabajo.
- **Interfaz en Chromium:** autorizar desde la interfaz completa la misión; plan de 11 tareas; móvil sin desplazamiento horizontal; 0 errores de JavaScript.

## 9. Errores encontrados y corregidos

1. **Bucle activo del coordinador:** con tareas pendientes de otra que esperaba autorización, giraba sin fin. Ahora la misión pasa a `WAITING_APPROVAL`.
2. **Autorización consumida y vuelta a pedir:** tras autorizar, la tarea volvía a pedir permiso en la misma vuelta.
3. **Informe y revisión bloqueados sin modelo:** ahora consolidan y verifican con lo que haya. Al reintentar se rehacen para no quedar desactualizados.
4. **ruff en proyectos grandes:** el JSON se recortaba antes de interpretarlo. Además se respeta la configuración del proyecto (`--isolated` daba avisos irrelevantes).
5. **El análisis de seguridad copiaba la contraseña** en el texto del hallazgo. Ahora se oculta.
6. **Detector de claves del Bloque 8** (encontrado por el Security Agent al auditar STANLEY): `sk_`/`sk-` coincidía dentro de palabras como `task_completed`.
7. **Alembic** intentaba borrar las tablas internas del índice FTS5 al autogenerar.
8. **Agentes registrados tras el arranque** no existían en la BD (clave foránea).
9. **`auto_resume`** no recogía las misiones pausadas por un cierre ordenado.
10. **«Busca en la memoria…»** usaba la plantilla de investigación completa (agentes de más). Ahora es una tarea sencilla.
11. **Interfaz:** «null» visible (también en Memoria) y etiqueta «completada» en agentes disponibles.
12. **Acentos rotos en Windows** (encontrado por la CI de Windows): la salida de pytest y de los scripts llegaba en cp1252. Los procesos de los agentes usan ahora UTF-8 (`PYTHONUTF8`). Esto afectaba directamente al Dell.
13. **Nombres que chocaban** al registrar el router de la API; esquema actualizado en 3 pruebas anteriores.

## 10. Limitaciones pendientes

1. **No hay ningún modelo de IA conectado.** Las tareas de razonamiento y generación (requisitos, arquitectura, código nuevo, estrategias, síntesis) quedan bloqueadas. Por eso una misión «Desarrolla una aplicación de trading» se planifica (11 tareas) pero **no se puede completar** hoy. La integración con el Router solo está verificada con un proveedor simulado en pruebas.
2. **Sin búsqueda web:** no hay herramienta ni red. El Research Agent investiga en la memoria y en documentos locales.
3. **Sin aislamiento:** `tests.run` y `scripts.run` ejecutan código en el equipo con entorno mínimo y tiempo límite, pero sin aislamiento de red ni de sistema de archivos. Por eso son de nivel 2.
4. **Identidad sin autenticar:** quien autoriza se indica con `X-Stanley-Actor`. Falta el inicio de sesión del frontend completo (Bloque 6).
5. **Cancelación:** no interrumpe una herramienta de Python ya en marcha (sí los procesos externos).
6. **El backtest es educativo:** sin costes, deslizamiento ni datos de mercado en vivo. No existe ninguna herramienta de trading real, a propósito.
7. **Planificación por plantillas:** los objetivos que no encajan acaban en una tarea sencilla. La planificación abierta con modelo existe pero necesita un proveedor.
8. **Pendientes de bloques anteriores:**
   - sin probar en el Dell;
   - el diagnóstico real del Bloque 1, las etapas E2–E8 del Bloque 3 y el frontend completo del Bloque 6.

## 11. Estado de Git

Rama `claude/stanley-ia-diagnostico-arquitectura-hxb7ms` (repositorio `estaleyvsldez/mi-mente`).

- **Commit `133e653`:** todo el Bloque 10. La CI (ejecución 46602335734) encontró un fallo **solo en Windows**: acentos rotos en la salida de los procesos (punto 12 de la sección 9).
- **Commit `c3d2577`:** la corrección. La CI (ejecución 46603351752) quedó **7/7 en verde**:
  - Ubuntu y Windows con Python 3.12 y 3.13: 408 pruebas en Ubuntu; 404 + 4 omitidas propias de POSIX en Windows;
  - seguridad (pip-audit + detect-secrets) e instalación.
- Los hooks pasaron antes de cada commit: detect-secrets, ruff, formato y mypy estricto.
- Este informe con el estado de Git va en un commit posterior de solo documentación.

**No se ha empezado el Bloque 11.**
