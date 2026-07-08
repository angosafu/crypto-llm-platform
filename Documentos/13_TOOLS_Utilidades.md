# MODULO 13: Servicios Auxiliares (Tools + LLM)

---

## Que Hace

Son 3 servicios que corren como daemons independientes del worker_bot. Cada uno tiene su propio loop y su propia responsabilidad:

1. **Signal Tracker** — Monitorea como le va a cada trade ejecutado
2. **OKX Sync** — Sincroniza ordenes y posiciones reales desde el exchange
3. **LLM Service** — Proxy para consultas al modelo de lenguaje local

---

## Signal Tracker Worker (cada 60 segundos)

### Que hace

Monitorea las senales que fueron EJECUTADAS (que tienen un okx_order_id real) y rastrea su performance en tiempo real:

```
Cada 60 segundos:
    |
    v
1. Buscar senales ACTIVE con orden real en OKX

2. Para cada senal:
   a. Obtener precio actual
   b. Actualizar highest_price (maximo alcanzado)
   c. Actualizar lowest_price (minimo alcanzado)
   d. Calcular MFE% — cuanto llego a ganar en su mejor momento
   e. Calcular MAE% — cuanto llego a perder en su peor momento

3. Detectar cierre:
   → LONG: precio <= SL → SL_HIT / precio >= TP → TP_HIT
   → SHORT: precio >= SL → SL_HIT / precio <= TP → TP_HIT
   → Mas de 24 horas → TIMEOUT

4. Si se cerro: congelar precios y registrar outcome
```

### Diferencia con signal_watcher.py (modulo 06)

| | signal_watcher | signal_tracker |
|---|---|---|
| Frecuencia | 10 seg | 60 seg |
| Que mira | Todas las senales | Solo las ejecutadas en OKX |
| Metricas | Solo estado | MFE%, MAE%, highest/lowest |
| Timeout | No detecta | Si (24 horas) |

Ambos coexisten — signal_watcher es rapido y ligero, signal_tracker es mas completo.

---

## OKX Sync Worker (cada 60 segundos)

### Que hace

Sincroniza el historial de ordenes y posiciones activas desde la API REST de OKX hacia la base de datos local. Asi el frontend puede mostrar datos reales del exchange sin consultar a OKX directamente.

```
Cada 60 segundos:
    |
    v
1. Determinar tipo de sync:
   → Incremental: desde la ultima sincronizacion
   → Full: ultimos 3 meses (si es la primera vez)

2. Pedir ordenes a OKX (con paginacion automatica):
   → Ordenes recientes (< 7 dias)
   → Ordenes de archivo (> 7 dias)
   → Fills/ejecuciones recientes y de archivo

3. Cruzar ordenes con fills:
   → Calcular fill_count, PnL agregado, comisiones totales
   → Deduplicar por ord_id

4. Sincronizar posiciones activas:
   → Borrar snapshot anterior
   → Insertar snapshot actual de posiciones abiertas

5. Guardar todo en base de datos:
   → Upsert en OkxOrderHistory (insertar o actualizar)
   → Reemplazar OkxActivePosition
```

### Autenticacion con OKX

Usa su propio cliente REST (no CCXT) con firma HMAC-SHA256 para autenticarse contra la API v5 de OKX. Incluye rate limiting de 0.5 segundos entre llamadas paginadas.

---

## LLM Service (servidor permanente)

### Que hace

Es un servidor FastAPI que actua como proxy entre el frontend y el modelo de lenguaje local (Ollama con llama3.1:8b). Corre en `http://localhost:8001`.

```
Frontend (LLMChat) → POST /generate → LLM Service → Ollama → Respuesta
```

| Endpoint | Que hace |
|---|---|
| GET /health | Dice si Ollama esta disponible y que modelo usa |
| POST /generate | Envia prompt al LLM, retorna respuesta (timeout 120s) |

Parametros del modelo: temperatura 0.7, contexto 4096 tokens, max 512 tokens por respuesta.

---

## Diagrama de Servicios

```
┌─────────────┐     ┌──────────┐     ┌──────────┐
│  Frontend   │────→│ Backend  │────→│  SQLite  │
│  (React)    │     │ API:8000 │     │   (DB)   │
└─────────────┘     └──────────┘     └────┬─────┘
      │                                    │
      │             ┌──────────┐     ┌─────┴──────────────────────┐
      └────────────→│  LLM     │     │  Workers que leen/escriben │
                    │ Svc:8001 │     │                            │
                    └────┬─────┘     │  worker_bot (5s)           │
                         │           │  worker_ingest (continuo)  │
                    ┌────┴─────┐     │  signal_watcher (10s)      │
                    │  Ollama  │     │  signal_tracker (60s)      │
                    │ llama3.1 │     │  sync_okx_history (60s)    │
                    └──────────┘     └────────────────────────────┘
```

---

## Conexiones

| Servicio | Lee de | Escribe en |
|---|---|---|
| **signal_tracker** | SignalPerformance, precios actuales | SignalPerformance (MFE/MAE, outcome) |
| **sync_okx_history** | API REST de OKX | OkxOrderHistory, OkxActivePosition |
| **LLM service** | Ollama local | Nada (stateless) |
