#!/bin/bash

# start_daemon.sh
# Script para iniciar la plataforma en segundo plano (modo demonio/producción simple)
# Logs se guardarán en la carpeta logs/

mkdir -p logs

echo "🚀 Iniciando servicios en segundo plano..."

# 1. Configurar entorno Python
if [ ! -d "venv" ]; then
    echo "Configurando venv..."
    python3 -m venv venv
    ./venv/bin/pip install -r backend/requirements.txt -r llm-service/requirements.txt
fi
source venv/bin/activate
export PYTHONPATH=$PYTHONPATH:$(pwd)

# 2. Iniciar LLM Service
echo "🧠 Iniciando LLM Service..."
nohup uvicorn llm-service.server:app --port 8002 > logs/llm.log 2>&1 &
LLM_PID=$!
echo $LLM_PID > logs/llm.pid

# 3. Iniciar Backend
echo "⚙️ Iniciando Backend..."
nohup uvicorn backend.app.main:app --port 8000 > logs/backend.log 2>&1 &
BACK_PID=$!
echo $BACK_PID > logs/backend.pid

# 4. Start Workers
echo "👷 Iniciando Workers en background..."
nohup ./venv/bin/python3 worker/worker_ingest.py > logs/ingest.log 2>&1 &
echo $! > logs/worker_ingest.pid

# nohup python3 tools/stream_ingest.py > logs/stream_ingest.log 2>&1 &
nohup ./venv/bin/python3 -m worker.worker_bot > logs/bot.log 2>&1 &
BOT_PID=$!
echo $BOT_PID > logs/bot.pid

nohup ./venv/bin/python3 tools/sync_okx_history.py > logs/sync_okx.log 2>&1 &
SYNC_PID=$!
echo $SYNC_PID > logs/sync_okx.pid

# 5. Iniciar Frontend
echo "💻 Iniciando Frontend..."
cd frontend
# Asumimos que npm install ya se corrió
nohup npm run dev -- --host > ../logs/frontend.log 2>&1 &
FRONT_PID=$!
echo $FRONT_PID > ../logs/frontend.pid
cd ..

echo "✅ Todo iniciado en background."
echo "   - Frontend: http://localhost:3000"
echo "   - Backend:  http://localhost:8000"
echo "   - Logs:     ./logs/"
echo "   - Para detener todo corre: ./stop_daemon.sh"
