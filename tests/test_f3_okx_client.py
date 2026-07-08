from __future__ import annotations

import os
import unittest
from typing import Any, Dict, List, Optional

import worker.okx_client as okx_module
from worker.okx_client import OKXClient


class FakeExchange:
    def __init__(
        self,
        side_effects: Optional[List[Any]] = None,
        market_data: Optional[Dict[str, Any]] = None,
        usdt_free: float = 100.0,
    ):
        self.side_effects = list(side_effects or [])
        self.market_data = market_data or {
            "contractSize": 1.0,
            "limits": {"amount": {"min": 0.001}, "price": {"min": 0.001}, "cost": {"min": 1.0}},
        }
        self.usdt_free = usdt_free
        self.calls: List[Dict[str, Any]] = []
        self.leverage_calls: List[Dict[str, Any]] = []

    def load_markets(self):
        return {}

    def market(self, _symbol: str) -> Dict[str, Any]:
        return self.market_data

    def set_leverage(self, *_args, **_kwargs):
        args = list(_args)
        self.leverage_calls.append(
            {
                "leverage": args[0] if args else None,
                "symbol": args[1] if len(args) > 1 else None,
                "params": dict(_kwargs.get("params") or {}),
            }
        )
        return None

    def fetch_balance(self) -> Dict[str, Any]:
        return {"USDT": {"free": self.usdt_free}}

    def amount_to_precision(self, _symbol: str, amount: Any) -> str:
        return f"{float(amount):.6f}"

    def price_to_precision(self, _symbol: str, price: Any) -> str:
        return f"{float(price):.3f}"

    def create_order(self, symbol, type, side, amount, price, params=None):
        self.calls.append(
            {
                "symbol": symbol,
                "type": type,
                "side": side,
                "amount": amount,
                "price": price,
                "params": dict(params or {}),
            }
        )
        if self.side_effects:
            effect = self.side_effects.pop(0)
            if isinstance(effect, Exception):
                raise effect
            if callable(effect):
                return effect(symbol, type, side, amount, price, params or {})
            return effect
        return {"id": "oid-default", "amount": amount, "price": price}


class TestF3OKXClient(unittest.TestCase):
    def setUp(self):
        self._orig_okx_ctor = okx_module.ccxt.okx
        self._env_backup = {
            "OKX_API_KEY": os.getenv("OKX_API_KEY"),
            "OKX_SECRET": os.getenv("OKX_SECRET"),
            "OKX_PASSPHRASE": os.getenv("OKX_PASSPHRASE"),
        }
        os.environ["OKX_API_KEY"] = "k"
        os.environ["OKX_SECRET"] = "s"
        os.environ["OKX_PASSPHRASE"] = "p"

    def tearDown(self):
        okx_module.ccxt.okx = self._orig_okx_ctor
        for key, val in self._env_backup.items():
            if val is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = val

    def _make_client(self, fake_exchange: FakeExchange) -> OKXClient:
        okx_module.ccxt.okx = lambda _cfg: fake_exchange
        client = OKXClient()
        client._log_trade = lambda *args, **kwargs: None
        client._log_error = lambda *args, **kwargs: None
        client._log_rejection_event = lambda *args, **kwargs: None
        return client

    @staticmethod
    def _base_signal(side: str = "LONG") -> Dict[str, Any]:
        return {
            "signal": side,
            "price": 100.0,
            "sl": 99.0 if side == "LONG" else 101.0,
            "tp1": 102.0 if side == "LONG" else 98.0,
            "size_multiplier": 1.0,
        }

    def test_f3_posside_fallback_to_net_mode(self):
        fake = FakeExchange(
            side_effects=[
                Exception('okx {"code":"51000","msg":"Parameter posSide error"}'),
                {"id": "oid-net-1", "amount": "0.1", "price": "100.0"},
            ]
        )
        client = self._make_client(fake)

        result = client.execute_order(self._base_signal("LONG"), "BTCUSDT")

        self.assertEqual(result.get("id"), "oid-net-1")
        self.assertEqual(len(fake.calls), 2)
        self.assertIn("posSide", fake.calls[0]["params"])
        self.assertNotIn("posSide", fake.calls[1]["params"])
        self.assertEqual(client._position_mode_cache.get("BTC/USDT:USDT"), "net")

    def test_f3_retry_network_keeps_same_clordid(self):
        fake = FakeExchange(
            side_effects=[
                Exception("Network timeout"),
                {"id": "oid-retry-1", "amount": "0.1", "price": "100.0"},
            ]
        )
        client = self._make_client(fake)

        result = client.execute_order(self._base_signal("LONG"), "ETHUSDT")

        self.assertEqual(result.get("id"), "oid-retry-1")
        self.assertEqual(len(fake.calls), 2)
        cl_1 = fake.calls[0]["params"].get("clOrdId")
        cl_2 = fake.calls[1]["params"].get("clOrdId")
        self.assertTrue(cl_1)
        self.assertEqual(cl_1, cl_2)

    def test_f3_prevalidation_blocks_min_price(self):
        fake = FakeExchange(
            market_data={
                "contractSize": 1.0,
                "limits": {"amount": {"min": 0.001}, "price": {"min": 200.0}, "cost": {"min": 1.0}},
            }
        )
        client = self._make_client(fake)
        signal = self._base_signal("LONG")
        signal["price"] = 100.0
        signal["tp1"] = 110.0
        signal["sl"] = 90.0

        result = client.execute_order(signal, "SOLUSDT")

        self.assertEqual(result.get("status"), "error")
        self.assertEqual(result.get("error_class"), "PREVALIDATION")
        self.assertIn("mínimo", result.get("message", ""))
        self.assertEqual(len(fake.calls), 0)

    def test_f3_precision_error_classification(self):
        fake = FakeExchange(
            side_effects=[
                Exception("Client Error: okx price of INJ/USDT:USDT must be greater than minimum price precision of 0.001"),
            ]
        )
        client = self._make_client(fake)

        result = client.execute_order(self._base_signal("LONG"), "INJUSDT")

        self.assertEqual(result.get("status"), "error")
        self.assertEqual(result.get("error_class"), "PRECISION")
        self.assertFalse(result.get("retryable"))
        self.assertTrue(result.get("clOrdId"))

    def test_f3_exec_profile_uses_dynamic_leverage_and_margin_pct(self):
        fake = FakeExchange()
        client = self._make_client(fake)
        signal = self._base_signal("LONG")
        signal["leverage"] = 6
        signal["margin_pct"] = 0.05

        result = client.execute_order(signal, "BTCUSDT")

        self.assertEqual(result.get("id"), "oid-default")
        self.assertEqual(len(fake.calls), 1)
        self.assertEqual(len(fake.leverage_calls), 1)
        self.assertEqual(fake.leverage_calls[0]["leverage"], 6)
        # usdt=100, margin_pct=5%, leverage=6 => contracts=0.3
        self.assertEqual(fake.calls[0]["amount"], "0.300000")

    def test_f3_exec_profile_accepts_margin_pct_as_percent_units(self):
        fake = FakeExchange()
        client = self._make_client(fake)
        signal = self._base_signal("LONG")
        signal["leverage"] = 4
        signal["margin_pct"] = 5  # 5% (legacy style)

        result = client.execute_order(signal, "ETHUSDT")

        self.assertEqual(result.get("id"), "oid-default")
        self.assertEqual(len(fake.calls), 1)
        self.assertEqual(fake.leverage_calls[0]["leverage"], 4)
        # usdt=100, margin_pct=5%, leverage=4 => contracts=0.2
        self.assertEqual(fake.calls[0]["amount"], "0.200000")


if __name__ == "__main__":
    unittest.main()
