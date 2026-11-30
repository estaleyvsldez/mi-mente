<#
  STANLEY IA - Preparacion del entorno de desarrollo en Windows (sin permisos de administrador)

  Que hace:
    1. Comprueba Python >= 3.12 y Git. Si faltan, explica como instalarlos (NO los instala).
    2. Crea el entorno virtual stanley-ia\.venv (si no existe).
    3. Instala las dependencias BLOQUEADAS (requirements\dev.lock.txt, con verificacion de hashes)
       y el paquete stanley en modo editable.
    4. Instala los hooks de Git (pre-commit y pre-push), salvo con -SkipHooks.
    5. Crea .env a partir de .env.example si no existe (no contiene secretos).
    6. Ejecuta "stanley dev verify" (con -Full: tambien lint, tipos y pruebas).

  Que NO hace: instalar programas del sistema, cambiar politicas, tocar el registro ni usar admin.

  Uso (desde la carpeta stanley-ia):
    powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\setup-dev.ps1
    powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\setup-dev.ps1 -Full

  Nota: texto sin tildes a proposito (compatibilidad con PowerShell 5.1).
#>
param(
  [switch]$Full,
  [switch]$SkipHooks
)

$ErrorActionPreference = "Stop"
$ProjectDir = Split-Path -Parent $PSScriptRoot
Set-Location $ProjectDir

function Step([string]$text) { Write-Host ""; Write-Host "==> $text" -ForegroundColor Cyan }
function Fail([string]$text) { Write-Host "ERROR: $text" -ForegroundColor Red; exit 1 }
function Invoke-Checked([string]$exe, [string[]]$arguments) {
  & $exe @arguments
  if ($LASTEXITCODE -ne 0) { Fail "fallo: $exe $($arguments -join ' ') (codigo $LASTEXITCODE)" }
}

function Find-Python {
  $candidates = @(
    @{ Exe = "py"; Args = @("-3.13") },
    @{ Exe = "py"; Args = @("-3.12") },
    @{ Exe = "python"; Args = @() },
    @{ Exe = "python3"; Args = @() }
  )
  foreach ($c in $candidates) {
    if (-not (Get-Command $c.Exe -ErrorAction SilentlyContinue)) { continue }
    $probe = @($c.Args) + @("-c", "import sys; print('%d.%d' % sys.version_info[:2]); raise SystemExit(0 if sys.version_info >= (3, 12) else 1)")
    $version = & $c.Exe @probe 2>$null
    if ($LASTEXITCODE -eq 0) { return @{ Exe = $c.Exe; Args = $c.Args; Version = "$version" } }
  }
  return $null
}

Step "Comprobando Python >= 3.12"
$py = Find-Python
if ($null -eq $py) {
  Write-Host "No se encontro Python 3.12 o superior."
  Write-Host "Instalalo tu mismo (no requiere este script):"
  Write-Host "  winget install --id Python.Python.3.13 -e     (o desde https://www.python.org/downloads/)"
  Write-Host "Marca 'Add python.exe to PATH' y vuelve a ejecutar este script."
  exit 1
}
Write-Host "Python $($py.Version) -> $($py.Exe) $($py.Args -join ' ')"

Step "Comprobando Git"
if (-not (Get-Command git -ErrorAction SilentlyContinue)) {
  Write-Host "Git no esta instalado. Instalalo tu mismo:  winget install --id Git.Git -e"
  exit 1
}
git --version

$VenvPython = Join-Path $ProjectDir ".venv\Scripts\python.exe"
Step "Entorno virtual (.venv)"
if (Test-Path $VenvPython) {
  Write-Host "Ya existe: $VenvPython"
} else {
  Invoke-Checked $py.Exe (@($py.Args) + @("-m", "venv", ".venv"))
  Write-Host "Creado: $VenvPython"
}

Step "Dependencias bloqueadas (con verificacion de hashes)"
Invoke-Checked $VenvPython @("-m", "pip", "install", "--require-hashes", "-r", "requirements\dev.lock.txt")
Invoke-Checked $VenvPython @("-m", "pip", "install", "-e", ".", "--no-deps")

if (-not $SkipHooks) {
  Step "Hooks de Git (pre-commit y pre-push)"
  $RepoRoot = (git -C $ProjectDir rev-parse --show-toplevel).Trim()
  Push-Location $RepoRoot
  try { Invoke-Checked $VenvPython @("-m", "pre_commit", "install", "--hook-type", "pre-commit", "--hook-type", "pre-push") }
  finally { Pop-Location }
}

Step "Archivo .env"
$EnvFile = Join-Path $ProjectDir ".env"
if (Test-Path $EnvFile) {
  Write-Host ".env ya existe (no se modifica)."
} else {
  Copy-Item (Join-Path $ProjectDir ".env.example") $EnvFile
  Write-Host ".env creado desde .env.example (sin secretos). Esta excluido de Git."
}

Step "Validacion del entorno (stanley dev verify)"
$verifyArgs = @("-m", "stanley", "dev", "verify")
if ($Full) { $verifyArgs += "--full" }
& $VenvPython @verifyArgs
$code = $LASTEXITCODE

Write-Host ""
if ($code -eq 0) {
  Write-Host "Entorno listo. Activalo con:  .\.venv\Scripts\Activate.ps1" -ForegroundColor Green
} else {
  Write-Host "La validacion encontro FALLOS (ver tabla). Revisa INSTALLATION.md." -ForegroundColor Yellow
}
exit $code
