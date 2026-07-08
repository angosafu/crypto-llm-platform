# Crypto LLM Platform

Plataforma de trading algorítmico potenciada por LLMs locales.

## 🚀 Inicio Rápido

El proyecto está diseñado para funcionar localmente sin necesidad de Docker (aunque incluye configuración para ello).

### Prerrequisitos
- Python 3.11+
- Node.js & npm

## 🔑 Credenciales OKX
- Variables requeridas: `OKX_API_KEY`, `OKX_SECRET`, `OKX_PASSPHRASE`.
- Usa `OKX_SECRET` como clave principal; `OKX_SECRET_KEY` queda solo como alias legacy para compatibilidad puntual.

### Ejecución (Modo Interactivo)
Para ver los logs en tiempo real y detener con `Ctrl+C`:
```bash
./start_local.sh
```

### Ejecución (Modo Demonio / Background)
Para dejarlo corriendo y cerrar la terminal:
```bash
./start_daemon.sh
```
Para detenerlo:
```bash
./stop_daemon.sh
```

## 🏗 Arquitectura

- **Frontend**: React + Vite (Puerto 3000)
- **Backend**: FastAPI (Puerto 8000)
- **LLM Service**: Servicio HTTP aislado para el modelo (Puerto 8002)
- **Database**: SQLite local (`cryptodb.sqlite`)
- **Workers**: Scripts en Python que corren en background:
  - `worker_ingest.py`: Descarga velas de 1m desde Binance.
  - `worker_bot.py`: Calcula indicadores (EMA) y genera señales.

## 📁 Estructura del Proyecto

- `/backend`: API Principal (FastAPI).
- `/frontend`: Dashboard (React).
- `/llm-service`: Microservicio para el modelo de IA.
- `/worker`: Scripts de ingesta de datos y bot de trading.
- `/tools`: Scripts de utilidad (`check_db_status.py`).

## 🛠 Comandos Útiles

**Verificar estado de la base de datos:**
```bash
./venv/bin/python3 tools/check_db_status.py
```

**Instalar dependencias manualmente:**
```bash
pip install -r backend/requirements.txt
cd frontend && npm install
```
