# Lenguajes y herramientas (`stanley.languages`, `stanley.tools`)

**Etapa:** Bloque 3 · E1 · **Estado:** implementado y probado

## Idea central

El núcleo **no conoce ningún lenguaje**. Un lenguaje es una descripción declarativa (`LanguageSpec`) que hace referencia a herramientas (`ToolSpec`). Ambas se registran en un `Catalog`:
- desde los módulos de serie de `stanley/languages/builtin/`, o
- desde plugins externos, sin modificar STANLEY (ver [nuevo-lenguaje.md](nuevo-lenguaje.md)).

Qué puede hacer realmente cada lenguaje **no se supone**: se **detecta** en la máquina en cada consulta (`stanley dev languages`).

```mermaid
flowchart LR
  B[builtin/*.py] --> C[Catalog]
  P[plugins externos] --> C
  C --> D[ToolDiscovery: busca en PATH y ejecuta --version]
  D --> A[assess: capacidades por lenguaje]
  A --> CLI[stanley dev languages / tools]
  A --> S[(instantánea en el almacenamiento)]
  D -. permiso tools.discover N0 + auditoría .-> K[kernel]
```

## Modelo

**`ToolSpec`** (`tools/spec.py`)
- `id`, `name`, `roles`.
- Roles posibles: `interpreter`, `compiler`, `build`, `linter`, `formatter`, `type_checker`, `test_runner`, `package_manager`, `language_server`, `debugger`, `vcs`, `analyzer`.
- Detección por **ejecutables** (`executables`, varios candidatos en orden de preferencia, con `version_args` y `version_pattern`) **o** por **módulo de Python** (`python_module`, `version_attr`).

**`LanguageSpec`** (`languages/spec.py`)
- `id`, `name`.
- `tier`: A completo, B estructural + ejecución, C registrado.
- `extensions`, `filenames`, `tools`.
- `essential_roles`: sin ellos no se puede ejecutar ni compilar.
- `expected_roles`: los que debe cubrir para tener soporte completo.
- `tree_sitter`: gramática que se usará en la etapa E3 (sin verificar hasta entonces).

## Estados

| Herramienta | Significado |
|---|---|
| `available` | Encontrada **y** responde correctamente a su comando de versión |
| `broken` | Encontrada pero falla, no da versión o supera el tiempo límite. Se prueba el siguiente candidato |
| `missing` | No está en el `PATH` (o el módulo de Python no está instalado) |

| Lenguaje | Significado |
|---|---|
| `completo` | Todos los roles esperados cubiertos por herramientas disponibles |
| `parcial` | Los roles esenciales están cubiertos, pero falta alguno de los esperados |
| `sin herramienta` | Falta algún rol esencial: el lenguaje no puede ejecutarse ni compilarse aquí |

Una herramienta `broken` **no cuenta** para las capacidades.

## Lenguajes registrados (16)

| Nivel | Lenguajes | Herramientas declaradas |
|---|---|---|
| A | Python | python (`python3`/`python`/`py`), ruff, mypy, pyright, pyright-langserver, pytest, pip, uv, pdb |
| A | JavaScript, TypeScript | node (intérprete, `node --test`, inspector), npm, tsc, eslint, prettier, typescript-language-server |
| A | SQL | sqlite (módulo `sqlite3`), psql, sqlfluff |
| B | C, C++ | gcc/g++, clang/clang++, msvc (`cl`), clang-format, clang-tidy, clangd, gdb, lldb, make, cmake, ctest |
| B | Java | javac, java, jdb, maven, gradle |
| B | C# | dotnet |
| B | Go | go, gofmt, gopls, dlv |
| B | Rust | rustc, cargo, rustfmt, clippy, rust-analyzer |
| B | Bash | bash, shellcheck, shfmt |
| C | Kotlin | kotlinc, java, gradle, ktlint |
| C | Swift | swift |
| C | PHP | php (también `php -l` como linter), composer |
| C | R | Rscript |
| C | PowerShell | pwsh (7.x), powershell (Windows PowerShell 5.1) |
| — | Transversales | git, gh |

## Resultado real en el contenedor de desarrollo (2026-11-30)

| Estado | Lenguajes |
|---|---|
| completo | Python, JavaScript, TypeScript, C, C++, Go, Java, Rust, PHP |
| parcial | SQL (sin linter ni formateador: sqlfluff no instalado), Bash (sin shellcheck ni shfmt) |
| sin herramienta | C#, Kotlin, Swift, R, PowerShell |

`rust-analyzer` aparece como `broken`: el ejecutable existe (un proxy de rustup), pero el componente no está instalado y no responde a `--version`. Es un ejemplo de por qué no basta con mirar el `PATH`.

**Este resultado describe el contenedor en la nube, no tu Dell.** En el Dell, `stanley dev languages` mostrará lo que haya allí.

## Seguridad

- La detección ejecuta **solo** el comando de versión de ejecutables encontrados en el `PATH`: sin shell, sin entrada estándar y con un tiempo límite (10 s por defecto). Lo hace en paralelo, con 6 hilos como máximo, para no cargar la CPU.
- Requiere el permiso `tools.discover` (N0), que queda registrado en la auditoría con un resumen. Cada detección guarda una instantánea en la colección `tools.snapshots`.
- Las herramientas que son módulos de Python se detectan en el intérprete que ejecuta STANLEY, no en otros entornos virtuales del proyecto analizado. Esto se resolverá cuando haya entornos por proyecto (E2 y E4).

## Comandos

```bash
stanley dev languages          # tabla de capacidades
stanley dev languages --json   # lo mismo en JSON
stanley dev tools [--json]     # estado, versión y ruta de cada herramienta
```
