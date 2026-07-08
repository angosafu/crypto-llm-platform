# MODULO 3: Ingestion de Datos de Mercado

---

## Que Hace

Es el sistema de alimentacion de datos del BOT. Se conecta al WebSocket publico de OKX en tiempo real, recibe cada trade que ocurre, y los agrupa en velas de 1 minuto que guarda en la base de datos. Sin este modulo, el worker_bot no tendria datos para analizar.

---

## Como Fluyen los Datos

```
OKX Exchange (trades en tiempo real)
    ↓ WebSocket
stream_ingest / worker_ingest (recibe cada trade)
    ↓
candle_builder (agrupa trades en velas de 1 minuto)
    ↓
Base de datos (tabla PriceMinute)
    ↓
worker_bot (lee velas para generar senales)
```

---

## Como Funciona la Conexion

El modulo se conecta al WebSocket publico de OKX (`wss://ws.okx.com:8443/ws/v5/public`) y se suscribe al canal de trades de todos los activos monitoreados. OKX tiene un limite de 50 simbolos por mensaje de suscripcion, asi que los envia en chunks.

Si la conexion se cae (error de red, OKX reinicia, etc.), espera 5 segundos y se reconecta automaticamente. Esto corre en loop infinito — nunca se detiene voluntariamente.

---

## Como Se Construyen las Velas

El candle_builder recibe trades individuales (simbolo, precio, volumen, timestamp) y los convierte en velas OHLCV de 1 minuto:

```
Trade llega a las 10:30:15, BTC, $65,000
    → No hay vela para 10:30 → crea nueva vela
    → open=65000, high=65000, low=65000, close=65000

Trade llega a las 10:30:45, BTC, $65,100
    → Ya hay vela para 10:30 → actualiza
    → high=65100, close=65100

Trade llega a las 10:31:02, BTC, $65,050
    → Nuevo minuto (10:31) → cierra vela de 10:30, crea nueva de 10:31
    → La vela cerrada se guarda definitivamente en DB
```

Cada vela tiene: open, high, low, close, volume, y 3 variantes de volumen (raw en contratos, base en moneda, quote en USDT).

---

## Dos Versiones: stream_ingest vs worker_ingest

Existen dos archivos que hacen esencialmente lo mismo. `worker_ingest` es la version mejorada con:

- **Heartbeat cada 30 segundos**: Escribe en la tabla SystemStatus que sigue vivo, cuantos activos monitorea, y su estado ("running" o "retrying"). Esto permite al frontend mostrar si la ingestion esta funcionando.
- **Manejo de colisiones simplificado**: Si dos procesos intentan escribir la misma vela al mismo tiempo, resuelve el conflicto sin row locking.

---

## Conexiones

| Se conecta a | Para que |
|---|---|
| **OKX WebSocket** | Recibir trades en tiempo real |
| **Base de datos (PriceMinute)** | Guardar las velas construidas |
| **SystemStatus** | worker_ingest registra heartbeat para monitoreo |
| **worker_bot.py** | Lee las velas que este modulo genera |
