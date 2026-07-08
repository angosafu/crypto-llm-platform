# F0 Reporte Diario BOT

Generado: 2026-02-16 19:38:01 UTC  
DB: `/Users/angosafu_server/crypto-llm-platform/cryptodb.sqlite`

## 1) Baseline Global

- Total `bot_signals`: **24723**
- Total `signal_performance`: **5951**

## 2) Distribucion `execution_type` (global)

- `STANDARD`: 3114
- `DAY_MODE_BLOCKED`: 1691
- `DAY_MODE`: 478
- `PENDING`: 433
- `SWING_MODE`: 235

## 3) Distribucion `execution_type` (ultimas 24h)

- `DAY_MODE_BLOCKED`: 206
- `PENDING`: 68

## 4) Distribucion `execution_type` (ultimos 7 dias)

- `DAY_MODE_BLOCKED`: 1019
- `PENDING`: 433
- `DAY_MODE`: 15

## 5) WinRate (solo ordenes con `okx_order_id`)

### Historico
- `DAY_MODE`: winrate=48.65% | TP=180 | SL=190

### Ultimos 7 dias
- Sin datos

## 6) DAY_MODE_BLOCKED - motivos top (24h)

- `Guardrail Block: SL_HIT 6/6`: 70
- `ALIGNMENT_MISMATCH_EMAS (EMA50 < EMA200)`: 28
- `Guardrail Block: SL_HIT 5/6`: 27
- `STRUCTURE_MISMATCH_EMA200 (Price < EMA200)`: 17
- `ALIGNMENT_MISMATCH_EMAS (EMA50 > EMA200)`: 11
- `Guardrail Block: SL_HIT 3/6`: 5
- `PULLBACK_TOO_FAR: 0.0101 > 0.0015`: 3
- `OKX Error: Client Error: okx price of TRX/USDT:USDT must be greater than minimum price precision of 0.00001`: 3
- `PULLBACK_TOO_FAR: 0.0136 > 0.0015`: 2
- `PULLBACK_TOO_FAR: 0.0057 > 0.0015`: 2
- `Trend Quality Block: CHOP_FLAT_EMA200 (0.000073 < 0.00015), CHOP_BB_WIDTH (0.0114 < 0.012)`: 1
- `Trend Quality Block: CHOP_BB_WIDTH (0.0057 < 0.012)`: 1
- `PULLBACK_TOO_FAR: 0.0157 > 0.0015`: 1
- `PULLBACK_TOO_FAR: 0.0150 > 0.0015`: 1
- `PULLBACK_TOO_FAR: 0.0139 > 0.0015`: 1
- `PULLBACK_TOO_FAR: 0.0120 > 0.0015`: 1
- `PULLBACK_TOO_FAR: 0.0113 > 0.0015`: 1
- `PULLBACK_TOO_FAR: 0.0108 > 0.0015`: 1
- `PULLBACK_TOO_FAR: 0.0102 > 0.0015`: 1
- `PULLBACK_TOO_FAR: 0.0100 > 0.0015`: 1

## 7) Telemetria `day_mode_evals.jsonl`

- Archivo existe: `True`
- Total eventos parseados: `361`

### Stages
- `guardrail`: 243
- `structure`: 102
- `alpha`: 11
- `alpha_governance`: 2
- `quality`: 2
- `final`: 1

### Motivos no ejecutados (top)
- `Guardrail Block: SL_HIT 6/6`: 135
- `Guardrail Block: SL_HIT 5/6`: 68
- `ALIGNMENT_MISMATCH_EMAS (EMA50 < EMA200)`: 28
- `Guardrail Block: SL_HIT 3/6`: 20
- `Guardrail Block: SL_HIT 4/6`: 20
- `STRUCTURE_MISMATCH_EMA200 (Price < EMA200)`: 17
- `ALIGNMENT_MISMATCH_EMAS (EMA50 > EMA200)`: 14
- `STRUCTURE_MISMATCH_EMA200 (Price > EMA200)`: 7
- `PULLBACK_TOO_FAR: 0.0101 > 0.0015`: 3
- `PULLBACK_TOO_FAR: 0.0031 > 0.0015`: 2
- `PULLBACK_TOO_FAR: 0.0071 > 0.0015`: 2
- `PULLBACK_TOO_FAR: 0.0136 > 0.0015`: 2
- `PULLBACK_TOO_FAR: 0.0057 > 0.0015`: 2
- `PULLBACK_TOO_FAR: 0.0113 > 0.0015`: 1
- `PULLBACK_TOO_FAR: 0.0045 > 0.0015`: 1
- `PULLBACK_TOO_FAR: 0.0081 > 0.0015`: 1
- `PULLBACK_TOO_FAR: 0.0087 > 0.0015`: 1
- `PULLBACK_TOO_FAR: 0.0076 > 0.0015`: 1
- `PULLBACK_TOO_FAR: 0.0150 > 0.0015`: 1
- `PULLBACK_TOO_FAR: 0.0102 > 0.0015`: 1

## 8) Telemetria `swing_shadow_eval.jsonl`

- Archivo existe: `True`
- Total eventos: `11`
- shadow_candidate=true: `0`
- would_execute=true: `10`

## 9) Telemetria `execution_latency.jsonl`

- Archivo existe: `True`
- Total eventos: `3`
- Latencia promedio: `4015049.214s`
- Latencia p95: `4015059.662s`
- Latencia max: `4015059.668s`

### Latencia por execution_type
- `DAY_MODE_BLOCKED`: n=2 | avg=4015043.986s | p95=4015058.042s | max=4015059.604s
- `SWING_MODE`: n=1 | avg=4015059.668s | p95=4015059.668s | max=4015059.668s

## 10) Telemetria `block_decisions.jsonl`

- Archivo existe: `True`
- Total eventos: `2`

### Bloqueos por clase (HARD/SOFT)
- `HARD`: 2
