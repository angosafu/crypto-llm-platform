from typing import Dict, Any, List, Optional
import logging

from .types import AlphaSignal, AlphaSignalMeta
from .stats import get_closes, get_highs, get_lows, get_volumes, atr_series_getLast, mean_last, calculate_ema, calculate_rsi_series

logger = logging.getLogger(__name__)


def _fmt_fail(code: str, lhs: float, op: str, rhs: float) -> str:
    return f"{code}({lhs:.4f}{op}{rhs:.4f})"


def analyze_expansion(
    symbol: str,
    candles_5m: List[Dict],
    candles_1m: List[Dict],
    adx_15m: float,
    cfg: Dict[str, Any],
) -> Optional[AlphaSignal]:
    if not cfg.get("ALPHA_EXPANSION_ENABLED", True):
        return None

    is_debug = cfg.get("ALPHA_DEBUG_LOOSEN", False)
    if is_debug:
        squeeze_ratio_threshold = cfg.get("ALPHA_DEBUG_SQUEEZE_ATR_RATIO", 0.95)
        expansion_range_mult = cfg.get("ALPHA_DEBUG_EXPANSION_RANGE_MULT", 1.30)
        rvol_mult = cfg.get("ALPHA_DEBUG_RVOL_MULT", 1.15)
    else:
        squeeze_ratio_threshold = cfg.get("ALPHA_SQUEEZE_ATR_RATIO", 0.80)
        expansion_range_mult = cfg.get("ALPHA_EXPANSION_RANGE_MULT", 1.80)
        rvol_mult = cfg.get("ALPHA_RVOL_MULT", 1.50)

    breakout_lookback = cfg.get("ALPHA_BREAKOUT_LOOKBACK", 20)
    entry_retracement = cfg.get("ALPHA_ENTRY_RETRACEMENT_EXPANSION", 0.25)

    if len(candles_5m) < breakout_lookback + 25:
        return None

    highs = get_highs(candles_5m)
    lows = get_lows(candles_5m)
    closes = get_closes(candles_5m)
    volumes = get_volumes(candles_5m)

    close_now = closes[-1]
    high_now = highs[-1]
    low_now = lows[-1]
    vol_now = volumes[-1]
    range_now = high_now - low_now

    atr_series = atr_series_getLast(candles_5m, period=14, lookback=20)
    if not atr_series:
        return None

    atr_5m = atr_series[-1]
    atr_squeeze = atr_series[-2] if len(atr_series) >= 2 else atr_5m
    atr_mean_20 = mean_last(atr_series, 20)
    if atr_mean_20 == 0:
        return None

    ranges = [(h - l) for h, l in zip(highs, lows)]
    range_mean_10 = mean_last(ranges[-11:-1], 10)
    if range_mean_10 == 0:
        range_mean_10 = range_now

    vol_mean_20 = mean_last(volumes[-21:-1], 20)
    if vol_mean_20 == 0:
        vol_mean_20 = 1.0

    threshold_hit = "PASS"
    fails = []

    squeeze_limit = squeeze_ratio_threshold * atr_mean_20
    if not (atr_squeeze < squeeze_limit):
        fails.append(_fmt_fail("FAIL_SQUEEZE", atr_squeeze, ">=", squeeze_limit))

    expansion_limit = expansion_range_mult * range_mean_10
    if not (range_now > expansion_limit):
        fails.append(_fmt_fail("FAIL_EXPANSION", range_now, "<=", expansion_limit))

    rvol_limit = rvol_mult * vol_mean_20
    if not (vol_now > rvol_limit):
        fails.append(_fmt_fail("FAIL_RVOL", vol_now, "<=", rvol_limit))

    if fails:
        threshold_hit = fails[0]
        logger.debug("[ALPHA_EXPANSION] %s %s", symbol, threshold_hit)
        return None

    prev_highs = highs[-(breakout_lookback + 1) : -1]
    prev_lows = lows[-(breakout_lookback + 1) : -1]
    if not prev_highs or not prev_lows:
        return None

    prev_high_max = max(prev_highs)
    prev_low_min = min(prev_lows)

    prev_highs_c1 = highs[-(breakout_lookback + 2) : -2] if len(highs) >= (breakout_lookback + 2) else prev_highs
    prev_lows_c1 = lows[-(breakout_lookback + 2) : -2] if len(lows) >= (breakout_lookback + 2) else prev_lows
    prev_high_max_c1 = max(prev_highs_c1)
    prev_low_min_c1 = min(prev_lows_c1)
    
    close_prev = closes[-2]
    open_now = candles_5m[-1].get("open", 0.0)

    def _is_momentum_bypass(c_open, c_close, c_high, c_low, c_vol, vol_sma, min_vol_mult=3.0, min_body_ratio=0.80):
        body = abs(c_close - c_open)
        rng = c_high - c_low
        if rng == 0: return False
        body_ratio = body / rng
        is_strong_body = body_ratio >= min_body_ratio
        is_high_vol = c_vol > (vol_sma * min_vol_mult)
        return is_strong_body and is_high_vol

    momentum_bypass = _is_momentum_bypass(open_now, close_now, high_now, low_now, vol_now, vol_mean_20)

    signal_type = None
    if close_now > prev_high_max:
        if momentum_bypass:
            signal_type = "LONG"
            threshold_hit = "PASS_MOMENTUM_BYPASS"
        else:
            threshold_hit = "FAIL_CONFIRMATION(Waiting for C2 or Momentum Burst)"
            logger.debug("[ALPHA_EXPANSION] %s %s", symbol, threshold_hit)
            return None
    elif close_prev > prev_high_max_c1 and close_now > prev_high_max_c1:
        signal_type = "LONG"
    elif close_now < prev_low_min:
        if momentum_bypass:
            signal_type = "SHORT"
            threshold_hit = "PASS_MOMENTUM_BYPASS"
        else:
            threshold_hit = "FAIL_CONFIRMATION(Waiting for C2 or Momentum Burst)"
            logger.debug("[ALPHA_EXPANSION] %s %s", symbol, threshold_hit)
            return None
    elif close_prev < prev_low_min_c1 and close_now < prev_low_min_c1:
        signal_type = "SHORT"
    else:
        threshold_hit = f"FAIL_BREAKOUT({close_now:.4f} not in breakout zone)"
        logger.debug("[ALPHA_EXPANSION] %s %s", symbol, threshold_hit)
        return None

    # --- SPRINT C: BTC CORRELATION FILTER ---
    # Si estamos operando una Altcoin, verificamos que la macro-tendencia de BTC 
    # (representada por el cruce del precio contra la EMA 50) apoye la dirección del breakout.
    # Evita comprar Altcoins cuando BTC está cayendo (Fakeouts).
    # Como `analyze_expansion` no recibe datos de BTC directamente, utilizamos el estado global 
    # insertado por el Contexto Global si está activo, o verificamos si el propio símbolo es BTC.
    
    if symbol != "BTCUSDT":
        # Se requiere acceso a la data global, pero al aislar esta función, lo asimilamos vía `cfg`.
        # El WorkerBot inyectará `GLOBAL_MACRO_BULL` y `GLOBAL_MACRO_BEAR` en cfg si el risk_engine está operando.
        macro_bull = cfg.get("GLOBAL_MACRO_BULL", True) # Por defecto True para no bloquear en dry-runs
        macro_bear = cfg.get("GLOBAL_MACRO_BEAR", False)
        
        if signal_type == "LONG" and macro_bear:
            logger.debug("[ALPHA_EXPANSION] %s FAIL_BTC_CORRELATION (BTC is Bearish, blocking LONG breakout)", symbol)
            return None
        elif signal_type == "SHORT" and macro_bull:
            logger.debug("[ALPHA_EXPANSION] %s FAIL_BTC_CORRELATION (BTC is Bullish, blocking SHORT breakout)", symbol)
            return None
    # ----------------------------------------
    
    # RSI EXHAUSTION FILTER & TREND ALIGNMENT
    rsi_14 = calculate_rsi_series(closes, period=14)
    rsi_now = rsi_14[-1]
    
    ema_50 = calculate_ema(closes, period=50)
    ema_50_now = ema_50[-1]

    if signal_type == "LONG":
        # Don't buy if already extremely overbought
        if rsi_now > 75.0:
            threshold_hit = _fmt_fail("FAIL_RSI_OVERBOUGHT", rsi_now, ">", 75.0)
            logger.debug("[ALPHA_EXPANSION] %s %s", symbol, threshold_hit)
            return None
        # Don't buy if we are completely below the EMA 50 (counter trend)
        if close_now < ema_50_now:
            threshold_hit = _fmt_fail("FAIL_EMA_TREND_DOWN", close_now, "<", ema_50_now)
            logger.debug("[ALPHA_EXPANSION] %s %s", symbol, threshold_hit)
            return None
    elif signal_type == "SHORT":
        if rsi_now < 25.0:
            threshold_hit = _fmt_fail("FAIL_RSI_OVERSOLD", rsi_now, "<", 25.0)
            logger.debug("[ALPHA_EXPANSION] %s %s", symbol, threshold_hit)
            return None
        if close_now > ema_50_now:
            threshold_hit = _fmt_fail("FAIL_EMA_TREND_UP", close_now, ">", ema_50_now)
            logger.debug("[ALPHA_EXPANSION] %s %s", symbol, threshold_hit)
            return None

    if signal_type == "LONG":
        entry_price = close_now - (entry_retracement * range_now)
    else:
        entry_price = close_now + (entry_retracement * range_now)

    sl_mult = cfg.get("ALPHA_SL_ATR_MULT_EXPANSION", 1.20)
    tp1_rr = cfg.get("ALPHA_TP1_RR_EXPANSION", 1.50)

    if signal_type == "LONG":
        sl_price = entry_price - (sl_mult * atr_5m)
    else:
        sl_price = entry_price + (sl_mult * atr_5m)

    risk = abs(entry_price - sl_price)
    if signal_type == "LONG":
        tp1_price = entry_price + (tp1_rr * risk)
    else:
        tp1_price = entry_price - (tp1_rr * risk)

    meta: AlphaSignalMeta = {
        "regime": "EXPANSION",
        "threshold_hit": threshold_hit,
        "reason": f"Squeeze+Exp+RVol+Breakout ({signal_type})",
        "atr_5m": atr_5m,
        "atr_mean_20": atr_mean_20,
        "squeeze_ratio": atr_squeeze / atr_mean_20 if atr_mean_20 else 0,
        "range_now": range_now,
        "range_mean_10": range_mean_10,
        "range_mult": range_now / range_mean_10 if range_mean_10 else 0,
        "vol_now": vol_now,
        "vol_mean_20": vol_mean_20,
        "rvol": vol_now / vol_mean_20 if vol_mean_20 else 0,
        "breakout_lookback": breakout_lookback,
        "sweep_lookback": 0,
        "adx_15m": adx_15m,
        "entry_retracement": entry_retracement,
        "sl_atr_mult": sl_mult,
        "tp1_rr": tp1_rr,
    }

    signal: AlphaSignal = {
        "ok": True,
        "symbol": symbol,
        "signal_type": f"ENTRY_{signal_type}",
        "mode": "DAY",
        "origin": "ALPHA_EXPANSION",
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
