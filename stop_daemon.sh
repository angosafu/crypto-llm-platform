#!/bin/bash

echo "🛑 Deteniendo servicios..."

if [ -f "logs/llm.pid" ]; then
    kill $(cat logs/llm.pid) && echo "LLM detenido"
    rm logs/llm.pid
fi

if [ -f "logs/backend.pid" ]; then
    kill $(cat logs/backend.pid) && echo "Backend detenido"
    rm logs/backend.pid
fi

if [ -f "logs/ingest.pid" ]; then
    kill $(cat logs/ingest.pid) && echo "Worker Ingest detenido"
    rm logs/ingest.pid
fi

if [ -f "logs/bot.pid" ]; then
    kill $(cat logs/bot.pid) && echo "Worker Bot detenido"
    rm logs/bot.pid
fi

if [ -f "logs/frontend.pid" ]; then
    kill $(cat logs/frontend.pid) && echo "Frontend detenido"
    rm logs/frontend.pid
fi

echo "✅ Todo detenido."
