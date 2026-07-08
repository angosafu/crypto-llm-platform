
import sqlite3

DB_PATH = "cryptodb.sqlite"

def check_assets():
    try:
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        query = "SELECT symbol, is_active FROM assets"
        cursor.execute(query)
        rows = cursor.fetchall()
        conn.close()
        
        print("\n--- ASSETS STATUS ---")
        print(f"{'SYMBOL':<20} | {'IS_ACTIVE':<10}")
        print("-" * 35)
        for row in rows:
            print(f"{row[0]:<20} | {row[1]:<10}")
            
    except Exception as e:
        print(f"❌ Error leyendo DB: {e}")

if __name__ == "__main__":
    check_assets()
