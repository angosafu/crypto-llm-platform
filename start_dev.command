#!/bin/bash

# ========================================================
# CRYPTO LLM PLATFORM - DEVELOPMENT LAUNCHER (DEV)
# ========================================================
# Usará:
# - DB: cryptodb_dev.sqlite
# - Backend Port: 8001
# - Frontend Port: 3001
# - Env: .env.dev

# 1. Asegurar ruta absoluta al proyecto
DIR="/Users/angosafu_server/crypto-llm-platform"
cd "$DIR"

echo "=================================================="
echo "   🛠️  CRYPTO LLM PLATFORM - MODO DESARROLLO (DEV)"
echo "=================================================="

# 2. Limpieza específica DEV (puertos 8001, 3001)
echo "🧹 Deteniendo procesos de desarrollo anteriores..."
# Matar procesos en puertos específicos si es posible, o por comando específico de dev
lsof -ti:8001 | xargs kill -9 2>/dev/null || true
lsof -ti:3001 | xargs kill -9 2>/dev/null || true

sleep 1

# 3. Lanzar
echo "🟢 Iniciando servicios DEV..."
chmod +x start_local_dev.sh
./start_local_dev.sh
