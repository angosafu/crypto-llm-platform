# F5 Runbook Operativo (Control Plane + Rollout Auto-Guard)

Fecha: 18/02/2026  
Objetivo F5: operar parámetros críticos de ejecución desde panel/API con reinicio controlado y protección automática por desempeño reciente.

## 1) Validar estado actual

```bash
cd /Users/angosafu_server/crypto-llm-platform
curl -s http://127.0.0.1:8000/settings/important | jq
```

Campos clave:

1. `ROLLOUT_STAGE`
2. `ROLLOUT_AUTO_GUARD_*`
3. `DAY_SYMBOL_OVERRIDES`
4. `requires_restart`

## 2) Guardar cambios sin reinicio

```bash
curl -s -X POST http://127.0.0.1:8000/settings/important \
  -H 'Content-Type: application/json' \
  -d @/tmp/f5_payload.json | jq
```

## 3) Guardar y aplicar (STOP_APP -> START_APP)

```bash
curl -s -X POST 'http://127.0.0.1:8000/settings/important/apply?restart=true' \
  -H 'Content-Type: application/json' \
  -d @/tmp/f5_payload.json | jq
```

## 4) Verificar reinicio y salud

```bash
curl -s http://127.0.0.1:8000/health
curl -s http://127.0.0.1:8000/system/status | jq
tail -n 80 /Users/angosafu_server/crypto-llm-platform/logs/f5_restart.log
```

## 5) Verificar que F5 está activo en runtime

```bash
curl -s http://127.0.0.1:8000/settings/important | jq '.effective'
tail -n 120 /Users/angosafu_server/crypto-llm-platform/logs/day_mode_evals.jsonl
```

Esperado:

1. `effective.DAY_SYMBOL_OVERRIDES` visible.
2. En `day_mode_evals.jsonl`, eventos con `day_symbol_override_applied` y `day_symbol_override_keys`.

## 6) Payload ejemplo mínimo (`/tmp/f5_payload.json`)

```json
{
  "ROLLOUT_STAGE": "FULL",
  "ROLLOUT_CANARY_1_SYMBOLS": ["BTCUSDT"],
  "ROLLOUT_CANARY_3_SYMBOLS": ["BTCUSDT", "ETHUSDT", "SOLUSDT"],
  "ROLLOUT_ENFORCE_DAY_MODE": true,
  "ROLLOUT_ENFORCE_SWING_MODE": true,
  "GUARDRAIL_ENABLED": true,
  "GUARDRAIL_LOOKBACK_TRADES": 6,
  "GUARDRAIL_MAX_SL_HIT_IN_LOOKBACK": 5,
  "GUARDRAIL_MIN_TRADES": 4,
  "ALLOW_SUB80_EXECUTION": false,
  "ALLOW_SUB80_SYMBOLS": ["BTCUSDT"],
  "ROLLOUT_AUTO_GUARD_ENABLED": true,
  "ROLLOUT_AUTO_GUARD_LOOKBACK": 6,
  "ROLLOUT_AUTO_GUARD_MAX_SL": 4,
  "ROLLOUT_AUTO_GUARD_MIN_TRADES": 4,
  "ROLLOUT_AUTO_GUARD_WINDOW_HOURS": 24,
  "DAY_SYMBOL_OVERRIDES": {
    "BTCUSDT": {
      "pullback_soft_override_max_ratio": 1.24,
      "pullback_soft_override_max_excess_pct": 0.0007,
      "pullback_soft_override_size_multiplier": 0.70,
      "ema200_near_override_adx_floor": 13.6
    }
  }
}
```
