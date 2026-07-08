# MODULO 5: worker/risk_engine.py — Motor de Gestion de Riesgo

---

## Que Hace

Gestiona el riesgo a nivel de portfolio. Responde dos preguntas antes de cada operacion:

1. **Como esta el mercado global?** Monitorea BTC para determinar si estamos en mercado alcista, bajista, lateral, o volatil.
2. **Cuanto deberia arriesgar en este activo?** Segun el estado del mercado y el tipo de activo, ajusta el tamano de posicion (o bloquea la operacion).

---

## Como Determina el Estado Global del Mercado

El risk_engine mira BTC como referencia del mercado global. Cada ciclo del worker_bot le envia el precio actual de BTC junto con sus EMAs y ADX:

```
Precio > EMA50 Y Precio > EMA200 → BULLISH (todo alineado al alza)
Precio < EMA50 Y Precio < EMA200 → BEARISH (todo alineado a la baja)
EMAs cruzadas + ADX <= 25         → RANGE (lateral, sin fuerza)
EMAs cruzadas + ADX > 25          → VOLATILE (movimiento fuerte pero sin direccion)
```

Este estado se usa despues para decidir cuanto operar en cada activo.

---

## Grupos de Correlacion

No todos los activos se comportan igual. El modulo los clasifica en 3 grupos segun su correlacion con BTC:

| Grupo | Activos | Comportamiento |
|---|---|---|
| **GROUP_A** (Lideres) | BTC, ETH, SOL, BNB, ADA, AVAX, LINK, NEAR | Se mueven con BTC — alta correlacion |
| **GROUP_B** (Seguidores) | XRP, XLM, DOGE, SUI, INJ, TRX | Siguen a BTC con retraso — correlacion media |
| **GROUP_C** (Especulativos) | SHIB, PEPE, BIGTIME, W | Vida propia — alta volatilidad, baja correlacion |

---

## La Matriz de Sizing

Cruzando el estado del mercado con el grupo del activo, el risk_engine decide cuanto operar:

### Mercado BULLISH (alcista)

| Grupo | Multiplicador | Logica |
|---|---|---|
| A (Lideres) | 1.0x (100%) | Mercado a favor, activos fuertes → operar normal |
| B (Seguidores) | 1.0x (100%) | Mercado a favor → operar normal |
| C (Especulativos) | 0.8x (80%) | Riesgo inherente alto → reducir un poco |

### Mercado BEARISH (bajista)

| Grupo | Multiplicador | Logica |
|---|---|---|
| A (Lideres) | 1.0x | Activos solidos, shorts viables |
| B (Seguidores) | 0.9x | Menor conviccion → reducir |
| C (Especulativos) | 0.6x | Shorts en shitcoins es peligroso → reducir mucho |

### Mercado RANGE (lateral) — WR historico 35.3%

| Grupo | Multiplicador | Logica |
|---|---|---|
| A | **0.0x (BLOQUEADO)** | No operar — el WR es demasiado bajo |
| B | **0.0x (BLOQUEADO)** | No operar |
| C | **0.0x (BLOQUEADO)** | No operar |

**En mercado RANGE, el risk_engine bloquea TODOS los activos.** Esto es resultado del analisis de Marzo 2026 donde el WR en RANGE fue solo 35.3%.

### Mercado VOLATILE (volatil sin direccion)

| Grupo | Multiplicador | Logica |
|---|---|---|
| A | 1.0x | Lideres aguantan la volatilidad |
| B | 0.7x | Reducir exposicion |
| C | **0.0x (BLOQUEADO)** | Especulativos en volatilidad = ruleta → no operar |

---

## Como Se Aplica el Multiplicador

El multiplicador (size_multiplier) se pasa al okx_client.py cuando ejecuta la orden:

```
Ejemplo: Balance 1000 USDT, margin 10%, leverage 6x

Sin risk_engine: 1000 * 0.10 * 6 = 600 USDT de posicion
Con multiplier 0.8x: 1000 * 0.10 * 0.8 * 6 = 480 USDT de posicion
Con multiplier 0.0x: BLOQUEADO — no abre posicion
```

---

## Saturacion de Clusters

El risk_engine tambien cuenta cuantas posiciones activas hay por grupo para evitar sobreconcentracion. Los limites son:

| Grupo | Max Posiciones Activas |
|---|---|
| A | 2 |
| B | 2 |
| C | 1 |

Si ya hay 2 posiciones abiertas en GROUP_A (ej: BTC long + ETH long), no abre una tercera en SOL aunque la senal sea buena. Esto se aplica via el Group Exposure Guard en el arbol de decision (documento 00).

---

## Conexiones

| Lo usa | Para que |
|---|---|
| **worker_bot.py** | Actualiza bias BTC cada ciclo; consulta size_multiplier antes de ejecutar |
| **okx_client.py** | Recibe el size_multiplier para ajustar el tamano de la orden |
| **day_mode/processor.py** | Consulta bias global para decisiones de filtro |
| **day_mode/alpha/expansion.py** | Usa correlacion BTC para filtrar senales de altcoins |
