import sys
import os

# Adjust path to root
sys.path.append(os.getcwd())

from day_mode.alpha.router import try_generate_alpha_signal
from backend.app.config import DAY_CONFIG

def create_synthetic_candles(n=100, pattern="flat"):
    candles = []
    price = 10000.0
    vol = 100.0
    
    for i in range(n):
        high = price + 10
        low = price - 10
        close = price
        open_ = price
        v = vol
        
        if pattern == "expansion_setup" and i > n-10:
             # Create low ATR (Squeeze)
             high = price + 2
             low = price - 2
        
        if pattern == "expansion_trigger" and i == n-1:
             # Massive Expansion Candle + Breakout
             # Previous highs were around 10010 (flat) or 10002 (squeeze)
             # Let's break out to 10050
             open_ = price
             close = price + 100 
             high = close + 5
             low = open_ - 5
             v = vol * 5 # RVOL
             
        if pattern == "reversal_setup" and i == n-1:
             # Sweep high + Rejection
             # Prev high ~10010
             prev_high = 10010
             high = 10020 # Sweep
             low = 10000
             open_ = 10015
             close = 10005 # Rejection (Close < High - 0.5*Range)
             # Range = 20. Rej = 0.5*20 = 10. High-10 = 10010. Close 10005 < 10010. OK
             v = vol * 5
             
        candles.append({
            "high": high, "low": low, "close": close, "open": open_, "volume": v
        })
        
    return candles

def test_expansion():
    print("\n--- TEST EXPANSION ---")
    cfg = DAY_CONFIG.copy()
    cfg["ALPHA_EXPANSION_ENABLED"] = True
    
    # 1. Setup Data
    c5 = create_synthetic_candles(100, "expansion_setup")
    # Add trigger candle
    trigger = create_synthetic_candles(1, "expansion_trigger")[0]
    c5[-1] = trigger
    
    # Needs valid ATR history for squeeze
    # The setup generates low range for last 25 candles, so ATR should be low.
    # Mean ATR 20 will include some high range candles from before n-25?
    # 100 candles. last 25 are squeeze. 
    # ATR Mean 20 will be mostly squeeze. 
    # ATR 5m will be expanded by the trigger candle?
    # No, ATR 5m is last closed candle? 
    # analyze_expansion uses `atr_series[-1]`. This is the ATR of the LAST candle in list.
    # If last candle is the huge one, ATR will spike.
    # Squeeze check: `atr_5m < ratio * atr_mean_20`
    # If `atr_5m` is the TRIGGER candle's ATR (which is huge), squeeze will FAIL.
    # Usually Squeeze is checked on PREVIOUS candle?
    # Spec: "atr_5m = ATR(14)" ... "squeeze = (atr_5m < ...)"
    # If we pass current candle as the breakout candle, ATR will be high.
    # "Breakout" implies we are IN the breakout candle.
    # Squeeze usually implies the condition BEFORE the breakout.
    # Spec doesn't specify "previous".
    # However, `squeeze` calculation uses `atr_5m`.
    # If `atr_5m` includes the current huge range, it won't be a squeeze.
    # MAYBE the `atr_series_getLast` returns ATRs.
    # `atr_5m` should probably be the ATR *before* the explosion?
    # Or maybe the system expects `candles_5m` to NOT include the current forming candle?
    # In `processor.py`: `candles_5m` comes from `candles_5m_list`.
    # `candles_5m_list` includes the current candle (latest).
    # So `atr_5m` will react to current range.
    # This implies the SQUEEZE logic in `expansion.py` as written (`atr_5m < ...`) will FAIL on the breakout candle itself.
    # UNLESS `atr` calculation uses deviations that lag?
    # Wilder's 14. 
    # But usually "Squeeze Breakout" means "We WERE in a squeeze, now we break out".
    # I suspect I should use `atr_series[-2]` for squeeze check?
    # The spec says "atr_5m = ATR(14)". It doesn't say "prev ATR".
    # But it says "Conditions: squeeze ... AND expansion ...".
    # "expansion = range_now > ...".
    # If expansion is true, range_now is huge.
    # If range_now is huge, ATR(14) will increase slightly but maybe not enough to break squeeze if it's smoothed?
    # TR of current is huge.
    # New ATR = (PrevATR * 13 + HugeTR) / 14.
    # It will go up.
    # If valid squeeze was tight (e.g. 0.5 * Mean), it might stay under 0.8 * Mean (new mean)?
    # Let's hope logic holds or adjust "atr_5m" definition if spec allowed deviation.
    # Spec: "atr_5m = ATR(14)". That's it.
    
    res = try_generate_alpha_signal("BTCUSDT", c5, [], 10.0, cfg)
    if res and res["executed"]:
        print("✅ Expansion Triggered!")
        print(res["reason"])
        print(res["order_plan"]["meta"])
    else:
        print("❌ Expansion Failed (Expected Trigger)")
        # Debug why
        # (Printing internal logic would require modifying code, but I can infer)

def test_reversal():
    print("\n--- TEST REVERSAL ---")
    cfg = DAY_CONFIG.copy()
    cfg["ALPHA_REVERSAL_ENABLED"] = True
    
    # Setup
    c5 = create_synthetic_candles(100, "reversal_setup")
    
    res = try_generate_alpha_signal("BTCUSDT", c5, [], 10.0, cfg)
    if res and res["executed"]:
        print("✅ Reversal Triggered!")
        print(res["reason"])
        print(res["order_plan"]["meta"])
    else:
        print("❌ Reversal Failed")

if __name__ == "__main__":
    test_expansion()
    test_reversal()
