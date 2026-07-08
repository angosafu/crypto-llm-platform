
import unittest
import sys
import os
from unittest.mock import MagicMock, patch

# Adjust path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from worker.okx_client import OKXClient



class TestStep7Persistence(unittest.TestCase):
    @patch('worker.okx_client.ccxt.okx')
    @patch('os.getenv')
    def setUp(self, mock_getenv, mock_ccxt):
        # Mock env vars
        mock_getenv.return_value = "dummy"
        
        # Mock ccxt exchange object
        mock_exchange = MagicMock()
        mock_ccxt.return_value = mock_exchange
        
        # Instantiate
        self.client = OKXClient(dry_run=True)
        # Mock execute_order to return success (so we don't use the mock_exchange.create_order)
        self.client.execute_order = MagicMock()

    def test_okx_client_split_success(self):
        print("\n--- Testing OKX Client Split Success Structure ---")
        # Setup mocks to return order IDs
        self.client.execute_order.side_effect = [
            {"code": "0", "id": "ORDER_A_123", "message": ""}, # First call (A)
            {"code": "0", "id": "ORDER_B_456", "message": ""}  # Second call (B)
        ]
        
        payload_a = {"symbol": "BTC-USDT", "side": "buy", "sz": "1"}
        payload_b = {"symbol": "BTC-USDT", "side": "buy", "sz": "0.5"}
        
        res = self.client.execute_split_order(payload_a, payload_b)
        
        print(f"Result: {res}")
        self.assertEqual(res["status"], "split_success")
        self.assertIn("order_a", res)
        self.assertIn("order_b", res)
        self.assertEqual(res["order_a"]["id"], "ORDER_A_123")
        self.assertEqual(res["order_b"]["id"], "ORDER_B_456")
        self.assertIn("B:ORDER_B_456", res["details"])

    def test_okx_client_partial_success(self):
        print("\n--- Testing OKX Client Partial Success (A OK, B Fail) ---")
        # Setup mocks: A succeeds, B fails
        self.client.execute_order.side_effect = [
            {"code": "0", "id": "ORDER_A_789", "message": ""}, 
            {"code": "1", "message": "Insufficient balance"} 
        ]
        
        payload_a = {"symbol": "BTC-USDT", "side": "buy", "sz": "1"}
        payload_b = {"symbol": "BTC-USDT", "side": "buy", "sz": "0.5"}
        
        res = self.client.execute_split_order(payload_a, payload_b)
        
        print(f"Result: {res}")
        self.assertEqual(res["status"], "partial_success")
        self.assertIn("order_a", res)
        self.assertIn("order_b", res)
        self.assertEqual(res["order_a"]["id"], "ORDER_A_789")
        self.assertEqual(res["order_b"]["code"], "1") # Failed response object

    def test_okx_client_fallback_single(self):
        print("\n--- Testing OKX Client Fallback (Single Payload) ---")
        # Setup mocks: A succeeds
        self.client.execute_order.side_effect = [
            {"code": "0", "id": "ORDER_A_SINGLE", "message": ""}, 
        ]
        
        payload_a = {"symbol": "BTC-USDT", "side": "buy", "sz": "1"}
        
        res = self.client.execute_split_order(payload_a, None)
        
        print(f"Result: {res}")
        self.assertEqual(res["status"], "split_success_single")
        self.assertIn("order_a", res)
        self.assertIsNone(res["order_b"])
        self.assertEqual(res["order_a"]["id"], "ORDER_A_SINGLE")

if __name__ == '__main__':
    unittest.main()
