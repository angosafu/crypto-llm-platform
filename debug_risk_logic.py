import sys
import os
import logging

# Setup path
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from day_mode import risk
# Setup logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("RiskCheck")

def test_risk_logic():
    logger.info("--- Starting Risk Logic Verification ---")

    # Mock entry params
    entry = 50000
    atr = 100
    symbol = "BTCUSDT"

    # --- SCENARIO 1: Global = TP1_ONLY, ADX = High (Should NOT split) ---
    logger.info("TEST 1: Global TP1_ONLY + High ADX (50)")
    # Monkey patch the global constant in risk module
    risk.DAY_TP_MODE = "TP1_ONLY"
    
    res = risk.calculate_dynamic_sl_tp(entry, "LONG", atr, symbol, adx_15m=50.0)
    if res['split_enabled'] is False and res['tp_mode'] == "TP1_ONLY":
        logger.info("✅ PASS: Correctly ignored High ADX due to Global TP1_ONLY.")
    else:
        logger.error(f"❌ FAIL: Expected split=False, got {res['split_enabled']} / {res['tp_mode']}")
        exit(1)

    # --- SCENARIO 2: Global = TP1_PARTIAL_TP2, ADX = High (Should SPLIT) ---
    logger.info("TEST 2: Global TP1_PARTIAL_TP2 + High ADX (50)")
    risk.DAY_TP_MODE = "TP1_PARTIAL_TP2"
    
    res = risk.calculate_dynamic_sl_tp(entry, "LONG", atr, symbol, adx_15m=50.0)
    if res['split_enabled'] is True and res['tp_mode'] == "TP1_PARTIAL_TP2":
        logger.info("✅ PASS: Correctly enabled Split due to High ADX + Global Permission.")
    else:
        logger.error(f"❌ FAIL: Expected split=True, got {res['split_enabled']} / {res['tp_mode']}")
        exit(1)

    # --- SCENARIO 3: Global = TP1_PARTIAL_TP2, ADX = Low (Should NOT split) ---
    logger.info("TEST 3: Global TP1_PARTIAL_TP2 + Low ADX (15)")
    risk.DAY_TP_MODE = "TP1_PARTIAL_TP2"
    
    res = risk.calculate_dynamic_sl_tp(entry, "LONG", atr, symbol, adx_15m=15.0)
    if res['split_enabled'] is False and res['tp_mode'] == "TP1_ONLY":
        logger.info("✅ PASS: Correctly disabled Split due to Low ADX.")
    else:
        logger.error(f"❌ FAIL: Expected split=False, got {res['split_enabled']} / {res['tp_mode']}")
        exit(1)

    logger.info("--- All Risk Tests Passed ---")

if __name__ == "__main__":
    test_risk_logic()
