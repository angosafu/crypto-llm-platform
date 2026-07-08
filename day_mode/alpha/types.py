from typing import TypedDict, Optional, Tuple, Dict, Any

class AlphaSignalMeta(TypedDict):
    regime: str
    threshold_hit: str
    reason: str
    atr_5m: float
    atr_mean_20: float
    squeeze_ratio: float
    range_now: float
    range_mean_10: float
    range_mult: float
    vol_now: float
    vol_mean_20: float
    rvol: float
    breakout_lookback: int
    sweep_lookback: int
    adx_15m: float
    entry_retracement: float
    sl_atr_mult: float
    tp1_rr: float

class AlphaSignal(TypedDict):
    ok: bool
    symbol: str
    signal_type: str  # "LONG" or "SHORT"
    mode: str         # "DAY"
    origin: str       # "ALPHA_EXPANSION" | "ALPHA_REVERSAL"
    exec_tf: str      # "1m"
    filter_tf: str    # "5m"
    adx_tf: str       # "15m"
    
    # Prices
    entry: float
    sl: float
    tp1: float
    tp2: float
    
    # Split execution
    split_enabled: bool
    split_ratios: Tuple[float, float]
    tp_mode: str
    
    # Metadata
    meta: AlphaSignalMeta
