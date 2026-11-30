#!/usr/bin/env bash
# STANLEY IA - Preparación del entorno de desarrollo en Linux / WSL2 (sin sudo).
#
# Hace lo mismo que scripts/setup-dev.ps1:
#   1. Comprueba Python >= 3.12 y Git (no los instala; explica cómo).
#   2. Crea .venv, instala requirements/dev.lock.txt (con hashes) y el paquete en modo editable.
#   3. Instala los hooks de Git (salvo con --skip-hooks).
#   4. Crea .env desde .env.example si no existe.
#   5. Ejecuta "stanley dev verify" (--full: también lint, tipos y pruebas).
#
# Uso (desde stanley-ia/):  bash scripts/setup-dev.sh [--full] [--skip-hooks]
set -euo pipefail

FULL=0
SKIP_HOOKS=0
for arg in "$@"; do
  case "$arg" in
    --full) FULL=1 ;;
    --skip-hooks) SKIP_HOOKS=1 ;;
    *) echo "Opción desconocida: $arg" >&2; exit 2 ;;
  esac
done

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$PROJECT_DIR"
step() { printf '\n==> %s\n' "$1"; }

step "Comprobando Python >= 3.12"
PYTHON=""
for candidate in python3.13 python3.12 python3 python; do
  if command -v "$candidate" >/dev/null 2>&1 &&
     "$candidate" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 12) else 1)'; then
    PYTHON="$candidate"
    break
  fi
done
if [ -z "$PYTHON" ]; then
  echo "No se encontró Python 3.12+. En Ubuntu/WSL: sudo apt install python3.12 python3.12-venv"
  exit 1
fi
"$PYTHON" --version

step "Comprobando Git"
command -v git >/dev/null 2>&1 || { echo "Instala Git: sudo apt install git"; exit 1; }
git --version

step "Entorno virtual (.venv)"
if [ -x .venv/bin/python ]; then
  echo "Ya existe: $PROJECT_DIR/.venv"
else
  "$PYTHON" -m venv .venv
  echo "Creado: $PROJECT_DIR/.venv"
fi
VENV_PY="$PROJECT_DIR/.venv/bin/python"

step "Dependencias bloqueadas (con verificación de hashes)"
"$VENV_PY" -m pip install --require-hashes -r requirements/dev.lock.txt
"$VENV_PY" -m pip install -e . --no-deps

if [ "$SKIP_HOOKS" -eq 0 ]; then
  step "Hooks de Git (pre-commit y pre-push)"
  (cd "$(git -C "$PROJECT_DIR" rev-parse --show-toplevel)" &&
    "$VENV_PY" -m pre_commit install --hook-type pre-commit --hook-type pre-push)
fi

step "Archivo .env"
if [ -f .env ]; then
  echo ".env ya existe (no se modifica)."
else
  cp .env.example .env
  chmod 600 .env
  echo ".env creado desde .env.example (sin secretos, permisos 600). Está excluido de Git."
fi

step "Validación del entorno (stanley dev verify)"
VERIFY_ARGS=(dev verify)
[ "$FULL" -eq 1 ] && VERIFY_ARGS+=(--full)
set +e
"$VENV_PY" -m stanley "${VERIFY_ARGS[@]}"
CODE=$?
set -e
echo
if [ "$CODE" -eq 0 ]; then
  echo "Entorno listo. Actívalo con:  source .venv/bin/activate"
else
  echo "La validación encontró FALLOS (ver tabla). Revisa INSTALLATION.md."
fi
exit "$CODE"
