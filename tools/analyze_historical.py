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

# --- CONFIG DUPLICATION ---
CONFIG = {
    "ema_trend": 50, "ema_macro": 200, "mtf_ema_trend": 50,
    "atr_period": 14, "rsi_period": 14,
    "fvg_lookback": 50, "max_dist_fvg_tap": 0.0015,
    "vol_expansion_factor": 1.2,
    "min_confluence": 0.5, "score_divisor": 12.0, "min_confidence_store": 0.25,
    "max_candle_body_atr": 5.0
}

# --- HELPERS ---
def calculate_ema(values, period):
    valid = [v for v in values if v is not None]
    if len(valid) < period: return [None]*len(values)
    k = 2/(period+1)
    ema_list = [None]*(period-1)
    sma = sum(valid[:period])/period
    ema_list.append(sma)
    curr = sma
    for i in range(period, len(values)):
        val = values[i]
        if val is None: ema_list.append(curr)
        else:
            curr = val*k + curr*(1-k)
            ema_list.append(curr)
    return ema_list

def calculate_vwap(closes, volumes):
    if not closes: return []
    vwap, cum_pv, cum_vol = [], 0.0, 0.0
    for c, v in zip(closes, volumes):
        if c is None or v is None: vwap.append(None); continue
        cum_pv += c*v; cum_vol += v
        vwap.append(cum_pv/cum_vol if cum_vol != 0 else None)
    return vwap

def resample_5m(data_objs):
    if not data_objs: return []
    closes = []
    bucket = []
    for i, row in enumerate(data_objs):
        bucket.append(row)
        if len(bucket) == 5 or i == len(data_objs)-1:
            closes.append(bucket[-1].close)
            bucket = []
    return closes

def analyze_window(symbol, start_time_str, end_time_str):
    engine = create_engine(DATABASE_URL)
    SessionLocal = sessionmaker(bind=engine)
    db = SessionLocal()
    
    asset = db.query(Asset).filter(Asset.symbol == symbol).first()
    if not asset: print("Asset not found"); return

    start_dt = datetime.strptime(start_time_str, "%Y-%m-%d %H:%M:%S")
    end_dt = datetime.strptime(end_time_str, "%Y-%m-%d %H:%M:%S")

    # Fetch sufficient history before start_dt for indicators
    fetch_start = start_dt - timedelta(minutes=400)
    
    rows = (
        db.query(PriceMinute)
        .filter(PriceMinute.asset_id == asset.id)
        .filter(PriceMinute.timestamp >= fetch_start)
        .filter(PriceMinute.timestamp <= end_dt)
        .order_by(PriceMinute.timestamp.asc())
        .all()
    )
    
    print(f"Loaded {len(rows)} candles for analysis.")
    if len(rows) < 200: print("Not enough data."); return

    # We simulate the bot state minute by minute
    # We iterate through the window of interest
    
    # Map timestamp to index
    time_map = {r.timestamp: i for i, r in enumerate(rows)}
    
    # Identify indices falling in [start_dt, end_dt]
    target_indices = [i for i, r in enumerate(rows) if start_dt <= r.timestamp <= end_dt]

    print(f"\n🔍 Analyzing {symbol} from {start_time_str} to {end_time_str} (UTC)\n")
    print(f"{'TIME':<20} | {'PRICE':<10} | {'EMA50':<10} | {'VWAP':<10} | {'BIAS':<10} | {'SCORE'}")
    print("-" * 100)

    for idx in target_indices:
        # Slicing up to idx (inclusive context for indicators)
        # Note: indicators require historical context.
        # We pass the FULL arrays to calcs, then look at [idx]
        
        # Optimization: To avoid re-calc every loop, we calc indicators ONCE for the whole dataset
        # then check values at specific indices. This simulates "past perception" perfectly 
        # because EMA/VWAP at index N only depends on 0..N.
        pass
    
    # Bulk Calc
    closes = [r.close for r in rows]
    volumes = [r.volume for r in rows]
    
    ema50 = calculate_ema(closes, CONFIG["ema_trend"])
    ema200 = calculate_ema(closes, CONFIG["ema_macro"])
    vwap = calculate_vwap(closes, volumes)
    
    # MTF 5m (Approximation: using resampled closed)
    # This is tricky because at minute N, the 5m calc depends on how many minutes of current 5m candle passed.
    # Simplified: Re-sample entire history to 5m closes, calc EMA50 on that, then expand back/lookup?
    # Or just use the 5m value corresponding to that time.
    c5 = resample_5m(rows)
    ema50_5m_raw = calculate_ema(c5, CONFIG["mtf_ema_trend"])
    
    # Mapping 1m index to 5m index: idx // 5
    
    for idx in target_indices:
        ts = rows[idx].timestamp
        price = closes[idx]
        e50 = ema50[idx]
        e200 = ema200[idx]
        v_wap = vwap[idx]
        
        idx_5m = idx // 5
        e50_5m = ema50_5m_raw[min(idx_5m, len(ema50_5m_raw)-1)]
        
        if e50 is None or e200 is None or v_wap is None: continue
        
        # Logic matching worker_bot.py v27.4
        bias_long = price > e50 and price > v_wap
        bias_short = price < e50 and price < v_wap
        
        bias_str = "NONE"
        if bias_long: bias_str = "LONG ✅"
        if bias_short: bias_str = "SHORT 🔻"
        
        # Basic Score (Macro only for check)
        score_details = []
        if bias_long:
            if price > e200: score_details.append("Macro(+1)")
            # FVG/Struct checks would be here
        if bias_short:
            if price < e200: score_details.append("Macro(+1)")
            
        score_str = ", ".join(score_details) if score_details else "-"
        
        print(f"{str(ts):<20} | {price:<10.2f} | {e50:<10.2f} | {v_wap:<10.2f} | {bias_str:<10} | {score_str}")

if __name__ == "__main__":
    # Analyze window requested
    analyze_window("BTCUSDT", "2025-12-23 14:40:00", "2025-12-23 15:00:00")
