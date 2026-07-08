
from sqlalchemy import func
from sqlalchemy.orm import Session
import sys
import os
from datetime import datetime

# Add parent dir to path to import backend modules
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from backend.app.database import SessionLocal
from backend.app.models import Asset, PriceMinute

def check_data():
    db = SessionLocal()
    try:
        assets = db.query(Asset).filter(Asset.is_active == True).all()
        print(f"Checking data for {len(assets)} active assets in {db.bind.url}...")
        
        for asset in assets:
            # Get Min/Max/Count
            stats = db.query(
                func.min(PriceMinute.timestamp),
                func.max(PriceMinute.timestamp),
                func.count(PriceMinute.id)
            ).filter(PriceMinute.asset_id == asset.id).first()
            
            min_ts, max_ts, count = stats
            
            print(f"📊 {asset.symbol}: {count} candles")
            if min_ts:
                print(f"   📅 Start: {min_ts}")
                print(f"   📅 End:   {max_ts}")
            else:
                print("   ⚠️ No data found!")
            print("-" * 40)
            
    finally:
        db.close()

if __name__ == "__main__":
    check_data()
