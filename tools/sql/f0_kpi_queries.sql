-- F0: Consultas estandarizadas de baseline y monitoreo
-- Uso:
-- sqlite3 /ruta/cryptodb.sqlite < tools/sql/f0_kpi_queries.sql

PRAGMA busy_timeout=5000;

-- 1) Baseline global
SELECT 'bot_signals_total' AS metric, COUNT(*) AS value FROM bot_signals;
SELECT 'signal_performance_total' AS metric, COUNT(*) AS value FROM signal_performance;

-- 2) Distribucion execution_type (global)
SELECT execution_type, COUNT(*) AS qty
FROM signal_performance
GROUP BY execution_type
ORDER BY qty DESC;

-- 3) Distribucion execution_type (24h)
SELECT execution_type, COUNT(*) AS qty
FROM signal_performance
WHERE entry_time >= datetime('now','-24 hours')
GROUP BY execution_type
ORDER BY qty DESC;

-- 4) Distribucion execution_type (7d)
SELECT execution_type, COUNT(*) AS qty
FROM signal_performance
WHERE entry_time >= datetime('now','-7 days')
GROUP BY execution_type
ORDER BY qty DESC;

-- 5) WinRate por tipo de ejecucion (solo ordenes enviadas)
SELECT execution_type,
       SUM(CASE WHEN outcome='TP_HIT' THEN 1 ELSE 0 END) AS tp_hits,
       SUM(CASE WHEN outcome='SL_HIT' THEN 1 ELSE 0 END) AS sl_hits,
       ROUND(
         100.0 * SUM(CASE WHEN outcome='TP_HIT' THEN 1 ELSE 0 END) /
         NULLIF(SUM(CASE WHEN outcome IN ('TP_HIT','SL_HIT') THEN 1 ELSE 0 END), 0), 2
       ) AS winrate_pct
FROM signal_performance
WHERE (okx_order_id IS NOT NULL OR okx_order_id_b IS NOT NULL)
  AND execution_type IN ('DAY_MODE','SWING_MODE','STANDARD')
GROUP BY execution_type
ORDER BY execution_type;

-- 6) WinRate 7 dias (solo ordenes enviadas)
SELECT execution_type,
       SUM(CASE WHEN outcome='TP_HIT' THEN 1 ELSE 0 END) AS tp_hits,
       SUM(CASE WHEN outcome='SL_HIT' THEN 1 ELSE 0 END) AS sl_hits,
       ROUND(
         100.0 * SUM(CASE WHEN outcome='TP_HIT' THEN 1 ELSE 0 END) /
         NULLIF(SUM(CASE WHEN outcome IN ('TP_HIT','SL_HIT') THEN 1 ELSE 0 END), 0), 2
       ) AS winrate_pct
FROM signal_performance
WHERE entry_time >= datetime('now','-7 days')
  AND (okx_order_id IS NOT NULL OR okx_order_id_b IS NOT NULL)
  AND execution_type IN ('DAY_MODE','SWING_MODE','STANDARD')
GROUP BY execution_type
ORDER BY execution_type;

-- 7) Top motivos DAY_MODE_BLOCKED (24h)
SELECT COALESCE(json_extract(b.reason_text,'$.block_reason'), 'NO_BLOCK_REASON') AS block_reason,
       COUNT(*) AS qty
FROM signal_performance sp
JOIN bot_signals b ON b.id = sp.signal_id
WHERE sp.execution_type = 'DAY_MODE_BLOCKED'
  AND sp.entry_time >= datetime('now','-24 hours')
GROUP BY block_reason
ORDER BY qty DESC
LIMIT 20;

-- 8) Estado de activos
SELECT symbol, is_active, is_trading_active
FROM assets
ORDER BY symbol;
