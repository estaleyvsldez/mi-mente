# COMPUTER ENGINE (Bloque 11)

**Versión:** STANLEY 0.12.0 (política de comandos ampliada para STANLEY DEV) · **Paquete:** `stanley.computer` · **API:** `/api/v1/computer` · **Interfaz:** `/ordenador` · **Contrato:** `ComputerAgent` (`execute(ComputerAction) -> ActionResult`)

El Computer Engine permite a STANLEY trabajar en el ordenador. Puede:

- manejar archivos y carpetas;
- ejecutar comandos controlados;
- gestionar procesos;
- abrir aplicaciones;
- capturar la pantalla (cuando hay escritorio).

**Cada acción pasa por el Security Engine** (Bloque 12): validación, permisos, riesgo, autorización humana, ejecución en el sandbox y auditoría.

## 1. Componentes

| Componente | Archivo | Qué hace de verdad |
|---|---|---|
| Computer Controller | `engine.py` | Tareas (crear, planificar, iniciar, pausar, reanudar, cancelar, reintentar), autorizaciones, persistencia, recuperación tras reinicio |
| Execution Monitor | `engine.py` | Estado y progreso por paso, tiempo límite por tarea y por comando, cancelación inmediata (mata el proceso en curso) |
| File Manager | `files.py` | Listar, leer, crear, modificar, mover y borrar dentro de las raíces autorizadas |
| Terminal Manager | `terminal.py` | Comandos sin shell, política de comandos, rutas de los argumentos validadas, sandbox |
| Process Manager | `processes.py` | Procesos de larga duración: arranque, registro de salida, salud HTTP (solo 127.0.0.1), parada ordenada |
| Application Controller | `apps.py` | Abrir editor, navegador, explorador o calculadora (nivel 2). Sin escritorio → no disponible |
| Screen Analyzer | `screen.py` | Captura (GDI en Windows; grim/scrot/import en Linux; screencapture en macOS) y análisis básico. Sin escritorio → no disponible |
| Action Executor | `actions.py` | Catálogo cerrado de 12 acciones, su nivel de riesgo y su ejecución a través del `ToolGuard` |
| Error Handler | `errors.py` | Clasifica fallos: `timeout`, `port_in_use` y `transient` se reintentan; `needs_model`, `denied` y `fatal` no |
| Planificador | `planner.py` | Reglas: aplicación de inventario, carpeta, leer, listar, ejecutar, borrar, abrir y captura |
| Integración | `integration.py` | Herramienta, agente y tipo de misión «ordenador» del Mission Engine |

## 2. Tareas

Cada tarea guarda (tabla `computer_tasks`):

- identificador y objetivo;
- pasos (acción, parámetros, nivel, estado, intentos, duración, resultado, error);
- herramientas y permisos necesarios;
- estado, resultado real, errores con su diagnóstico y consejo, y límite de tiempo.

Estados de la tarea:

```
pending → (planning) → running ⇄ waiting_approval / paused → completed | failed | cancelled
```

Los pasos pueden usar datos de pasos anteriores con `${nombre}`; por ejemplo, `${port}` o `${created.id}`. Esto **nunca** se aplica al contenido de un archivo.

## 3. Niveles de riesgo y autorización

| Nivel | Qué ocurre | Ejemplos |
|---|---|---|
| 1 | Se ejecuta sin preguntar | Leer, listar, crear archivos y carpetas en el espacio de trabajo, `python script.py`, `python -m pytest`, git local, procesos locales |
| 2 | Espera la **aprobación previa de una persona** | Modificar archivos de configuración importantes o fuera del espacio de trabajo, borrar un archivo, instalar dependencias no autorizadas, comandos con red, abrir aplicaciones, capturar la pantalla |
| 3 | Además exige escribir **`CONFIRMO <acción>`** | Borrar carpetas o archivos importantes, `git push` (envía datos a terceros), desinstalar paquetes |
| Rechazado | Nunca se ejecuta | Formatear discos, `rm -rf /`, apagar, `sudo`, shells, `python -c`, descargar y ejecutar, encadenar órdenes (`;`, `|`, `&&`), programas fuera de la lista |

Reglas de las autorizaciones:

- Son de un solo uso.
- Están ligadas a los parámetros exactos del paso (SHA-256).
- Caducan a las 24 h.
- **Solo una persona** decide. Una IA, un agente, CORE o una cuenta de servicio reciben 403.
- Toda tarea tiene una **persona responsable**. Si la pide una IA, se rechaza.

**Ampliación del Bloque 13 (STANLEY DEV)**, que ejecuta todo a través de este motor:

- **Nivel 1:**
  - compiladores y comprobadores: `tsc`, `javac`, `java`, `g++`, `gcc`, `clang`, `dotnet`, y `node --check`, `node --test` o un archivo `.js`;
  - `npm test` y `npm run`;
  - git local: `init`, `add`, `commit`, `tag`, `branch`, `switch`/`checkout` a una rama nueva, y las órdenes de solo lectura.
- **Nivel 2:**
  - `npm install`;
  - las órdenes de git que **descartan trabajo**: `restore`, `reset`, `checkout -- archivo`, `checkout -f`, `stash drop/pop`, `rebase`, `merge`, `revert`, `cherry-pick`, borrar o renombrar ramas;
  - `pull`, `fetch` y `clone`.
- **Nivel 3:** `git clean`, `git push` y `npm uninstall`.
- **Rechazadas:** `node -e`, `-p` e `-i`, y `npx`.
- `git -c` solo admite claves inocuas (`user.name`, `user.email`, `core.hooksPath`, `init.defaultBranch`, `commit.gpgsign`…). `git -C` y las demás opciones globales se rechazan.
- `terminal.run` acepta `keep_output` (hasta 500 000 caracteres; por defecto 20 000), para que el Debug Engine reciba las trazas completas.
- Los valores de opciones como `-m`, `--message` o `--format` ya no se validan como si fueran rutas.

## 4. Raíces autorizadas y configuración

| Variable | Uso |
|---|---|
| `STANLEY_COMPUTER_ROOTS` | Carpetas adicionales autorizadas, separadas por `os.pathsep` (`;` en Windows, `:` en Linux). Por defecto solo `STANLEY_HOME/workspaces/ordenador` |
| `STANLEY_COMPUTER_PACKAGES` | Dependencias que la persona autoriza de antemano (`requests,flask`). Instalarlas es nivel 1; el resto, nivel 2 |

Nunca se accede a:

- credenciales: `.ssh`, `.gnupg`, `.aws`, `.env`, `id_rsa`…;
- los datos internos de STANLEY: base de datos y auditoría;
- rutas fuera de las raíces.

Los enlaces simbólicos se resuelven antes de la comprobación.

## 5. Ejemplo del enunciado: «crea una aplicación de gestión de inventario y déjala funcionando»

Plantilla `inventario` (12 pasos, todos de nivel 1). Sin modelo de lenguaje: el código es una plantilla revisada (`plantillas/inventario/*.tmpl`, que pasa ruff y mypy estricto).

1. Crear la carpeta del proyecto (nombre libre: `inventario`, `inventario-2`…).
2. Escribir el código:
   - `store.py`: SQLite con parámetros;
   - `app.py`: servidor HTTP de la biblioteca estándar, API JSON y página web;
   - `tests/test_inventario.py`: 9 pruebas `unittest`;
   - `README.md`.
3. Comprobar la sintaxis: `python -m py_compile`.
4. **Ejecutar las pruebas** en el sandbox: `python -m unittest discover -s tests -v`.
5. **Arrancar la aplicación** como proceso gestionado, en un puerto libre. Espera a que `/api/health` responda; si el puerto está ocupado, elige otro y reintenta.
6. **Probar la API de verdad:**
   - crear un producto de prueba (201);
   - consultar el resumen (200);
   - eliminar el producto de prueba (204);
   - cargar la página (200).
7. Resultado: lo realmente verificado, lo no realizado y la URL donde queda funcionando.

**Dependencias:** ninguna externa, así que no hace falta instalar nada.

**Detección y corrección de errores:**

- Se corrige solo lo que tiene una corrección **determinista** (puerto ocupado, error transitorio).
- Si fallan las pruebas o hay un error de código, la tarea falla y lo explica: corregir código exige un modelo y el Model Router no tiene proveedores conectados. **No se inventa una corrección.**

## 6. Integración

- **Mission Engine:**
  - herramienta `computer.task`, de nivel 2 en la misión: una persona autoriza que la misión actúe sobre el ordenador;
  - agente `computer`;
  - tipo de misión `ordenador` (p. ej. «…inventario… déjala funcionando» o «en el ordenador…»).
  - El responsable de la tarea es quien creó la misión.
- **CORE:**
  - intención `computer.task` («En el ordenador: …», «Ejecuta "…"», «Crea la carpeta "…"», «Crea una aplicación de inventario…»);
  - herramienta `computer.task`, que inicia la tarea y no espera.
  - «Borra…» sigue siendo una acción sensible: CORE pide aclaración y no la envía al ordenador.
- **Contrato `ComputerAgent`:** `execute(ComputerAction(nombre, argumentos))` ejecuta una acción con las mismas reglas. Si necesita autorización, devuelve `ok=False` y explica dónde darla.

## 7. API (`/api/v1/computer`)

| Método y ruta | Permiso | Descripción |
|---|---|---|
| `GET /status` | READ | Estado y capacidades reales (sandbox, aplicaciones, pantalla) |
| `GET /actions` | READ | Catálogo de acciones con su esquema |
| `POST /tasks` | EXECUTE | Crear (con `objective` o `steps` explícitos) e iniciar |
| `GET /tasks`, `GET /tasks/{id}` | READ | Listado y detalle |
| `POST /tasks/{id}/start, pause, resume, cancel` | EXECUTE | Control |
| `GET /approvals` | READ | Autorizaciones pendientes |
| `POST /approvals/{id}/approve, reject` | EXECUTE | Decidir (solo una persona; nivel 3 con `confirmation`) |
| `GET /history` | READ | Registro de actividad (filtros `task_id`, `status`) |
| `GET /processes`, `GET /processes/{id}/logs`, `POST /processes/{id}/stop` | READ / EXECUTE | Procesos gestionados |
| `GET /files?path=` | READ | Listar una carpeta autorizada |
| `POST /commands/check` | READ | Evaluar un comando sin ejecutarlo |

## 8. Registro de actividad

Tabla `computer_actions`. Cada entrada guarda:

- acción solicitada y acción ejecutada (el comando o la ruta reales);
- fecha y hora, quién, herramienta y nivel;
- resultado: `ok`, `failed`, `denied`, `approval_required`, `retry`, `cancelled` o `interrupted`;
- errores, duración y amenazas detectadas.

Los secretos se ocultan antes de guardar. Además, cada ejecución queda en la auditoría de seguridad (`tool_executed` / `tool_denied`).

## 9. Pruebas

| Archivo | Pruebas |
|---|---|
| `tests/computer/test_computer.py` | Las 10 obligatorias: lectura, escritura, carpetas, comandos permitidos, rechazo de comandos peligrosos, cancelación, errores, registro, Mission Engine y compatibilidad. También autorizaciones de nivel 2 y 3, reinicio, contrato, inventario completo y concurrencia |
| `tests/computer/test_integration.py` | Mission Engine y CORE reales |
| `tests/backend/test_computer_api.py` | API e interfaz |

## 10. Limitaciones (pendientes, dichas claramente)

1. **Sin aislamiento real del sistema de archivos.**
   - Un script ejecutado puede leer lo que pueda leer el usuario del sistema.
   - Se controlan el directorio de trabajo, las rutas de los argumentos, el entorno (sin secretos) y los recursos.
   - Un aislamiento real requiere contenedores o espacios de nombres de montaje, que no están implementados.
2. **Red:**
   - En Linux, los comandos se ejecutan **sin red exterior** (espacio de nombres propio con solo 127.0.0.1), si el sistema lo permite. Se comprueba al arrancar.
   - En Windows **no hay aislamiento de red**.
   - Los procesos gestionados (servidores) tienen red local para poder comprobar que responden.
3. **Windows:**
   - Límites con Job Objects (memoria, CPU, número de procesos). El proceso se asigna justo después de crearse, así que hay una ventana muy breve sin límites.
   - Comprobado solo en la CI de Windows, no en el Dell.
4. **Pantalla y aplicaciones:**
   - En este entorno (servidor sin escritorio) se declaran no disponibles.
   - La captura GDI de Windows no se ha probado en un escritorio real.
   - **No hay control de la interfaz** de aplicaciones abiertas (pulsar botones o escribir en ventanas).
   - No hay comprensión del contenido de la pantalla: requiere un modelo de visión.
5. **Planificación por reglas:**
   - Sin un proveedor de modelos, una petición fuera del catálogo no se planifica: se pide indicar los pasos.
   - Tampoco se escribe código nuevo ni se corrigen errores de código automáticamente.
6. Las dependencias autorizadas se instalan con `pip` dentro del sandbox con red. La instalación real desde PyPI no se ejercita en las pruebas automáticas; sí la política de autorización.
