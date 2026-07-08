#!/usr/bin/env python3
"""
F0 - Baseline y Reporte Operativo

Genera un reporte Markdown + JSON con KPIs clave del BOT:
- Conteos globales y ventanas 24h/7d
- WinRate por tipo de ejecucion (solo ordenes enviadas a exchange)
- Motivos de bloqueo DAY_MODE
- Telemetria day_mode_evals y swing_shadow_eval
"""

from __future__ import annotations

import argparse
import json
import sqlite3
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DB = ROOT / "cryptodb.sqlite"
DEFAULT_LOGS = ROOT / "logs"
DEFAULT_REPORTS = ROOT / "reports"


def _connect(db_path: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA busy_timeout=5000;")
    return conn


def _fetch_scalar(conn: sqlite3.Connection, sql: str, params: dict[str, Any] | None = None) -> Any:
    row = conn.execute(sql, params or {}).fetchone()
    if not row:
        return None
    return row[0]


def _fetch_rows(conn: sqlite3.Connection, sql: str, params: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    rows = conn.execute(sql, params or {}).fetchall()
    return [dict(r) for r in rows]


def _safe_load_json_line(line: str) -> dict[str, Any] | None:
    line = line.strip()
    if not line:
        return None
    try:
        return json.loads(line)
    except Exception:
        return None


def _analyze_jsonl(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {
            "exists": False,
            "lines": 0,
            "stage_counts": {},
            "blocked_reasons_top": [],
            "executed_stage_counts": {},
            "last_event": None,
        }

    stage_counter: Counter[str] = Counter()
    blocked_counter: Counter[str] = Counter()
    executed_counter: Counter[str] = Counter()
    lines = 0
    last_event: dict[str, Any] | None = None

    with path.open("r", encoding="utf-8") as f:
        for raw in f:
            evt = _safe_load_json_line(raw)
            if evt is None:
                continue
            lines += 1
            last_event = evt
            stage = str(evt.get("stage", "unknown"))
            stage_counter[stage] += 1
            if evt.get("executed") is True:
                executed_counter[stage] += 1
            else:
                reason = str(evt.get("reason", "unknown"))
                blocked_counter[reason] += 1

    return {
        "exists": True,
        "lines": lines,
        "stage_counts": dict(stage_counter),
        "blocked_reasons_top": blocked_counter.most_common(20),
        "executed_stage_counts": dict(executed_counter),
        "last_event": last_event,
    }


def _analyze_shadow_jsonl(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {
            "exists": False,
            "lines": 0,
            "shadow_candidate_true": 0,
            "would_execute_true": 0,
            "last_event": None,
        }

    total = 0
    shadow_true = 0
    would_exec_true = 0
    last_event: dict[str, Any] | None = None

    with path.open("r", encoding="utf-8") as f:
        for raw in f:
            evt = _safe_load_json_line(raw)
            if evt is None:
                continue
            total += 1
            last_event = evt
            if evt.get("shadow_candidate") is True:
                shadow_true += 1
            if evt.get("would_execute") is True:
                would_exec_true += 1

    return {
        "exists": True,
        "lines": total,
        "shadow_candidate_true": shadow_true,
        "would_execute_true": would_exec_true,
        "last_event": last_event,
    }


def _percentile(values: list[float], p: float) -> float:
    if not values:
        return 0.0
    if p <= 0:
        return float(min(values))
    if p >= 100:
        return float(max(values))
    ordered = sorted(float(x) for x in values)
    k = (len(ordered) - 1) * (p / 100.0)
    f = int(k)
    c = min(f + 1, len(ordered) - 1)
    if f == c:
        return float(ordered[f])
    d0 = ordered[f] * (c - k)
    d1 = ordered[c] * (k - f)
    return float(d0 + d1)


def _analyze_latency_jsonl(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {
            "exists": False,
            "lines": 0,
            "avg_sec": 0.0,
            "p95_sec": 0.0,
            "max_sec": 0.0,
            "by_execution_type": {},
            "last_event": None,
        }

    lines = 0
    lags: list[float] = []
    by_exec: dict[str, list[float]] = {}
    last_event: dict[str, Any] | None = None

    with path.open("r", encoding="utf-8") as f:
        for raw in f:
            evt = _safe_load_json_line(raw)
            if evt is None:
                continue
            lag = float(evt.get("decision_lag_sec") or 0.0)
            exec_type = str(evt.get("execution_type") or "UNKNOWN")
            lines += 1
            lags.append(lag)
            by_exec.setdefault(exec_type, []).append(lag)
            last_event = evt

    by_exec_out = {}
    for k, vals in by_exec.items():
        by_exec_out[k] = {
            "n": len(vals),
            "avg_sec": round(sum(vals) / len(vals), 3) if vals else 0.0,
            "p95_sec": round(_percentile(vals, 95), 3) if vals else 0.0,
            "max_sec": round(max(vals), 3) if vals else 0.0,
        }

    return {
        "exists": True,
        "lines": lines,
        "avg_sec": round(sum(lags) / len(lags), 3) if lags else 0.0,
        "p95_sec": round(_percentile(lags, 95), 3) if lags else 0.0,
        "max_sec": round(max(lags), 3) if lags else 0.0,
        "by_execution_type": by_exec_out,
        "last_event": last_event,
    }


def _analyze_block_decisions_jsonl(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {
            "exists": False,
            "lines": 0,
            "by_class": {},
            "by_reason_code": {},
            "last_event": None,
        }

    lines = 0
    cls_counter: Counter[str] = Counter()
    code_counter: Counter[str] = Counter()
    last_event: dict[str, Any] | None = None

    with path.open("r", encoding="utf-8") as f:
        for raw in f:
            evt = _safe_load_json_line(raw)
            if evt is None:
                continue
            lines += 1
            cls = str(evt.get("block_class") or "UNKNOWN")
            code = str(evt.get("reason_code") or "UNKNOWN")
            cls_counter[cls] += 1
            code_counter[code] += 1
            last_event = evt

    return {
        "exists": True,
        "lines": lines,
        "by_class": dict(cls_counter),
        "by_reason_code": dict(code_counter),
        "last_event": last_event,
    }


def _build_report_data(conn: sqlite3.Connection, logs_dir: Path) -> dict[str, Any]:
    now_utc = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S UTC")

    total_signals = _fetch_scalar(conn, "SELECT COUNT(*) FROM bot_signals;")
    total_perf = _fetch_scalar(conn, "SELECT COUNT(*) FROM signal_performance;")

    exec_counts_all = _fetch_rows(
        conn,
        """
        SELECT execution_type, COUNT(*) AS qty
        FROM signal_performance
        GROUP BY execution_type
        ORDER BY qty DESC;
        """,
    )

    exec_counts_24h = _fetch_rows(
        conn,
        """
        SELECT execution_type, COUNT(*) AS qty
        FROM signal_performance
        WHERE entry_time >= datetime('now','-24 hours')
        GROUP BY execution_type
        ORDER BY qty DESC;
        """,
    )

    exec_counts_7d = _fetch_rows(
        conn,
        """
        SELECT execution_type, COUNT(*) AS qty
        FROM signal_performance
        WHERE entry_time >= datetime('now','-7 days')
        GROUP BY execution_type
        ORDER BY qty DESC;
        """,
    )

    winrate_all = _fetch_rows(
        conn,
        """
        SELECT execution_type,
               SUM(CASE WHEN outcome='TP_HIT' THEN 1 ELSE 0 END) AS tp_hits,
               SUM(CASE WHEN outcome='SL_HIT' THEN 1 ELSE 0 END) AS sl_hits
        FROM signal_performance
        WHERE (okx_order_id IS NOT NULL OR okx_order_id_b IS NOT NULL)
          AND execution_type IN ('DAY_MODE','SWING_MODE','STANDARD')
        GROUP BY execution_type
        ORDER BY execution_type;
        """,
    )

    winrate_7d = _fetch_rows(
        conn,
        """
        SELECT execution_type,
               SUM(CASE WHEN outcome='TP_HIT' THEN 1 ELSE 0 END) AS tp_hits,
               SUM(CASE WHEN outcome='SL_HIT' THEN 1 ELSE 0 END) AS sl_hits
        FROM signal_performance
        WHERE entry_time >= datetime('now','-7 days')
          AND (okx_order_id IS NOT NULL OR okx_order_id_b IS NOT NULL)
          AND execution_type IN ('DAY_MODE','SWING_MODE','STANDARD')
        GROUP BY execution_type
        ORDER BY execution_type;
        """,
    )

    block_reasons_24h = _fetch_rows(
        conn,
        """
        SELECT COALESCE(json_extract(b.reason_text,'$.block_reason'), 'NO_BLOCK_REASON') AS block_reason,
               COUNT(*) AS qty
        FROM signal_performance sp
        JOIN bot_signals b ON b.id = sp.signal_id
        WHERE sp.execution_type = 'DAY_MODE_BLOCKED'
          AND sp.entry_time >= datetime('now','-24 hours')
        GROUP BY block_reason
        ORDER BY qty DESC
        LIMIT 20;
        """,
    )

    active_assets = _fetch_rows(
        conn,
        """
        SELECT symbol, is_active, is_trading_active
        FROM assets
        ORDER BY symbol;
        """,
    )

    day_eval = _analyze_jsonl(logs_dir / "day_mode_evals.jsonl")
    swing_shadow = _analyze_shadow_jsonl(logs_dir / "swing_shadow_eval.jsonl")
    latency_eval = _analyze_latency_jsonl(logs_dir / "execution_latency.jsonl")
    blocks_eval = _analyze_block_decisions_jsonl(logs_dir / "block_decisions.jsonl")

    return {
        "generated_at_utc": now_utc,
        "totals": {
            "bot_signals": total_signals or 0,
            "signal_performance": total_perf or 0,
        },
        "execution_counts": {
            "all": exec_counts_all,
            "last_24h": exec_counts_24h,
            "last_7d": exec_counts_7d,
        },
        "winrate": {
            "all": winrate_all,
            "last_7d": winrate_7d,
        },
        "day_mode_block_reasons_24h": block_reasons_24h,
        "assets": active_assets,
        "telemetry": {
            "day_mode_evals": day_eval,
            "swing_shadow_eval": swing_shadow,
            "execution_latency": latency_eval,
            "block_decisions": blocks_eval,
        },
    }


def _pct(tp_hits: int, sl_hits: int) -> float:
    denom = tp_hits + sl_hits
    if denom <= 0:
        return 0.0
    return round((tp_hits * 100.0) / denom, 2)


def _fmt_rows(rows: list[dict[str, Any]], left: str = "execution_type", right: str = "qty") -> str:
    if not rows:
        return "- Sin datos"
    lines = []
    for r in rows:
        lines.append(f"- `{r.get(left)}`: {r.get(right)}")
    return "\n".join(lines)


def _build_markdown(data: dict[str, Any], db_path: Path) -> str:
    totals = data["totals"]
    counts_all = data["execution_counts"]["all"]
    counts_24h = data["execution_counts"]["last_24h"]
    counts_7d = data["execution_counts"]["last_7d"]
    wr_all = data["winrate"]["all"]
    wr_7d = data["winrate"]["last_7d"]
    blocks = data["day_mode_block_reasons_24h"]
    day_eval = data["telemetry"]["day_mode_evals"]
    shadow = data["telemetry"]["swing_shadow_eval"]
    latency = data["telemetry"]["execution_latency"]
    blocks_eval = data["telemetry"]["block_decisions"]

    winrate_all_lines = []
    for row in wr_all:
        tp = int(row.get("tp_hits") or 0)
        sl = int(row.get("sl_hits") or 0)
        winrate_all_lines.append(
            f"- `{row.get('execution_type')}`: winrate={_pct(tp, sl)}% | TP={tp} | SL={sl}"
        )
    if not winrate_all_lines:
        winrate_all_lines = ["- Sin datos"]

    winrate_7d_lines = []
    for row in wr_7d:
        tp = int(row.get("tp_hits") or 0)
        sl = int(row.get("sl_hits") or 0)
        winrate_7d_lines.append(
            f"- `{row.get('execution_type')}`: winrate={_pct(tp, sl)}% | TP={tp} | SL={sl}"
        )
    if not winrate_7d_lines:
        winrate_7d_lines = ["- Sin datos"]

    block_lines = []
    for row in blocks:
        block_lines.append(f"- `{row.get('block_reason')}`: {row.get('qty')}")
    if not block_lines:
        block_lines = ["- Sin datos"]

    day_stage_counts = day_eval.get("stage_counts", {})
    day_stage_lines = []
    if day_stage_counts:
        for stage, qty in sorted(day_stage_counts.items(), key=lambda x: x[1], reverse=True):
            day_stage_lines.append(f"- `{stage}`: {qty}")
    else:
        day_stage_lines = ["- Sin datos"]

    day_reason_lines = []
    for reason, qty in day_eval.get("blocked_reasons_top", []):
        day_reason_lines.append(f"- `{reason}`: {qty}")
    if not day_reason_lines:
        day_reason_lines = ["- Sin datos"]

    shadow_lines = [
        f"- Archivo existe: `{shadow.get('exists')}`",
        f"- Total eventos: `{shadow.get('lines')}`",
        f"- shadow_candidate=true: `{shadow.get('shadow_candidate_true')}`",
        f"- would_execute=true: `{shadow.get('would_execute_true')}`",
    ]

    latency_lines = [
        f"- Archivo existe: `{latency.get('exists')}`",
        f"- Total eventos: `{latency.get('lines')}`",
        f"- Latencia promedio: `{latency.get('avg_sec')}s`",
        f"- Latencia p95: `{latency.get('p95_sec')}s`",
        f"- Latencia max: `{latency.get('max_sec')}s`",
    ]
    latency_exec_lines = []
    for et, vals in sorted(
        latency.get("by_execution_type", {}).items(),
        key=lambda x: x[1].get("n", 0),
        reverse=True,
    ):
        latency_exec_lines.append(
            f"- `{et}`: n={vals.get('n')} | avg={vals.get('avg_sec')}s | p95={vals.get('p95_sec')}s | max={vals.get('max_sec')}s"
        )
    if not latency_exec_lines:
        latency_exec_lines = ["- Sin datos"]

    block_class_lines = []
    for k, v in sorted(blocks_eval.get("by_class", {}).items(), key=lambda x: x[1], reverse=True):
        block_class_lines.append(f"- `{k}`: {v}")
    if not block_class_lines:
        block_class_lines = ["- Sin datos"]

    winrate_all_txt = "\n".join(winrate_all_lines)
    winrate_7d_txt = "\n".join(winrate_7d_lines)
    block_txt = "\n".join(block_lines)
    day_stage_txt = "\n".join(day_stage_lines)
    day_reason_txt = "\n".join(day_reason_lines)
    shadow_txt = "\n".join(shadow_lines)
    latency_txt = "\n".join(latency_lines)
    latency_exec_txt = "\n".join(latency_exec_lines)
    block_class_txt = "\n".join(block_class_lines)

    return f"""# F0 Reporte Diario BOT

Generado: {data["generated_at_utc"]}  
DB: `{db_path}`

## 1) Baseline Global

- Total `bot_signals`: **{totals["bot_signals"]}**
- Total `signal_performance`: **{totals["signal_performance"]}**

## 2) Distribucion `execution_type` (global)

{_fmt_rows(counts_all)}

## 3) Distribucion `execution_type` (ultimas 24h)

{_fmt_rows(counts_24h)}

## 4) Distribucion `execution_type` (ultimos 7 dias)

{_fmt_rows(counts_7d)}

## 5) WinRate (solo ordenes con `okx_order_id`)

### Historico
{winrate_all_txt}

### Ultimos 7 dias
{winrate_7d_txt}

## 6) DAY_MODE_BLOCKED - motivos top (24h)

{block_txt}

## 7) Telemetria `day_mode_evals.jsonl`

- Archivo existe: `{day_eval.get("exists")}`
- Total eventos parseados: `{day_eval.get("lines")}`

### Stages
{day_stage_txt}

### Motivos no ejecutados (top)
{day_reason_txt}

## 8) Telemetria `swing_shadow_eval.jsonl`

{shadow_txt}

## 9) Telemetria `execution_latency.jsonl`

{latency_txt}

### Latencia por execution_type
{latency_exec_txt}

## 10) Telemetria `block_decisions.jsonl`

- Archivo existe: `{blocks_eval.get("exists")}`
- Total eventos: `{blocks_eval.get("lines")}`

### Bloqueos por clase (HARD/SOFT)
{block_class_txt}
"""


def main() -> int:
    parser = argparse.ArgumentParser(description="Genera reporte F0 baseline + KPIs del BOT.")
    parser.add_argument("--db", default=str(DEFAULT_DB), help="Ruta a SQLite DB.")
    parser.add_argument("--logs-dir", default=str(DEFAULT_LOGS), help="Ruta a carpeta logs.")
    parser.add_argument(
        "--reports-dir",
        default=str(DEFAULT_REPORTS),
        help="Carpeta destino de reportes Markdown/JSON.",
    )
    parser.add_argument(
        "--tag",
        default=datetime.utcnow().strftime("%Y-%m-%d_%H%M"),
        help="Tag para nombre de archivos.",
    )
    args = parser.parse_args()

    db_path = Path(args.db).expanduser().resolve()
    logs_dir = Path(args.logs_dir).expanduser().resolve()
    reports_dir = Path(args.reports_dir).expanduser().resolve()
    reports_dir.mkdir(parents=True, exist_ok=True)

    if not db_path.exists():
        raise SystemExit(f"DB no encontrada: {db_path}")

    conn = _connect(db_path)
    try:
        data = _build_report_data(conn, logs_dir)
    finally:
        conn.close()

    md = _build_markdown(data, db_path)

    md_path = reports_dir / f"f0_report_{args.tag}.md"
    json_path = reports_dir / f"f0_report_{args.tag}.json"

    md_path.write_text(md, encoding="utf-8")
    json_path.write_text(json.dumps(data, ensure_ascii=False, indent=2, default=str), encoding="utf-8")

    print("F0 report generado:")
    print(f"- Markdown: {md_path}")
    print(f"- JSON:     {json_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
