import unittest
import sys
import os

# Add project root to path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from worker.structure_analyzer import StructureAnalyzer

class TestStructureAnalyzer(unittest.TestCase):
    
    def setUp(self):
        self.analyzer = StructureAnalyzer()

    def test_find_swing_high(self):
        # 0   1   2   3   4   5   6
        # 10, 11, 12, 10, 9, 10, 11
        # Index 2 (12) is > 10,11 (left) and > 10,9 (right) -> Swing High
        highs = [10, 11, 12, 10, 9, 10] 
        # Need 2 left, 2 right. Index 2 needs indices 0,1 and 3,4.
        # Length 6. range(2, 4) -> checks index 2 and 3.
        # Index 2: 12 > 11, 10 AND 12 > 10, 9. YES.
        
        lows = [1, 1, 1, 1, 1, 1] # Irrelevant
        timestamps = [0, 1, 2, 3, 4, 5]
        
        swings = self.analyzer.find_swings(highs, lows, timestamps)
        
        # Expecting one High at index 2
        high_swings = [s for s in swings if s['type'] == 'HIGH']
        self.assertEqual(len(high_swings), 1)
        self.assertEqual(high_swings[0]['index'], 2)
        self.assertEqual(high_swings[0]['price'], 12)

    def test_find_swing_low(self):
        # 0   1   2   3   4
        # 10, 9,  5,  9,  10
        # Index 2 (5) < 10,9 (left) and < 9,10 (right) -> Swing Low
        highs = [20, 20, 20, 20, 20]
        lows = [10, 9, 5, 9, 10]
        timestamps = [0, 1, 2, 3, 4]
        
        swings = self.analyzer.find_swings(highs, lows, timestamps)
        
        low_swings = [s for s in swings if s['type'] == 'LOW']
        self.assertEqual(len(low_swings), 1)
        self.assertEqual(low_swings[0]['index'], 2)
        self.assertEqual(low_swings[0]['price'], 5)

    def test_classify_structure_uptrend(self):
        # Create a sequence of swings: L, H, HL, HH
        swings = [
            {'index': 1, 'price': 100, 'type': 'LOW', 'time': 1},
            {'index': 5, 'price': 110, 'type': 'HIGH', 'time': 5},
            {'index': 10, 'price': 105, 'type': 'LOW', 'time': 10}, # > 100 -> HL
            {'index': 15, 'price': 120, 'type': 'HIGH', 'time': 15}, # > 110 -> HH
        ]
        
        classified, phase = self.analyzer.classify_structure(swings)
        
        self.assertEqual(classified[0]['class'], 'L')
        self.assertEqual(classified[1]['class'], 'H')
        self.assertEqual(classified[2]['class'], 'HL')
        self.assertEqual(classified[3]['class'], 'HH')
        self.assertEqual(phase, "UPTREND")

    def test_classify_structure_downtrend(self):
        # Create a sequence: H, L, LH, LL
        swings = [
            {'index': 1, 'price': 120, 'type': 'HIGH', 'time': 1},
            {'index': 5, 'price': 100, 'type': 'LOW', 'time': 5},
            {'index': 10, 'price': 110, 'type': 'HIGH', 'time': 10}, # < 120 -> LH
            {'index': 15, 'price': 90, 'type': 'LOW', 'time': 15}, # < 100 -> LL
        ]
        
        classified, phase = self.analyzer.classify_structure(swings)
        
        self.assertEqual(classified[2]['class'], 'LH')
        self.assertEqual(classified[3]['class'], 'LL')
        self.assertEqual(phase, "DOWNTREND")

    def test_trend_line_uptrend_valid(self):
        # Linear uptrend: y = x + 10
        # Points: (0, 10), (1, 11), ... (10, 20)
        # Swings at 2 (12) and 6 (16)
        # Candles perfectly respecting the line
        
        closes = [10+i for i in range(20)]
        opens = [10+i + 0.5 for i in range(20)] # Opens above closes, body [10, 10.5]. MinBody = 10 >= Line(10).
        highs = [10+i + 1.0 for i in range(20)]
        lows = [10+i for i in range(20)] # Lows touch the line y=x+10 exactly if we pick points correctly
        
        # Let's say we have swings at index 5 (Price 15) and index 15 (Price 25)
        # Line eq: y = x + 10
        swings = [
            {'index': 5, 'price': 15, 'type': 'LOW', 'time': 5},
            {'index': 15, 'price': 25, 'type': 'LOW', 'time': 15}
        ]
        
        line = self.analyzer.get_valid_trend_line(swings, closes, opens, highs, lows, "UPTREND")
        
        self.assertIsNotNone(line)
        self.assertAlmostEqual(line['slope'], 1.0)
        self.assertAlmostEqual(line['intercept'], 10.0)
        # Should have many touches because Lows match the equation exactly
        self.assertTrue(line['touches'] >= 3) 

    def test_trend_line_broken(self):
        # Valid pivots but price crashes in the middle
        closes = [100] * 20
        opens = [100] * 20
        highs = [100] * 20
        lows = [100] * 20
        
        # Pivot 1 at 20, Pivot 2 at 10. Line y = 20.
        # But at index 5, price drops to 10
        closes[5] = 10
        opens[5] = 10
        
        swings = [
            {'index': 0, 'price': 20, 'type': 'LOW', 'time': 0}, # Pivot A
            {'index': 10, 'price': 20, 'type': 'LOW', 'time': 10} # Pivot B
        ]
        # Line between 0 and 10 is at y=20.
        # At index 5, close is 10. 10 < 20 -> Broken support.
        
        line = self.analyzer.get_valid_trend_line(swings, closes, opens, highs, lows, "UPTREND")
        
        self.assertIsNone(line)

if __name__ == '__main__':
    unittest.main()
