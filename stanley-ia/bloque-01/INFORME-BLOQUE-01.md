# STANLEY IA — Bloque 1: diagnóstico y arquitectura

**Estado:** borrador para revisión · **Fecha:** 2026-11-30 · **Siguiente paso:** esperar autorización (no se avanza al Bloque 2)

---

## 0. Aviso importante sobre el diagnóstico

Esta sesión se ejecuta en un **contenedor Linux en la nube**, no en tu Dell Latitude 5420. Ninguna carpeta del portátil estaba conectada a la sesión (comprobado: lista de equipos conectados vacía). Por eso:

- **No he podido medir ningún dato del equipo.** Todo lo marcado como *"Pendiente"* está sin verificar.
- La columna *"Esperable"* viene de la ficha técnica pública del Latitude 5420 con Core i7 de 11.ª generación. **No es un resultado medido**; sirve para saber qué buscar.
- He preparado el script de **solo lectura** [`diagnostico-stanley.ps1`](./diagnostico-stanley.ps1) para que lo ejecutes tú. Con su salida completo las secciones 1 y 2.
- El script no se ha podido probar aquí (no hay PowerShell en el contenedor). Si algún apartado da error, el resto sigue ejecutándose.

### Cómo ejecutar el script

1. Abre **PowerShell como administrador** (si no eres admin, funciona igual, pero sin temperaturas ni el desgaste del SSD).
2. Ve a la carpeta donde lo guardaste y ejecuta:
   ```powershell
   powershell -NoProfile -ExecutionPolicy Bypass -File .\diagnostico-stanley.ps1 -OutFile .\diagnostico.txt
   ```
   `-ExecutionPolicy Bypass` vale **solo para esa ejecución**; no cambia la política del sistema.
3. Pásame el contenido de `diagnostico.txt`. Antes, borra el número de serie si no quieres compartirlo.

### Qué obtiene cada parte del script (todo es solo lectura)

| Sección | Comando / fuente | Qué obtiene |
|---|---|---|
| Equipo/BIOS | `Win32_ComputerSystem`, `Win32_BIOS` | Fabricante, modelo, RAM total, versión de BIOS |
| CPU | `Win32_Processor` | Modelo exacto, núcleos, hilos, frecuencias, virtualización |
| RAM | `Win32_PhysicalMemory`, `Win32_OperatingSystem` | Módulos, tipo (DDR4/DDR5), velocidad, ranuras, RAM libre |
| GPU | `Win32_VideoController`, `nvidia-smi` si existe | GPU, driver, si hay NVIDIA/CUDA |
| Disco | `Get-PhysicalDisk`, `Get-Volume`, `Get-StorageReliabilityCounter` | Tipo, salud, espacio libre, desgaste y temperatura del SSD (admin) |
| Windows | `Win32_OperatingSystem` + registro `CurrentVersion` | Edición, versión, build y arquitectura |
| Batería | `Win32_Battery`, `root\wmi` Battery* | Carga, capacidad de diseño frente a actual, ciclos |
| Térmica | `MSAcpi_ThermalZoneTemperature`, `powercfg /getactivescheme` | Temperatura ACPI (aproximada) y plan de energía, **sin generar carga** |
| Eventos | `Get-WinEvent` (Kernel-Power 41/86, 6008, Processor-Power 37, WHEA) | Apagados inesperados, limitación térmica y errores de hardware en los últimos 90 días |
| Software | `Get-Command` + `--version`, registro de desinstalación, `wsl --status` | Inventario y versiones |
| Seguridad | Defender, Firewall, Secure Boot, TPM, BitLocker | Postura básica de seguridad |

> Lo más importante para los apagados es la sección 9 del script. Muchos eventos **Kernel-Power 41** junto con **Processor-Power 37** apuntan a un problema térmico o de energía. Los eventos **WHEA** apuntan a hardware (RAM o CPU).

---

## 1. Diagnóstico del equipo

| Dato | Esperable según la ficha pública (sin verificar) | Verificado |
|---|---|---|
| Marca / modelo | Dell Latitude 5420 | Pendiente |
| Procesador | Intel Core **i7-1165G7** o **i7-1185G7** (Tiger Lake, 10 nm, consumo configurable de unos 12–28 W) | Pendiente |
| Núcleos / hilos | **4 núcleos / 8 hilos** en ambos modelos | Pendiente |
| RAM instalada | 16 GB (según tú) | Pendiente |
| RAM disponible en reposo | Normalmente 7–10 GB libres con Windows y el navegador | Pendiente |
| Tipo de RAM | DDR4-3200, 2 ranuras SO-DIMM (ampliable; la ficha indica hasta 64 GB, por confirmar) | Pendiente |
| Doble canal | Necesario para que la GPU funcione como "Iris Xe". Con un solo módulo aparece como "UHD Graphics" y rinde bastante menos | Pendiente |
| GPU | **Intel Iris Xe integrada.** No conozco configuraciones del 5420 con GPU NVIDIA | Pendiente |
| Memoria de vídeo | **No tiene VRAM propia:** comparte la RAM del sistema (Windows le asigna dinámicamente hasta ~la mitad) | Pendiente |
| CUDA | **No disponible** si se confirma que no hay GPU NVIDIA | Pendiente |
| Almacenamiento | SSD M.2 NVMe (capacidad según configuración: 256 GB–1 TB) | Pendiente |
| Espacio libre | — | Pendiente |
| Windows | El i7 de 11.ª generación **es compatible con Windows 11** | Pendiente |
| Arquitectura | x64 | Pendiente |
| Batería | 3 o 4 celdas según configuración; salud desconocida | Pendiente |
| Temperaturas | Desconocidas | Pendiente |
| Estado general | **Desconocido, con riesgo térmico declarado** | Pendiente |

### Lectura técnica preliminar

- **La GPU no sirve para entrenar modelos.** Iris Xe no tiene CUDA ni VRAM propia. PyTorch puede usarla de forma experimental (backend XPU/DirectML), pero no merece la pena para entrenar: es lenta, comparte RAM y genera más calor. **Hay que planificar como si el equipo fuera solo CPU.**
- **4 núcleos en un portátil fino con historial de calor** significan que cualquier carga sostenida (compilar mucho, ejecutar un LLM local durante minutos, renderizar vídeo) reducirá la frecuencia o, en el peor caso, apagará el equipo.
- **Windows 10:** si el script muestra Windows 10, ten en cuenta que dejó de tener soporte en octubre de 2025 (solo recibe parches con ESU). Para un equipo que tendrá un agente con permisos, eso es un riesgo de seguridad. La decisión (actualizar o no) queda para el Bloque 2.

### Causas probables de los apagados (hipótesis que hay que verificar, no diagnóstico)

1. Polvo en el disipador o el ventilador, o pasta térmica degradada (frecuente en equipos de 4–5 años).
2. Uso sobre superficies blandas que tapan la entrada de aire.
3. Batería degradada o cargador no original o de poca potencia, que provoca cortes de energía.
4. BIOS o firmware antiguos (Dell publicó actualizaciones térmicas y de energía para esta familia; se comprueba la versión, no se instala nada todavía).
5. Errores de RAM (lo dirían los eventos WHEA).

**Prueba que no recomiendo ahora:** el diagnóstico ePSA/SupportAssist con prueba de CPU *sí* genera carga. Solo se haría tras limpiar el equipo y vigilando la temperatura.

---

## 2. Inventario de software

Ninguna versión está verificada. Se completa con la sección 10 del script.

| Herramienta | ¿Instalada? | Versión | ¿Funciona? | Papel en STANLEY |
|---|---|---|---|---|
| PowerShell 5.1 (Windows) | Pendiente (viene con Windows) | Pendiente | Pendiente | Agente de Windows, scripts |
| PowerShell 7 (`pwsh`) | Pendiente | Pendiente | Pendiente | Recomendable, no obligatorio |
| Python | Pendiente | Pendiente | Pendiente | **Núcleo del backend e IA** |
| Git | Pendiente | Pendiente | Pendiente | **Imprescindible** |
| Node.js / npm | Pendiente | Pendiente | Pendiente | Frontend |
| Visual Studio Code | Pendiente | Pendiente | Pendiente | Editor |
| WSL2 | Pendiente | Pendiente | Pendiente | Entorno Linux de desarrollo recomendado |
| Docker | Pendiente | Pendiente | Pendiente | **Opcional al principio** (ver §8) |
| PostgreSQL | Pendiente | Pendiente | Pendiente | Base de datos y memoria |
| CUDA | Probablemente **no aplica** (sin NVIDIA) | — | — | Solo en GPU en la nube |
| Extras comprobados | winget, Rust, C++ (cl/gcc), .NET, Java, Ollama, uv, conda, gh, ffmpeg, Tailscale | Pendiente | Pendiente | Según el bloque |

---

## 3. Capacidades y limitaciones

Leyenda: 🟢 local sin problema · 🟡 local con límites o cuidado térmico · 🔵 necesita servicios externos (API) · 🔴 necesita GPU en la nube

| Tarea | Clasificación | Comentario |
|---|---|---|
| Desarrollo de software | 🟢 | Editor, Git, tests. Carga ligera |
| Backend (FastAPI) y frontend (React) | 🟢 | Un servidor de desarrollo usa pocos recursos |
| Bases de datos (PostgreSQL) | 🟢 | Volumen personal: sin problema |
| Automatización (scripts, tareas Windows) | 🟢 | |
| Llamadas a LLM por API | 🔵 | Ligero en local; el coste es económico, no térmico |
| Modelos pequeños locales (1–4 B cuantizados) | 🟡 | Funcionan solo con CPU, pero cargan los 4 núcleos al 100 %. **Solo sesiones cortas y tras resolver el calor** |
| Modelos de 7–8 B locales | 🟡/🔴 | Caben en RAM cuantizados a 4 bits, pero son lentos (pocos tokens/s) y generan calor sostenido. No es plataforma de uso diario |
| Embeddings pequeños | 🟡 | Viables en CPU en lotes pequeños; alternativa por API |
| Investigación de IA (leer, prototipar, evaluar) | 🟢/🔵 | Experimentos pequeños en local; los grandes, fuera |
| Fine-tuning ligero (LoRA/QLoRA) | 🔴 | No es viable en este equipo. GPU en la nube de 24 GB+ por horas |
| Entrenamiento avanzado / preentrenamiento | 🔴 | Solo en la nube; preentrenar un LLM competitivo está fuera de un presupuesto personal |
| Redes neuronales didácticas (MLP, mini-transformer de caracteres) | 🟡 | Viable en CPU con ejecuciones cortas: ideal para aprender |
| Procesamiento de datos (pandas/Polars, CSV/Parquet de MB–pocos GB) | 🟢/🟡 | Hasta unos pocos GB en memoria; más allá, por fragmentos o DuckDB |
| Trading cuantitativo: datos y backtesting | 🟢/🟡 | Backtests vectorizados: bien. Optimizaciones masivas de parámetros: con límites o en la nube |
| Trading cuantitativo: ejecución | 🔵 | Requiere broker/API. **Solo paper trading** al principio |
| Edición audiovisual | 🟡 | Edición 1080p ligera con aceleración Intel Quick Sync. Renders largos o 4K = calor. Transcripción con Whisper: modelos pequeños en local o por API |
| Generación de imagen o vídeo con IA | 🔵/🔴 | Por API o GPU en la nube |
| Servidor siempre encendido (acceso desde iPhone 24/7) | 🟡 | El portátil tendría que estar encendido. Alternativa: VPS barato en una fase posterior |

---

## 4. Arquitectura propuesta

### Principios

1. **Monolito modular primero.** Un backend Python con módulos bien separados (core, router, memoria, agentes, misiones, permisos y los departamentos). Sin microservicios: un solo desarrollador y un portátil de 16 GB no necesitan esa complejidad. Las fronteras entre módulos permiten separar procesos más adelante si hace falta.
2. **Una sola base de datos** (PostgreSQL) para datos, memoria vectorial (pgvector), colas de trabajo y auditoría. Sin Redis, Kafka ni bases vectoriales aparte hasta que haya un motivo medido.
3. **Independiente del proveedor de modelos.** Ningún módulo llama directamente a un proveedor; todo pasa por el Model Router.
4. **Denegar por defecto.** Ninguna herramienta con efectos externos se ejecuta sin un permiso explícito.
5. **El portátil no es un servidor de cómputo.** Cómputo pesado → APIs o GPU en la nube.

### Componentes y tecnologías

| Componente | Responsabilidad | Tecnología propuesta | Alternativas relevantes | Justificación |
|---|---|---|---|---|
| **Backend** | API HTTP, autenticación, lógica | **Python + FastAPI**, Pydantic, SQLAlchemy 2 + Alembic | Django (más pesado), Node/NestJS | El ecosistema de IA, datos y quant es Python; FastAPI es asíncrono y tipado |
| **Frontend** | Chat, misiones, aprobaciones, paneles | **React + TypeScript + Vite**, instalable como **PWA** en el iPhone | Next.js (añade servidor que no necesitamos), app nativa Swift (más adelante, si hace falta) | Una sola base de código para escritorio e iPhone, sin App Store |
| **Tiempo real** | Respuestas en streaming, avisos de aprobación | **SSE** para el streaming de tokens; **WebSocket** para el agente de Windows | Solo polling | Estándar y suficiente |
| **Base de datos** | Datos, auditoría, colas | **PostgreSQL** (17/18, versión exacta en el Bloque 2) | SQLite (sin vectores ni concurrencia buena) | Una sola pieza fiable |
| **Memoria** | Recordar al usuario, hechos y contexto | PostgreSQL + **pgvector** (ver detalle abajo) | Qdrant, Chroma | Evita un segundo almacén |
| **Model Router** | Elegir modelo, reintentos, plan alternativo, presupuesto, registro de costes | **Capa propia y fina** (interfaz `generate()`/`embed()`), con adaptadores por proveedor (SDK oficiales, o LiteLLM como biblioteca de adaptadores) | OpenRouter (pasarela externa: dependencia y coste añadido) | Los modelos cambian cada pocos meses; el aislamiento es lo que perdura |
| **Motor de agentes** | Bucle "pensar → usar herramienta → observar", con límites | **Bucle propio** con registro de herramientas (esquemas JSON) y compatibilidad con **MCP** para herramientas externas | LangGraph, SDK de agentes de un proveedor | Los frameworks de agentes cambian mucho; un bucle propio es pequeño, depurable y sin dependencia de un proveedor |
| **Orquestador** | Clasificar la petición y decidir: respuesta directa, agente de departamento o misión | Módulo Python dentro del backend | — | Punto único de entrada |
| **Mission Engine** | Objetivos persistentes de varios pasos: plan, estados, puntos de control, presupuesto, programación | Tablas en PostgreSQL + **cola de trabajos en PostgreSQL** (`SELECT … FOR UPDATE SKIP LOCKED`, p. ej. *procrastinate*) + proceso *worker* | Celery + Redis, Temporal (excesivos ahora) | Sobrevive a reinicios sin infraestructura extra |
| **Agente de Windows** | Ejecutar acciones en el PC: abrir apps, leer y mover archivos en carpetas permitidas, consultar estado y temperatura | Servicio **Python** pequeño en Windows que se conecta **hacia fuera** al backend por WebSocket con token; **lista blanca** de acciones; usa PowerShell por debajo | .NET/C# (mejor integración nativa), Rust | No abre puertos; el backend nunca ejecuta comandos arbitrarios |
| **Acceso desde iPhone** | Usar STANLEY fuera de casa | **Tailscale** (red privada; nada expuesto a Internet) | Cloudflare Tunnel + Access, VPN WireGuard propia | Gratis para uso personal y sin abrir puertos del router |
| **Permisos** | Quién puede hacer qué y con qué confirmación | Módulo propio: niveles + políticas + aprobaciones + auditoría | — | Ver sección dedicada |
| **Pruebas** | Calidad | **pytest**, **Vitest**, **Playwright**, *evals* de agentes, GitHub Actions | — | Ver sección dedicada |
| **Observabilidad** | Saber qué pasa y cuánto cuesta | Logs JSON (**structlog**), tabla `model_calls`, `trace_id` por misión, panel en el frontend; **OpenTelemetry** más adelante | Langfuse (trazas de LLM, autoalojable), Grafana | Empezar simple y en la misma BD |
| **Brain Lab** | Evaluación, datasets, fine-tuning, modelos propios | Python + PyTorch + Hugging Face (transformers, PEFT, datasets); **llama.cpp/Ollama** para servir en local modelos pequeños cuantizados; GPU en la nube por horas | — | Ver sección dedicada |

### Memoria (detalle)

| Tipo | Qué guarda | Dónde | Cómo se usa |
|---|---|---|---|
| De trabajo | Mensajes recientes de la conversación | Contexto del prompt | Ventana deslizante |
| Episódica | Conversaciones completas y sus resúmenes | `conversations`, `messages`, `summaries` | Resúmenes periódicos para no gastar tokens |
| Semántica | Hechos ("Stanley usa Windows 11", "prefiere respuestas en español") | `memories` + embedding (pgvector) | Búsqueda por similitud + filtros por departamento |
| Procedimental | Cómo se hacen las cosas: plantillas de misión, *playbooks* | `playbooks` | El Mission Engine las reutiliza |
| Perfil | Preferencias explícitas | `user_profile` | Siempre en el contexto |

Reglas: la memoria **se puede ver, editar y borrar** desde el frontend. Los hechos se guardan con origen y fecha. Nada sensible (contraseñas, claves) entra jamás en memoria.

### Sistema de permisos

| Nivel | Ejemplos | Requisito |
|---|---|---|
| **N0 – Lectura** | Leer memoria, consultar datos de mercado, leer archivos del espacio de trabajo | Automático |
| **N1 – Escritura en sandbox** | Crear archivos en `~/stanley-workspace`, ejecutar backtests, borradores | Automático, auditado |
| **N2 – Acción local con efecto** | Abrir apps, mover archivos fuera del sandbox, ejecutar scripts aprobados | **Confirmación** en el frontend (o política "siempre permitir" revocable) |
| **N3 – Acción externa o irreversible** | Publicar en YouTube/TikTok/Facebook, enviar mensajes, **órdenes de trading reales**, pagos, comandos de administrador | **Confirmación cada vez** + segundo factor; algunas acciones **desactivadas por defecto** |
| **Prohibido** | Borrar masivamente, desactivar el antivirus, retirar fondos, actuar sobre sistemas no autorizados | No existe la herramienta |

Cada herramienta declara su nivel. El orquestador **no puede subir un nivel por su cuenta**. Todo queda en un registro de auditoría de solo añadir. Hay un **interruptor de parada** que congela misiones y agentes.

### Seguridad

- **Inyección de prompts:** el contenido externo (webs, correos, vídeos, documentos) se marca como *no confiable*. Si una herramienta con efectos se pide a raíz de contenido no confiable, siempre exige aprobación humana.
- **Secretos:** fuera del repositorio (`.env` ignorado por Git o el Administrador de credenciales de Windows; gestor de secretos más adelante). Claves de exchange/broker **sin permiso de retirada** y con lista blanca de IP si es posible.
- **Red:** ningún puerto abierto a Internet; acceso solo por Tailscale; HTTPS.
- **Autenticación:** usuario único con passkey/WebAuthn o contraseña fuerte + TOTP.
- **Dependencias:** versiones fijadas (lockfiles), revisión de vulnerabilidades en CI.
- **Copias de seguridad:** `pg_dump` diario cifrado + copia externa.
- **STANLEY CYBER:** solo defensa y sistemas propios o autorizados por escrito: inventario, revisión de configuración, parches, análisis de logs y de vulnerabilidades.

### Sistema de pruebas

| Capa | Herramienta | Qué verifica |
|---|---|---|
| Unitarias | pytest / Vitest | Lógica pura: permisos, router, cálculos quant |
| Integración | pytest + PostgreSQL de pruebas | API + BD + cola |
| Proveedor simulado | `FakeModelProvider` determinista | Agentes y misiones sin gastar dinero ni depender de la red |
| Extremo a extremo | Playwright | Flujos del frontend (chat, aprobación) |
| Evals de agentes | Conjunto de tareas de referencia con resultado esperado | Que un cambio de prompt o modelo no empeore la calidad |
| Quant | Backtests con datos fijos, pruebas fuera de muestra | Evitar sobreajuste y errores de anticipación (*look-ahead bias*) |
| CI | GitHub Actions | Todo lo anterior en cada push |

### Observabilidad

- Logs estructurados con `trace_id` que enlaza petición → misión → llamadas a modelos → herramientas.
- Tabla `model_calls`: proveedor, modelo, tokens, coste, latencia y error. **Presupuesto diario y mensual con corte automático.**
- Endpoint `/health` y panel simple: misiones activas, coste del mes, errores, **temperatura del portátil** (enviada por el agente de Windows; si supera un umbral, STANLEY pausa los trabajos locales).

### STANLEY BRAIN LAB (realista)

"Modelo propio" significa, de forma realista, **adaptar modelos de pesos abiertos** (LoRA/QLoRA, destilación), no preentrenar un LLM desde cero.

| Fase | Qué | Dónde |
|---|---|---|
| 0. Fundamentos | MLP en NumPy, mini-transformer de caracteres (pocos millones de parámetros) | Portátil, ejecuciones cortas |
| 1. Evaluación | Conjuntos de evaluación propios por departamento | Portátil + API |
| 2. Datos | Datasets curados a partir del uso de STANLEY (con filtrado de datos sensibles) | Portátil |
| 3. RAG y prompts | Mejoras sin entrenar | Portátil + API |
| 4. Fine-tuning ligero | QLoRA de modelos abiertos de 1–8 B | GPU en la nube (24–48 GB), por horas |
| 5. Despliegue | Cuantización (GGUF) y uso local o en un servidor pequeño | Portátil (modelos pequeños) |

Regla: **no se entrena nada sin una evaluación previa** que demuestre que mejora a la alternativa por API.

---

## 5. Diagrama de componentes

```mermaid
flowchart LR
  subgraph Clientes
    IP[iPhone - PWA]
    PC[Navegador en el PC]
  end
  subgraph Red privada Tailscale
    FE[Frontend React/TS]
    subgraph Backend FastAPI - monolito modular
      API[API + Auth]
      ORQ[Orquestador]
      ME[Mission Engine]
      AG[Motor de agentes]
      PERM[Permisos + Auditoría]
      MEM[Memoria]
      MR[Model Router]
      subgraph Departamentos
        CORE[CORE]
        QUANT[QUANT]
        DEV[DEV]
        MEDIA[MEDIA]
        CYBER[CYBER]
        LAB[BRAIN LAB]
      end
    end
    W[Worker - cola en Postgres]
    DB[(PostgreSQL + pgvector)]
    WA[Agente de Windows]
  end
  EXT[Proveedores de IA por API]
  GPU[GPU en la nube - por horas]
  BRK[Broker / datos de mercado]
  SOC[APIs de YouTube / TikTok / Facebook]

  IP --> FE
  PC --> FE
  FE -- HTTPS + SSE --> API
  API --> ORQ
  ORQ --> AG
  ORQ --> ME
  ME --> W
  W --> AG
  AG --> PERM
  AG --> MEM
  AG --> MR
  AG --> Departamentos
  MEM --> DB
  ME --> DB
  PERM --> DB
  MR --> EXT
  WA -- WebSocket saliente + token --> API
  QUANT --> BRK
  MEDIA --> SOC
  LAB -. trabajos manuales .-> GPU
```

Versión en texto:

```
iPhone/PC ──HTTPS/SSE──► Frontend ──► API ──► Orquestador ──┬─► Motor de agentes ──► Permisos ─► Herramientas
                                                            │          │                        ├─ Departamentos
                                                            │          ├─► Memoria ──┐          └─ Agente Windows (WS saliente)
                                                            │          └─► Model Router ──► APIs de IA
                                                            └─► Mission Engine ─► Cola (Postgres) ─► Worker
                                                                                  └──────────► PostgreSQL + pgvector
```

---

## 6. Mapa de matemáticas

Prioridad: **A** = imprescindible ya · **B** = cuando llegue el bloque indicado · **C** = avanzado o opcional.

| Área | Prioridad | Dónde se aplica | Bloque aproximado | Qué basta saber al principio |
|---|---|---|---|---|
| Aritmética (porcentajes, proporciones, redondeo) | **A** | Costes, riesgo por operación, rentabilidades | Ya | Porcentajes, interés compuesto |
| Álgebra (ecuaciones, funciones) | **A** | Fórmulas, programación en general | Ya | Despejar, funciones, exponentes y logaritmos |
| Lógica matemática | **A** | Condiciones, permisos, tests | 3–8 | Booleana, implicación, tablas de verdad |
| Matemáticas discretas | **B** | Grafos (misiones como DAG), conjuntos, combinatoria | 8–9 | Conjuntos, grafos, recursión |
| Algoritmos y estructuras de datos | **A/B** | Todo el código, colas, búsquedas | 3 en adelante | Listas, diccionarios, colas, árboles, Big-O |
| Probabilidad | **B** | Trading, ML, incertidumbre de los modelos | 13, 16 | Distribuciones, esperanza, independencia, Bayes |
| Estadística | **B** (crítica para QUANT) | Backtesting, métricas, evals | 13, 16 | Media, varianza, correlación, contraste de hipótesis, sobreajuste |
| Álgebra lineal | **B** | Embeddings (similitud coseno), redes neuronales, carteras | 7, 16 | Vectores, matrices, producto escalar |
| Cálculo | **C→B** | Gradientes y retropropagación, optimización | 16 | Derivadas, regla de la cadena, gradiente |
| Optimización | **C** | Entrenamiento, ajuste de estrategias, carteras | 13, 16 | Descenso de gradiente, función de pérdida |
| Geometría y trigonometría | **C** | Similitud coseno (intuición), señales de audio (Fourier) | 7, 14 | Ángulo entre vectores, seno y coseno básicos |
| Arquitectura de computadores | **B** | Entender RAM, CPU, GPU, cuantización, calor | 1, 16 | CPU/GPU, memoria, caché, coma flotante |
| Redes | **B** | HTTP, WebSocket, Tailscale, seguridad | 4, 10–11, 15 | TCP/IP, DNS, HTTP, TLS |
| Sistemas operativos | **B** | Procesos, permisos, agente de Windows, WSL | 2, 10 | Procesos, ficheros, usuarios, servicios |
| Bases de datos | **A** (en el Bloque 4) | Todo el sistema | 4, 7 | Modelo relacional, SQL, índices, transacciones |
| Inteligencia artificial (general) | **B** | Agentes, búsqueda, planificación | 8–9 | Agentes, búsqueda, heurísticas |
| Machine Learning | **C→B** | QUANT y BRAIN LAB | 13, 16 | Entrenamiento/validación/test, sobreajuste, métricas |
| Deep Learning | **C** | BRAIN LAB | 16 | Redes, atención, transformers, LoRA |
| Ciberseguridad | **B** | Todo el diseño; CYBER | 2, 11, 15 | Mínimo privilegio, autenticación, cifrado, modelado de amenazas |

**Ruta práctica:** programar desde el primer día. Las matemáticas se estudian **justo antes del bloque que las usa** y aplicadas a algo concreto (por ejemplo, la similitud coseno al construir la memoria; la estadística al construir el backtester).

---

## 7. Mapa de lenguajes

| Lenguaje | Función en STANLEY | Cuándo | Nivel necesario |
|---|---|---|---|
| **Python** | Backend, agentes, router, quant, Brain Lab | **Ya (Bloque 2–3)** | Alto |
| **SQL** | Esquema, consultas, memoria | Bloque 4 | Medio-alto |
| **Bash** | Trabajo en WSL2, scripts, CI | Bloque 2 | Básico-medio |
| **PowerShell** | Agente de Windows, diagnóstico, automatización | Bloques 2 y 10 | Medio |
| **HTML** | Estructura del frontend | Bloque 6 | Básico-medio |
| **CSS** | Estilos y diseño responsive para el iPhone | Bloque 6 | Básico-medio |
| **JavaScript** | Base del frontend | Bloque 6 (justo antes de TypeScript) | Medio |
| **TypeScript** | Frontend tipado | Bloque 6 en adelante | Medio |
| **C++** | Entender o modificar llama.cpp, extensiones de rendimiento | Opcional, después del Bloque 16 | Básico |
| **CUDA** | Kernels de GPU | **Solo si el Brain Lab lo exige**, en GPU en la nube. Muy probablemente innecesario: PyTorch ya lo resuelve | Básico |
| **Rust** | Posible reescritura del agente de Windows o de herramientas de rendimiento | Opcional; puede no necesitarse nunca | — |

Orden recomendado: **Python → SQL → Bash/PowerShell → HTML/CSS → JavaScript → TypeScript** → (opcionales: C++ → CUDA → Rust).

---

## 8. Tecnologías recomendadas (resumen)

| Área | Recomendación | Notas |
|---|---|---|
| Entorno de desarrollo | **WSL2 + Ubuntu** dentro de Windows, VS Code con extensión WSL | Más parecido a producción y a la documentación de IA. Alternativa: todo nativo en Windows |
| Python | Versión estable reciente compatible con PyTorch y las demás librerías (probablemente 3.12/3.13; se decide en el Bloque 2) + **uv** para entornos | |
| Node.js | LTS vigente | Solo para el frontend |
| BD | PostgreSQL + pgvector instalado en WSL2 | **Docker Desktop aplazado:** consume varios GB de RAM y CPU en un equipo de 16 GB con problemas térmicos. Se reconsidera para despliegue |
| Backend | FastAPI, SQLAlchemy 2, Alembic, Pydantic, structlog | |
| Frontend | React + TypeScript + Vite, PWA | |
| Cola | procrastinate (o tabla propia con SKIP LOCKED) | Sin Redis |
| LLM local | Ollama o llama.cpp, **solo** modelos pequeños y en sesiones cortas | Tras resolver el problema térmico |
| Acceso remoto | Tailscale | |
| CI | GitHub Actions | |
| Quant | pandas/Polars, NumPy, DuckDB, backtester propio sencillo; API de broker con **paper trading** | Evitar librerías abandonadas |
| Media | ffmpeg, Whisper (pequeño en local o por API), APIs oficiales de cada plataforma | Respetar las condiciones de uso de cada plataforma |

---

## 9. Estimación de costos y recursos

**Órdenes de magnitud, no precios cerrados.** Los precios de IA y nube cambian a menudo: se verifican antes de contratar nada (y no se contrata nada en este bloque).

| Concepto | Necesario | Rango orientativo | Comentario |
|---|---|---|---|
| Software base (Python, Git, Node, VS Code, PostgreSQL, WSL2) | Sí | 0 € | Gratuito |
| APIs de modelos de IA (uso personal) | Sí | ~10–60 €/mes | **Límite de gasto mensual en el router** y en el panel de cada proveedor |
| Tailscale (personal) | Recomendado | 0 € | Plan gratuito personal |
| GitHub (repositorio privado + Actions) | Sí | 0 € en uso moderado | Límite de minutos de CI del plan gratuito |
| GPU en la nube (Brain Lab, fase 4) | Más adelante | ~0,3–1 €/h (24 GB); ~1,5–4 €/h (A100/H100) | Sesiones puntuales: un QLoRA pequeño suele ser cuestión de horas |
| VPS para tener STANLEY disponible 24/7 | Opcional | ~5–20 €/mes | Solo si se necesita acceso con el portátil apagado |
| Datos de mercado | Según la estrategia | 0 € (datos del broker o gratuitos) – 100 €+/mes | Empezar gratis |
| Mantenimiento térmico (limpieza, pasta térmica) | **Recomendado** | 0–60 € | Técnico o tú mismo si te sientes capaz |
| Ampliación a 32 GB de RAM | Opcional | ~50–120 € | Útil para Docker o modelos locales; **no soluciona el calor** |
| Copias de seguridad (disco externo o nube) | Sí | ~50 € una vez, o 2–5 €/mes | |
| **Tiempo** | — | 16 bloques; varios meses a ritmo personal | El recurso más limitado |

---

## 10. Riesgos y soluciones

| Riesgo | Impacto | Solución |
|---|---|---|
| Sobrecalentamiento y apagados | Pérdida de trabajo, daño al hardware, corrupción de la BD | Diagnóstico de eventos, limpieza, BIOS al día (tras aprobación), base firme, perfil térmico de Dell; **nada de cargas pesadas en local**; PostgreSQL con copias; el agente vigila la temperatura y pausa trabajos |
| GPU sin CUDA | Sin entrenamiento local | GPU en la nube por horas; Brain Lab centrado en evaluación y datos |
| 16 GB de RAM | Docker + navegador + IDE + modelo local no caben a la vez | Docker aplazado; modelos locales pequeños y de uno en uno; ampliación de RAM opcional |
| Windows 10 sin soporte (si aplica) | Vulnerabilidades | Decidir en el Bloque 2: Windows 11 o ESU |
| Inyección de prompts | Un agente ejecuta acciones dictadas por contenido malicioso | Permisos por niveles, contenido no confiable marcado, aprobación humana en N2/N3 |
| Filtración de claves | Pérdida de dinero o cuentas | Secretos fuera del repositorio, claves sin permiso de retirada, 2FA en todo |
| Pérdidas por trading automatizado | Pérdida económica real | **Solo paper trading** hasta tener backtests fuera de muestra y aprobación explícita; límites de pérdida; nunca autonomía total con dinero real |
| Riesgo legal en CYBER | Delito si se actúa sobre sistemas ajenos | Solo sistemas propios o autorizados por escrito; las herramientas ofensivas no forman parte del alcance |
| Políticas de redes sociales | Bloqueo de cuentas | APIs oficiales, publicación siempre con aprobación, sin bots de interacción masiva |
| Costes de API descontrolados | Factura inesperada | Presupuesto con corte automático, alertas, modelos baratos por defecto |
| Dependencia de proveedores | Cambios de precio o cierre de un modelo | Model Router con varios proveedores y evals para cambiar de modelo con datos |
| Obsolescencia | Frameworks de agentes y modelos cambian cada pocos meses | Capas propias finas; dependencias estables (Postgres, FastAPI, React); evitar bloquearse con un SDK de agentes |
| **Construir demasiado a la vez** | Proyecto que nunca funciona entero | **Rebanadas verticales:** CORE completo antes que cualquier departamento; un departamento por bloque; "definición de terminado" con tests en cada bloque; lista de "ahora no" |
| Disponibilidad (portátil apagado = sin STANLEY en el iPhone) | Acceso limitado | Aceptarlo al principio; VPS opcional más adelante |
| Privacidad de la memoria | Datos personales enviados a proveedores | Filtros antes de enviar, memoria editable, elegir proveedores con política de no entrenar con tus datos |

---

## 11. Hoja de ruta de los 16 bloques

| # | Bloque | Entregable principal | Criterio de terminado |
|---|---|---|---|
| 1 | **Diagnóstico y arquitectura** (este) | Este informe + script de diagnóstico | Datos del equipo verificados y arquitectura aprobada |
| 2 | Estabilidad y entorno de desarrollo | Equipo estable; WSL2, Python, Git, Node, VS Code y PostgreSQL instalados **con tu aprobación** | Todas las herramientas responden con `--version`; sin apagados en uso normal |
| 3 | Esqueleto del repositorio y calidad | Estructura del monorepo, convenciones, linters, pytest, CI, logs estructurados | CI en verde con un test real |
| 4 | Backend y base de datos | FastAPI + PostgreSQL + migraciones + autenticación de usuario único | API protegida con tests de integración |
| 5 | Model Router | Adaptadores de 2+ proveedores, proveedor simulado, registro de costes y presupuesto | Cambio de proveedor por configuración; corte por presupuesto probado |
| 6 | STANLEY CORE: chat + frontend | Chat con streaming en el navegador | Conversación persistente de extremo a extremo |
| 7 | Memoria | pgvector, resúmenes, hechos editables | Recupera hechos relevantes; evals básicas |
| 8 | Motor de agentes + permisos | Bucle de herramientas, niveles N0–N3, aprobaciones, auditoría | Una acción N2 exige aprobación (test) |
| 9 | Orquestador + Mission Engine | Misiones de varios pasos, cola, programación, interruptor de parada | Una misión sobrevive a un reinicio |
| 10 | Agente de Windows | Servicio con lista blanca + telemetría térmica | Acciones aprobadas funcionan; las no listadas se rechazan |
| 11 | Acceso desde iPhone | PWA + Tailscale + endurecimiento de la autenticación | Uso desde el iPhone fuera de casa sin puertos abiertos |
| 12 | STANLEY DEV | Herramientas de código: repositorios, tests, revisión | Tarea de desarrollo guiada de principio a fin |
| 13 | STANLEY QUANT | Datos, backtester, métricas, paper trading | Backtest reproducible + paper trading con límites |
| 14 | STANLEY MEDIA | Investigación, guiones, transcripción, calendario y publicación con aprobación | Flujo de idea a borrador aprobado |
| 15 | STANLEY CYBER | Inventario, revisión de configuración y parches, análisis de logs propios | Informe de seguridad del propio equipo |
| 16 | STANLEY BRAIN LAB + consolidación | Evals, datasets, primer QLoRA en la nube, revisión global | El modelo adaptado supera la referencia en su eval, o se documenta por qué no |

---

## 12. Tareas para el siguiente bloque (solo cuando lo autorices)

**Antes de empezar el Bloque 2 (tú):**

1. Ejecutar `diagnostico-stanley.ps1` y enviarme `diagnostico.txt`.
2. Comprobación física sin carga: ¿el ventilador hace ruido o no gira? ¿Las rejillas tienen polvo? ¿Usas el portátil sobre superficies blandas? ¿El cargador es original de Dell?
3. Decirme cuándo ocurren los apagados: ¿con carga o en reposo? ¿Con batería o enchufado?
4. Confirmar si el repositorio `mi-mente` será el de STANLEY o prefieres uno nuevo.

**Tareas del Bloque 2 (propuesta, pendiente de aprobación):**

1. Completar las secciones 1 y 2 de este informe con los datos reales.
2. Plan térmico: limpieza, revisión de la versión de BIOS y del perfil térmico de Dell (proponer, no aplicar sin permiso).
3. Decidir: Windows 10 → 11 (si aplica), WSL2 sí/no, versión de Python, Docker sí/no.
4. Lista cerrada de instalaciones con versión, origen oficial y motivo; instalarlas una a una con tu aprobación.
5. Seguridad base: 2FA en GitHub y correo, gestor de contraseñas, copia de seguridad antes de instalar.
6. Elegir 1–2 proveedores de IA iniciales y fijar un **presupuesto mensual máximo**.
7. Crear la carpeta de trabajo de STANLEY y verificar que Git funciona contra el repositorio.

---

*Fin del Bloque 1. No se ha instalado, borrado ni modificado nada en tu equipo. Espero tu autorización para continuar.*
