# MODULO 0: Arbol de Decision — SWING vs DAY vs SIGNAL_ONLY

**Archivo fuente:** `worker/worker_bot.py` (lineas ~2060-2650)
**Funcion:** Decidir si una senal se ejecuta como DAY_MODE, SWING_MODE, o queda solo como registro

---

## Resumen Ejecutivo

Cuando el BOT genera una senal (ENTRY_LONG o ENTRY_SHORT), la senal NO se ejecuta automaticamente. Pasa por un arbol de decision con multiples niveles de validacion que determina el **tipo de ejecucion** final. El arbol prioriza DAY_MODE sobre SWING_MODE — si DAY_MODE esta activo, SWING_MODE no se evalua.

**Diferencia fundamental en como cada modo decide ejecutar:**

- **DAY_MODE**: Decide basandose en su **pipeline de filtros** (structure gate, quality, timing, session guard, etc.). La confidence del score NO es lo que determina si se ejecuta — es el resultado de los filtros. DAY_MODE puede ejecutar senales de cualquier confidence siempre que pasen los filtros.
- **SWING_MODE**: Decide basandose en la **confidence del score** (>= 0.75). No tiene pipeline de filtros propios mas alla del guardrail.

---

## Tipos de Ejecucion Posibles

| Tipo | Significado | Ejecuta Orden? |
|---|---|---|
| DAY_MODE | Orden limit ejecutada via pipeline DAY | Si |
| DAY_MODE_BLOCKED | DAY intento pero fue bloqueado | No |
| SWING_MODE | Orden market ejecutada via pipeline SWING | Si |
| SWING_MODE_BLOCKED | SWING intento pero fue bloqueado | No |
| SIGNAL_ONLY_SUB80 | Confidence entre shadow y primary threshold | No |
| SIGNAL_ONLY_BOT_OFF | Cliente OKX no disponible | No |
| SIGNAL_ONLY_ASSET_OFF | Asset tiene trading desactivado | No |
| SIGNAL_ONLY_SKIPPED | No entro a ninguna ruta | No |
| SIGNAL_ONLY_UNROUTED | Defensa final — senal sin ruta | No |
| PENDING | Estado inicial (nunca deberia quedar asi) | No |

---

## BOT ON / BOT OFF

Antes de que el arbol de decision se evalúe, hay dos condiciones previas que determinan si el BOT puede ejecutar ordenes o solo registrar señales:

### Nivel 1: Cliente OKX (BOT ON/OFF global)

Al iniciar el worker_bot.py, se intenta crear una instancia de `OKXClient()`:

```
try:
    okx_bot = OKXClient()     → BOT ON (puede ejecutar)
except:
    okx_bot = None             → BOT OFF (solo genera señales)
```

Si `okx_bot` es None, **ninguna senal se ejecuta**. Todas quedan como `SIGNAL_ONLY_BOT_OFF`. El BOT sigue generando señales y guardandolas en DB, pero no envía ordenes a OKX.

### Nivel 2: Asset Trading Active (ON/OFF por simbolo)

Cada activo tiene un flag `is_trading_active` en la tabla `assets`:

```
is_trading_active = True   → Este simbolo puede ejecutar ordenes
is_trading_active = False  → Solo genera señales (SIGNAL_ONLY_ASSET_OFF)
```

Se controla desde el frontend (boton toggle por activo) o via API `POST /assets/{id}/toggle`.

### Nivel 3: OKX Health Check (verificacion en runtime)

Incluso con BOT ON + Asset ON, antes de cada ejecucion se verifica que OKX responda:

```
_okx_health_ok():
    → Hace fetch_ticker("BTC/USDT:USDT") cada 60s (cache TTL)
    → Si falla → DAY_MODE_BLOCKED "Bot OFF: cliente OKX no disponible"
```

### Resumen BOT ON/OFF

```
¿okx_bot existe?
    NO → SIGNAL_ONLY_BOT_OFF (todo el sistema)
    SI ↓
¿asset.is_trading_active?
    NO → SIGNAL_ONLY_ASSET_OFF (este simbolo)
    SI ↓
¿_okx_health_ok()?
    NO → DAY_MODE_BLOCKED (OKX no responde)
    SI → Entrar al arbol de decision
```

---

## Kill Zones (Horarios Bloqueados)

El BOT tiene zonas horarias donde NO opera o exige condiciones mas estrictas, basadas en Win Rate historico por sesion:

### Kill Zones HARD (bloqueo total, sin excepcion)

Cuando el WR historico es < 15%, el BOT bloquea completamente (req_score += 99, imposible de alcanzar):

| Zona | Horario UTC | WR Historico | Efecto |
|---|---|---|---|
| NY Slowdown | 17:00-17:59 UTC | 0% | **BLOQUEO TOTAL** |
| NY Close / Asia Pre-Open | 22:00-01:59 UTC | 0-12.5% | **BLOQUEO TOTAL** |

```
if is_ny_slowdown or is_ny_close_zone:
    req_score_long += 99.0
    req_score_short += 99.0
    → Ninguna senal puede alcanzar score suficiente = bloqueo efectivo
```

### Kill Zones SOFT (penalizacion condicional por ADX)

En zonas de baja liquidez, el BOT penaliza la entrada SALVO que el ADX sea >= 30 (tendencia fuerte):

| Zona | Horario UTC | Condicion | Efecto |
|---|---|---|---|
| Fin de semana | Sabado + Domingo | ADX < 30 | req_score += 2.0 |
| Sesion Asia | 00:00-07:59 UTC | ADX < 30 | req_score += 2.0 |

```
if (is_weekend or is_asian_session) and curr_adx < 30:
    req_score_long += 2.0
    req_score_short += 2.0
    → Mas difícil (pero no imposible) generar senal
```

Si ADX >= 30, la penalizacion NO se aplica (tendencia fuerte justifica operar en baja liquidez).

### Impacto en la Practica

Las Kill Zones operan a nivel del **scoring** en SWING_MODE. Incrementan el req_score necesario, haciendo imposible (HARD) o muy difícil (SOFT) que el score alcance el minimo para generar senal.

Para DAY_MODE, el proceso es diferente: la senal ya generada pasa por `process_day_signal()` que tiene sus propios filtros de timing. Pero las Kill Zones actuan ANTES, en la generacion misma de la senal.

---

## Arbol de Decision Completo

```
SENAL GENERADA (ENTRY_LONG o ENTRY_SHORT)
  (ya paso Kill Zones durante el scoring)
  confidence = score / 12.0
  |
  v
(0) BOT ON/OFF Check
  |  ¿okx_bot existe? NO → SIGNAL_ONLY_BOT_OFF (fin)
  |  ¿asset.is_trading_active? NO → SIGNAL_ONLY_ASSET_OFF (fin)
  |  SI a ambos ↓
  |
(1) OKX Health Check
  |  ¿OKX responde? (fetch_ticker cada 60s)
  |  NO → DAY_MODE_BLOCKED (fin)
  |  SI ↓
  |
(2) ¿DAY_MODE activo? (DynamicSettings.get_day_mode())
  |
  |== SI ===> Evaluar DAY_MODE
  |           |
  |           v
  |     process_day_signal() [pipeline completo de 8+ filtros]
  |     ** La confidence del score NO es el criterio de decision **
  |     ** Lo que decide es si la senal pasa los filtros del pipeline **
  |           |
  |     ¿Retorno executed=True con order_data?
  |           |
  |     == SI ==> execution_type = "DAY_MODE" (pendiente guards)
  |     |
  |     == NO ==> DAY_MODE_BLOCKED (razon del filtro que la bloqueo)
  |
  |     should_execute_legacy = False  ← SWING NUNCA se evalua
  |
  |== NO ===> should_execute_legacy = True → Evaluar SWING_MODE
              |
              v
        (3) Swing Guardrail
              ¿3+ SL_HIT en ultimos 6 trades?
              SI → SWING_MODE_BLOCKED (fin)
              NO ↓
              |
        (4) Confidence Check ← AQUI SI IMPORTA LA CONFIDENCE
              ¿confidence >= 0.75? (PRIMARY_EXEC_THRESHOLD)
              |
              == SI ==> can_execute_primary = True → ir a (5)
              |
              == NO ==> ¿Es shadow candidate?
                    (conf >= SHADOW_THRESHOLD AND ADX >= min AND origin OK)
                    |
                    == SI ==> ¿ALLOW_SUB80_EXECUTION?
                    |              |
                    |         == SI ==> allow_sub80_live = True → ir a (5)
                    |         == NO ==> SIGNAL_ONLY_SUB80 (fin)
                    |
                    == NO ==> SIGNAL_ONLY_SUB80 (fin)
              |
        (5) Pre-Execution Guards [aplican a AMBOS modos]
              ↓
```

---

## Como Decide Cada Modo

### DAY_MODE: Filtros, no Confidence

DAY_MODE delega la decision a `process_day_signal()` que ejecuta un pipeline de 8+ filtros:

```
process_day_signal()
  1. Guardrail (SL_HIT ratio en lookback)
  2. Countertrend Guard (EMA macro)
  3. Dynamic VWAP Mode (ATR_EWMA)
  4. ALPHA Module (si habilitado)
  5. Structure Gate (EMA200, alignment, SuperTrend, pullback)
  6. Quality Filter (squeeze, flatness, whipsaw, BB width)
  7. Timing Filter (RVOL, anti-climax, null candle, VWAP, EMA hold)
  8. Session Guard (daily limit, SL cooldown, directional cooldown)
  9. RSI Exhaustion Guard
```

Si la senal pasa TODOS los filtros → `executed=True` → el BOT la ejecuta.
Si CUALQUIER filtro la bloquea → `executed=False` → DAY_MODE_BLOCKED.

**La confidence del score (0.80, 0.85, etc.) NO participa en esta decision.** Una senal con confidence 0.50 que pasa todos los filtros se ejecuta igual que una con 0.95.

Existe un `DAY_MIN_EXEC_CONFIDENCE` (default 0.60) en el codigo como safety net residual, pero el verdadero gate son los filtros. En la practica, si los filtros aprueban la senal, la confidence casi siempre supera este minimo.

### SWING_MODE: Confidence es el Gate

SWING_MODE NO tiene pipeline de filtros propios. Su decision se basa en:

```
¿confidence >= 0.75? (PRIMARY_EXEC_THRESHOLD)
    SI → ejecutar (sujeto a guards)
    NO → SIGNAL_ONLY
```

La confidence del score de 9 componentes (Momentum, FVG, Sweep, Structure, etc.) es el unico criterio de calidad. Si el score es alto, ejecuta. Si no, no.

Adicionalmente tiene:
- Swing Guardrail (patron de perdidas recientes)
- Los 5 pre-execution guards compartidos

Pero NO tiene filtros de estructura, timing, quality, session, etc.

---

## (5) Pre-Execution Guards

Estos guards aplican tanto para DAY_MODE como SWING_MODE, DESPUES de que cada modo ya decidio ejecutar:

### Guard A: BTC Bias Veto (solo DAY_MODE)

```
Si lane == "DAY_MODE":
    Si BTC bias == VOLATILE → BLOCKED "Volatility Bias Veto"
    Si BTC bias == RANGE    → BLOCKED "Range Bias Veto"
```

### Guard B: Entry Burst Guard

```
Contar ordenes ejecutadas en ultimos 5 minutos
Scope: por LANE (DAY_MODE o SWING_MODE) o GLOBAL
Si count >= 2 → BLOCKED "Entry Burst Guard"
```

| Parametro | Default |
|---|---|
| ENTRY_BURST_WINDOW_MINUTES | 5 |
| ENTRY_BURST_MAX_ENTRIES | 2 |
| ENTRY_BURST_SCOPE | "LANE" |

### Guard C: Group Exposure Guard

```
Contar posiciones activas en el mismo grupo de correlacion
Si count >= max_allowed → BLOCKED "Group Exposure Guard"
```

| Grupo | Max Activas |
|---|---|
| GROUP_A (BTC, ETH, SOL...) | 2 |
| GROUP_B (XRP, DOGE, SUI...) | 2 |
| GROUP_C (SHIB, PEPE...) | 1 |

### Guard D: High Volatility Guard

```
atr_pct = (ATR_5m / precio) * 100
Si atr_pct >= 0.55% → BLOCKED "High Volatility Block"
```

Enforcement configurable por lane:
- `HIGH_VOL_ENFORCE_DAY_MODE`: Boolean
- `HIGH_VOL_ENFORCE_SWING_MODE`: Boolean

### Guard E: Anti-Chase Guard

```
Drift adverso desde entry price:
  LONG: (entry - current) / current
  SHORT: (current - entry) / current

Allowance = clamp(ATR/precio * 0.80, 0.08%, 0.35%)

Si drift > allowance → BLOCKED "Anti-Chase"
```

Enforcement:
- `ANTI_CHASE_ENFORCE_DAY_MODE`: True (siempre activo)
- `ANTI_CHASE_ENFORCE_SWING_MODE`: False (desactivado)

---

## (6) Rollout System

Despues de pasar los guards, la senal debe pasar el sistema de rollout:

### Rollout Live Check

```
¿ROLLOUT_ENFORCE_{lane} activo?
    NO → bypass (permitir)
    SI → evaluar stage:
        FULL    → permitir todos los simbolos
        SHADOW  → bloquear todos
        CANARY_1 → solo {BTCUSDT}
        CANARY_3 → solo {BTCUSDT, ETHUSDT, SOLUSDT}
```

### Rollout Health Check

```
¿ROLLOUT_AUTO_GUARD_ENABLED?
    NO → bypass
    SI → Contar SL_HITs en ultimas 24 horas para este simbolo+lane
         Si SL_HITs >= 4 → BLOCKED "Rollout Auto-Guard"
```

---

## (7) Ejecucion de Orden

### DAY_MODE Execution

```
Si tp_mode es SPLIT o TP1_PARTIAL_TP2:
    → execute_split_order(payload_a, payload_b)  [dos ordenes limit]
Sino:
    → execute_order(payload_a)  [una orden limit]

Si error → DAY_MODE_BLOCKED
Si ok → execution_type = "DAY_MODE" (exitoso)
```

### SWING_MODE Execution

```
→ execute_order(exec_data)  [orden market]

Si error → SWING_MODE_BLOCKED
Si ok → execution_type = "SWING_MODE" (exitoso)
```

---

## Diferencias Clave: DAY vs SWING

| Aspecto | DAY_MODE | SWING_MODE |
|---|---|---|
| **Criterio de ejecucion** | **Pipeline de filtros** (8+ filtros) | **Confidence >= 0.75** |
| Tipo de orden | Limit (pullback retrace) | Market (al precio actual) |
| Pipeline de filtros | Structure, Quality, Timing, Session, RSI, Countertrend, VWAP, Alpha | NO tiene (solo guardrail) |
| Confidence del score | No determina ejecucion — los filtros deciden | Es EL criterio principal |
| Apalancamiento | 6x | 8x |
| Margen | 10% del balance | 10% del balance |
| SL/TP | Dinamico por ADX con split (risk.py) | Basado en score con pullback 0.25% |
| Split execution | Si (TP1 parcial + TP2) | No |
| BTC Bias Veto | Si (bloquea en VOLATILE/RANGE) | No |
| Anti-Chase | Siempre activo | Desactivado por default |
| Duracion esperada | Minutos a pocas horas | Horas a dias |
| Prioridad | PRIMERA — si DAY activo, SWING no se evalua | SEGUNDA — solo si DAY no esta activo |

---

## Thresholds de Confidence (relevante para SWING_MODE)

La confidence es el criterio de SWING_MODE. Para DAY_MODE, estos valores son informativos pero no determinan ejecucion:

| Nivel | Threshold | Relevancia |
|---|---|---|
| < 0.25 | min_confidence_store | Senal ni se guarda (ambos modos) |
| 0.25+ | Almacenada | Se guarda en DB |
| >= 0.75 | PRIMARY_EXEC_THRESHOLD | **Gate de SWING_MODE** |
| >= 0.80 | Display tier | GOLD (informativo) |
| >= 0.85 | Display tier | DIAMOND (informativo) |

Para DAY_MODE, una senal con confidence 0.50 se ejecuta si pasa los filtros. Una con 0.95 NO se ejecuta si un filtro la bloquea.

---

## Sistema de Lanes

El BOT tiene 2 "lanes" (carriles) de ejecucion que operan independientemente:

| Lane | Significado | Ordenes | Guards independientes |
|---|---|---|---|
| DAY_MODE | Trading intradia con ordenes limit | Limit con timeout | Burst, exposure, rollout separados |
| SWING_MODE | Trading de varios dias con ordenes market | Market inmediato | Burst, exposure, rollout separados |

Cada lane tiene:
- Su propio conteo de burst (2 entradas por 5 min por lane)
- Su propio rollout enforce (puede estar activo para DAY pero no SWING)
- Su propio health check (SL hits por lane separados)
- Su propio perfil de ejecucion (leverage y margen diferentes)

---

## Variables de Configuracion del Arbol

| Variable | Default | Descripcion |
|---|---|---|
| PRIMARY_EXEC_THRESHOLD | 0.75 | **Gate de SWING** — minimo confidence para ejecutar |
| DAY_MIN_EXEC_CONFIDENCE | 0.60 | Safety net residual DAY (no es el criterio real) |
| SHADOW_SUB80_THRESHOLD | 0.75 | Minimo para shadow/sub-80 |
| ALLOW_SUB80_EXECUTION | False | Permitir sub-80 en live |
| EXEC_LEVERAGE_DAY | 6x | Apalancamiento DAY |
| EXEC_LEVERAGE_SWING | 8x | Apalancamiento SWING |
| EXEC_MARGIN_PCT_DAY | 0.10 | 10% margen DAY |
| EXEC_MARGIN_PCT_SWING | 0.10 | 10% margen SWING |
| ROLLOUT_STAGE | "FULL" | Stage de rollout |
| ROLLOUT_ENFORCE_DAY_MODE | Boolean | Aplicar rollout a DAY |
| ROLLOUT_ENFORCE_SWING_MODE | Boolean | Aplicar rollout a SWING |
| GUARDRAIL_LOOKBACK_TRADES | 6 | Ventana de guardrail |
| GUARDRAIL_MAX_SL_HIT_IN_LOOKBACK | 3 | SL max en ventana |
| ENTRY_BURST_MAX_ENTRIES | 2 | Max entradas por 5 min |
| GROUP_MAX_ACTIVE | A:2, B:2, C:1 | Max posiciones por grupo |
| HIGH_VOL_ATR_PCT_THRESHOLD | 0.55% | Umbral de alta volatilidad |
| ANTI_CHASE_ATR_MULT | 0.80 | Multiplicador anti-chase |
| ROLLOUT_AUTO_GUARD_MAX_SL | 4 | SL max en 24h para health |

---

## Nota sobre STANDARD Mode

No existe un modo "STANDARD" como tipo de ejecucion separado en el codigo actual. El termino aparece historicamente pero el sistema actual solo tiene dos rutas de ejecucion real: DAY_MODE y SWING_MODE. Todo lo demas es variante de SIGNAL_ONLY (registro sin ejecucion).

---

## Conexiones

- **worker_bot.py** → Contiene todo el arbol de decision (lineas 2060-2650)
- **processor.py** → Si DAY_MODE activo, el arbol delega a process_day_signal() — son los filtros los que deciden
- **okx_client.py** → Recibe la orden final (execute_order o execute_split_order)
- **risk_engine.py** → Provee grupo de correlacion y BTC bias para guards
- **dynamic_settings.py** → Controla si DAY_MODE esta activo o no
- **signal_performance** → Queries para burst count, guardrail, rollout health
