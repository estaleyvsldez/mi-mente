# STANLEY IA

Plataforma personal de inteligencia artificial. Este directorio contiene el paquete Python `stanley` y los informes de cada bloque.

| Ruta | Contenido |
|---|---|
| `bloque-01/` | Diagnóstico y arquitectura |
| `bloque-02/` | Pensum de fundamentos |
| `bloque-03/` | Plan e informes del sistema de lenguajes y desarrollo |
| `src/stanley/` | Código del paquete |
| `tests/` | Pruebas automáticas |
| `bloque-04/` | Informe del entorno de desarrollo |
| `bloque-05/` | Informe y demostración del backend |
| `modulo-cyber/` | Informe y demostración de STANLEY CYBER |
| `bloque-07/` | Informe y demostración de STANLEY CORE |
| `docs/core/` | Arquitectura y componentes de STANLEY CORE |
| `bloque-08/` | Informe y demostración de STANLEY MODEL ROUTER |
| `docs/router/` | Model Router: proveedores, registro, fallback, costos, seguridad |
| `bloque-09/` | Informe y demostración de STANLEY MEMORY |
| `docs/memory/` | Memoria: arquitectura, API e interfaz, seguridad |
| `bloque-10/` | Informe y demostración del Mission Engine |
| `docs/missions/` | Mission Engine: arquitectura, agentes y herramientas, seguridad |
| `docs/dev/` | Documentación técnica por subsistema |
| `scripts/` | Instalación del entorno (`setup-dev.ps1`, `setup-dev.sh`) |
| `requirements/*.lock.txt` | Dependencias bloqueadas con hashes (`dev` y `runtime`) |
| [`INSTALLATION.md`](INSTALLATION.md) | Cómo instalar el entorno (Windows / Linux) |
| [`DEVELOPMENT.md`](DEVELOPMENT.md) | Estándares, Git, dependencias, pruebas, depuración, recuperación |
| [`ARCHITECTURE.md`](ARCHITECTURE.md) | Arquitectura actual y puntos de extensión |
| [`API_DOCUMENTATION.md`](API_DOCUMENTATION.md) | API REST v1: convenciones, errores, 39 endpoints base + CYBER (16) + CORE (7) + ROUTER (15) + MEMORIA (15) + MISIONES (16), contratos |
| [`DATABASE.md`](DATABASE.md) | Tablas, relaciones, transacciones, migraciones, copias de seguridad |
| [`CHANGELOG.md`](CHANGELOG.md) | Registro de cambios |

## Estado

Bloque 3:
- **E0** completada: núcleo mínimo con configuración, permisos N0–N3, auditoría encadenada, almacenamiento SQLite y línea de comandos. Ver [`docs/dev/arquitectura.md`](docs/dev/arquitectura.md).
- **E1** completada: registro de 16 lenguajes, detección real de herramientas y plugins. Ver [`docs/dev/lenguajes.md`](docs/dev/lenguajes.md).
- E2–E8 pendientes (ver [`bloque-03/PLAN-BLOQUE-03.md`](bloque-03/PLAN-BLOQUE-03.md)).

Bloque 4: entorno de desarrollo reproducible, con dependencias bloqueadas, hooks de Git, CI ampliada, protección de secretos y `stanley dev verify`. Ver [`bloque-04/INFORME-BLOQUE-04.md`](bloque-04/INFORME-BLOQUE-04.md).

Bloque 5: **backend** con FastAPI, SQLAlchemy 2.1, Alembic y SQLite (PostgreSQL preparado):
- API REST v1 con 39 endpoints y 10 tablas;
- contratos para 9 módulos futuros, todos marcados como no implementados;
- **demostración real**: arranca, guarda, se reinicia y recupera los datos.

Ver [`bloque-05/INFORME-BLOQUE-05.md`](bloque-05/INFORME-BLOQUE-05.md).

Módulo especializado **STANLEY CYBER** (`stanley.cyber`): defensa y auditoría **autorizada**.
- 7 comprobaciones reales: servicios expuestos, permisos, registros con anomalías, sshd, configuración de STANLEY, cabeceras web y puertos TCP (estos últimos con confirmación humana).
- Autorizaciones obligatorias con alcance, límites e integridad; base de conocimientos (CWE, OWASP, ATT&CK, CVE); informes; API en `/api/v1/cyber`.

Ver [`docs/dev/cyber.md`](docs/dev/cyber.md) y [`modulo-cyber/INFORME-CYBER.md`](modulo-cyber/INFORME-CYBER.md).

Bloque 7: **STANLEY CORE** (`stanley.core`), cerebro central y orquestación.
- Interpreta instrucciones en español, pide aclaración si son ambiguas o sensibles, planifica con dependencias y criterios de éxito, y ejecuta con herramientas controladas (permisos, tiempo límite, reintentos limitados).
- Coordina los módulos realmente registrados (hoy CYBER); evalúa el resultado con evidencias; aprobación humana para lo sensible.
- Funciona con reglas deterministas y consulta modelos a través del Model Router cuando hay alguno utilizable. API en `/api/v1/core`.

Ver [`docs/core/CORE_ARCHITECTURE.md`](docs/core/CORE_ARCHITECTURE.md) y [`bloque-07/INFORME-BLOQUE-07.md`](bloque-07/INFORME-BLOQUE-07.md).

Bloque 8: **STANLEY MODEL ROUTER** (`stanley.router`), sistema multimodelo.
- Adaptadores a las APIs oficiales de OpenAI, Anthropic, Gemini, DeepSeek, Groq, OpenRouter y Ollama (y otros compatibles, solo con configuración).
- Registro de modelos con el origen de cada dato, selección por tarea y prioridades, fallback controlado, cuotas, consumo, costos y presupuestos, salud y evaluación de respuestas.
- **0 proveedores realmente conectados** (sin claves): nada se simula fuera de las pruebas. API en `/api/v1/router`, CLI `stanley router`.

Ver [`docs/router/MODEL_ROUTER.md`](docs/router/MODEL_ROUTER.md) y [`bloque-08/INFORME-BLOQUE-08.md`](bloque-08/INFORME-BLOQUE-08.md).

Bloque 9: **STANLEY MEMORY** (`stanley.memory`), memoria a largo plazo.
- Cuatro memorias (personal, episódica, semántica y de proyectos) en la base de datos del backend; sobreviven a cierres y reinicios.
- Búsqueda por palabras clave (FTS5) y por similitud con vectores locales; duplicados, actualizaciones, contradicciones y relaciones; contexto selectivo para CORE.
- Sin depender de proveedores de IA. Permisos por actor, secretos rechazados, borrado real.
- API `/api/v1/memory` y **sección Memoria de la interfaz** en `http://127.0.0.1:8765/memoria`.

Ver [`docs/memory/MEMORY_ARCHITECTURE.md`](docs/memory/MEMORY_ARCHITECTURE.md) y [`bloque-09/INFORME-BLOQUE-09.md`](bloque-09/INFORME-BLOQUE-09.md).

Bloque 10: **MISSION ENGINE** (`stanley.missions`), misiones complejas con agentes.
- Planificador con dependencias, criterios de aceptación, riesgos y recursos; Orchestrator; 6 agentes extensibles (Research, Programming, Trading, Media, Security, Review).
- Ejecución en secuencia y en paralelo; pausa, reanudación, cancelación y reintentos con límites; recuperación tras un reinicio.
- Niveles de autorización 1/2/3 con explicación previa; Review Agent con evidencias.
- Integrado con CORE, Model Router y Memoria. API `/api/v1/missions` y sección **Misiones** en `http://127.0.0.1:8765/misiones`.
- **Sin modelos conectados**, las tareas que necesitan un modelo quedan bloqueadas (no se simulan); las herramientas reales sí trabajan.

Ver [`docs/missions/MISSION_ENGINE.md`](docs/missions/MISSION_ENGINE.md) y [`bloque-10/INFORME-BLOQUE-10.md`](bloque-10/INFORME-BLOQUE-10.md).

Bloque 11: **COMPUTER ENGINE** (`stanley.computer`), STANLEY trabajando en el ordenador.
- Archivos y carpetas, comandos sin shell en un sandbox, procesos gestionados, aplicaciones y captura de pantalla (cuando hay escritorio).
- Lo de bajo riesgo se ejecuta solo; borrar, configuraciones críticas, red y escritorio esperan tu autorización. Registro de actividad completo.
- Ejemplo real: «crea una aplicación de gestión de inventario y déjala funcionando», con sus pruebas ejecutadas y la aplicación respondiendo.
- API `/api/v1/computer` y sección **Ordenador** en `http://127.0.0.1:8765/ordenador`.

Ver [`docs/computer/COMPUTER_ENGINE.md`](docs/computer/COMPUTER_ENGINE.md) y [`bloque-11/INFORME-BLOQUE-11.md`](bloque-11/INFORME-BLOQUE-11.md).

Bloque 12: **SECURITY ENGINE** (`stanley.security`).
- Inicio de sesión obligatorio (contraseñas scrypt, sesiones que caducan, bloqueo por intentos).
- Permisos READ/WRITE/EXECUTE/ADMIN por módulo; secretos ocultos en registros y respuestas; detección de amenazas; auditoría; sandbox con límites.
- La primera vez, abre `http://127.0.0.1:8765/acceso` para crear el propietario (o `stanley security bootstrap <usuario>`). Monitor en `/seguridad`.

Ver [`docs/security/SECURITY_ENGINE.md`](docs/security/SECURITY_ENGINE.md) y [`bloque-12/INFORME-BLOQUE-12.md`](bloque-12/INFORME-BLOQUE-12.md).

Bloque 13: **STANLEY DEV** (`stanley.dev`), ingeniería de software autónoma.
- De la idea al software **verificado**: requisitos con preguntas y supuestos explícitos, arquitectura, plan, código, pruebas, depuración, revisión, verificación con la aplicación en marcha y entrega con historial Git.
- **Aplicaciones web de datos** generadas completas: backend, base de datos con migraciones seguras, interfaz, entre 34 y 43 pruebas y documentación. Ejemplo real: «quiero una aplicación parecida a Uber», con 42/42 pruebas en unos 11 s.
- **Se detiene a preguntar** lo importante: aprobar el diseño, sobrescribir tus cambios, acciones que necesitan autorización.
- **Proyectos existentes:** importar, editar, probar, depurar errores reproducibles, revisar código, renombrar, historial y terminal.
- Todo a través del COMPUTER ENGINE y con los permisos del SECURITY ENGINE. Memoria del proyecto en MEMORY; modelos según la tarea vía el MODEL ROUTER (hoy 0 conectados: funciona sin ellos y lo dice).
- Los tipos sin generador (móvil, videojuegos, ML…) se declaran y no se fingen.
- Sección **Desarrollo** en `http://127.0.0.1:8765/desarrollo`; API `/api/v1/dev`; desde CORE, «crea una aplicación para…».

Ver [`docs/dev-engine/DEV_ENGINE.md`](docs/dev-engine/DEV_ENGINE.md) y [`bloque-13/INFORME-BLOQUE-13.md`](bloque-13/INFORME-BLOQUE-13.md).

Bloque 14: **STANLEY QUANT** (`stanley.quant`), laboratorio cuantitativo.
- **Datos de mercado con procedencia:** importación de CSV (NinjaTrader, MetaTrader, brokers…) con zona horaria, validación, informe de calidad y SHA-256. **No hay ningún proveedor conectado ni datos en tiempo real**, y nunca se presentan como tales.
- **Análisis verificable:** VWAP/AVWAP, EMA, SMA, RSI, MACD, ATR, Bollinger, Volume Profile (POC, VA, HVN, LVN), indicadores personalizados con un lenguaje seguro, estructura, sesiones y multitemporal sin look-ahead.
- **Order flow** (observado frente a inferido), **opciones** (Black-Scholes, griegas, IV, sin inferir dirección) y **macro** (solo eventos importados con su fuente).
- **Estrategias, backtesting** con costes, latencia y comprobación de look-ahead, **walk-forward** y **Research Lab** (9 pasos, la conclusión como asociación).
- **Diario de trading** con patrones, **alertas** con evidencia y **gestión del riesgo** con límites que bloquean.
- **Ejecución solo simulada:** el modo real está deshabilitado (no hay ningún broker conectado) y las IA no pueden enviar órdenes.
- Sección **Quant** en `http://127.0.0.1:8765/quant`; API `/api/v1/quant`; desde CORE, «haz un backtest…».

Ver [`docs/quant/QUANT_ENGINE.md`](docs/quant/QUANT_ENGINE.md) y [`bloque-14/INFORME-BLOQUE-14.md`](bloque-14/INFORME-BLOQUE-14.md).

Bloque 15: **STANLEY MEDIA** (`stanley.media`), estudio multimedia.
- **Planificación:** proyectos y canales con objetivos, audiencias y frecuencia; calendario editorial; campañas; piezas con 10 estados (nada se marca «publicado» sin evidencia).
- **Investigación con fuentes:** hechos, opiniones e hipótesis separados; un hecho exige fuente y lo verifica una persona; preguntas reales del público y competidores a partir de datos aportados.
- **Guiones** por formato (YouTube, Shorts, TikTok, Reels, tutorial, documental, podcast, anuncio…) y tono, con hook, transiciones y CTA; avisan de lo que falta en vez de rellenar.
- **Producción real en local con ffmpeg** (a través del COMPUTER ENGINE): edición no destructiva con línea de tiempo y versiones, transiciones, textos, logotipos, música con licencia, subtítulos integrados, audio normalizado y limpio, miniaturas con comprobación de contraste, y reutilización en clips verticales y carruseles.
- **Narración local con flite (solo voces en inglés).** Subtítulos SRT/VTT sincronizados con la narración real.
- **SEO** medible, **analítica** de exportaciones de YouTube Studio, **monetización** (ingresos y gastos por divisa) e **identidad de marca**.
- **Pendientes de proveedores** (se declaran, no se simulan): imágenes y vídeo por IA, voz en español, transcripción, publicación y estadísticas por API, redacción y traducción con IA.
- Sección **Media** en `http://127.0.0.1:8765/media`; API `/api/v1/media`; desde CORE, «escribe un guion para YouTube…».

Ver [`docs/media/MEDIA_ENGINE.md`](docs/media/MEDIA_ENGINE.md) y [`bloque-15/INFORME-BLOQUE-15.md`](bloque-15/INFORME-BLOQUE-15.md).

## Uso rápido

Instalación completa: [INSTALLATION.md](INSTALLATION.md). En resumen (Windows):

```powershell
cd stanley-ia
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\setup-dev.ps1
.\.venv\Scripts\Activate.ps1
```

Comandos:

```bash
stanley dev verify [--full]  # valida el entorno (y con --full: lint, tipos, pruebas)
stanley dev doctor           # comprueba el núcleo
stanley dev languages        # capacidades reales de cada lenguaje
stanley dev tools            # herramientas detectadas
stanley permissions          # acciones y niveles de permiso
stanley audit verify         # integridad de la auditoría

stanley backend serve        # API en http://127.0.0.1:8765  (docs: /api/docs; Ctrl+C para parar)
stanley backend migrate      # migraciones de la base de datos
stanley backend status       # esquema y filas por tabla

stanley cyber status         # postura de seguridad (STANLEY CYBER)
stanley cyber checks         # comprobaciones disponibles
stanley cyber tools          # herramientas de seguridad detectadas
stanley router status        # proveedores, modelos utilizables y presupuesto (Model Router)
stanley router refresh       # descubre modelos de los proveedores habilitados (sin tokens)
stanley router ask "hola"    # petición enrutada (consume tokens del proveedor)
```

Los datos locales se guardan en `~/.stanley` (se puede cambiar con `STANLEY_HOME`). **Nunca** se suben al repositorio, que es público. La configuración local va en `.env` (plantilla: `.env.example`).

Estándares y flujo de trabajo: [DEVELOPMENT.md](DEVELOPMENT.md).
