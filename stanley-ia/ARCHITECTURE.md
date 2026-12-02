# Arquitectura de STANLEY IA

Índice técnico del proyecto: qué existe hoy, cómo encaja y cómo crecerá. El diseño completo y razonado está en [`bloque-01/INFORME-BLOQUE-01.md`](bloque-01/INFORME-BLOQUE-01.md); el detalle de cada subsistema, en [`docs/dev/`](docs/dev/).

## 1. Estado actual (versión 0.12.0)

| Subsistema | Módulo | Estado | Documento |
|---|---|---|---|
| Núcleo: configuración, permisos N0–N3, auditoría, almacenamiento | `stanley.kernel` | Implementado y probado (Bloque 3, E0) | [docs/dev/arquitectura.md](docs/dev/arquitectura.md) |
| Carga de `.env` | `stanley.kernel.env` | Implementado y probado (Bloque 4) | [DEVELOPMENT.md §5](DEVELOPMENT.md) |
| Catálogo de lenguajes y herramientas, plugins y detección | `stanley.catalog`, `stanley.languages`, `stanley.tools`, `stanley.plugins` | Implementado y probado (Bloque 3, E1) | [docs/dev/lenguajes.md](docs/dev/lenguajes.md) |
| Validación del entorno | `stanley.devenv` | Implementado y probado (Bloque 4) | [DEVELOPMENT.md](DEVELOPMENT.md) |
| **Backend: API REST v1** | `stanley.backend.api` | Implementado y probado con el servidor real (Bloque 5) | [API_DOCUMENTATION.md](API_DOCUMENTATION.md) |
| **Backend: persistencia** | `stanley.backend.db`, `repositories`, `services` | 10 tablas, Alembic, transacciones (Bloque 5) | [DATABASE.md](DATABASE.md) |
| **Contratos entre módulos** | `stanley.contracts` | 10 contratos (+ `MissionMemory`, `DevProjects`, `QuantLab` y `MediaStudio`, aditivos); `core`, `cyber`, `model_router`, `memory`, `mission_engine`, `computer`, `dev`, `quant` y `media` registrados (`available`); `brain_lab` `not_implemented` | [API_DOCUMENTATION.md §6](API_DOCUMENTATION.md) |
| **STANLEY CYBER** | `stanley.cyber` (+ `backend/api/routers/cyber.py`) | Fases 1–3 hechas; 4 y 8 parciales; 5–7 pendientes | [docs/dev/cyber.md](docs/dev/cyber.md) |
| **STANLEY CORE** | `stanley.core` (+ `backend/core_tools.py`, `backend/api/routers/core.py`) | Implementado y probado (Bloque 7); reglas deterministas + Model Router como proveedor | [docs/core/CORE_ARCHITECTURE.md](docs/core/CORE_ARCHITECTURE.md) |
| **STANLEY MODEL ROUTER** | `stanley.router` (+ `backend/api/routers/model_router.py`) | Implementado y probado (Bloque 8); 0 proveedores realmente conectados (sin claves) | [docs/router/MODEL_ROUTER.md](docs/router/MODEL_ROUTER.md) |
| **STANLEY MEMORY** | `stanley.memory` (+ `backend/api/routers/memory.py`, `backend/ui/`) | Implementado y probado (Bloque 9); BD del backend, sin depender de proveedores | [docs/memory/MEMORY_ARCHITECTURE.md](docs/memory/MEMORY_ARCHITECTURE.md) |
| **MISSION ENGINE** | `stanley.missions` (+ `backend/api/routers/missions.py`) | Implementado y probado (Bloque 10); agentes con herramientas reales, sin modelos conectados | [docs/missions/MISSION_ENGINE.md](docs/missions/MISSION_ENGINE.md) |
| **COMPUTER ENGINE** | `stanley.computer` (+ `backend/api/routers/computer.py`) | Implementado y probado (Bloque 11); contrato `ComputerAgent` registrado | [docs/computer/COMPUTER_ENGINE.md](docs/computer/COMPUTER_ENGINE.md) |
| **SECURITY ENGINE** | `stanley.security`, `stanley.kernel.actors` (+ middleware, routers `auth`/`security`) | Implementado y probado (Bloque 12); sesión y permisos en toda la API | [docs/security/SECURITY_ENGINE.md](docs/security/SECURITY_ENGINE.md) |
| **STANLEY DEV** | `stanley.dev` (+ `backend/api/routers/dev.py`, `backend/ui/desarrollo.*`) | Implementado y probado (Bloque 13): idea → software verificado para aplicaciones web de datos; proyectos existentes (análisis, pruebas, depuración, revisión, Git). Todo a través del COMPUTER ENGINE | [docs/dev-engine/DEV_ENGINE.md](docs/dev-engine/DEV_ENGINE.md) |
| **STANLEY QUANT** | `stanley.quant` (+ `backend/api/routers/quant.py`, `backend/ui/quant.*`) | Implementado y probado (Bloque 14): datos importados con procedencia, análisis técnico y de mercado, order flow, opciones, macro, estrategias, backtest, walk-forward, Research Lab, diario, alertas, riesgo y ejecución **simulada**. Sin proveedores de datos ni brokers conectados | [docs/quant/QUANT_ENGINE.md](docs/quant/QUANT_ENGINE.md) |
| **STANLEY MEDIA** | `stanley.media` (+ `backend/api/routers/media.py`, `backend/ui/media.*`) | Implementado y probado (Bloque 15): planificación, investigación con fuentes, guiones, producción real con ffmpeg vía COMPUTER ENGINE (edición no destructiva, audio, subtítulos, miniaturas, reutilización), voz local en inglés, SEO, publicaciones preparadas, analítica y monetización. Sin proveedores de IA ni de redes conectados | [docs/media/MEDIA_ENGINE.md](docs/media/MEDIA_ENGINE.md) |
| **Interfaz web** | `backend/ui/` (`/media`, `/quant`, `/desarrollo`, `/memoria`, `/misiones`, `/ordenador`, `/seguridad`, `/acceso`) | Secciones de los Bloques 9-15 con sesión compartida; el frontend completo (Bloque 6) sigue pendiente | [docs/memory/MEMORY_API.md](docs/memory/MEMORY_API.md) |
| **Permisos de los datos locales** | `stanley.kernel.fs` | `STANLEY_HOME` 0700 y archivos sensibles 0600 en POSIX (hallazgo de CYBER) | [docs/dev/cyber.md](docs/dev/cyber.md) |
| CLI | `stanley.cli` | `--version`, `dev doctor/languages/tools/verify`, `audit verify`, `permissions`, `backend serve/migrate/status` | [README.md](README.md) |
| Análisis, pruebas, edición, depuración y revisión de proyectos | `stanley.dev` | **Implementado en STANLEY DEV (Bloque 13)**, sobre el sandbox del Bloque 12. Las fases E2–E8 del Bloque 3 como herramientas sueltas de la CLI no se construyeron por separado | [docs/dev-engine/DEV_ENGINE.md](docs/dev-engine/DEV_ENGINE.md) |
| Frontend completo (Bloque 6 no construido), agentes, departamentos | — | **Pendiente**: sus contratos ya existen | Bloque 1 |

```mermaid
flowchart TB
  CLIENT[Cliente HTTP / futuro frontend] -->|HTTPS local + JSON| API
  CLI[stanley CLI] --> DEV[devenv: verify]
  CLI --> SVC[tools.service]
  CLI -->|backend serve/migrate/status| API
  subgraph BE[backend]
    API[api: routers v1 + middleware + errores] --> SERV[services: lógica + actividad]
    SERV --> REPO[repositories: SQLAlchemy]
    REPO --> DB[(SQLite → PostgreSQL)]
    MIG[Alembic] --> DB
    API --> CON[contracts: 9 módulos, not_implemented]
  end
  SVC --> CAT[catalog + languages + plugins]
  API --> K
  DEV --> K
  SVC --> K
  subgraph K[kernel]
    CFG[config + .env] --> PERM[permisos N0-N3]
    PERM --> AUD[auditoría encadenada]
    STO[(DocumentStore: SQLite)]
  end
```

Capas del backend y responsabilidad única de cada una:

| Capa | Paquete | Responsabilidad |
|---|---|---|
| API | `backend/api/routers/*` | HTTP: rutas, validación (Pydantic), códigos de estado, sobre de respuesta |
| Middleware | `backend/api/middleware.py` | `request_id`, cabeceras de seguridad, límite de peticiones, token, tamaño del cuerpo |
| Errores | `backend/api/errors.py`, `backend/errors.py` | Traducción centralizada a `{"error": …}` sin filtrar datos |
| Esquemas | `backend/schemas/*` | Contratos de entrada y salida; rechazo de secretos y de campos desconocidos |
| Servicios | `backend/services/*` | Reglas de negocio, borrado controlado, máquina de estados, registro de actividad |
| Repositorios | `backend/repositories/*` | Consultas sin SQL escrito a mano; integridad → 409 |
| Base de datos | `backend/db/*`, `backend/migrations/*` | Modelos, sesiones, transacciones, migraciones |
| Configuración | `backend/config.py` | `BackendSettings` sobre `kernel.Settings` + `.env`; vista pública sin secretos |

**Principios** (vigentes desde el Bloque 1):
1. Monolito modular.
2. Denegar por defecto.
3. Las herramientas verifican; el modelo propone.
4. Dependencias mínimas.
5. Nada se da por terminado sin pruebas.

## 2. Infraestructura de desarrollo (Bloque 4)

| Capa | Herramienta | Archivo |
|---|---|---|
| Control de versiones | Git + GitHub | `.gitignore` (raíz y proyecto), `.gitattributes`, [DEVELOPMENT.md §3](DEVELOPMENT.md) |
| Editor | VS Code + EditorConfig | `.vscode/`, `.editorconfig` |
| Entorno | `venv` + dependencias bloqueadas con hashes | `requirements/dev.lock.txt`, `scripts/setup-dev.{ps1,sh}` |
| Calidad | ruff (lint, formato, imports, nombres, seguridad, complejidad), mypy estricto | `pyproject.toml` |
| Pruebas | pytest + pytest-cov (≥ 85 %), JUnit | `pyproject.toml`, `tests/` |
| Seguridad | detect-secrets, pip-audit, `stanley dev verify` | `.secrets.baseline`, `.pre-commit-config.yaml` |
| Hooks | pre-commit (commit: secretos, lint, formato, tipos; push: pruebas) | `.pre-commit-config.yaml` |
| CI | GitHub Actions: `quality` (Ubuntu y Windows × 3.12 y 3.13), `security`, `setup` | `.github/workflows/stanley-ci.yml` |

## 3. Escalabilidad: cómo se incorporará cada elemento futuro

Cada incorporación entra por un **punto de extensión ya definido**, sin rehacer lo existente.

| Elemento futuro | Punto de extensión | Condición previa / restricción del Dell |
|---|---|---|
| **Servicios locales (backend)** | **Hecho (Bloque 5):** `stanley.backend`. Un proceso uvicorn ligero en `127.0.0.1` | Medido en el contenedor: arranque en menos de 1 s |
| **Bases de datos** | `STANLEY_DATABASE_URL=postgresql+psycopg://…` + `pip install .[postgres]` + `stanley backend migrate`. El núcleo: `PostgresStore` para `DocumentStore` | PostgreSQL nativo o en WSL2. **No probado aún contra un servidor real** |
| **Modelos de IA** | Interfaz de modelos y Model Router (Bloque 3, E7, y Bloque 1) | Inferencia por API o en la nube. En local, solo modelos pequeños cuantizados y en sesiones cortas (riesgo térmico) |
| **GPU / CUDA** | Proveedores de cómputo remoto (alquiler por horas) detrás de la misma interfaz | **La Iris Xe no admite CUDA.** No se instala CUDA en el Dell. Se activará solo si hay una GPU NVIDIA compatible (comprobable con `stanley dev tools` → `nvidia-smi`) |
| **Contenedores** | Motor de sandbox intercambiable (`bwrap` / `docker` / `local`, Bloque 3 E2) | **Docker no se instala** hasta que se demuestre necesario: consume RAM y genera calor. Primero bubblewrap en WSL2 |
| **APIs externas** | Adaptadores detrás de interfaces + secretos en `.env` / almacén de credenciales; acciones externas = N3 | Límites de gasto en el router; nunca claves en Git |
| **Sistemas distribuidos** | Cola de trabajos en PostgreSQL (`SKIP LOCKED`) e idempotencia | Sin Redis ni Kafka hasta que haya una necesidad medida |
| **Agentes autónomos** | `stanley.contracts` (CORE, Mission Engine, COMPUTER…) + contratos de STANLEY CODER (Bloque 3, E7) sobre `PermissionGuard` | Toda acción con efecto pasa por permisos y auditoría |
| **Módulos de STANLEY** | Implementar el `Protocol` de `stanley.contracts` y registrarlo con `ModuleRegistry.register()` (comprueba el contrato) | Cada módulo en su bloque |
| **Nuevos lenguajes y herramientas** | Plugins (`stanley.plugins`) | Ya disponible: [docs/dev/nuevo-lenguaje.md](docs/dev/nuevo-lenguaje.md) |

## 4. Restricciones de hardware asumidas

| Recurso | Valor (ficha pública; **sin verificar en el equipo**) | Consecuencia de diseño |
|---|---|---|
| CPU | 4 núcleos / 8 hilos, con antecedentes de sobrecalentamiento | Sin cargas sostenidas en local; la detección de herramientas usa como máximo 6 hilos, con tiempos límite |
| RAM | 16 GB | Sin Docker Desktop por defecto; un solo servicio local; nada de LLM grandes |
| GPU | Intel Iris Xe integrada | Sin CUDA; el entrenamiento y el fine-tuning se hacen en la nube |
| Disco | SSD (capacidad por verificar) | Datos locales pequeños (SQLite); copias de seguridad de `~/.stanley` |
