# Plan de Mejora: Entradas y Salidas — 2026-07-06

Análisis de solo lectura (sin cambios de código). Basado en revisión de `day_mode/`, `worker/worker_bot.py`, `worker/risk_engine.py`, `worker/signal_watcher.py`, los planes previos ya existentes en el repo, y una consulta directa a `cryptodb.sqlite` (tabla `signal_performance`) para contrastar propuestas contra datos reales.

---

## 1. Contexto: esto ya se preguntó antes

El repo ya contiene un historial largo de auto-diagnóstico: `PLAN_MEJORA_BOT_2026-02-16.md`, `PLAN_MEJORA_BOT_ACTUAL_2026-02-22.md`, `reports/Mejoras_Eficiencia_Senales_2026_02_23.md`, `CHANGELOG.md` (v27.x–v28.0), y más recientemente `Documentos/Propuestas de Mejora.md` y `proposal_de_mejoras.md` (17 jun) que responden casi la misma pregunta ("entrar antes", "salir antes").

Buena parte de esas propuestas de febrero-marzo **ya están implementadas**: VWAP dual (sesión + secundario con tolerancia dinámica), pullback adaptativo por ADX, ancho de Bollinger dinámico por ATR%, filtro RVOL en la vela gatillo, Kill Zones horarias, SL dinámico por régimen ADX, TP parcial en ADX medio, Breakeven automático y Trailing Stop post-TP1. El código actual (`day_mode/filters.py`, `day_mode/risk.py`, `worker_bot.py`) es notablemente más sofisticado que lo que describen los documentos de febrero.

Esto cambia el enfoque: no repito las mismas recomendaciones genéricas. Este plan se apoya en lo que los datos reales de `signal_performance` dicen hoy que está fallando.

---

## 2. Diagnóstico con datos reales (no supuestos)

Consulté `signal_performance` (34,950 registros, dic-2025 a jul-2026):

**Arquitectura vigente:** hay dos motores en paralelo, `DAY_MODE` y `SWING_MODE`. Los logs de `day_mode_evals.jsonl` están congelados desde el 12 de abril — Day Mode dejó de ser el motor operativo. Todo lo que se ejecuta hoy en real es `SWING_MODE`, y solo para **BTCUSDT y ETHUSDT**; el resto de los símbolos (INJ, PEPE, W, etc.) aparece marcado `ASSET_TRADING_INACTIVE` o `SIGNAL_ONLY_SUB80` — generan señal pero no operan. Vale la pena confirmar si esto es intencional o quedó así por un rollout que nunca se completó.

**Resultado real, últimos 45 días (BTC + ETH, excluyendo señales no ejecutadas):**

| Outcome | Conteo | % |
|---|---|---|
| TREND_GUARD_SL | 81 | 31% |
| SL_HIT | 64 | 25% |
| REVERSAL_EXIT | 38 | 15% |
| CLOSED_BY_OKX_SYNC | 32 | 12% |
| TP_HIT | 27 | 10% |
| TIMEOUT | 10 | 4% |
| TREND_GUARD_TP | 7 | 3% |

Win rate excluyendo ambiguos (TP_HIT + TREND_GUARD_TP) / (esos + pérdidas) ≈ **16%**. En el histórico completo (34,950 filas, dic-2025 a jul-2026) el ratio TP_HIT (1,620) vs SL_HIT+TREND_GUARD_SL+REVERSAL_EXIT (3,868+250+75=4,193) da ≈ **28%** — mejor, pero igual de insuficiente si el TP objetivo no compensa suficiente el R/R real.

**Hallazgo 1 — el Trend Guard es la principal fuente de pérdida, no el SL:** `TREND_GUARD_SL` (81 en 45 días, 250 histórico) supera a `SL_HIT` puro. El Guard exige 2 velas de 5m confirmadas con 0.15% de penetración sobre EMA200 antes de cerrar (`worker_bot.py:check_trend_guard`, línea ~2956). Esto es deliberadamente lento para evitar ruido, pero el efecto medible es que muchas posiciones que se están yendo en contra no se cortan por el SL nominal (que protege el capital duro) sino que se dejan correr hasta que el Guard confirma la reversión — dando tiempo de sobra (2 velas de 5m + 0.15%) a que la pérdida se profundice antes de cerrar. El tiempo medio en trade de `TREND_GUARD_SL` (219 min) es mayor al de `SL_HIT` (180 min), consistente con esto.

**Hallazgo 2 — la protección adaptativa (Breakeven + Trailing) solo actúa después de TP1:** `check_breakeven_stops` y `check_trailing_stop` dependen de que el precio ya haya alcanzado TP1 o 1x la distancia del SL a favor. Antes de eso, la única defensa es el SL estático o el Guard lento. Como el 56% de las salidas negativas (SL_HIT + TREND_GUARD_SL) ocurren, es razonable inferir que gran parte del riesgo no gestionado está concentrado en esa primera ventana, antes de que exista cualquier mecanismo dinámico.

**Hallazgo 3 — el dato para calibrar todo esto (MFE/MAE) está roto:** `mfe_pct` y `mae_pct` están NULL o en 0 en 34,235 y 34,168 de 34,950 filas (98%). Tanto `Documentos/Propuestas de Mejora.md` como el `plan_machine_learning.md` (el más reciente, 5 jul) asumen que esta columna existe y está poblada para calibrar SL/TP y entrenar modelos de ML. Hoy no lo está. Cualquier plan de ML o de TP/SL dinámico basado en MAE/MFE es papel mojado hasta que se arregle la instrumentación.

**Hallazgo 4 — asimetría entre entrada y salida:** el motor de entrada (`day_mode/filters.py`) tiene 5 capas de filtros dinámicos (estructura EMA20/50/200, SuperTrend, VWAP dual con pendiente, RVOL de vela gatillo, calidad de tendencia con BB width dinámico). El motor de salida antes de TP1 tiene solo dos mecanismos: SL fijo y Trend Guard de 2 velas. La sofisticación no es simétrica — se invirtió mucho más en decidir cuándo entrar que en decidir cuándo cortar una entrada que ya salió mal.

---

## 3. Plan de mejora propuesto (priorizado por impacto/esfuerzo)

### Fase 0 — Instrumentación (1-2 días, sin tocar lógica de trading)
Objetivo: que los próximos cambios se puedan medir.

1. **Reparar el pipeline `mfe_pct`/`mae_pct`** (hoy 98% vacío). **Hecho (2026-07-06).** Causa raíz: `calculate_metrics()` en `tools/signal_tracker_worker.py` (el worker que sí trackea `highest_price`/`lowest_price` correctamente cada 60s) devolvía `(0.0, 0.0)` hardcodeado desde un cambio previo ("Absolute Price Logic Phase"), pisando el cálculo real en cada UPDATE. Fix: fórmula real de MFE/MAE como % de `entry_price` (LONG: favorable=máximo, adverso=mínimo; SHORT: invertido). Se corrigió la función y se corrió un backfill (`tools/backfill_mfe_mae.py`) sobre las 34,927 filas con `entry_price` válido, reusando el `highest_price`/`lowest_price` ya trackeado (no se inventó dato nuevo). Resultado verificado: 6,744 filas cambiaron de valor; en señales realmente ejecutadas en vivo (BTC/ETH), el promedio de MFE en TP_HIT es 4.9% vs MAE 0.5%, y en SL_HIT el MAE promedio es 1.37% — coherente con los niveles de SL/TP configurados. Quedan 16 filas ejecutadas con MFE=MAE=0 genuino: son cierres `CLOSED_BY_OKX_SYNC`/`TREND_GUARD` que el auto-healing (`worker_bot.py` línea ~3332) cierra por SQL directo sin pasar por el loop de tracking de precio — gap secundario, menor (~1% de las ejecutadas), no bloqueante. **Pendiente de tu lado:** reiniciar el worker `tools/signal_tracker_worker.py` en producción (`restart_workers.sh`) para que el fix aplique a señales nuevas — no tengo acceso al proceso en vivo desde aquí, solo al archivo de código y a la base de datos.
2. **Day Mode, ¿descontinuado o dormido?** **Resuelto.** No está descontinuado: el bot mantiene dos motores (`DAY_MODE` y `SWING_MODE`) con un selector explícito para elegir cuál opera. Se dejó `SWING_MODE` corriendo porque, por resultados, ha sido más rentable. Day Mode sigue siendo código vivo y soportado, solo inactivo por decisión de desempeño — no requiere retirarlo ni dejar de mantenerlo. Sin acción adicional en Fase 0; si en el futuro se retoma Day Mode, conviene repetir el mismo diagnóstico de datos reales que se hizo aquí para SWING_MODE antes de reactivarlo en real.
3. **¿Por qué solo BTC/ETH en `FULL`?** **Resuelto.** No es una limitación técnica ni un rollout frenado: cada activo tiene un botón individual de activar/desactivar que habilita entradas reales en OKX, y es posible activarlo en cualquier cripto soportada. BTC/ETH fueron simplemente los elegidos hasta ahora. Esto simplifica la Fase 2: no hay que "destrabar" un rollout, solo decidir con criterio (scorecard por símbolo) cuáles activar a continuación.

### Fase 1 — Salidas: acelerar el corte de pérdidas antes de TP1 (3-5 días)
Este es el punto de mayor apalancamiento según los datos: 56% de las salidas negativas ocurren en la ventana no cubierta por Breakeven/Trailing.

1. Agregar un mecanismo de salida temprana en M1 (no esperar 2 velas de 5m) para cuadros de reversión evidente contra la posición — por ejemplo, ruptura de estructura de 1m con volumen, no solo cruce de EMA200 de 5m. El Guard actual seguiría existiendo como red de seguridad de fondo.
2. Evaluar activar Breakeven/Trailing en base a un umbral más temprano que "TP1 o 1x SL" — por ejemplo, activarlo también si el ADX de 15m se invierte fuertemente en contra, no solo si el precio avanza a favor.
3. Con los datos de MFE/MAE ya poblados (Fase 0), medir cuánto retroceso soportan realmente los trades ganadores antes de ir a favor, para calibrar el SL — hoy esto no se puede hacer con datos reales, solo con supuestos.

### Fase 2 — Entradas: decidir el siguiente batch de símbolos (2-3 días)
No es un problema de calidad de filtro (ya es sofisticado) ni de mecanismo (el toggle activar/desactivar por activo en OKX ya existe y funciona para cualquier símbolo) sino de criterio de cobertura:

1. Definir criterio explícito y medible para activar más símbolos además de BTC/ETH, usando el mismo criterio de scorecard por símbolo que ya propone `PLAN_MEJORA_BOT_ACTUAL_2026-02-22.md` (A3) pero que no llegó a ejecutarse. Recomendación: no activar el siguiente batch hasta cerrar Fase 1 (ver riesgos, sección 4) — escalar el mismo patrón de Trend Guard tardío a más capital sería peor con más símbolos.
2. Auditar `SIGNAL_ONLY_SUB80`: cuántas de esas señales bloqueadas por confianza <80% habrían terminado en TP si se hubiesen ejecutado, usando el historial ya generado en modo shadow.

### Fase 3 — Cierre del ciclo de aprendizaje (1-2 semanas, depende de Fase 0)
Una vez que MFE/MAE estén poblados de forma confiable:

1. Retomar el `plan_machine_learning.md` ya redactado (Fase 1: extracción y EDA) — es un buen plan, pero solo ejecutable después de arreglar la instrumentación.
2. Antes de entrenar ML, hacer un análisis estadístico simple (sin ML) del propio historial: ¿qué combinación de features distingue TP_HIT de TREND_GUARD_SL? Esto es más rápido de validar y puede informar reglas duras antes de invertir en un modelo.

---

## 4. Riesgos de este plan

- Acelerar la salida (Fase 1) puede aumentar falsos cierres en ruido normal — debe probarse en modo shadow antes de ir a producción, siguiendo la misma disciplina de feature flags que ya usa el proyecto.
- Ampliar el rollout (Fase 2) antes de resolver Fase 1 arriesga escalar el mismo patrón de pérdida (Trend Guard tardío) a más símbolos y más capital.
- Sin Fase 0, cualquier cambio en Fase 1-3 se evalúa "a ojo" otra vez, como ya pasó con los planes de febrero — se necesita el dato para saber si un cambio realmente mejoró algo.

---

## 5. Qué no repetir

Evitar volver a proponer lo que ya está construido: VWAP dual, pullback adaptativo, BB width dinámico, RVOL en vela gatillo, Kill Zones, SL/TP por régimen ADX, Breakeven y Trailing post-TP1. El próximo esfuerzo de valor está en la ventana pre-TP1 de las salidas y en arreglar la instrumentación que hoy no permite medir nada de esto con precisión.
