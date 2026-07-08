# day_mode/alpha/router.py

from __future__ import annotations

from typing import Dict, Any, List, Optional
from datetime import datetime

from .reversal import analyze_reversal
from .expansion import analyze_expansion

# Smoke counter (module-level)
ALPHA_SMOKE_COUNTER = 0


def try_generate_alpha_signal(
    symbol: str,
    candles_5m: List[Dict],
    candles_1m: List[Dict],
    adx_15m: float,
    cfg: Dict[str, Any],
) -> Optional[Dict[str, Any]]:
    """
    Router principal del motor ALPHA.

    Retorna un dict "worker-compatible" cuando existe señal ALPHA:
      {
        "executed": True,
        "reason": "...",
        "order_plan": {...},
        "order_data": {...},   # compat
        "origin": "ALPHA_...",
        "signal_type": "LONG|SHORT",
        "meta": {...}
      }

    Retorna None cuando no hay señal.
    """
    global ALPHA_SMOKE_COUNTER
    ALPHA_SMOKE_COUNTER += 1

    # ---- SMOKE TEST (Override controlado) ----
    alpha_res: Optional[Dict[str, Any]] = None

    if cfg.get("ALPHA_FORCE_SMOKE", False):
        every_n = int(cfg.get("ALPHA_FORCE_SMOKE_EVERY_N", 50))
        if every_n <= 0:
            every_n = 50

        if (ALPHA_SMOKE_COUNTER % every_n) == 0:
            last = candles_1m[-1]
            last_close = float(last["close"]) if isinstance(last, dict) else float(last.close)

            alpha_res = {
                "origin": cfg.get("ALPHA_FORCE_SMOKE_ORIGIN", "ALPHA_EXPANSION"),
                "signal_type": "LONG",
                "entry": float(last_close),
                "sl": float(last_close * 0.99),
                "tp1": float(last_close * 1.01),
                "tp2": 0.0,
                "split_enabled": False,
                "split_ratios": (1.0, 0.0),
                "tp_mode": "TP1_ONLY",
                "meta": {
                    "threshold_hit": "PASS",
                    "reason": "SMOKE_TEST",
                    "regime": "SMOKE",
                },
            }

    # ---- Lógica normal (solo si NO hubo smoke) ----
    if not alpha_res:
        if not cfg.get("ALPHA_ENABLED", True):
            return None

        # Prioridad 1: Reversal
        alpha_res = analyze_reversal(symbol, candles_5m, candles_1m, adx_15m, cfg)

        # Prioridad 2: Expansion
        if not alpha_res:
            alpha_res = analyze_expansion(symbol, candles_5m, candles_1m, adx_15m, cfg)

    if not alpha_res:
        return None

    # ---- Transformación a formato compatible con worker/processor ----
    side = "LONG" if "LONG" in str(alpha_res.get("signal_type", "")).upper() else "SHORT"

    split_enabled = bool(alpha_res.get("split_enabled", False))
    split_ratios = alpha_res.get("split_ratios") or (1.0, 0.0)
    tp_mode = alpha_res.get("tp_mode") or "TP1_ONLY"
    meta = alpha_res.get("meta") or {}

    payload_a = {
        "symbol": symbol,
        "side": side,
        "order_type": "limit",
        "price": float(alpha_res["entry"]),
        "sl_price": float(alpha_res["sl"]),
        "tp1_price": float(alpha_res["tp1"]),
        "tp": float(alpha_res["tp1"]),  # compat
        "tp2_price": float(alpha_res.get("tp2", 0.0)),
        "clOrdId": f"alpha_{symbol}_{int(datetime.utcnow().timestamp())}_A",
        "size_multiplier": float(split_ratios[0]),
    }

    payload_b = None
    if split_enabled:
        payload_b = payload_a.copy()
        payload_b["clOrdId"] = f"alpha_{symbol}_{int(datetime.utcnow().timestamp())}_B"
        payload_b["tp"] = float(alpha_res.get("tp2", 0.0))
        payload_b["size_multiplier"] = float(split_ratios[1])

    order_plan = {
        "mode": tp_mode,
        "payload_a": payload_a,
        "payload_b": payload_b,
        "meta": meta,
        "effective_tp_mode": tp_mode,
        "split_ratios": split_ratios,
        "adx_15m": float(adx_15m),
        "adx_regime": meta.get("regime"),
    }

    canonical_signal = f"ENTRY_{side}"

    return {
        "executed": True,
        "reason": f"ALPHA: {meta.get('reason', 'OK')}",
        "order_plan": order_plan,
        "order_data": order_plan,  # compat extra por si worker usa order_data
        "origin": alpha_res.get("origin"),
        "signal_type": canonical_signal,
        "meta": meta,
    }
