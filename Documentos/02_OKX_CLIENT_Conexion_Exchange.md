# MODULO 2: worker/okx_client.py — Conexion con Exchange OKX

---

## Que Hace

Es el puente entre el BOT y el exchange OKX. Cuando el arbol de decision (documento 00) aprueba una senal para ejecucion, este modulo recibe los datos (precio de entrada, SL, TP, direccion) y los convierte en una orden real en el exchange. Maneja toda la complejidad de comunicarse con OKX: precision de precios, apalancamiento, reintentos, y ordenes condicionales de SL/TP.

---

## Como Ejecuta una Orden

Cuando el BOT llama a `execute_order()`, pasa esto:

```
1. Recibe los datos de la senal:
   → Direccion (LONG o SHORT)
   → Precio de entrada
   → Stop Loss
   → Take Profit
   → Apalancamiento (6x DAY, 8x SWING)
   → Margen (10% del balance)

2. Normaliza el simbolo:
   → "BTCUSDT" → "BTC/USDT:USDT" (formato OKX para futuros perpetuos)

3. Valida que los niveles tengan sentido:
   → LONG: SL debe estar por debajo de entry, TP por encima
   → SHORT: SL por encima, TP por debajo
   → Si no cuadra → rechaza la orden

4. Calcula el tamano de la posicion:
   → Consulta el balance disponible en USDT
   → Aplica margin_pct (10%) y size_multiplier del risk_engine
   → Convierte a contratos segun el precio y apalancamiento
   → Minimo: 5 USDT de margen

5. Configura el apalancamiento en OKX para ese par

6. Normaliza la precision:
   → Cada par tiene diferente precision de precios y cantidades
   → Ajusta todos los valores al tick size del par
   → Verifica que el nocional supere el minimo del exchange

7. Envia la orden con SL/TP adjuntos:
   → Orden principal (limit o market)
   → Algo-order adjunta para Stop Loss (trigger en ultimo precio)
   → Algo-order adjunta para Take Profit (trigger en ultimo precio)

8. Si hay error → clasifica y decide si reintentar o no
```

---

## Ordenes Split (DAY_MODE con TP parcial)

Cuando DAY_MODE usa split execution (ej: 70% al TP1, 30% al TP2), el proceso es:

```
execute_split_order(payload_a, payload_b)

1. Ejecuta payload_a (70% de la posicion con TP1)
2. Si payload_a tiene exito → ejecuta payload_b (30% con TP2)
3. Si payload_a falla → no intenta payload_b

Resultados posibles:
→ split_success: ambas ordenes colocadas
→ partial_success: solo la primera funciono
→ split_failed: la primera fallo, no se intento la segunda
```

---

## Como Maneja Errores

No todos los errores son iguales. El modulo los clasifica y solo reintenta los que tienen sentido:

**Errores que SI reintenta** (con backoff exponencial):
- Rate limit (demasiadas peticiones)
- Timeout o error de red
- Exchange temporalmente no disponible

**Errores que NO reintenta** (fallo definitivo):
- Precision invalida (tick size, lot size)
- Balance insuficiente
- Orden duplicada (mismo clOrdId)

**Caso especial — error de modo de posicion:**
OKX tiene dos modos: "hedge" (long/short separados) y "net" (posicion neta). Si la orden falla porque el modo es incorrecto, el modulo cambia al otro modo y reintenta.

Reintentos: maximo 2 intentos, con espera de 0.35s × numero_de_intento entre cada uno.

---

## Proteccion Post-TP1: Breakeven

Cuando una posicion alcanza el primer take profit:

```
move_sl_to_breakeven(symbol, pos_side, entry_price)

1. Cancela la orden de SL actual
2. Crea nueva orden de SL al precio de entrada
3. La posicion ya no puede perder dinero
```

---

## Logging

El modulo registra todo para auditoria:

| Archivo | Que Registra |
|---|---|
| `logs/okx_trades.csv` | Trades exitosos: cuando, que, a que precio, cuanto |
| `logs/okx_errors.csv` | Errores: cuando, que par, que paso |
| `logs/okx_rejection_events.jsonl` | Detalle completo de rechazos con todos los parametros |

---

## Conexiones

| Viene de | Para que |
|---|---|
| **worker_bot.py** | Le pide ejecutar ordenes (execute_order o execute_split_order) |
| **risk_engine.py** | Provee el size_multiplier que ajusta el tamano de posicion |
| **day_mode/processor.py** | Construye los payloads (payload_a, payload_b) que este modulo ejecuta |
