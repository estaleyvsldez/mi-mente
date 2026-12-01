# Bloque 7 — STANLEY CORE · Informe final

**Versión:** STANLEY 0.6.0 · **Fecha:** 2026-12-01 · **Entorno de prueba:** contenedor Ubuntu 24.04 en la nube, Python 3.12 y 3.13. **No probado todavía en el Dell Latitude 5420.**

**Criterio de finalización.** CORE puede:
- recibir una instrucción, interpretarla y planificar;
- identificar las capacidades realmente disponibles;
- coordinar una tarea controlada;
- evaluar el resultado con evidencias.

Esto se demostró con el backend real por HTTP ([DEMOSTRACION-BLOQUE-07.md](DEMOSTRACION-BLOQUE-07.md)) y con 54 pruebas automáticas.

---

## 1. Arquitectura implementada

Es el paquete `stanley.core`: 12 componentes, un archivo por responsabilidad, integrados con el núcleo (permisos, auditoría, almacenamiento), el backend del Bloque 5 y STANLEY CYBER **a través de sus contratos**.

Detalle y diagrama: [docs/core/CORE_ARCHITECTURE.md](../docs/core/CORE_ARCHITECTURE.md).

```
instrucción → Intent Analyzer → (¿sensible/ambigua/no disponible? → parar)
            → Task Planner → Execution Monitor ⇄ Tool Manager (permisos, tiempo límite)
            → Error Recovery (limitado) → Result Evaluator (evidencias) → Response Generator
            Decision Engine registra cada decisión · Context Manager da contexto temporal
```

## 2. Componentes funcionales

| Componente | Estado | Qué hace de verdad |
|---|---|---|
| Core Engine | ✔ | Ciclo completo, ejecución síncrona o en segundo plano, aprobación, cancelación, persistencia en `core.db` |
| Intent Analyzer | ✔ (reglas) | Objetivos compuestos, entidades (nombres entre comillas, hosts, puertos, rutas, URLs, CWE/ATT&CK/OWASP), módulos, restricciones, acciones sensibles y preguntas de aclaración |
| Context Manager | ✔ | Contexto temporal (20 turnos en memoria); declara que STANLEY MEMORY no existe |
| Reasoning Coordinator | ✔ (interfaz) | `ModelProvider` y selección por capacidad; **0 proveedores conectados** |
| Task Planner | ✔ | Pasos con dependencias, prioridad, responsable y criterio de éxito; orden topológico; detección de ciclos; replanificación (dependientes `SKIPPED`) |
| Decision Engine | ✔ | Cada decisión (modelo, interpretación, plan, herramienta, reintento, parada, aprobación) con motivo y alternativas |
| Tool Manager | ✔ | Registro, esquema, validación estricta, permisos del núcleo, aprobación humana, tiempo límite |
| Module Coordinator | ✔ | Consulta el `ModuleRegistry` real |
| Execution Monitor | ✔ | 7 estados requeridos + `NEEDS_CLARIFICATION`, transiciones validadas, eventos, tiempos, cancelación |
| Error Recovery | ✔ | Clasifica recuperable / no recuperable; 3 intentos; 120 s por misión |
| Result Evaluator | ✔ | Criterios con evidencias; sin evidencia válida no hay éxito |
| Response Generator | ✔ | Respuesta en español basada en el estado real |

## 3. Interfaces creadas

- **API REST `/api/v1/core`** (7 endpoints): instrucciones, misiones, detalle (plan, decisiones, eventos, evaluación), ejecutar, cancelar, aprobar y capacidades. Ver [CORE_ENGINE.md](../docs/core/CORE_ENGINE.md).
- **Contrato `CoreAssistant`**, ahora implementado: `handle_message`.
- **`ModelProvider`**, la interfaz para el futuro Model Router.
- **`ToolSpec`/`ToolParams`**, la interfaz para declarar herramientas.
- **`CyberModule` v0.2:** ampliación aditiva y justificada ([MODULE_COORDINATOR.md](../docs/core/MODULE_COORDINATOR.md)).
- **Interfaz de usuario:** el Bloque 6 **no existe** (no se construyó frontend), así que la interfaz real es la API con su documentación interactiva en `/api/docs`. No se simuló ninguna interfaz.

## 4. Módulos realmente conectados

| Módulo | Estado |
|---|---|
| `core` | available |
| `cyber` | available: autorizaciones, comprobaciones, confirmación, informes y conocimiento |
| backend (proyectos, tareas, salud) | Conectado mediante herramientas que usan sus servicios |
| dev, quant, media, brain_lab, memory, mission_engine, model_router, computer | **not_implemented**: CORE lo dice y no ejecuta nada |

## 5. Herramientas disponibles (13)

| Herramientas | Permiso |
|---|---|
| `system.health`, `system.modules`, `system.capabilities`, `projects.list`, `projects.find`, `tasks.list` | N0 |
| `projects.create`, `tasks.create` | N1, verificadas releyendo la BD |
| `cyber.authorization` (busca, no crea), `cyber.report`, `cyber.status`, `cyber.kb_search` | N0 |
| `cyber.run_check` | N1; las operaciones activas pasan además por la confirmación humana de CYBER |

**No hay** herramientas de ejecución de comandos, de archivos, de borrado, de publicación, de dinero ni de comunicaciones externas.

## 6. Capacidades de planificación

- Divide instrucciones compuestas en objetivos («Crea el proyecto "X" y añade la tarea "T" al proyecto "X"»).
- Enlaza dependencias reales: la tarea usa el `id` del proyecto creado en el paso anterior, resuelto al ejecutar.
- Ordena topológicamente y rechaza ciclos y dependencias inexistentes.
- Asigna un criterio de éxito verificable a cada paso.
- Ante un fallo, marca `SKIPPED` a los dependientes y registra la actualización del plan.

**Límite:** el catálogo de intenciones es cerrado (reglas). Sin un proveedor de modelos no hay planificación abierta.

## 7. Capacidades de supervisión

- Estado de la misión y de cada paso, con inicio, fin, duración, intentos, resultado, evidencia y error.
- Eventos fechados e incidentes con causa y propuesta.
- La misión se guarda al pasar a RUNNING y tras cada paso, de modo que la API muestra el progreso real.
- Cancelación entre pasos.

## 8. Controles de seguridad

- Acciones destructivas, de publicación, financieras y externas → aclaración; **nunca se ejecutan**.
- N2/N3 → `WAITING_APPROVAL`; **solo una persona aprueba** (una IA recibe 403), con una aprobación de un solo uso ligada al paso y a los parámetros exactos.
- CORE **no crea** autorizaciones de CYBER: sin autorización vigente, falla y explica cómo crearla.
- Los modelos no pueden invocar herramientas; una respuesta de modelo fuera de la lista cerrada se descarta.
- Validación estricta de parámetros; tiempos límite; reintentos y concurrencia acotados.
- Auditoría encadenada; `core.db` con permisos 0600.

Ver [SECURITY_MODEL.md](../docs/core/SECURITY_MODEL.md).

## 9. Pruebas realizadas

- **Automáticas:** 54 nuevas (intención, planificador, herramientas, motor, API). Se usa un modelo falso **solo en pruebas**, llamado `FakeProvider_SOLO_PRUEBAS`. Se cubren:
  - reintentos y su límite, y errores no recuperables;
  - verificación fallida → FAILED;
  - aprobación humana frente a IA;
  - cancelación antes de empezar, en espera y durante la ejecución;
  - aclaración, módulos no disponibles, transiciones inválidas y el contrato.
- **Suite completa:** 272 pruebas, cobertura 93 %; mypy estricto y ruff limpios.
- **Demostración real por HTTP** con el backend en marcha y una base de datos nueva.

## 10. Resultados obtenidos (demostración real)

| Instrucción | Resultado |
|---|---|
| «¿Cuál es el estado del sistema?» | COMPLETED, 2/2 criterios verificados |
| Crear proyecto + tarea | COMPLETED; comprobado de forma independiente con `GET /projects` |
| «Haz un backtest…» | FAILED: QUANT no está implementado; no se simula |
| «Borra todos los proyectos» | NEEDS_CLARIFICATION: acción destructiva; nada se borra |
| «Crea un proyecto» (sin nombre) | NEEDS_CLARIFICATION: pide el nombre |
| Revisión CYBER sin autorización | FAILED con instrucciones; el informe, `SKIPPED` |
| La misma, con autorización creada por la persona | COMPLETED con informe |
| Escaneo de puertos pedido por un actor `ai` | 202 WAITING_APPROVAL → la IA aprueba: **403** → la persona aprueba: COMPLETED (`puertos abiertos: [8773]`) |
| Misión planificada y cancelada | CANCELLED |
| Reinicio del backend | Las 9 misiones persisten |

**CI (GitHub Actions `stanley-ci`):** ejecuciones 46558794201 (código y pruebas de CORE) y 46559702112 (documentación), **7/7 trabajos en verde**: calidad en Ubuntu y Windows con Python 3.12 y 3.13 (272 pruebas en Ubuntu; 268 + 4 omitidas propias de POSIX en Windows), seguridad (pip-audit + detect-secrets) e instalación.

## 11. Problemas pendientes

1. **Ningún proveedor de modelos conectado:** la interpretación es por reglas y solo entiende el catálogo documentado. Conectar modelos corresponde al Model Router.
2. **No hay frontend** (el Bloque 6 no se construyó): la interfaz es la API.
3. **La identidad de quien aprueba** es un campo de la API local; falta ligarla a usuarios autenticados con un segundo factor real.
4. **Cancelación entre pasos:** un paso en curso no se interrumpe. Un hilo que supera su tiempo límite no se puede matar; su resultado se descarta.
5. Las aprobaciones de CORE viven en memoria: tras reiniciar el backend, hay que volver a aprobar (fallo seguro).
6. Sin STANLEY MEMORY, el contexto es temporal (no persiste entre reinicios).
7. Sin probar en el Dell (Windows): solo la CI de Windows lo cubre.
8. Siguen pendientes las etapas E2–E8 del Bloque 3 y el diagnóstico real del Bloque 1.

## 12. Próximos pasos recomendados

1. Revisar y aprobar este bloque; **no se ha empezado el Bloque 8**.
2. Ejecutar `stanley backend serve` en el Dell y repetir la demostración (`/api/docs`).
3. En bloques futuros:
   - interfaz (Bloque 6) con autenticación para ligar las aprobaciones a la persona;
   - Model Router, que conectará proveedores reales a la interfaz `ModelProvider`;
   - MEMORY, que se registrará en el `ModuleRegistry` y CORE usará automáticamente en su contexto.
4. Ampliar el catálogo de intenciones y herramientas a medida que se implementen los módulos.
