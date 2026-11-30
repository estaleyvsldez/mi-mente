# Arquitectura de STANLEY IA

Índice técnico del proyecto: qué existe hoy, cómo encaja y cómo crecerá. El diseño completo y razonado está en [`bloque-01/INFORME-BLOQUE-01.md`](bloque-01/INFORME-BLOQUE-01.md); el detalle de cada subsistema, en [`docs/dev/`](docs/dev/).

## 1. Estado actual (versión 0.3.0)

| Subsistema | Módulo | Estado | Documento |
|---|---|---|---|
| Núcleo: configuración, permisos N0–N3, auditoría, almacenamiento | `stanley.kernel` | Implementado y probado (Bloque 3, E0) | [docs/dev/arquitectura.md](docs/dev/arquitectura.md) |
| Carga de `.env` | `stanley.kernel.env` | Implementado y probado (Bloque 4) | [DEVELOPMENT.md §5](DEVELOPMENT.md) |
| Catálogo de lenguajes y herramientas, plugins y detección | `stanley.catalog`, `stanley.languages`, `stanley.tools`, `stanley.plugins` | Implementado y probado (Bloque 3, E1) | [docs/dev/lenguajes.md](docs/dev/lenguajes.md) |
| Validación del entorno | `stanley.devenv` | Implementado y probado (Bloque 4) | [DEVELOPMENT.md](DEVELOPMENT.md) |
| CLI | `stanley.cli` | `--version`, `dev doctor/languages/tools/verify`, `audit verify`, `permissions` | [README.md](README.md) |
| Sandbox, análisis, pruebas, edición, depuración, evaluación, modelos | — | **Pendiente** (Bloque 3, E2–E8) | [bloque-03/PLAN-BLOQUE-03.md](bloque-03/PLAN-BLOQUE-03.md) |
| Backend, frontend, memoria, Model Router, agentes, departamentos | — | **Pendiente** (bloques posteriores) | Bloque 1 |

```mermaid
flowchart TB
  CLI[stanley CLI] --> DEV[devenv: verify]
  CLI --> SVC[tools.service]
  SVC --> CAT[catalog + languages + plugins]
  SVC --> DISC[tools.discovery]
  DEV --> K
  SVC --> K
  subgraph K[kernel]
    CFG[config + .env] --> PERM[permisos N0-N3]
    PERM --> AUD[auditoría encadenada]
    STO[(DocumentStore: SQLite)]
  end
```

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
| **Servicios locales (backend)** | Paquete `stanley.api` (FastAPI) que usa `Kernel` para permisos, auditoría y almacenamiento | Ligero: un proceso de pocos cientos de MB |
| **Bases de datos** | Nueva implementación de `DocumentStore` (`PostgresStore`, `jsonb`) + migración | PostgreSQL nativo o en WSL2; mismas pruebas de contrato que `SQLiteStore` |
| **Modelos de IA** | Interfaz de modelos y Model Router (Bloque 3, E7, y Bloque 1) | Inferencia por API o en la nube. En local, solo modelos pequeños cuantizados y en sesiones cortas (riesgo térmico) |
| **GPU / CUDA** | Proveedores de cómputo remoto (alquiler por horas) detrás de la misma interfaz | **La Iris Xe no admite CUDA.** No se instala CUDA en el Dell. Se activará solo si hay una GPU NVIDIA compatible (comprobable con `stanley dev tools` → `nvidia-smi`) |
| **Contenedores** | Motor de sandbox intercambiable (`bwrap` / `docker` / `local`, Bloque 3 E2) | **Docker no se instala** hasta que se demuestre necesario: consume RAM y genera calor. Primero bubblewrap en WSL2 |
| **APIs externas** | Adaptadores detrás de interfaces + secretos en `.env` / almacén de credenciales; acciones externas = N3 | Límites de gasto en el router; nunca claves en Git |
| **Sistemas distribuidos** | Cola de trabajos en PostgreSQL (`SKIP LOCKED`) e idempotencia | Sin Redis ni Kafka hasta que haya una necesidad medida |
| **Agentes autónomos** | Contratos de STANLEY CODER (Bloque 3, E7) + motor de agentes (bloque posterior) sobre `PermissionGuard` | Toda acción con efecto pasa por permisos y auditoría |
| **Nuevos lenguajes y herramientas** | Plugins (`stanley.plugins`) | Ya disponible: [docs/dev/nuevo-lenguaje.md](docs/dev/nuevo-lenguaje.md) |

## 4. Restricciones de hardware asumidas

| Recurso | Valor (ficha pública; **sin verificar en el equipo**) | Consecuencia de diseño |
|---|---|---|
| CPU | 4 núcleos / 8 hilos, con antecedentes de sobrecalentamiento | Sin cargas sostenidas en local; la detección de herramientas usa como máximo 6 hilos, con tiempos límite |
| RAM | 16 GB | Sin Docker Desktop por defecto; un solo servicio local; nada de LLM grandes |
| GPU | Intel Iris Xe integrada | Sin CUDA; el entrenamiento y el fine-tuning se hacen en la nube |
| Disco | SSD (capacidad por verificar) | Datos locales pequeños (SQLite); copias de seguridad de `~/.stanley` |
