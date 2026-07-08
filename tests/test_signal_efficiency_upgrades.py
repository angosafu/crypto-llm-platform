from __future__ import annotations

import unittest
from datetime import datetime, timedelta
from unittest.mock import patch

from day_mode.filters import check_structure_gate, check_timing_filters, check_trend_quality
from day_mode.processor import _pullback_soft_override_allowed
from day_mode.risk import calculate_dynamic_sl_tp


def _mk_5m_candles(n: int = 220) -> list[dict]:
    candles = []
    price = 100.0
    for i in range(n):
        price += 0.03
        candles.append(
            {
                "timestamp": datetime(2026, 2, 20) + timedelta(minutes=5 * i),
                "open": price - 0.02,
                "high": price + 0.03,
                "low": price - 0.03,
                "close": price,
                "volume": 1000.0,
            }
        )
    return candles


def _mk_5m_candles_with_last_push(n: int = 240, push: float = 0.10) -> list[dict]:
    candles = _mk_5m_candles(n)
    last = candles[-1].copy()
    last["close"] = float(last["close"]) + push
    last["high"] = max(float(last["high"]), last["close"] + 0.02)
    last["open"] = min(float(last["open"]), last["close"] - 0.02)
    candles[-1] = last
    return candles


def _mk_1m_candles_for_vwap_override() -> list[dict]:
    candles = []
    base_ts = datetime(2026, 2, 20, 0, 0, 0)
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


class TestSignalEfficiencyUpgrades(unittest.TestCase):
    def test_structure_min_history_is_configurable(self):
        candles = _mk_5m_candles(150)
        cfg = {
            "ema_period": 20,
            "ema_fast": 50,
            "ema_macro": 200,
            "min_history_5m": 120,
            "day_ema20_pullback_pct": 1.0,
        }
        ok_res = check_structure_gate("ENTRY_LONG", candles, cfg, atr_5m=0.2, adx_15m=25.0)
        self.assertNotEqual(ok_res.get("reason_code"), "INSUFFICIENT_5M_HISTORY")

        cfg["min_history_5m"] = 200
        blocked = check_structure_gate("ENTRY_LONG", candles, cfg, atr_5m=0.2, adx_15m=25.0)
        self.assertEqual(blocked.get("reason_code"), "INSUFFICIENT_5M_HISTORY")

    def test_dynamic_bb_width_reduces_overblocking(self):
        candles = _mk_5m_candles(240)
        base_cfg = {
            "ema_fast": 50,
            "ema_macro": 200,
            "day_squeeze_min_pct": 0.0,
            "ema200_slope_min_pct": 0.0,
            "ema200_crosses_lookback": 30,
            "ema200_crosses_max": 999,
            "bb_width_min": 0.012,
            "quality_bb_width_atr_mult": 2.2,
            "quality_bb_width_min_floor": 0.0002,
            "quality_bb_width_min_cap": 0.0200,
            "quality_bb_width_dynamic_blend": 1.0,
        }

        cfg_static = dict(base_cfg)
        cfg_static["quality_dynamic_bb_width_enabled"] = False
        res_static = check_trend_quality(candles_5m=candles, atr_5m=0.02, config=cfg_static)
        self.assertFalse(res_static["allowed"])
        self.assertIn("CHOP_BB_WIDTH", res_static["reason"])

        cfg_dynamic = dict(base_cfg)
        cfg_dynamic["quality_dynamic_bb_width_enabled"] = True
        res_dynamic = check_trend_quality(candles_5m=candles, atr_5m=0.02, config=cfg_dynamic)
        self.assertTrue(res_dynamic["allowed"])

    def test_pullback_trend_slope_relax_unblocks_gradual_trend(self):
        candles = _mk_5m_candles_with_last_push()
        cfg_base = {
            "ema_period": 20,
            "ema_fast": 50,
            "ema_macro": 200,
            "min_history_5m": 200,
            "day_ema20_pullback_pct": 0.0018,
            "day_pullback_adaptive_enabled": True,
            "day_pullback_adx_mid": 20.0,
            "day_pullback_adx_strong": 30.0,
            "day_pullback_adx_mid_mult": 1.2,
            "day_pullback_adx_strong_mult": 1.6,
            "day_pullback_atr_pct_mult": 0.0,
            "day_pullback_cap_mult": 4.0,
            "day_pullback_trend_slope_relax_enabled": False,
        }

        blocked = check_structure_gate("ENTRY_LONG", candles, cfg_base, atr_5m=0.2, adx_15m=15.0)
        self.assertEqual(blocked.get("reason_code"), "PULLBACK_TOO_FAR")

        cfg_relax = dict(cfg_base)
        cfg_relax.update(
            {
                "day_pullback_trend_slope_relax_enabled": True,
                "day_pullback_trend_slope_relax_mult": 2.0,
                "day_pullback_trend_slope_min_ema50_long": 0.0,
                "day_pullback_trend_slope_min_ema200_long": 0.0,
            }
        )
        allowed = check_structure_gate("ENTRY_LONG", candles, cfg_relax, atr_5m=0.2, adx_15m=15.0)
        self.assertTrue(allowed["allowed"])
        self.assertTrue(allowed.get("metrics", {}).get("pullback_trend_relax_applied"))

    def test_vwap_secondary_divergence_can_be_overridden_by_primary_slope(self):
        candles = _mk_1m_candles_for_vwap_override()
        cfg = {
            "climax_atr_mult": 2.5,
            "min_trigger_range_atr": 0.05,
            "use_vwap_hold": True,
            "dual_vwap_enabled": True,
            "dual_vwap_mode": "LIVE",
            "dual_vwap_legacy_fallback_enabled": False,
            "vwap_primary_tolerance_pct": 0.0,
            "vwap_secondary_tf_minutes": 5,
            "vwap_secondary_window": 24,
            "vwap_secondary_tolerance_pct": 0.0,
            "vwap_secondary_block_class": "SOFT",
            "vwap_primary_slope_confirm_enabled": True,
            "vwap_primary_slope_lookback": 5,
            "vwap_primary_slope_min_long": 0.0,
            "vwap_primary_slope_max_short": 0.0,
            "vwap_primary_enforce_slope_on_entry": False,
            "vwap_secondary_allow_on_primary_slope": True,
            "use_ema_hold": False,
            "max_impulse_candles": 999,
            "vol_model_enabled": False,
        }
        res = check_timing_filters("ENTRY_LONG", candles, atr_5m=1.0, config=cfg)
        self.assertTrue(res["allowed"])
        self.assertEqual(res.get("shadow_event", {}).get("reason_code"), "TIMING_VWAP_SECONDARY_SLOPE_OVERRIDE")

    def test_pullback_soft_override_relaxes_more_in_strong_regime(self):
        st_gate = {
            "allowed": False,
            "reason_code": "PULLBACK_TOO_FAR",
            "block_class": "SOFT",
            "metrics": {
                "pullback_dist_pct": 0.00405,
                "pullback_limit_pct": 0.00300,
                "last_close": 100.0,
                "ema20": 99.8,
                "ema50": 99.5,
                "ema200": 99.0,
                "ema50_slope_pct": 0.00020,
                "ema200_slope_pct": 0.00010,
            },
        }
        cfg = {
            "enable_pullback_soft_override": True,
            "pullback_soft_override_adx_min": 18.0,
            "pullback_soft_override_max_ratio": 1.20,
            "pullback_soft_override_max_ratio_strong": 1.45,
            "pullback_soft_override_max_excess_pct": 0.00050,
            "pullback_soft_override_max_excess_pct_strong": 0.00160,
            "pullback_soft_override_require_macro_alignment": True,
            "pullback_soft_override_ema50_slope_min_long": 0.0,
            "pullback_soft_override_ema200_slope_min_long": 0.0,
            "continuation_adx_min": 24.0,
            "vol_model_enabled": False,
        }
        allowed, meta = _pullback_soft_override_allowed(
            signal_type="ENTRY_LONG",
            st_gate=st_gate,
            adx_15m=30.0,
            cfg=cfg,
            atr_5m=0.6,
        )
        self.assertTrue(allowed)
        self.assertTrue(meta.get("ratio_ok"))
        self.assertTrue(meta.get("excess_ok"))

    def test_mid_adx_uses_sliding_tp_split(self):
        cfg = {
            "rr_ratio_tp1": 1.4,
            "rr_ratio_tp2": 2.6,
            "sl_buffer_atr": 0.5,
            "tp_mid_split_enabled": True,
            "tp_mid_split_ratio_a": 0.8,
            "tp_mid_split_ratio_b": 0.2,
            "sl_buffer_dynamic_enabled": False,
        }
        with patch("day_mode.risk.get_config_for_symbol", return_value=cfg):
            res = calculate_dynamic_sl_tp(
                entry_price=100.0,
                side="LONG",
                atr_5m=1.0,
                symbol="ETHUSDT",
                adx_15m=25.0,
            )
        self.assertTrue(res["split_enabled"])
        self.assertEqual(res["tp_mode"], "TP1_PARTIAL_TP2_MID")
        self.assertAlmostEqual(res["split_ratios"][0], 0.8, places=4)
        self.assertAlmostEqual(res["split_ratios"][1], 0.2, places=4)

    def test_sl_buffer_scales_with_adx(self):
        cfg = {
            "rr_ratio_tp1": 1.4,
            "rr_ratio_tp2": 2.6,
            "sl_buffer_atr": 0.5,
            "sl_buffer_dynamic_enabled": True,
            "sl_buffer_adx_mid": 30.0,
            "sl_buffer_adx_strong": 35.0,
            "sl_buffer_atr_mult_mid": 1.2,
            "sl_buffer_atr_mult_strong": 1.4,
            "sl_buffer_atr_mult_cap": 2.0,
            "tp_mid_split_enabled": False,
        }
        with patch("day_mode.risk.get_config_for_symbol", return_value=cfg):
            res = calculate_dynamic_sl_tp(
                entry_price=2000.0,
                side="LONG",
                atr_5m=10.0,
                symbol="BTCUSDT",
                adx_15m=40.0,
            )
        # Base 0.5 * mult 1.4 => effective 0.7 ; SL distance = 7.0
        self.assertEqual(res["sl"], 1993.0)
        self.assertEqual(res["meta_sl_buffer_mode"], "dynamic")
        self.assertAlmostEqual(res["meta_sl_buffer_atr_effective"], 0.7, places=4)


if __name__ == "__main__":
    unittest.main()
