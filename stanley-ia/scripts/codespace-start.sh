#!/usr/bin/env bash
# Arranca el servidor de STANLEY en segundo plano (Codespaces / devcontainer).
# Escucha solo en 127.0.0.1:8765; Codespaces lo reenvía a un enlace privado de tu cuenta.
# Registro: ~/.stanley/codespace-server.log   ·   Detener: pkill -f "stanley backend serve"
set -u
cd "$(dirname "$0")/.."
BIN=".venv/bin/stanley"
if [ ! -x "$BIN" ]; then
  echo "Falta el entorno: ejecuta  bash scripts/setup-dev.sh --skip-hooks" >&2
  exit 1
fi
if pgrep -f "stanley backend serve" >/dev/null 2>&1; then
  echo "STANLEY ya está en marcha en el puerto 8765"
  exit 0
fi
mkdir -p "$HOME/.stanley"
LOG="$HOME/.stanley/codespace-server.log"
setsid nohup "$BIN" backend serve >>"$LOG" 2>&1 < /dev/null &
for _ in $(seq 1 60); do
  if curl -fsS http://127.0.0.1:8765/api/v1/health >/dev/null 2>&1; then
    echo "STANLEY en marcha: abre el puerto 8765 (pestaña PUERTOS) y entra en /acceso"
    exit 0
  fi
  sleep 1
done
echo "El servidor no respondió en 60 s; mira $LOG" >&2
exit 1
