# MODULO 6: worker/signal_watcher.py — Monitor de Senales

---

## Que Hace

Es un daemon que corre cada 10 segundos y responde una pregunta simple para cada senal activa: **¿el precio ya toco el Stop Loss o el Take Profit?**

No ejecuta ordenes ni calcula nada complejo. Solo lee las velas de la base de datos, replica lo que paso con el precio, y actualiza el estado de la senal.

---

## Como Funciona

```
Cada 10 segundos:
    |
    v
1. Buscar todas las senales con estado OPEN o ACTIVE
    |
    v
2. Para cada senal:
   a. Leer sus niveles: entry, SL, TP3
   b. Leer su direccion: LONG o SHORT
   c. Buscar todas las velas desde que se creo la senal
    |
    v
3. Reproducir lo que paso con el precio (state machine):

   Estado OPEN (senal emitida pero precio no llego a entry):
     → Si alguna vela contiene el precio de entrada → pasa a ACTIVE

   Estado ACTIVE (posicion abierta):
     → LONG: si el low de alguna vela <= SL → SL_HIT (perdida)
     → LONG: si el high de alguna vela >= TP3 → TP_HIT (ganancia)
     → SHORT: si el high >= SL → SL_HIT
     → SHORT: si el low <= TP3 → TP_HIT
    |
    v
4. Si el estado cambio → actualizar en base de datos
```

---

## Los Estados de una Senal

```
OPEN → Senal emitida, esperando que el precio llegue al entry
  ↓ (precio toca entry)
ACTIVE → Posicion abierta, monitoreando SL y TP
  ↓
SL_HIT → Precio toco el stop loss (perdida)
TP_HIT → Precio toco el take profit (ganancia)
```

SL_HIT y TP_HIT son estados terminales — una vez alcanzados, la senal ya no se monitorea.

---

## Que NO Hace

- NO ejecuta ordenes en OKX (eso lo hace okx_client.py)
- NO calcula MFE/MAE (eso lo hace signal_tracker_worker.py)
- NO detecta timeouts (eso lo hace signal_tracker_worker.py)
- NO tiene tolerancia en la comparacion — es exacta contra high/low
- Solo monitorea TP3, no TP1 ni TP2

---

## Diferencia con signal_tracker_worker.py

| Aspecto | signal_watcher (este modulo) | signal_tracker_worker (modulo 13) |
|---|---|---|
| Frecuencia | Cada 10 segundos | Cada 60 segundos |
| Que monitorea | Todas las senales (OPEN/ACTIVE) | Solo senales ejecutadas en OKX |
| Que detecta | SL_HIT / TP_HIT | SL_HIT / TP_HIT / TIMEOUT (24h) |
| Metricas | Solo estado | MFE%, MAE%, highest/lowest price |
| Datos de precio | Velas historicas de DB | Precio actual via API |

---

## Conexiones

| Se conecta a | Para que |
|---|---|
| **Base de datos** | Lee BotSignal y PriceMinute; actualiza estado de senales |
| **worker_bot.py** | Las senales que monitorea fueron creadas por el worker_bot |
