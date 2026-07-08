
import unittest
import sys
import os
import math

# Adjust path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from day_mode.filters import check_trend_quality
from backend.app.config import DAY_CONFIG, DAY_CHOP_CONFIG

# Ensure DAY_CHOP_CONFIG is available or we patch it?
# The module imports it from config. We can mock it or assume it's there.
# It is there now.

class TestFiltersStep6(unittest.TestCase):
    def setUp(self):
        self.atr_5m = 10.0
        self.config = DAY_CONFIG.copy() # passed to function
        
    def _make_candles(self, prices):
        return [{'close': p, 'open': p, 'high': p, 'low': p} for p in prices]

    def test_basic_pass(self):
        # Create a nice trend
        # EMA200 needs ~200 candles? The function handles calculation.
        # We need enough candles for EMA calculation.
        # Helper generates 200 candles with a trend.
        prices = [100 + i*0.1 for i in range(300)] # Smooth uptrend
        candles = self._make_candles(prices)
        
        res = check_trend_quality(candles, self.atr_5m, self.config)
        print(f"Basic Trend: {res}")
        self.assertTrue(res['allowed'])

    def test_flat_slope_fail(self):
        print("\n--- Testing Flat Slope ---")
        # Generate 300 candles that are completely flat at the end
        # EMA200 will be flat.
        prices = [100 for _ in range(300)]
        candles = self._make_candles(prices)
        
        res = check_trend_quality(candles, self.atr_5m, self.config)
        print(f"Flat Result: {res}")
        self.assertFalse(res['allowed'])
        self.assertIn("Flat", res['reason'])

    def test_choppy_crosses_fail(self):
        print("\n--- Testing Choppy Crosses ---")
        # Generate stable EMA then price oscillates around it
        # 200 candles at 100 -> EMA200 = 100
        # Then 50 candles zig-zagging 101, 99, 101, 99...
        base = [100.0] * 200
        zigzag = []
        for i in range(50):
            zigzag.append(101.0 if i % 2 == 0 else 99.0)
            
        prices = base + zigzag
        candles = self._make_candles(prices)
        
        # Check logic: EMA200 will trail slightly but price crosses it every candle.
        # Max crosses default is 6. We have ~25 crosses here.
        
        res = check_trend_quality(candles, self.atr_5m, self.config)
        print(f"Choppy Result: {res}")
        self.assertFalse(res['allowed'])
        self.assertIn("Choppy", res['reason'])

    def test_bb_compression_fail(self):
        print("\n--- Testing BB Compression (Squeeze) ---")
        # Price is VERY stable, so StdDev is tiny.
        # BB Width < 0.012 (1.2%)
        # Price 100. Min Width 1.2% = 1.2
        # BB Width = 4 * StdDev. So StdDev must be < 0.3
        
        # Make prices with stddev ~0.1
        import random
        random.seed(42)
        base = [100.0 + random.uniform(-0.1, 0.1) for _ in range(300)]
        candles = self._make_candles(base)
        
        res = check_trend_quality(candles, self.atr_5m, self.config)
        print(f"Compression Result: {res}")
        self.assertFalse(res['allowed'])
        self.assertIn("Compressed", res['reason'])

if __name__ == '__main__':
    unittest.main()
