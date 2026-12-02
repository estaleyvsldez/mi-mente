# Instalación del entorno de desarrollo de STANLEY IA

Equipo de referencia: **Dell Latitude 5420**:
- Intel Core i7 de 11.ª generación (4 núcleos y 8 hilos, según la ficha pública);
- 16 GB de RAM;
- GPU integrada Intel Iris Xe (sin CUDA);
- Windows.

> **Estado de verificación.** Los pasos de Windows se ejecutan automáticamente en la CI (GitHub Actions, `windows-latest`), pero **todavía no se han probado en tu Dell**, que sigue sin diagnosticar (Bloque 1). Si algo falla en el equipo, anota el mensaje y lo corregimos.

## 1. Requisitos

| Herramienta | Versión | ¿Obligatoria? | Para qué | Cómo instalarla (lo haces tú) |
|---|---|---|---|---|
| **Python** | 3.12 o 3.13 | Sí | Todo STANLEY | `winget install --id Python.Python.3.13 -e` o el instalador de python.org (marca *Add python.exe to PATH*) |
| **Git** | 2.40 o superior | Sí | Control de versiones | `winget install --id Git.Git -e` |
| **VS Code** | Reciente | Recomendada | Editor y depurador | `winget install --id Microsoft.VisualStudioCode -e` |
| **Node.js LTS** | LTS vigente | **Todavía no** | Frontend (bloque futuro) | No instalar hasta que lo pida un bloque |
| Docker Desktop | — | **No** | — | No instalar: consume varios GB de RAM y CPU; se decidirá cuando haga falta un sandbox (Bloque 3, E2) |
| CUDA | — | **No** | — | La Iris Xe no es compatible con CUDA; las tareas de GPU irán a la nube |
| WSL2 | — | Opcional | Entorno Linux (sandbox futuro) | `wsl --install` **requiere administrador y reinicio**: solo cuando un bloque lo necesite |

El instalador de Python y `winget` pueden pedir permisos según tu configuración. **El script de STANLEY no instala nada del sistema ni necesita administrador.**

Comprueba lo instalado:

```powershell
py --version      # o: python --version
git --version
code --version    # si instalaste VS Code
```

## 2. Instalación automática (recomendada)

```powershell
git clone https://github.com/estaleyvsldez/mi-mente.git
cd mi-mente\stanley-ia
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\setup-dev.ps1
```

El script:
1. Comprueba Python 3.12 o superior y Git; si falta alguno, explica cómo instalarlo y se detiene.
2. Crea el entorno virtual `stanley-ia\.venv`.
3. Instala las dependencias **bloqueadas** de `requirements\dev.lock.txt`, verificando el hash SHA-256 de cada paquete.
4. Instala el paquete `stanley` en modo editable.
5. Instala los hooks de Git: `pre-commit` (secretos, lint, formato y tipos) y `pre-push` (pruebas).
6. Crea `.env` a partir de `.env.example`, sin secretos y excluido de Git.
7. Ejecuta `stanley dev verify`.

Opciones:
- `-Full`: valida también el lint, los tipos y las pruebas.
- `-SkipHooks`: no instala los hooks.

`-ExecutionPolicy Bypass` afecta **solo a esa ejecución**; no cambia la política del sistema.

### En Linux / WSL2

```bash
cd mi-mente/stanley-ia
bash scripts/setup-dev.sh            # opciones: --full, --skip-hooks
```

## 3. Instalación manual (equivalente)

```powershell
cd mi-mente\stanley-ia
py -3.13 -m venv .venv                      # o: python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --require-hashes -r requirements\dev.lock.txt
python -m pip install -e . --no-deps
cd ..
python -m pre_commit install --hook-type pre-commit --hook-type pre-push
cd stanley-ia
Copy-Item .env.example .env
stanley dev verify
```

## 4. Abrir el proyecto en VS Code

1. **Archivo → Abrir carpeta… → `mi-mente\stanley-ia`**: la carpeta del paquete, no la raíz del repositorio.
2. Acepta las extensiones recomendadas: Python, Debugpy, Ruff, Mypy y EditorConfig.
3. VS Code detecta `.venv` automáticamente. Si no lo hace: `Ctrl+Shift+P` → *Python: Select Interpreter* → `.venv`.
4. Pruebas: panel *Testing*. Depuración: `F5` (configuraciones en `.vscode/launch.json`).

## 5. Comprobar que todo funciona

```powershell
stanley --version
stanley dev verify          # entorno: Python, venv, dependencias, Git, secretos, hooks, núcleo
stanley dev verify --full   # además: ruff, formato, mypy y pytest con cobertura
stanley dev languages       # lenguajes con soporte real en tu equipo
```

En el Dell es normal que `stanley dev languages` muestre muchos lenguajes como **sin herramienta**: solo se instalarán las que un bloque necesite.

### Probar el backend (Bloque 5)

```powershell
stanley backend serve            # deja esta ventana abierta; Ctrl+C para detenerlo
# en otra ventana de PowerShell:
Invoke-RestMethod http://127.0.0.1:8765/api/v1/health
start http://127.0.0.1:8765/api/docs   # documentación interactiva en el navegador
```

La base de datos se crea sola en `%UserProfile%\.stanley\stanley-backend.db`. El backend solo escucha en `127.0.0.1`: no es accesible desde otros equipos. Detalles en [API_DOCUMENTATION.md](API_DOCUMENTATION.md) y [DATABASE.md](DATABASE.md).

## 5 bis. Usar STANLEY desde el navegador o el móvil (GitHub Codespaces)

Sin instalar nada en tu equipo: GitHub crea un ordenador en la nube con STANLEY instalado
(incluido ffmpeg) y lo arranca solo.

1. En github.com, abre el repositorio → botón **Code** → pestaña **Codespaces**.
2. En «…» → **New with options**, elige la rama `claude/stanley-ia-diagnostico-arquitectura-hxb7ms`
   y crea el Codespace. La primera vez tarda unos minutos (instala dependencias y ffmpeg).
3. Pestaña **PUERTOS** (Ports) → puerto **8765 (STANLEY)** → abrir en el navegador, y entra en
   `/acceso` para crear tu usuario propietario.

- El enlace es **privado**: solo funciona con tu sesión de GitHub. **No cambies su visibilidad a
  pública**: STANLEY puede ejecutar órdenes en la máquina donde corre.
- Si el servidor no está en marcha: `bash stanley-ia/scripts/codespace-start.sh` en el terminal.
- Los Codespaces consumen horas de tu cuenta de GitHub (la cuota gratuita mensual es limitada) y
  se detienen solos tras un rato sin uso. Al volver a abrirlo, STANLEY arranca de nuevo con tus
  datos.

## 6. Ajustes recomendados para el Dell (no se aplican automáticamente)

- **Calor:**
  - Ejecuta las pruebas completas (`--full`) enchufado y sobre una superficie rígida.
  - La batería de pruebas actual tarda unos segundos y no genera carga sostenida.
- **RAM:**
  - Evita tener a la vez Docker, varias ventanas de VS Code y muchas pestañas del navegador.
  - Si más adelante se usa WSL2, conviene limitar su memoria con `%UserProfile%\.wslconfig` (`[wsl2]` / `memory=4GB`). Es un cambio de configuración: **se hará solo con tu autorización** y en el bloque que lo requiera.
- **Antivirus:** Windows Defender puede ralentizar `pip install` y las pruebas. **No lo desactives**: es una acción prohibida en la política de permisos de STANLEY.

## 7. Problemas frecuentes

| Síntoma | Causa | Solución |
|---|---|---|
| `python` abre la Microsoft Store | Alias de ejecución de aplicaciones | Usa `py`, o desactiva el alias en *Configuración → Aplicaciones → Alias de ejecución* |
| `...Activate.ps1 cannot be loaded` | Política de ejecución | Usa `.\.venv\Scripts\python.exe` directamente, o `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` (cambio de configuración: decide tú) |
| `Hashes are required…` / `hash mismatch` | Dependencia alterada o lock desactualizado | No lo fuerces. Regenera el lock (ver DEVELOPMENT.md) y revisa el cambio |
| `stanley` no se reconoce | Entorno virtual no activado | Activa `.venv` o usa `python -m stanley` |
| `stanley dev verify` → **AVISO Hooks de Git** | No se instalaron los hooks | `python -m pre_commit install --hook-type pre-commit --hook-type pre-push` desde la raíz del repositorio |
| Rutas demasiado largas | Límite de 260 caracteres en Windows | Clona el repositorio en una ruta corta (p. ej. `C:\dev\mi-mente`) |
