
import sys
import os

# Add root to path
sys.path.append(os.getcwd())

try:
    from backend.app.config import DAY_CONFIG, BTC_DAY_CONFIG, DAY_TP_MODE
    from day_mode.filters import check_structure_gate, check_trend_quality, check_timing_filters
    from day_mode.risk import calculate_dynamic_sl_tp
except ImportError as e:
    print(f"Import Error: {e}")
    sys.exit(1)

# Mock Data Generator
def mock_candles(start_price, trend_type="flat", length=250):
    candles = []
    price = start_price
    for i in range(length):
        if trend_type == "up":
            price += 1
        elif trend_type == "down":
            price -= 1
        # Flat: price stays same (squeezed)
        
        candles.append({
            "close": price, 
            "open": price, 
            "high": price + 0.5, 
            "low": price - 0.5, 
            "volume": 100
        })
    return candles

def test_config():
    print("\n--- 1. CONFIRMATION OF CONFIG SOURCE ---")
    print(f"DAY_TP_MODE: {DAY_TP_MODE}")
    print(f"DAY_CONFIG Squeeze: {DAY_CONFIG.get('day_squeeze_min_pct')}")
    print(f"BTC_DAY_CONFIG Squeeze: {BTC_DAY_CONFIG.get('day_squeeze_min_pct')}")
    
    if DAY_TP_MODE not in ["TP1_ONLY", "TP1_PARTIAL_TP2"]:
        raise ValueError(f"Invalid TP Mode: {DAY_TP_MODE}")
    print("✅ Configuration Source Verified")

def test_filters():
    print("\n--- 2. FILTER LOGIC ---")
    
    # 1. Flat/Squeezed Market
    candles_flat = mock_candles(100, "flat")
    # Using explicit config for strict test
    res_flat = check_trend_quality(candles_flat, 1.0, DAY_CONFIG)
    if res_flat["allowed"]:
        print(f"❌ Flat Market ALLOWED (Expected Block). Reason: {res_flat['reason']}")
    else:
        print(f"✅ Flat Market BLOCKED correctly: {res_flat['reason']}")

    # 2. Uptrend Structure
    candles_up = mock_candles(100, "up")
    # For Uptrend check_structure_gate(LONG)
    # EMA200 will be lagging below price
    res_up = check_structure_gate("ENTRY_LONG", candles_up, DAY_CONFIG)
    if res_up["allowed"]:
        print(f"✅ Uptrend Structure ALLOWED correctly: {res_up['reason']}")
    else:
        print(f"❌ Uptrend Structure BLOCKED (Expected Allow). Reason: {res_up['reason']}")

def test_risk():
    print("\n--- 3. RISK CALCULATION ---")
    
    # BTC Check
    sl, tp1, tp2 = calculate_dynamic_sl_tp(50000, "LONG", 50, "BTCUSDT")
    risk = 50000 - sl
    if risk <= 0: risk = 1 # avoid div/0
    r1 = (tp1 - 50000) / risk
    r2 = (tp2 - 50000) / risk
    
    print(f"BTC Risk: TP1={r1:.2f}R (Exp ~1.8), TP2={r2:.2f}R (Exp ~3.0)")
    if abs(r1 - 1.8) > 0.1 or abs(r2 - 3.0) > 0.1:
        print("❌ BTC Risk Mismatch")
    else:
        print("✅ BTC Risk Configured Correctly")

    # ETH Check
    sl, tp1, tp2 = calculate_dynamic_sl_tp(3000, "LONG", 10, "ETHUSDT")
    risk = 3000 - sl
    r1 = (tp1 - 3000) / risk
    r2 = (tp2 - 3000) / risk
    
    print(f"ETH Risk: TP1={r1:.2f}R (Exp ~1.5), TP2={r2:.2f}R (Exp ~2.5)")
    if abs(r1 - 1.5) > 0.1 or abs(r2 - 2.5) > 0.1:
        print("❌ ETh Risk Mismatch")
    else:
        print("✅ ETH Risk Configured Correctly")

if __name__ == "__main__":
    try:
        test_config()
        test_filters()
        test_risk()
        print("\n✅ VERIFICATION COMPLETE")
    except Exception as e:
        print(f"\n❌ TEST FAILED: {e}")
        import traceback
        traceback.print_exc()
