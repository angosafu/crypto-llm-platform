
import sqlite3

DB_PATH = "cryptodb.sqlite"

def activate_assets():
    try:
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        query = "UPDATE assets SET is_active = 1"
        cursor.execute(query)
        conn.commit()
        print(f"✅ Updated {cursor.rowcount} assets to Active.")
        conn.close()
            
    except Exception as e:
        print(f"❌ Error updating DB: {e}")

if __name__ == "__main__":
    activate_assets()
