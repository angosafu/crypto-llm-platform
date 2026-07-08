#!/bin/bash

set +e

DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$DIR" || exit 1

echo "🧹 Iniciando limpieza completa de procesos..."

kill_pidfile() {
    local file="$1"
    local label="$2"
    if [ ! -f "$file" ]; then
        return 0
    fi

    local pid
    pid="$(cat "$file" 2>/dev/null)"
    if [ -n "$pid" ] && kill -0 "$pid" 2>/dev/null; then
        echo "🧷 $label: deteniendo PID $pid"
        kill "$pid" 2>/dev/null || true
        local i=0
        while [ $i -lt 5 ]; do
            if ! kill -0 "$pid" 2>/dev/null; then
                break
            fi
            sleep 1
            i=$((i + 1))
        done
        if kill -0 "$pid" 2>/dev/null; then
            echo "⚠️ $label: cierre forzado PID $pid"
            kill -9 "$pid" 2>/dev/null || true
        fi
    fi
    rm -f "$file"
}

kill_pattern() {
    local pattern="$1"
    local signal="${2:-TERM}"
    local timeout="${3:-5}"
    echo "🔍 Cerrando patrón: $pattern"
    local pids
    pids="$(pgrep -f "$pattern" 2>/dev/null || true)"
    if [ -z "$pids" ]; then
        return 0
    fi

    # Intento de cierre limpio
    while read -r pid; do
        [ -n "$pid" ] && kill "-$signal" "$pid" 2>/dev/null || true
    done <<< "$pids"

    # Si el cierre solicitado es inmediato, no esperar.
    if [ "$signal" = "KILL" ] || [ "$signal" = "9" ]; then
        return 0
    fi

    local elapsed=0
    while [ $elapsed -lt "$timeout" ]; do
        sleep 1
        pids="$(pgrep -f "$pattern" 2>/dev/null || true)"
        if [ -z "$pids" ]; then
            return 0
        fi
        elapsed=$((elapsed + 1))
    done

    # Fallback forzado solo si quedó vivo
    echo "⚠️ Forzando cierre patrón: $pattern"
    while read -r pid; do
        [ -n "$pid" ] && kill -9 "$pid" 2>/dev/null || true
    done <<< "$pids"
}

kill_port() {
    local port="$1"
    local pids
    pids="$(lsof -tiTCP:$port -sTCP:LISTEN 2>/dev/null)"
    if [ -n "$pids" ]; then
        echo "🧨 Cerrando puerto $port (PIDs: $pids)"
        kill -9 $pids >/dev/null 2>&1 || true
    fi
}

# 1) Intentar apagar el modo daemon si existe.
if [ -x "./stop_daemon.sh" ]; then
    ./stop_daemon.sh >/dev/null 2>&1 || true
fi

# 2) Matar por PID files conocidos.
kill_pidfile "logs/llm.pid" "LLM"
kill_pidfile "logs/backend.pid" "Backend"
kill_pidfile "logs/ingest.pid" "Worker Ingest"
kill_pidfile "logs/bot.pid" "Worker Bot"
kill_pidfile "logs/frontend.pid" "Frontend"
kill_pidfile "logs/start_local.pid" "Launcher"

# 3) Matar procesos por patrón.
kill_pattern "start_local.sh"
kill_pattern "start_daemon.sh"
kill_pattern "worker.worker_bot"
kill_pattern "worker/worker_ingest.py"
kill_pattern "worker/stream_ingest.py"
kill_pattern "tools/signal_tracker_worker.py"
kill_pattern "uvicorn backend.app.main:app"
kill_pattern "uvicorn llm-service.server:app"
kill_pattern "uvicorn server:app"
kill_pattern "vite"
kill_pattern "npm run dev"
# Streamlit puede disparar RuntimeError en shutdown por event loop cerrado.
# Usamos cierre inmediato para evitar traceback ruidoso en consola.
kill_pattern "streamlit run tools/dashboard_signals.py" "KILL" "0"

# 4) Fallback por puertos.
kill_port 3000
kill_port 8000
kill_port 8002
kill_port 8501

# 5) Limpiar PID files huérfanos.
rm -f logs/*.pid

echo "🛑 Limpieza completada. El sistema debería estar totalmente detenido."
