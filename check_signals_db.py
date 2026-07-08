
import sqlite3
from datetime import datetime

DB_PATH = "cryptodb.sqlite"

def check_signals():
    try:
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        
        cursor.execute("SELECT count(*) FROM bot_signals WHERE timestamp > '2025-12-19 00:00:00'")
        count = cursor.fetchone()[0]
        print(f"Signals today (UTC): {count}")
        
        cursor.execute("SELECT timestamp, signal, asset_id FROM bot_signals WHERE timestamp > '2025-12-19 00:00:00' ORDER BY timestamp DESC LIMIT 5")
        rows = cursor.fetchall()
        for row in rows:
            print(f"Signal: {row}")
        
        conn.close()
    except Exception as e:
        print(f"Error: {e}")

if __name__ == "__main__":
    check_signals()
