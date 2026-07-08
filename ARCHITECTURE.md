# 📐 Arquitectura General del Crypto LLM Platform

## 1️⃣ Visión de alto nivel

```mermaid
flowchart TD
    subgraph Frontend[Dashboard (React / Next.js)]
        UI[Interfaz de usuario]
        Config[Selección de criptos]
        Charts[Gráficos OHLC]
        BotPanel[Panel del Bot]
        LLMChat[Chat con LLM]
    end

    subgraph Backend[API Backend (FastAPI)]
        A1[POST /assets]
        A2[GET /assets]
        P1[GET /prices]
        S1[GET /signals]
        L1[POST /llm/chat]
        W1[Worker Scheduler]
        B1[Motor Bot]
    end

    subgraph Ingestor[Servicio de Ingesta (Worker)]
        I1[Consulta símbolos activos]
        I2[API Binance / CoinGecko]
        I3[Persistencia en PostgreSQL]
    end

    subgraph DB[Base de datos PostgreSQL]
        T1[assets]
        T2[prices_minute]
        T3[bot_signals]
        T4[bot_config]
    end

    subgraph LLM[Servicio LLM (GPT‑OSS 20B)]
        LLMServer[HTTP /generate]
    end

    UI --> Config --> Backend
    UI --> Charts --> Backend
    UI --> BotPanel --> Backend
    UI --> LLMChat --> Backend
    Backend --> A1 & A2 & P1 & S1 & L1
    Backend --> W1 --> Ingestor
    Backend --> B1 --> DB
    Ingestor --> I1 --> I2 --> I3 --> DB
    L1 --> LLMServer
    DB --> T1 & T2 & T3 & T4
```

## 2️⃣ Componentes y responsabilidades

| Componente | Tecnologías | Responsabilidades |
|------------|-------------|-------------------|
| **Frontend (Dashboard)** | React (o Next.js) + Vite | - Selección de criptos a seguir.<br>- Visualización de gráficos OHLC (1m, 5m, 1h).<br>- Panel de control del bot (activar/desactivar, estado de posiciones).<br>- Chat con el LLM para preguntas analíticas. |
| **API Backend** | Python + FastAPI | - Exponer los endpoints REST que consume el dashboard.<br>- Orquestar la llamada al servicio LLM.<br>- Coordinar el worker de ingestión y el motor del bot.<br>- Validar y serializar datos. |
| **Servicio de Ingesta (Worker)** | APScheduler / Celery Beat / simple loop | - Cada minuto leer los símbolos activos desde la tabla `assets`.<br>- Obtener velas OHLC de Binance / CoinGecko **solo** para esos símbolos.<br>- Guardar/actualizar en `prices_minute`. |
| **Base de datos** | PostgreSQL (SQLAlchemy ORM) | - `assets` – criptos que el usuario sigue.<br>- `prices_minute` – velas de 1 minuto.<br>- `bot_signals` – señal más reciente por símbolo.<br>- `bot_config` – parámetros de estrategia (EMA, RSI, etc.). |
| **Motor de Trading Bot** | Python (pandas, ta‑lib) | - Consumir datos de `prices_minute` y `bot_config`.
- Generar señales (ej. cruce de EMA, sobre‑compra/venta RSI).
- Persistir en `bot_signals`.
- Opcional: enviar órdenes a un exchange vía API. |
| **Servicio LLM (GPT‑OSS 20B)** | vLLM / TGI / Ollama (local) | - Exponer `POST /generate` (JSON `{prompt, max_tokens}`).
- Recibir el prompt estructurado del backend y devolver texto. |

## 3️⃣ API Backend – Endpoints esenciales

```http
# 1️⃣ Gestión de assets (cryptos a seguir)
POST   /assets          -> {symbol: "BTCUSDT"}
GET    /assets          -> [{id, symbol, is_active}]

# 2️⃣ Obtención de precios
GET    /prices?symbol=BTCUSDT&tf=1m   -> [{timestamp, open, high, low, close, volume}]

# 3️⃣ Señales del bot
GET    /signals?symbol=BTCUSDT        -> {timestamp, signal, confidence, reason_text}

# 4️⃣ Chat con LLM
POST   /llm/chat                     -> {symbols: ["BTCUSDT"], message: "¿Cómo ves BTC..."}

# 5️⃣ Control del bot por símbolo
POST   /bot/activate   {symbol: "BTCUSDT"}
POST   /bot/deactivate {symbol: "BTCUSDT"}
GET    /bot/status     -> [{symbol, active, last_signal}]
```

## 4️⃣ Flujo de una petición de chat LLM

1. **Frontend** envía `POST /llm/chat` con los símbolos de interés y la pregunta del usuario.
2. **Backend**:
   - Recupera los últimos 30 precios y la última señal del bot para cada símbolo.
   - Construye un *prompt* estructurado (ver `llm.py`).
   - Llama al **Servicio LLM** (`POST /generate`).
   - Si el LLM falla o no hay datos, devuelve el mensaje de fallback:
     `"No tengo la información suficiente para dar una respuesta concreta."`
3. **Frontend** muestra la respuesta al usuario.

## 5️⃣ Ingesta de datos (Worker) – Pseudocódigo

```python
while True:
    active_symbols = db.session.query(Asset).filter(Asset.is_active).all()
    for asset in active_symbols:
        candles = fetch_binance_klines(asset.symbol, interval="1m", limit=60)
        upsert_price_minute(candles)
    sleep(60)
```

## 6️⃣ Bot de trading – Lógica básica (ejemplo EMA crossover)

```python
def compute_signal(df: pd.DataFrame) -> BotSignal:
    df["ema_fast"] = df["close"].ewm(span=12, adjust=False).mean()
    df["ema_slow"] = df["close"].ewm(span=26, adjust=False).mean()
    if df["ema_fast"].iloc[-1] > df["ema_slow"].iloc[-1] and \
       df["ema_fast"].iloc[-2] <= df["ema_slow"].iloc[-2]:
        return BotSignal(signal="BUY", confidence=0.8, reason_text="EMA crossover")
    elif df["ema_fast"].iloc[-1] < df["ema_slow"].iloc[-1] and \
         df["ema_fast"].iloc[-2] >= df["ema_slow"].iloc[-2]:
        return BotSignal(signal="SELL", confidence=0.8, reason_text="EMA crossunder")
    return BotSignal(signal="HOLD", confidence=0.5, reason_text="No clear trend")
```

## 7️⃣ Roadmap de implementación (pasos sugeridos)

1. **Crear la base de datos** y ejecutar migraciones (Alembic) para `assets`, `prices_minute`, `bot_signals`, `bot_config`.
2. **Implementar los endpoints FastAPI** descritos arriba.
3. **Desarrollar el worker** (APScheduler) que ingiere datos.
4. **Implementar el motor del bot** y exponer endpoints de control.
5. **Desplegar el modelo GPT‑OSS 20B** (vLLM/TGI) y probar la integración.
6. **Construir el frontend** con React (Vite) y conectar a la API.
7. **Añadir health‑checks, logging estructurado y pruebas unitarias**.
8. **Opcional**: integrar ejecución real de órdenes vía Binance API.

---

> **Próximos pasos**: si deseas que generemos los archivos de código base (routers, modelos, worker, frontend skeleton) o un *workflow* para automatizar la puesta en marcha, avísame y lo crearemos. 🚀
