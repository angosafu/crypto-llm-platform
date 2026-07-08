import json
import os
from typing import Any, Dict

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./cryptodb.sqlite")
LLM_SERVICE_URL = os.getenv("LLM_SERVICE_URL", "http://localhost:8002/generate")

# --- DAY_MODE (Intraday) Configuration ---
DAY_MODE = os.getenv("DAY_MODE", "false").lower() == "true"

# Runtime settings (F5 panel)
RUNTIME_SETTINGS_FILE = os.getenv("RUNTIME_SETTINGS_FILE", "settings.json")
F5_OVERRIDABLE_EXEC_KEYS = {
    "ROLLOUT_STAGE",
    "ROLLOUT_CANARY_1_SYMBOLS",
    "ROLLOUT_CANARY_3_SYMBOLS",
    "ROLLOUT_ENFORCE_DAY_MODE",
    "ROLLOUT_ENFORCE_SWING_MODE",
    "GUARDRAIL_ENABLED",
    "GUARDRAIL_LOOKBACK_TRADES",
    "GUARDRAIL_MAX_SL_HIT_IN_LOOKBACK",
    "GUARDRAIL_MIN_TRADES",
    "ALLOW_SUB80_EXECUTION",
    "ALLOW_SUB80_SYMBOLS",
    "ROLLOUT_AUTO_GUARD_ENABLED",
    "ROLLOUT_AUTO_GUARD_LOOKBACK",
    "ROLLOUT_AUTO_GUARD_MAX_SL",
    "ROLLOUT_AUTO_GUARD_MIN_TRADES",
    "ROLLOUT_AUTO_GUARD_WINDOW_HOURS",
    "DAY_SYMBOL_OVERRIDES",
    "DAY_MIN_EXEC_CONFIDENCE",
    "ENTRY_BURST_GUARD_ENABLED",
    "ENTRY_BURST_WINDOW_MINUTES",
    "ENTRY_BURST_MAX_ENTRIES",
    "ENTRY_BURST_SCOPE",
    "GROUP_EXPOSURE_GUARD_ENABLED",
    "GROUP_MAX_ACTIVE",
    "HIGH_VOL_SHADOW_ENABLED",
    "HIGH_VOL_ATR_PCT_THRESHOLD",
    "HIGH_VOL_ALLOWLIST_SYMBOLS",
    "HIGH_VOL_ENFORCE_DAY_MODE",
    "HIGH_VOL_ENFORCE_SWING_MODE",
    "ANTI_CHASE_ENABLED",
    "ANTI_CHASE_ATR_MULT",
    "ANTI_CHASE_MIN_PCT",
    "ANTI_CHASE_MAX_PCT",
    "ANTI_CHASE_ENFORCE_DAY_MODE",
    "ANTI_CHASE_ENFORCE_SWING_MODE",
    "EXEC_LEVERAGE_DAY",
    "EXEC_LEVERAGE_SWING",
    "EXEC_MARGIN_PCT_DAY",
    "EXEC_MARGIN_PCT_SWING",
    "EXEC_MARGIN_PCT_MIN",
    "EXEC_MARGIN_PCT_MAX",
    "EXEC_MIN_SL_PCT",
}


def _bool_val(v: Any, default: bool = False) -> bool:
    if isinstance(v, bool):
        return v
    if isinstance(v, (int, float)):
        return bool(v)
    if isinstance(v, str):
        return v.strip().lower() in {"1", "true", "yes", "on", "si"}
    return default


def _to_symbol_list(v: Any, fallback=None):
    fb = list(fallback or [])
    if isinstance(v, list):
        raw = v
    elif isinstance(v, str):
        raw = [x.strip() for x in v.split(",") if x.strip()]
    else:
        return fb
    normalized = []
    for sym in raw:
        s = str(sym or "").strip().upper()
        if not s:
            continue
        if "/" in s:
            s = s.split("/")[0]
        if "-" in s:
            s = s.split("-")[0]
        if s.endswith("USDT"):
            normalized.append(f"{s[:-4]}USDT")
        else:
            normalized.append(f"{s}USDT")
    return sorted(set(normalized)) if normalized else fb


def _normalize_day_symbol_overrides(v: Any) -> Dict[str, Dict[str, Any]]:
    if not isinstance(v, dict):
        return {}
    out: Dict[str, Dict[str, Any]] = {}
    for raw_sym, raw_cfg in v.items():
        syms = _to_symbol_list([raw_sym], fallback=[])
        if not syms:
            continue
        sym = syms[0]
        if not isinstance(raw_cfg, dict):
            continue
        clean_cfg: Dict[str, Any] = {}
        for k, vv in raw_cfg.items():
            if not isinstance(k, str):
                continue
            # aceptamos escalares/listas/dicts para mantener flexibilidad en ajustes.
            if isinstance(vv, (bool, int, float, str, list, dict)) or vv is None:
                clean_cfg[k] = vv
        if clean_cfg:
            out[sym] = clean_cfg
    return out


def _normalize_exec_override_values(candidate: Dict[str, Any]) -> Dict[str, Any]:
    out = {}
    stage = str(candidate.get("ROLLOUT_STAGE", "")).upper().strip()
    if stage in {"FULL", "SHADOW", "CANARY_1", "CANARY_3"}:
        out["ROLLOUT_STAGE"] = stage

    if "ROLLOUT_CANARY_1_SYMBOLS" in candidate:
        out["ROLLOUT_CANARY_1_SYMBOLS"] = _to_symbol_list(
            candidate.get("ROLLOUT_CANARY_1_SYMBOLS"),
            fallback=["BTCUSDT"],
        )
    if "ROLLOUT_CANARY_3_SYMBOLS" in candidate:
        out["ROLLOUT_CANARY_3_SYMBOLS"] = _to_symbol_list(
            candidate.get("ROLLOUT_CANARY_3_SYMBOLS"),
            fallback=["BTCUSDT", "ETHUSDT", "SOLUSDT"],
        )

    for k in ("ROLLOUT_ENFORCE_DAY_MODE", "ROLLOUT_ENFORCE_SWING_MODE", "GUARDRAIL_ENABLED", "ALLOW_SUB80_EXECUTION"):
        if k in candidate:
            out[k] = _bool_val(candidate.get(k), default=False)
    if "ROLLOUT_AUTO_GUARD_ENABLED" in candidate:
        out["ROLLOUT_AUTO_GUARD_ENABLED"] = _bool_val(candidate.get("ROLLOUT_AUTO_GUARD_ENABLED"), default=True)
    for k in (
        "ENTRY_BURST_GUARD_ENABLED",
        "GROUP_EXPOSURE_GUARD_ENABLED",
        "HIGH_VOL_SHADOW_ENABLED",
        "HIGH_VOL_ENFORCE_DAY_MODE",
        "HIGH_VOL_ENFORCE_SWING_MODE",
        "ANTI_CHASE_ENABLED",
        "ANTI_CHASE_ENFORCE_DAY_MODE",
        "ANTI_CHASE_ENFORCE_SWING_MODE",
    ):
        if k in candidate:
            out[k] = _bool_val(candidate.get(k), default=False)

    for k, d in (
        ("GUARDRAIL_LOOKBACK_TRADES", 6),
        ("GUARDRAIL_MAX_SL_HIT_IN_LOOKBACK", 5),
        ("GUARDRAIL_MIN_TRADES", 4),
        ("ROLLOUT_AUTO_GUARD_LOOKBACK", 6),
        ("ROLLOUT_AUTO_GUARD_MAX_SL", 4),
        ("ROLLOUT_AUTO_GUARD_MIN_TRADES", 4),
        ("ROLLOUT_AUTO_GUARD_WINDOW_HOURS", 24),
        ("ENTRY_BURST_WINDOW_MINUTES", 5),
        ("ENTRY_BURST_MAX_ENTRIES", 2),
        ("EXEC_LEVERAGE_DAY", 6),
        ("EXEC_LEVERAGE_SWING", 8),
    ):
        if k in candidate:
            try:
                out[k] = max(1, int(candidate.get(k)))
            except Exception:
                out[k] = d

    for k, d in (
        ("DAY_MIN_EXEC_CONFIDENCE", 0.60),
        ("HIGH_VOL_ATR_PCT_THRESHOLD", 0.55),
        ("ANTI_CHASE_ATR_MULT", 0.80),
        ("ANTI_CHASE_MIN_PCT", 0.0008),
        ("ANTI_CHASE_MAX_PCT", 0.0035),
        ("EXEC_MARGIN_PCT_DAY", 0.06),
        ("EXEC_MARGIN_PCT_SWING", 0.08),
        ("EXEC_MARGIN_PCT_MIN", 0.02),
        ("EXEC_MARGIN_PCT_MAX", 0.12),
        ("EXEC_MIN_SL_PCT", 0.015),
    ):
        if k in candidate:
            try:
                out[k] = float(candidate.get(k))
            except Exception:
                out[k] = d

    if "ALLOW_SUB80_SYMBOLS" in candidate:
        out["ALLOW_SUB80_SYMBOLS"] = _to_symbol_list(
            candidate.get("ALLOW_SUB80_SYMBOLS"),
            fallback=["BTCUSDT"],
        )
    if "HIGH_VOL_ALLOWLIST_SYMBOLS" in candidate:
        out["HIGH_VOL_ALLOWLIST_SYMBOLS"] = _to_symbol_list(
            candidate.get("HIGH_VOL_ALLOWLIST_SYMBOLS"),
            fallback=["BTCUSDT", "ETHUSDT", "SOLUSDT"],
        )
    if "ENTRY_BURST_SCOPE" in candidate:
        scope = str(candidate.get("ENTRY_BURST_SCOPE", "LANE")).upper().strip()
        out["ENTRY_BURST_SCOPE"] = scope if scope in {"LANE", "GLOBAL"} else "LANE"
    if "GROUP_MAX_ACTIVE" in candidate:
        raw_group = candidate.get("GROUP_MAX_ACTIVE")
        normalized = {}
        if isinstance(raw_group, dict):
            for k, v in raw_group.items():
                key = str(k or "").upper().strip()
                if key not in {"GROUP_A", "GROUP_B", "GROUP_C"}:
                    continue
                try:
                    normalized[key] = max(0, int(v))
                except Exception:
                    continue
        if normalized:
            out["GROUP_MAX_ACTIVE"] = normalized
    if "DAY_SYMBOL_OVERRIDES" in candidate:
        out["DAY_SYMBOL_OVERRIDES"] = _normalize_day_symbol_overrides(
            candidate.get("DAY_SYMBOL_OVERRIDES")
        )

    return out


def load_runtime_execution_overrides() -> Dict[str, Any]:
    try:
        if not os.path.exists(RUNTIME_SETTINGS_FILE):
            return {}
        with open(RUNTIME_SETTINGS_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        raw = data.get("execution_experiments", {})
        if not isinstance(raw, dict):
            return {}
        filtered = {k: raw.get(k) for k in raw.keys() if k in F5_OVERRIDABLE_EXEC_KEYS}
        return _normalize_exec_override_values(filtered)
    except Exception:
        return {}

# =========================================================
# ✅ DAY MODE - SINGLE SOURCE OF TRUTH
# =========================================================

# 1. Global TP Mode
DAY_TP_MODE = "TP1_PARTIAL_TP2"
DAY_TP1_CLOSE_PCT = 0.70
DAY_TP2_RUNNER_PCT = 0.30

# 2. ADX Regimes (15m) - Explicit Constants
DAY_ADX_TF = "15m"
DAY_ADX_SPLIT_MIN = 30       # ADX >= 30 -> STRONG (Split)
DAY_ADX_MIN_TRADE = 20       # ADX >= 20 -> Trade allowed

# Split Strategies per Regime
DAY_SPLIT_STRONG = (0.70, 0.30)
DAY_SPLIT_MID    = (0.80, 0.20) # Sliding TP para Mid (20-29)
DAY_SPLIT_WEAK   = (1.00, 0.00) # TP1-Only for Weak (<20)

# 3. Main Configuration (ALTS/General)
DAY_CONFIG = {
    # Timeframes
    "filter_tf": "5m",
    "exec_tf": "1m",
    "adx_tf": "15m",

    # EMAs
    "ema_period": 20,
    "ema_fast": 50,
    "ema_macro": 200,
    "min_history_5m": 200,
    "alpha_relax_structure_history": True,
    "alpha_min_history_5m": 160,

    # Relajación de alineación EMA50/EMA200 para alts (permite tendencia emergente si precio ya está sobre EMA200)
    "alignment_relax_enabled": True,
    "alignment_relax_max_dist_pct": 0.0100,  # 1% de distancia a EMA200
    "alignment_relax_ema50_slope_min_long": 0.0,
    "alignment_relax_ema200_slope_min_long": -0.00010,
    "alignment_relax_ema50_slope_max_short": 0.0,
    "alignment_relax_ema200_slope_max_short": 0.00010,

    # Trend / Squeeze
    "day_squeeze_min_pct": 0.0006,
    "day_ema20_pullback_pct": 0.0022,

    # Timing
    "climax_atr_mult": 1.8,
    "cooldown_min": 15,
    "max_trades_per_day": 8,
    "min_trigger_range_atr": 0.06,
    "use_vwap_hold": True,
    # F0/F1/F2/F3/F4: VWAP dual (principal sesión + secundario de timing).
    "dual_vwap_enabled": True,
    "dual_vwap_mode": "SHADOW",  # SHADOW | LIVE | LEGACY
    "dual_vwap_legacy_fallback_enabled": False,  # Default F5/F6: no mezclar dual con legacy.
    "vwap_legacy_window_1m": 50,
    "vwap_primary_tolerance_pct": 0.0,
    "vwap_secondary_tf_minutes": 5,
    "vwap_secondary_window": 24,  # 24 velas de 5m ~= 2h
    "vwap_secondary_tolerance_pct": 0.00035,
    "vwap_secondary_block_class": "SOFT",
    # Confirmación por pendiente del VWAP primario (sesión)
    "vwap_primary_slope_confirm_enabled": True,
    "vwap_primary_slope_lookback": 5,
    "vwap_primary_slope_min_long": 0.0,
    "vwap_primary_slope_max_short": 0.0,
    "vwap_primary_enforce_slope_on_entry": False,
    "vwap_secondary_allow_on_primary_slope": True,
    "use_ema_hold": True,
    "max_impulse_candles": 3,
    # =========================================================
    # F0-F4: Modelo dinámico por volatilidad (ATR%)
    # =========================================================
    "vol_model_enabled": True,
    "vol_model_atr_eps": 1e-8,
    # ADX floor dinámico (reemplaza hardcoding por símbolo cuando está activo)
    "vol_model_dynamic_adx_floor_enabled": True,
    "adx_floor_base": 13.0,
    "adx_volatility_multiplier": 3.0,  # usa ATR% (puntos porcentuales)
    "adx_floor_min": 12.5,
    "adx_floor_max": 18.0,
    # Tolerancia dinámica VWAP secundario (en ratio, no %)
    "vol_model_dynamic_vwap_tolerance_enabled": True,
    "vwap_tolerance_atr_mult": 0.25,
    "vwap_tolerance_min_pct": 0.00025,
    "vwap_tolerance_max_pct": 0.00150,
    # Exceso de pullback dinámico (en ratio, no %)
    "vol_model_dynamic_pullback_excess_enabled": True,
    "pullback_excess_atr_mult": 0.35,
    "pullback_excess_min_pct": 0.00030,
    "pullback_excess_max_pct": 0.00180,
    # Clasificación dinámica LIVE/SHADOW con histéresis
    "vol_model_dynamic_vwap_mode_enabled": True,
    "vol_shadow_on_atr_pct": 0.50,   # entrar a SHADOW si ATR% suavizado >= 0.50
    "vol_shadow_off_atr_pct": 0.35,  # volver a LIVE si ATR% suavizado <= 0.35
    "vol_shadow_confirm_bars": 3,    # confirmaciones consecutivas
    "vol_shadow_min_dwell_min": 360, # tiempo mínimo en modo antes de cambiar
    "vol_shadow_smoothing_alpha": 0.25,
    "vol_state_file": "logs/volatility_mode_state.json",
    "vol_mode_default": "LIVE",
    "enforce_max_trades_per_day": False,
    "session_limit_scope": "symbol",
    "cooldown_on_sl_enabled": True,
    "cooldown_on_sl_directional": True,
    "cooldown_on_sl_bypass_strong_adx": True,
    "cooldown_on_sl_skip_if_adx": 30.0,
    "directional_cooldown_enabled": True,
    "directional_cooldown_hours": 6.0,
    "directional_cooldown_hours_mid": 3.0,
    "directional_cooldown_hours_strong": 1.0,
    "directional_cooldown_adx_mid": 20.0,
    "directional_cooldown_adx_strong": 30.0,

    # RR Base (Default/Fallback)
    # March 2026 analysis: TP2 at 2.6x was never reached in 117 trades (avg 5.94% away).
    # Reduced to 1.8x so TP2 is 28% beyond TP1 — realistic for intraday continuations.
    "rr_ratio_tp1": 1.4,
    "rr_ratio_tp2": 1.8,
    
    # Risk Management
    "sl_buffer_atr": 1.2,
    "sl_buffer_dynamic_enabled": True,
    "sl_buffer_adx_mid": 30.0,
    "sl_buffer_adx_strong": 35.0,
    "sl_buffer_atr_mult_mid": 1.5,
    "sl_buffer_atr_mult_strong": 1.8,
    "sl_buffer_atr_mult_cap": 2.5,
    "tp_mid_split_enabled": True,
    "tp_mid_split_ratio_a": 0.80,
    "tp_mid_split_ratio_b": 0.20,
    "limit_buffer_bps": 10,
    "min_sl_distance_pct": 0.015,

    # RSI Exhaustion Guards (March 2026 calibration — recalibrado v28.4 Nivel 1)
    # SHORT: 34/35 SL_HITs had RSI < 35 (avg 28.3). Raising min threshold to block
    #        late SHORT entries when momentum is already oversold and bounce is likely.
    # LONG:  Subido de 65 a 75 para capturar continuaciones en momentum fuerte.
    #        RSI 65-75 en tendencia alcista es rango normal de calidad, no sobreextensión.
    "pullback_rsi_min_short": 40.0,  # Block ENTRY_SHORT when RSI <= this
    "pullback_rsi_max_long": 75.0,   # Block ENTRY_LONG when RSI >= this (era 65.0)

    # =========================================================
    # FASE F1/F2 - Captura de Continuación (sin relajar riesgo base)
    # =========================================================
    "enable_continuation_relax": True,
    "continuation_allow_symbols": [],  # vacío => todos los símbolos
    "continuation_adx_min": 24.0,
    "day_ema20_pullback_pct_strong": 0.0050,
    "max_impulse_candles_strong": 5,
    "min_trigger_range_atr_strong": 0.08,
    "day_pullback_adaptive_enabled": True,
    "day_pullback_adx_mid": 20.0,
    "day_pullback_adx_strong": 30.0,
    "day_pullback_adx_mid_mult": 1.55,
    "day_pullback_adx_strong_mult": 3.00,
    "day_pullback_atr_pct_mult": 0.60,
    "day_pullback_cap_mult": 6.00,
    "day_pullback_trend_slope_relax_enabled": True,
    "day_pullback_trend_slope_relax_mult": 1.30,
    "day_pullback_trend_slope_cap_mult": 6.00,
    "day_pullback_trend_slope_min_ema50_long": 0.00001,
    "day_pullback_trend_slope_min_ema200_long": 0.000002,
    "day_pullback_trend_slope_max_ema50_short": -0.00001,
    "day_pullback_trend_slope_max_ema200_short": -0.000002,

    # Entry híbrida para tendencia fuerte (F2)
    "entry_retrace_ratio": 0.70,
    "entry_retrace_ratio_strong": 0.40,
    "max_entry_gap_pct": 0.0020,
    "max_entry_gap_pct_strong": 0.0006,
    "enable_breakout_follow": True,
    "breakout_follow_adx_min": 22.0,
    "breakout_follow_retrace_ratio": 0.0,
    "breakout_follow_max_entry_gap_pct": 0.0008,
    "breakout_follow_size_multiplier": 0.70,
    # Calidad de tendencia: BB width dinámico por ATR%
    "quality_dynamic_bb_width_enabled": True,
    "quality_bb_width_atr_mult": 2.20,
    "quality_bb_width_min_floor": 0.0025,
    "quality_bb_width_min_cap": 0.0200,
    "quality_bb_width_dynamic_blend": 1.0,
    # F3: Countertrend guard (evitar entradas contra-macro)
    "countertrend_guard_enabled": True,
    "countertrend_guard_adx_min": 20.0,
    "countertrend_guard_min_history_5m": 200,
    "countertrend_guard_transition_gap_max_pct": 0.0015,
    "countertrend_guard_block_short_in_bull": True,
    "countertrend_guard_block_long_in_bear": False,
    "countertrend_guard_bull_ema50_slope_min": 0.0,
    "countertrend_guard_bull_ema200_slope_min": 0.0,
    "countertrend_guard_bear_ema50_slope_max": 0.0,
    "countertrend_guard_bear_ema200_slope_max": 0.0,
    "enable_pullback_soft_override": True,
    "pullback_auto_relax_min_blocks": 1,
    "pullback_soft_override_adx_min": 18.0,
    "pullback_soft_override_max_ratio": 1.30,
    "pullback_soft_override_max_ratio_strong": 2.50,
    "pullback_soft_override_max_excess_pct": 0.00100,
    "pullback_soft_override_max_excess_pct_strong": 0.00160,
    "pullback_soft_override_require_macro_alignment": True,
    "pullback_soft_override_ema50_slope_min_long": -0.00005,
    "pullback_soft_override_ema200_slope_min_long": -0.00008,
    "pullback_soft_override_ema50_slope_max_short": 0.00008,
    "pullback_soft_override_ema200_slope_max_short": 0.00005,
    "pullback_soft_override_max_entry_gap_pct": 0.0010,
    "pullback_soft_override_size_multiplier": 0.65,
    # Override defensivo: señales cerca de EMA200 (reduce falsos negativos)
    "ema200_soft_override_enabled": True,
    "ema200_soft_override_max_dist_pct": 0.0025,
    "ema200_soft_override_require_ema50_side": True,
    "enable_ema200_near_override": True,
    "ema200_near_override_adx_min": 16.0,
    "ema200_near_override_adx_relax_enabled": True,
    "ema200_near_override_adx_relax_dist_pct": 0.0012,
    "ema200_near_override_adx_relax": 1.0,
    "ema200_near_override_adx_floor": 14.0,
    "ema200_near_override_slope_guard_enabled": True,
    "ema200_near_override_ema50_slope_min_long": -0.00020,
    "ema200_near_override_ema200_slope_min_long": -0.00012,
    "ema200_near_override_ema50_slope_max_short": 0.00020,
    "ema200_near_override_ema200_slope_max_short": 0.00012,
    "ema200_near_entry_retrace_ratio": 0.15,
    "ema200_near_max_entry_gap_pct": 0.0012,
    "ema200_near_size_multiplier": 0.50,

    # Gobernanza ALPHA (F2)
    "alpha_mandatory_filters": ["structure", "session_guard"],
    "alpha_bypass_filters": ["quality", "timing"],
}

# 4. BTC Overrides
BTC_DAY_CONFIG = {
    "ema_period": 20,
    "ema_fast": 50,
    "ema_macro": 200,
    "min_history_5m": 200,
    "alpha_relax_structure_history": True,
    "alpha_min_history_5m": 150,
    "ema_dist_atr_min": 0.25, # Specific to BTC logic if needed
    "climax_atr_mult": 1.8,
    "day_squeeze_min_pct": 0.0006,
    "day_ema20_pullback_pct": 0.0022,
    "min_trigger_range_atr": 0.08,
    "use_vwap_hold": True,
    "dual_vwap_enabled": True,
    "dual_vwap_mode": "LIVE",  # BTC canary leader en live.
    "dual_vwap_legacy_fallback_enabled": False,
    "vwap_legacy_window_1m": 50,
    "vwap_primary_tolerance_pct": 0.0,
    "vwap_secondary_tf_minutes": 5,
    "vwap_secondary_window": 24,
    "vwap_secondary_tolerance_pct": 0.00045,
    "vwap_secondary_block_class": "SOFT",
    "vwap_primary_slope_confirm_enabled": True,
    "vwap_primary_slope_lookback": 5,
    "vwap_primary_slope_min_long": 0.0,
    "vwap_primary_slope_max_short": 0.0,
    "vwap_primary_enforce_slope_on_entry": False,
    "vwap_secondary_allow_on_primary_slope": True,
    "use_ema_hold": True,
    "max_impulse_candles": 3,
    # Modelo dinámico por volatilidad (BTC)
    "vol_model_enabled": True,
    "vol_model_dynamic_adx_floor_enabled": True,
    "vol_model_dynamic_vwap_tolerance_enabled": True,
    "vol_model_dynamic_pullback_excess_enabled": True,
    "vol_model_dynamic_vwap_mode_enabled": True,
    
    # RR Base for BTC
    # March 2026 analysis: TP2 at 3.0x was never reached in intraday DAY_MODE.
    # Reduced to 2.2x so TP2 is reachable on strong BTC trending days.
    "rr_ratio_tp1": 1.8,
    "rr_ratio_tp2": 2.2,
    "limit_buffer_bps": 10,
    "min_sl_distance_pct": 0.015,
    "sl_buffer_atr": 1.4,
    "sl_buffer_dynamic_enabled": True,
    "sl_buffer_adx_mid": 30.0,
    "sl_buffer_adx_strong": 35.0,
    "sl_buffer_atr_mult_mid": 1.6,
    "sl_buffer_atr_mult_strong": 2.0,
    "sl_buffer_atr_mult_cap": 2.8,
    "tp_mid_split_enabled": True,
    "tp_mid_split_ratio_a": 0.80,
    "tp_mid_split_ratio_b": 0.20,

    # F1/F2 overrides para BTC
    "enable_continuation_relax": True,
    "continuation_allow_symbols": ["BTCUSDT"],
    "continuation_adx_min": 24.0,
    "day_ema20_pullback_pct_strong": 0.0050,
    "max_impulse_candles_strong": 6,
    "min_trigger_range_atr_strong": 0.08,
    "day_pullback_adaptive_enabled": True,
    "day_pullback_adx_mid": 20.0,
    "day_pullback_adx_strong": 30.0,
    "day_pullback_adx_mid_mult": 1.55,
    "day_pullback_adx_strong_mult": 3.00,
    "day_pullback_atr_pct_mult": 0.60,
    "day_pullback_cap_mult": 6.00,
    "day_pullback_trend_slope_relax_enabled": True,
    "day_pullback_trend_slope_relax_mult": 1.30,
    "day_pullback_trend_slope_cap_mult": 6.00,
    "day_pullback_trend_slope_min_ema50_long": 0.00001,
    "day_pullback_trend_slope_min_ema200_long": 0.000002,
    "day_pullback_trend_slope_max_ema50_short": -0.00001,
    "day_pullback_trend_slope_max_ema200_short": -0.000002,
    "entry_retrace_ratio": 0.70,
    "entry_retrace_ratio_strong": 0.40,
    "max_entry_gap_pct": 0.0025,
    "max_entry_gap_pct_strong": 0.0008,
    "enable_breakout_follow": True,
    "breakout_follow_adx_min": 22.0,
    "breakout_follow_retrace_ratio": 0.0,
    "breakout_follow_max_entry_gap_pct": 0.0010,
    "breakout_follow_size_multiplier": 0.75,
    "quality_dynamic_bb_width_enabled": True,
    "quality_bb_width_atr_mult": 2.00,
    "quality_bb_width_min_floor": 0.0020,
    "quality_bb_width_min_cap": 0.0160,
    "quality_bb_width_dynamic_blend": 1.0,
    # F3: Countertrend guard (BTC más estricto para shorts contra contexto bull)
    "countertrend_guard_enabled": True,
    "countertrend_guard_adx_min": 19.0,
    "countertrend_guard_min_history_5m": 200,
    "countertrend_guard_transition_gap_max_pct": 0.0018,
    "countertrend_guard_block_short_in_bull": True,
    "countertrend_guard_block_long_in_bear": False,
    "countertrend_guard_bull_ema50_slope_min": 0.0,
    "countertrend_guard_bull_ema200_slope_min": 0.0,
    "countertrend_guard_bear_ema50_slope_max": 0.0,
    "countertrend_guard_bear_ema200_slope_max": 0.0,
    "enable_pullback_soft_override": True,
    "pullback_auto_relax_min_blocks": 1,
    "pullback_soft_override_adx_min": 18.0,
    "pullback_soft_override_max_ratio": 1.30,
    "pullback_soft_override_max_ratio_strong": 2.50,
    "pullback_soft_override_max_excess_pct": 0.00100,
    "pullback_soft_override_max_excess_pct_strong": 0.00160,
    "pullback_soft_override_require_macro_alignment": True,
    "pullback_soft_override_ema50_slope_min_long": -0.00005,
    "pullback_soft_override_ema200_slope_min_long": -0.00008,
    "pullback_soft_override_ema50_slope_max_short": 0.00008,
    "pullback_soft_override_ema200_slope_max_short": 0.00005,
    "pullback_soft_override_max_entry_gap_pct": 0.0012,
    "pullback_soft_override_size_multiplier": 0.68,
    # BTC: mayor tolerancia controlada cuando precio está cerca de EMA200
    "ema200_soft_override_enabled": True,
    "ema200_soft_override_max_dist_pct": 0.0035,
    "ema200_soft_override_require_ema50_side": True,
    "enable_ema200_near_override": True,
    "ema200_near_override_adx_min": 15.0,
    "ema200_near_override_adx_relax_enabled": True,
    "ema200_near_override_adx_relax_dist_pct": 0.0018,
    "ema200_near_override_adx_relax": 1.3,
    "ema200_near_override_adx_floor": 13.7,
    "ema200_near_override_slope_guard_enabled": True,
    "ema200_near_override_ema50_slope_min_long": -0.00020,
    "ema200_near_override_ema200_slope_min_long": -0.00012,
    "ema200_near_override_ema50_slope_max_short": 0.00020,
    "ema200_near_override_ema200_slope_max_short": 0.00012,
    "ema200_near_entry_retrace_ratio": 0.10,
    "ema200_near_max_entry_gap_pct": 0.0015,
    "ema200_near_size_multiplier": 0.60,

    # Gobernanza ALPHA (F2)
    "alpha_mandatory_filters": ["structure", "session_guard"],
    "alpha_bypass_filters": ["quality", "timing"],
}

# 5. Dynamic RR Regimes (ADX 15m)
# KEYS match: strong (>=30), mid (20-29), weak (<20)
DAY_RR_REGIMES = {
    "strong": {"tp1": 1.6, "tp2": 3.0},
    "mid":    {"tp1": 1.4, "tp2": 2.6},
    "weak":   {"tp1": 1.2, "tp2": 0.0},
}

BTC_DAY_RR_REGIMES = {
    "strong": {"tp1": 1.9, "tp2": 3.4},
    "mid":    {"tp1": 1.7, "tp2": 3.0},
    "weak":   {"tp1": 1.3, "tp2": 0.0},
}

# 6. Anti-Lateral Filters (5m)
DAY_CHOP_CONFIG = {
    "ema200_crosses_max": 6,
    "bb_width_min": 0.012,
    # Relajar detección de EMA200 plana para alts: antes 0.00015
    "ema200_slope_min_pct": 0.00005,
    # Estrictez extra para shorts contra tendencia: aumenta si se usa en countertrend guard
    "ema200_slope_min_pct_short": 0.00008
}

# =========================================================
# 🚀 ALPHA MODULE CONFIGURATION (Expansion & Reversal)
# =========================================================

# 1. Toggles
ALPHA_ENABLED = True
ALPHA_EXPANSION_ENABLED = True
ALPHA_REVERSAL_ENABLED = True
ALPHA_REVERSAL_ALLOWLIST = ["BTCUSDT", "ETHUSDT"]

# 2. Shared Params (Injected into DAY_CONFIG/BTC_DAY_CONFIG)
ALPHA_COMMON_CONFIG = {
    # Expansion
    "ALPHA_SQUEEZE_ATR_RATIO": 0.80,
    "ALPHA_EXPANSION_RANGE_MULT": 1.80,
    "ALPHA_RVOL_MULT": 1.50,
    "ALPHA_BREAKOUT_LOOKBACK": 20,
    "ALPHA_ENTRY_RETRACEMENT_EXPANSION": 0.25,
    "ALPHA_ENTRY_TIMEOUT_1M_EXPANSION": 3,

    # Reversal
    "ALPHA_ADX_REVERSAL_MAX": 20.0,
    "ALPHA_SWEEP_LOOKBACK": 20,
    "ALPHA_REJECTION_RATIO": 0.50,
    "ALPHA_REVERSAL_RVOL_MULT": 1.40,
    "ALPHA_ENTRY_RETRACEMENT_REVERSAL": 0.15,
    "ALPHA_ENTRY_TIMEOUT_1M_REVERSAL": 2,

    # Risk (Independent)
    "ALPHA_SL_ATR_MULT_EXPANSION": 1.20,
    "ALPHA_SL_ATR_MULT_REVERSAL": 1.00,
    "ALPHA_TP1_RR_EXPANSION": 1.50,
    "ALPHA_TP1_RR_REVERSAL": 1.20,
    "ALPHA_USE_TP2_SPLIT": False,
    
    # Toggles Mapping (to pass via cfg)
    "ALPHA_ENABLED": ALPHA_ENABLED,
    "ALPHA_EXPANSION_ENABLED": ALPHA_EXPANSION_ENABLED, 
    "ALPHA_REVERSAL_ENABLED": ALPHA_REVERSAL_ENABLED,
    "ALPHA_REVERSAL_ALLOWLIST": ALPHA_REVERSAL_ALLOWLIST,

    # Debug / Loose Mode
    "ALPHA_DEBUG_LOOSEN": True,
    "ALPHA_DEBUG_SQUEEZE_ATR_RATIO": 0.95,
    "ALPHA_DEBUG_EXPANSION_RANGE_MULT": 1.30,
    "ALPHA_DEBUG_RVOL_MULT": 1.15,

    # --- ALPHA Smoke Test ---
    "ALPHA_FORCE_SMOKE": False,                  # Master switch
    "ALPHA_FORCE_SMOKE_ORIGIN": "ALPHA_EXPANSION",  # "ALPHA_EXPANSION" or "ALPHA_REVERSAL"
    "ALPHA_FORCE_SMOKE_EVERY_N": 10              # emit 1 every N evaluations
}

# =========================================================
# FASE F3/F4 - Shadow Threshold + Guardrails
# =========================================================
EXECUTION_EXPERIMENTS = {
    # Mantener 0.75 como umbral de ejecución SWING
    "SWING_PRIMARY_EXEC_THRESHOLD": 0.75,

    # Shadow: medir escenarios sub-0.80 sin ejecutar por defecto
    "ENABLE_SHADOW_SUB80": True,
    "SHADOW_SUB80_THRESHOLD": 0.75,
    "SHADOW_SUB80_ADX_MIN": 30.0,
    "SHADOW_SUB80_ALLOW_ORIGINS": ["TREND", "ALPHA_EXPANSION"],

    # Seguridad: sólo ejecutar sub-0.80 si se habilita explícitamente
    "ALLOW_SUB80_EXECUTION": False,
    "ALLOW_SUB80_SYMBOLS": ["BTCUSDT"],

    # F4 rollout por símbolos (canary)
    # FULL: todos los símbolos habilitados
    # SHADOW: sin ejecución live (solo evaluación)
    # CANARY_1: sólo lista de 1 símbolo
    # CANARY_3: sólo lista de 3 símbolos
    "ROLLOUT_STAGE": "FULL",
    "ROLLOUT_CANARY_1_SYMBOLS": ["BTCUSDT"],
    "ROLLOUT_CANARY_3_SYMBOLS": ["BTCUSDT", "ETHUSDT", "SOLUSDT"],
    "ROLLOUT_ENFORCE_DAY_MODE": True,
    "ROLLOUT_ENFORCE_SWING_MODE": True,

    # Guardrails F4 (rollback automático por símbolo)
    "GUARDRAIL_ENABLED": True,
    "GUARDRAIL_LOOKBACK_TRADES": 6,
    "GUARDRAIL_MAX_SL_HIT_IN_LOOKBACK": 5,
    "GUARDRAIL_WINDOW_HOURS": 24,
    "GUARDRAIL_MIN_TRADES": 4,
    "GUARDRAIL_DIRECTIONAL": True,
    "GUARDRAIL_DIRECTIONAL_FALLBACK_GLOBAL": True,
    "GUARDRAIL_RESET_ON_TP": True,
    # F5: guarda automática de rollout live por desempeño reciente.
    "ROLLOUT_AUTO_GUARD_ENABLED": True,
    "ROLLOUT_AUTO_GUARD_LOOKBACK": 6,
    "ROLLOUT_AUTO_GUARD_MAX_SL": 4,
    "ROLLOUT_AUTO_GUARD_MIN_TRADES": 4,
    "ROLLOUT_AUTO_GUARD_WINDOW_HOURS": 24,

    # Fase 1 (2026-07-06) - Salidas Tempranas: shadow-mode experiments.
    # Todo nace apagado para ejecución real (*_LIVE=False) — solo evalúa y
    # loguea a logs/*.jsonl hasta activarse explícitamente por símbolo.
    "EARLY_EXIT_M1_ENABLED": True,
    "EARLY_EXIT_M1_LIVE": False,
    "EARLY_EXIT_M1_LIVE_SYMBOLS": [],
    "EARLY_EXIT_M1_LOOKBACK": 20,
    "EARLY_EXIT_M1_RVOL_MIN": 1.5,
    "EARLY_EXIT_M1_MIN_ADVERSE_PCT": 0.0015,
    "EARLY_EXIT_M1_COOLDOWN_MINUTES": 3,

    "BE_ADX_REVERSAL_ENABLED": True,
    "BE_ADX_REVERSAL_LIVE": False,
    "BE_ADX_REVERSAL_LIVE_SYMBOLS": [],
    "BE_ADX_REVERSAL_MIN_ADX": 25.0,
    "BE_ADX_REVERSAL_DI_MARGIN": 5.0,

    # TP/SL SWING_MODE — recalibrado 2026-07-06 con tools/analyze_mfe_mae_by_sl_multiple.py
    # (322 trades BTC/ETH ejecutados): con 5.0/6.5/10.0 el TP3 NUNCA se alcanzó
    # (0/322) y TP1 solo 15.5% de las veces. Nuevos valores ~p25/p50-p75/p90
    # del MFE real de los ganadores (expresado en distancia de SL implícita).
    "SWING_TP1_RR_MULT": 3.0,
    "SWING_TP2_RR_MULT": 4.5,
    "SWING_TP3_RR_MULT": 7.5,

    # A0: control de calidad/sobreejecución en live (recalibrado v28.4 Nivel 1)
    # Entry Burst: 3 entradas en 3 min (era 2 en 5min) — más flexible en rachas activas
    "DAY_MIN_EXEC_CONFIDENCE": 0.60,
    "ENTRY_BURST_GUARD_ENABLED": True,
    "ENTRY_BURST_WINDOW_MINUTES": 3,
    "ENTRY_BURST_MAX_ENTRIES": 3,
    "ENTRY_BURST_SCOPE": "LANE",  # LANE | GLOBAL
    "GROUP_EXPOSURE_GUARD_ENABLED": True,
    "GROUP_MAX_ACTIVE": {
        "GROUP_A": 3,
        "GROUP_B": 3,
        "GROUP_C": 3,
    },
    # A0: en alta volatilidad solo majors live; resto shadow
    "HIGH_VOL_SHADOW_ENABLED": True,
    "HIGH_VOL_ATR_PCT_THRESHOLD": 0.55,  # ATR% (puntos porcentuales)
    "HIGH_VOL_ALLOWLIST_SYMBOLS": ["BTCUSDT", "ETHUSDT", "SOLUSDT"],
    "HIGH_VOL_ENFORCE_DAY_MODE": True,
    "HIGH_VOL_ENFORCE_SWING_MODE": True,
    # A1: anti-chase para entradas tardías
    "ANTI_CHASE_ENABLED": True,
    "ANTI_CHASE_ATR_MULT": 0.80,
    "ANTI_CHASE_MIN_PCT": 0.0008,
    "ANTI_CHASE_MAX_PCT": 0.0035,
    "ANTI_CHASE_ENFORCE_DAY_MODE": True,
    # 2026-07-07: activado tras confirmar con datos reales que el quintil de
    # entradas más alejadas del VWAP (3.97%-12.66%) tiene 1.4% win rate en
    # SWING_MODE vs 10-17% en el resto (ver tools/analyze_hard_filters_predictive_value.py).
    "ANTI_CHASE_ENFORCE_SWING_MODE": True,
    # A2: sizing/leverage por lane
    "EXEC_LEVERAGE_DAY": 6,
    "EXEC_LEVERAGE_SWING": 8,
    "EXEC_MARGIN_PCT_DAY": 0.10,
    "EXEC_MARGIN_PCT_SWING": 0.10,
    "EXEC_MARGIN_PCT_MIN": 0.02,
    "EXEC_MARGIN_PCT_MAX": 0.12,
    "GUARDRAIL_SYMBOL_OVERRIDES": {
        "BTCUSDT": {
            "GUARDRAIL_MAX_SL_HIT_IN_LOOKBACK": 6,
            "GUARDRAIL_MIN_TRADES": 4,
        },
        "ETHUSDT": {
            "GUARDRAIL_MAX_SL_HIT_IN_LOOKBACK": 5,
            "GUARDRAIL_MIN_TRADES": 4,
        },
    },
    # F4: tuning fino DAY_MODE por símbolo para todo el universo activo.
    # Perfiles:
    # - P1 (majors): LIVE más estricto (menor tolerancia y ventana 24).
    # - P2 (alts líquidas): LIVE balanceado (ventana 30, tolerancia media).
    # - P3 (micro/noisy): SHADOW para VWAP secundario mientras se acumula evidencia.
    "DAY_SYMBOL_OVERRIDES": {
        # P1 - Majors
        "BTCUSDT": {
            "pullback_soft_override_max_ratio": 1.24,
            "pullback_soft_override_max_excess_pct": 0.00070,
            "pullback_soft_override_size_multiplier": 0.70,
            "ema200_near_override_adx_floor": 13.6,
            "dual_vwap_mode": "LIVE",
            "vwap_secondary_window": 24,
            "vwap_secondary_tolerance_pct": 0.00045,
        },
        "ETHUSDT": {
            "pullback_soft_override_max_ratio": 1.20,
            "pullback_soft_override_max_excess_pct": 0.00050,
            "pullback_soft_override_size_multiplier": 0.66,
            "ema200_near_override_adx_floor": 13.9,
            "dual_vwap_mode": "LIVE",
            "vwap_secondary_window": 24,
            "vwap_secondary_tolerance_pct": 0.00040,
        },
        "SOLUSDT": {
            "pullback_soft_override_max_ratio": 1.22,
            "pullback_soft_override_max_excess_pct": 0.00055,
            "pullback_soft_override_size_multiplier": 0.68,
            "ema200_near_override_adx_floor": 13.8,
            "dual_vwap_mode": "LIVE",
            "vwap_secondary_window": 24,
            "vwap_secondary_tolerance_pct": 0.00042,
        },
        "BNBUSDT": {
            "pullback_soft_override_max_ratio": 1.21,
            "pullback_soft_override_max_excess_pct": 0.00058,
            "pullback_soft_override_size_multiplier": 0.67,
            "ema200_near_override_adx_floor": 13.8,
            "dual_vwap_mode": "LIVE",
            "vwap_secondary_window": 24,
            "vwap_secondary_tolerance_pct": 0.00048,
        },
        "XRPUSDT": {
            "pullback_soft_override_max_ratio": 1.21,
            "pullback_soft_override_max_excess_pct": 0.00060,
            "pullback_soft_override_size_multiplier": 0.66,
            "ema200_near_override_adx_floor": 13.9,
            "dual_vwap_mode": "LIVE",
            "vwap_secondary_window": 24,
            "vwap_secondary_tolerance_pct": 0.00050,
        },
        "ADAUSDT": {
            "pullback_soft_override_max_ratio": 1.20,
            "pullback_soft_override_max_excess_pct": 0.00062,
            "pullback_soft_override_size_multiplier": 0.65,
            "ema200_near_override_adx_floor": 14.0,
            "dual_vwap_mode": "LIVE",
            "vwap_secondary_window": 24,
            "vwap_secondary_tolerance_pct": 0.00052,
        },
        "DOGEUSDT": {
            "pullback_soft_override_max_ratio": 1.20,
            "pullback_soft_override_max_excess_pct": 0.00064,
            "pullback_soft_override_size_multiplier": 0.65,
            "ema200_near_override_adx_floor": 14.0,
            "dual_vwap_mode": "LIVE",
            "vwap_secondary_window": 24,
            "vwap_secondary_tolerance_pct": 0.00055,
        },
        "TRXUSDT": {
            "pullback_soft_override_max_ratio": 1.20,
            "pullback_soft_override_max_excess_pct": 0.00062,
            "pullback_soft_override_size_multiplier": 0.65,
            "ema200_near_override_adx_floor": 14.0,
            "dual_vwap_mode": "LIVE",
            "vwap_secondary_window": 24,
            "vwap_secondary_tolerance_pct": 0.00054,
        },

        # P2 - Alts líquidas
        "AVAXUSDT": {
            "pullback_soft_override_max_ratio": 1.19,
            "pullback_soft_override_max_excess_pct": 0.00068,
            "pullback_soft_override_size_multiplier": 0.62,
            "ema200_near_override_adx_floor": 14.2,
            "dual_vwap_mode": "LIVE",
            "vwap_secondary_window": 30,
            "vwap_secondary_tolerance_pct": 0.00068,
        },
        "LINKUSDT": {
            "pullback_soft_override_max_ratio": 1.19,
            "pullback_soft_override_max_excess_pct": 0.00070,
            "pullback_soft_override_size_multiplier": 0.62,
            "ema200_near_override_adx_floor": 14.2,
            "dual_vwap_mode": "LIVE",
            "vwap_secondary_window": 30,
            "vwap_secondary_tolerance_pct": 0.00070,
        },
        "INJUSDT": {
            "pullback_soft_override_max_ratio": 1.18,
            "pullback_soft_override_max_excess_pct": 0.00074,
            "pullback_soft_override_size_multiplier": 0.60,
            "ema200_near_override_adx_floor": 14.4,
            "dual_vwap_mode": "LIVE",
            "vwap_secondary_window": 30,
            "vwap_secondary_tolerance_pct": 0.00075,
        },
        "SUIUSDT": {
            "pullback_soft_override_max_ratio": 1.18,
            "pullback_soft_override_max_excess_pct": 0.00076,
            "pullback_soft_override_size_multiplier": 0.60,
            "ema200_near_override_adx_floor": 14.4,
            "dual_vwap_mode": "LIVE",
            "vwap_secondary_window": 30,
            "vwap_secondary_tolerance_pct": 0.00078,
        },
        "NEARUSDT": {
            "pullback_soft_override_max_ratio": 1.18,
            "pullback_soft_override_max_excess_pct": 0.00078,
            "pullback_soft_override_size_multiplier": 0.60,
            "ema200_near_override_adx_floor": 14.5,
            "dual_vwap_mode": "LIVE",
            "vwap_secondary_window": 30,
            "vwap_secondary_tolerance_pct": 0.00080,
        },
        "XLMUSDT": {
            "pullback_soft_override_max_ratio": 1.18,
            "pullback_soft_override_max_excess_pct": 0.00080,
            "pullback_soft_override_size_multiplier": 0.59,
            "ema200_near_override_adx_floor": 14.5,
            "dual_vwap_mode": "LIVE",
            "vwap_secondary_window": 30,
            "vwap_secondary_tolerance_pct": 0.00082,
        },

        # P3 - Micro/noisy
        "SHIBUSDT": {
            "pullback_soft_override_max_ratio": 1.16,
            "pullback_soft_override_max_excess_pct": 0.00095,
            "pullback_soft_override_size_multiplier": 0.55,
            "ema200_near_override_adx_floor": 14.8,
            "dual_vwap_mode": "SHADOW",
            "vwap_secondary_window": 36,
            "vwap_secondary_tolerance_pct": 0.00110,
        },
        "PEPEUSDT": {
            "pullback_soft_override_max_ratio": 1.16,
            "pullback_soft_override_max_excess_pct": 0.00095,
            "pullback_soft_override_size_multiplier": 0.55,
            "ema200_near_override_adx_floor": 14.8,
            "dual_vwap_mode": "SHADOW",
            "vwap_secondary_window": 36,
            "vwap_secondary_tolerance_pct": 0.00110,
        },
        "BIGTIMEUSDT": {
            "pullback_soft_override_max_ratio": 1.17,
            "pullback_soft_override_max_excess_pct": 0.00090,
            "pullback_soft_override_size_multiplier": 0.56,
            "ema200_near_override_adx_floor": 14.7,
            "dual_vwap_mode": "SHADOW",
            "vwap_secondary_window": 36,
            "vwap_secondary_tolerance_pct": 0.00100,
        },
        "WUSDT": {
            "pullback_soft_override_max_ratio": 1.17,
            "pullback_soft_override_max_excess_pct": 0.00090,
            "pullback_soft_override_size_multiplier": 0.56,
            "ema200_near_override_adx_floor": 14.7,
            "dual_vwap_mode": "SHADOW",
            "vwap_secondary_window": 36,
            "vwap_secondary_tolerance_pct": 0.00100,
        },
    },
}

# Apply runtime overrides from settings.json (F5 panel)
EXECUTION_EXPERIMENTS.update(load_runtime_execution_overrides())

# Inject into Main Configs
DAY_CONFIG.update(ALPHA_COMMON_CONFIG)
BTC_DAY_CONFIG.update(ALPHA_COMMON_CONFIG)
