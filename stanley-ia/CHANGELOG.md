# Registro de cambios

## [Sin publicar] — Usar STANLEY desde el móvil

### Añadido
- **GitHub Codespaces** (`.devcontainer`): al crearlo se instala todo, ffmpeg incluido, y la app arranca sola. El puerto 8765 se abre en un enlace privado de la cuenta de GitHub (§5 bis de INSTALLATION).

### Corregido
- **Interfaz en el móvil.** La barra de secciones no podía partirse en varias líneas y medía ~660 px: el teléfono encogía toda la página, los botones quedaban diminutos y las pestañas del final quedaban fuera de la pantalla.
  - Ahora secciones y pestañas pasan a varias filas, los formularios no superan el ancho disponible y los selectores largos (conjunto de datos, proyecto, tipo de análisis) se ajustan a la pantalla.
  - Comprobado en un iPhone simulado: las 8 páginas y sus 46 pestañas caben en 390 px, también con datos reales. En el PC se ve igual que antes.
  - Prueba: `tests/backend/test_ui_mobile.py`.

## [0.14.1] — 2026-12-02 · QUANT: datos reales de Yahoo Finance y Dukascopy

Pendiente del Bloque 14, hecho con la autorización del usuario para acceder a esos hosts.

### Añadido
- **`stanley.quant.feeds`:** descarga real por red, validada igual que un archivo importado:
  - **Yahoo Finance** (barras 1m-1h y 1d, retrasadas): descarta la barra en formación y las barras vacías de la fuente, con su motivo; muestra los errores de Yahoo tal cual;
  - **Dukascopy** (ticks FX históricos): decodifica los `.bi5`; escala verificada con datos reales (EURUSD contrastado con Yahoo; USDJPY); advierte de que son cotizaciones, no operaciones.
- **API:** `POST /api/v1/quant/data/fetch` (WRITE; solo personas). 409 si los datos ya están; 502 si el proveedor no responde.
- **Interfaz:** formulario «Descargar datos reales de un proveedor» en Market Data.
- **Pruebas:** 16 sin red (respuestas reales grabadas en `tests/quant/fixtures/`) + 1 en vivo opcional (`STANLEY_LIVE_NET=1`) + 1 de la API.
- **Demostración real:** `bloque-14/demo14-datos-reales.py` (servidor y Chromium reales, descargas reales).

### Cambiado
- Catálogo: Yahoo Finance y Dukascopy pasan de «pendiente» a «operativo».
- `/quant/status`: los datos son «históricos o retrasados» (antes «históricos»).

### Corregido durante el trabajo
- **Escala de Dukascopy:** cualquier símbolo de 6 letras se trataba como divisa; «XAUUSD» (oro) habría salido 100 veces más barato. Ahora solo los pares de dos monedas ISO; el resto exige `price_scale`.
- **Duplicados:** la huella se calculaba sobre la respuesta de Yahoo, que cambia su cabecera en cada llamada; la misma descarga se guardaba dos veces (visto en la demostración real). Ahora es la huella de los datos validados.
- **Interfaz (también afectaba a la importación de CSV del Bloque 14):** la tabla de conjuntos no se actualizaba tras importar o descargar.
- **Versión del código de QUANT (Bloque 14, detectado por la CI de Windows):**
  - la huella dependía de los finales de línea (Git extrae con CRLF en Windows), así que el mismo código tenía otra versión en cada sistema y la reproducibilidad se rompía;
  - en Windows salió «744137707489», solo cifras, que el detector de datos personales tomó por un teléfono; la memoria del backtest quedó oculta;
  - ahora los finales de línea se normalizan y la huella tiene 16 caracteres (siempre reconocida como identificador). Prueba de regresión.

## [0.14.0] — 2026-12-02 · Bloque 15: STANLEY MEDIA

### Añadido
- **`stanley.media`**, estudio multimedia. Detalle en [docs/media/MEDIA_ENGINE.md](docs/media/MEDIA_ENGINE.md).
  - **Content Planner:** proyectos (objetivos, audiencias, categorías, plataformas, frecuencia, idioma, glosario), campañas, piezas con los 10 estados y sus transiciones, historial y calendario con huecos según la frecuencia. «Publicado» solo con evidencia.
  - **Research:** fuentes, afirmaciones clasificadas (un hecho exige fuente; verificación humana), informes con sus huecos, preguntas reales del público y competidores con datos aportados.
  - **Script Engine:** 10 formatos y 7 tonos, estructura completa, presupuesto de palabras que avisa de lo que falta, hook de dato solo con hechos verificados y ritmo calibrado con la narración real.
  - **Producción real con ffmpeg a través del COMPUTER ENGINE:**
    - 12 operaciones sobre recursos;
    - narración local con flite (voces en inglés);
    - subtítulos (SRT/VTT, sincronización con la narración y sus silencios, edición por versiones);
    - edición no destructiva con línea de tiempo versionada, transiciones, textos, superposiciones, música con licencia obligatoria, subtítulos integrados y vista previa;
    - miniaturas compuestas con comprobación de contraste;
    - reutilización en clips verticales y carruseles.
  - **Asset Manager:**
    - validación por firma y ffprobe;
    - originales en solo lectura con SHA-256;
    - derivados con linaje y versión;
    - derechos (licencia, titular, atribución, consentimiento);
    - importación de archivos grandes por ruta autorizada;
    - ocultar con confirmación sin borrar el archivo.
  - **SEO**, **Brand Identity** (contraste WCAG, fuentes instaladas), **Multilingual** (adaptación cultural, glosario, legibilidad), **Social Media** (paquetes y carpeta exportada; publicación por API declarada no disponible), **Analytics** (exportaciones de YouTube Studio) y **Monetization** (por divisa, requisitos marcados como no verificados en línea).
  - **Media Memory** sobre MEMORY. Proveedores externos con contrato y estado real: todos pendientes, salvo flite.
- **Migración `0008_media`**, aditiva: 16 tablas `media_*`.
- **API** `/api/v1/media` (64 endpoints) y módulo de permisos `media` (ADMIN para ocultar recursos).
- **Interfaz** `/media` con 12 secciones, enlazada desde todas las páginas.
- **CORE:** `media.request` deja de ser «no implementado»: responde con el estado real del estudio (contrato aditivo `MediaStudio`). Publicar en redes sigue siendo una acción sensible que pide aclaración.
- **CI:** instala ffmpeg en Ubuntu y Windows para ejecutar las pruebas de procesamiento real.

### Cambiado
- **Política de comandos (Bloque 12):** validador de `ffmpeg`/`ffprobe`. Solo rutas relativas; sin URL, protocolos, demuxer concat, filtros que leen archivos ni opciones que escriben fuera de control.
- **COMPUTER ENGINE (Bloque 11), `terminal.run`:** límites opcionales `cpu_s`, `memory_mb` y `file_mb` con máximos. Sin indicarlos, los mismos de antes.
- **Pruebas existentes:** `media` disponible y cabeza `0008_media`. El ejemplo de módulo sin implementar es ahora `brain_lab`.

### Corregido durante el bloque
- **Política:**
  - «s.srt:force_style» se tomaba por el protocolo `srt:`, porque los protocolos de red solo se reconocían por su nombre (ahora por `esquema://`);
  - un archivo llamado `movie.mp4` se rechazaba como el filtro `movie`.
- **Formatos:** un SVG o un PDF con extensión de texto se aceptaba como «texto».
- **Biblioteca:** los nombres guardados conservaban espacios, que complicaban los filtros de ffmpeg.
- **SEO:** un capítulo posterior al final del vídeo se informaba como «capítulo corto».
- **Memoria:** el parámetro del texto chocaba con la referencia `content`.
- **Interfaz:**
  - no se podía elegir el dato verificado del hook;
  - el hook de promesa pasaba el título a minúsculas (rompía los nombres propios);
  - el editor JSON de la línea de tiempo salía estrecho.
- **Portabilidad:** el texto y los subtítulos dependían de fontconfig, que no existe en Windows. Ahora se copia una fuente real a la carpeta del proyecto y se usa con ruta relativa.
- **Sandbox:** los renders con muchas entradas agotaban el límite de memoria (búferes por hilo de ffmpeg). Ahora los hilos están acotados y los trabajos pesados tienen 4 GB (`HEAVY_LIMITS`).

### Corregido en bloques anteriores (errores intermitentes detectados por la CI de este bloque)
- **COMPUTER ENGINE (Bloque 11), carrera en `get`/`wait`:**
  - `get` leía el estado de la tarea y después si seguía en ejecución;
  - si el hilo terminaba entre las dos lecturas, `wait` devolvía «running» sin ejecución en curso, y quien esperaba (una aprobación, MEDIA, DEV) seguía con un estado que no era el final;
  - ahora «running» se lee primero. Hay una prueba de regresión determinista.
- **MEMORY (Bloque 6), falsos datos personales:**
  - un hash de commit corto con una racha de cifras («8a7207969211») se tomaba por un teléfono;
  - la memoria quedaba marcada como sensible y oculta para DEV: ocurría en ~1,6 % de los commits;
  - ahora una palabra hexadecimal de 7 a 15 caracteres con alguna letra es un identificador, y DEV guarda el hash completo;
  - los teléfonos, DNI y correos se siguen detectando (prueba).

## [0.13.0] — 2026-12-01 · Bloque 14: STANLEY QUANT

### Añadido
- **`stanley.quant`**, laboratorio cuantitativo (Python puro, sin numpy/pandas). Detalle en [docs/quant/QUANT_ENGINE.md](docs/quant/QUANT_ENGINE.md).
  - **Market Data Engine:**
    - importación de CSV de barras, ticks, opciones y calendario macro;
    - formatos NinjaTrader, MetaTrader y con cabecera;
    - zona de la fuente → UTC; validación e informe de calidad;
    - procedencia con SHA-256; frescura limitada a `historical`/`delayed`.
  - **Proveedores:** catálogo honesto (archivo operativo; Yahoo, Dukascopy, NinjaTrader, IBKR, nivel 2 y FRED pendientes).
  - **Indicadores verificables:** SMA, EMA, RSI, MACD, ATR, Bollinger, VWAP, VWAP anclado, Volume Profile (POC/VA/HVN/LVN) y lenguaje seguro de expresiones para indicadores y reglas.
  - **Análisis de mercado:** tendencia, estructura (BOS/CHoCH sin look-ahead), volatilidad, momentum, rango, liquidez, correlaciones, sesiones y multitemporal.
  - **Order flow** con el origen de cada clasificación, **opciones** (BSM, griegas, IV, cadena sin inferir dirección) y **macro** (fuente obligatoria, reacción frente a una línea base).
  - **Estrategias:**
    - backtest con costes, latencia, stop y objetivo, y peor caso en barras ambiguas;
    - entrenamiento/validación y comprobación empírica de look-ahead;
    - walk-forward con avisos de sobreoptimización;
    - Research Lab en 9 pasos.
  - **Trading Journal** con patrones de comportamiento, **alertas** con evidencia, **gestión del riesgo** con límites que bloquean y **ejecución simulada** (el modo real responde 403).
  - **Quant Memory** sobre MEMORY e **investigador IA** vía el MODEL ROUTER, con verificación de cada cifra.
- **Migración `0007_quant`**, aditiva: 14 tablas `quant_*`.
- **API** `/api/v1/quant` (47 endpoints) y módulo de permisos `quant`:
  - READ para consultar y calcular;
  - WRITE para importar y guardar;
  - EXECUTE para backtests, estudios y órdenes simuladas;
  - ADMIN para los límites de riesgo.
- **Interfaz** `/quant` con 12 secciones, enlazada desde todas las páginas.
- **CORE:** «haz un backtest…» → herramienta `quant.request` (contrato aditivo `QuantLab`), que responde con el estado real del laboratorio.

### Cambiado
- **MEMORY (Bloque 9):** el analizador marcaba como *sensibles* los recuerdos que contenían un UUID o una huella SHA-256, porque los confundía con teléfonos. Ahora se ignoran los identificadores antes de buscar datos personales; teléfonos, correos y deudas se siguen detectando.
- **Pruebas existentes** (`test_core_api`, `test_tools_planner`, `test_system`, `test_cli_backend`): `quant` pasa a estar disponible y la revisión de cabeza es `0007_quant`. Los ejemplos de «módulo no implementado» usan ahora `media`.

### Corregido durante el bloque (detectado por la demostración real y las pruebas)
- **Tendencia:** la regresión del precio contra el tiempo daba tendencias «significativas» espurias en paseos aleatorios. Ahora es una prueba t sobre la deriva de los rendimientos (~4 % de falsos positivos con α = 5 %).
- **Datos sintéticos:** tenían tramos de tendencia por defecto, y un cruce de EMAs «ganaba» con Sharpe 10. Ahora son un paseo aleatorio puro; las tendencias son opcionales.
- **IC 95 % de los estudios:** era un bootstrap percentil que excluía el 0 en el 22 % de los paseos aleatorios. Ahora es la t de Student (5,3 %).
- **Verificación de cifras de la IA:** «47,0 %» se daba por verificado frente a 0,43. La tolerancia no escalaba al convertir porcentajes.
- **Resumen automático:** rellenaba con 0 los datos que faltaban (tasa de acierto, drawdown). Ahora pone «n/d».
- **Importación:**
  - se rechazaba una única columna `time`/`date` con fecha completa;
  - el formato MetaTrader sin cabecera se confundía con una cabecera;
  - una fuente con solo espacios devolvía 500 en vez de 422.
- **Alertas:** la evaluación no devolvía las entregas por canal, y el contador de no leídas no se podía vaciar (nuevo `POST /alerts/read`).
- **Backtest:** las señales sin tamaño suficiente bloqueaban las siguientes. También se añadió un aviso cuando Sharpe/Sortino se basan en menos de 30 días.
- **Arranque:** el proyecto de memoria «stanley-quant» se creaba al iniciar el servidor y aparecía en la lista de proyectos del usuario. Ahora se crea al guardar el primer recuerdo.

## [0.12.0] — 2026-12-01 · Bloque 13: STANLEY DEV

### Añadido
- **`stanley.dev`**, motor de ingeniería de software:
  - **Requirements Analyzer:** reglas y arquetipos; con modelo, JSON validado.
  - **Software Architect:** stack según las necesidades y las herramientas instaladas, ADR y diagramas.
  - **Project Planner:** 7 estados, reanudable.
  - **Code Engine:** análisis multilenguaje y renombrado validado.
  - **Generador de aplicaciones web de datos:** backend, BD, interfaz, pruebas y documentación.
  - **Test Engine:** unitarias, integración, E2E, rendimiento, regresión, compilación, lint y tipos, según las herramientas instaladas.
  - **Debug Engine:** los 8 pasos, con reversión si la corrección no resuelve o causa regresiones.
  - **Code Review Engine:** explica por qué y no modifica.
  - **Git:** checkpoints, diffs y recuperación sin pérdidas.
  - **Project Memory** sobre MEMORY y **multimodelo** sobre el MODEL ROUTER.
  - **Registro extensible** de tipos de proyecto y generadores.
- **`DevEngine`:**
  - pipeline `analyze → … → deliver` con pausas: preguntas, aprobación del diseño, conflicto con archivos del usuario, autorizaciones y tipos sin generador;
  - reanudación tras un reinicio;
  - implementa `DevService` y el contrato aditivo `DevProjects`.
- **Migración `0006_desarrollo`**, aditiva: tablas `dev_projects`, `dev_tasks`, `dev_runs` y `dev_issues`.
- **API** `/api/v1/dev` (23 endpoints) y módulo de permisos `dev`.
- **Interfaz** `/desarrollo`, enlazada desde todas las páginas: proyectos, decisiones, diseño, tareas, explorador y editor, pruebas, errores, revisión, versiones, terminal y memoria.
- **CORE:** «crea una aplicación para…» → herramienta `dev.request`. El proyecto espera a que la persona apruebe el diseño.
- **Política de comandos:** compiladores y comprobadores (`tsc`, `javac`, `g++`, `node --check/--test`…), `npm test/run`, `npm install` (nivel 2) y `git -c` con claves inocuas.

### Cambiado
- **Sandbox (Bloque 12), límite de memoria en Linux:** pasa de `RLIMIT_AS` a `RLIMIT_DATA`.
  - Con `RLIMIT_AS`, Node.js (V8) abortaba al arrancar (`SIGTRAP`: «Failed to reserve virtual memory for CodeRange»), porque ese límite cuenta el espacio *reservado* aunque no se use. Se descubrió en la CI.
  - `RLIMIT_DATA` sigue deteniendo a un proceso que usa demasiada memoria; la prueba existente lo comprueba y hay una prueba nueva para V8.
- **Git:** las órdenes que descartan trabajo del usuario (`checkout -- archivo`, `restore`, `reset`, `stash drop`…) pasan de nivel 1 a nivel 2, y `git clean` a nivel 3.
- **COMPUTER ENGINE:**
  - `terminal.run` acepta `keep_output` (hasta 500 000 caracteres);
  - los valores de `-m`, `--message`, `--format`… ya no se validan como rutas.

### Corregido (detectado durante el bloque)
- **Editor:** leer y guardar un archivo convertía `password: str` en `password: ***`, porque las respuestas ocultan secretos. Ahora se reconstruyen las líneas no editadas y se rechaza modificar una línea con un valor oculto.
- **Aplicación generada:** fuga de conexiones SQLite, una por cada hilo de petición sin cerrar. Agotaba los descriptores de archivo; ahora la detecta una prueba generada.
- **Test Engine:** un fallo no se atribuía a su prueba cuando la aplicación escribía en la salida, y el depurador lo descartaba como «no reproducible».
- **Requisitos:** la respuesta «clientes, facturas y pagos» creaba una sola entidad.
- **`formula.evaluate`:** devolvía `NaN` al dividir por cero, mientras que el código generado devuelve `None`.
- **Renombrado:** aceptaba palabras reservadas.
- **Test Engine:** una comprobación fallida no indicaba su código de salida ni el error, y la de JavaScript perdía el detalle.
- **Proceso:** la puerta de pre-commit se ejecutaba desde un subdirectorio y no comprobaba los archivos. Desde ahora se ejecuta desde la raíz.

## [0.11.0] — 2026-12-01 · Bloque 12: SECURITY ENGINE

### Añadido
- **`stanley.security`**, con sus componentes:
  - Authentication Manager: scrypt, sesiones con hash del token, caducidad absoluta y por inactividad, bloqueo por intentos, mensajes genéricos;
  - Permission System: READ/WRITE/EXECUTE/ADMIN por módulo, roles y concesiones;
  - Secrets Manager: inventario sin valores y ocultación global, también en `logging`;
  - Input/Output Validator, Command Policy y Threat Detector (7 categorías);
  - Audit Logger: `security_events` + auditoría del núcleo;
  - Sandbox Manager: rlimits, red aislada real con `unshare` cuando el sistema lo permite, Job Objects en Windows, entorno sin secretos y limpieza;
  - ToolGuard y Security Monitor.
- **Migración `0005_seguridad`:** columnas de autenticación en `users`; tablas `auth_sessions`, `user_permissions` y `security_events`.
- **La API exige sesión** (`X-Stanley-Session`) y el nivel del módulo en cada ruta, que está cerrada por defecto.
  - La identidad sale de la sesión: `X-Stanley-Actor` y los campos `actor`/`approved_by` solo pueden declarar un actor no humano.
  - Las cuentas de servicio (IA) nunca ejecutan, aprueban ni administran.
- **Output Validator:** ninguna respuesta JSON sale con secretos.
- **Detección de inyección de instrucciones** en lo que entra en la memoria.
- **API** `/api/v1/auth` y `/api/v1/security`; **CLI** `stanley security bootstrap|set-password|unlock|status`.
- **Interfaz:** páginas `/acceso` y `/seguridad`; sesión compartida (`sesion.js`) en Memoria, Misiones y Ordenador, sin el campo libre «Actuar como».
- **Identidad de actores centralizada** en `stanley.kernel.actors`: sustituye a 5 listas distintas de «actores IA».

### Corregido
- **Bloqueo por intentos:** se deshacía al lanzar el error dentro de la transacción, así que el bloqueo nunca se activaba.
- **Rutas `/auth/me|logout|password`:** exigían el módulo `security`, de modo que un usuario sin ese permiso no podía cargar ninguna página.
- **Comprobación de sesión con la base de datos caída:** ahora responde 503, no 500.
- **Secrets Manager:** ahora lee la misma configuración que el backend, no `os.environ`.
- **Contraseña de las cuentas de servicio:** se ocultaba en la única respuesta que debía mostrarla.

- **Prueba de paralelismo de misiones (Bloque 10):** medía el tiempo total en un ejecutor de CI cargado. Ahora mide el solape real de las tareas.

### Cambiado (compatibilidad)
- Los clientes de la API deben iniciar sesión.
  - `public_view.auth_required` es siempre `true`; el antiguo significado pasa a `bearer_required`.
  - Las pruebas usan un propietario de prueba (`user`).

## [0.10.0] — 2026-12-01 · Bloque 11: COMPUTER ENGINE

### Añadido
- **`stanley.computer`**, con sus componentes:
  - Computer Controller y Execution Monitor;
  - File, Terminal, Process y Application Manager;
  - Screen Analyzer;
  - Action Executor (12 acciones) y Error Handler.
- Tareas con pasos, herramientas, permisos, estado (`pending/planning/running/waiting_approval/paused/completed/failed/cancelled`), resultado, errores y registro.
- **Riesgo y autorización:**
  - niveles 1/2/3 (nivel 3 con `CONFIRMO <acción>`);
  - autorizaciones de un solo uso, ligadas a los parámetros y con caducidad;
  - tiempo límite, cancelación inmediata, pausa, reintentos con corrección determinista y recuperación tras reinicio.
- **Migración `0004_ordenador`:** tablas `computer_tasks`, `computer_actions` (registro de actividad), `computer_approvals` y `computer_processes`.
- **Ejemplo del enunciado:** «crea una aplicación de gestión de inventario y déjala funcionando» → código, 9 pruebas reales ejecutadas en el sandbox, arranque, verificación de la API y la aplicación en marcha.
- **Integración:**
  - contrato `ComputerAgent`;
  - herramienta, agente y tipo de misión «ordenador» en el Mission Engine;
  - intención y herramienta `computer.task` en CORE.
- **API** `/api/v1/computer` (18 endpoints) y **página `/ordenador`** en la interfaz existente.

### Corregido
- La sustitución `${…}` alteraba el contenido de los archivos generados (JavaScript con plantillas). El contenido es ahora literal.
- Dentro del espacio de red aislado, 127.0.0.1 no funcionaba (`lo` apagada) y fallaban las pruebas de la aplicación generada. Un lanzador enciende `lo`; el exterior sigue sin red.

## [0.9.0] — 2026-12-01 · Bloque 10: MISSION ENGINE y sistema multiagente

### Añadido
- **`stanley.missions`:** misiones persistentes en la base de datos del backend. Migración `0003_misiones` con 8 tablas: agentes, misiones, tareas, dependencias, asignaciones, ejecuciones, eventos y autorizaciones.
- **Planificador:**
  - resultado esperado, complejidad, riesgos con nivel y recursos estimados;
  - plantillas de auditoría de código, datos y trading, software (las 10 fases del enunciado), contenido, investigación y sencilla;
  - plan con modelo validado (opcional); plantillas extensibles.
- **6 agentes extensibles** (Research, Programming, Trading, Media, Security, Review), cada uno con identidad, instrucciones, modelo, herramientas, límites, estado e historial.
- **Herramientas reales** con niveles 1/2/3 y validación: archivos, búsqueda en documentos, revisión de código (ast + ruff), análisis de seguridad con CWE, pytest, scripts, estadística de CSV, backtest SMA educativo, análisis de contenido, memoria e informes.
- **Orchestrator:** asignación con motivo y reasignación si un agente no puede, autorizaciones explicadas, consolidación del resultado.
- **Ejecución:**
  - en secuencia y en paralelo;
  - pausar, reanudar, cancelar (detiene también los procesos);
  - reintentos automáticos limitados y manuales;
  - límites de tiempo, tokens, intentos, paralelismo y tareas;
  - recuperación tras reinicio o caída, con `auto_resume` opcional.
- **Review Agent:** criterios de aceptación, evidencias con SHA-256 (detecta archivos alterados) y contradicciones entre agentes.
- **Mission Monitor**, **API** (16 endpoints) y **sección Misiones y Agentes** de la interfaz (`/misiones`).
- **Integraciones:**
  - CORE delega («Crea una misión para…»);
  - Model Router: modelo por agente y complejidad, fallback, presupuesto;
  - Memoria: compartida y privada por agente.
- **Pruebas:** 28 nuevas (`tests/missions/`, `tests/backend/test_missions_api.py`), 408 en total. Demostración real con autorización, reinicio y navegador.

### Corregido
- **Detector de claves (Bloque 8):** `sk_…` y `sk-…` coincidían dentro de otras palabras (`task_completed`). Ahora exigen inicio de palabra y el formato real de Stripe (`sk_live_`/`sk_test_`). Lo encontró el Security Agent al auditar el código de STANLEY.
- **Alembic:** la autogeneración ya no intenta borrar el índice FTS5 de la memoria.

## [0.8.0] — 2026-12-01 · Bloque 9: STANLEY MEMORY

### Añadido
- **`stanley.memory`:** memoria persistente con cuatro memorias (personal, episódica, semántica y de proyectos) en la **base de datos del backend**. Migración `0002_memoria`: tablas `memories`, `memory_links`, `memory_history` e índice FTS5 `memory_fts`; sin bases paralelas.
- **Memory Engine** (por reglas, sin depender de proveedores):
  - importancia y descarte de lo trivial; clasificación;
  - duplicados exactos y casi exactos (se confirman); actualizaciones (el recuerdo antiguo pasa a `superseded`);
  - contradicciones (`conflict`, que resuelve una persona); relaciones entre recuerdos y conversaciones;
  - prioridad por importancia, confirmación y recencia; origen de cada recuerdo.
- **Búsqueda** por palabras clave (FTS5), por similitud (vectores locales `local-hash-ngram-v1`, sin red) o híbrida.
- **Contexto selectivo:** con límite de elementos y caracteres; los recuerdos se entregan como datos, nunca como instrucciones.
- **Memoria de proyectos:** reutiliza el estado, las tareas pendientes y el historial reales de `projects`, `tasks` y `activity_log`.
- **Seguridad:**
  - permisos por actor (persona, CORE, IA, agentes autorizados);
  - secretos rechazados y datos sensibles separados;
  - instrucciones inyectadas marcadas como no fiables;
  - historial de cambios y borrado real (también del índice y del historial).
- **API `/api/v1/memory`** (15 endpoints) y **sección Memoria de la interfaz** (`/memoria`, sin dependencias). Es la primera página web de STANLEY; no se reconstruye el frontend completo.
- **Integración con CORE:**
  - intenciones «Recuerda que…», «¿Qué recuerdas sobre…?» y «¿Qué sabes del proyecto…?», con sus herramientas `memory.remember/search/project`;
  - contexto histórico en la planificación (decisión `memory` y avisos de errores anteriores);
  - experiencias de las misiones guardadas en la memoria episódica.
- **Integración con el Model Router:** `ModelRouter.embed` y adaptadores de embeddings (compatible con OpenAI, Gemini, Ollama), y clasificación opcional por modelo con validación. Lo sensible nunca se envía.
- **Contrato `MissionMemory`** (aditivo). `MemorySystem` no cambia.
- **Pruebas:** 27 nuevas (`tests/memory/`, `tests/backend/test_memory_api.py`, embeddings en `tests/router/test_adapters.py`), 380 en total. Demostración real con reinicio del servidor y navegador Chromium.
- **Documentación:** `docs/memory/` (arquitectura, API e interfaz, seguridad), `bloque-09/`, `DATABASE.md`.

### Cambiado
- **CORE:**
  - el Context Manager usa la memoria;
  - las reglas de memoria se comprueban antes que las de CYBER («recuerda que los logs…» es memoria);
  - `_classify` está simplificado.
- **Pruebas anteriores:** esperan el esquema `0002_memoria` y el módulo `memory` disponible.

## [0.7.0] — 2026-12-01 · Bloque 8: STANLEY MODEL ROUTER

### Añadido
- **`stanley.router`:** sistema multimodelo con 12 componentes independientes: Model Registry, Provider Manager, Model Selector, Routing Engine, Fallback Manager, Rate Limit Manager, Token Usage Tracker, Cost Manager, Health Monitor, Capability Analyzer, Model Response Evaluator y Provider Configuration Manager. Incluye además la transferencia de contexto.
- **Adaptadores a las APIs oficiales:**
  - compatible con OpenAI (OpenAI, DeepSeek, Groq, OpenRouter y otros);
  - Anthropic Messages;
  - Gemini `generateContent`;
  - Ollama (local).

  Proveedores nuevos solo con configuración, o con un adaptador registrado (`register_adapter_kind`). Transporte HTTP con la biblioteca estándar (sin dependencias nuevas).
- **Registro de modelos:** cada dato lleva su origen (proveedor, usuario o medido). El descubrimiento usa el listado oficial y no consume tokens. Los modelos descontinuados pasan a `retired`. No hay catálogo inventado.
- **Selección por tarea y prioridades:**
  - estrategias recomendado, específico, más barato, más rápido, mayor capacidad y multimodelo;
  - la complejidad ajusta los pesos;
  - la capacidad va primero, para no sacrificar calidad por economía.
- **Fallback controlado:** clasificación de rate limits, cuotas, autenticación, errores temporales, caídas, timeouts, modelos descontinuados, contexto excedido y respuestas incompatibles. Reintentos y cambios de modelo limitados. El contexto se transfiere al nuevo modelo y cada cambio queda auditado.
- **Cuotas y modelos gratuitos:** solo límites conocidos, enfriamiento con `Retry-After` o espera creciente, recuperación automática y cortacircuitos de salud. Sin rotación de cuentas.
- **Costos:**
  - tokens informados o estimados;
  - costo real, estimado, gratuito, local o desconocido (nunca inventado);
  - presupuestos diario y mensual con `stop` o `ask`; solo una persona puede ampliarlos.
- **Evaluación de respuestas:** validez, JSON y claves, truncado, código Python, negativas. Al comparar modelos se elige por evaluación, no por precio.
- **API `/api/v1/router`** (15 endpoints) y **CLI** `stanley router status|providers|models|refresh|health|usage|ask`.
- **`model_router` aparece como `available`** (contrato `ModelRouter` sin cambios).
- **Pruebas:** 81 nuevas, 353 en total, cobertura del 93 %. Los proveedores simulados existen solo en las pruebas (`SimulatedHttp_SOLO_PRUEBAS`). El transporte se prueba contra un servidor HTTP local real.
- **Documentación:** `docs/router/` (6 documentos), `bloque-08/INFORME-BLOQUE-08.md` y `bloque-08/DEMOSTRACION-BLOQUE-08.md`. `.env.example` lista las variables `STANLEY_*_API_KEY`.

### Cambiado
- **CORE (aditivo):**
  - el Reasoning Coordinator registra el router como proveedor;
  - `ModelRequest` admite `strategy`, `model` e `important`;
  - `ModelResponse` trae `metadata`;
  - si el proveedor falla, CORE sigue con reglas en lugar de propagar el error;
  - `ModelProvider.capabilities` pasa a ser una propiedad (las capacidades son dinámicas).
- Las pruebas de módulos esperan `model_router` disponible.

### Estado honesto
- **0 proveedores realmente conectados:** no hay claves, la red del entorno de desarrollo bloquea las APIs y Ollama no está instalado. Ningún proveedor se declara probado en real.

## [0.6.0] — 2026-12-01 · Bloque 7: STANLEY CORE

### Añadido
- **`stanley.core`:** cerebro central con 12 componentes (Core Engine, Intent Analyzer, Context Manager, Reasoning Coordinator, Task Planner, Decision Engine, Tool Manager, Module Coordinator, Execution Monitor, Error Recovery, Result Evaluator, Response Generator).
  - Interpretación en español por reglas deterministas: objetivos compuestos, entidades, módulos, restricciones, resultado esperado; pide aclaración ante ambigüedad o acciones sensibles (destructivas, publicación, dinero, comunicaciones externas).
  - Planes con dependencias, prioridad, módulo responsable, criterio de éxito, orden topológico y actualización ante fallos (dependientes `SKIPPED`).
  - Tool Manager: 13 herramientas declaradas con esquema, permiso N0–N3, riesgo, tiempo límite y disponibilidad; cada una es una acción del `PermissionPolicy` del núcleo; N2/N3 requieren aprobación humana de un solo uso. Sin ejecución arbitraria de comandos ni herramientas de borrado.
  - Estados `PENDING`, `PLANNING`, `RUNNING`, `WAITING_APPROVAL`, `COMPLETED`, `FAILED`, `CANCELLED` (+ `NEEDS_CLARIFICATION`) con transiciones validadas, eventos y cancelación.
  - Recuperación limitada (3 intentos, pausa creciente, 120 s por misión) solo para errores recuperables.
  - Evaluación por evidencias: una herramienta que responde «ok» sin verificación válida no cuenta como éxito.
  - Interfaz `ModelProvider` y Reasoning Coordinator: **0 proveedores conectados**; no se simula ningún modelo.
  - Misiones persistentes en `STANLEY_HOME/core/core.db`; decisiones registradas y auditoría `core.mission.*`.
- **Herramientas del backend para CORE** (`backend/core_tools.py`): salud, proyectos y tareas (crear y consultar), con verificación por relectura en la BD.
- **API `/api/v1/core`:** 7 endpoints (instrucciones, misiones, ejecutar, cancelar, aprobar, capacidades). `core` aparece como `available` en `/api/v1/modules`.
- **Pruebas:** 54 nuevas (`tests/core/`, `tests/backend/test_core_api.py`), 272 en total, cobertura 93 %.
- **Documentación:** `docs/core/` (7 documentos), `bloque-07/INFORME-BLOQUE-07.md`, `bloque-07/DEMOSTRACION-BLOQUE-07.md`.

### Cambiado
- **Contrato `CyberModule` v0.2** (aditivo): `status()`, `find_authorization()`, `confirm()`, `kb_search()`, para que CORE respete las autorizaciones y confirmaciones de CYBER sin saltarse el contrato. `CyberService` implementa `find_authorization` y `kb_search`.
- Las pruebas de módulos esperan ahora `core` y `cyber` disponibles.

### Corregido (durante el bloque)
- Condición de carrera al cancelar una misión justo al arrancar (podía terminar como `COMPLETED`).

## [0.5.0] — 2026-12-01 · Módulo especializado STANLEY CYBER (implementación inicial)

### Añadido
- **`stanley.cyber`:** módulo independiente; solo depende del núcleo.
  - **Autorizaciones obligatorias:**
    - objetivos validados (`local`, `host:`, `cidr:` de como máximo /24, `url:`, `path:`);
    - base `own_asset` o `written_authorization`; referencia obligatoria para objetivos públicos;
    - declaración escrita, vigencia de como máximo 30 días, límites de puertos y peticiones;
    - huella SHA-256 que detecta alteraciones y revocación.
  - **Operaciones activas:** confirmación humana de un solo uso, ligada a la comprobación, el objetivo y los parámetros, que caduca a los 10 minutos. Un actor de IA no puede confirmar. Usa `kernel.PermissionPolicy` (N2 de un solo uso).
  - **Operaciones prohibidas** (explotación, DoS, credenciales, exfiltración, persistencia, propagación, destrucción, terceros), registradas como `FORBIDDEN`. El registro de comprobaciones las rechaza.
  - **7 comprobaciones reales:** `exposed_services` (Linux `/proc/net`, Windows `netstat` independiente del idioma), `file_permissions` (permisos efectivos), `log_analysis` (auth/web/stanley_audit + picos anómalos), `ssh_config_review`, `stanley_config_review`, `web_headers` (una petición, sin redirecciones), `tcp_ports` (activa, confirmada).
  - **Hallazgos:** severidad, riesgo de 0 a 10, referencias CWE/OWASP/ATT&CK enriquecidas, deduplicación por huella y cierre automático (`fixed`) cuando dejan de reproducirse. Correlación de IP entre fuentes. Informes JSON y Markdown con las acciones realizadas.
  - **Base de conocimientos:** 54 entradas semilla con fuente (`verified: false`) e importador NVD JSON 2.0 (CVE).
  - **Inventario real de herramientas externas** (Nmap, ZAP, Burp, tshark, Metasploit, Greenbone, Nikto, YARA, ClamAV…). Ninguna está instalada; se informa así, sin simularlas.
  - **Aislamiento:** `SafeCommandRunner` (lista blanca, sin shell, tiempo límite, salida acotada, directorio temporal). Los niveles `namespaced` y `virtual_machine` se declaran pendientes y bloquean las herramientas que los exigen.
  - **IA:** `CyberAnalyst` (Protocol) de solo lectura y `RuleBasedAnalyst` determinista (no es IA).
- **Contrato `CyberModule`:** `cyber` aparece como `available` en `/api/v1/modules`.
- **API `/api/v1/cyber`:** 16 endpoints. **CLI:** `stanley cyber status | checks | tools`.
- **`stanley.kernel.fs`:** `STANLEY_HOME` 0700 y archivos sensibles creados con 0600 (POSIX).
- **Pruebas:** 67 nuevas (`tests/cyber/`, `tests/backend/test_cyber_api.py`), 218 en total.
- **Documentación:** `docs/dev/cyber.md`, `modulo-cyber/INFORME-CYBER.md` y `modulo-cyber/DEMOSTRACION-CYBER.md`.

### Seguridad (hallazgo de STANLEY CYBER sobre STANLEY)
- La auditoría y las bases de datos se creaban con 0644 (legibles por otros usuarios con la umask habitual). Corregido y verificado con CYBER.

### Cambiado
- Las pruebas de módulos del Bloque 5 esperan ahora 10 contratos, con `cyber` disponible.
- ruff ignora S104 en las pruebas (sockets abiertos en `0.0.0.0` a propósito).

## [0.4.0] — 2026-11-30 · Bloque 5: backend y sistema de bases de datos

### Añadido
- **Dependencias de ejecución** (las primeras del paquete): FastAPI 0.165, Pydantic 2.14, SQLAlchemy 2.1, Alembic 1.20 y Uvicorn 0.55. Extra opcional `[postgres]`; httpx en desarrollo. Nuevo `requirements/runtime.lock.txt`.
- **`stanley.backend.config`:** `BackendSettings` sobre `kernel.Settings` y `.env`. Valida el host (sin token no se escucha fuera de `127.0.0.1`), el token (24 caracteres como mínimo), CORS (sin `*`), los límites y la URL de la base de datos. Ofrece una vista pública sin secretos.
- **`stanley.backend.db`:**
  - 10 tablas: configuración, usuarios, perfiles, proyectos, tareas, ejecuciones, resultados, actividad, configuración de modelos y eventos del sistema;
  - UUID, fechas UTC (`UTCDateTime`), enums con CHECK, claves foráneas con `CASCADE`/`RESTRICT`/`SET NULL`, índices y convención de nombres;
  - `Database`: SQLite con claves foráneas, WAL y `busy_timeout`; transacciones con *rollback*; errores de conexión → `DatabaseUnavailableError`.
- **Alembic:** migración `0001_inicial` (generada automáticamente y revisada), uso programático (`upgrade`, `downgrade`, `current_revision`, `head_revision`) y `env.py` con *batch mode* para SQLite.
- **Capas:** `repositories` (genérico, sin SQL manual, integridad → 409), `schemas` (Pydantic: `extra="forbid"`, límites, rechazo de secretos, JSON de 64 KB como máximo) y `services` (borrado controlado, máquina de estados de ejecuciones, actividad en la misma transacción).
- **API REST v1** (`/api/v1`, 39 endpoints):
  - salud, versión, estado, módulos, actividad, eventos, usuarios y perfiles, proyectos, tareas, ejecuciones y resultados, configuración y configuración de modelos;
  - OpenAPI en `/api/docs`;
  - sobre `{data, meta}` y errores `{error, meta}` centralizados.
- **Middleware:** `X-Request-ID`, cabeceras de seguridad, límite de peticiones por cliente (429 + `Retry-After`), token Bearer opcional (comparación en tiempo constante, fallos auditados) y límite de tamaño del cuerpo (413/411).
- **`stanley.contracts`:** `Protocol` de CORE, Model Router, Memory, Mission Engine, COMPUTER, DEV, QUANT, MEDIA y BRAIN LAB, más `ModuleRegistry`, que verifica el contrato. Ninguno está implementado (`not_implemented`).
- **CLI:** `stanley backend serve | migrate | status`.
- **`stanley dev verify`:** nueva comprobación «Backend (migraciones + escritura/lectura)».
- **46 pruebas nuevas en `tests/backend/`** (150 en total), incluida `test_server_process.py`: arranca uvicorn real, guarda, se reinicia y recupera los datos.
- **Documentación:** `API_DOCUMENTATION.md`, `DATABASE.md`, `bloque-05/INFORME-BLOQUE-05.md` y `bloque-05/DEMOSTRACION.md`.
- **CI:** `pip-audit` también sobre `runtime.lock.txt`.

### Cambiado
- `.env.example` incluye las variables del backend.
- README, ARCHITECTURE y DEVELOPMENT actualizados.

### Corregido (durante el bloque)
- **Commit tras la respuesta:** en FastAPI 0.165 el cierre de una dependencia con `yield` se ejecuta después de responder; un commit fallido habría devuelto un 200 falso. Ahora se confirma en el endpoint antes de responder.
- Métodos `list` que tapaban el tipo `list` (detectado por mypy): renombrados a `page` y `list_page`.
- Tipado de `Select` en SQLAlchemy 2.1; requisito subido a `sqlalchemy>=2.1`.
- La migración autogenerada referenciaba un tipo propio sin importarlo; ahora usa `sa.DateTime(timezone=True)`.
- Conexiones SQLite sin cerrar si el arranque fallaba; el apagado ahora tolera la caída de la base de datos.
- Orden de los listados sin desempate (posible fallo intermitente en Windows).
- Ejecución creada como `running` con `started_at` anterior a `created_at`.
- **Windows:** las zonas horarias distintas de UTC se rechazaban porque Windows no trae la base de datos IANA. Se añade `tzdata` (solo en Windows, PEP 615). La CI de Windows lo detectó.
- ruff 0.17 formatea también el código dentro de Markdown: se corrigió el ejemplo de `DATABASE.md` y el hook de formato de pre-commit ahora revisa también Markdown.

## [0.3.0] — 2026-11-30 · Bloque 4: herramientas de desarrollo e infraestructura

### Añadido
- **Protección de Git:**
  - `.gitignore` en la **raíz** del repositorio: secretos, claves, `.env`, datos locales y diagnósticos en todo el repositorio.
  - `.gitattributes`: CRLF para `.bat`/`.ps1`, LF para `.sh`, binarios.
  - `.editorconfig`.
- **Variables de entorno:**
  - `.env.example`.
  - `stanley.kernel.env`: cargador de `.env` sin dependencias, que nunca sobrescribe el entorno real; la CLI lo carga al arrancar.
- **Dependencias reproducibles:** `requirements/dev.lock.txt` (versiones exactas + hashes SHA-256, multiplataforma, generado con uv).
- **Nuevas dependencias de desarrollo:** pytest-cov, pip-audit, pre-commit y detect-secrets.
- **Hooks de Git** (`.pre-commit-config.yaml`, solo locales):
  - en cada commit: detect-secrets, ruff, ruff format y mypy;
  - en cada push: pytest.
- `.secrets.baseline` (vacío: no hay secretos en el repositorio).
- **`stanley dev verify [--full] [--json] [--report]`:** valida Python, entorno virtual, dependencias, `pip check`, herramientas, archivos obligatorios, integridad de Git, exclusión de secretos, archivos sensibles rastreados, hooks, permisos de `.env` y núcleo; con `--full`, también lint, formato, tipos y pruebas con cobertura.
- `scripts/setup-dev.ps1` (Windows, sin administrador) y `scripts/setup-dev.sh` (Linux/WSL).
- **VS Code:** configuración compartida, extensiones recomendadas y configuraciones de depuración (`.vscode/`).
- **CI:**
  - trabajos `quality` (lock + `pip check` + cobertura + artefactos JUnit, coverage y verify), `security` (pip-audit + detect-secrets) y `setup` (ejecuta los scripts de instalación en Windows y Linux);
  - se dispara también con cambios en los archivos de la raíz.
- **Documentación:** `INSTALLATION.md`, `DEVELOPMENT.md`, `ARCHITECTURE.md`, `bloque-04/INFORME-BLOQUE-04.md`.

### Cambiado
- **ruff:** nuevas reglas `N` (nombres), `PT` (estilo pytest) y `RET` (retornos); `N818` ignorada de forma justificada.
- **pytest:** `--strict-config` y `ResourceWarning` como error.
- **Cobertura:** mínimo del 85 % (`fail_under`).
- `project.license` como expresión SPDX (`LicenseRef-Propietario`); `setuptools>=77`.
- Pruebas reescritas según las reglas `PT018`/`PT011` (sin cambio de comportamiento).

### Corregido
- La fixture `store` de las pruebas de almacenamiento no cerraba la conexión SQLite (`ResourceWarning`).
- Prueba de ocultación de secretos: la clave falsa se marca como permitida para detect-secrets.

## [0.2.0] — 2026-11-30 · Bloque 3, etapa E1

### Añadido
- `stanley.tools.spec`: `ToolSpec`, `ToolRole` (12 roles) y los atajos `tool()` y `py_module()`.
- `stanley.languages.spec`: `LanguageSpec` y `Tier` (A, B, C).
- `stanley.catalog.Catalog`: registro de lenguajes y herramientas, detección de lenguajes por ruta (`.h` → C y C++) y validación de consistencia (`problems()`).
- `stanley.languages.builtin`: los 16 lenguajes pedidos y 59 herramientas.
- `stanley.plugins`: plugins por *entry points* (`stanley.plugins`) o por la variable `STANLEY_PLUGINS`. Un plugin defectuoso se informa sin detener el resto.
- `stanley.tools.discovery.ToolDiscovery`: detección real (PATH + comando de versión, sin shell, con tiempo límite, en paralelo), estados `available`/`broken`/`missing` y paso al siguiente candidato si uno falla.
- `stanley.languages.capabilities`: estado de cada lenguaje (`completo`/`parcial`/`sin herramienta`).
- `stanley.tools.service`: detección autorizada (acción `tools.discover`, N0), auditada y guardada como instantánea en `tools.snapshots`.
- CLI: `stanley dev languages [--json]` y `stanley dev tools [--json]`.
- 36 pruebas nuevas (82 en total), entre ellas un plugin externo de ejemplo (Zig) y ejecutables falsos multiplataforma.
- Documentación: `docs/dev/lenguajes.md` y `docs/dev/nuevo-lenguaje.md`.

### Cambiado
- CLI: los manejadores reciben ahora los argumentos (`handler(kernel, args)`). Los comandos de E0 se comportan igual.

### Sin cambios
- `stanley.kernel` no se ha modificado: la acción `tools.discover` se registra desde el servicio de herramientas.

## [0.1.0] — 2026-11-30 · Bloque 3, etapa E0

### Añadido
- Paquete `stanley` (`pyproject.toml`, estructura `src/`, sin dependencias de ejecución).
- `stanley.kernel`:
  - `Settings`: configuración por entorno o `config.toml`.
  - `PermissionPolicy` y `PermissionGuard`: niveles N0–N3 y PROHIBIDO, aprobaciones, interruptor de parada, denegar por defecto.
  - `AuditLog`: auditoría JSONL de solo añadir con cadena SHA-256 y ocultación de secretos.
  - `DocumentStore` + `SQLiteStore`: con migraciones versionadas.
  - `Kernel`: punto de entrada único.
- CLI: `stanley --version`, `stanley dev doctor`, `stanley audit verify` y `stanley permissions`.
- 46 pruebas automáticas, ruff (con reglas de seguridad), mypy estricto.
- CI en GitHub Actions: Ubuntu y Windows × Python 3.12 y 3.13.
- Documentación: `docs/dev/arquitectura.md`.

### Decisiones
- D3: almacenamiento SQLite ahora; PostgreSQL con la misma interfaz cuando exista el backend.
- Los informes `bloque-*/` se excluyen del formateador para no alterarlos.
