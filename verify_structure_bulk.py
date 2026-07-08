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

def verify_bulk():
    symbols = ["AVAXUSDT", "BIGTIMEUSDT", "BNBUSDT", "NEARUSDT"]
    analyzer = StructureAnalyzer()
    
    print(f"{'SYMBOL':<15} | {'POINTS':<8} | {'PHASE':<12} | {'TREND LINE'}")
    print("-" * 60)

    for symbol in symbols:
        asset = db.query(Asset).filter(Asset.symbol == symbol).first()
        if not asset:
            print(f"{symbol:<15} | {'N/A':<8} | {'N/A':<12} | Asset Not Found")
            continue

        rows = (
            db.query(PriceMinute)
            .filter(PriceMinute.asset_id == asset.id)
            .order_by(PriceMinute.timestamp.desc())
            .limit(500)
            .all()
        )
        
        count = len(rows)
        if count < 50:
            print(f"{symbol:<15} | {count:<8} | {'N/A':<12} | Not enough data")
            continue
            
        data_objs = list(reversed(rows))
        closes = [x.close for x in data_objs]
        highs  = [x.high for x in data_objs]
        lows   = [x.low for x in data_objs]
        opens  = [x.open for x in data_objs]
        timestamps = [x.timestamp for x in data_objs]

        # 1. Swings
        swings = analyzer.find_swings(highs, lows, timestamps)
        
        # 2. Classify
        st_swings_classified, market_phase = analyzer.classify_structure(swings)
        
        # 3. Trend Line
        active_trend_line = analyzer.get_valid_trend_line(st_swings_classified, closes, opens, highs, lows, market_phase)
        
        tl_str = "NONE"
        if active_trend_line:
            tl_str = f"{active_trend_line['type']} ({active_trend_line['touches']} touches)"
            
        print(f"{symbol:<15} | {count:<8} | {market_phase:<12} | {tl_str}")

if __name__ == "__main__":
    verify_bulk()
