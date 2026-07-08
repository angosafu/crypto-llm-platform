
import sqlite3
from datetime import datetime

DB_PATH = "cryptodb.sqlite"

def check_latest():
    try:
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        
        # Get assets
        cursor.execute("SELECT id, symbol FROM assets WHERE is_active=1")
        assets = cursor.fetchall()
        print(f"Found {len(assets)} active assets.")
        
        for asset_id, symbol in assets:
            # Check count in last 60 minutes
            cursor.execute("SELECT count(*) FROM prices_minute WHERE asset_id=? AND timestamp > datetime('now', '-60 minutes')", (asset_id,))
            count = cursor.fetchone()[0]
            
            cursor.execute("SELECT timestamp FROM prices_minute WHERE asset_id=? ORDER BY timestamp DESC LIMIT 1", (asset_id,))
            row = cursor.fetchone()
            latest = row[0] if row else "None"
            print(f"Asset {symbol}: Latest={latest}, Count(Last 1h)={count}")
        
        conn.close()
    except Exception as e:
        print(f"Error: {e}")

if __name__ == "__main__":
    check_latest()
