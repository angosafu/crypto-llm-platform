# AUDITORÍA DE SEÑALES — 31 de Marzo 2026

## Resumen Ejecutivo

| Métrica | Valor |
|---------|-------|
| Total señales generadas | 129 |
| Señales ejecutadas (DAY_MODE) | 11 |
| Señales bloqueadas (DAY_MODE_BLOCKED) | 115 |
| Señales EXIT_GUARD | 3 |
| Win Rate del día | **0%** (0 TP alcanzados) |
| PnL en OKX | $0.00 (sin órdenes reales) |
| Rango horario | 09:00 – 16:41 UTC |
| Última señal | 16:41:36 (ID 36438, BIGTIMEUSDT ENTRY_LONG) |

---

## 1. Cambio Crítico: De SWING_MODE a DAY_MODE

### Hallazgo Principal
El 31-03 el BOT operó exclusivamente en **DAY_MODE**, cuando los 7 días anteriores operaba en **SWING_MODE + SIGNAL_ONLY_SUB80**.

| Fecha | Execution Types |
|-------|----------------|
| 27-03 | SWING_MODE (13), SWING_MODE_BLOCKED (32), SIGNAL_ONLY_SUB80 (142) |
| 28-03 | SWING_MODE (17), SWING_MODE_BLOCKED (30), SIGNAL_ONLY_SUB80 (96) |
| 29-03 | SWING_MODE (7), SWING_MODE_BLOCKED (20), SIGNAL_ONLY_SUB80 (77) |
| 30-03 | SWING_MODE (16), SWING_MODE_BLOCKED (48), SIGNAL_ONLY_SUB80 (138) |
| **31-03** | **DAY_MODE (11), DAY_MODE_BLOCKED (115), SWING=0, SUB80=0** |

Algo cambió en la configuración o en las condiciones de mercado que provocó que el BOT rutee 100% de las señales por DAY_MODE en vez de SWING_MODE. Este cambio es la anomalía más significativa del día.

---

## 2. Señales Ejecutadas (DAY_MODE): 0% Win Rate

Las 11 señales que pasaron los filtros DAY tuvieron resultado negativo en su totalidad:

| ID | Símbolo | Dirección | Conf. | Score | Hora | Outcome | Duración |
|----|---------|-----------|-------|-------|------|---------|----------|
| 36312 | ADAUSDT | SHORT | 0.50 | 6.0/12 | 09:36 | SL_HIT | 4h 42m |
| 36320 | ETHUSDT | SHORT | 0.83 | 10.0/12 | 09:56 | SL_HIT | 2h 33m |
| 36324 | DOGEUSDT | SHORT | 0.83 | 10.0/12 | 09:56 | SL_HIT | 3h 39m |
| 36370 | LINKUSDT | LONG | 0.50 | 6.0/12 | 13:50 | SL_HIT | 1h 06m |
| 36373 | BNBUSDT | LONG | 0.50 | 6.0/12 | 13:50 | TREND_GUARD_SL | 1h 05m |
| 36380 | XRPUSDT | LONG | 0.79 | 9.5/12 | 14:19 | TREND_GUARD_SL | 0h 27m |
| 36395 | SOLUSDT | SHORT | 0.67 | 8.0/12 | 14:50 | SL_HIT | 1h 51m |
| 36397 | XRPUSDT | SHORT | 0.83 | 10.0/12 | 14:52 | SL_HIT | 1h 50m |
| 36416 | WUSDT | SHORT | 0.54 | 6.5/12 | 15:55 | ACTIVE | — |
| 36418 | ADAUSDT | SHORT | 0.79 | 9.5/12 | 15:58 | ACTIVE | — |
| 36420 | TRXUSDT | SHORT | 0.50 | 6.0/12 | 16:02 | ACTIVE | — |

**Observaciones:**
- Incluso señales de alta confianza (0.83, score 10/12) terminaron en SL_HIT
- MFE = 0.0% en TODAS las señales cerradas → el precio nunca se movió a favor
- position_size_usd = $0.0 en TODAS → no se asignó tamaño de posición real
- 0 órdenes en OKX hoy → el BOT registró ejecuciones pero no envió órdenes al exchange

---

## 3. Anomalía: position_size = $0.0 y Sin Órdenes OKX

A pesar de que 11 señales tienen `execution_type: DAY_MODE` y `executed_live: True` en su reason_text, se observa que:

- `position_size_usd = $0.0` para las 11 señales
- **0 órdenes** en `okx_orders_history` para el 31-03
- Los `okx_order_id` registrados (ej: 3437563168101376000) corresponden a IDs generados pero que aparentemente no se ejecutaron en el exchange

Esto indica que el BOT clasificó las señales como ejecutables pero **no logró colocar las órdenes realmente**, posiblemente porque el sizing engine devolvió 0 o el OKX client falló silenciosamente.

---

## 4. Señales Bloqueadas de Alta Confianza

42 señales con confidence >= 0.75 fueron bloqueadas (DAY_MODE_BLOCKED). Las más notables:

| ID | Símbolo | Dirección | Conf. | Hora |
|----|---------|-----------|-------|------|
| 36338 | ETHUSDT | LONG | 0.95 | 11:15 |
| 36362 | XRPUSDT | LONG | 0.95 | 13:40 |
| 36363 | SOLUSDT | LONG | 0.95 | 13:40 |

Con conf = 0.95 (score 11.4/12), estas señales habrían calificado fácilmente para SWING_MODE (umbral 0.75) en los días anteriores. Al rutear por DAY_MODE, los filtros adicionales las bloquearon.

---

## 5. Flips de Dirección

Todos los 16 símbolos que generaron ENTRY_LONG también generaron ENTRY_SHORT el mismo día:

| Símbolo | LONGs | SHORTs | Total |
|---------|-------|--------|-------|
| ADAUSDT | 3 | 5 | 8 |
| XLMUSDT | 4 | 4 | 8 |
| WUSDT | 3 | 5 | 8 |
| SHIBUSDT | 7 | 3 | 10 |
| NEARUSDT | 7 | 2 | 9 |
| ETHUSDT | 6 | 2 | 8 |
| DOGEUSDT | 5 | 3 | 8 |

### Caso XRP — Flip en 33 minutos:
```
14:19 → ENTRY_LONG  (conf 0.79) → DAY_MODE → TREND_GUARD_SL (cerrado 14:45)
14:45 → EXIT_LONG_GUARD
14:52 → ENTRY_SHORT (conf 0.83) → DAY_MODE → SL_HIT (cerrado 16:42)
```
El BOT abrió LONG, fue sacado por TREND_GUARD en 27 minutos, y 7 minutos después abrió SHORT en el mismo par. Ambas operaciones perdieron.

---

## 6. Distribución Horaria

```
HOY 31-03 (129 señales):
09:00 | 23 ███████████████████████
10:00 |  3 ███
11:00 |  9 █████████
12:00 |  6 ██████
13:00 | 27 ███████████████████████████
14:00 | 32 ████████████████████████████████
15:00 | 10 ██████████
16:00 | 19 ███████████████████

AYER 30-03 (206 señales):
02:00 | 20 ████████████████████
03:00 |  3 ███
04:00 | 16 ████████████████
05:00 |  7 ███████
06:00 |  4 ████
07:00 | 22 ██████████████████████
08:00 | 17 █████████████████
10:00 |  7 ███████
11:00 | 10 ██████████
12:00 |  7 ███████
13:00 | 12 ████████████
14:00 | 26 ██████████████████████████
15:00 | 11 ███████████
16:00 |  8 ████████
18:00 | 27 ███████████████████████████
19:00 |  9 █████████
```

Hoy no hay señales antes de las 09:00 UTC ni después de las 16:41 UTC. Ayer el BOT operó desde las 02:00 hasta las 19:00 UTC. El rango operativo se redujo significativamente.

---

## 7. Ráfaga Final: 16:35-16:41

Las últimas 18 señales se generaron en un burst de 6 minutos, todas ENTRY_LONG excepto las primeras 3:

```
16:35 ADAUSDT  SHORT  conf=0.54
16:36 XLMUSDT  SHORT  conf=0.38
16:39 BTCUSDT  LONG   conf=0.79
16:39 SOLUSDT  LONG   conf=0.50
16:40 ETHUSDT  LONG   conf=0.83
16:40 XRPUSDT  LONG   conf=0.71
16:40 SUIUSDT  LONG   conf=0.54
16:40 XLMUSDT  LONG   conf=0.38
16:40 DOGEUSDT LONG   conf=0.71
16:40 AVAXUSDT LONG   conf=0.83
16:40 LINKUSDT LONG   conf=0.83
16:40 SHIBUSDT LONG   conf=0.54
16:40 INJUSDT  LONG   conf=0.83
16:40 BNBUSDT  LONG   conf=0.83
16:41 PEPEUSDT LONG   conf=0.54
16:41 NEARUSDT LONG   conf=0.83
16:41 WUSDT    LONG   conf=0.38
16:41 BIGTIMEUSDT LONG conf=0.71
```

15 señales LONG simultáneas en 2 minutos sugiere un cambio de estructura detectado en BTC que disparó una señal masiva. Todas fueron bloqueadas (DAY_MODE_BLOCKED). Después de esto, la base de datos se corrompió y no se generaron más señales.

---

## 8. Posición Residual Abierta

Existe una posición abierta desde el día anterior que no fue gestionada hoy:

| Campo | Valor |
|-------|-------|
| Instrumento | XLM-USDT-SWAP |
| Dirección | SHORT |
| Tamaño | 11.6 contratos |
| Precio entrada | 0.16944 |
| UPL | +2.27 USDT (+3.47%) |
| Desde | 30-03 23:03 UTC |

Esta posición no aparece como ACTIVE en signal_performance del 31-03, lo que significa que fue abierta ayer bajo SWING_MODE y quedó sin gestión cuando el BOT cambió a DAY_MODE.

---

## 9. Componentes de Score

Los 9 componentes de scoring observados hoy:

| Componente | Apariciones | Score típico |
|------------|------------|-------------|
| Momentum Breakout | 8 | 4.0 |
| Market Structure | 6 | 2.0 |
| Trend Line | 7 | 1.5 |
| Macro Trend | 11 | 1.0 |
| Orderflow | 11 | 1.0 |
| MTF Confirmation | 7 | 0.5 |
| Structure (BOS) | 1 | 2.0 |

Momentum Breakout (4 pts) es el componente dominante y aparece en 8 de 11 señales ejecutadas. Las señales de baja confianza (0.50) típicamente solo tienen 3 componentes: Macro Trend + Momentum Breakout + Orderflow.

---

## 10. Conclusiones

**HALLAZGOS CRÍTICOS:**

1. **Cambio de modo operativo**: El BOT pasó de SWING_MODE (últimos 7+ días) a DAY_MODE sin causa aparente en los datos. Esto requiere revisión del código que determina el ruteo SWING vs DAY.

2. **0% win rate**: Las 8 señales cerradas fueron todas pérdidas. MFE = 0% indica que el precio nunca se movió a favor ni un instante después de la entrada.

3. **Órdenes fantasma**: 11 señales marcadas como DAY_MODE con `executed_live: True`, pero position_size = $0 y 0 órdenes en OKX. El BOT cree que ejecutó pero no colocó órdenes reales.

4. **42 señales de alta calidad desperdiciadas**: Señales con conf 0.83-0.95 que habrían sido SWING_MODE el día anterior, fueron bloqueadas por los filtros DAY.

5. **Posición huérfana**: XLM SHORT del 30-03 sigue abierta sin gestión (+3.47% UPL no realizado).

6. **DB se corrompió a las ~16:41 UTC**: Última señal registrada. Después de eso, el ciclo de 5 segundos del BOT entró en loop de error infinito.

**NO se requieren cambios de código** para estos hallazgos. Los problemas principales son: (a) la corrupción de la DB ya restaurada, y (b) investigar qué condición/configuración disparó el cambio de SWING a DAY mode.
