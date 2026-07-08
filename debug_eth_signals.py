import sys
import os
from datetime import datetime, timedelta
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

# Add project root to path
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from backend.app.models import Asset, PriceMinute
from backend.app.config import DATABASE_URL

CONFIG = {
    "ema_trend": 50, "ema_macro": 200, 
    "atr_period": 14, "rsi_period": 14,
}

def calculate_ema(values, period):
    if len(values) < period: return [None]*len(values)
    k = 2/(period+1)
    ema_list = [None]*(period-1)
    # Start with SMA
    valid_slice = [v for v in values if v is not None]
    if len(valid_slice) < period: return [None]*len(values)
    
    sma = sum(valid_slice[:period])/period
    ema_list.append(sma)
    curr = sma
    
    # Calculate rest
    # We need to handle the indices carefully if there were Nones, but assuming continuous data for simplicity here
    # or just iterating the values derived above
    for i in range(period, len(values)):
        val = values[i]
        if val is None:
            ema_list.append(curr)
        else:
            curr = val*k + curr*(1-k)
            ema_list.append(curr)
    return ema_list

def calculate_rsi(closes, period=14):
    if len(closes) < period + 1: return [None] * len(closes)
    
    gains = []
    losses = []
    
    # Calculate changes
    deltas = []
    for i in range(1, len(closes)):
        deltas.append(closes[i] - closes[i-1])
        
    # First Average Gain/Loss
    avg_gain = sum(d for d in deltas[:period] if d > 0) / period
    avg_loss = sum(-d for d in deltas[:period] if d < 0) / period
    
    rsi_list = [None] * period # First 'period' are None
    
    if avg_loss == 0:
        rsi_list.append(100)
    else:
        rs = avg_gain / avg_loss
        rsi_list.append(100 - (100 / (1 + rs)))
        
    for i in range(period, len(deltas)):
        change = deltas[i]
        gain = change if change > 0 else 0
        loss = -change if change < 0 else 0
        
        avg_gain = (avg_gain * (period - 1) + gain) / period
        avg_loss = (avg_loss * (period - 1) + loss) / period
        
        if avg_loss == 0:
            rsi_list.append(100)
        else:
            rs = avg_gain / avg_loss
            rsi_list.append(100 - (100 / (1 + rs)))
            
    return rsi_list

def calculate_vwap_simple(closes, volumes):
    vwap = []
    cum_pv = 0.0
    cum_vol = 0.0
    for c, v in zip(closes, volumes):
        cum_pv += c * v
        cum_vol += v
        if cum_vol == 0:
            vwap.append(c)
        else:
            vwap.append(cum_pv / cum_vol)
    return vwap

def analyze_eth():
    engine = create_engine(DATABASE_URL)
    SessionLocal = sessionmaker(bind=engine)
    db = SessionLocal()
    
    symbol = "ETHUSDT"
    # UTC Times
    start_str = "2025-12-25 13:30:00"
    end_str = "2025-12-25 15:30:00" # Until now/future
    
    start_dt = datetime.strptime(start_str, "%Y-%m-%d %H:%M:%S")
    end_dt = datetime.strptime(end_str, "%Y-%m-%d %H:%M:%S")
    
    fetch_start = start_dt - timedelta(minutes=400) # Buffer for indicators
    
    asset = db.query(Asset).filter(Asset.symbol == symbol).first()
    rows = db.query(PriceMinute).filter(PriceMinute.asset_id == asset.id, PriceMinute.timestamp >= fetch_start, PriceMinute.timestamp <= end_dt).order_by(PriceMinute.timestamp.asc()).all()
    
    if len(rows) < 200:
        print("Insufficient data")
        return

    closes = [r.close for r in rows]
    volumes = [r.volume for r in rows]
    timestamps = [r.timestamp for r in rows]
    
    ema50 = calculate_ema(closes, 50)
    ema200 = calculate_ema(closes, 200)
    rsi = calculate_rsi(closes, 14)
    vwap = calculate_vwap_simple(closes, volumes)
    
    print(f"\nANALYSIS FOR {symbol} ({start_str} - {end_str} UTC)")
    print(f"{'TIME':<20} | {'PRICE':<8} | {'EMA50':<8} | {'EMA200':<8} | {'RSI':<5} | {'BIAS':<8} | {'REASON'}")
    print("-" * 100)
    
    start_index = -1
    for i, ts in enumerate(timestamps):
        if ts >= start_dt:
            start_index = i
            break
            
    if start_index == -1:
        print("No data in target window")
        return
        
    for i in range(start_index, len(rows)):
        if timestamps[i] > end_dt: break
        
        p = closes[i]
        e50 = ema50[i]
        e200 = ema200[i]
        v_wap = vwap[i]
        r_si = rsi[i]
        ts = timestamps[i]
        
        if e50 is None or e200 is None: continue
        
        bias = "NEUTRAL"
        fail_reasons = []
        
        # Bias Logic
        if p > e50 and p > v_wap: bias = "LONG"
        elif p < e50 and p < v_wap: bias = "SHORT"
        
        # Why no signal? - Simplified check
        if bias == "LONG":
            if p < e200: fail_reasons.append("Counter-Trend (Below EMA200)")
        elif bias == "SHORT":
            if p > e200: fail_reasons.append("Counter-Trend (Above EMA200)")
        else:
            fail_reasons.append("No Bias (Price not clearly above/below EMA50 & VWAP)")
            
        if r_si is not None and (45 < r_si < 55): fail_reasons.append("RSI Neutral")
        
        reason_str = ", ".join(fail_reasons) if fail_reasons else "POTENTIAL SIGNAL? (Check Volatility/Stucture)"
        
        print(f"{str(ts):<20} | {p:<8.2f} | {e50:<8.2f} | {e200:<8.2f} | {r_si:<5.1f} | {bias:<8} | {reason_str}")

if __name__ == "__main__":
    analyze_eth()
