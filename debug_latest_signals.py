import sys
import os
import json
from datetime import datetime

# Add project root to path
sys.path.append(os.getcwd())

from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker
from backend.app.config import DATABASE_URL
from backend.app.models import BotSignal, Asset

# Setup DB connection
engine = create_engine(DATABASE_URL)
SessionLocal = sessionmaker(bind=engine)
db = SessionLocal()

def inspect_latest_signals():
    print(f"🔍 Inspecting latest signals in DB: {DATABASE_URL}")
    print("-" * 60)
    
    # Get last 5 signals
    signals = db.query(BotSignal).order_by(BotSignal.timestamp.desc()).limit(5).all()
    
    if not signals:
        print("❌ No signals found in database!")
        return

    for s in signals:
        asset = db.query(Asset).filter(Asset.id == s.asset_id).first()
        symbol = asset.symbol if asset else "UNKNOWN"
        print(f"🆔 ID: {s.id} | 🕒 Time: {s.timestamp} | 🪙 {symbol} | 🚦 {s.signal}")
        
        try:
            data = json.loads(s.reason_text)
            
            # Check for PIVOTS
            pivots = data.get('pivots')
            if pivots:
                print(f"   ✅ PIVOTS found: {len(pivots)} items")
                # print(f"      sample: {pivots[0]}")
            else:
                print("   ⚠️ NO PIVOTS in JSON")

            # Check for TREND LINE
            tl = data.get('trend_line')
            if tl:
                print(f"   ✅ TREND LINE found: {tl.get('type')} ({tl.get('touches')} touches)")
            else:
                print("   ⚠️ NO TREND LINE in JSON")
                
            # Check Market Phase
            phase = data.get('market_phase')
            print(f"   📊 Phase: {phase}")

        except Exception as e:
            print(f"   ❌ Error parsing JSON: {e}")
            print(f"   Raw Text: {s.reason_text[:100]}...")
        
        print("-" * 60)

if __name__ == "__main__":
    inspect_latest_signals()
