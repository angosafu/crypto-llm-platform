# MODULO 10: day_mode/alpha/ — Modulo ALPHA (Expansion + Reversal)

---

## Que Hace

Es un generador de senales especiales dentro del DAY_MODE. Busca dos patrones especificos de alta probabilidad que el scoring normal del worker_bot puede no capturar bien. Cuando detecta uno, genera su propia senal con entry/SL/TP que puede dominar el score (hasta 10 de 12 puntos).

Se evalua ANTES de los filtros normales. Si el ALPHA genera senal, el scoring normal no se usa.

---

## Los Dos Patrones

### Patron 1: Expansion (Squeeze → Breakout)

**Idea:** El mercado se comprime (baja volatilidad), acumula energia, y luego explota en una direccion.

```
Deteccion paso a paso:

1. SQUEEZE: ¿La volatilidad se comprimio?
   ATR de la vela anterior < 80% del ATR promedio (20 velas)
   → Si: el mercado esta "apretado", acumulando

2. EXPANSION: ¿Hubo explosion?
   Rango de la vela actual > 1.80x el rango promedio (10 velas)
   → Si: el mercado exploto — hay breakout

3. VOLUMEN: ¿Hay participacion real?
   Volumen actual > 1.50x el volumen promedio (20 velas)
   → Si: no es un movimiento falso — hay instituciones detras

4. DIRECCION: ¿Hacia donde rompio?
   Precio rompe highs de las N velas anteriores → LONG
   Precio rompe lows de las N velas anteriores → SHORT

5. FILTROS ADICIONALES:
   - BTC Correlation (altcoins): no LONG si BTC bearish, no SHORT si BTC bullish
   - RSI: no LONG si RSI > 75 (sobrecompra), no SHORT si RSI < 25 (sobreventa)
   - EMA50: precio debe estar del lado correcto de la EMA50
```

**Niveles:**
- Entry: 25% de retroceso del rango actual
- SL: 1.20x ATR desde el entry
- TP1: 1.50x la distancia de riesgo

### Patron 2: Reversal (Sweep + Rejection)

**Idea:** El precio barre la liquidez en un extremo (caza stops), es rechazado con fuerza, y revierte.

```
Deteccion paso a paso:

1. SWEEP: ¿Hubo barrido de liquidez?
   LONG: precio bajo mas que los lows de las ultimas 20 velas
   SHORT: precio subio mas que los highs de las ultimas 20 velas
   → Si: barrieron los stops — liquidez tomada

2. REJECTION: ¿Fue rechazado?
   El cierre esta por encima del 50% del rango de la vela
   → Si: la vela cerro lejos del extremo — hay rechazo institucional

3. VOLUMEN: ¿Hay reaccion?
   Volumen > 1.40x el promedio (20 velas)
   → Si: participacion fuerte en el rechazo

4. MICRO-BOS (confirmacion en 1 minuto):
   LONG: la siguiente vela de 1m cierra por encima del high de la trigger
   SHORT: la siguiente vela de 1m cierra por debajo del low de la trigger
   → Si: confirmacion de cambio de momentum

5. RSI DIVERGENCIA:
   LONG: RSI muestra higher low (divergencia bullish) y RSI < 50
   SHORT: RSI muestra lower high (divergencia bearish) y RSI > 50

6. RESTRICCIONES:
   - Solo funciona cuando ADX < 20 (tendencia debil — los reversals no funcionan en tendencias fuertes)
   - Solo aplica a BTC y ETH (activos de alta liquidez)
```

**Niveles:**
- Entry: 15% de retroceso del rango
- SL: 1.0x ATR desde el low (LONG) o high (SHORT)
- TP1: 1.20x la distancia de riesgo

---

## Prioridad y Routing

```
El processor llama al router:
  1. Primero intenta Reversal (prioridad)
  2. Si no hay reversal → intenta Expansion
  3. Si encuentra senal → la usa, el scoring normal no aplica
  4. Si no encuentra nada → el scoring normal continua
```

Logica: Los reversals son mas raros pero mas confiables cuando ocurren. Los breakouts son mas comunes pero con mas falsos positivos. Por eso reversal tiene prioridad.

---

## Comparacion Rapida

| Aspecto | Expansion | Reversal |
|---|---|---|
| Busca | Compresion → explosion | Barrido → rechazo |
| ADX requerido | Sin limite | Solo ADX < 20 |
| Activos | Todos | Solo BTC/ETH |
| Entry retrace | 25% | 15% |
| SL (ATR mult) | 1.20x | 1.0x |
| TP1 (Risk:Reward) | 1.50x | 1.20x |
| Confirmacion | Breakout de N velas | mBOS en 1m + RSI divergencia |

---

## Conexiones

| Viene de / Va hacia | Para que |
|---|---|
| **processor.py** | Lo llama antes de los filtros; si genera senal, domina el pipeline |
| **worker_bot.py** | Asigna hasta 10 puntos al score cuando hay senal ALPHA activa |
