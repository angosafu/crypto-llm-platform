
import requests
import time
from datetime import datetime, timezone
from sqlalchemy.orm import Session
import sys
import os

# Add parent dir to path to import backend modules
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from backend.app.database import SessionLocal
from backend.app.models import Asset, PriceMinute

# OKX REST API URL
OKX_API_URL = "https://www.okx.com/api/v5/market/history-candles"
# For recent data (last 1440 candles max per request usually)
OKX_API_URL_RECENT = "https://www.okx.com/api/v5/market/candles"

def backfill_asset(db: Session, asset: Asset, days: int = 2):
    print(f"🔄 Backfilling {asset.symbol} for last {days} days...")
    
    # OKX Symbol format: BTC-USDT-SWAP
    inst_id = f"{asset.symbol.replace('USDT', '')}-USDT-SWAP"
    
    # Calculate how many candles we need. 2 days * 24h * 60m = 2880 candles.
    # OKX limits to 100 per request standard, or 300? Let's check docs or use small chunks.
    # We will fetch in batches.
    
    limit = 100
    # Start time is now.
    after_ts = None # "after" in OKX API means OLDER than this timestamp (pagination moving backwards)
    
    total_fetched = 0
    target_candles = days * 24 * 60
    
    while total_fetched < target_candles:
        params = {
            "instId": inst_id,
            "bar": "1m",
            "limit": str(limit)
        }
        if after_ts:
            params["after"] = str(after_ts)
            
        try:
            # Use RECENT endpoint first, then history if needed? 
            # Actually standard /candles covers recent. /history-candles covers older.
            # For 2 days, standard /candles might be enough if we page back?
            # Let's try standard first.
            resp = requests.get(OKX_API_URL_RECENT, params=params, timeout=10)
            data = resp.json()
            
            if data["code"] != "0":
                print(f"❌ Error fetching OKX: {data}")
                break
                
            candles = data["data"]
            if not candles:
                print("⚠️ No more data returned.")
                break
                
            for c in candles:
                # Format: [ts, o, h, l, c, vol, volCcy, volCcyQuote, confirm]
                ts_ms = int(c[0])
                dt = datetime.fromtimestamp(ts_ms / 1000.0, timezone.utc).replace(tzinfo=None) # naive UTC for DB
                
                open_p = float(c[1])
                high_p = float(c[2])
                low_p = float(c[3])
                close_p = float(c[4])
                vol = float(c[5]) # Contract volume usually
                
                # Insert if not exists
                existing = db.query(PriceMinute).filter(
                    PriceMinute.asset_id == asset.id, 
                    PriceMinute.timestamp == dt
                ).first()
                
                if not existing:
                    pm = PriceMinute(
                        asset_id=asset.id,
                        timestamp=dt,
                        open=open_p,
                        high=high_p,
                        low=low_p,
                        close=close_p,
                        volume=vol
                    )
                    db.add(pm)
            
            db.commit()
            count = len(candles)
            total_fetched += count
            print(f"   Saved {count} candles. Last: {candles[-1][0]} ({datetime.fromtimestamp(int(candles[-1][0])/1000.0)})")
            
            # Pagination for next batch: "after" is the timestamp of the LAST candle received
            after_ts = candles[-1][0]
            
            time.sleep(0.2) # Rate limit limit
            
        except Exception as e:
            print(f"❌ Exception: {e}")
            break

def main():
    db = SessionLocal()
    try:
        assets = db.query(Asset).filter(Asset.is_active == True).all()
        print(f"Found {len(assets)} active assets.")
        
        for asset in assets:
            backfill_asset(db, asset)
            
    finally:
        db.close()

if __name__ == "__main__":
    main()
