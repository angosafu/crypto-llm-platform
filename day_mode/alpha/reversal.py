from typing import Dict, Any, List, Optional
import logging

from .types import AlphaSignal, AlphaSignalMeta
from .stats import get_highs, get_lows, get_closes, get_opens, get_volumes, atr_series_getLast, mean_last, calculate_rsi_series

logger = logging.getLogger(__name__)


def _fmt_fail(code: str, lhs: float, op: str, rhs: float) -> str:
    return f"{code}({lhs:.4f}{op}{rhs:.4f})"


def analyze_reversal(
    symbol: str,
    candles_5m: List[Dict],
    candles_1m: List[Dict],
    adx_15m: float,
    cfg: Dict[str, Any],
) -> Optional[AlphaSignal]:
    if not cfg.get("ALPHA_REVERSAL_ENABLED", True):
        return None

    allowlist = cfg.get("ALPHA_REVERSAL_ALLOWLIST", ["BTCUSDT", "ETHUSDT"])
    if symbol not in allowlist:
        return None

    adx_max = cfg.get("ALPHA_ADX_REVERSAL_MAX", 20.0)
    sweep_lookback = cfg.get("ALPHA_SWEEP_LOOKBACK", 20)
    rejection_ratio = cfg.get("ALPHA_REJECTION_RATIO", 0.50)
    rvol_mult = cfg.get("ALPHA_REVERSAL_RVOL_MULT", 1.40)
    entry_retracement = cfg.get("ALPHA_ENTRY_RETRACEMENT_REVERSAL", 0.15)

    if len(candles_5m) < sweep_lookback + 25:
        return None

    highs = get_highs(candles_5m)
    lows = get_lows(candles_5m)
    closes = get_closes(candles_5m)
    opens = get_opens(candles_5m)
    volumes = get_volumes(candles_5m)

    close_now = closes[-1]
    open_now = opens[-1]
    high_now = highs[-1]
    low_now = lows[-1]
    vol_now = volumes[-1]
    range_now = high_now - low_now

    if range_now <= 0:
        logger.debug("[ALPHA_REVERSAL] %s FAIL_RANGE(%.6f)", symbol, range_now)
        return None

    if adx_15m > adx_max:
        logger.debug("[ALPHA_REVERSAL] %s %s", symbol, _fmt_fail("FAIL_ADX", adx_15m, ">", adx_max))
        return None

    prev_highs = highs[-(sweep_lookback + 1) : -1]
    prev_lows = lows[-(sweep_lookback + 1) : -1]
    if not prev_highs or not prev_lows:
        return None

    prev_high_max = max(prev_highs)
    prev_low_min = min(prev_lows)

    vol_mean_20 = mean_last(volumes[-21:-1], 20)
    if vol_mean_20 == 0:
        vol_mean_20 = 1.0
    rvol_limit = rvol_mult * vol_mean_20
    rvol_ok = vol_now > rvol_limit

    signal_type = None
    threshold_hit = "PASS"

    if (high_now > prev_high_max) and (close_now < open_now):
        limit_price = high_now - (rejection_ratio * range_now)
        if close_now < limit_price:
            if rvol_ok:
                signal_type = "SHORT"
            else:
                threshold_hit = _fmt_fail("FAIL_RVOL", vol_now, "<=", rvol_limit)
        else:
            threshold_hit = _fmt_fail("FAIL_REJECTION_SHORT", close_now, ">=", limit_price)

    if signal_type is None and (low_now < prev_low_min) and (close_now > open_now):
        limit_price = low_now + (rejection_ratio * range_now)
        if close_now > limit_price:
            if rvol_ok:
                signal_type = "LONG"
            else:
                threshold_hit = _fmt_fail("FAIL_RVOL", vol_now, "<=", rvol_limit)
        else:
            threshold_hit = _fmt_fail("FAIL_REJECTION_LONG", close_now, "<=", limit_price)


    if signal_type is None:
        if threshold_hit == "PASS":
            threshold_hit = "FAIL_SWEEP_OR_DIRECTION"
        logger.debug("[ALPHA_REVERSAL] %s %s", symbol, threshold_hit)
        return None

    # --- SPRINT B: MICRO-BOS CONFIRMATION (mBOS) ---
    # En este punto, sabemos que hubo un barrido/agotamiento en la vela actual (N) de 5m (o su representación).
    # Pero las decisiones se toman leyendo M1 (candles_1m[-1]).
    # La vela gatillo (Trigger) fue la que barrió. Queremos que la SIGUIENTE vela (Confirmation) 
    # cierre a favor superando el máximo/mínimo de la mecha de rechazo para confirmar.
    
    # Extraemos la última vela (potencial confirmación) y la anterior (potencial gatillo)
    if len(candles_1m) < 2:
        return None
    
    c_trigger = candles_1m[-2]
    c_confirm = candles_1m[-1]
    
    confirmed = False
    
    if signal_type == "LONG":
        # Para hacer LONG, la vela de confirmación debe cerrar (al menos) por encima del body/open 
        # o idealmente del high de la vela gatillo bajista/martillo.
        # Regla: Close de confirmación > High de gatillo
        if float(c_confirm['close']) > float(c_trigger['high']):
            confirmed = True
        else:
            threshold_hit = _fmt_fail("FAIL_mBOS_CONFIRM_LONG", float(c_confirm['close']), "<=", float(c_trigger['high']))
            
    elif signal_type == "SHORT":
        # Para hacer SHORT, la vela de confirmación debe cerrar por debajo del low de gatillo.
        if float(c_confirm['close']) < float(c_trigger['low']):
            confirmed = True
        else:
            threshold_hit = _fmt_fail("FAIL_mBOS_CONFIRM_SHORT", float(c_confirm['close']), ">=", float(c_trigger['low']))
            
    if not confirmed:
        logger.debug("[ALPHA_REVERSAL] %s %s", symbol, threshold_hit)
        return None
    # -----------------------------------------------

    # RSI DIVERGENCE / EXHAUSTION FILTER
    # --- SPRINT C: RSI DIVERGENCE CONFIRMATION ---
    rsi_14 = calculate_rsi_series(closes, period=14)
    rsi_now = rsi_14[-1]
    
    # Encontramos el índice donde ocurrió el mínimo/máximo previo (el "Sweep")
    idx_prev_low = None
    idx_prev_high = None
    
    if signal_type == "LONG":
        # Buscamos el índice del mínimo más bajo en la ventana de sweep
        min_val = float('inf')
        # +1 para alinear con closes que contiene la vela actual también al final
        for i in range(len(lows) - sweep_lookback - 1, len(lows) - 1):
             if lows[i] < min_val:
                 min_val = lows[i]
                 idx_prev_low = i
                 
        if idx_prev_low is not None:
             rsi_prev_low = rsi_14[idx_prev_low]
             # Divergencia Alcista: Precio hizo Lower Low (garantizado por signal_type LONG), 
             # pero el RSI hace Higher Low (o al menos no cae agresivamente)
             # Más un filtro de sobreventa general
             if rsi_now <= rsi_prev_low or rsi_now > 50.0:
                 threshold_hit = _fmt_fail("FAIL_RSI_NO_BULL_DIVERGENCE", rsi_now, "<=", rsi_prev_low)
                 logger.debug("[ALPHA_REVERSAL] %s %s", symbol, threshold_hit)
                 return None
                 
    elif signal_type == "SHORT":
        max_val = float('-inf')
        for i in range(len(highs) - sweep_lookback - 1, len(highs) - 1):
             if highs[i] > max_val:
                 max_val = highs[i]
                 idx_prev_high = i
                 
        if idx_prev_high is not None:
             rsi_prev_high = rsi_14[idx_prev_high]
             # Divergencia Bajista: Precio hizo Higher High, RSI hace Lower High
             if rsi_now >= rsi_prev_high or rsi_now < 50.0:
                 threshold_hit = _fmt_fail("FAIL_RSI_NO_BEAR_DIVERGENCE", rsi_now, ">=", rsi_prev_high)
                 logger.debug("[ALPHA_REVERSAL] %s %s", symbol, threshold_hit)
                 return None
    # ---------------------------------------------
    
    if signal_type == "LONG":

        entry_price = close_now - (entry_retracement * range_now)
    else:
        entry_price = close_now + (entry_retracement * range_now)

    atr_series = atr_series_getLast(candles_5m, period=14, lookback=20)
    if not atr_series:
        return None
    atr_5m = atr_series[-1]
    atr_mean_20 = mean_last(atr_series, 20)

    sl_buffer = cfg.get("ALPHA_SL_ATR_MULT_REVERSAL", 1.0) * atr_5m
    if signal_type == "LONG":
        sl_price = low_now - sl_buffer
    else:
        sl_price = high_now + sl_buffer

    tp1_rr = cfg.get("ALPHA_TP1_RR_REVERSAL", 1.20)
    risk = abs(entry_price - sl_price)
    if signal_type == "LONG":
        tp1_price = entry_price + (tp1_rr * risk)
    else:
        tp1_price = entry_price - (tp1_rr * risk)

    ranges = [(h - l) for h, l in zip(highs, lows)]
    range_mean_10 = mean_last(ranges[-11:-1], 10)
    if range_mean_10 == 0:
        range_mean_10 = range_now

    meta: AlphaSignalMeta = {
        "regime": "REVERSAL",
        "threshold_hit": threshold_hit,
        "reason": f"Sweep+Rej+RVol ({signal_type})",
        "atr_5m": atr_5m,
        "atr_mean_20": atr_mean_20,
        "squeeze_ratio": atr_5m / atr_mean_20 if atr_mean_20 else 0,
        "range_now": range_now,
        "range_mean_10": range_mean_10,
        "range_mult": range_now / range_mean_10 if range_mean_10 else 0,
        "vol_now": vol_now,
        "vol_mean_20": vol_mean_20,
        "rvol": vol_now / vol_mean_20 if vol_mean_20 else 0,
        "breakout_lookback": 0,
        "sweep_lookback": sweep_lookback,
        "adx_15m": adx_15m,
        "entry_retracement": entry_retracement,
        "sl_atr_mult": cfg.get("ALPHA_SL_ATR_MULT_REVERSAL", 1.0),
        "tp1_rr": tp1_rr,
    }

    signal: AlphaSignal = {
        "ok": True,
        "symbol": symbol,
        "signal_type": f"ENTRY_{signal_type}",
        "mode": "DAY",
        "origin": "ALPHA_REVERSAL",
        "exec_tf": "1m",
        "filter_tf": "5m",
        "adx_tf": "15m",
        "entry": entry_price,
        "sl": sl_price,
        "tp1": tp1_price,
        "tp2": 0.0,
        "split_enabled": False,
        "split_ratios": (1.0, 0.0),
        "tp_mode": "TP1_ONLY",
        "meta": meta,
    }

    return signal
