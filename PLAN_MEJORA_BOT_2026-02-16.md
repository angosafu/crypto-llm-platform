# Plan de Mejora del BOT (F0-F4)

Fecha: 16/02/2026  
Proyecto: `crypto-llm-platform`  
Objetivo del BOT: **ganarle al mercado y generar señales confiables**.

---

## 1. Objetivo Estratégico

Construir un BOT que priorice:

1. Rentabilidad ajustada por riesgo (no sólo cantidad de señales).
2. Consistencia operativa (misma lógica entre backend, ejecución y frontend).
3. Confiabilidad de ejecución (mínimos rechazos en exchange y trazabilidad completa).

---

## 2. Objetivos Cuantitativos (KPIs)

KPIs de control para aprobar despliegue gradual:

1. `Winrate` en señales ejecutadas (TP_HIT vs SL_HIT): objetivo >= 52% en ventana móvil de 14 días.
2. `Day Mode Block Ratio`: objetivo <= 55% (hoy está muy alto por guardrail + filtros).
3. `Execution Reject Rate` (errores OKX por precisión/params): objetivo <= 2%.
4. `Métrica de consistencia` (EMA/VWAP backend vs frontend): error relativo <= 0.1%.
5. `Latencia señal->orden`: p95 <= 4s.

Nota: **no bajar el umbral 0.80 de ejecución live** sin evidencia estadística por símbolo.

---

## 3. Línea Base Actual (16/02/2026)

Resumen observado:

1. `bot_signals`: 24,680
2. `signal_performance`: 5,908
3. Distribución histórica de `execution_type`:
   - `STANDARD`: 3,114
   - `DAY_MODE_BLOCKED`: 1,659
   - `DAY_MODE`: 478
   - `PENDING`: 421
   - `SWING_MODE`: 235
4. Últimas 24h:
   - `DAY_MODE_BLOCKED`: 211
   - `PENDING`: 70
5. Winrate histórico:
   - `DAY_MODE`: 50.55% (TP 230 / SL 225)
   - `STANDARD`: 32.28%
   - `SWING_MODE`: 13.02%
6. En `day_mode_evals.jsonl`, motivos dominantes de bloqueo:
   - `Guardrail Block: SL_HIT 6/6`
   - `Guardrail Block: SL_HIT 5/6`
   - `ALIGNMENT_MISMATCH_EMAS`
   - `PULLBACK_TOO_FAR`

Conclusión de baseline: hoy hay sobre-bloqueo y alta fricción operativa en DAY_MODE.

---

## 4. Problemas Prioritarios Detectados

### P0 (Críticos)

1. Desalineación de resampleo 5m/15m entre motor y API/gráfico.
2. Carga excesiva de datos por ciclo (`.all()` sin límite en worker).
3. Guardrail DAY_MODE sobredominante (bloquea gran parte de señales).

### P1 (Altos)

1. ALPHA puede emitir señal sin pasar todos los filtros de DAY_MODE.
2. VWAP de decisión en DAY_MODE no está 100% homologado al VWAP SSOT del backend principal.
3. Rechazos de ejecución por precisión/parámetros de exchange.

### P2 (Medios)

1. Suite de tests con roturas de colección.
2. Semántica confusa de `execution_type` en frontend (ej. fallback visual a SWING).
3. Riesgo de ejecución fuera de `venv` (Python 3.14 del sistema vs 3.11 del proyecto).

---

## 5. Plan de Implementación Faseado (F0-F4)

## F0: Contención, Baseline y Observabilidad
Duración sugerida: 1-2 días  
Riesgo: Bajo  
Objetivo: estabilizar medición antes de tocar lógica.

### Alcance

1. Congelar baseline de métricas (KPIs por símbolo y global).
2. Estandarizar reportes diarios de:
   - `day_mode_evals.jsonl`
   - `swing_shadow_eval.jsonl`
   - `signal_performance`
3. Definir tablero mínimo de control para Go/No-Go.
4. Corregir/aislar tests que rompen colección para tener CI confiable.

### Criterio de salida F0

1. Reporte diario reproducible disponible.
2. Pipeline de tests ejecutable sin error de colección.
3. Semáforos de alerta definidos (bloqueo, sl-hit, reject-rate).

---

## F1: Integridad de Datos e Indicadores (SSOT técnico)
Duración sugerida: 2-4 días  
Riesgo: Medio  
Objetivo: eliminar discrepancias entre lo que evalúa el BOT y lo que ve el usuario.

### Alcance

1. Unificar resampleo 5m/15m por reloj en todos los módulos (worker/API).
2. Asegurar uso consistente de velas cerradas para decisiones.
3. Homologar VWAP de DAY_MODE con VWAP oficial (Typical Price + reset UTC cuando aplique).
4. Validación automática backend vs frontend (EMA20/50/200, VWAP).

### Criterio de salida F1

1. Error de consistencia <= 0.1% en indicadores comparados.
2. Cero discrepancias reproducibles de “EMA en gráfico vs EMA en decisión” para casos testigos.

---

## F2: Calidad de Señal y Control de Bloqueos
Duración sugerida: 3-5 días  
Riesgo: Medio-Alto  
Objetivo: recuperar entradas válidas sin degradar calidad.

### Alcance

1. Rebalancear guardrail DAY_MODE con ventanas/condiciones más realistas por símbolo.
2. Convertir `PULLBACK_TOO_FAR` a criterio adaptativo por régimen (ADX/ATR).
3. Mantener umbral live de 0.80; usar sub-0.80 solo en shadow con evaluación estadística.
4. Definir “gobernanza ALPHA”:
   - qué filtros puede bypassear,
   - cuáles son obligatorios siempre.
5. Revisar `session_guard` (cooldown direccional y límites por día) para evitar sobre-bloqueo.

### Criterio de salida F2

1. `Day Mode Block Ratio` baja al menos 15 puntos vs baseline.
2. Winrate no cae por debajo de 48% en ventana de 14 días.
3. Motivos de bloqueo pasan de “guardrail dominante” a distribución más balanceada.

---

## F3: Robustez de Ejecución en Exchange
Duración sugerida: 2-4 días  
Riesgo: Medio  
Objetivo: minimizar pérdidas de oportunidad por fallos de ejecución.

### Alcance

1. Normalizar precisión de precios/amount por símbolo antes de enviar orden.
2. Aislar manejo de `posSide`/modo de cuenta (hedge/net) para no repetir errores.
3. Telemetría de rechazo por causa y por símbolo.
4. Retry policy controlada con idempotencia (`clOrdId`) para evitar duplicados.

### Criterio de salida F3

1. `Execution Reject Rate` <= 2%.
2. Cero errores recurrentes de precisión en símbolos críticos.
3. Trazabilidad completa orden->resultado en DB/log.

---

## F4: Optimización de Performance y Escalado Gradual
Duración sugerida: 5-10 días  
Riesgo: Alto (controlado con canary)  
Objetivo: mejorar edge sin sobreajuste.

### Alcance

1. Ajuste fino por símbolo (BTC/ETH/SOL primero, luego resto).
2. Política de activación progresiva de mejoras por símbolo:
   - Shadow
   - Canary 1 símbolo
   - Canary 3 símbolos
   - Rollout completo
3. Optimización ALPHA (expansion/reversal) con scorecards por régimen.
4. Ajuste de risk-engine y clusters (corrección de mappings de símbolos).

### Criterio de salida F4

1. Winrate objetivo >= 52% en 14 días y >= 55% en símbolos canary líderes.
2. Drawdown controlado dentro de límites definidos.
3. Señales ejecutadas con estabilidad operativa y sin regresiones de consistencia.

---

## F5: Control Plane Operativo y Seguridad de Rollout
Duración sugerida: 2-3 días  
Riesgo: Medio  
Objetivo: operar parámetros críticos desde panel/API con reinicio controlado y auto-protección dinámica.

### Alcance

1. Panel de configuración crítica (guardar / guardar y aplicar).
2. Endpoint backend para snapshot, persistencia y aplicación con reinicio (`STOP_APP -> START_APP`).
3. Rollout Auto-Guard por símbolo/lane para bloquear live ante racha negativa reciente.
4. Exponer y persistir `DAY_SYMBOL_OVERRIDES` para tuning fino F4 por símbolo.
5. Runbook operativo de verificación post-cambio.

### Criterio de salida F5

1. Cambios de configuración persisten y se reflejan en `effective` tras reinicio.
2. `ROLLOUT_AUTO_GUARD_*` aplicado en runtime sin regresiones.
3. `DAY_SYMBOL_OVERRIDES` editable desde panel/API y visible en telemetría DAY_MODE.

---

## 6. Despliegue Paulatino (Go/No-Go)

### Etapa A: Shadow Only

1. Duración mínima: 72h.
2. Sin ejecución nueva de features riesgosas.
3. Recolectar métricas por símbolo.

### Etapa B: Canary 1 símbolo (BTCUSDT)

1. Activar mejoras solo en BTCUSDT.
2. Mantener rollback inmediato por feature flag.

### Etapa C: Canary 3 símbolos (BTCUSDT, ETHUSDT, SOLUSDT)

1. Activación escalonada cada 24h.
2. Validar KPIs y rechazo de órdenes.

### Etapa D: Rollout completo

1. Activar resto de símbolos en lotes.
2. Monitoreo reforzado 72h.

### Reglas de rollback automático

1. Winrate 7d cae > 8 puntos vs baseline.
2. Reject-rate > 5% en 6h.
3. Bloqueos por guardrail > 80% durante 24h.

---

## 7. Plan por PRs (orden recomendado)

1. PR-01 (F0): Baseline + reportes + queries estandarizadas.
2. PR-02 (F0): Corrección de suite de tests y ejecución mínima confiable.
3. PR-03 (F1): Resampleo SSOT 5m/15m unificado.
4. PR-04 (F1): Homologación VWAP (DAY + SWING + frontend).
5. PR-05 (F1): Test de consistencia backend/frontend de indicadores.
6. PR-06 (F2): Recalibración guardrail DAY_MODE por símbolo/ventana.
7. PR-07 (F2): Pullback adaptativo por régimen.
8. PR-08 (F2): Gobernanza ALPHA + reglas obligatorias de filtro.
9. PR-09 (F3): Normalización de precisión/prevalidación de orden.
10. PR-10 (F3): Manejo estable de `posSide` y modo de cuenta.
11. PR-11 (F4): Risk-engine fixes y rollout canary por símbolo.
12. PR-12 (F4): Ajuste final + documentación operativa + criterio de operación.
13. PR-13 (F5): Control plane (panel/API), auto-guard y runbook operativo.

---

## 8. Definición de Éxito

Se considera exitoso este plan cuando:

1. El BOT mantiene consistencia técnica (sin discrepancias de cálculo).
2. Se reduce bloqueo improductivo y aumentan señales ejecutables de calidad.
3. La ejecución en exchange es estable y trazable.
4. El rendimiento supera baseline con riesgo controlado.

---

## 9. Disciplina Operativa

1. No activar cambios de riesgo alto sin pasar etapa shadow.
2. No bajar umbral 0.80 live sin evidencia por símbolo.
3. Cada PR debe incluir:
   - hipótesis,
   - métrica de éxito,
   - plan de rollback,
   - evidencia (logs/queries/tests).
