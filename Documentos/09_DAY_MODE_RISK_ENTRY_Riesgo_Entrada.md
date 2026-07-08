# MODULO 9: Calculo de SL/TP, Precio de Entrada, y Limites de Sesion

---

## Que Hace

Son 4 piezas que el processor.py usa despues de que la senal pasa los filtros:
1. **risk.py** — Calcula donde poner el Stop Loss y Take Profit
2. **entry.py** — Calcula a que precio colocar la orden limit
3. **session_guard.py** — Verifica que no estemos excediendo limites de operacion
4. **impulse_manager.py** — Verifica que no haya otra posicion abierta en el mismo simbolo

---

## risk.py — Como Calcula el SL y TP

El SL y TP no son fijos — se adaptan a la volatilidad actual (ATR) y a la fuerza de la tendencia (ADX).

### Calculo del Stop Loss

```
1. Distancia base: ATR de 5 minutos × 0.5

2. Si el ADX es fuerte, ampliar el SL (darle mas espacio):
   ADX >= 35: × 1.35
   ADX >= 30: × 1.15
   Maximo: × 1.80

3. Floor minimo: el SL nunca puede estar a menos de 1.5% del entry
   (evita SL suicidas en mercados con poca volatilidad)

4. Aplicar al precio:
   LONG: SL = entry - distancia
   SHORT: SL = entry + distancia
```

### Calculo del Take Profit

```
risk_distance = |entry - SL|  (lo que arriesgamos)

TP1 = entry ± (risk_distance × 1.4)   → Risk:Reward 1.4:1
TP2 = entry ± (risk_distance × 2.6)   → Risk:Reward 2.6:1
```

### Split Execution (segun ADX)

El ADX determina si la posicion se divide en dos ordenes con TPs diferentes:

| ADX | Split | Distribucion | Modo |
|---|---|---|---|
| **>= 30** (fuerte) | Si | 70% al TP1, 30% al TP2 | Tendencia fuerte = dejar correr parte |
| **20-29** (medio) | Configurable | 85% al TP1, 15% al TP2 | Menos conviccion = mas conservador |
| **< 20** (debil) | No | 100% al TP1 | Sin tendencia = tomar todo rapido |

---

## entry.py — Como Calcula el Precio de Entrada

DAY_MODE NO entra a mercado. Usa ordenes limit esperando un retroceso del precio:

```
Vela trigger: la ultima vela cerrada de 1 minuto
Rango = high - low de esa vela

LONG:
  Nivel de retest = low + (rango × 50%)   ← espera que retroceda a la mitad
  Precio limit = retest + buffer (10 basis points)
  Tope: nunca por encima del close (no ser market taker)
  Piso: no mas de 0.20% debajo del close (no pedir precio irreal)

SHORT:
  Nivel de retest = high - (rango × 50%)
  Precio limit = retest - buffer
  Piso: nunca por debajo del close
  Tope: no mas de 0.20% por encima del close
```

La orden tiene timeout de 15 minutos. Si el precio no llega, se cancela.

---

## session_guard.py — Limites de Sesion

Evita que el BOT opere demasiado en un dia o despues de perder:

### Limite Diario de Trades

```
Si esta habilitado:
  Contar trades DAY_MODE ejecutados hoy (con orden real en OKX)
  Si >= 8 trades → BLOQUEAR

  Scope: puede ser global (todos los simbolos) o por simbolo
```

### Cooldown Despues de un SL Hit

```
Si esta habilitado:
  Buscar el ultimo SL_HIT para este simbolo
  Si fue hace menos de 15 minutos → BLOQUEAR

  Excepciones:
  - Si ADX >= 30, puede saltarse el cooldown (tendencia fuerte justifica)
  - Puede ser direccional: cooldown solo aplica al mismo lado (LONG o SHORT)
```

### Anti-Overtrading Direccional

```
Si esta habilitado:
  Buscar el ultimo trade DAY_MODE de este simbolo en esta direccion
  Si fue hace menos de 6 horas → BLOQUEAR

  La ventana se adapta por ADX:
    ADX < 20: 6 horas (mas estricto — sin tendencia, no repetir)
    ADX 20-29: configurable
    ADX >= 30: configurable (puede ser menor — tendencia fuerte permite mas)
```

---

## impulse_manager.py — Un Trade por Simbolo

Regla simple: **solo puede haber 1 trade activo por simbolo al mismo tiempo.**

```
¿Hay alguna posicion ACTIVE u OPEN en este simbolo?
  SI → BLOQUEAR nueva entrada
  NO → permitir
```

Esto evita acumular posiciones en el mismo activo.

---

## Conexiones

| Llamado por | Para que |
|---|---|
| **processor.py** | Usa risk.py para SL/TP, entry.py para precio limit, session_guard para limites, impulse_manager para regla de 1 trade |
| **okx_client.py** | Recibe los precios calculados aqui para ejecutar la orden |
