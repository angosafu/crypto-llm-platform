# F2 Runbook Operativo (Calidad de Señal y Bloqueos)

Fecha: 16/02/2026  
Objetivo F2: reducir sobre-bloqueo de `DAY_MODE` sin bajar el umbral live de confianza (`0.80` en SWING).

## 1) Activación

```bash
cd /Users/angosafu_server/crypto-llm-platform
# Reiniciar backend/worker para cargar config y lógica F2
./restart_workers.sh
```

## 2) Verificación rápida (10-15 min)

```bash
sqlite3 /Users/angosafu_server/crypto-llm-platform/cryptodb.sqlite "
PRAGMA busy_timeout=3000;
SELECT execution_type, COUNT(*)
FROM signal_performance
WHERE entry_time >= datetime('now','-24 hours')
GROUP BY execution_type
ORDER BY COUNT(*) DESC;
"
```

```bash
sqlite3 /Users/angosafu_server/crypto-llm-platform/cryptodb.sqlite "
PRAGMA busy_timeout=3000;
SELECT COALESCE(json_extract(b.reason_text,'$.block_reason'),'NO_REASON') AS reason,
       COUNT(*) AS qty
FROM signal_performance sp
JOIN bot_signals b ON b.id=sp.signal_id
WHERE sp.execution_type='DAY_MODE_BLOCKED'
  AND sp.entry_time >= datetime('now','-24 hours')
GROUP BY reason
ORDER BY qty DESC
LIMIT 20;
"
```

## 3) Métricas objetivo F2 (24h)

1. `Day Mode Block Ratio` bajar al menos 15 puntos vs baseline F0.
2. `Guardrail share` no dominante (>60% es alerta).
3. `DAY_MODE` ejecutadas > 0 con trazabilidad completa en `signal_performance`.

## 4) Auditoría de gobernanza ALPHA

```bash
tail -n 200 /Users/angosafu_server/crypto-llm-platform/logs/day_mode_evals.jsonl | rg "alpha|alpha_governance|ALPHA_GOV_BLOCK"
```

Esperado:
1. Si ALPHA incumple filtro obligatorio, aparece `alpha_governance` con `ALPHA_GOV_BLOCK(...)`.
2. Si cumple, aparece `stage=alpha` con `executed=true`.

## 5) Rollback rápido F2 (si empeora)

Si en 24h sube bloqueo o cae ejecución efectiva:

1. Ajustar en `backend/app/config.py`:
   - `GUARDRAIL_MAX_SL_HIT_IN_LOOKBACK`
   - `GUARDRAIL_MIN_TRADES`
   - `directional_cooldown_hours*`
2. Reiniciar workers.
3. Monitorear por 6h antes de siguiente ajuste.

