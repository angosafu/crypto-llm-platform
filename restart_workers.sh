#!/bin/bash
# Script de reinicio quirúrgico de workers
pkill -f "worker.worker_bot" || true
pkill -f "worker/worker_ingest.py" || true
pkill -f "tools/signal_tracker_worker.py" || true
pkill -f "tools/sync_okx_history.py" || true

echo "⏱️ Esperando liberación de recursos..."
sleep 2

echo "🚀 Iniciando Workers de Ingesta y Bot con nueva configuración..."
# Asegurar que el PYTHONPATH incluye el directorio actual para encontrar los módulos
export PYTHONPATH=$PYTHONPATH:$(pwd)

nohup ./venv/bin/python3 -u worker/worker_ingest.py > logs/ingest.log 2>&1 &
nohup ./venv/bin/python3 -u -m worker.worker_bot > logs/worker_bot.log 2>&1 &
nohup ./venv/bin/python3 -u tools/signal_tracker_worker.py > logs/tracker.log 2>&1 &
nohup ./venv/bin/python3 -u tools/sync_okx_history.py > logs/sync_okx.log 2>&1 &

echo "✅ Workers reiniciados."
ps aux | grep "worker\|tracker\|sync_okx" | grep -v grep
