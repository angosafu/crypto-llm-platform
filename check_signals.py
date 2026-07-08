
import sqlite3
from datetime import datetime, timedelta

DB_PATH = "cryptodb.sqlite"

def check_recent_signals():
    try:
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        
        # Check signals from last hour
        since = datetime.utcnow() - timedelta(hours=1)
        
        query = f"""
        SELECT b.timestamp, a.symbol, b.signal, b.confidence 
        FROM bot_signals b 
        JOIN assets a ON b.asset_id = a.id 
        WHERE b.timestamp > '{since}' 
        ORDER BY b.timestamp DESC
        """
        
        cursor.execute(query)
        rows = cursor.fetchall()
        conn.close()
        
        print(f"\n--- SEÑALES DE LA ÚLTIMA HORA (UTC > {since}) ---")
        if not rows:
            print("❌ No se han generado señales en la última hora.")
        else:
            print(f"{'TIMESTAMP':<20} | {'SYMBOL':<10} | {'SIGNAL':<10} | {'CONFIDENCE':<10}")
            print("-" * 60)
            for row in rows:
                print(f"{row[0]:<20} | {row[1]:<10} | {row[2]:<10} | {row[3]:<10}")
            
    except Exception as e:
        print(f"❌ Error leyendo DB: {e}")

if __name__ == "__main__":
    check_recent_signals()
