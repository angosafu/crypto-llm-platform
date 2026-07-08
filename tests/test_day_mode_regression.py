
import unittest
from unittest.mock import MagicMock, patch, ANY
import os
import sys
from datetime import datetime, timedelta

# Ensure backend modules can be imported
sys.path.append(os.getcwd())

from worker import worker_bot
from backend.app.config import DAY_CONFIG

class TestDayModeRegression(unittest.TestCase):
    
    def setUp(self):
        # Aisla estado global agregado en F2 (evita contaminación entre tests)
        worker_bot.LAST_EVAL_CANDLE_TS.clear()

        # Mock DB and Asset
        self.mock_db = MagicMock()
        self.mock_asset = MagicMock()
        self.mock_asset.symbol = "BTCUSDT"
        self.mock_asset.is_trading_active = True
        self.mock_asset.id = 1
        
        # Mock Data (PriceMinute)
        self.mock_rows = []
        base_ts = datetime(2026, 1, 1, 0, 0, 0)
        for i in range(500):
            pm = MagicMock()
            pm.open = 99.5 + i
            pm.close = 100.0 + i
            pm.high = 101.0 + i
            pm.low = 99.0 + i
            pm.volume = 1000.0
            pm.timestamp = base_ts + timedelta(minutes=i)
            self.mock_rows.append(pm)
            
        self.mock_db.query.return_value.filter.return_value.order_by.return_value.limit.return_value.all.return_value = self.mock_rows
        self.mock_db.query.return_value.filter.return_value.order_by.return_value.all.return_value = self.mock_rows
        # Mock last_signal to None so cooldown check passes
        self.mock_db.query.return_value.filter.return_value.filter.return_value.order_by.return_value.first.return_value = None
        
        # Mock Worker Dependencies
        worker_bot.okx_bot = MagicMock()
        worker_bot.risk_engine = MagicMock()
        
    @patch("worker.worker_bot.DynamicSettings.get_day_mode", return_value=False)
    @patch("worker.worker_bot.process_day_signal")
    @patch("worker.worker_bot._swing_guardrail_blocked", return_value=(False, ""))
    def test_legacy_mode_unchanged(self, mock_guardrail, mock_process_day, mock_get_day_mode):
        """
        Regression Test: If DAY_MODE=False, day logic is skipped 
        and legacy execute_order is called (Market).
        """
        print("\n🔵 Testing Legacy Mode (DAY_MODE=False)...")
        
        full_mock_config = {
            "trading_mode": "FUTURES", 
            "min_history": 400, 
            "fetch_limit": 1000, 
            "adx_strong_trend": 100,
            "counter_trend_penalty": 2.5, 
            "min_confidence_execute": 0.0, # OVERRIDE to force exec
            "score_divisor": 12.0,          
            "atr_threshold_pct": 0.0002, 
            "min_bb_width": 0.015,
            "chop_range_period": 30,
            "chop_min_range_pct": 0.002,
            "max_candle_body_atr": 5.0, 
            "min_delta_ratio": 0.6,
            "vol_expansion_factor": 1.2,
            "fvg_lookback": 50,
            "displacement_threshold": 0.002, 
            "max_dist_fvg_tap": 0.0015,
            "liquidity_scan_window": 30,
            "liquidity_zone_pct": 0.002,
            "ema_trend": 50,
            "ema_macro": 200,
            "mtf_ema_trend": 50, 
            "allowed_hours": list(range(24)), 
            "rsi_period": 14,
            "macd_fast": 12,
            "macd_slow": 26,
            "macd_signal": 9,
            "atr_period": 14,
            "sl_buffer_atr": 0.5, 
            "max_sl_pct": 0.015, 
            "tp1_ratio": 1.3,
            "tp2_ratio": 2.5,
            "tp3_ratio": 4.0,
            "min_confluence": 0.5,
            "min_confidence_store": 0.0, # OVERRIDE
            "cooldown_minutes": 15,
            "max_data_delay": 999999, # OVERRIDE
            "risk_engine_enabled": False, # OVERRIDE
            "cluster_limit_warning": 2,  
            "cluster_limit_critical": 4, 
            "bias_bull_adx_threshold": 25
        }
        
        structure_stub = {
            "swing_high": 100.0,
            "swing_low": 90.0,
            "is_displacement": True,
            "is_bos_up": True,
            "is_bos_down": False,
        }

        # Force confidence to trigger execution
        with patch("worker.worker_bot.CONFIG", full_mock_config), \
             patch("worker.worker_bot.PRIMARY_EXEC_THRESHOLD", 0.0), \
             patch("worker.worker_bot.calculate_percentile", return_value=0.0), \
             patch("worker.worker_bot.analyze_structure_institutional", return_value=structure_stub), \
             patch("worker.worker_bot.calculate_smart_orderflow", return_value=(1000.0, 1.0)), \
             patch("worker.worker_bot.get_smart_fvgs", return_value=[]), \
             patch("worker.worker_bot.StructureAnalyzer") as mock_sa:
             mock_sa.return_value.find_swings.return_value = []
             mock_sa.return_value.classify_structure.return_value = ([], "UPTREND")
             mock_sa.return_value.get_valid_trend_line.return_value = None
             worker_bot.generate_signal_for_asset(self.mock_db, self.mock_asset)
             
        # Assert processor NOT called
        mock_process_day.assert_not_called()
        
        # Assert OKX execute called (Legacy path)
        worker_bot.okx_bot.execute_order.assert_called()
        args, _ = worker_bot.okx_bot.execute_order.call_args
        payload = args[0]
        
        # Verify it's NOT a limit order
        self.assertNotEqual(payload.get("order_type"), "limit")
        print("✅ Legacy Mode verified: No Day Processor call, Standard Execution.")

    @patch("worker.worker_bot.DynamicSettings.get_day_mode", return_value=True)
    @patch("worker.worker_bot.process_day_signal")
    def test_day_mode_active(self, mock_process_day, mock_get_day_mode):
        """
        Feature Test: If DAY_MODE=True, day logic is CALLED.
        If approved, LIMIT order logic is used.
        """
        print("\n🟠 Testing Day Mode (DAY_MODE=True)...")
        
        # Mock Processor Response (Approved)
        mock_process_day.return_value = {
            "executed": True,
            "reason": "Test",
            "order_data": {
                "mode": "TP1_ONLY",
                "payload_a": {
                    "side": "LONG",
                    "order_type": "limit",
                    "price": 50000,
                    "sl_price": 49000,
                    "tp1_price": 51000,
                    "tp2_price": 52000,
                    "tp": 51000,
                    "clOrdId": "test_id"
                },
                "payload_b": None,
                "meta": {"regime": "MID"}
            }
        }
        
        full_mock_config = {
            "trading_mode": "FUTURES", 
            "min_history": 400, 
            "fetch_limit": 1000, 
            "adx_strong_trend": 100,
            "counter_trend_penalty": 2.5, 
            "min_confidence_execute": 0.0, # OVERRIDE to force exec
            "score_divisor": 12.0,          
            "atr_threshold_pct": 0.0002, 
            "min_bb_width": 0.015,
            "chop_range_period": 30,
            "chop_min_range_pct": 0.002,
            "max_candle_body_atr": 5.0, 
            "min_delta_ratio": 0.6,
            "vol_expansion_factor": 1.2,
            "fvg_lookback": 50,
            "displacement_threshold": 0.002, 
            "max_dist_fvg_tap": 0.0015,
            "liquidity_scan_window": 30,
            "liquidity_zone_pct": 0.002,
            "ema_trend": 50,
            "ema_macro": 200,
            "mtf_ema_trend": 50, 
            "allowed_hours": list(range(24)), 
            "rsi_period": 14,
            "macd_fast": 12,
            "macd_slow": 26,
            "macd_signal": 9,
            "atr_period": 14,
            "sl_buffer_atr": 0.5, 
            "max_sl_pct": 0.015, 
            "tp1_ratio": 1.3,
            "tp2_ratio": 2.5,
            "tp3_ratio": 4.0,
            "min_confluence": 0.5,
            "min_confidence_store": 0.0, # OVERRIDE
            "cooldown_minutes": 15,
            "max_data_delay": 999999, # OVERRIDE
            "risk_engine_enabled": False, # OVERRIDE
            "cluster_limit_warning": 2,  
            "cluster_limit_critical": 4, 
            "bias_bull_adx_threshold": 25
        }

        structure_stub = {
            "swing_high": 100.0,
            "swing_low": 90.0,
            "is_displacement": True,
            "is_bos_up": True,
            "is_bos_down": False,
        }

        with patch("worker.worker_bot.CONFIG", full_mock_config), \
             patch("worker.worker_bot.calculate_percentile", return_value=0.0), \
             patch("worker.worker_bot.analyze_structure_institutional", return_value=structure_stub), \
             patch("worker.worker_bot.calculate_smart_orderflow", return_value=(1000.0, 1.0)), \
             patch("worker.worker_bot.get_smart_fvgs", return_value=[]), \
             patch("worker.worker_bot.StructureAnalyzer") as mock_sa:
             mock_sa.return_value.find_swings.return_value = []
             mock_sa.return_value.classify_structure.return_value = ([], "UPTREND")
             mock_sa.return_value.get_valid_trend_line.return_value = None
             worker_bot.generate_signal_for_asset(self.mock_db, self.mock_asset)

        # Assert processor CALLED
        mock_process_day.assert_called_once()
        
        # Assert OKX called with LIMIT payload
        worker_bot.okx_bot.execute_order.assert_called()
        args, _ = worker_bot.okx_bot.execute_order.call_args
        payload = args[0]
        
        self.assertEqual(payload.get("order_type"), "limit")
        self.assertEqual(payload.get("price"), 50000)
        print("✅ Day Mode verified: Processor Called, Limit Order Constructed.")

if __name__ == "__main__":
    unittest.main()
