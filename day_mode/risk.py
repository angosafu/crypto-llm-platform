
from typing import Tuple, Optional, Any, Dict
from backend.app.config import (
    DAY_CONFIG, BTC_DAY_CONFIG, DAY_TP_MODE,
    DAY_ADX_SPLIT_MIN, DAY_ADX_MIN_TRADE,
    DAY_SPLIT_STRONG, DAY_SPLIT_MID, DAY_SPLIT_WEAK
)

import logging
logger = logging.getLogger(__name__)

def get_config_for_symbol(symbol: str) -> Dict[str, Any]:
    if "BTC" in symbol.upper():
        return BTC_DAY_CONFIG
    return DAY_CONFIG 

def calculate_dynamic_sl_tp(
    entry_price: float, 
    side: str, 
    atr_5m: float, 
    symbol: str,
    adx_15m: float,
    rr_ratio_tp1: Optional[float] = None,
    rr_ratio_tp2: Optional[float] = None,
    cfg: Optional[Dict[str, Any]] = None
) -> Dict[str, Any]:
    """
    Calcula SL y TPs (TP1, TP2) basados en configuración y régimen ADX.
    Retorna: Dict with ok, sl, tp1, tp2, split_enabled, split_ratios
    """
    config = cfg if cfg is not None else get_config_for_symbol(symbol)
    
    # 1. Determine Regime & Split Logic (Step 2.3)
    split_enabled = False
    split_ratios = DAY_SPLIT_WEAK # Default (1.0, 0.0)
    tp_mode_effective = "TP1_ONLY"

    # MASTER SWITCH: Only allow split if Global Config permits it
    allow_split_globally = (DAY_TP_MODE == "TP1_PARTIAL_TP2")

    if allow_split_globally:
        if adx_15m >= DAY_ADX_SPLIT_MIN: # >= 30
            split_enabled = True
            split_ratios = DAY_SPLIT_STRONG
            tp_mode_effective = "TP1_PARTIAL_TP2"
        elif adx_15m >= DAY_ADX_MIN_TRADE: # 20-29
            # F6: Sliding TP en ADX medio para capturar runners sin sobreexposición.
            mid_split_enabled = bool(config.get("tp_mid_split_enabled", True))
            mid_ratio_a = float(config.get("tp_mid_split_ratio_a", DAY_SPLIT_MID[0]))
            mid_ratio_b = float(config.get("tp_mid_split_ratio_b", DAY_SPLIT_MID[1]))
            total_mid = mid_ratio_a + mid_ratio_b
            if mid_split_enabled and total_mid > 0 and mid_ratio_b > 0:
                split_enabled = True
                split_ratios = (mid_ratio_a / total_mid, mid_ratio_b / total_mid)
                tp_mode_effective = "TP1_PARTIAL_TP2_MID"
            else:
                split_enabled = False
                split_ratios = DAY_SPLIT_MID
                tp_mode_effective = "TP1_ONLY"
        else: # < 20
            split_enabled = False
            split_ratios = DAY_SPLIT_WEAK
            tp_mode_effective = "TP1_ONLY"
    else:
        # If Global Mode is TP1_ONLY, we NEVER split, regardless of ADX
        # LOGGING: Warn only if ADX would have triggered it
        if adx_15m >= DAY_ADX_SPLIT_MIN:
             logger.warning(f"[RISK] Split BLOCKED by Global DAY_TP_MODE={DAY_TP_MODE} (ADX={adx_15m} >= {DAY_ADX_SPLIT_MIN})")
        
        split_enabled = False
        split_ratios = DAY_SPLIT_WEAK # Or (1.0, 0.0)
        tp_mode_effective = "TP1_ONLY"

    # 2. Metrics
    # Use effective RR if provided (from Processor injection via Dynamic RR), else fallback to Config
    # Corrected config keys: rr_ratio_tp1, rr_ratio_tp2
    rr_tp1 = rr_ratio_tp1 if rr_ratio_tp1 is not None else float(config.get("rr_ratio_tp1", 1.4))
    rr_tp2 = rr_ratio_tp2 if rr_ratio_tp2 is not None else float(config.get("rr_ratio_tp2", 2.6))
    
    sl_buffer_base = float(config.get("sl_buffer_atr", 0.5))
    sl_buffer_effective = sl_buffer_base
    sl_buffer_mode = "static"
    # F6: scaling dinámico de SL buffer para regímenes de impulso fuerte.
    if bool(config.get("sl_buffer_dynamic_enabled", True)):
        adx_mid = float(config.get("sl_buffer_adx_mid", 30.0))
        adx_strong = float(config.get("sl_buffer_adx_strong", 35.0))
        mult_mid = float(config.get("sl_buffer_atr_mult_mid", 1.15))
        mult_strong = float(config.get("sl_buffer_atr_mult_strong", 1.35))
        mult_cap = float(config.get("sl_buffer_atr_mult_cap", 1.80))

        sl_mult = 1.0
        if adx_15m >= adx_strong:
            sl_mult = mult_strong
        elif adx_15m >= adx_mid:
            sl_mult = mult_mid
        sl_mult = max(1.0, min(sl_mult, mult_cap))
        sl_buffer_effective = sl_buffer_base * sl_mult
        sl_buffer_mode = "dynamic"

    sl_distance = atr_5m * sl_buffer_effective
    
    # NEW MINIMUM SL FLOOR (Dynamic)
    # Prevents DAY_MODE dynamic buffers from setting suicidal SLs.
    min_sl_distance_pct = float(config.get("min_sl_distance_pct", 0.015))
    min_sl_distance = entry_price * min_sl_distance_pct
    if sl_distance < min_sl_distance:
        sl_distance = min_sl_distance
        sl_buffer_mode += f"_clamped_{min_sl_distance_pct*100}pct"
    
    sl_price = 0.0
    tp1_price = 0.0
    tp2_price = 0.0
    
    if side == "LONG":
        sl_price = entry_price - sl_distance
        dist = abs(entry_price - sl_price)
        tp1_price = entry_price + (dist * rr_tp1)
        
        # Step 2.2: TP2 ALWAYS calculated if split enabled
        tp2_price = entry_price + (dist * rr_tp2)
            
    elif side == "SHORT":
        sl_price = entry_price + sl_distance
        dist = abs(sl_price - entry_price)
        tp1_price = entry_price - (dist * rr_tp1)
        
        tp2_price = entry_price - (dist * rr_tp2)

    # Validation
    # CRITICAL RULE (Option A): If TP_MODE is SPLIT (Effective), TP2 MUST be valid.
    # We verify against tp_mode_effective to ensure internal consistency.
    if split_enabled and tp_mode_effective == "TP1_PARTIAL_TP2":
        # Force TP2 distance if for some reason it's too close to TP1
        if rr_tp2 <= rr_tp1:
            rr_tp2 = rr_tp1 + 0.8
            dist = abs(entry_price - sl_price) # Recalculate dist based on SL
            if side == "LONG":
                tp2_price = entry_price + (dist * rr_tp2)
            else:
                tp2_price = entry_price - (dist * rr_tp2)

        # Do NOT set to 0 if equal (we prevented equality above)
        # Verify strict profitability
        is_safe = True
        if tp2_price is None or float(tp2_price) <= 0:
            is_safe = False
        elif side == "LONG" and tp2_price <= entry_price:
            is_safe = False
        elif side == "SHORT" and tp2_price >= entry_price:
            is_safe = False
            
        if not is_safe:
             # If strictly unsafe, we MUST fallback. 
             split_enabled = False
             split_ratios = (1.0, 0.0)
             tp_mode_effective = "TP1_ONLY"
             tp2_price = 0
    else:
        # Standard Cleanup for Single Mode
        # If not splitting, TP2 should be 0 (or ignored, but 0 is safer for DB/UI)
        tp2_price = 0 
        # Ensure consistency just in case
        if tp_mode_effective == "TP1_ONLY": 
            split_enabled = False
            split_ratios = (1.0, 0.0)
            
    return {
        "ok": True,
        "sl": _smart_round(sl_price),
        "tp1": _smart_round(tp1_price),
        "tp2": _smart_round(tp2_price),
        "split_enabled": split_enabled,
        "split_ratios": split_ratios,
        "tp_mode": tp_mode_effective,
        "meta_rr_tp1": rr_tp1,
        "meta_rr_tp2": rr_tp2 if split_enabled else 0.0,
        "meta_sl_buffer_atr_base": sl_buffer_base,
        "meta_sl_buffer_atr_effective": sl_buffer_effective,
        "meta_sl_buffer_mode": sl_buffer_mode,
    }

def _smart_round(val: Optional[float]) -> Optional[float]:
    if val is None: return None
    if val == 0: return 0
    abs_val = abs(val)
    if abs_val < 10: return round(val, 4)
    return round(val, 2)
