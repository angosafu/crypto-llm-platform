#!/usr/bin/env bash

# Monitoreo post-restart DAY/SWING (solo lectura)
# Uso rápido:
#   /Users/angosafu_server/crypto-llm-platform/tools/post_restart_monitor.sh
# Variables opcionales:
#   HOURS=6
#   START_UTC="2026-02-25 22:40:00"
#   SYMBOL=BTCUSDT
#   LIMIT=20

set -u

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"

DB="${DB:-$ROOT_DIR/cryptodb.sqlite}"
LOGS="${LOGS:-$ROOT_DIR/logs}"
HOURS="${HOURS:-6}"
START_UTC="${START_UTC:-}"
SYMBOL="${SYMBOL:-}"
LIMIT="${LIMIT:-20}"

if [[ ! -f "$DB" ]]; then
  echo "❌ No existe DB: $DB"
  exit 1
fi

SYMBOL_SQL_SP=""
SYMBOL_SQL_B=""
if [[ -n "$SYMBOL" ]]; then
  SYMBOL_UPPER="$(echo "$SYMBOL" | tr '[:lower:]' '[:upper:]')"
  SYMBOL_SQL_SP=" AND sp.symbol = '$SYMBOL_UPPER'"
  SYMBOL_SQL_B=" AND sp.symbol = '$SYMBOL_UPPER'"
fi

if [[ -n "$START_UTC" ]]; then
  WIN_SP="sp.entry_time >= '$START_UTC'"
  WIN_B="b.timestamp >= '$START_UTC'"
  WINDOW_TXT="desde START_UTC=$START_UTC"
else
  WIN_SP="sp.entry_time >= datetime('now','-${HOURS} hours')"
  WIN_B="b.timestamp >= datetime('now','-${HOURS} hours')"
  WINDOW_TXT="ultimas HOURS=$HOURS"
fi

run_sql() {
  local query="$1"
  sqlite3 -cmd ".headers on" -cmd ".mode column" "$DB" "PRAGMA busy_timeout=5000; $query"
}

echo "============================================================"
echo "POST-RESTART MONITOR | UTC: $(date -u '+%Y-%m-%d %H:%M:%S')"
echo "DB=$DB"
echo "WINDOW: $WINDOW_TXT"
if [[ -n "$SYMBOL" ]]; then
  echo "SYMBOL FILTER: $(echo "$SYMBOL" | tr '[:lower:]' '[:upper:]')"
fi
echo "============================================================"

echo
echo "1) Resumen ejecucion DAY/SWING"
run_sql "
SELECT sp.execution_type, sp.outcome, COUNT(*) AS n
FROM signal_performance sp
WHERE $WIN_SP $SYMBOL_SQL_SP
GROUP BY sp.execution_type, sp.outcome
ORDER BY n DESC;
"

echo
echo "2) Top motivos DAY_MODE_BLOCKED"
run_sql "
SELECT COALESCE(json_extract(b.reason_text,'$.reason_code'),'NO_CODE') AS reason_code, COUNT(*) AS n
FROM bot_signals b
JOIN signal_performance sp ON sp.signal_id=b.id
WHERE sp.execution_type='DAY_MODE_BLOCKED'
  AND $WIN_SP $SYMBOL_SQL_SP
GROUP BY 1
ORDER BY n DESC
LIMIT 15;
"

echo
echo "3) Pullback vs Confidence Gate (cuello de botella)"
run_sql "
SELECT
  SUM(CASE WHEN COALESCE(json_extract(b.reason_text,'$.reason_code'),'')='PULLBACK_TOO_FAR' THEN 1 ELSE 0 END) AS pullback_blocks,
  SUM(CASE WHEN COALESCE(json_extract(b.reason_text,'$.reason_code'),'')='DAY_CONFIDENCE_GATE' THEN 1 ELSE 0 END) AS confidence_gate_blocks,
  COUNT(*) AS total_day_blocked
FROM bot_signals b
JOIN signal_performance sp ON sp.signal_id=b.id
WHERE sp.execution_type='DAY_MODE_BLOCKED'
  AND $WIN_SP $SYMBOL_SQL_SP;
"

echo
echo "4) Resultado DAY_MODE ejecutadas (calidad)"
run_sql "
SELECT sp.outcome, COUNT(*) AS n
FROM signal_performance sp
WHERE sp.execution_type='DAY_MODE'
  AND (sp.okx_order_id IS NOT NULL OR sp.okx_order_id_b IS NOT NULL)
  AND $WIN_SP $SYMBOL_SQL_SP
GROUP BY sp.outcome
ORDER BY n DESC;
"

echo
echo "5) Tabla por simbolo (exec vs blocked)"
run_sql "
SELECT
  sp.symbol,
  SUM(CASE WHEN sp.execution_type='DAY_MODE' THEN 1 ELSE 0 END) AS day_exec,
  SUM(CASE WHEN sp.execution_type='DAY_MODE_BLOCKED' THEN 1 ELSE 0 END) AS day_blocked,
  ROUND(
    100.0 * SUM(CASE WHEN sp.execution_type='DAY_MODE_BLOCKED' THEN 1 ELSE 0 END) /
    NULLIF(SUM(CASE WHEN sp.execution_type IN ('DAY_MODE','DAY_MODE_BLOCKED') THEN 1 ELSE 0 END),0), 1
  ) AS blocked_pct
FROM signal_performance sp
WHERE $WIN_SP $SYMBOL_SQL_SP
GROUP BY sp.symbol
HAVING SUM(CASE WHEN sp.execution_type IN ('DAY_MODE','DAY_MODE_BLOCKED') THEN 1 ELSE 0 END) > 0
ORDER BY blocked_pct DESC, day_blocked DESC
LIMIT 20;
"

echo
echo "6) Muestra reciente de bloqueos DAY_MODE"
run_sql "
SELECT
  b.timestamp,
  sp.symbol,
  b.signal,
  ROUND(b.confidence * 100.0, 1) AS conf_pct,
  COALESCE(json_extract(b.reason_text,'$.reason_code'),'NO_CODE') AS reason_code,
  COALESCE(json_extract(b.reason_text,'$.block_reason'), substr(b.reason_text,1,90)) AS block_reason
FROM bot_signals b
JOIN signal_performance sp ON sp.signal_id=b.id
WHERE sp.execution_type='DAY_MODE_BLOCKED'
  AND $WIN_B $SYMBOL_SQL_B
ORDER BY b.timestamp DESC
LIMIT $LIMIT;
"

echo
echo "7) Logs DAY_MODE (ultimas lineas)"
if [[ -f "$LOGS/day_mode_evals.jsonl" ]]; then
  echo "--- tail day_mode_evals.jsonl ---"
  tail -n 30 "$LOGS/day_mode_evals.jsonl"
else
  echo "No existe $LOGS/day_mode_evals.jsonl"
fi

if [[ -f "$LOGS/worker_bot.log" ]]; then
  echo
  echo "--- worker_bot.log (aprobadas/bloqueadas) ---"
  if command -v rg >/dev/null 2>&1; then
    rg -N "DAY_MODE Blocked|DAY_MODE Approved|SOFT_BLOCK_OVERRIDE|DAY Confidence Gate|PULLBACK_TOO_FAR" "$LOGS/worker_bot.log" | tail -n 80 || true
  else
    grep -E "DAY_MODE Blocked|DAY_MODE Approved|SOFT_BLOCK_OVERRIDE|DAY Confidence Gate|PULLBACK_TOO_FAR" "$LOGS/worker_bot.log" | tail -n 80 || true
  fi
else
  echo "No existe $LOGS/worker_bot.log"
fi

echo
echo "✅ Fin monitoreo."
