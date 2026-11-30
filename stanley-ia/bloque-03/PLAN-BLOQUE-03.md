# STANLEY IA — Bloque 3: informe de estado y plan por etapas

**Estado:** propuesta para revisión · **Fecha:** 2026-11-30
**Siguiente paso:** esperar autorización para iniciar la **Etapa E0**. Todavía no se ha escrito código del Bloque 3.

---

## 1. Informe de estado del proyecto

### 1.1 Contenido del repositorio `estaleyvsldez/mi-mente`

| Ruta | Qué es | Estado |
|---|---|---|
| `stanley-ia/bloque-01/INFORME-BLOQUE-01.md` | Diagnóstico (pendiente de datos reales) + arquitectura propuesta | Documento. **Ningún componente de la arquitectura está implementado** |
| `stanley-ia/bloque-01/diagnostico-stanley.ps1` | Script de diagnóstico de solo lectura para Windows | Escrito, **sin ejecutar** (falta `diagnostico.txt` de tu Dell) |
| `stanley-ia/bloque-02/PENSUM-BLOQUE-02.md` | Pensum académico | Documento. Las unidades de estudio no se han generado aún |
| `frente-de-ceniza/` | Juego de navegador independiente (HTML/JS) | **No pertenece a STANLEY. No se tocará** |
| `README.md`, `.gitattributes` | Raíz del repositorio | Sin cambios |

### 1.2 Funcionalidades terminadas de bloques anteriores

| Componente (diseño del Bloque 1) | ¿Existe código? |
|---|---|
| Backend FastAPI, frontend, PostgreSQL, memoria | No |
| Model Router | No |
| Motor de agentes, orquestador, Mission Engine | No |
| Sistema de permisos y auditoría | No |
| Agente de Windows | No |
| Pruebas automáticas, CI | No |

**Conclusión:** no hay ningún código de STANLEY. No hay nada que sobrescribir ni duplicar, pero tampoco hay base sobre la que apoyarse: el Bloque 3 tendrá que crear el **núcleo mínimo** que necesita (ver la incompatibilidad 1).

### 1.3 Entorno donde se desarrollará y probará

El trabajo se hace en un **contenedor Linux en la nube** (no en tu Dell). Herramientas detectadas en él con comandos de solo lectura:

| Categoría | Disponible | No disponible |
|---|---|---|
| Python | Python 3.13.18, uv 0.11, pip, pytest 9.1, ruff 0.16, mypy 2.3, pyright 1.1.414, pydantic 2.13; SQLite 3.53 (módulo de Python) | — |
| JS/TS | Node 22.23, npm 10.9, TypeScript (tsc) 6.0, ESLint 10.1 | — |
| SQL | Cliente `psql` 16; SQLite (módulo de Python) | Servidor PostgreSQL no comprobado; CLI `sqlite3` |
| Nivel 2 | gcc/g++ 13.3, clang 18, Java (javac), Go 1.24, Rust 1.97/cargo | .NET (C#) |
| Nivel 3 | PHP 8.3, Bash 5.2 | Kotlin, Swift, R, PowerShell (`pwsh`) |
| Git | git 2.43, gh 2.89 | — |
| Aislamiento | `unshare` (espacios de nombres: funciona), `prlimit` (límites: funciona), `systemd-run`, cgroups v1 | **bubblewrap**, nsjail, firejail, podman. **Docker:** el cliente existe, pero **no hay demonio** en ejecución |

Máquina: Ubuntu 24.04, 4 CPU, ~15 GB de RAM, usuario root.

**Tu Dell sigue sin diagnosticar.** No sé qué herramientas tiene instalada. Todo lo que se construya **detectará** las herramientas disponibles en lugar de suponerlas.

### 1.4 Hallazgo de seguridad

El repositorio `mi-mente` es **público** (`private: false`). Todo lo que se suba es visible para cualquiera. Consecuencias:
- Nunca se subirán secretos, `diagnostico.txt`, datos de memoria ni registros de ejecución.
- La decisión de seguir en este repositorio o pasar a uno privado es tuya (ver la decisión D4).

---

## 2. Incompatibilidades arquitectónicas y propuestas de solución

| # | Incompatibilidad | Propuesta |
|---|---|---|
| **1** | El Bloque 3 necesita permisos, auditoría, almacenamiento y configuración, que según el Bloque 1 pertenecen a STANLEY CORE, y CORE no existe | Crear un **núcleo mínimo** `stanley.kernel` (configuración, permisos N0–N3, auditoría, almacenamiento, errores) **con el diseño del Bloque 1**, para que CORE lo **reutilice** después en lugar de duplicarlo. No se construye nada más de CORE |
| **2** | El Bloque 1 aplazó Docker por el poco margen de RAM y el calor del Dell, pero el Bloque 3 exige ejecutar código aislado | **Sandbox con motores intercambiables** (ver §4.3):<br>• **bubblewrap** (Linux/WSL2, ligero, sin demonio) como motor principal.<br>• **Docker** como motor opcional.<br>• Motor **`local`** solo para herramientas de confianza (linters, parsers).<br>En **Windows nativo no se ejecutará código no confiable**: no existe un aislamiento ligero equivalente (los Job Objects limitan CPU y memoria, pero no archivos ni red). En Windows se usará el motor de WSL2 cuando exista |
| **3** | El Bloque 1 eligió PostgreSQL, pero no hay servidor de PostgreSQL configurado | **Interfaz de almacenamiento** con implementación **SQLite** (incluida en Python, sin instalar nada) para el historial de pruebas, ejecuciones y auditoría. El adaptador de PostgreSQL se añade cuando se construya el backend; los datos se migran con un script |
| **4** | El Bloque 3 pide "crear y modificar código"; la generación *inteligente* requiere un modelo de lenguaje, y no hay Model Router ni proveedor configurado | Separar dos cosas:<br>• **Motor de edición** (real, determinista: crear y modificar archivos con verificación y vuelta atrás).<br>• **Generador de código** (interfaz + proveedor simulado para pruebas + adaptadores reales que solo se activan cuando elijas proveedor y presupuesto).<br>**No declararé terminada la generación inteligente mientras no haya un modelo real conectado** |
| **5** | Compatibilidad con Windows, pero se desarrolla en Linux | Rutas y procesos con abstracciones multiplataforma (`pathlib`, `subprocess` sin shell) y pruebas en **GitHub Actions con Windows y Ubuntu**. Al ser el repositorio público, los minutos de Actions son gratuitos en los runners estándar (comprobar al activarlo) |
| **6** | El Bloque 2 definió formación, no el entorno; el Dell no tiene aún entorno de desarrollo | No afecta a E0–E8 (se desarrolla en la nube). Para usar STANLEY en el Dell habrá que preparar el entorno en un bloque futuro |

---

## 3. Principios del diseño

1. **El núcleo no conoce lenguajes concretos.** Cada lenguaje es una *descripción* (`LanguageSpec`) más *adaptadores de herramientas* que se registran. Añadir un lenguaje = añadir un archivo, sin tocar el núcleo.
2. **La verificación la hacen las herramientas, no el modelo.** AST, compiladores, linters, type checkers y tests deciden si el código es correcto. El modelo propone; las herramientas verifican.
3. **Nada se da por hecho sin evidencia.** Un error está corregido solo si las pruebas pasan y no aparecen fallos nuevos. Un proyecto no está terminado si hay pruebas críticas pendientes.
4. **Denegar por defecto.** El código no confiable solo se ejecuta en un sandbox con aislamiento real; si no hay motor de sandbox disponible, **no se ejecuta**.
5. **Estado honesto de cada lenguaje.** Cada lenguaje informa de qué capacidades tiene *realmente* en la máquina (`disponible` / `sin herramienta` / `no soportado`), según lo que detecte.
6. **Dependencias mínimas.** Biblioteca estándar siempre que sea razonable.

### Niveles de soporte por lenguaje (definición verificable)

| Nivel de soporte | Capacidades | Lenguajes objetivo |
|---|---|---|
| **A – Completo** | Estructura (AST), diagnósticos (lint y tipos), formato, ejecución en sandbox, pruebas con resultados estructurados | Python, JavaScript, TypeScript, SQL |
| **B – Estructural + ejecución** | Estructura vía tree-sitter, compilación y ejecución en sandbox **si la herramienta está instalada** | Java, C, C++, C#, Go, Rust, Bash |
| **C – Registrado** | Detección de archivos y estructura vía tree-sitter; ejecución solo si se instala el toolchain | Kotlin, Swift, PHP, R, PowerShell |

En este contenedor no hay .NET, Kotlin, Swift, R ni PowerShell: **aparecerán como "sin herramienta"**. No se instalarán salvo que lo autorices.

---

## 4. Arquitectura del Bloque 3

### 4.1 Estructura de carpetas propuesta

```
stanley-ia/
├── pyproject.toml              # paquete "stanley" (Python ≥ 3.12)
├── README.md                   # guía de uso del paquete
├── src/stanley/
│   ├── kernel/                 # núcleo mínimo reutilizable por CORE (E0)
│   ├── languages/              # LanguageSpec + registro + descripciones (E1)
│   ├── tools/                  # ToolAdapter + descubrimiento + adaptadores (E1)
│   ├── execution/              # políticas, sandbox, motores (E2)
│   ├── analysis/               # comprensión de código y de proyectos (E3)
│   ├── diagnostics/            # normalización de errores (E4)
│   ├── testing/                # ejecución de pruebas + historial (E4)
│   ├── editing/                # cambios transaccionales en archivos (E5)
│   ├── vcs/                    # Git + interfaz de GitHub (E5)
│   ├── debugging/              # bucle de depuración verificada (E6)
│   ├── evaluation/             # métricas y comparación de soluciones (E6)
│   ├── models/                 # interfaz de modelos y proveedores (E7)
│   ├── coder/                  # interfaces para STANLEY CODER (E7)
│   └── cli.py                  # línea de comandos "stanley dev …" (verificación manual)
├── tests/                      # unitarias, integración, proyectos de ejemplo
├── docs/dev/                   # documentación técnica del Bloque 3
└── bloque-0X/                  # informes de cada bloque (sin cambios)
```

### 4.2 Flujo entre componentes

```mermaid
flowchart LR
  CLI[CLI / futuro STANLEY CODER] --> AN[analysis]
  CLI --> ED[editing]
  CLI --> TE[testing]
  CLI --> DB[debugging]
  CLI --> EV[evaluation]
  AN --> LR[languages + tools]
  TE --> EX[execution]
  DB --> TE
  DB --> ED
  DB --> DG[diagnostics]
  EV --> TE
  EV --> AN
  ED --> VCS[vcs - Git]
  ED --> AN
  EX --> SB{{Sandbox: bwrap / docker / local}}
  LR --> EX
  subgraph kernel
    PERM[permisos N0-N3]
    AUD[auditoría]
    STO[(almacenamiento SQLite → PostgreSQL)]
  end
  EX --> PERM
  EX --> AUD
  ED --> PERM
  TE --> STO
  MD[models: proveedores] -.-> DB
  MD -.-> ED
```

### 4.3 Sandbox de ejecución (detalle)

| Control | Implementación en Linux/WSL2 (bubblewrap) | Implementación con Docker (opcional) |
|---|---|---|
| Sistema de archivos | Sistema de solo lectura; **solo** el directorio de trabajo es escribible; `/tmp` privado | Volumen del espacio de trabajo; contenedor de solo lectura |
| Red | **Sin red por defecto** (espacio de nombres de red vacío); red solo con permiso explícito | `--network none` |
| CPU | `prlimit --cpu` (tiempo de CPU) + tiempo de pared vigilado desde Python | `--cpus` |
| Memoria | `prlimit --as` | `--memory` |
| Procesos | `prlimit --nproc` (evita fork bombs) + espacio de nombres de PID | `--pids-limit` |
| Tamaño de archivos y salida | `prlimit --fsize` + límite de bytes de stdout/stderr capturados | Ídem |
| Entorno | Variables de entorno filtradas (sin claves ni tokens) | Ídem |
| Registro | Cada ejecución queda en la auditoría: comando, política, duración, código de salida, motivo de terminación | Ídem |

**Nivel de confianza de cada ejecución:**
- `trusted`: herramientas conocidas (ruff, tsc…) sobre código leído, no ejecutado.
- `untrusted`: código generado o de terceros → **exige un motor con aislamiento**.
- La instalación de dependencias es una acción **N2** (requiere aprobación): solo desde registros oficiales y con red habilitada para ese comando.

**Pruebas de seguridad obligatorias del sandbox:** escribir fuera del espacio de trabajo, leer `~/.ssh`, acceder a la red, bucle infinito, consumo masivo de memoria, fork bomb, salida gigante y variables de entorno secretas. Todas deben quedar bloqueadas o cortadas.

---

## 5. Etapas de implementación

Cada etapa termina con: pruebas en verde, informe verificable (comandos que puedes reproducir) y **espera de tu autorización**.

### E0 — Fundaciones y núcleo mínimo
- **Se construye:**
  - Paquete `stanley` con `pyproject.toml`.
  - `kernel`: configuración, errores, identificadores, **permisos N0–N3** (política por defecto: denegar), **auditoría** de solo añadir (JSONL), **almacenamiento** (interfaz + SQLite).
  - CLI base (`stanley --version`, `stanley dev doctor`).
  - Configuración de ruff, mypy y pytest.
  - CI de GitHub Actions (Ubuntu + Windows, Python 3.12 y 3.13).
- **Archivos:**
  - `stanley-ia/pyproject.toml`, `stanley-ia/README.md`
  - `src/stanley/__init__.py`, `kernel/{config,errors,ids,permissions,audit,storage}.py`, `cli.py`
  - `tests/kernel/*`
  - `.github/workflows/stanley-ci.yml` (**en la raíz del repositorio**: es el único archivo fuera de `stanley-ia/`)
  - `docs/dev/arquitectura.md`
- **Dependencias:** ninguna en tiempo de ejecución (biblioteca estándar). Desarrollo: pytest, ruff, mypy (ya presentes en el contenedor).
- **Terminado cuando:**
  - Las pruebas de permisos demuestran que ninguna acción N3 pasa sin aprobación.
  - La auditoría no permite reescribir registros.
  - El almacenamiento persiste y recupera.
  - La CI está en verde en Linux y Windows.

### E1 — Registro de lenguajes y adaptadores de herramientas
- **Se construye:**
  - `LanguageSpec` (identificador, extensiones, nivel, roles de herramienta).
  - Registro con descubrimiento por *entry points*, para añadir lenguajes sin tocar el núcleo.
  - Descripciones de los **18 lenguajes**.
  - `ToolAdapter` (roles: intérprete, compilador, linter, formatter, type checker, test runner, gestor de paquetes, language server, depurador).
  - Detección de herramientas instaladas con su versión.
  - `stanley dev languages`: tabla de capacidades **reales** de la máquina.
- **Archivos:** `languages/{spec,registry}.py`, `languages/builtin/*.py`, `tools/{adapter,registry,discovery}.py`, `tests/languages/*`, `docs/dev/lenguajes.md`, `docs/dev/nuevo-lenguaje.md`.
- **Dependencias:** ninguna.
- **Terminado cuando:**
  - Una prueba añade un lenguaje ficticio desde fuera del paquete sin modificar el núcleo.
  - La tabla refleja lo que realmente está instalado.

### E2 — Motor de ejecución y sandbox
- **Se construye:**
  - `ExecutionPolicy` (tiempo, CPU, memoria, procesos, red, archivos, salida, entorno).
  - `Runner`, con motores `bwrap`, `docker` (si hay demonio) y `local` (solo confiable).
  - Resultado estructurado (salida, error, código de salida, duración, motivo de corte).
  - Auditoría de cada ejecución.
  - Comprobación de permisos; instalación de dependencias como acción N2.
  - Batería de pruebas de seguridad (§4.3).
  - Compatibilidad con Windows: el motor `local` funciona; el código no confiable se rechaza con un mensaje claro.
- **Archivos:** `execution/{policy,result,runner}.py`, `execution/backends/{base,bwrap,docker,local}.py`, `tests/execution/*`, `docs/dev/ejecucion-y-seguridad.md`.
- **Dependencias:** **bubblewrap** (paquete del sistema, muy pequeño). Instalarlo **en el contenedor de desarrollo requiere tu autorización** (decisión D2). Sin él, solo se podría probar el aislamiento con `unshare`, que es menos completo.
- **Terminado cuando:** todas las pruebas de escape quedan bloqueadas y los límites cortan los procesos.

### E3 — Motor de comprensión de código
- **Se construye:**
  - Inventario del proyecto: lenguajes, archivos importantes, configuraciones y manifiestos de dependencias.
  - **Python con `ast`**: módulos, clases, funciones, imports, llamadas, errores de sintaxis.
  - **JS/TS y nivel B/C con tree-sitter.**
  - **SQL con sqlglot.**
  - Grafo de dependencias entre archivos y módulos.
  - Ciclos e imports huérfanos (problemas de arquitectura).
  - Complejidad ciclomática.
  - **Código duplicado** (hash de fragmentos normalizados).
  - **Hallazgos de seguridad** (reglas de seguridad de ruff para Python; patrones peligrosos como `eval`/`exec`, `shell=True`, secretos escritos en el código).
  - Seguimiento del flujo de ejecución: grafo de llamadas aproximado desde un punto de entrada, **marcado como aproximado**.
  - `stanley dev analyze <ruta>` → informe JSON y Markdown.
- **Archivos:** `analysis/{inventory,project,graph,python_ast,treesitter,sql,duplicates,complexity,security}.py`, `tests/analysis/*` + `tests/fixtures/proyectos/*`, `docs/dev/analisis.md`, `docs/dev/nuevo-analizador.md`.
- **Dependencias:** `tree-sitter` + `tree-sitter-language-pack` (gramáticas precompiladas, un solo paquete para todos los lenguajes) y `sqlglot` (Python puro).
- **Terminado cuando:** los informes sobre proyectos de ejemplo con defectos plantados (ciclo, duplicado, `eval`, error de sintaxis) los detectan todos.
- **Limitación honesta:** el análisis profundo (tipos, referencias exactas) para lenguajes de nivel B/C requiere language servers. Se dejará la interfaz LSP y un adaptador para pyright; los demás, más adelante.

### E4 — Diagnóstico de errores y motor de pruebas
- **Se construye:**
  - Modelo `Diagnostic` normalizado (archivo, línea, columna, severidad, categoría: sintaxis / ejecución / tipos / test / lint).
  - Intérpretes de: trazas de Python, trazas de Node, errores de gcc/clang, tsc, javac, rustc y go, y salidas de ruff y eslint.
  - Ejecutores de pruebas: pytest (JUnit XML), Node (`node --test`; Vitest si el proyecto lo usa), `go test`, `cargo test`.
  - **Historial en SQLite**: pruebas ejecutadas, aprobadas y fallidas, errores y tiempos.
  - **Detección de regresiones** respecto a la ejecución anterior.
  - Marcado de pruebas críticas.
  - Pruebas de rendimiento simples (tiempo frente a una referencia con tolerancia).
  - Compatibilidad: matriz de versiones mediante CI.
- **Archivos:** `diagnostics/{models}.py`, `diagnostics/parsers/*.py`, `testing/{models,history,gate}.py`, `testing/runners/*.py`, `tests/testing/*`, `docs/dev/pruebas-y-depuracion.md`.
- **Dependencias:** `coverage` (para la cobertura).
- **Terminado cuando:**
  - Para cada formato de error soportado, una prueba comprueba el archivo y la línea que extrae.
  - El historial detecta una regresión plantada.
  - La "puerta" impide declarar terminado un proyecto con pruebas críticas fallidas o sin ejecutar.

### E5 — Motor de edición y Git
- **Se construye:**
  - **Cambios transaccionales**: crear, reemplazar un fragmento exacto o aplicar un diff unificado.
  - Exigencia de **haber leído el archivo** (huella del contenido) antes de modificarlo.
  - Validación posterior (sintaxis + formato + lint del lenguaje) y **vuelta atrás automática** si falla.
  - Plantillas de proyecto mínimas (Python y TypeScript) para "crear proyectos desde cero".
  - Git: estado, diff, ramas, preparar commit (con mensaje), detección de conflictos, recuperar versiones (`restore`/`checkout` de un archivo).
  - **Push, PR y cualquier operación remota = N3** (requieren aprobación).
  - Interfaz de GitHub (lectura) **desactivada por defecto**.
- **Archivos:** `editing/{changeset,patch,workspace,validators,templates}.py`, `vcs/{git,github}.py`, `tests/editing/*`, `tests/vcs/*`, `docs/dev/edicion-y-git.md`.
- **Dependencias:** ninguna (git por línea de comandos).
- **Terminado cuando:**
  - Una edición que rompe la sintaxis se revierte sola.
  - Las operaciones de Git funcionan en un repositorio temporal.
  - Un push sin aprobación queda bloqueado (prueba).

### E6 — Depuración verificada y evaluación de código
- **Se construye:**
  - `DebugSession`: ejecutar → diagnosticar → proponer corrección (interfaz `FixProvider`) → aplicar con el motor de edición → **volver a ejecutar** → veredicto.
  - Veredicto "corregido" **solo** si el test objetivo pasa y no hay regresiones.
  - `FixProvider` real basado en reglas para casos mecánicos (p. ej. imports sin usar, formato) y `FixProvider` de modelo preparado para E7.
  - Evaluación:
    - corrección (pruebas), cobertura, lint, tipos, complejidad, duplicación, hallazgos de seguridad, tamaño de funciones, rendimiento medido y requisitos (lista de comprobación verificable con pruebas);
    - **comparador de soluciones** con informe justificado.
    - El volumen de código **no** puntúa a favor.
- **Archivos:** `debugging/{session,fixers}.py`, `evaluation/{metrics,rubric,compare,report}.py`, `tests/debugging/*`, `tests/evaluation/*`, `docs/dev/evaluacion.md`.
- **Dependencias:** ninguna nueva.
- **Terminado cuando:**
  - Con dos soluciones de ejemplo (una correcta y legible, otra larga y con fallos), el comparador elige la correcta y lo justifica con métricas.
  - Un "arreglo" que no pasa las pruebas queda como **no corregido**.

### E7 — Interfaces para STANLEY CODER y modelos propios
- **Se construye:**
  - Contratos (`Protocol`) de: comprensión de repositorio, planificación de cambios, generación, ejecución de herramientas, depuración, pruebas, revisión y evaluación.
  - Interfaz `CodeModel` con capacidades declaradas (generar, comprender, revisar, depurar; lenguajes) y un registro por tarea y lenguaje (conectará con el futuro Model Router del Bloque 1).
  - Proveedores:
    - `fake` (pruebas);
    - **compatible con la API de OpenAI** (sirve para Ollama, llama.cpp server, vLLM y los futuros modelos propios del BRAIN LAB);
    - adaptadores de proveedores comerciales **solo cuando elijas proveedor y presupuesto**.
- **Archivos:** `coder/interfaces.py`, `models/{base,registry}.py`, `models/providers/{fake,openai_compatible}.py`, `tests/models/*`, `docs/dev/modelos-especializados.md`.
- **Dependencias:** `httpx` (o `urllib` de la biblioteca estándar, para no añadir nada).
- **Terminado cuando:** las pruebas de contrato pasan con el proveedor `fake` y con un servidor HTTP local simulado.
- **Advertencia:** la generación *inteligente* real no se declara terminada sin un modelo real conectado (decisión futura).

### E8 — Integración, documentación final y verificación del bloque
- **Se construye:**
  - Prueba de extremo a extremo sobre un proyecto de ejemplo con un fallo: analizar → ejecutar pruebas → diagnosticar → aplicar una corrección → verificar → evaluar → commit en una rama local.
  - Documentación completa (lista del punto 14 de tu petición).
  - Revisión de los 12 criterios de finalización con evidencia de cada uno.
  - **Mini-benchmark interno** de tareas de programación, para medir en el futuro el progreso de STANLEY CODER con datos y no con impresiones.
- **Archivos:** `tests/e2e/*`, `docs/dev/*` (revisión), `bloque-03/INFORME-FINAL-BLOQUE-03.md`.

### Resumen de dependencias nuevas

| Dependencia | Etapa | Tipo | Motivo |
|---|---|---|---|
| pytest, ruff, mypy | E0 | Desarrollo | Calidad y pruebas (ya presentes aquí) |
| bubblewrap | E2 | Sistema (contenedor de desarrollo) | Aislamiento real sin demonio — **requiere autorización** |
| tree-sitter, tree-sitter-language-pack | E3 | Ejecución | Análisis de muchos lenguajes con un solo motor |
| sqlglot | E3 | Ejecución | Análisis de SQL |
| coverage | E4 | Ejecución | Cobertura de pruebas |
| httpx (opcional) | E7 | Ejecución | Proveedores de modelos por HTTP |

**No se instalarán** compiladores ni lenguajes adicionales (.NET, Kotlin, Swift, R, PowerShell). Aparecerán como "sin herramienta" hasta que decidas lo contrario.

---

## 6. Expectativa realista sobre STANLEY CODER

Este bloque construye la **infraestructura** (herramientas, sandbox, verificación, evaluación), no la **inteligencia**. Los agentes de programación punteros combinan:
1. un modelo muy capaz;
2. un sistema de herramientas y verificación como este;
3. mucha evaluación iterativa.

El Bloque 3 da el punto 2 y la base del 3 (el mini-benchmark). El punto 1 vendrá de modelos externos y, más adelante, de modelos propios adaptados en el BRAIN LAB, medidos con este mismo sistema.

---

## 7. Decisiones que necesito antes de empezar

| # | Decisión | Mi recomendación |
|---|---|---|
| D1 | Autorizar la **Etapa E0** | Sí |
| D2 | Autorizar instalar **bubblewrap en el contenedor de desarrollo** (no en tu Dell) al llegar a E2 | Sí; alternativa: solo `unshare` (más débil) |
| D3 | Almacenamiento **SQLite ahora y PostgreSQL después** (incompatibilidad 3) | Sí |
| D4 | Seguir en el repositorio **público** `mi-mente` o crear uno **privado** para STANLEY | Privado a medio plazo (STANLEY manejará datos personales); el código de este bloque no es sensible, así que se puede empezar aquí y moverlo luego conservando el historial |
| D5 | Crear `.github/workflows/stanley-ci.yml` en la raíz (único archivo fuera de `stanley-ia/`) | Sí: permite verificar Windows sin tu Dell |

*No se ha escrito código del Bloque 3. Espero tu autorización.*
