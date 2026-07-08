import sys
import os
import logging

# Setup path
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from day_mode import filters

# Setup logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("ConfigCheck")

def test_config_override():
    logger.info("--- Starting Config Override Verification ---")

    # Mock Data
    # Create 50 candles with price 100, vol 10 -> VWAP approx 100
    candles_1m = [{"close": 100.0, "high": 105.0, "low": 95.0, "volume": 10.0} for _ in range(50)]
    
    # Trigger Condition: ENTRY_LONG with Price 90 < VWAP 100
    # We deliberately make the last candle lower to trigger the hold
    candles_1m[-1]["close"] = 90.0
    candles_1m[-1]["high"] = 95.0
    candles_1m[-1]["low"] = 85.0
    
    atr = 1.0

    # --- TEST 1: Default Config (use_vwap_hold=True implied/default) ---
    logger.info("TEST 1: Default Config (VWAP Hold=True)")
    default_config = {
        "use_vwap_hold": True,
        "climax_atr_mult": 10.0, # Avoid climax block
        "min_trigger_range_atr": 0.0 # Avoid null candle block
    }
    
    res_def = filters.check_timing_filters("ENTRY_LONG", candles_1m, atr, default_config)
    
    if res_def["allowed"] is False and "VWAP" in res_def["reason"]:
        logger.info(f"✅ PASS: Default Config BLOCKED trade as expected. Reason: {res_def['reason']}")
    else:
        logger.error(f"❌ FAIL: Expected VWAP block, got {res_def}")
        exit(1)

    # --- TEST 2: BTC Override (use_vwap_hold=False) ---
    logger.info("TEST 2: BTC Override (VWAP Hold=False)")
    btc_config = {
        "use_vwap_hold": False,
        "climax_atr_mult": 10.0,
        "min_trigger_range_atr": 0.0
    }
    
    res_btc = filters.check_timing_filters("ENTRY_LONG", candles_1m, atr, btc_config)
    
    # Should NOT satisfy the VWAP block condition. 
    # It might fail for other reasons (EMA hold) or pass. 
    # But specifically, "VWAP" should NOT be the reason for rejection, or it should be allowed.
    
    if "VWAP" in str(res_btc.get("reason", "")):
         logger.error(f"❌ FAIL: BTC Config should have disabled VWAP check, but got: {res_btc['reason']}")
         exit(1)
    else:
         logger.info(f"✅ PASS: BTC Config BYPASSED VWAP check. Result: {res_def['reason']}")

    logger.info("--- All Config Tests Passed ---")

if __name__ == "__main__":
    test_config_override()
