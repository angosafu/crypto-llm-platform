import os
import pandas as pd
from sqlalchemy import create_engine, text
import sys

# Setup
DB_URL = os.getenv("DATABASE_URL", "sqlite:///./cryptodb.sqlite")
CANDLES_FILE = "candles.csv"

def run():
    print(f"--- Exporting Candles ---")
    
    # 2. DB Connect
    try:
        print(f"Connecting to DB: {DB_URL}")
        engine = create_engine(DB_URL)
        conn = engine.connect()
    except Exception as e:
        print(f"No DB Access: {e}. Skipping export.")
        return

    # 3. Query
    try:
        # Fetch all active assets
        print("Fetching active assets list...")
        q_assets = text("SELECT symbol FROM assets WHERE is_active=1")
        assets_res = conn.execute(q_assets).fetchall()
        symbols = [r[0] for r in assets_res]
        
        if not symbols:
             print("No active assets found in DB.")
             return

        print(f"Found {len(symbols)} active assets. Starting export...")
        
        for p in symbols:
            print(f"Checking {p}...")
            # Wrap query in text()
            q_id = text(f"SELECT id FROM assets WHERE symbol = '{p}'")
            aid = conn.execute(q_id).fetchone()
            if not aid:
                print(f"Asset {p} not found in DB.")
                continue
            
            asset_id = aid[0]
            
            q_candles = f"""
            SELECT '{p}' as symbol, timestamp, open, high, low, close, volume 
            FROM prices_minute 
            WHERE asset_id = {asset_id}
            ORDER BY timestamp DESC
            LIMIT 5000
            """
            
            df = pd.read_sql(q_candles, conn)
            
            if not df.empty:
                # Append to CSV
                header = not os.path.exists(CANDLES_FILE)
                df.to_csv(CANDLES_FILE, mode='a', header=header, index=False)
                print(f"Exported {len(df)} candles for {p} to {CANDLES_FILE}")
            else:
                print(f"No candle data for {p}")
                
        print("✅ Candle export complete.")
        
    except Exception as e:
        print(f"Error during export: {e}")
    finally:
        conn.close()

if __name__ == "__main__":
    # Clear existing file if needed (optional)
    if os.path.exists(CANDLES_FILE):
        os.remove(CANDLES_FILE)
    run()
