
from datetime import datetime
from typing import Dict, Any, List, Tuple
import logging
from backend.app.config import DAY_CONFIG
from backend.app.indicator_ssot import calculate_vwap_from_candles, resample_ohlcv_by_time
from backend.app.indicators import calculate_supertrend

logger = logging.getLogger(__name__)

BLOCK_HARD = "HARD"
BLOCK_SOFT = "SOFT"
VWAP_MODE_SHADOW = "SHADOW"
VWAP_MODE_LIVE = "LIVE"
VWAP_MODE_LEGACY = "LEGACY"


def _blocked(
    reason: str,
    reason_code: str,
    block_class: str = BLOCK_HARD,
    metrics: Dict[str, Any] | None = None,
) -> Dict[str, Any]:
    out: Dict[str, Any] = {
        "allowed": False,
        "reason": reason,
        "reason_code": reason_code,
        "block_class": block_class,
    }
    if isinstance(metrics, dict) and metrics:
        out["metrics"] = metrics
    return out

# --- INTERNAL CONSTANTS (SSOT) ---
EMA20_KEY = "ema_period"
EMA50_KEY = "ema_fast"
EMA200_KEY = "ema_macro"

EMA20_DEFAULT = 20
EMA50_DEFAULT = 50
EMA200_DEFAULT = 200

# --- CONFIG SELF-CHECK ---
if "ema_trend" in DAY_CONFIG:
    logger.warning("[FILTERS] DEPRECATED key 'ema_trend' found in DAY_CONFIG. It will be ignored in favor of 'ema_fast' (EMA50).")


def check_structure_gate(
    signal: str,
    candles_5m: List[Dict],
    config: Dict[str, Any] = DAY_CONFIG,
    atr_5m: float | None = None,
    adx_15m: float | None = None,
) -> Dict[str, Any]:
    """
    3. Gate direccional por estructura + EMA200 en M5.
    Opción A: Alineación EMA20 > EMA50 > EMA200 y Precio cerca de EMA20.
    """
    min_history_5m = max(60, int(config.get("min_history_5m", 200)))
    if not candles_5m or len(candles_5m) < min_history_5m:
        return _blocked(
            f"Insufficient 5m history ({len(candles_5m) if candles_5m else 0} < {min_history_5m})",
            "INSUFFICIENT_5M_HISTORY",
            BLOCK_HARD,
            metrics={"required_min_history_5m": min_history_5m},
        )
        
    closes_5m = [c['close'] for c in candles_5m]
    last_close = closes_5m[-1]
    
    # Calc EMAs
    ema20_series = _calculate_ema_series(closes_5m, config.get(EMA20_KEY, EMA20_DEFAULT))
    ema50_series = _calculate_ema_series(closes_5m, config.get(EMA50_KEY, EMA50_DEFAULT))
    ema200_series = _calculate_ema_series(closes_5m, config.get(EMA200_KEY, EMA200_DEFAULT))
    ema20 = ema20_series[-1] if ema20_series else None
    ema50 = ema50_series[-1] if ema50_series else None
    ema200 = ema200_series[-1] if ema200_series else None
    
    if not ema20 or not ema50 or not ema200:
        return _blocked("EMA Calc failed", "EMA_CALC_FAILED", BLOCK_HARD)

    # Slopes (M5): contexto de tendencia para overrides defensivos.
    ema50_prev = ema50_series[-2] if len(ema50_series) >= 2 and ema50_series[-2] else ema50
    ema200_prev = ema200_series[-2] if len(ema200_series) >= 2 and ema200_series[-2] else ema200
    ema50_slope_pct = ((ema50 - ema50_prev) / abs(ema50_prev)) if ema50_prev else 0.0
    ema200_slope_pct = ((ema200 - ema200_prev) / abs(ema200_prev)) if ema200_prev else 0.0

    # Config: override controlado para mismatch de EMA200 cuando el precio está "cerca".
    ema200_soft_override_enabled = bool(config.get("ema200_soft_override_enabled", True))
    ema200_soft_override_max_dist_pct = float(config.get("ema200_soft_override_max_dist_pct", 0.0025))
    ema200_soft_override_require_ema50_side = bool(config.get("ema200_soft_override_require_ema50_side", True))
    ema200_dist_pct = abs(last_close - ema200) / ema200 if ema200 else 1.0

    # 1. Macro Filter (Price vs EMA200)
    if signal == "ENTRY_LONG" and last_close < ema200:
        ema50_side_ok = (last_close > ema50) if ema200_soft_override_require_ema50_side else True
        if (
            ema200_soft_override_enabled
            and ema200_dist_pct <= ema200_soft_override_max_dist_pct
            and ema50_side_ok
        ):
            return _blocked(
                f"STRUCTURE_MISMATCH_EMA200_NEAR (Price < EMA200 by {ema200_dist_pct:.4f})",
                "STRUCTURE_MISMATCH_EMA200_NEAR",
                BLOCK_SOFT,
                metrics={
                    "ema200_dist_pct": ema200_dist_pct,
                    "ema200_soft_override_max_dist_pct": ema200_soft_override_max_dist_pct,
                    "ema50_side_ok": ema50_side_ok,
                    "ema50_slope_pct": ema50_slope_pct,
                    "ema200_slope_pct": ema200_slope_pct,
                    "ema20": ema20,
                    "ema50": ema50,
                    "ema200": ema200,
                    "last_close": last_close,
                },
            )
        return _blocked(
            "STRUCTURE_MISMATCH_EMA200 (Price < EMA200)",
            "STRUCTURE_MISMATCH_EMA200",
            BLOCK_HARD,
            metrics={
                "ema200_dist_pct": ema200_dist_pct,
                "ema200_soft_override_max_dist_pct": ema200_soft_override_max_dist_pct,
                "ema50_slope_pct": ema50_slope_pct,
                "ema200_slope_pct": ema200_slope_pct,
                "ema20": ema20,
                "ema50": ema50,
                "ema200": ema200,
                "last_close": last_close,
            },
        )
    if signal == "ENTRY_SHORT" and last_close > ema200:
        ema50_side_ok = (last_close < ema50) if ema200_soft_override_require_ema50_side else True
        if (
            ema200_soft_override_enabled
            and ema200_dist_pct <= ema200_soft_override_max_dist_pct
            and ema50_side_ok
        ):
            return _blocked(
                f"STRUCTURE_MISMATCH_EMA200_NEAR (Price > EMA200 by {ema200_dist_pct:.4f})",
                "STRUCTURE_MISMATCH_EMA200_NEAR",
                BLOCK_SOFT,
                metrics={
                    "ema200_dist_pct": ema200_dist_pct,
                    "ema200_soft_override_max_dist_pct": ema200_soft_override_max_dist_pct,
                    "ema50_side_ok": ema50_side_ok,
                    "ema50_slope_pct": ema50_slope_pct,
                    "ema200_slope_pct": ema200_slope_pct,
                    "ema20": ema20,
                    "ema50": ema50,
                    "ema200": ema200,
                    "last_close": last_close,
                },
            )
        return _blocked(
            "STRUCTURE_MISMATCH_EMA200 (Price > EMA200)",
            "STRUCTURE_MISMATCH_EMA200",
            BLOCK_HARD,
            metrics={
                "ema200_dist_pct": ema200_dist_pct,
                "ema200_soft_override_max_dist_pct": ema200_soft_override_max_dist_pct,
                "ema50_slope_pct": ema50_slope_pct,
                "ema200_slope_pct": ema200_slope_pct,
                "ema20": ema20,
                "ema50": ema50,
                "ema200": ema200,
                "last_close": last_close,
            },
        )

    # 2. Perfect Alignment (20 > 50 > 200) con relajación opcional
    relax_enabled = bool(config.get("alignment_relax_enabled", False))
    relax_max_dist = float(config.get("alignment_relax_max_dist_pct", 0.0))
    relax_long_slope50 = float(config.get("alignment_relax_ema50_slope_min_long", 0.0))
    relax_long_slope200 = float(config.get("alignment_relax_ema200_slope_min_long", -0.0001))
    relax_short_slope50 = float(config.get("alignment_relax_ema50_slope_max_short", 0.0))
    relax_short_slope200 = float(config.get("alignment_relax_ema200_slope_max_short", 0.0001))
    # Refuerzo: si la macro es alcista (precio > EMA200) y la señal es SHORT, no relajar alineación
    macro_bull = last_close > ema200

    if signal == "ENTRY_LONG":
        aligned = ema50 > ema200
        relaxed_ok = (
            relax_enabled
            and last_close >= ema200
            and (ema200_dist_pct <= relax_max_dist if relax_max_dist > 0 else True)
            and ema50_slope_pct >= relax_long_slope50
            and ema200_slope_pct >= relax_long_slope200
        )
        if not (aligned or relaxed_ok):
            return _blocked(
                "ALIGNMENT_MISMATCH_EMAS (EMA50 < EMA200)",
                "ALIGNMENT_MISMATCH_EMAS",
                BLOCK_HARD,
                metrics={
                    "ema50_slope_pct": ema50_slope_pct,
                    "ema200_slope_pct": ema200_slope_pct,
                    "ema20": ema20,
                    "ema50": ema50,
                    "ema200": ema200,
                    "last_close": last_close,
                    "relax_enabled": relax_enabled,
                    "ema200_dist_pct": ema200_dist_pct,
                },
            )
    elif signal == "ENTRY_SHORT":
        aligned = ema50 < ema200
        relaxed_ok = (
            relax_enabled
            and (not macro_bull)  # no relajar shorts si macro alcista
            and last_close <= ema200
            and (ema200_dist_pct <= relax_max_dist if relax_max_dist > 0 else True)
            and ema50_slope_pct <= relax_short_slope50
            and ema200_slope_pct <= relax_short_slope200
        )
        if not (aligned or relaxed_ok):
            return _blocked(
                "ALIGNMENT_MISMATCH_EMAS (EMA50 > EMA200)",
                "ALIGNMENT_MISMATCH_EMAS",
                BLOCK_HARD,
                metrics={
                    "ema50_slope_pct": ema50_slope_pct,
                    "ema200_slope_pct": ema200_slope_pct,
                    "ema20": ema20,
                    "ema50": ema50,
                    "ema200": ema200,
                    "last_close": last_close,
                    "relax_enabled": relax_enabled,
                    "ema200_dist_pct": ema200_dist_pct,
                },
            )

    # 3. SuperTrend Regime Filter
    st_period = int(config.get("supertrend_period", 10))
    st_mult = float(config.get("supertrend_multiplier", 3.0))
    highs_5m = [c['high'] for c in candles_5m]
    lows_5m = [c['low'] for c in candles_5m]
    st_series, st_dir = calculate_supertrend(highs_5m, lows_5m, closes_5m, st_period, st_mult)
    
    if st_dir and len(st_dir) > 0:
        current_st_dir = st_dir[-1]
        if current_st_dir is not None:
            if signal == "ENTRY_LONG" and current_st_dir != 1:
                return _blocked(
                    f"SuperTrend Block (Short Regime)",
                    "SUPERTREND_REGIME_FAIL",
                    BLOCK_HARD,
                    metrics={"st_dir": current_st_dir, "st_value": st_series[-1] if st_series else 0, "last_close": last_close}
                )
            if signal == "ENTRY_SHORT" and current_st_dir != -1:
                return _blocked(
                    f"SuperTrend Block (Long Regime)",
                    "SUPERTREND_REGIME_FAIL",
                    BLOCK_HARD,
                    metrics={"st_dir": current_st_dir, "st_value": st_series[-1] if st_series else 0, "last_close": last_close}
                )
                
    # 4. Pullback Trigger (Price near EMA20)
    dist_20_pct = abs(last_close - ema20) / last_close
    max_dist, base_dist, adx_mult, atr_floor = _compute_dynamic_pullback_limit(
        last_close=last_close,
        base_dist=float(config.get("day_ema20_pullback_pct", 0.0015)),
        atr_5m=atr_5m,
        adx_15m=adx_15m,
        config=config,
    )

    # Relajación controlada para tendencias graduales con slope favorable.
    # Evita sobre-bloqueo cuando ADX aún no refleja una continuidad limpia.
    trend_relax_applied = False
    trend_relax_mult = 1.0
    if bool(config.get("day_pullback_trend_slope_relax_enabled", False)):
        trend_ok = False
        if signal == "ENTRY_LONG":
            ema50_slope_min = float(config.get("day_pullback_trend_slope_min_ema50_long", 0.0))
            ema200_slope_min = float(config.get("day_pullback_trend_slope_min_ema200_long", 0.0))
            trend_ok = (
                ema50 >= ema200
                and ema50_slope_pct >= ema50_slope_min
                and ema200_slope_pct >= ema200_slope_min
            )
        else:
            ema50_slope_max = float(config.get("day_pullback_trend_slope_max_ema50_short", 0.0))
            ema200_slope_max = float(config.get("day_pullback_trend_slope_max_ema200_short", 0.0))
            trend_ok = (
                ema50 <= ema200
                and ema50_slope_pct <= ema50_slope_max
                and ema200_slope_pct <= ema200_slope_max
            )

        if trend_ok:
            trend_relax_mult = max(
                1.0,
                float(config.get("day_pullback_trend_slope_relax_mult", 1.20)),
            )
            trend_cap_mult = float(
                config.get(
                    "day_pullback_trend_slope_cap_mult",
                    config.get("day_pullback_cap_mult", 3.0),
                )
            )
            max_dist = min(max_dist * trend_relax_mult, base_dist * trend_cap_mult)
            trend_relax_applied = True
    
    if dist_20_pct > max_dist:
         return _blocked(
             f"PULLBACK_TOO_FAR: {dist_20_pct:.4f} > {max_dist:.4f}",
             "PULLBACK_TOO_FAR",
             BLOCK_SOFT,
             metrics={
                 "pullback_dist_pct": dist_20_pct,
                 "pullback_limit_pct": max_dist,
                 "pullback_base_pct": base_dist,
                 "pullback_adx_mult": adx_mult,
                 "pullback_atr_floor_pct": atr_floor,
                 "pullback_trend_relax_applied": trend_relax_applied,
                 "pullback_trend_relax_mult": trend_relax_mult,
                 "ema50_slope_pct": ema50_slope_pct,
                 "ema200_slope_pct": ema200_slope_pct,
                 "ema20": ema20,
                 "ema50": ema50,
                 "ema200": ema200,
                 "last_close": last_close,
             },
         )

    return {
        "allowed": True,
        "reason": "Structure & Alignment OK",
        "reason_code": "STRUCTURE_OK",
        "block_class": None,
        "metrics": {
            "pullback_dist_pct": dist_20_pct,
            "pullback_limit_pct": max_dist,
            "pullback_trend_relax_applied": trend_relax_applied,
            "pullback_trend_relax_mult": trend_relax_mult,
            "ema50_slope_pct": ema50_slope_pct,
            "ema200_slope_pct": ema200_slope_pct,
            "ema20": ema20,
            "ema50": ema50,
            "ema200": ema200,
            "last_close": last_close,
        },
    }

def check_trend_quality(candles_5m: List[Dict], atr_5m: float, config: Dict[str, Any] = DAY_CONFIG) -> Dict[str, Any]:
    """
    6. FILTRO DE CALIDAD DE TENDENCIA (Squeeze + Slope + Whipsaw)
    """
    if not candles_5m or len(candles_5m) < 200:
        return {"allowed": True, "reason": "Skipped (Data)", "reason_code": "QUALITY_SKIPPED_DATA", "block_class": None}
    
    closes = [c['close'] for c in candles_5m]
    price = closes[-1]
    
    # 1. Calc Indicators
    ema50_series = _calculate_ema_series(closes, config.get(EMA50_KEY, EMA50_DEFAULT))
    ema200_series = _calculate_ema_series(closes, config.get(EMA200_KEY, EMA200_DEFAULT))
    
    if not ema50_series[-1] or not ema200_series[-1]:
        return {"allowed": True, "reason": "Skipped (Calc)", "reason_code": "QUALITY_SKIPPED_CALC", "block_class": None}
    
    ema50 = ema50_series[-1]
    ema200 = ema200_series[-1]
    
    # --- 1) Squeeze Protection (Price % based) ---
    dist_pct = abs(ema50 - ema200) / price
    min_squeeze = config.get("day_squeeze_min_pct", 0.0008) 
    
    is_squeezed = dist_pct < min_squeeze
    
    # --- 2) Pendiente (Slope) ---
    # Fallback global para preservar compatibilidad si faltan claves en cfg por símbolo.
    from backend.app.config import DAY_CHOP_CONFIG
    
    ema200_now = ema200_series[-1]
    # Look back 5 candles or 2 if short history
    ema200_prev = ema200_series[-5] if len(ema200_series) >= 6 else ema200_series[-2]
    
    slope = abs(ema200_now - ema200_prev) / ema200_now
    min_slope = float(config.get("ema200_slope_min_pct", DAY_CHOP_CONFIG.get("ema200_slope_min_pct", 0.00015)))
    is_flat = slope < min_slope
    
    # --- 3) Whipsaw (Cruces) ---
    lookback = int(config.get("ema200_crosses_lookback", DAY_CHOP_CONFIG.get("ema200_crosses_lookback", 30)))
    max_crosses = int(config.get("ema200_crosses_max", DAY_CHOP_CONFIG.get("ema200_crosses_max", 6)))
    
    cross_count = 0
    start_idx = max(0, len(closes) - lookback)
    subset_closes = closes[start_idx:]
    subset_ema = ema200_series[start_idx:]
    
    for i in range(1, len(subset_closes)):
        prev_p, curr_p = subset_closes[i-1], subset_closes[i]
        prev_e, curr_e = subset_ema[i-1], subset_ema[i]
        if prev_e is None or curr_e is None: continue
        
        # Check cross
        if (prev_p - prev_e) * (curr_p - curr_e) < 0:
            cross_count += 1
            
    is_choppy = cross_count > max_crosses
    
    # --- 4) BB Width Check (New) ---
    # Simple calc: SMA20 +/- 2*StdDev
    # We already have ema20 available? No, ema20 not calc here.
    # Calculate local stddev of last 20 closes
    import statistics
    if len(closes) >= 20:
        last_20 = closes[-20:]
        std_dev = statistics.stdev(last_20)
        # BB Width = (Upper - Lower) / Mid = (4 * StdDev) / SMA20? Approx price
        # Width = 4 * StdDev / Price is close enough
        bb_width = (4 * std_dev) / price
        min_width_static = float(config.get("bb_width_min", DAY_CHOP_CONFIG.get("bb_width_min", 0.012)))
        min_width = min_width_static
        min_width_mode = "static"
        min_width_dynamic = None

        # F6: umbral BB dinámico por volatilidad para evitar sobre-bloqueo en majors
        # y sub-bloqueo en activos de beta alta.
        if bool(config.get("quality_dynamic_bb_width_enabled", True)) and atr_5m and atr_5m > 0 and price > 0:
            atr_ratio = float(atr_5m) / float(price)
            dyn_mult = float(config.get("quality_bb_width_atr_mult", 2.2))
            dyn_floor = float(config.get("quality_bb_width_min_floor", 0.0025))
            dyn_cap = float(config.get("quality_bb_width_min_cap", 0.0200))
            min_width_dynamic = _clamp(atr_ratio * dyn_mult, dyn_floor, dyn_cap)
            blend = _clamp(float(config.get("quality_bb_width_dynamic_blend", 1.0)), 0.0, 1.0)
            min_width = ((1.0 - blend) * min_width_static) + (blend * min_width_dynamic)
            min_width_mode = "dynamic"

        is_compressed = bb_width < min_width
    else:
        is_compressed = False # Not enough data
        min_width_static = None
        min_width = None
        min_width_mode = "na"
        min_width_dynamic = None
    
    failure_reasons = []
    if is_squeezed: failure_reasons.append(f"SQUEEZE_EMA_DIST ({dist_pct:.5f} < {min_squeeze})")
    if is_flat: failure_reasons.append(f"CHOP_FLAT_EMA200 ({slope:.6f} < {min_slope})")
    if is_choppy: failure_reasons.append(f"CHOP_CROSSES ({cross_count} > {max_crosses})")
    if is_compressed: failure_reasons.append(f"CHOP_BB_WIDTH ({bb_width:.4f} < {min_width})")
    
    if failure_reasons:
        return _blocked(
            f"Trend Quality Block: {', '.join(failure_reasons)}",
            "TREND_QUALITY_BLOCK",
            BLOCK_SOFT,
            metrics={
                "dist_pct": dist_pct,
                "min_squeeze": min_squeeze,
                "slope": slope,
                "min_slope": min_slope,
                "cross_count": cross_count,
                "max_crosses": max_crosses,
                "bb_width": bb_width if 'bb_width' in locals() else None,
                "min_width": min_width if 'min_width' in locals() else None,
                "min_width_static": min_width_static if 'min_width_static' in locals() else None,
                "min_width_dynamic": min_width_dynamic if 'min_width_dynamic' in locals() else None,
                "min_width_mode": min_width_mode if 'min_width_mode' in locals() else None,
            },
        )
        
    return {"allowed": True, "reason": "Quality OK", "reason_code": "QUALITY_OK", "block_class": None}

def check_timing_filters(signal: str, candles_1m: List[Dict], atr_5m: float, config: Dict[str, Any] = DAY_CONFIG) -> Dict[str, Any]:
    """
    8. FILTROS DE TIMING EN M1
    """
    if not candles_1m:
        return _blocked("No Data", "TIMING_NO_DATA", BLOCK_HARD)
    
    trigger = candles_1m[-1]
    price = trigger['close']
    
    # NEW: Filtro RVOL (Volume Expansion) en la vela gatillo para filtrar falsos rechazos (mechas sin liquidez)
    rvol_min = float(config.get("day_trigger_rvol_min", 1.5))
    if len(candles_1m) > 20 and rvol_min > 0:
        vol_now = float(trigger.get('volume', 0.0))
        vols = [float(c.get('volume', 0.0)) for c in candles_1m[-21:-1]]
        vol_sma = sum(vols) / len(vols) if vols else 1.0
        if vol_sma == 0: vol_sma = 1.0
        rvol = vol_now / vol_sma
        if rvol < rvol_min:
            return _blocked(
                f"Low Trigger RVOL: {rvol:.2f} < {rvol_min}",
                "TIMING_RVOL_LOW",
                BLOCK_SOFT,
                metrics={"rvol": rvol, "rvol_min": rvol_min, "vol_now": vol_now, "vol_sma": vol_sma},
            )
    
    # 8.1 Anti-Climax (ATR Ratio)
    rnge = trigger['high'] - trigger['low']
    climax_mult = config.get("climax_atr_mult", 1.5)
    min_range_atr = config.get("min_trigger_range_atr", 0.10)

    if rnge > (atr_5m * climax_mult):
        return _blocked(
            f"Anti-Climax: Range {rnge:.2f} > {climax_mult}xATR",
            "TIMING_ANTI_CLIMAX",
            BLOCK_SOFT,
            metrics={"range": rnge, "climax_mult": climax_mult, "atr_5m": atr_5m},
        )
    
    if rnge < (atr_5m * min_range_atr):
        return _blocked(
            f"Null Candle: Range {rnge:.2f} < {min_range_atr}xATR",
            "TIMING_NULL_CANDLE",
            BLOCK_SOFT,
            metrics={"range": rnge, "min_range_atr": min_range_atr, "atr_5m": atr_5m},
        )
        
    # 8.2 & 8.3 VWAP/EMA Hold
    closes = [c['close'] for c in candles_1m]
    timing_shadow_event = None
    timing_metrics: Dict[str, Any] = {}
    
    if config.get("use_vwap_hold", True):
        legacy_window = max(10, int(config.get("vwap_legacy_window_1m", 50)))
        dual_vwap_enabled = bool(config.get("dual_vwap_enabled", True))
        dual_vwap_mode = str(config.get("dual_vwap_mode", VWAP_MODE_SHADOW)).upper().strip()
        # Compatibilidad controlada: fallback legacy se mantiene opcional y OFF por defecto.
        # Objetivo: evitar solapamientos/conflictos entre dual VWAP y hold legacy.
        dual_legacy_fallback_enabled = bool(config.get("dual_vwap_legacy_fallback_enabled", False))
        primary_tol = max(0.0, float(config.get("vwap_primary_tolerance_pct", 0.0)))
        secondary_tol = max(0.0, float(config.get("vwap_secondary_tolerance_pct", 0.0)))
        primary_slope_confirm_enabled = bool(config.get("vwap_primary_slope_confirm_enabled", True))
        primary_slope_lookback = max(1, int(config.get("vwap_primary_slope_lookback", 5)))
        primary_slope_min_long = float(config.get("vwap_primary_slope_min_long", 0.0))
        primary_slope_max_short = float(config.get("vwap_primary_slope_max_short", 0.0))
        primary_enforce_slope_on_entry = bool(config.get("vwap_primary_enforce_slope_on_entry", False))
        secondary_allow_on_primary_slope = bool(config.get("vwap_secondary_allow_on_primary_slope", True))
        secondary_tol_default = secondary_tol
        secondary_tol_mode = "static"
        secondary_tol_dynamic_meta: Dict[str, Any] = {}
        if bool(config.get("vol_model_enabled", False)) and bool(config.get("vol_model_dynamic_vwap_tolerance_enabled", False)):
            secondary_tol, secondary_tol_mode, secondary_tol_dynamic_meta = _resolve_dynamic_vwap_secondary_tolerance(
                atr_5m=atr_5m,
                reference_price=price,
                config=config,
                fallback_tol=secondary_tol,
            )
        secondary_block_class = str(config.get("vwap_secondary_block_class", BLOCK_SOFT)).upper()
        if secondary_block_class not in (BLOCK_HARD, BLOCK_SOFT):
            secondary_block_class = BLOCK_SOFT

        if (not dual_vwap_enabled) or dual_vwap_mode == VWAP_MODE_LEGACY:
            vwap = _calculate_vwap_simple(candles_1m[-legacy_window:])
            timing_metrics = {"price": price, "vwap": vwap, "vwap_mode": VWAP_MODE_LEGACY}
            if signal == "ENTRY_LONG" and price < vwap:
                 return _blocked(
                     f"Timing Block: Price {price} < VWAP {vwap:.2f}",
                     "TIMING_VWAP_HOLD_FAIL",
                     BLOCK_SOFT,
                     metrics=timing_metrics,
                 )
            if signal == "ENTRY_SHORT" and price > vwap:
                 return _blocked(
                     f"Timing Block: Price {price} > VWAP {vwap:.2f}",
                     "TIMING_VWAP_HOLD_FAIL",
                     BLOCK_SOFT,
                     metrics=timing_metrics,
                 )
        else:
            vwap_session_series = calculate_vwap_from_candles(candles_1m, reset_daily_utc=True)
            vwap_session = _last_valid_value(vwap_session_series)
            _, vwap_primary_slope_pct = _compute_primary_vwap_slope(
                vwap_series=vwap_session_series,
                lookback=primary_slope_lookback,
            )
            primary_slope_ok = True
            if primary_slope_confirm_enabled:
                if vwap_primary_slope_pct is None:
                    primary_slope_ok = False
                elif signal == "ENTRY_LONG":
                    primary_slope_ok = vwap_primary_slope_pct >= primary_slope_min_long
                else:
                    primary_slope_ok = vwap_primary_slope_pct <= primary_slope_max_short

            sec_tf = max(1, int(config.get("vwap_secondary_tf_minutes", 5)))
            sec_window = max(2, int(config.get("vwap_secondary_window", 24)))
            vwap_secondary, sec_source_count, sec_window_used = _calculate_vwap_secondary_rolling(
                candles_1m=candles_1m,
                tf_minutes=sec_tf,
                window=sec_window,
            )

            # Si no hay datos válidos en dual VWAP:
            # - default: bloquear (sin mezclar con legacy).
            # - opcional: fallback legacy si dual_vwap_legacy_fallback_enabled=True.
            if vwap_session <= 0 or vwap_secondary <= 0:
                timing_metrics = {
                    "price": price,
                    "vwap_mode": dual_vwap_mode,
                    "vwap_legacy_fallback_enabled": dual_legacy_fallback_enabled,
                    "vwap_session": vwap_session,
                    "vwap_secondary": vwap_secondary,
                    "vwap_secondary_tf_minutes": sec_tf,
                    "vwap_secondary_window": sec_window,
                }
                if dual_legacy_fallback_enabled:
                    vwap = _calculate_vwap_simple(candles_1m[-legacy_window:])
                    timing_metrics["vwap"] = vwap
                    timing_metrics["vwap_mode"] = "DUAL_FALLBACK_LEGACY"
                    if signal == "ENTRY_LONG" and price < vwap:
                        return _blocked(
                            f"Timing Block: Price {price} < VWAP {vwap:.2f}",
                            "TIMING_VWAP_HOLD_FAIL",
                            BLOCK_SOFT,
                            metrics=timing_metrics,
                        )
                    if signal == "ENTRY_SHORT" and price > vwap:
                        return _blocked(
                            f"Timing Block: Price {price} > VWAP {vwap:.2f}",
                            "TIMING_VWAP_HOLD_FAIL",
                            BLOCK_SOFT,
                            metrics=timing_metrics,
                        )
                else:
                    return _blocked(
                        "Timing Block: Invalid dual VWAP data",
                        "TIMING_VWAP_DATA_INVALID",
                        BLOCK_HARD,
                        metrics=timing_metrics,
                    )
            else:
                if signal == "ENTRY_LONG":
                    primary_ok = price >= (vwap_session * (1.0 - primary_tol))
                    secondary_ok = price >= (vwap_secondary * (1.0 - secondary_tol))
                else:
                    primary_ok = price <= (vwap_session * (1.0 + primary_tol))
                    secondary_ok = price <= (vwap_secondary * (1.0 + secondary_tol))

                timing_metrics = {
                    "price": price,
                    "vwap_mode": dual_vwap_mode,
                    "vwap_session": vwap_session,
                    "vwap_secondary": vwap_secondary,
                    "vwap_secondary_tf_minutes": sec_tf,
                    "vwap_secondary_window": sec_window_used,
                    "vwap_secondary_source_count": sec_source_count,
                    "vwap_primary_tolerance_pct": primary_tol,
                    "vwap_secondary_tolerance_pct": secondary_tol,
                    "vwap_secondary_tolerance_default_pct": secondary_tol_default,
                    "vwap_secondary_tolerance_mode": secondary_tol_mode,
                    "primary_ok": primary_ok,
                    "secondary_ok": secondary_ok,
                    "vwap_primary_slope_confirm_enabled": primary_slope_confirm_enabled,
                    "vwap_primary_slope_lookback": primary_slope_lookback,
                    "vwap_primary_slope_pct": vwap_primary_slope_pct,
                    "vwap_primary_slope_ok": primary_slope_ok,
                }
                if secondary_tol_dynamic_meta:
                    timing_metrics["vwap_secondary_tolerance_dynamic"] = secondary_tol_dynamic_meta

                if not primary_ok:
                    cmp_op = "<" if signal == "ENTRY_LONG" else ">"
                    return _blocked(
                        f"Timing Block: Price {price} {cmp_op} VWAP_SESSION {vwap_session:.2f}",
                        "TIMING_VWAP_SESSION_FAIL",
                        BLOCK_HARD,
                        metrics=timing_metrics,
                    )

                if primary_enforce_slope_on_entry and (not primary_slope_ok):
                    cmp_txt = ">= " if signal == "ENTRY_LONG" else "<= "
                    threshold_txt = (
                        f"{primary_slope_min_long:.6f}"
                        if signal == "ENTRY_LONG"
                        else f"{primary_slope_max_short:.6f}"
                    )
                    return _blocked(
                        (
                            f"Timing Block: VWAP primary slope {vwap_primary_slope_pct} "
                            f"not {cmp_txt}{threshold_txt}"
                        ),
                        "TIMING_VWAP_PRIMARY_SLOPE_FAIL",
                        BLOCK_SOFT,
                        metrics=timing_metrics,
                    )

                if not secondary_ok:
                    cmp_op = "<" if signal == "ENTRY_LONG" else ">"
                    if secondary_allow_on_primary_slope and primary_slope_ok:
                        timing_shadow_event = {
                            "reason": (
                                f"Timing Override: Secondary VWAP divergence con slope primario favorable "
                                f"(Price {price} {cmp_op} VWAP_SECONDARY {vwap_secondary:.2f})"
                            ),
                            "reason_code": "TIMING_VWAP_SECONDARY_SLOPE_OVERRIDE",
                            "block_class": BLOCK_SOFT,
                            "metrics": timing_metrics,
                        }
                    else:
                        if dual_vwap_mode == VWAP_MODE_SHADOW:
                            timing_shadow_event = {
                                "reason": f"Timing Shadow: Price {price} {cmp_op} VWAP_SECONDARY {vwap_secondary:.2f}",
                                "reason_code": "TIMING_VWAP_SECONDARY_DIVERGENCE_SHADOW",
                                "block_class": secondary_block_class,
                                "metrics": timing_metrics,
                            }
                        else:
                            return _blocked(
                                f"Timing Block: Price {price} {cmp_op} VWAP_SECONDARY {vwap_secondary:.2f}",
                                "TIMING_VWAP_SECONDARY_DIVERGENCE",
                                secondary_block_class,
                                metrics=timing_metrics,
                            )
             
    if config.get("use_ema_hold", True):
        ema_period = config.get(EMA20_KEY, EMA20_DEFAULT)
        ema_series = _calculate_ema_series(closes, ema_period)
        ema_val = ema_series[-1]
        
        if ema_val:
            if signal == "ENTRY_LONG" and price < ema_val:
                 return _blocked(
                     f"Timing Block: Price {price} < EMA{ema_period} {ema_val:.2f}",
                     "TIMING_EMA_HOLD_FAIL",
                     BLOCK_SOFT,
                     metrics={"price": price, "ema": ema_val, "ema_period": ema_period},
                 )
            if signal == "ENTRY_SHORT" and price > ema_val:
                 return _blocked(
                     f"Timing Block: Price {price} > EMA{ema_period} {ema_val:.2f}",
                     "TIMING_EMA_HOLD_FAIL",
                     BLOCK_SOFT,
                     metrics={"price": price, "ema": ema_val, "ema_period": ema_period},
                 )

    # 8.4 Impulse Candle Count
    count = 0
    is_green = trigger['close'] > trigger['open']
    
    for i in range(len(candles_1m)-1, -1, -1):
        c = candles_1m[i]
        c_green = c['close'] > c['open']
        if c_green == is_green: count += 1
        else: break
        
    max_impulse = config.get("max_impulse_candles", 3)
    if count > max_impulse:
        return _blocked(
            f"Impulse Exhaustion: {count} consecutive candles",
            "TIMING_IMPULSE_EXHAUSTION",
            BLOCK_SOFT,
            metrics={"count": count, "max_impulse": max_impulse},
        )
        
    out: Dict[str, Any] = {"allowed": True, "reason": "Timing OK", "reason_code": "TIMING_OK", "block_class": None}
    if timing_metrics:
        out["metrics"] = timing_metrics
    if timing_shadow_event:
        out["shadow_event"] = timing_shadow_event
    return out

# --- HELPERS ---

def _calculate_ema(values: List[float], period: int) -> float:
    s = _calculate_ema_series(values, period)
    return s[-1] if s else 0.0

def _calculate_ema_series(values: List[float], period: int) -> List[float]:
    if len(values) < period: return [None]*len(values)
    alpha = 2 / (period + 1)
    sma = sum(values[:period]) / period
    ema = [None]*(period-1) + [sma]
    
    for val in values[period:]:
        last = ema[-1]
        ema.append((val * alpha) + (last * (1 - alpha)))
    return ema

def _calculate_vwap_simple(candles: List[Dict]) -> float:
    if not candles:
        return 0.0
    series = calculate_vwap_from_candles(candles, reset_daily_utc=True)
    for value in reversed(series):
        if value is not None:
            return float(value)
    return 0.0


def _last_valid_value(series: List[Any]) -> float:
    for value in reversed(series or []):
        if value is not None:
            try:
                return float(value)
            except Exception:
                continue
    return 0.0


def _compute_primary_vwap_slope(
    vwap_series: List[Any],
    lookback: int,
) -> Tuple[float | None, float | None]:
    current = _last_valid_value(vwap_series)
    if current <= 0:
        return None, None
    lb = max(1, int(lookback or 1))
    idx = len(vwap_series) - 1 - lb
    if idx < 0:
        return current, None
    prev = None
    while idx >= 0:
        cand = vwap_series[idx]
        if cand is not None:
            try:
                prev = float(cand)
            except Exception:
                prev = None
            break
        idx -= 1
    if not prev or prev <= 0:
        return current, None
    slope_pct = (current - prev) / abs(prev)
    return current, slope_pct


def _calculate_vwap_secondary_rolling(
    candles_1m: List[Dict],
    tf_minutes: int,
    window: int,
) -> Tuple[float, int, int]:
    """
    VWAP secundario de timing:
    - Resample a TF (por defecto 5m) con velas completas.
    - VWAP rolling sobre últimas N velas del TF (por defecto 24).
    """
    if not candles_1m:
        return 0.0, 0, 0

    tf = max(1, int(tf_minutes or 1))
    wnd = max(2, int(window or 24))

    has_timestamp = bool(
        candles_1m
        and isinstance(candles_1m[-1].get("timestamp"), datetime)
        and isinstance(candles_1m[0].get("timestamp"), datetime)
    )
    if has_timestamp and tf > 1:
        sampled = resample_ohlcv_by_time(candles_1m, minutes=tf, complete_only=True)
    elif tf == 1:
        sampled = candles_1m
    else:
        sampled = []

    # Fallback defensivo si no hay timestamp usable o no hay suficientes buckets.
    if not sampled:
        approx_window = max(20, tf * wnd)
        sampled = candles_1m[-approx_window:]

    window_candles = sampled[-wnd:]
    series = calculate_vwap_from_candles(window_candles, reset_daily_utc=False)
    for value in reversed(series):
        if value is not None:
            return float(value), len(sampled), len(window_candles)
    return 0.0, len(sampled), len(window_candles)


def _compute_dynamic_pullback_limit(
    last_close: float,
    base_dist: float,
    atr_5m: float | None,
    adx_15m: float | None,
    config: Dict[str, Any],
) -> Tuple[float, float, float, float]:
    """
    F2: Pullback adaptativo por régimen.
    - Multiplica distancia base por régimen ADX.
    - Aplica piso por ATR% para evitar umbrales absurdamente chicos en alta volatilidad.
    """
    if last_close <= 0:
        return base_dist, base_dist, 1.0, 0.0

    if not bool(config.get("day_pullback_adaptive_enabled", True)):
        return base_dist, base_dist, 1.0, 0.0

    adx = float(adx_15m or 0.0)
    adx_mid = float(config.get("day_pullback_adx_mid", 20.0))
    adx_strong = float(config.get("day_pullback_adx_strong", 30.0))
    adx_mid_mult = float(config.get("day_pullback_adx_mid_mult", 1.25))
    adx_strong_mult = float(config.get("day_pullback_adx_strong_mult", 1.9))
    cap_mult = float(config.get("day_pullback_cap_mult", 3.0))
    atr_mult = float(config.get("day_pullback_atr_pct_mult", 0.25))

    adx_mult = 1.0
    if adx >= adx_strong:
        adx_mult = adx_strong_mult
    elif adx >= adx_mid:
        adx_mult = adx_mid_mult

    atr_floor = 0.0
    if atr_5m and atr_5m > 0:
        atr_floor = (float(atr_5m) / float(last_close)) * atr_mult

    candidate = max(base_dist * adx_mult, atr_floor)
    max_dist = min(candidate, base_dist * cap_mult)
    return max_dist, base_dist, adx_mult, atr_floor


def _clamp(value: float, low: float, high: float) -> float:
    lo = float(min(low, high))
    hi = float(max(low, high))
    return max(lo, min(hi, float(value)))


def _resolve_atr_ratio(atr_5m: float | None, reference_price: float | None, config: Dict[str, Any]) -> float | None:
    eps = float(config.get("vol_model_atr_eps", 1e-8))
    price = float(reference_price or 0.0)
    atr = float(atr_5m or 0.0)
    if price <= eps or atr <= eps:
        return None
    return max(eps, atr / price)


def _resolve_dynamic_vwap_secondary_tolerance(
    atr_5m: float | None,
    reference_price: float | None,
    config: Dict[str, Any],
    fallback_tol: float,
) -> Tuple[float, str, Dict[str, Any]]:
    """
    F2/F3: tolerancia VWAP secundaria dinámica en función de ATR%.
    Retorna (tol_efectiva, modo['dynamic'|'static'], metadata).
    """
    atr_ratio = _resolve_atr_ratio(atr_5m=atr_5m, reference_price=reference_price, config=config)
    if atr_ratio is None:
        return float(fallback_tol), "static", {"reason": "ATR_RATIO_UNAVAILABLE"}

    mult = float(config.get("vwap_tolerance_atr_mult", 0.25))
    tol_min = float(config.get("vwap_tolerance_min_pct", 0.00025))
    tol_max = float(config.get("vwap_tolerance_max_pct", 0.00150))
    raw = atr_ratio * mult
    effective = _clamp(raw, tol_min, tol_max)
    meta = {
        "atr_ratio": atr_ratio,
        "atr_pct_points": atr_ratio * 100.0,
        "multiplier": mult,
        "raw_tolerance_pct": raw,
        "tolerance_min_pct": tol_min,
        "tolerance_max_pct": tol_max,
        "effective_tolerance_pct": effective,
    }
    return effective, "dynamic", meta
