import sys
import os
import json
from datetime import datetime

# Add project root to path
sys.path.append(os.getcwd())

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from backend.app.config import DATABASE_URL
from backend.app.models import Asset, PriceMinute
from worker.structure_analyzer import StructureAnalyzer

# Setup DB connection
engine = create_engine(DATABASE_URL)
SessionLocal = sessionmaker(bind=engine)
db = SessionLocal()

def verify_sol():
    symbol = "SOLUSDT"
    print(f"🔍 Analyzing structure for {symbol}...")
    
    asset = db.query(Asset).filter(Asset.symbol == symbol).first()
    if not asset:
        print("Asset not found")
        return

    rows = (
        db.query(PriceMinute)
        .filter(PriceMinute.asset_id == asset.id)
        .order_by(PriceMinute.timestamp.desc())
        .limit(500)
        .all()
    )
    
    data_objs = list(reversed(rows))
    print(f"Data points: {len(data_objs)}")
    
    closes = [x.close for x in data_objs]
    highs  = [x.high for x in data_objs]
    lows   = [x.low for x in data_objs]
    opens  = [x.open for x in data_objs]
    timestamps = [x.timestamp for x in data_objs]

    analyzer = StructureAnalyzer()
    
    # 1. Swings
    swings = analyzer.find_swings(highs, lows, timestamps)
    print(f"Swings found: {len(swings)}")
    
    # 2. Classify
    st_swings_classified, market_phase = analyzer.classify_structure(swings)
    print(f"Market Phase: {market_phase}")
    
    # 3. Trend Line
    active_trend_line = analyzer.get_valid_trend_line(st_swings_classified, closes, opens, highs, lows, market_phase)
    
    if active_trend_line:
        print(f"✅ Active Trend Line: {active_trend_line.get('type')}")
        print(f"   Start: {active_trend_line.get('start_time')}")
        print(f"   End:   {active_trend_line.get('end_time')}")
    else:
        print("❌ No valid trend line found.")
        print("   Reason: Likely RANGE market or insufficient points.")

if __name__ == "__main__":
    verify_sol()
