from typing import List, Dict, Optional

def get_closes(candles: List[Dict]) -> List[float]:
    if not candles: return []
    return [c.get("close", 0.0) for c in candles]

def get_highs(candles: List[Dict]) -> List[float]:
    if not candles: return []
    return [c.get("high", 0.0) for c in candles]

def get_lows(candles: List[Dict]) -> List[float]:
    if not candles: return []
    return [c.get("low", 0.0) for c in candles]

def get_opens(candles: List[Dict]) -> List[float]:
    if not candles: return []
    return [c.get("open", 0.0) for c in candles]

def get_volumes(candles: List[Dict]) -> List[float]:
    if not candles: return []
    return [c.get("volume", 0.0) for c in candles]

def mean_last(data: List[float], n: int) -> float:
    if not data or n <= 0: return 0.0
    subset = data[-n:]
    if not subset: return 0.0
    return sum(subset) / len(subset)

def true_range(high: float, low: float, prev_close: float) -> float:
    return max(high - low, abs(high - prev_close), abs(low - prev_close))

def atr(candles: List[Dict], period: int = 14) -> float:
    """
    Wilder's Smoothing ATR implementation.
    """
    if not candles or len(candles) < period + 1:
        return 0.0
        
    highs = get_highs(candles)
    lows = get_lows(candles)
    closes = get_closes(candles)
    
    # Wilder's smoothing requires initialization with SMA of TR
    tr_series = []
    # First TR is High - Low as there is no prev close for index 0 (relative to list start)
    # But usually we compute TR from index 1.
    
    # Compute TR for the whole series starting from index 1
    for i in range(1, len(candles)):
        tr = true_range(highs[i], lows[i], closes[i-1])
        tr_series.append(tr)
        
    if len(tr_series) < period:
        return 0.0

    # First ATR is SMA of first 'period' TR values
    current_atr = sum(tr_series[:period]) / period
    
    # Apply smoothing for the rest
    for i in range(period, len(tr_series)):
        current_atr = (current_atr * (period - 1) + tr_series[i]) / period
        
    return current_atr

def atr_series_getLast(candles: List[Dict], period: int = 14, lookback: int = 20) -> List[float]:
    """
    Returns the last 'lookback' ATR values to compute mean ATR.
    Not strictly optimized but functional for 5m arrays (~500 items).
    """
    if len(candles) < period + lookback + 5:
        return []

    highs = get_highs(candles)
    lows = get_lows(candles)
    closes = get_closes(candles)
    
    tr_vals = []
    for i in range(1, len(candles)):
        tr_vals.append(true_range(highs[i], lows[i], closes[i-1]))
        
    if len(tr_vals) < period:
        return []
        
    atrs = []
    curr = sum(tr_vals[:period]) / period
    atrs.append(curr)
    
    for i in range(period, len(tr_vals)):
        curr = (curr * (period - 1) + tr_vals[i]) / period
        atrs.append(curr)
        
    # Return last 'lookback' values
    return atrs[-lookback:]

def calculate_ema(data: List[float], period: int = 50) -> List[float]:
    if not data or len(data) < period: return [0.0] * len(data)
    ema = []
    # Initial SMA
    sma = sum(data[:period]) / period
    for _ in range(period - 1):
        ema.append(0.0) # padding
    ema.append(sma)
    multiplier = 2 / (period + 1)
    for i in range(period, len(data)):
        val = (data[i] - ema[-1]) * multiplier + ema[-1]
        ema.append(val)
    return ema

def calculate_rsi_series(data: List[float], period: int = 14) -> List[float]:
    if not data or len(data) < period + 1: return [50.0] * len(data)
    rsi = [50.0] * period
    gains = []
    losses = []
    for i in range(1, period + 1):
        diff = data[i] - data[i - 1]
        gains.append(max(diff, 0))
        losses.append(max(-diff, 0))
    avg_gain = sum(gains) / period
    avg_loss = sum(losses) / period
    if avg_loss == 0:
        rsi.append(100.0)
    else:
        rs = avg_gain / avg_loss
        rsi.append(100 - (100 / (1 + rs)))
        
    for i in range(period + 1, len(data)):
        diff = data[i] - data[i - 1]
        gain = max(diff, 0)
        loss = max(-diff, 0)
        avg_gain = (avg_gain * (period - 1) + gain) / period
        avg_loss = (avg_loss * (period - 1) + loss) / period
        if avg_loss == 0:
            rsi.append(100.0)
        else:
            rs = avg_gain / avg_loss
            rsi.append(100 - (100 / (1 + rs)))
    return rsi
