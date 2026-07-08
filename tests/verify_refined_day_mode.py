
import unittest
from unittest.mock import MagicMock, patch
import sys
import os

# Ad hoc path add
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from day_mode.processor import process_day_signal
from day_mode.risk import calculate_dynamic_sl_tp
from day_mode.filters import check_timing_filters
from backend.app.config import DAY_CONFIG, BTC_DAY_CONFIG, DAY_ADX_SPLIT_MIN, DAY_ADX_MIN_TRADE

class TestRefinedDayMode(unittest.TestCase):

    def setUp(self):
        self.mock_db = MagicMock()
        self.signal_data = {
            "symbol": "ETHUSDT",
            "signal": "ENTRY_LONG",
            "score_total": 10.0
        }
        # Fake candles for filters (minimal structure)
        self.candles_5m = [{'close': 100, 'open': 99, 'high': 101, 'low': 98, 'volume': 1000} for _ in range(200)]
        self.candles_1m = [{'close': 100, 'open': 99, 'high': 101, 'low': 98, 'volume': 100} for _ in range(50)]
        
        # Ensure filters pass
        # Align EMAs: 20 > 50 > 200 for LONG
        # We need check_structure_gate to pass. 
        # Price > EMA200
        # EMA50 > EMA200
        # Let's mock the filter functions to isolate logic tests first? 
        # Or just construct candles that pass. 
        # Constructing candles is tedious. Let's patch filters.

    @patch('day_mode.processor.check_structure_gate')
    @patch('day_mode.processor.check_trend_quality')
    @patch('day_mode.processor.check_timing_filters')
    @patch('day_mode.processor.check_session_limits')
    @patch('day_mode.processor.build_limit_order')
    def test_adx_regimes(self, mock_build, mock_session, mock_timing, mock_quality, mock_structure):
        # Setup mocks to return True
        mock_structure.return_value = {"allowed": True}
        mock_quality.return_value = {"allowed": True}
        mock_timing.return_value = {"allowed": True}
        mock_session.return_value = {"allowed": True}
        mock_build.return_value = {"price": 2000.0}

        # Case 1: ADX Strong (>= 30) -> Split Enabled
        res = process_day_signal(
            self.mock_db, self.signal_data, self.candles_1m, self.candles_5m, 
            atr_5m=10.0, adx_15m=35.0 # Strong
        )
        
        plan = res['order_plan']
        self.assertEqual(plan['mode'], "TP1_PARTIAL_TP2")
        self.assertIsNotNone(plan['payload_b'])
        self.assertEqual(plan['meta']['adx_regime'], "STRONG")
        self.assertEqual(plan['split_ratios'], (0.7, 0.3))

        # Case 2: ADX Mid (25) -> TP1 Only (Split Disabled per instruction)
        res = process_day_signal(
            self.mock_db, self.signal_data, self.candles_1m, self.candles_5m, 
            atr_5m=10.0, adx_15m=25.0
        )
        plan = res['order_plan']
        self.assertEqual(plan['mode'], "TP1_ONLY")
        self.assertIsNone(plan['payload_b'])
        self.assertEqual(plan['meta']['adx_regime'], "MID") # Log says MID, but mode is TP1
        self.assertEqual(plan['split_ratios'], (1.0, 0.0))

        # Case 3: ADX Weak (15) -> TP1 Only
        res = process_day_signal(
            self.mock_db, self.signal_data, self.candles_1m, self.candles_5m, 
            atr_5m=10.0, adx_15m=15.0
        )
        plan = res['order_plan']
        self.assertEqual(plan['mode'], "TP1_ONLY")
        self.assertIsNone(plan['payload_b'])
        self.assertEqual(plan['meta']['adx_regime'], "WEAK")

    
    def test_risk_logic_tp2_guarantee(self):
        # Direct test of calculate_dynamic_sl_tp
        # Strong ADX -> Split -> TP2 Must exist
        res = calculate_dynamic_sl_tp(
            entry_price=2000, side="LONG", atr_5m=10, symbol="ETHUSDT", 
            adx_15m=35, rr_ratio_tp1=1.5, rr_ratio_tp2=3.0
        )
        self.assertTrue(res['ok'])
        self.assertTrue(res['split_enabled'])
        self.assertGreater(res['tp2'], res['tp1'])
        
        # Test Correction: If RR_TP2 is 0.0 (Invalid), new logic FORCES correction to TP1 + 0.8
        # So Split SHOULD be enabled now.
        res = calculate_dynamic_sl_tp(
            entry_price=2000, side="LONG", atr_5m=10, symbol="ETHUSDT", 
            adx_15m=35, rr_ratio_tp1=1.5, rr_ratio_tp2=0.0
        )
        self.assertTrue(res['split_enabled'])
        # Expected forced RR: 1.5 + 0.8 = 2.3
        # Dist = 0.5 * 10 = 5.
        # TP2 = 2000 + (5 * 2.3) = 2000 + 11.5 = 2011.5
        self.assertEqual(res['tp2'], 2011.5)

    def test_filters_signature(self):
        # Verify check_timing_filters accepts atr_5m and config
        res = check_timing_filters(signal="ENTRY_LONG", candles_1m=self.candles_1m, atr_5m=5000.0, config=DAY_CONFIG) 
        # If signature was wrong, this would raise TypeError (got multiple values for argument...)
        self.assertIn("allowed", res)

    def test_sl_buffer_config(self):
        # Verify that risk calculation uses the sl_buffer_atr from config
        # Entry 2000, ATR 10, Buffer 0.5 -> SL dist 5 -> SL 1995
        res = calculate_dynamic_sl_tp(
            entry_price=2000, side="LONG", atr_5m=10, symbol="ETHUSDT", 
            adx_15m=35, rr_ratio_tp1=1.5, rr_ratio_tp2=3.0
        )
        # Default config is 0.5 * 10 = 5.0 distance
        self.assertEqual(res['sl'], 1995.0)

        # Mocking config inside risk module effectively requires patching get_config_for_symbol
        with patch('day_mode.risk.get_config_for_symbol') as mock_cfg:
            mock_cfg.return_value = {"sl_buffer_atr": 2.0, "rr_ratio_tp1": 1, "rr_ratio_tp2": 2} # High buffer
            res_custom = calculate_dynamic_sl_tp(
                entry_price=2000, side="LONG", atr_5m=10, symbol="ETHUSDT", 
                adx_15m=35, rr_ratio_tp1=1.5, rr_ratio_tp2=3.0
            )
            # Buffer 2.0 * 10 = 20.0 distance -> SL 1980
            self.assertEqual(res_custom['sl'], 1980.0)


    @patch('day_mode.risk.DAY_TP_MODE', 'TP1_PARTIAL_TP2')
    def test_tp2_strict_enforcement(self):
        # Case 1: rr_tp2 (1.0) <= rr_tp1 (1.4) -> Should force add +0.8
        # Entry 100, ATR 1, Buffer 0.5 -> SL 99.5 (Dist 0.5)
        # Default rr_tp1 1.4 -> 0.5*1.4 = 0.7 -> TP1 100.7
        # Input rr_tp2 1.0 -> would be 0.5 -> TP2 100.5 (Invalid for split if strictly > tp1)
        # Logic should force rr_tp2 = 1.4 + 0.8 = 2.2
        # New TP2 dist = 0.5 * 2.2 = 1.1 -> TP2 101.1
        
        res = calculate_dynamic_sl_tp(
            entry_price=100.0, side="LONG", atr_5m=1.0, symbol="ETHUSDT", 
            adx_15m=35, rr_ratio_tp1=1.4, rr_ratio_tp2=1.0
        )
        
        self.assertTrue(res['split_enabled'])
        self.assertEqual(res['tp_mode'], "TP1_PARTIAL_TP2")
        # SL is 99.5. Dist is 0.5.
        # TP1 = 100 + (0.5 * 1.4) = 100.70
        self.assertEqual(res['tp1'], 100.70)
        # TP2 should be 100 + (0.5 * (1.4 + 0.8)) = 100 + 1.1 = 101.10
        self.assertEqual(res['tp2'], 101.10)
        
    @patch('day_mode.risk.DAY_TP_MODE', 'TP1_ONLY')
    def test_tp1_only_mode_allows_null_tp2(self):
        # Even if ADX is strong, if global mode is TP1_ONLY (via some override or just checking logic flow)
        # Wait, pure logic says ADX dictates split. 
        # But we are testing the "cleanup" clause "if split_enabled and DAY_TP_MODE == TP1_PARTIAL_TP2"
        # If DAY_TP_MODE is TP1_ONLY, that block is skipped.
        # And allow default behavior (set tp2=0 if equal).
        pass

if __name__ == '__main__':
    unittest.main()
