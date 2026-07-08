# MODULO 1: worker/worker_bot.py — Motor Principal del BOT

---

## Que Hace

Es el cerebro del sistema. Corre en loop infinito cada 5 segundos. Para cada activo monitoreado, lee datos de mercado, calcula indicadores, analiza la estructura del precio, y decide si genera una senal de trading. Si la genera, la pasa por el arbol de decision (documento 00) para determinar si se ejecuta o no.

---

## El Ciclo de 5 Segundos

Cada 5 segundos, el BOT hace esto para CADA activo activo:

```
1. Leer velas de la base de datos (1m, 5m, 15m)
   → Necesita minimo 400 velas historicas para operar
   → Si faltan datos, rellena hasta 3 velas sinteticas (forward-fill)

2. Calcular indicadores tecnicos sobre esas velas:
   → EMA20, EMA50, EMA200 (tendencias)
   → RSI (sobrecompra/sobreventa)
   → MACD (momentum)
   → ADX (fuerza de tendencia)
   → ATR (volatilidad)
   → Bollinger Bands (expansion/compresion)
   → SuperTrend (regimen de mercado)
   → VWAP (precio ponderado por volumen)

3. Analizar estructura de mercado (via structure_analyzer):
   → Detectar swings (puntos de giro)
   → Clasificar estructura: HH/HL (alcista) o LH/LL (bajista)
   → Buscar lineas de tendencia validas
   → Determinar fase: UPTREND, DOWNTREND, o RANGE

4. Consultar el risk_engine:
   → Obtener bias global de BTC (BULLISH/BEARISH/RANGE/VOLATILE)
   → Obtener grupo del activo (A, B, C) y su size_multiplier

5. Generar senal (si las condiciones lo ameritan):
   → Calcular score de 9 componentes (0-12 puntos)
   → Si score alcanza el minimo → ENTRY_LONG o ENTRY_SHORT
   → Si no → no genera senal para este activo en este ciclo

6. Si hay senal → pasar al arbol de decision (documento 00):
   → BOT ON/OFF → Kill Zones → DAY vs SWING → Guards → Ejecutar o no
```

---

## Como Genera una Senal

El BOT no opera por "intuicion". Usa un sistema de scoring con 9 componentes. Cada componente evalua un aspecto diferente del mercado y aporta puntos. Si la suma de puntos supera el minimo requerido, se genera la senal.

### Los 9 Componentes del Score

| Componente | Puntos Max | Que Evalua |
|---|---|---|
| **Alpha Module** | 10.0 | Senal ALPHA (expansion o reversal) — cuando activa, domina todo el score |
| **Momentum Breakout** | 4.0 | Ruptura de estructura (BOS) + vela fuerte + expansion de volumen |
| **FVG Tap** | 2.0-3.5 | Precio tocando un Fair Value Gap (hueco de precio) |
| **Liquidity Sweep** | 2.5-4.0 | Barrido de liquidez en extremos (caza de stops) |
| **Market Structure** | 2.0 | Estructura confirmada: HH+HL (alcista) o LH+LL (bajista) |
| **Market Phase** | 2.0 | Alineacion con la fase general del mercado |
| **Trend Line** | 1.5 | Precio respetando una linea de tendencia valida |
| **Orderflow** | 1.0 | Mas presion compradora que vendedora (o viceversa) |
| **Macro Trend** | 1.0 | Precio por encima de EMA200 (alcista) o debajo (bajista) |
| **MTF Confirmation** | 0.5 | MACD en 5 minutos confirmando la direccion |

**Maximo posible: 12.0 puntos**
**Confidence = score / 12.0** (ej: score 9.6 = confidence 0.80 = 80%)

### Como decide la direccion (LONG o SHORT)

El BOT evalua LONG y SHORT por separado. Cada uno tiene su propio score y su propio req_score (minimo requerido). Gana el lado que supere su req_score, siempre que ademas tenga confirmacion de micro-BOS (ruptura de estructura en timeframe menor).

```
Si score_long >= req_score_long Y micro-BOS alcista → ENTRY_LONG
Si score_short >= req_score_short Y micro-BOS bajista → ENTRY_SHORT
Si ninguno supera → no genera senal
```

### Que sube el req_score (hace mas dificil generar senal)

| Condicion | Penalizacion |
|---|---|
| Operar contra tendencia macro (contra EMA200) | +2.5 al req_score del lado contrario |
| Kill Zone HARD (17h, 22-02h UTC) | +99 a ambos lados (bloqueo total) |
| Kill Zone SOFT (Asia, weekend) con ADX < 30 | +2.0 a ambos lados |
| ADX > 100 + contra tendencia | req_score = 99 (bloqueo) |

### VWAP como filtro duro

Independiente del score, si el precio esta por debajo del VWAP, el score LONG se pone a 0 (bloqueo). Si esta por encima del VWAP, el score SHORT se pone a 0. El VWAP actua como un filtro binario que no se puede superar con mas puntos.

---

## Que Pasa Despues de Generar la Senal

Una vez que el scoring produce un ENTRY_LONG o ENTRY_SHORT, la senal se guarda en la base de datos (BotSignal + BotSignalScore). Luego entra al **arbol de decision** documentado en el modulo 00:

```
Senal generada
    ↓
BOT ON/OFF check
    ↓
DAY_MODE activo? → Pipeline de filtros (decide por calidad de la senal, NO por confidence)
DAY_MODE no activo? → SWING_MODE (decide por confidence >= 0.75)
    ↓
Pre-execution guards (burst, group exposure, volatility, anti-chase)
    ↓
Rollout check
    ↓
Ejecutar orden en OKX (o bloquear)
```

**Ver documento 00 para el arbol completo.**

---

## Gestion de Posiciones Abiertas

El BOT no solo genera senales — tambien monitorea las posiciones que ya estan abiertas y toma acciones de proteccion:

### Morning Shield
Verifica al inicio de sesion si las posiciones abiertas siguen alineadas con la tendencia. Si la tendencia cambio durante la noche, puede cerrar preventivamente.

### Trend Guard
Monitorea continuamente si la tendencia cambio despues de abrir una posicion. Si detecta cambio de estructura (ej: estaba en UPTREND y aparece un LH+LL), puede cerrar la posicion.

### Breakeven Stop
Cuando una posicion alcanza TP1 (primer take profit parcial), mueve el Stop Loss al precio de entrada. Asi la posicion ya no puede perder dinero — peor caso sale en breakeven.

### Trailing Stop
Para posiciones que siguen a favor, el SL se va moviendo progresivamente para proteger ganancias. Si el precio retrocede al trailing stop, se cierra con ganancia parcial.

### Cierre de Posicion Contraria
Si el BOT genera una senal LONG pero tiene una posicion SHORT abierta en el mismo simbolo, cierra primero la SHORT antes de abrir la LONG (y viceversa).

---

## Conexiones con Otros Modulos

| Modulo | Para Que lo Usa |
|---|---|
| **Base de datos** | Lee velas (PriceMinute), escribe senales (BotSignal, BotSignalScore, SignalPerformance) |
| **structure_analyzer.py** | Obtiene swings, fase de mercado, lineas de tendencia |
| **risk_engine.py** | Obtiene bias BTC, grupo del activo, size_multiplier |
| **day_mode/processor.py** | Delega evaluacion de senal cuando DAY_MODE esta activo |
| **day_mode/alpha/router.py** | Intenta generar senal ALPHA antes del scoring normal |
| **okx_client.py** | Ejecuta la orden en OKX cuando el arbol de decision lo permite |

---

## Referencia: Arbol de Decision

La logica completa de SWING vs DAY, BOT ON/OFF, Kill Zones, y Guards esta en:
**→ Ver `00_DECISION_SWING_vs_DAY_Arbol_Ejecucion.md`**
