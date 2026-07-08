from __future__ import annotations

import unittest

from worker import risk_engine
from worker import worker_bot


class TestF4RolloutAndRisk(unittest.TestCase):
    def setUp(self):
        self._orig_stage = worker_bot.ROLLOUT_STAGE
        self._orig_c1 = set(worker_bot.ROLLOUT_CANARY_1_SYMBOLS)
        self._orig_c3 = set(worker_bot.ROLLOUT_CANARY_3_SYMBOLS)
        self._orig_day = worker_bot.ROLLOUT_ENFORCE_DAY_MODE
        self._orig_swing = worker_bot.ROLLOUT_ENFORCE_SWING_MODE

    def tearDown(self):
        worker_bot.ROLLOUT_STAGE = self._orig_stage
        worker_bot.ROLLOUT_CANARY_1_SYMBOLS = set(self._orig_c1)
        worker_bot.ROLLOUT_CANARY_3_SYMBOLS = set(self._orig_c3)
        worker_bot.ROLLOUT_ENFORCE_DAY_MODE = self._orig_day
        worker_bot.ROLLOUT_ENFORCE_SWING_MODE = self._orig_swing

    def test_risk_engine_symbol_mapping_is_stable(self):
        self.assertEqual(
            risk_engine.get_asset_group("SOLUSDT"),
            risk_engine.CorrelationGroup.GROUP_A,
        )
        self.assertEqual(
            risk_engine.get_asset_group("BTC-USDT-SWAP"),
            risk_engine.CorrelationGroup.GROUP_A,
        )
        self.assertEqual(
            risk_engine.get_asset_group("ETH/USDT:USDT"),
            risk_engine.CorrelationGroup.GROUP_A,
        )

    def test_rollout_full_allows_all_symbols(self):
        worker_bot.ROLLOUT_STAGE = "FULL"
        worker_bot.ROLLOUT_ENFORCE_DAY_MODE = True
        ok, reason = worker_bot._is_rollout_live_allowed("DOGEUSDT", "DAY_MODE")
        self.assertTrue(ok)
        self.assertEqual(reason, "")

    def test_rollout_canary1_blocks_non_canary_symbol(self):
        worker_bot.ROLLOUT_STAGE = "CANARY_1"
        worker_bot.ROLLOUT_CANARY_1_SYMBOLS = {"BTCUSDT"}
        worker_bot.ROLLOUT_ENFORCE_DAY_MODE = True

        ok_btc, _ = worker_bot._is_rollout_live_allowed("BTCUSDT", "DAY_MODE")
        ok_eth, reason_eth = worker_bot._is_rollout_live_allowed("ETHUSDT", "DAY_MODE")

        self.assertTrue(ok_btc)
        self.assertFalse(ok_eth)
        self.assertIn("CANARY_1", reason_eth)

    def test_rollout_shadow_blocks_live_execution(self):
        worker_bot.ROLLOUT_STAGE = "SHADOW"
        worker_bot.ROLLOUT_ENFORCE_SWING_MODE = True
        ok, reason = worker_bot._is_rollout_live_allowed("BTCUSDT", "SWING_MODE")
        self.assertFalse(ok)
        self.assertIn("SHADOW_STAGE", reason)

    def test_rollout_lane_can_be_disabled(self):
        worker_bot.ROLLOUT_STAGE = "CANARY_1"
        worker_bot.ROLLOUT_CANARY_1_SYMBOLS = {"BTCUSDT"}
        worker_bot.ROLLOUT_ENFORCE_DAY_MODE = False

        ok, reason = worker_bot._is_rollout_live_allowed("XRPUSDT", "DAY_MODE")
        self.assertTrue(ok)
        self.assertEqual(reason, "")


if __name__ == "__main__":
    unittest.main()
