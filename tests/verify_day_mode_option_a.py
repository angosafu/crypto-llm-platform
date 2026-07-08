
import unittest
from unittest.mock import MagicMock, patch
import os
import sys

# Adjust path to find backend modules
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from day_mode.processor import process_day_signal
from day_mode.risk import calculate_dynamic_sl_tp
from backend.app.config import DAY_CONFIG, BTC_DAY_CONFIG

class TestDayModeOptionA(unittest.TestCase):

    def setUp(self):
        self.db = MagicMock()
        self.signal_data = {
            "symbol": "ETHUSDT",
            "signal": "ENTRY_LONG",
            "score_total": 15.0
        }
        # Mock candles
        self.candles_5m = [{'close': 2000 + i, 'open': 2000 + i - 1, 'high': 2000 + i + 1, 'low': 2000 + i - 2} for i in range(250)]
        self.candles_1m = [{'close': 2250, 'open': 2245, 'high': 2255, 'low': 2240} for _ in range(50)]
        self.atr_5m = 10.0

    @patch('day_mode.processor.check_structure_gate')
    @patch('day_mode.processor.check_trend_quality')
    @patch('day_mode.processor.check_timing_filters')
    @patch('day_mode.processor.check_session_limits')
    @patch('day_mode.processor.build_limit_order')
    def test_regime_strong_split(self, mock_entry, mock_sess, mock_tm, mock_ql, mock_st):
        """Test ADX >= 30 logic (Strong Split)"""
        print("\n--- Testing Strong Regime (ADX=35) ---")
        
        mock_st.return_value = {"allowed": True}
        mock_ql.return_value = {"allowed": True}
        mock_tm.return_value = {"allowed": True}
        mock_sess.return_value = {"allowed": True}
        mock_entry.return_value = {"price": 2250}
        
        adx = 35.0
        result = process_day_signal(self.db, self.signal_data, self.candles_1m, self.candles_5m, self.atr_5m, adx_15m=adx)
        
        self.assertTrue(result['executed'])
        plan = result['order_plan']
        print(f"Plan Mode: {plan['mode']}")
        print(f"Policy: {plan['meta']['policy']}")
        
        self.assertEqual(plan['mode'], "SPLIT")
        self.assertEqual(plan['meta']['policy'], "SPLIT_STRONG")
        self.assertIsNotNone(plan['payload_b'])


    @patch('day_mode.processor.check_structure_gate')
    @patch('day_mode.processor.check_trend_quality')
    @patch('day_mode.processor.check_timing_filters')
    @patch('day_mode.processor.check_session_limits')
    @patch('day_mode.processor.build_limit_order')
    def test_regime_mid_split(self, mock_entry, mock_sess, mock_tm, mock_ql, mock_st):
        """Test ADX 20-29 logic (Mid Split)"""
        print("\n--- Testing Mid Regime (ADX=25) ---")
        
        mock_st.return_value = {"allowed": True}
        mock_ql.return_value = {"allowed": True}
        mock_tm.return_value = {"allowed": True}
        mock_sess.return_value = {"allowed": True}
        mock_entry.return_value = {"price": 2250}

        adx = 25.0
        result = process_day_signal(self.db, self.signal_data, self.candles_1m, self.candles_5m, self.atr_5m, adx_15m=adx)
        
        self.assertTrue(result['executed'])
        plan = result['order_plan']
        self.assertEqual(plan['mode'], "SPLIT")
        self.assertEqual(plan['meta']['policy'], "SPLIT_MID") 

    @patch('day_mode.processor.check_structure_gate')
    @patch('day_mode.processor.check_trend_quality')
    @patch('day_mode.processor.check_timing_filters')
    @patch('day_mode.processor.check_session_limits')
    @patch('day_mode.processor.build_limit_order')
    def test_regime_weak_tp1_only(self, mock_entry, mock_sess, mock_tm, mock_ql, mock_st):
        """Test ADX < 20 logic (Weak TP1 Only)"""
        print("\n--- Testing Weak Regime (ADX=15) ---")
        
        mock_st.return_value = {"allowed": True}
        mock_ql.return_value = {"allowed": True}
        mock_tm.return_value = {"allowed": True}
        mock_sess.return_value = {"allowed": True}
        mock_entry.return_value = {"price": 2250}

        adx = 15.0
        result = process_day_signal(self.db, self.signal_data, self.candles_1m, self.candles_5m, self.atr_5m, adx_15m=adx)
        
        self.assertTrue(result['executed'])
        plan = result['order_plan']
        self.assertEqual(plan['mode'], "TP1_ONLY")
        self.assertTrue("TP1_ONLY_WEAK" in str(plan['meta']['policy']))
        self.assertIsNone(plan['payload_b'])

    def test_btc_override_risk(self):
        """Test BTC Config Override"""
        print("\n--- Testing BTC Config Override (Risk) ---")
        
        # We test the risk calculation specifically for BTC
        # BTC_DAY_CONFIG: rr_tp1=1.8, rr_tp2=3.0 (from config.py update)
        
        entry = 50000.0
        symbol = "BTCUSDT"
        atr_val = 100.0
        
        # From risk.py:
        # sl_dist = atr * 2.5
        # risk = sl_dist
        # tp1 = entry + (risk * rr_tp1)
        
        sl, tp1, tp2 = calculate_dynamic_sl_tp(entry, "LONG", atr_val, symbol)
        
        risk_amt = (atr_val * 2.5) # 250
        exp_tp1 = entry + (risk_amt * 1.8) # 50000 + 450 = 50450
        exp_tp2 = entry + (risk_amt * 3.0) # 50000 + 750 = 50750
        
        print(f"BTC Calc: TP1={tp1}, TP2={tp2}")
        self.assertAlmostEqual(tp1, exp_tp1, delta=5.0)
        self.assertAlmostEqual(tp2, exp_tp2, delta=5.0)

if __name__ == '__main__':
    unittest.main()
