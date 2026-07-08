
import sqlite3
from datetime import datetime

DB_PATH = "cryptodb.sqlite" # In root

def check_latest_data():
    try:
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        
        # Join with assets to get symbol name
        query = """
        SELECT a.symbol, MAX(p.timestamp) as last_update, COUNT(p.id) as count 
        FROM prices_minute p
        JOIN assets a ON p.asset_id = a.id
        GROUP BY a.symbol
        """
        cursor.execute(query)
        rows = cursor.fetchall()
        conn.close()
        
        print("\n--- STATUS DE DATOS (Ingesta) ---")
        if not rows:
            print("❌ No se encontraron datos en la tabla 'prices_minute'.")
        else:
            print(f"{'SYMBOL':<20} | {'LAST UPDATE':<30} | {'COUNT':<10}")
            print("-" * 65)
            for row in rows:
                print(f"{row[0]:<20} | {str(row[1]):<30} | {row[2]:<10}")
            
            # Check freshness
            if rows:
                try:
                    # timestamps might be strings or datetime objects depending on how sqlite stored them.
                    # Usually strings in default sqlite without adapters.
                    # Attempt to parse one to check freshness
                    last_ts_str = max(str(row[1]) for row in rows)
                    print(f"\n🕒 Hora actual del sistema: {datetime.now()}")
                    print(f"🕒 Último dato en DB: {last_ts_str}")
                except Exception as e:
                    print(f"Error parsing date: {e}")
            
    except Exception as e:
        print(f"❌ Error leyendo DB: {e}")

if __name__ == "__main__":
    check_latest_data()
