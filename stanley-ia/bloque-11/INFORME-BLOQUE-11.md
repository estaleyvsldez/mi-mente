# Bloque 11 — COMPUTER ENGINE · Informe final

**Versión:** STANLEY 0.10.0 (publicada junto con el Bloque 12 como 0.11.0) · **Fecha:** 2026-12-01 · **Entorno de prueba:** contenedor Ubuntu en la nube (Python 3.12/3.13) y CI de GitHub en Ubuntu y Windows. **No probado todavía en el Dell Latitude 5420.**

Detalle técnico: [docs/computer/COMPUTER_ENGINE.md](../docs/computer/COMPUTER_ENGINE.md) · Demostración: [DEMOSTRACION-BLOQUE-11.md](DEMOSTRACION-BLOQUE-11.md)

## 1. Componentes implementados

| Componente | Estado |
|---|---|
| Computer Controller | ✔ Tareas con objetivo, pasos, herramientas, permisos, estado, resultado, errores y registro; persistencia y recuperación tras reinicio |
| File Manager | ✔ Listar, leer, crear, modificar, mover y borrar en raíces autorizadas; credenciales y datos internos protegidos |
| Terminal Manager | ✔ Sin shell, lista de programas, niveles 1-3, rutas de argumentos validadas, sandbox |
| Process Manager | ✔ Procesos gestionados con registro, salud HTTP local, parada ordenada; sin huérfanos al apagar |
| Application Controller | ✔ Lista cerrada (editor, navegador, explorador, calculadora), nivel 2. **Sin escritorio aquí: no disponible** |
| Screen Analyzer | ✔ Captura en Windows (GDI), Linux y macOS, más análisis básico. **Sin escritorio aquí: no disponible**; captura de Windows no probada en un escritorio real |
| Action Executor | ✔ 12 acciones, cada una por el `ToolGuard` del Security Engine |
| Execution Monitor | ✔ Estado y progreso por paso, tiempo límite por tarea y comando, pausa, cancelación inmediata |
| Error Handler | ✔ Clasificación, reintentos con corrección determinista; sin inventar correcciones de código |

## 2. Archivos

**Nuevos:**

- `src/stanley/computer/`:
  - `engine.py`, `models.py`, `actions.py`, `files.py`, `terminal.py`, `processes.py`;
  - `apps.py`, `screen.py`, `errors.py`, `planner.py`, `integration.py`;
  - `plantillas/inventario/*.tmpl`.
- `src/stanley/backend/migrations/versions/0004_ordenador.py`
- `src/stanley/backend/api/routers/computer.py`
- `src/stanley/backend/ui/ordenador.{html,js,css}`
- Pruebas: `tests/computer/`, `tests/backend/test_computer_api.py`
- Documentación: `docs/computer/COMPUTER_ENGINE.md`

**Modificados:**

- `backend/db/models.py`: 4 tablas.
- `backend/api/app.py`: registro, arranque y parada.
- `backend/api/ui.py` y `middleware.py`: página pública.
- `backend/api/deps.py`: identidad de quien actúa.
- `core/intent.py`, `core/planner.py`, `core/builtin_tools.py` y `core/modules.py`: intención y herramienta `computer.task`.
- `memoria.html` y `misiones.html`: navegación.
- `pyproject.toml`: plantillas como datos del paquete.
- Pruebas de compatibilidad actualizadas: módulo `computer` disponible y revisión de esquema.

## 3. Funcionalidades operativas (comprobadas)

- **Ejemplo del enunciado completo:** «crea una aplicación de gestión de inventario y déjala funcionando».
  - Analiza y planifica (plantilla).
  - Crea la carpeta y el código, comprueba la sintaxis y **ejecuta 9 pruebas reales** en el sandbox.
  - Arranca la aplicación (con otro puerto si el elegido está ocupado) y **verifica la API**.
  - Informa de lo conseguido y la deja **funcionando**: se usó desde un navegador real.
- **Seguridad de las acciones:**
  - lo de bajo riesgo, sin preguntar;
  - borrar, configuraciones críticas, red, escritorio y dependencias no autorizadas, con autorización humana;
  - nivel 3 con `CONFIRMO`; autorizaciones de un solo uso, ligadas y con caducidad;
  - comandos peligrosos rechazados y auditados.
- **Control de la ejecución:**
  - tiempo límite;
  - cancelación que mata el comando en curso;
  - pausa y reanudación;
  - recuperación tras reinicio (las tareas quedan en pausa);
  - procesos detenidos al apagar.
- **Registro de actividad** consultable (API e interfaz), sin secretos.
- **Integración:**
  - Mission Engine: herramienta, agente y tipo de misión «ordenador», con autorización de nivel 2 en la misión;
  - CORE: intención y herramienta; lo destructivo sigue pidiendo aclaración;
  - contrato `ComputerAgent` registrado (`computer: available`).
- **Interfaz `/ordenador`**, integrada en la interfaz existente:
  - estado del equipo y tareas en ejecución;
  - historial, acciones, errores y progreso;
  - pausar, reanudar, cancelar y reintentar;
  - autorizaciones y procesos.

## 4. Pruebas realizadas

| Prueba obligatoria | Dónde | Resultado |
|---|---|---|
| 1 Lectura de archivos | `test_1_read_files`, `test_1b_untrusted_content_is_flagged_not_obeyed` | ✔ |
| 2 Escritura de archivos | `test_2_write_files`, `test_2b_…critical_file_needs_approval` | ✔ |
| 3 Creación de carpetas | `test_3_*` (incluye path traversal y datos internos) | ✔ |
| 4 Comandos permitidos | `test_4_*` (sandbox real; código de salida real) | ✔ |
| 5 Rechazo de comandos peligrosos | `test_5_*` (8 comandos, auditoría, evaluación en ejecución, argumentos) | ✔ |
| 6 Cancelación de procesos | `test_6_*` (cancela un `sleep 60` en < 10 s, procesos gestionados, pausa/reanudación, tiempo límite) | ✔ |
| 7 Manejo de errores | `test_7_*` (diagnóstico, puerto ocupado recuperado, petición sin plan, IA sin responsable) | ✔ |
| 8 Registro de actividades | `test_8_activity_log`, `test_8b_secrets_never_reach_the_log` | ✔ |
| 9 Integración con el Mission Engine | `tests/computer/test_integration.py::test_9*` (misión real con autorización) | ✔ |
| 10 Compatibilidad con bloques anteriores | `test_10_*` (CORE) + suite completa + `test_14` del Bloque 12 | ✔ |

En total, 47 pruebas en `tests/computer/` y 7 de la API.

## 5. Resultados

- **Suite completa:** 606 pruebas, 0 fallos, cobertura 91 %. mypy estricto y ruff limpios.
- **CI de Windows:**
  - En la primera ejecución falló 1 prueba: el archivo de prueba se escribía con `\r\n` (14 bytes en lugar de 13). Era un error de la prueba, no del motor, y se corrigió.
  - El resto de la CI de Windows pasó (526 pruebas), incluidos el sandbox con Job Objects y los procesos.
- **Demostración real** con servidor y navegador: ver [DEMOSTRACION-BLOQUE-11.md](DEMOSTRACION-BLOQUE-11.md).

**Errores encontrados y corregidos durante el bloque** (cada uno con su causa y una prueba que lo cubre):

1. El sustituto de `${…}` alteraba el contenido de los archivos (JavaScript con plantillas). Ahora el contenido es literal.
2. En el espacio de red aislado, 127.0.0.1 estaba apagado y fallaban las pruebas de la app generada. Se añadió un lanzador que enciende `lo`.
3. El resultado no mostraba la URL de la aplicación (se leía una clave equivocada).
4. Las denegaciones en la planificación no quedaban en la auditoría de seguridad.
5. La prueba dependía del fin de línea de Windows.

**CI de GitHub Actions** (`stanley-ci`, ejecución 46648590384, commit `5fb80c5`): **7/7 trabajos en verde**.

| Trabajo | Resultado |
|---|---|
| Ubuntu, Python 3.12 y 3.13 | 604 pasadas, 2 omitidas (las pruebas de red aislada se omiten si el ejecutor no permite `unshare`; en local se ejecutan) |
| Windows, Python 3.12 y 3.13 | 599 pasadas, 7 omitidas (las propias de POSIX) |
| Seguridad (pip-audit + detect-secrets) e instalación | En verde |

Antes de este resultado, dos ejecuciones fallaron:

- **daf9b2c:** la prueba del fin de línea de Windows.
- **8575ffc:** una prueba de tiempo del Bloque 10 en un ejecutor de Windows cargado. Las tareas sí iban en paralelo; ahora la prueba mide el solape real.

Ambas se corrigieron (ver CHANGELOG).

## 6. Limitaciones pendientes

1. **Sin aislamiento real del sistema de archivos** en el sandbox (solo rutas, directorio de trabajo, entorno y recursos). **Sin aislamiento de red en Windows.**
2. **Sin escritorio en este entorno:**
   - aplicaciones y captura de pantalla no se han podido probar de verdad;
   - la captura de Windows (GDI) no se ha probado en un escritorio real;
   - no hay control de la interfaz de aplicaciones abiertas ni comprensión de la pantalla (requiere un modelo de visión).
3. **Planificación por reglas** (catálogo cerrado). Sin proveedor de modelos no se escriben programas nuevos ni se corrigen errores de código automáticamente. Esto se indica en cada tarea; no se simula.
4. La instalación real de dependencias desde PyPI no se ejercita en las pruebas automáticas (sí la política de autorización).
5. **No probado en el Dell.** En Windows, el proceso corre unos instantes antes de asignarse al Job Object.
