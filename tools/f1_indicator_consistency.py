#!/usr/bin/env python3
"""
F1 - Reporte de consistencia de indicadores (backend/worker/frontend).

Objetivo:
- Validar coherencia EMA20/50/200 y VWAP con fuente única de verdad (SSOT).
- Detectar divergencia contra cálculo legacy de frontend (semilla en primer close).
"""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from backend.app.indicator_ssot import (
    calculate_vwap_series,
    ema_series_first_seed,
    ema_series_sma_seed,
    filter_closed_1m_candles,
    resample_ohlcv_by_time,
)


DEFAULT_DB = Path("cryptodb.sqlite")
DEFAULT_REPORTS_DIR = Path("reports")


@dataclass
class SymbolResult:
    symbol: str
    candles_1m_raw: int
    candles_1m_closed: int
    candles_5m_closed: int
    ema20_ssot: float | None
    ema50_ssot: float | None
    ema200_ssot: float | None
    vwap_ssot: float | None
    ema20_legacy_front: float | None
    ema50_legacy_front: float | None
    ema200_legacy_front: float | None
    ema20_legacy_delta_pct: float | None
    ema50_legacy_delta_pct: float | None
    ema200_legacy_delta_pct: float | None
    verdict: str
    note: str | None = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "symbol": self.symbol,
            "candles_1m_raw": self.candles_1m_raw,
            "candles_1m_closed": self.candles_1m_closed,
            "candles_5m_closed": self.candles_5m_closed,
            "ema20_ssot": self.ema20_ssot,
            "ema50_ssot": self.ema50_ssot,
            "ema200_ssot": self.ema200_ssot,
            "vwap_ssot": self.vwap_ssot,
            "ema20_legacy_front": self.ema20_legacy_front,
            "ema50_legacy_front": self.ema50_legacy_front,
            "ema200_legacy_front": self.ema200_legacy_front,
            "ema20_legacy_delta_pct": self.ema20_legacy_delta_pct,
            "ema50_legacy_delta_pct": self.ema50_legacy_delta_pct,
            "ema200_legacy_delta_pct": self.ema200_legacy_delta_pct,
            "verdict": self.verdict,
            "note": self.note,
        }


def _parse_ts(raw: Any) -> datetime:
    if isinstance(raw, datetime):
        return raw
    text = str(raw).replace(" ", "T")
    return datetime.fromisoformat(text)


def _pct_delta(a: float | None, b: float | None) -> float | None:
    if a is None or b is None:
        return None
    base = abs(b) if abs(b) > 1e-12 else 1.0
    return abs(a - b) / base * 100.0


def _last_non_none(values: list[float | None]) -> float | None:
    for value in reversed(values):
        if value is not None:
            return float(value)
    return None


def _load_symbols(conn: sqlite3.Connection, symbols_arg: str | None) -> list[str]:
    if symbols_arg:
        return [s.strip().upper() for s in symbols_arg.split(",") if s.strip()]
    cur = conn.execute(
        """
        SELECT symbol
        FROM assets
        WHERE is_active = 1
        ORDER BY symbol
        """
    )
    return [r[0] for r in cur.fetchall()]


def _fetch_1m_candles(conn: sqlite3.Connection, symbol: str, limit: int) -> list[dict[str, Any]]:
    cur = conn.execute(
        """
        SELECT pm.timestamp, pm.open, pm.high, pm.low, pm.close, pm.volume
        FROM prices_minute pm
        JOIN assets a ON a.id = pm.asset_id
        WHERE a.symbol = ?
        ORDER BY pm.timestamp DESC
        LIMIT ?
        """,
        (symbol, limit),
    )
    rows = cur.fetchall()
    out = []
    for ts, op, hi, lo, cl, vol in reversed(rows):
        out.append(
            {
                "timestamp": _parse_ts(ts),
                "open": float(op),
                "high": float(hi),
                "low": float(lo),
                "close": float(cl),
                "volume": float(vol or 0.0),
            }
        )
    return out


def analyze_symbol(conn: sqlite3.Connection, symbol: str, limit_1m: int, epsilon_pct: float) -> SymbolResult:
    candles_raw = _fetch_1m_candles(conn, symbol, limit_1m)
    candles_closed = filter_closed_1m_candles(candles_raw)
    candles_5m = resample_ohlcv_by_time(candles_closed, minutes=5, complete_only=True)

    if len(candles_5m) < 220:
        return SymbolResult(
            symbol=symbol,
            candles_1m_raw=len(candles_raw),
            candles_1m_closed=len(candles_closed),
            candles_5m_closed=len(candles_5m),
            ema20_ssot=None,
            ema50_ssot=None,
            ema200_ssot=None,
            vwap_ssot=None,
            ema20_legacy_front=None,
            ema50_legacy_front=None,
            ema200_legacy_front=None,
            ema20_legacy_delta_pct=None,
            ema50_legacy_delta_pct=None,
            ema200_legacy_delta_pct=None,
            verdict="SKIP",
            note="Historial insuficiente para EMA200 en 5m cerrado",
        )

    closes_5m = [x["close"] for x in candles_5m]
    highs_5m = [x["high"] for x in candles_5m]
    lows_5m = [x["low"] for x in candles_5m]
    vols_5m = [x["volume"] for x in candles_5m]
    ts_5m = [x["timestamp"] for x in candles_5m]

    ema20_ssot = _last_non_none(ema_series_sma_seed(closes_5m, 20))
    ema50_ssot = _last_non_none(ema_series_sma_seed(closes_5m, 50))
    ema200_ssot = _last_non_none(ema_series_sma_seed(closes_5m, 200))
    vwap_ssot = _last_non_none(
        calculate_vwap_series(
            closes=closes_5m,
            volumes=vols_5m,
            highs=highs_5m,
            lows=lows_5m,
            timestamps=ts_5m,
            reset_daily_utc=True,
        )
    )

    # Legacy frontend EMA (semilla primer close) para cuantificar brecha histórica.
    ema20_legacy_front = _last_non_none(ema_series_first_seed(closes_5m, 20))
    ema50_legacy_front = _last_non_none(ema_series_first_seed(closes_5m, 50))
    ema200_legacy_front = _last_non_none(ema_series_first_seed(closes_5m, 200))

    d20 = _pct_delta(ema20_legacy_front, ema20_ssot)
    d50 = _pct_delta(ema50_legacy_front, ema50_ssot)
    d200 = _pct_delta(ema200_legacy_front, ema200_ssot)

    max_delta = max(x for x in [d20, d50, d200] if x is not None)
    verdict = "PASS" if max_delta <= epsilon_pct else "FAIL"

    return SymbolResult(
        symbol=symbol,
        candles_1m_raw=len(candles_raw),
        candles_1m_closed=len(candles_closed),
        candles_5m_closed=len(candles_5m),
        ema20_ssot=ema20_ssot,
        ema50_ssot=ema50_ssot,
        ema200_ssot=ema200_ssot,
        vwap_ssot=vwap_ssot,
        ema20_legacy_front=ema20_legacy_front,
        ema50_legacy_front=ema50_legacy_front,
        ema200_legacy_front=ema200_legacy_front,
        ema20_legacy_delta_pct=d20,
        ema50_legacy_delta_pct=d50,
        ema200_legacy_delta_pct=d200,
        verdict=verdict,
    )


def _fmt(value: float | None, ndigits: int = 6) -> str:
    if value is None:
        return "-"
    return f"{value:.{ndigits}f}"


def build_markdown(results: list[SymbolResult], epsilon_pct: float, generated_at: str) -> str:
    passed = sum(1 for r in results if r.verdict == "PASS")
    failed = sum(1 for r in results if r.verdict == "FAIL")
    skipped = sum(1 for r in results if r.verdict == "SKIP")
    worst = 0.0
    worst_symbol = "-"
    for r in results:
        d = [x for x in [r.ema20_legacy_delta_pct, r.ema50_legacy_delta_pct, r.ema200_legacy_delta_pct] if x is not None]
        if d and max(d) > worst:
            worst = max(d)
            worst_symbol = r.symbol

    lines = [
        "# F1 Indicadores - Consistencia Controlada",
        "",
        f"Generado: {generated_at} UTC",
        f"Tolerancia objetivo: <= {epsilon_pct:.3f}%",
        "",
        "## Resumen",
        f"- PASS: {passed}",
        f"- FAIL: {failed}",
        f"- SKIP: {skipped}",
        f"- Peor delta legacy EMA: {worst_symbol} ({worst:.4f}%)",
        "",
        "## Detalle por símbolo",
        "",
        "| Symbol | Verdict | 1m(raw/closed) | 5m closed | dEMA20% | dEMA50% | dEMA200% | VWAP SSOT | Nota |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---|",
    ]

    for r in results:
        lines.append(
            "| "
            f"{r.symbol} | {r.verdict} | {r.candles_1m_raw}/{r.candles_1m_closed} | {r.candles_5m_closed} | "
            f"{_fmt(r.ema20_legacy_delta_pct, 4)} | {_fmt(r.ema50_legacy_delta_pct, 4)} | {_fmt(r.ema200_legacy_delta_pct, 4)} | "
            f"{_fmt(r.vwap_ssot, 4)} | {r.note or ''} |"
        )

    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description="F1 consistency report")
    parser.add_argument("--db", default=str(DEFAULT_DB), help="Path to sqlite DB")
    parser.add_argument("--symbols", default=None, help="Comma separated symbols (optional)")
    parser.add_argument("--limit-1m", type=int, default=5000, help="1m candles per symbol")
    parser.add_argument("--epsilon-pct", type=float, default=0.10, help="Pass threshold percentage")
    parser.add_argument("--tag", default="", help="Optional suffix tag")
    args = parser.parse_args()

    db_path = Path(args.db).expanduser().resolve()
    if not db_path.exists():
        raise SystemExit(f"DB not found: {db_path}")

    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    try:
        symbols = _load_symbols(conn, args.symbols)
        results = [analyze_symbol(conn, s, args.limit_1m, args.epsilon_pct) for s in symbols]
    finally:
        conn.close()

    generated_at = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")
    stamp = datetime.utcnow().strftime("%Y-%m-%d_%H%M")
    tag = f"_{args.tag}" if args.tag else ""

    payload = {
        "generated_at_utc": f"{generated_at} UTC",
        "epsilon_pct": args.epsilon_pct,
        "symbols": [r.as_dict() for r in results],
    }

    DEFAULT_REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    json_path = DEFAULT_REPORTS_DIR / f"f1_indicator_consistency{tag}_{stamp}.json"
    md_path = DEFAULT_REPORTS_DIR / f"f1_indicator_consistency{tag}_{stamp}.md"

    json_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    md_path.write_text(build_markdown(results, args.epsilon_pct, generated_at), encoding="utf-8")

    print(f"✅ JSON: {json_path}")
    print(f"✅ MD: {md_path}")


if __name__ == "__main__":
    main()
