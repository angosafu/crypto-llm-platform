import sys
import os
import time
from datetime import datetime, timedelta
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

# Add project root to path
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from backend.app.models import Asset, PriceMinute
from backend.app.config import DATABASE_URL

# Copy of CONFIG and helper functions from worker_bot.py
CONFIG = {
    "trading_mode": "FUTURES", 
    "min_history": 400, 
    "fetch_limit": 1000, 

    # --- MEJORA #4: Anti-Flip (FOMO Protection) ---
    "max_candle_body_atr": 2.0, 

    # --- MEJORA #2: Orderflow Layer 2 ---
    "min_delta_ratio": 0.6,    
    "vol_expansion_factor": 1.2,

    # --- MEJORA #5: Adaptive Risk Scoring ---
    "score_threshold_medium": 8.0, 
    "score_threshold_high": 10.0,

    # --- Filtros Base ---
    "atr_threshold_pct": 0.0002, 
    "min_bb_width": 0.015,
    "chop_range_period": 30,
    "chop_min_range_pct": 0.002,

    # --- SMC ---
    "fvg_lookback": 50,
    "max_dist_fvg_tap": 0.0015,
    "liquidity_scan_window": 30,
    "liquidity_zone_pct": 0.002,

    # --- Killzones ---
    "allowed_hours": [7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 19, 20, 21],

    # --- Contexto ---
    "ema_trend": 50,
    "ema_macro": 200,
    "mtf_ema_trend": 50, 

    # --- Riesgo ---
    "atr_period": 14,
    "rsi_period": 14, 
    "macd_fast": 12,
    "macd_slow": 26,
    "macd_signal": 9,
    "risk_reward_base": 2.0,
    "sl_buffer_atr": 0.2,
    "max_sl_pct": 0.007,

    # --- Ejecución ---
    "min_confluence": 1.0,       
    "min_confidence_store": 0.10,  
    
    "cooldown_minutes": 15,
    "max_data_delay": 5          
}

def calculate_ema(values, period):
    valid = [v for v in values if v is not None]
    if len(valid) < period: return [None]*len(values)
    k = 2/(period+1)
    ema = [None]*(period-1)
    sma = sum(valid[:period])/period
    ema.append(sma)
    curr = sma
    for i in range(period, len(values)):
        val = values[i]
        if val is None: ema.append(curr)
        else:
            curr = val*k + curr*(1-k)
            ema.append(curr)
    return ema

def calculate_atr(highs, lows, closes, period=14):
    if len(closes) < period+1: return []
    tr_list = [highs[0]-lows[0]]
    for i in range(1, len(closes)):
        tr_list.append(max(highs[i]-lows[i], abs(highs[i]-closes[i-1]), abs(lows[i]-closes[i-1])))
    if len(tr_list) < period: return []
    atr = []
    curr = sum(tr_list[:period])/period
    atr.append(curr)
    for i in range(period, len(tr_list)):
        curr = ((curr*(period-1)) + tr_list[i])/period
        atr.append(curr)
    return atr

def calculate_rsi(prices, period=14):
    if len(prices) < period+1: return []
    gains, losses = [], []
    for i in range(1, len(prices)):
        ch = prices[i] - prices[i-1]
        if ch > 0: gains.append(ch); losses.append(0)
        else: gains.append(0); losses.append(abs(ch))
    avg_g = sum(gains[:period])/period
    avg_l = sum(losses[:period])/period
    rsi = []
    rs = 100 if avg_l == 0 else 100 - (100/(1+avg_g/avg_l))
    rsi.append(rs)
    for i in range(period, len(prices) - 1):
        avg_g = (avg_g*(period-1) + gains[i])/period
        avg_l = (avg_l*(period-1) + losses[i])/period
        rs = 100 if avg_l == 0 else 100 - (100/(1+avg_g/avg_l))
        rsi.append(rs)
    return rsi

def calculate_vwap(closes, volumes):
    if not closes: return []
    vwap, cum_pv, cum_vol = [], 0.0, 0.0
    for c, v in zip(closes, volumes):
        if c is None or v is None: vwap.append(None); continue
        cum_pv += c*v; cum_vol += v
        vwap.append(cum_pv/cum_vol if cum_vol != 0 else None)
    return vwap

def calculate_macd(prices, fast=12, slow=26, signal=9):
    ema_f = calculate_ema(prices, fast)
    ema_s = calculate_ema(prices, slow)
    macd_line = []
    for f, s in zip(ema_f, ema_s):
        if f is None or s is None: macd_line.append(None)
        else: macd_line.append(f - s)
    valid_macd = [x for x in macd_line if x is not None]
    if not valid_macd: return [], [], []
    sig_line_raw = calculate_ema(valid_macd, signal)
    padding = [None] * (len(macd_line) - len(sig_line_raw))
    sig_line = padding + sig_line_raw
    hist = []
    for m, s in zip(macd_line, sig_line):
        if m is None or s is None: hist.append(None)
        else: hist.append(m - s)
    return macd_line, sig_line, hist

def resample_to_5m_ohlc(data_objs):
    if not data_objs: return [], [], [], []
    closes_5m, opens_5m, highs_5m, lows_5m = [], [], [], []
    current_bucket = []
    for i, candle in enumerate(data_objs):
        current_bucket.append(candle)
        if len(current_bucket) == 5 or i == len(data_objs) - 1:
            opens_5m.append(current_bucket[0].open)
            closes_5m.append(current_bucket[-1].close)
            highs_5m.append(max(c.high for c in current_bucket))
            lows_5m.append(min(c.low for c in current_bucket))
            current_bucket = []
    return closes_5m, opens_5m, highs_5m, lows_5m

engine = create_engine(DATABASE_URL)
SessionLocal = sessionmaker(bind=engine)

def analyze_btc():
    db = SessionLocal()
    asset = db.query(Asset).filter(Asset.symbol == "BTCUSDT").first()
    if not asset:
        print("BTCUSDT not found")
        return

    print(f"Analyzing {asset.symbol}...")
    
    rows = (
        db.query(PriceMinute)
        .filter(PriceMinute.asset_id == asset.id)
        .order_by(PriceMinute.timestamp.desc())
        .limit(CONFIG["fetch_limit"]) 
        .all()
    )
    
    if len(rows) < CONFIG["min_history"]:
        print("Not enough history")
        return
        
    last_row = rows[0]
    print(f"Latest data timestamp: {last_row.timestamp}")

    data_objs = list(reversed(rows))
    closes = [x.close for x in data_objs]
    highs  = [x.high for x in data_objs]
    lows   = [x.low for x in data_objs]
    volumes= [x.volume for x in data_objs]
    opens = [x.open for x in data_objs]

    price = closes[-1]
    
    # --- CHOP FILTER ---
    if len(highs) > 30:
        range_30 = max(highs[-30:]) - min(lows[-30:])
        range_pct = range_30 / price
        print(f"Chop Range 30: {range_30:.2f} ({range_pct:.5f} vs Min {CONFIG['chop_min_range_pct']})")
        if range_pct < CONFIG["chop_min_range_pct"]: 
            print("❌ FAIL: CHOP FILTER")

    # --- INDICADORES ---
    atr_list = calculate_atr(highs, lows, closes, CONFIG["atr_period"])
    curr_atr = atr_list[-1]
    atr_pct = curr_atr / price
    print(f"ATR: {curr_atr:.2f} ({atr_pct:.5f} vs Min {CONFIG['atr_threshold_pct']})")

    ema50 = calculate_ema(closes, CONFIG["ema_trend"])
    ema200 = calculate_ema(closes, CONFIG["ema_macro"])
    vwap = calculate_vwap(closes, volumes)
    
    # MTF 5m
    c5, o5, h5, l5 = resample_to_5m_ohlc(data_objs)
    ema50_5m_list = calculate_ema(c5, CONFIG["mtf_ema_trend"])
    
    e50 = ema50[-1]
    e200_val = ema200[-1]
    vwap_val = vwap[-1]
    ema50_5m = ema50_5m_list[-1]
    
    print(f"Price: {price}")
    print(f"EMA50: {e50}")
    print(f"EMA200: {e200_val}")
    print(f"VWAP: {vwap_val}")
    print(f"EMA50_5m: {ema50_5m}")

    # --- MTF REAL CONFIRMATION ---
    mtf_bullish = price > ema50_5m
    mtf_bearish = price < ema50_5m
    
    bias_long = price > e50 and price > vwap_val and mtf_bullish
    bias_short = price < e50 and price < vwap_val and mtf_bearish
    
    print(f"Bias Long: {bias_long}")
    print(f"  > EMA50? {price > e50}")
    print(f"  > VWAP? {price > vwap_val}")
    print(f"  > MTF_Bull? {mtf_bullish}")
    
    print(f"Bias Short: {bias_short}")
    print(f"  < EMA50? {price < e50}")
    print(f"  < VWAP? {price < vwap_val}")
    print(f"  < MTF_Bear? {mtf_bearish}")

    # --- SCORING SIMULATION ---
    print("\n--- SCORING BREAKDOWN ---")
    score_long = 0
    score_short = 0
    
    # Just a rough check of components for display
    macro_bull = price > e200_val
    macro_bear = price < e200_val
    
    if macro_bull: print(f"  [LONG] Macro Trend (+1) ✅")
    else: print(f"  [LONG] Macro Trend (+1) ❌ (Price < EMA200)")
    
    if macro_bear: print(f"  [SHORT] Macro Trend (+1) ✅")
    else: print(f"  [SHORT] Macro Trend (+1) ❌ (Price > EMA200)")

    # (Simplified for debug output, real logic is complex with swings)
    print("\nNote: Full structure/sweep logic requires full swing analysis not fully replicated here, but Bias check is the main blocker.")

    if not bias_long and not bias_short:
        print("❌ NO BIAS ESTABLISHED (Price must be aligned with EMA50, VWAP and MTF)")
    else:
        print("✅ BIAS ESTABLISHED - Detailed scoring would proceed in real bot.")

if __name__ == "__main__":
    analyze_btc()
