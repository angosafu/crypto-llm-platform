#!/bin/bash

set -euo pipefail

# ========================================================
# CRYPTO LLM PLATFORM - LAUNCHER
# ========================================================
#
# Uso:
#   ./start_app.command            -> modo interactivo (logs en consola)
#   ./start_app.command --daemon   -> modo background (logs en logs/start_local.log)
#

DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$DIR"

MODE="${1:-interactive}"

echo "=================================================="
echo "   🚀 CRYPTO LLM PLATFORM - PREPARANDO INICIO"
echo "=================================================="

echo "🧹 Ejecutando limpieza previa..."
chmod +x stop_app.command start_local.sh
./stop_app.command || true
sleep 1

echo "🔎 Verificando cliente OKX antes de iniciar..."
# Usar python3, preferiblemente del entorno virtual si existe
if [ -f "venv/bin/python3" ]; then
    PYTHON_CMD="venv/bin/python3"
else
    PYTHON_CMD="python3"
fi

export PYTHONPATH="$(pwd)"
$PYTHON_CMD - <<'PY'
from worker.okx_client import OKXClient

try:
    OKXClient()
    print("✅ OKXClient inicializado correctamente. Credenciales y red OK.")
except Exception as e:
    print("❌ Error inicializando OKXClient. Revisa credenciales (.env) y acceso a OKX:", e)
    exit(1)
PY

echo "🟢 Iniciando servicios..."
mkdir -p logs

if [ "$MODE" = "--daemon" ]; then
    nohup bash -lc "cd '$DIR' && ./start_local.sh" > logs/start_local.log 2>&1 &
    echo $! > logs/start_local.pid
    echo "✅ Inicio en background (PID: $(cat logs/start_local.pid))."
    echo "📄 Log: $DIR/logs/start_local.log"
    exit 0
fi

./start_local.sh
