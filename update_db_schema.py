
import sqlite3

def add_status_column():
    db_path = "cryptodb.sqlite"
    try:
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        
        # Check if column exists
        cursor.execute("PRAGMA table_info(bot_signals)")
        columns = [info[1] for info in cursor.fetchall()]
        
        if "status" not in columns:
            print("Adding 'status' column to bot_signals table...")
            cursor.execute("ALTER TABLE bot_signals ADD COLUMN status TEXT DEFAULT 'OPEN'")
            conn.commit()
            print("Done.")
        else:
            print("'status' column already exists.")

        # Check assets table for is_trading_active
        cursor.execute("PRAGMA table_info(assets)")
        asset_cols = [info[1] for info in cursor.fetchall()]
        if "is_trading_active" not in asset_cols:
            print("Adding 'is_trading_active' column to assets table...")
            cursor.execute("ALTER TABLE assets ADD COLUMN is_trading_active BOOLEAN DEFAULT 0")
            conn.commit()
            print("Done.")
        else:
            print("'is_trading_active' column already exists.")
            
        conn.close()
    except Exception as e:
        print(f"Error updating DB: {e}")

if __name__ == "__main__":
    add_status_column()
