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
        # Try to find closest
        pass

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

    # Previous candle values
    p_ema9 = ema9[-2]
    p_ema21 = ema21[-2]

    print(f"Price: {c_price:.2f}")
    print(f"BB Upper: {c_upper:.2f} | BB Lower: {c_lower:.2f}")
    print(f"RSI: {c_rsi:.2f}")
    print(f"EMA 9: {c_ema9:.2f} | EMA 21: {c_ema21:.2f}")
    
    crossover_up = p_ema9 <= p_ema21 and c_ema9 > c_ema21
    crossover_down = p_ema9 >= p_ema21 and c_ema9 < c_ema21
    
    print(f"Bands Logic: Near Upper? {c_price >= c_upper*0.998}. Near Lower? {c_price <= c_lower*1.002}")
    print(f"EMA Relation: 9 > 21? {c_ema9 > c_ema21}")
    print(f"Crossover UP (Buy Trend)? {crossover_up}")
    print(f"Crossover DOWN (Sell Trend)? {crossover_down}")

print("Hora actual del sistema (UTC):", datetime.utcnow())

# Hoy es 2025-12-10
today = "2025-12-10"
analyze_time("ETHUSDT", f"{today} 12:56")
analyze_time("ETHUSDT", f"{today} 14:00")

db.close()
