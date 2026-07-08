# MODULO 11: backend/ — API y Base de Datos

---

## Que Hace

Es la capa intermedia entre el frontend (lo que ves en el browser) y los datos del BOT (base de datos). Expone una API REST que permite consultar activos, precios, senales, performance, configuracion, y estado del sistema. Tambien define la estructura de todas las tablas de la base de datos.

---

## La API (FastAPI)

Corre en `http://localhost:8000` y ofrece estos grupos de endpoints:

| Grupo | Que permite |
|---|---|
| **/assets** | Ver activos monitoreados, agregar nuevos, activar/desactivar trading por simbolo (BOT ON/OFF por asset) |
| **/prices** | Consultar velas de precio historicas y ticker actual |
| **/signals** | Ver senales generadas, sus scores por componente, y performance historica |
| **/settings** | Leer y modificar configuracion del BOT en runtime (DAY_MODE on/off, rollout stage, overrides por simbolo) |
| **/system** | Estado de salud de los servicios (heartbeats del worker_ingest, worker_bot, etc) |
| **/metrics** | Analytics y metricas de rendimiento |
| **/llm** | Chat con el modelo de lenguaje local |
| **/health** | Health check basico |

---

## La Base de Datos (SQLite)

Todas las tablas que el sistema usa, definidas como modelos ORM (SQLAlchemy):

### Tablas de Mercado

**Asset** — Los activos que el BOT monitorea:
- symbol (BTCUSDT, ETHUSDT, etc)
- is_active: si el BOT lo analiza
- is_trading_active: si el BOT puede ejecutar ordenes en este activo (BOT ON/OFF por simbolo)

**PriceMinute** — Velas de 1 minuto (generadas por el modulo de ingestion):
- OHLCV: open, high, low, close, volume
- Unica por combinacion de (asset + timestamp)

### Tablas de Senales

**BotSignal** — Cada senal que el BOT genera:
- signal: ENTRY_LONG, ENTRY_SHORT
- confidence: score normalizado (0 a 1.0)
- reason_text: JSON con todo el detalle del analisis
- status: OPEN → ACTIVE → SL_HIT / TP_HIT

**BotSignalScore** — Desglose del score por componente:
- component: "Momentum Breakout", "FVG Tap", etc.
- score: puntos que aporto este componente
- description: por que se asignaron esos puntos

**SignalPerformance** — Tracking de como le fue a cada senal ejecutada:
- entry_price, sl_price, tp1_price, tp2_price, tp3_price
- highest_price, lowest_price (max favorable / max adverso)
- mfe_pct, mae_pct (Maximum Favorable/Adverse Excursion)
- status: ACTIVE, CLOSED, TIMEOUT
- outcome: TP_HIT, SL_HIT, TIMEOUT
- execution_type: DAY_MODE, SWING_MODE, DAY_MODE_BLOCKED, etc
- is_paper_trade: 0=real, 1=paper
- okx_order_id, okx_order_id_b: IDs de las ordenes en OKX

### Tablas de Exchange

**OkxOrderHistory** — Historial de ordenes sincronizado desde OKX:
- ord_id: ID de la orden en OKX
- cl_ord_id: ID del cliente (generado por el BOT, prefijo "BOT...")
- Estado, precios de fill, PnL, comisiones

**OkxActivePosition** — Snapshot de posiciones activas actuales:
- inst_id, pos_side, pos_size, avg_px, upl (PnL no realizado)

### Tabla de Sistema

**SystemStatus** — Heartbeats de los servicios:
- service_name: "worker_ingest", "worker_bot", etc
- last_heartbeat, status, details

---

## Configuracion de la DB

- **SQLite** con WAL mode (Write-Ahead Logging) para manejar escrituras concurrentes
- Busy timeout de 30 segundos (espera si la DB esta bloqueada)
- Pool pre-ping para detectar conexiones muertas

---

## Settings Dinamico

El archivo `settings.json` permite cambiar configuracion del BOT sin reiniciar:
- Activar/desactivar DAY_MODE
- Cambiar rollout stage
- Activar morning shield
- Override por simbolo

---

## Conexiones

| Quien se conecta | Para que |
|---|---|
| **Frontend React** | Consume todos los endpoints para mostrar datos |
| **worker_bot.py** | Lee y escribe senales, scores, performance |
| **worker_ingest.py** | Escribe velas en PriceMinute, heartbeat en SystemStatus |
| **signal_tracker_worker.py** | Lee/escribe SignalPerformance |
| **sync_okx_history.py** | Escribe OkxOrderHistory y OkxActivePosition |
