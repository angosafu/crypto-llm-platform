import sys
import os
import logging

# Setup path
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from day_mode import entry
from backend.app.config import DAY_CONFIG, BTC_DAY_CONFIG

# Setup logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("EntryCheck")

def test_entry_logic():
    logger.info("--- Starting Entry Logic Verification ---")

    # Mock Candle
    trigger_candle = {"open": 100.0, "high": 110.0, "low": 90.0, "close": 105.0} # Range=20, Close=105

    # --- TEST 1: Default Config (implied DAY_CONFIG) ---
    logger.info("TEST 1: Default Config")
    # buffer_bps = 10 (default in code or config)
    # buffer_val = 105.0 * 10 / 10000 = 0.105
    # Entry Long: Low(90) + 50%(10) = 100.0. Limit = 100.0 + 0.105 = 100.105
    
    order_def = entry.build_limit_order("ENTRY_LONG", trigger_candle) # None passed, uses default
    
    if order_def and abs(order_def["price"] - 100.105) < 0.001:
        logger.info(f"✅ PASS: Default Entry Calculation correct. Price: {order_def['price']}")
    else:
        logger.error(f"❌ FAIL: Default Entry Calculation. Got {order_def}")
        exit(1)

    # --- TEST 2: BTC Config (explicit passed) ---
    logger.info("TEST 2: BTC Config (Explicit cfg passed)")
    # BTC Config also has 10bps now.
    
    order_btc = entry.build_limit_order("ENTRY_LONG", trigger_candle, cfg=BTC_DAY_CONFIG)
    
    if order_btc and abs(order_btc["price"] - 100.105) < 0.001:
         logger.info(f"✅ PASS: BTC Entry Calculation correct. Price: {order_btc['price']}")
    else:
         logger.error(f"❌ FAIL: BTC Entry Calculation. Got {order_btc}")
         exit(1)

    # --- TEST 3: Custom Config (Override) ---
    logger.info("TEST 3: Custom Config (buffer_bps=100)")
    custom_cfg = {"limit_buffer_bps": 100, "cooldown_min": 5}
    # buffer_val = 105.0 * 100 / 10000 = 1.05
    # Limit = 100.0 + 1.05 = 101.05
    
    order_custom = entry.build_limit_order("ENTRY_LONG", trigger_candle, cfg=custom_cfg)
    
    if order_custom and abs(order_custom["price"] - 101.05) < 0.001:
          logger.info(f"✅ PASS: Custom Entry Calculation correct. Price: {order_custom['price']}")
    else:
          logger.error(f"❌ FAIL: Custom Entry Calculation. Got {order_custom}")
          exit(1)

    logger.info("--- All Entry Tests Passed ---")

if __name__ == "__main__":
    test_entry_logic()
