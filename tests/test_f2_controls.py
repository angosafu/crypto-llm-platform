from __future__ import annotations

from datetime import datetime, timedelta
import tempfile
from unittest.mock import MagicMock, patch

from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from day_mode.filters import check_structure_gate, check_timing_filters
from day_mode.processor import (
    _alpha_governance_check,
    _cfg_with_day_symbol_overrides,
    _ema200_near_override_allowed,
    _is_guardrail_blocked,
    _pullback_soft_override_allowed,
    _resolve_dynamic_vwap_mode,
    _countertrend_guard_check,
)
from day_mode.session_guard import check_session_limits


def _mk_session():
    engine = create_engine("sqlite:///:memory:")
    Session = sessionmaker(bind=engine, autocommit=False, autoflush=False)
    session = Session()
    session.execute(
        text(
            """
            CREATE TABLE signal_performance (
                symbol TEXT,
                signal_type TEXT,
                outcome TEXT,
                execution_type TEXT,
                okx_order_id TEXT,
                okx_order_id_b TEXT,
                entry_time TEXT,
                closed_at TEXT
            )
            """
        )
    )
    session.commit()
    return session


def _insert_perf(
    session,
    symbol: str,
    signal_type: str,
    outcome: str,
    entry_dt: datetime,
    closed_dt: datetime | None = None,
):
    session.execute(
        text(
            """
            INSERT INTO signal_performance (
                symbol, signal_type, outcome, execution_type,
                okx_order_id, okx_order_id_b, entry_time, closed_at
            ) VALUES (
                :symbol, :signal_type, :outcome, 'DAY_MODE',
                :okx_order_id, NULL, :entry_time, :closed_at
            )
            """
        ),
        {
            "symbol": symbol,
            "signal_type": signal_type,
            "outcome": outcome,
            "okx_order_id": f"oid_{symbol}_{signal_type}_{entry_dt.timestamp()}",
            "entry_time": entry_dt.isoformat(sep=" "),
            "closed_at": (closed_dt or entry_dt).isoformat(sep=" "),
        },
    )
    session.commit()


def _mk_candles_for_pullback():
    candles = []
    price = 100.0
    for _ in range(210):
        price += 0.01
        candles.append({"open": price - 0.02, "high": price + 0.04, "low": price - 0.04, "close": price})
    for _ in range(10):
        price += 0.06
        candles.append({"open": price - 0.03, "high": price + 0.05, "low": price - 0.05, "close": price})
    return candles


def _mk_candles_for_ema200_edge(last_close: float, mid_close: float):
    closes = [100.0] * 151 + [mid_close] * 49 + [last_close]
    candles = []
    for c in closes:
        candles.append({"open": c, "high": c + 0.1, "low": c - 0.1, "close": c})
    return candles


def _mk_candles_for_dual_vwap_case() -> list[dict]:
    candles = []
    base_ts = datetime(2026, 2, 18, 0, 0, 0)

    # Tramo largo de precio bajo para que VWAP de sesión quede más abajo.
    for i in range(480):
        close = 100.0
        candles.append(
            {
                "timestamp": base_ts + timedelta(minutes=i),
                "open": close + 0.01,
                "high": close + 0.10,
                "low": close - 0.10,
                "close": close,
                "volume": 1.0,
            }
        )

    # Tramo reciente más alto para empujar VWAP secundario (rolling 5m) hacia arriba.
    for i in range(119):
        close = 110.0
        candles.append(
            {
                "timestamp": base_ts + timedelta(minutes=480 + i),
                "open": close + 0.01,
                "high": close + 0.10,
                "low": close - 0.10,
                "close": close,
                "volume": 1.0,
            }
        )

    # Última vela ligeramente por debajo de la referencia secundaria, pero sobre sesión.
    close = 108.0
    candles.append(
        {
            "timestamp": base_ts + timedelta(minutes=599),
            "open": close + 0.01,
            "high": close + 0.10,
            "low": close - 0.10,
            "close": close,
            "volume": 1.0,
        }
    )
    return candles


def _mk_candles_zero_volume_for_vwap_invalid() -> list[dict]:
    candles = []
    base_ts = datetime(2026, 2, 18, 0, 0, 0)
    for i in range(120):
        close = 100.0 + (i * 0.01)
        candles.append(
            {
                "timestamp": base_ts + timedelta(minutes=i),
                "open": close - 0.02,
                "high": close + 0.03,
                "low": close - 0.03,
                "close": close,
                "volume": 0.0,  # fuerza VWAP inválido (cum_vol=0)
            }
        )
    return candles


def test_guardrail_directional_reduce_overblocking():
    session = _mk_session()
    now = datetime.utcnow()

    for i in range(6):
        _insert_perf(
            session,
            symbol="BTCUSDT",
            signal_type="ENTRY_SHORT",
            outcome="SL_HIT",
            entry_dt=now - timedelta(hours=1, minutes=i),
        )
    for i, outcome in enumerate(["SL_HIT", "TP_HIT", "SL_HIT", "TP_HIT"]):
        _insert_perf(
            session,
            symbol="BTCUSDT",
            signal_type="ENTRY_LONG",
            outcome=outcome,
            entry_dt=now - timedelta(hours=8, minutes=i),
        )

    cfg = {
        "GUARDRAIL_ENABLED": True,
        "GUARDRAIL_LOOKBACK_TRADES": 6,
        "GUARDRAIL_MAX_SL_HIT_IN_LOOKBACK": 3,
        "GUARDRAIL_MIN_TRADES": 3,
        "GUARDRAIL_DIRECTIONAL": True,
        "GUARDRAIL_DIRECTIONAL_FALLBACK_GLOBAL": True,
        "GUARDRAIL_RESET_ON_TP": False,
        "GUARDRAIL_WINDOW_HOURS": 24,
    }

    blocked_long, _ = _is_guardrail_blocked(session, "BTCUSDT", "ENTRY_LONG", cfg)
    blocked_short, _ = _is_guardrail_blocked(session, "BTCUSDT", "ENTRY_SHORT", cfg)

    assert blocked_long is False
    assert blocked_short is True


def test_guardrail_global_fallback_when_directional_sample_is_low():
    session = _mk_session()
    now = datetime.utcnow()

    for i in range(6):
        _insert_perf(
            session,
            symbol="ETHUSDT",
            signal_type="ENTRY_SHORT",
            outcome="SL_HIT",
            entry_dt=now - timedelta(hours=1, minutes=i),
        )
    _insert_perf(
        session,
        symbol="ETHUSDT",
        signal_type="ENTRY_LONG",
        outcome="TP_HIT",
        entry_dt=now - timedelta(hours=10),
    )

    cfg = {
        "GUARDRAIL_ENABLED": True,
        "GUARDRAIL_LOOKBACK_TRADES": 6,
        "GUARDRAIL_MAX_SL_HIT_IN_LOOKBACK": 4,
        "GUARDRAIL_MIN_TRADES": 3,
        "GUARDRAIL_DIRECTIONAL": True,
        "GUARDRAIL_DIRECTIONAL_FALLBACK_GLOBAL": True,
        "GUARDRAIL_RESET_ON_TP": False,
        "GUARDRAIL_WINDOW_HOURS": 24,
    }
    blocked, reason = _is_guardrail_blocked(session, "ETHUSDT", "ENTRY_LONG", cfg)
    assert blocked is True
    assert "global_fallback" in reason


def test_session_guard_directional_window_is_adaptive_by_adx():
    session = _mk_session()
    now = datetime.utcnow()

    _insert_perf(
        session,
        symbol="BTCUSDT",
        signal_type="ENTRY_LONG",
        outcome="TP_HIT",
        entry_dt=now - timedelta(hours=2),
    )

    cfg = {
        "enforce_max_trades_per_day": False,
        "cooldown_on_sl_enabled": False,
        "directional_cooldown_enabled": True,
        "directional_cooldown_hours": 6.0,
        "directional_cooldown_hours_mid": 3.0,
        "directional_cooldown_hours_strong": 1.0,
        "directional_cooldown_adx_mid": 20.0,
        "directional_cooldown_adx_strong": 30.0,
    }

    blocked_low = check_session_limits(session, None, "BTCUSDT", "ENTRY_LONG", adx_15m=15.0, cfg=cfg)
    allowed_high = check_session_limits(session, None, "BTCUSDT", "ENTRY_LONG", adx_15m=35.0, cfg=cfg)

    assert blocked_low["allowed"] is False
    assert "Directional Limit" in blocked_low["reason"]
    assert allowed_high["allowed"] is True


def test_pullback_too_far_becomes_adaptive_in_strong_regime():
    candles = _mk_candles_for_pullback()
    cfg = {
        "ema_period": 20,
        "ema_fast": 50,
        "ema_macro": 200,
        "day_ema20_pullback_pct": 0.0010,
        "day_pullback_adaptive_enabled": True,
        "day_pullback_adx_mid": 20.0,
        "day_pullback_adx_strong": 30.0,
        "day_pullback_adx_mid_mult": 1.5,
        "day_pullback_adx_strong_mult": 3.0,
        "day_pullback_atr_pct_mult": 0.6,
        "day_pullback_cap_mult": 8.0,
    }

    low_regime = check_structure_gate("ENTRY_LONG", candles, cfg, atr_5m=0.15, adx_15m=12.0)
    high_regime = check_structure_gate("ENTRY_LONG", candles, cfg, atr_5m=0.8, adx_15m=35.0)

    assert low_regime["allowed"] is False
    assert "PULLBACK_TOO_FAR" in low_regime["reason"]
    assert high_regime["allowed"] is True


def test_structure_mismatch_ema200_near_is_soft_block():
    candles = _mk_candles_for_ema200_edge(last_close=99.7, mid_close=99.4)
    cfg = {
        "ema_period": 20,
        "ema_fast": 50,
        "ema_macro": 200,
        "ema200_soft_override_enabled": True,
        "ema200_soft_override_max_dist_pct": 0.0035,
        "ema200_soft_override_require_ema50_side": True,
        "day_ema20_pullback_pct": 0.0015,
        "day_pullback_adaptive_enabled": True,
    }
    res = check_structure_gate("ENTRY_LONG", candles, cfg, atr_5m=0.15, adx_15m=18.0)

    assert res["allowed"] is False
    assert res["reason_code"] == "STRUCTURE_MISMATCH_EMA200_NEAR"
    assert res["block_class"] == "SOFT"


def test_structure_mismatch_ema200_far_remains_hard_block():
    candles = _mk_candles_for_ema200_edge(last_close=98.0, mid_close=99.0)
    cfg = {
        "ema_period": 20,
        "ema_fast": 50,
        "ema_macro": 200,
        "ema200_soft_override_enabled": True,
        "ema200_soft_override_max_dist_pct": 0.0035,
        "ema200_soft_override_require_ema50_side": True,
        "day_ema20_pullback_pct": 0.0015,
        "day_pullback_adaptive_enabled": True,
    }
    res = check_structure_gate("ENTRY_LONG", candles, cfg, atr_5m=0.15, adx_15m=18.0)

    assert res["allowed"] is False
    assert res["reason_code"] == "STRUCTURE_MISMATCH_EMA200"
    assert res["block_class"] == "HARD"


def test_alpha_governance_allows_soft_ema200_near_override():
    db = MagicMock()
    alpha_signal = {"signal_type": "ENTRY_LONG"}
    cfg = {
        "alpha_mandatory_filters": ["structure"],
        "alpha_bypass_filters": ["quality", "timing", "session_guard"],
        "enable_ema200_near_override": True,
        "ema200_near_override_adx_min": 15.0,
    }
    candles_1m = [{"open": 1, "high": 1, "low": 1, "close": 1, "volume": 1}]
    candles_5m = candles_1m * 220

    with patch(
        "day_mode.processor.check_structure_gate",
        return_value={
            "allowed": False,
            "reason": "STRUCTURE_MISMATCH_EMA200_NEAR (Price < EMA200 by 0.0015)",
            "reason_code": "STRUCTURE_MISMATCH_EMA200_NEAR",
            "block_class": "SOFT",
        },
    ):
        allowed, reason = _alpha_governance_check(
            db=db,
            symbol="BTCUSDT",
            alpha_signal=alpha_signal,
            candles_1m=candles_1m,
            candles_5m=candles_5m,
            atr_5m=1.0,
            adx_15m=18.0,
            cfg=cfg,
        )
    assert allowed is True
    assert reason == "ALPHA_GOV_OVERRIDE_EMA200_NEAR"


def test_alpha_governance_allows_ema200_near_with_relaxed_adx_when_dist_is_tight():
    db = MagicMock()
    alpha_signal = {"signal_type": "ENTRY_LONG"}
    cfg = {
        "alpha_mandatory_filters": ["structure"],
        "alpha_bypass_filters": ["quality", "timing", "session_guard"],
        "enable_ema200_near_override": True,
        "ema200_near_override_adx_min": 15.0,
        "ema200_near_override_adx_relax_enabled": True,
        "ema200_near_override_adx_relax_dist_pct": 0.0018,
        "ema200_near_override_adx_relax": 1.3,
        "ema200_near_override_adx_floor": 13.7,
        "ema200_near_override_slope_guard_enabled": True,
        "ema200_near_override_ema50_slope_min_long": -0.0002,
        "ema200_near_override_ema200_slope_min_long": -0.00012,
    }
    candles_1m = [{"open": 1, "high": 1, "low": 1, "close": 1, "volume": 1}]
    candles_5m = candles_1m * 220

    with patch(
        "day_mode.processor.check_structure_gate",
        return_value={
            "allowed": False,
            "reason": "STRUCTURE_MISMATCH_EMA200_NEAR (Price < EMA200 by 0.0013)",
            "reason_code": "STRUCTURE_MISMATCH_EMA200_NEAR",
            "block_class": "SOFT",
            "metrics": {
                "ema200_dist_pct": 0.0013,
                "ema50_slope_pct": 0.0004,
                "ema200_slope_pct": 0.0001,
            },
        },
    ):
        allowed, reason = _alpha_governance_check(
            db=db,
            symbol="BTCUSDT",
            alpha_signal=alpha_signal,
            candles_1m=candles_1m,
            candles_5m=candles_5m,
            atr_5m=1.0,
            adx_15m=13.94,
            cfg=cfg,
        )
    assert allowed is True
    assert reason == "ALPHA_GOV_OVERRIDE_EMA200_NEAR"


def test_pullback_soft_override_allows_near_excess_for_long_mid_adx():
    cfg = {
        "enable_pullback_soft_override": True,
        "pullback_soft_override_adx_min": 19.0,
        "pullback_soft_override_max_ratio": 1.22,
        "pullback_soft_override_max_excess_pct": 0.00060,
        "pullback_soft_override_require_macro_alignment": True,
        "pullback_soft_override_ema50_slope_min_long": -0.00005,
        "pullback_soft_override_ema200_slope_min_long": -0.00008,
    }
    st_gate = {
        "reason_code": "PULLBACK_TOO_FAR",
        "block_class": "SOFT",
        "metrics": {
            "pullback_dist_pct": 0.0024,
            "pullback_limit_pct": 0.0022,
            "ema50": 67772.49,
            "ema200": 67712.12,
            "ema50_slope_pct": 0.00030,
            "ema200_slope_pct": 0.00006,
        },
    }
    allowed, meta = _pullback_soft_override_allowed(
        signal_type="ENTRY_LONG",
        st_gate=st_gate,
        adx_15m=20.12,
        cfg=cfg,
    )
    assert allowed is True
    assert meta["ratio_ok"] is True
    assert meta["excess_ok"] is True
    assert meta["macro_ok"] is True


def test_pullback_soft_override_blocks_far_excess():
    cfg = {
        "enable_pullback_soft_override": True,
        "pullback_soft_override_adx_min": 19.0,
        "pullback_soft_override_max_ratio": 1.22,
        "pullback_soft_override_max_excess_pct": 0.00060,
    }
    st_gate = {
        "reason_code": "PULLBACK_TOO_FAR",
        "block_class": "SOFT",
        "metrics": {
            "pullback_dist_pct": 0.0036,
            "pullback_limit_pct": 0.0022,
            "ema50": 68056.01,
            "ema200": 67838.79,
            "ema50_slope_pct": 0.00031,
            "ema200_slope_pct": 0.00010,
        },
    }
    allowed, meta = _pullback_soft_override_allowed(
        signal_type="ENTRY_LONG",
        st_gate=st_gate,
        adx_15m=25.16,
        cfg=cfg,
    )
    assert allowed is False
    assert meta["ratio_ok"] is False or meta["excess_ok"] is False


def test_ema200_near_override_uses_dynamic_adx_floor():
    cfg = {
        "enable_ema200_near_override": True,
        "ema200_near_override_adx_min": 16.0,
        "ema200_near_override_adx_relax_enabled": True,
        "ema200_near_override_adx_relax_dist_pct": 0.0015,
        "ema200_near_override_adx_relax": 1.0,
        "ema200_near_override_adx_floor": 13.8,
        "vol_model_enabled": True,
        "vol_model_dynamic_adx_floor_enabled": True,
        "adx_floor_base": 13.0,
        "adx_volatility_multiplier": 3.0,
        "adx_floor_min": 12.5,
        "adx_floor_max": 18.0,
    }
    st_gate = {
        "reason_code": "STRUCTURE_MISMATCH_EMA200_NEAR",
        "block_class": "SOFT",
        "metrics": {
            "ema200_dist_pct": 0.0012,
            "ema50_slope_pct": 0.00030,
            "ema200_slope_pct": 0.00008,
            "last_close": 100.0,
        },
    }
    allowed, meta = _ema200_near_override_allowed(
        signal_type="ENTRY_LONG",
        st_gate=st_gate,
        adx_15m=15.1,
        cfg=cfg,
        atr_5m=0.8,
    )
    assert allowed is False
    assert meta["adx_floor"] > meta["adx_floor_static"]
    assert isinstance(meta.get("adx_floor_meta"), dict)
    assert meta["adx_floor_meta"]["mode"] == "dynamic"


def test_pullback_soft_override_uses_dynamic_excess_cap():
    cfg = {
        "enable_pullback_soft_override": True,
        "pullback_soft_override_adx_min": 19.0,
        "pullback_soft_override_max_ratio": 1.25,
        "pullback_soft_override_max_excess_pct": 0.00020,
        "pullback_soft_override_require_macro_alignment": True,
        "vol_model_enabled": True,
        "vol_model_dynamic_pullback_excess_enabled": True,
        "pullback_excess_atr_mult": 0.35,
        "pullback_excess_min_pct": 0.00030,
        "pullback_excess_max_pct": 0.00180,
    }
    st_gate = {
        "reason_code": "PULLBACK_TOO_FAR",
        "block_class": "SOFT",
        "metrics": {
            "pullback_dist_pct": 0.0024,
            "pullback_limit_pct": 0.0020,
            "last_close": 100.0,
            "ema50": 101.0,
            "ema200": 99.0,
            "ema50_slope_pct": 0.00025,
            "ema200_slope_pct": 0.00005,
        },
    }
    allowed, meta = _pullback_soft_override_allowed(
        signal_type="ENTRY_LONG",
        st_gate=st_gate,
        adx_15m=22.0,
        cfg=cfg,
        atr_5m=0.15,
    )
    assert allowed is True
    assert meta["max_excess_pct"] > meta["max_excess_static_pct"]
    assert isinstance(meta.get("max_excess_meta"), dict)
    assert meta["max_excess_meta"]["mode"] == "dynamic"


def test_dynamic_vwap_mode_switches_shadow_live_with_atr():
    with tempfile.TemporaryDirectory() as tmp_dir:
        cfg = {
            "vol_model_enabled": True,
            "vol_model_dynamic_vwap_mode_enabled": True,
            "vol_shadow_on_atr_pct": 0.50,
            "vol_shadow_off_atr_pct": 0.35,
            "vol_shadow_confirm_bars": 1,
            "vol_shadow_min_dwell_min": 0,
            "vol_shadow_smoothing_alpha": 1.0,
            "vol_state_file": f"{tmp_dir}/vol_state.json",
            "vol_mode_default": "LIVE",
        }
        mode_shadow, meta_shadow = _resolve_dynamic_vwap_mode(
            symbol="SOLUSDT",
            cfg=cfg,
            atr_5m=0.7,
            reference_price=100.0,
            fallback_mode="LIVE",
        )
        mode_live, meta_live = _resolve_dynamic_vwap_mode(
            symbol="SOLUSDT",
            cfg=cfg,
            atr_5m=0.2,
            reference_price=100.0,
            fallback_mode=mode_shadow,
        )

    assert mode_shadow == "SHADOW"
    assert mode_live == "LIVE"
    assert meta_shadow["mode_source"] == "dynamic"
    assert meta_live["mode_source"] == "dynamic"


def test_countertrend_guard_blocks_short_when_bull_context():
    candles = []
    price = 100.0
    # Serie creciente para asegurar contexto bull (EMA50 por encima EMA200).
    for _ in range(230):
        price += 0.2
        candles.append({"open": price - 0.1, "high": price + 0.2, "low": price - 0.2, "close": price})

    cfg = {
        "countertrend_guard_enabled": True,
        "countertrend_guard_adx_min": 19.0,
        "countertrend_guard_transition_gap_max_pct": 0.0018,
        "countertrend_guard_block_short_in_bull": True,
        "countertrend_guard_block_long_in_bear": False,
    }
    res = _countertrend_guard_check("ENTRY_SHORT", candles, adx_15m=24.0, cfg=cfg)
    assert res["allowed"] is False
    assert res["reason_code"] == "COUNTERTREND_SHORT_BLOCK_BULL"
    assert isinstance(res.get("metrics"), dict)


def test_countertrend_guard_allows_long_when_bull_context():
    candles = []
    price = 100.0
    for _ in range(230):
        price += 0.2
        candles.append({"open": price - 0.1, "high": price + 0.2, "low": price - 0.2, "close": price})

    cfg = {
        "countertrend_guard_enabled": True,
        "countertrend_guard_adx_min": 19.0,
        "countertrend_guard_block_short_in_bull": True,
        "countertrend_guard_block_long_in_bear": False,
    }
    res = _countertrend_guard_check("ENTRY_LONG", candles, adx_15m=24.0, cfg=cfg)
    assert res["allowed"] is True
    assert res["reason_code"] == "COUNTERTREND_OK"


def test_day_symbol_overrides_apply_only_to_target_symbol():
    cfg = {
        "pullback_soft_override_max_ratio": 1.18,
        "DAY_SYMBOL_OVERRIDES": {
            "BTCUSDT": {
                "pullback_soft_override_max_ratio": 1.24,
                "ema200_near_override_adx_floor": 13.6,
            },
        },
    }

    btc_cfg = _cfg_with_day_symbol_overrides("BTCUSDT", cfg)
    assert btc_cfg["pullback_soft_override_max_ratio"] == 1.24
    assert btc_cfg["ema200_near_override_adx_floor"] == 13.6
    assert btc_cfg["_day_symbol_override_applied"] is True
    assert "pullback_soft_override_max_ratio" in btc_cfg["_day_symbol_override_keys"]

    eth_cfg = _cfg_with_day_symbol_overrides("ETHUSDT", cfg)
    assert eth_cfg["pullback_soft_override_max_ratio"] == 1.18
    assert "_day_symbol_override_applied" not in eth_cfg


def test_timing_dual_vwap_shadow_marks_secondary_divergence_without_block():
    candles_1m = _mk_candles_for_dual_vwap_case()
    cfg = {
        "use_vwap_hold": True,
        "use_ema_hold": False,
        "max_impulse_candles": 10000,
        "dual_vwap_enabled": True,
        "dual_vwap_mode": "SHADOW",
        "vwap_secondary_tf_minutes": 5,
        "vwap_secondary_window": 24,
        "vwap_primary_tolerance_pct": 0.0,
        "vwap_secondary_tolerance_pct": 0.0,
    }
    res = check_timing_filters(
        signal="ENTRY_LONG",
        candles_1m=candles_1m,
        atr_5m=1.0,
        config=cfg,
    )
    assert res["allowed"] is True
    assert res["reason_code"] == "TIMING_OK"
    assert isinstance(res.get("shadow_event"), dict)
    assert res["shadow_event"]["reason_code"] == "TIMING_VWAP_SECONDARY_DIVERGENCE_SHADOW"


def test_timing_dual_vwap_live_blocks_secondary_divergence():
    candles_1m = _mk_candles_for_dual_vwap_case()
    cfg = {
        "use_vwap_hold": True,
        "use_ema_hold": False,
        "max_impulse_candles": 10000,
        "dual_vwap_enabled": True,
        "dual_vwap_mode": "LIVE",
        "vwap_secondary_tf_minutes": 5,
        "vwap_secondary_window": 24,
        "vwap_primary_tolerance_pct": 0.0,
        "vwap_secondary_tolerance_pct": 0.0,
        "vwap_secondary_block_class": "SOFT",
    }
    res = check_timing_filters(
        signal="ENTRY_LONG",
        candles_1m=candles_1m,
        atr_5m=1.0,
        config=cfg,
    )
    assert res["allowed"] is False
    assert res["reason_code"] == "TIMING_VWAP_SECONDARY_DIVERGENCE"
    assert res["block_class"] == "SOFT"


def test_timing_dual_vwap_invalid_data_blocks_without_legacy_fallback():
    candles_1m = _mk_candles_zero_volume_for_vwap_invalid()
    cfg = {
        "use_vwap_hold": True,
        "use_ema_hold": False,
        "max_impulse_candles": 10000,
        "dual_vwap_enabled": True,
        "dual_vwap_mode": "LIVE",
        "dual_vwap_legacy_fallback_enabled": False,
        "vwap_secondary_tf_minutes": 5,
        "vwap_secondary_window": 24,
    }
    res = check_timing_filters(
        signal="ENTRY_LONG",
        candles_1m=candles_1m,
        atr_5m=0.1,
        config=cfg,
    )
    assert res["allowed"] is False
    assert res["reason_code"] == "TIMING_VWAP_DATA_INVALID"
    assert res["block_class"] == "HARD"


def test_timing_dual_vwap_invalid_data_can_use_legacy_fallback_when_enabled():
    candles_1m = _mk_candles_zero_volume_for_vwap_invalid()
    cfg = {
        "use_vwap_hold": True,
        "use_ema_hold": False,
        "max_impulse_candles": 10000,
        "dual_vwap_enabled": True,
        "dual_vwap_mode": "LIVE",
        "dual_vwap_legacy_fallback_enabled": True,
        "vwap_secondary_tf_minutes": 5,
        "vwap_secondary_window": 24,
    }
    res = check_timing_filters(
        signal="ENTRY_LONG",
        candles_1m=candles_1m,
        atr_5m=0.1,
        config=cfg,
    )
    # Con fallback legacy habilitado y VWAP=0 (volumen 0), no bloquea por VWAP.
    assert res["allowed"] is True
    assert res["reason_code"] == "TIMING_OK"
    assert res["metrics"]["vwap_mode"] == "DUAL_FALLBACK_LEGACY"


def test_alpha_governance_enforces_mandatory_structure():
    db = MagicMock()
    alpha_signal = {"signal_type": "ENTRY_LONG"}
    cfg = {
        "alpha_mandatory_filters": ["structure", "session_guard"],
        "alpha_bypass_filters": ["quality", "timing"],
    }
    candles_1m = [{"open": 1, "high": 1, "low": 1, "close": 1, "volume": 1}]
    candles_5m = candles_1m * 220

    with patch("day_mode.processor.check_structure_gate", return_value={"allowed": False, "reason": "X"}):
        allowed, reason = _alpha_governance_check(
            db=db,
            symbol="BTCUSDT",
            alpha_signal=alpha_signal,
            candles_1m=candles_1m,
            candles_5m=candles_5m,
            atr_5m=1.0,
            adx_15m=30.0,
            cfg=cfg,
        )
    assert allowed is False
    assert "ALPHA_GOV_BLOCK(structure)" in reason
