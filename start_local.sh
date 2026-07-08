#!/bin/bash

# Matar procesos hijos al salir
trap "kill 0" EXIT

echo "🚀 Iniciando instalación y arranque local..."

# 1. Setup Backend & LLM Environment (Python)
echo "🐍 Configurando entorno Python..."
if [ ! -d "venv" ]; then
    python3 -m venv venv
fi
source venv/bin/activate
pip install -r backend/requirements.txt
pip install -r llm-service/requirements.txt

# 2. Setup Frontend (Node)
echo "📦 Instalando dependencias Frontend..."
cd frontend
npm install
cd ..

# 3. Start LLM Service
echo "🧠 Iniciando LLM Service (Port 8002)..."
cd llm-service
../venv/bin/python3 -m uvicorn server:app --port 8002 --reload &
cd ..

# 4. Start Backend
echo "⚙️ Iniciando Backend API (Port 8000)..."
# Asegurar que corre desde raíz o backend dependiendo de imports. 
# app.main asumía correr desde backend/ si no está instalado como paquete.
# Ajustaremos PYTHONPATH.
export PYTHONPATH=$PYTHONPATH:$(pwd)
./venv/bin/python3 -m uvicorn backend.app.main:app --port 8000 --reload &

# 5. Start Workers
echo "👷 Iniciando Workers (Ingest & Bot)..."
./venv/bin/python3 worker/worker_ingest.py &
./venv/bin/python3 -m worker.worker_bot &
./venv/bin/python3 tools/signal_tracker_worker.py &

# 6. Start Frontend
echo "💻 Iniciando Frontend (Port 3000)..."
cd frontend
npm run dev &
cd ..
# 7. Start Alpha Dashboard
echo "🚀 Iniciando Alpha Dashboard (Port 8501)..."
./venv/bin/python3 -m streamlit run tools/dashboard_signals.py --server.headless true &

echo "✅ Todo iniciado. Presiona Ctrl+C para detener."
echo "   - Frontend: http://localhost:3000"
echo "   - Backend: http://localhost:8000/docs"
echo "   - LLM: http://localhost:8002"
echo "   - Workers: Corriendo en segundo plano (ingestando datos cada minuto)"
echo "   - Alpha Signals: http://localhost:8501"

wait
