# MODULO 7: day_mode/processor.py — Orquestador DAY_MODE

---

## Que Hace

Es el cerebro del modo DAY. Cuando el arbol de decision (documento 00) determina que DAY_MODE esta activo, delega la evaluacion de la senal a este modulo. Su trabajo es pasar la senal por una cadena de 8+ filtros progresivos. Si sobrevive todos, calcula el precio de entrada (orden limit), los niveles de SL/TP, y construye los payloads de orden para OKX.

**Punto clave:** DAY_MODE decide ejecutar basandose en estos filtros, NO en la confidence del score. Una senal con confidence baja se ejecuta si pasa los filtros. Una con confidence alta se bloquea si un filtro falla.

---

## La Cadena de Filtros

La senal pasa por estos filtros en orden. Si cualquiera la bloquea como HARD, se rechaza. Si la bloquea como SOFT, hay posibilidad de override:

```
Senal del worker_bot
    |
    v
1. GUARDRAIL — ¿Patron de perdidas reciente?
   Si 3+ SL_HIT en los ultimos 6 trades → BLOQUEAR
    |
    v
2. COUNTERTREND GUARD — ¿Va contra la tendencia macro?
   SHORT cuando EMA50 > EMA200 (mercado bull) → BLOQUEAR
   LONG cuando EMA50 < EMA200 (mercado bear) → BLOQUEAR
    |
    v
3. DYNAMIC VWAP MODE — ¿El VWAP filtra o solo observa?
   Si volatilidad alta (ATR_EWMA) → VWAP en modo LIVE (filtra activamente)
   Si volatilidad baja → VWAP en modo SHADOW (solo registra, no bloquea)
    |
    v
4. ALPHA MODULE — ¿Hay senal ALPHA disponible?
   Intenta generar senal de expansion o reversal (documento 10)
   Si encuentra una → la usa en lugar del scoring normal
    |
    v
5. STRUCTURE GATE — ¿La estructura del mercado soporta la operacion?
   (detalle en documento 08)
    |
    v
6. QUALITY FILTER — ¿La tendencia es de calidad?
   (detalle en documento 08)
    |
    v
7. TIMING FILTER — ¿El momento de entrada es bueno?
   (detalle en documento 08)
    |
    v
8. SESSION GUARD — ¿No estamos excediendo limites de sesion?
   (detalle en documento 09)
    |
    v
9. RSI EXHAUSTION — ¿El RSI indica agotamiento?
   LONG con RSI >= 70 → BLOQUEAR (sobrecompra)
   SHORT con RSI <= 30 → BLOQUEAR (sobreventa)
    |
    v
APROBADA → Calcular entry, SL/TP, construir payloads
```

---

## Overrides Inteligentes (cuando un filtro da SOFT block)

No todos los bloqueos son definitivos. Cuando un filtro da SOFT block, el processor evalua si hay condiciones para hacer override:

### Override F1: EMA200 Near

Cuando el precio esta muy cerca de la EMA200 y el filtro lo bloquea suavemente:

```
Si ADX es suficientemente fuerte → permitir con posicion reducida (50% del tamano normal)
```

Logica: Estar cerca de la EMA200 no es tan grave si hay tendencia fuerte detras.

### Override F2: Pullback Auto-Relax

Cuando el precio retrocedio demasiado lejos de la EMA20:

```
Si ha habido muchos bloqueos consecutivos en las ultimas 3 horas:
→ Relajar el limite progresivamente (factor 1.15x por cada bloqueo extra, max 2x)
→ Permitir con posicion reducida (70% del tamano normal)
```

Logica: Si el mercado constantemente quiere entrar pero el pullback lo bloquea, es posible que el limite sea demasiado estricto para las condiciones actuales.

---

## Regimenes de Entrada

Dependiendo de las condiciones, el processor elige como entrar:

| Modo | Cuando | Retroceso | Tamano |
|---|---|---|---|
| **PULLBACK_LIMIT** | Condicion normal | 50% del rango de la vela trigger | 100% |
| **BREAKOUT_FOLLOW** | ADX fuerte + senal OK | 0% (entra al close) | 70% |
| **EMA200_NEAR_RECOVERY** | Override F1 activo | Variable | 50% |

---

## Que Pasa Cuando la Senal es Aprobada

```
1. Calcular precio de entrada → build_limit_order() (documento 09)
   → Orden limit con retroceso al 50% del rango

2. Calcular SL/TP → calculate_dynamic_sl_tp() (documento 09)
   → SL basado en ATR, TP basado en Risk:Reward
   → Split execution segun ADX (70/30 si ADX fuerte)

3. Construir payloads de orden:
   → payload_a: orden principal (ej: 70% posicion, TP1)
   → payload_b: orden secundaria (ej: 30% posicion, TP2)

4. Retornar al worker_bot para que pase por los pre-execution guards
```

---

## Logging

Cada evaluacion (aprobada o rechazada) se registra en `logs/day_mode_evals.jsonl` con detalle completo: que filtro la bloqueo, por que, con que valores, que override se intento.

---

## Conexiones

| Viene de / Va hacia | Para que |
|---|---|
| **worker_bot.py** | Le envia la senal; recibe la decision (ejecutar o bloquear) |
| **filters.py** | Llama a structure gate, quality, y timing (documento 08) |
| **session_guard.py** | Llama a check_session_limits (documento 09) |
| **entry.py** | Calcula precio de la orden limit (documento 09) |
| **risk.py** | Calcula SL/TP dinamico (documento 09) |
| **alpha/router.py** | Intenta generar senal ALPHA (documento 10) |
