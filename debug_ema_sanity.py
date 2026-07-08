import logging
import random
import sys
import os

# Add project root to path to allow imports
sys.path.append(os.getcwd())

from day_mode import filters
from backend.app.config import DAY_CONFIG

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("SanityCheck")

def generate_random_walk_candles(count=300, start_price=60000.0, seed=42):
    random.seed(seed)
    candles = []
    price = start_price
    for i in range(count):
        # Random walk: price changes by -50 to +50
        change = random.uniform(-50, 50)
        price += change
        candles.append({
            "close": price,
            "open": price - change,
            "high": price + 10,
            "low": price - 10,
            "volume": 100
        })
    return candles

def run_sanity_check():
    logger.info("--- Starting Enhanced EMA Sanity Check ---")
    
    # 1. Config Check
    logger.info(f"Checking DAY_CONFIG keys...")
    has_period = filters.EMA20_KEY in DAY_CONFIG
    has_fast = filters.EMA50_KEY in DAY_CONFIG
    has_macro = filters.EMA200_KEY in DAY_CONFIG
    
    logger.info(f"DAY_CONFIG keys present: period={has_period}, fast={has_fast}, macro={has_macro}")
    
    # 2. Synthetic Data (Deterministic)
    candles = generate_random_walk_candles()
    logger.info(f"Generated {len(candles)} synthetic candles (Random Walk).")
    
    # 3. Invoke filters
    try:
        res = filters.check_structure_gate("ENTRY_LONG", candles, DAY_CONFIG)
        logger.info(f"check_structure_gate result: {res}")
    except Exception as e:
        logger.error(f"Failed check_structure_gate: {e}")
        exit(1)
        
    try:
        res_q = filters.check_trend_quality(candles, 10.0, DAY_CONFIG)
        logger.info(f"check_trend_quality result: {res_q}")
    except Exception as e:
        logger.error(f"Failed check_trend_quality: {e}")
        exit(1)

    # 4. Direct Calculation Check (Reflection)
    closes = [c['close'] for c in candles]
    
    # Use internal defaults via helper
    val_20 = filters._calculate_ema(closes, filters.EMA20_DEFAULT)
    val_50 = filters._calculate_ema(closes, filters.EMA50_DEFAULT)
    val_200 = filters._calculate_ema(closes, filters.EMA200_DEFAULT)
    
    logger.info(f"Direct Calc Verification: EMA20={val_20:.2f}, EMA50={val_50:.2f}, EMA200={val_200:.2f}")
    
    # Strict Assertions
    diff_20_50 = abs(val_20 - val_50)
    diff_50_200 = abs(val_50 - val_200)
    
    if diff_20_50 < 0.01:
         logger.error(f"CRITICAL: EMA20 and EMA50 are too similar! Diff={diff_20_50:.4f}")
         exit(1)
    
    if diff_50_200 < 0.01:
         logger.error(f"CRITICAL: EMA50 and EMA200 are too similar! Diff={diff_50_200:.4f}")
         exit(1)

    logger.info("SUCCESS: EMAs are distinct and logic holds.")
    logger.info("--- Sanity Check Passed ---")

if __name__ == "__main__":
    run_sanity_check()
