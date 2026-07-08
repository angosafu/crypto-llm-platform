#!/bin/bash

# Matar procesos hijos al salir
trap "kill 0" EXIT

echo "🚀 Iniciando Entorno de DESARROLLO (DEV)..."

# 0. Cargar variables de entorno DEV explícitamente para exportarlas a los subprocesos
# Aunque python-dotenv las carga, es mejor asegurar PYTHONPATH y otras.
export ENV_FILE=".env.dev"
# NOTA: uvicorn no carga .env por defecto si no usamos python-dotenv en codigo.
# Nuestra app usa config.py que lee os.environ o .env. 
# Pasaremos una variable de entorno especial para forzar el path del .env si nuestro codigo lo soporta,
# o simplemente confiamos en que al ejecutar desde shell con 'env $(cat .env.dev) ...' funcione.
# Mejor aún: Copiamos .env.dev a .env temporalmente? NO, eso rompe prod.
# Mejor estrategia: Modificar config.py para leer una variable ENV_PATH.

# 1. Setup Python Env
source venv/bin/activate

# 2. Start LLM Service (Compartido o Dev? Usaremos el mismo 8002 por ahora para ahorrar RAM, es stateless)
# echo "🧠 (LLM Service se asume corriendo o compartido, si no, descomentar abajo)"
# ...

# 3. Start Backend DEV (Port 8001)
echo "⚙️ Iniciando Backend DEV (Port 8001) usando .env.dev..."
export PYTHONPATH=$PYTHONPATH:$(pwd)
# Usamos 'env' para inyectar las variables de .env.dev en el proceso
# OJO: xargs es complicado con nuevas lineas. 
# Mejor enfoque: Usar una bandera en config.py. 
# Por ahora asumiremos que config.py busca .env, asi que haremos un truco:
# Asignar DATABASE_URL directo aqui.
export DATABASE_URL="sqlite:///./cryptodb_dev.sqlite"
export PORT=8001

./venv/bin/python3 -m uvicorn backend.app.main:app --port 8001 --reload &

# 4. Start Workers DEV
# Deben usar la DB dev.
echo "👷 Iniciando Workers DEV (Ingest & Bot)..."
# Ingest: ¿Duplicamos ingest? Si duplicamos, hacemos doble request a OKX.
# Para dev, quizás no necesitamos ingest real si usamos datos fake o compartidos?
# El usuario quiere "Mejoras en desarrollo". Si probamos logica de bot, necesitamos datos.
# Si usamos la misma API Key, doble rate limit.
# Riesgo: Rate Limit de OKX.
# Solución: DEV usará datos de la MISMA ingestión PROD? No, porque necesita DB separada.
# Solución: DEV Corre su propio ingest. Monitorizar uso de API.
export DATABASE_URL="sqlite:///./cryptodb_dev.sqlite"
./venv/bin/python3 -m worker.worker_bot &
./venv/bin/python3 worker/stream_ingest.py &

# 5. Start Frontend DEV (Port 3001)
echo "💻 Iniciando Frontend DEV (Port 3001)..."
cd frontend
# VITE_API_URL debe apuntar a 8001. Vite carga .env local.
# Crearemos un .env.development local en frontend o pasamos variable.
export VITE_API_URL="http://localhost:8001"
# Vite dev server
npm run dev -- --port 3001 --mode development &
cd ..

echo "✅ Entorno DEV iniciado (Port 3001 / 8001 / DB Dev)."
echo "   - Frontend: http://localhost:3001"
echo "   - Backend: http://localhost:8001/docs"

wait
