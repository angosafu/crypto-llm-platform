
import sqlite3
import os

DB_PATH = "cryptodb.sqlite"

def migrate_split_columns():
    if not os.path.exists(DB_PATH):
        print(f"⚠️ DB not found at {DB_PATH}")
        return

    try:
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        
        print(f"Checking schema for table 'signal_performance'...")
        
        # Get existing columns
        cursor.execute("PRAGMA table_info(signal_performance)")
        columns_info = cursor.fetchall()
        column_names = [info[1] for info in columns_info]
        
        # Add okx_order_id if missing
        if "okx_order_id" not in column_names:
            print("Adding 'okx_order_id' column...")
            cursor.execute("ALTER TABLE signal_performance ADD COLUMN okx_order_id TEXT DEFAULT NULL")
            conn.commit()
            print("✅ 'okx_order_id' added.")
        else:
            print("ℹ️ 'okx_order_id' already exists.")

        # Add okx_order_id_b if missing
        if "okx_order_id_b" not in column_names:
            print("Adding 'okx_order_id_b' column...")
            cursor.execute("ALTER TABLE signal_performance ADD COLUMN okx_order_id_b TEXT DEFAULT NULL")
            conn.commit()
            print("✅ 'okx_order_id_b' added.")
        else:
            print("ℹ️ 'okx_order_id_b' already exists.")
            
        conn.close()
        print("Migration check complete.")

    except Exception as e:
        print(f"❌ Error during migration: {e}")

if __name__ == "__main__":
    migrate_split_columns()
