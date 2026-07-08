# F0 Reporte Diario BOT

Generado: 2026-02-16 16:02:07 UTC  
DB: `/Users/angosafu_server/crypto-llm-platform/cryptodb.sqlite`

## 1) Baseline Global

- Total `bot_signals`: **24694**
- Total `signal_performance`: **5922**

## 2) Distribucion `execution_type` (global)

- `STANDARD`: 3114
- `DAY_MODE_BLOCKED`: 1670
- `DAY_MODE`: 478
- `PENDING`: 425
- `SWING_MODE`: 235

## 3) Distribucion `execution_type` (ultimas 24h)

- `DAY_MODE_BLOCKED`: 219
- `PENDING`: 72

## 4) Distribucion `execution_type` (ultimos 7 dias)

- `DAY_MODE_BLOCKED`: 998
- `PENDING`: 425
- `DAY_MODE`: 15

## 5) WinRate (solo ordenes con `okx_order_id`)

### Historico
- `DAY_MODE`: winrate=48.65% | TP=180 | SL=190

### Ultimos 7 dias
- Sin datos

## 6) DAY_MODE_BLOCKED - motivos top (24h)

- `Guardrail Block: SL_HIT 6/6`: 94
- `Guardrail Block: SL_HIT 5/6`: 36
- `ALIGNMENT_MISMATCH_EMAS (EMA50 < EMA200)`: 25
- `ALIGNMENT_MISMATCH_EMAS (EMA50 > EMA200)`: 11
- `STRUCTURE_MISMATCH_EMA200 (Price < EMA200)`: 8
- `Guardrail Block: SL_HIT 3/6`: 6
- `PULLBACK_TOO_FAR: 0.0101 > 0.0015`: 3
- `PULLBACK_TOO_FAR: 0.0136 > 0.0015`: 2
- `PULLBACK_TOO_FAR: 0.0057 > 0.0015`: 2
- `OKX Error: Client Error: okx price of TRX/USDT:USDT must be greater than minimum price precision of 0.00001`: 2
- `PULLBACK_TOO_FAR: 0.0157 > 0.0015`: 1
- `PULLBACK_TOO_FAR: 0.0150 > 0.0015`: 1
- `PULLBACK_TOO_FAR: 0.0139 > 0.0015`: 1
- `PULLBACK_TOO_FAR: 0.0120 > 0.0015`: 1
- `PULLBACK_TOO_FAR: 0.0113 > 0.0015`: 1
- `PULLBACK_TOO_FAR: 0.0108 > 0.0015`: 1
- `PULLBACK_TOO_FAR: 0.0102 > 0.0015`: 1
- `PULLBACK_TOO_FAR: 0.0100 > 0.0015`: 1
- `PULLBACK_TOO_FAR: 0.0096 > 0.0015`: 1
- `PULLBACK_TOO_FAR: 0.0092 > 0.0015`: 1

## 7) Telemetria `day_mode_evals.jsonl`

- Archivo existe: `True`
- Total eventos parseados: `338`

### Stages
- `guardrail`: 243
- `structure`: 85
- `alpha`: 10

### Motivos no ejecutados (top)
- `Guardrail Block: SL_HIT 6/6`: 135
- `Guardrail Block: SL_HIT 5/6`: 68
- `ALIGNMENT_MISMATCH_EMAS (EMA50 < EMA200)`: 25
- `Guardrail Block: SL_HIT 3/6`: 20
- `Guardrail Block: SL_HIT 4/6`: 20
- `ALIGNMENT_MISMATCH_EMAS (EMA50 > EMA200)`: 14
- `STRUCTURE_MISMATCH_EMA200 (Price < EMA200)`: 8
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
- Total eventos: `3`
- shadow_candidate=true: `0`
- would_execute=true: `2`
