import sys
import os
sys.path.append(os.getcwd())

from datetime import datetime, timedelta
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from backend.app.models import Asset, PriceMinute
from backend.app.config import DATABASE_URL
from worker.worker_bot import calculate_bollinger_bands, calculate_rsi, calculate_sma, calculate_ema

engine = create_engine(DATABASE_URL)
SessionLocal = sessionmaker(bind=engine)
db = SessionLocal()

def analyze_time(symbol, target_time_str):
    # target_time_str is local time (UTC-3)
    # Convert to UTC
    local_dt = datetime.strptime(target_time_str, "%Y-%m-%d %H:%M")
    utc_dt = local_dt + timedelta(hours=3)
    
    print(f"\n--- Analizando {symbol} para {target_time_str} Local ({utc_dt.time()} UTC) ---")

    asset = db.query(Asset).filter(Asset.symbol == symbol).first()
    if not asset:
        print("Asset not found")
        return

    # Fetch enough history ending at utc_dt
    # We need ~50 periods before to calculate indicators correctly
    start_dt = utc_dt - timedelta(minutes=100)
    
    prices = db.query(PriceMinute).filter(
        PriceMinute.asset_id == asset.id,
        PriceMinute.timestamp <= utc_dt,
        PriceMinute.timestamp >= start_dt
    ).order_by(PriceMinute.timestamp.asc()).all()

    if not prices or prices[-1].timestamp != utc_dt:
        print(f"⚠️ No hay data exacta para {utc_dt}. Último: {prices[-1].timestamp if prices else 'None'}")
        if prices:
            print(f"Usando último disponible: {prices[-1].timestamp}")
    
    if not prices:
        return

    closes = [p.close for p in prices]
    volumes = [p.volume for p in prices]
    
    if len(closes) < 30:
        print("Data insuficiente.")
        return

    # Calculate Indicators
    upper, mid, lower = calculate_bollinger_bands(closes, 20, 2)
    rsi = calculate_rsi(closes, 14)
    vol_sma = calculate_sma(volumes, 20)
    ema9 = calculate_ema(closes, 9)
    ema21 = calculate_ema(closes, 21)
    
    # Get values at the target time (last index)
    c_price = closes[-1]
    c_upper = upper[-1]
    c_lower = lower[-1]
    c_rsi = rsi[-1]
    c_ema9 = ema9[-1]
    c_ema21 = ema21[-1]
    c_vol = volumes[-1]
    c_vol_avg = vol_sma[-1]

    # Analyze window around target
    print(f"\n--- VENTANA DE DATOS (±5 min) ---")
    print(f"{'Time (Local)':<18} | {'Open':<8} | {'High':<8} | {'Low':<8} | {'Close':<8} | {'Vol':<8} | {'EMA9':<8} | {'BB_Up':<8}")
    
    # Re-fetch a slightly larger slice for display
    window_start = utc_dt - timedelta(minutes=5)
    window_end = utc_dt + timedelta(minutes=5)
    
    window_prices = db.query(PriceMinute).filter(
        PriceMinute.asset_id == asset.id,
        PriceMinute.timestamp >= window_start,
        PriceMinute.timestamp <= window_end
    ).order_by(PriceMinute.timestamp.asc()).all()
    
    # We need context for indicators for each candle in window, this is expensive to recalc perfectly for every row efficiently without pandas,
    # but we can do a quick approximate loop or just rely on the main target analysis. 
    # Let's just print OHLV for the window to check Volume/Price match first.
    
    for p in window_prices:
        p_local = p.timestamp - timedelta(hours=3)
        print(f"{p_local.strftime('%H:%M:%S'):<18} | {p.open:<8.4f} | {p.high:<8.4f} | {p.low:<8.4f} | {p.close:<8.4f} | {p.volume:<8.0f} | {'-':<8} | {'-':<8}")

    print("\n--- DETALLE TARGET (15:40) ---")
    # ... (rest of original single point analysis)

print("Hora actual del sistema (UTC):", datetime.utcnow())

# Analyze XRP at 15:40
analyze_time("XRPUSDT", "2025-12-10 15:40")

db.close()
