# MODULO 8: day_mode/filters.py — Los 3 Filtros del DAY_MODE

---

## Que Hace

Implementa los 3 filtros principales del pipeline DAY_MODE. Cada filtro evalua un aspecto diferente del mercado en un timeframe diferente. Si la senal no pasa un filtro, se bloquea (HARD = definitivo, SOFT = con posibilidad de override en el processor).

---

## Filtro 1: Structure Gate (velas de 5 minutos)

Pregunta: **¿La estructura del mercado soporta esta operacion?**

Evalua 4 cosas en secuencia:

### 1A. ¿El precio esta del lado correcto de la EMA200?

La EMA200 es la "linea macro" — separa mercado alcista de bajista.

```
LONG: precio debe estar POR ENCIMA de EMA200
SHORT: precio debe estar POR DEBAJO de EMA200
```

Si esta del lado equivocado pero MUY CERCA (dentro de 0.25%), da SOFT block en vez de HARD. El processor puede hacer override F1 si el ADX es fuerte.

### 1B. ¿Las EMAs estan alineadas?

La EMA50 y EMA200 deben confirmar la direccion:

```
LONG: EMA50 debe estar por encima de EMA200 (cruce alcista)
SHORT: EMA50 debe estar por debajo de EMA200 (cruce bajista)
```

Si no estan alineadas pero el gap es pequeno y las pendientes son favorables, puede relajar esta condicion.

### 1C. ¿El SuperTrend confirma?

SuperTrend es un indicador que clasifica el regimen del mercado:

```
LONG: SuperTrend debe indicar uptrend (direccion = 1)
SHORT: SuperTrend debe indicar downtrend (direccion = -1)
```

### 1D. ¿El precio no se alejo demasiado de la EMA20?

Mide la distancia entre el precio actual y la EMA20 (tendencia de corto plazo). Si el precio se fue muy lejos, significa que el impulso ya paso y entrar ahora es perseguir:

```
Distancia base maxima: 0.15% del precio

Pero se ajusta segun la fuerza de la tendencia (ADX):
  ADX debil (< 20): 0.15% (estricto)
  ADX medio (20-29): 0.19% (1.25x)
  ADX fuerte (>= 30): 0.285% (1.9x)
  Maximo: 0.45% (cap 3.0x)
```

Si excede → SOFT block (el processor puede hacer override F2 con auto-relax).

---

## Filtro 2: Trend Quality (velas de 5 minutos)

Pregunta: **¿La tendencia actual es de buena calidad o esta choppy?**

Evalua 4 indicadores de calidad:

### 2A. ¿Las EMAs no estan comprimidas? (Squeeze Check)

```
Si |EMA50 - EMA200| / precio < 0.08% → SOFT block
```

EMAs muy juntas = mercado sin direccion clara. No vale la pena operar.

### 2B. ¿La EMA200 tiene pendiente? (Flatness Check)

```
Si la pendiente de EMA200 en las ultimas 5 velas < 0.015% → SOFT block
```

EMA200 plana = mercado sin momentum macro.

### 2C. ¿No hay demasiados cruces? (Whipsaw Check)

```
Contar cuantas veces la EMA200 cruzo con el precio en las ultimas 30 velas
Si cruces > 6 → SOFT block
```

Muchos cruces = mercado choppy, las senales son poco confiables.

### 2D. ¿Hay suficiente volatilidad? (Bollinger Width)

```
BB width = 4 * Desviacion Estandar / precio
Si BB width < 1.2% → SOFT block
```

Bollinger Bands muy estrechas = mercado comprimido sin movimiento.

---

## Filtro 3: Timing Filters (velas de 1 minuto)

Pregunta: **¿El momento exacto de entrada es bueno?**

Evalua la micro-estructura en el minuto de la senal:

### 3A. ¿Hay volumen suficiente? (RVOL)

```
RVOL = volumen de la vela trigger / promedio de las ultimas 20 velas
Si RVOL < 1.5x → block
```

Sin volumen la senal puede ser ruido.

### 3B. ¿La vela no es exagerada? (Anti-Climax)

```
Si rango de la vela > 1.5x ATR → SOFT block
```

Una vela gigante significa que el movimiento ya paso — entrar ahora es tarde.

### 3C. ¿La vela no es insignificante? (Null Candle)

```
Si rango de la vela < 0.10x ATR → SOFT block
```

Una vela minuscula no tiene conviccion — puede ser falsa.

### 3D. ¿El precio esta del lado correcto del VWAP?

```
LONG: precio debe estar por encima del VWAP
SHORT: precio debe estar por debajo del VWAP
```

El VWAP tiene dos modos (configurados por el processor):
- **LIVE**: Filtra activamente (HARD block si falla)
- **SHADOW**: Solo registra, no bloquea

### 3E. ¿El precio esta sobre la EMA20?

```
LONG: precio >= EMA20
SHORT: precio <= EMA20
```

### 3F. ¿No hay impulso agotado?

```
Si hay 3+ velas consecutivas del mismo color → SOFT block
```

Muchas velas seguidas en la misma direccion = el impulso se esta agotando.

---

## Tipos de Bloqueo

| Tipo | Que pasa |
|---|---|
| **HARD block** | Rechazo definitivo — no hay override posible |
| **SOFT block** | El processor puede evaluar override (F1 para EMA200, F2 para pullback) |

---

## Conexiones

| Llamado por | Para que |
|---|---|
| **processor.py** | Ejecuta los 3 filtros en secuencia sobre la senal candidata |
| **indicator_ssot.py** | Funciones de VWAP usadas para el calculo de session VWAP |
