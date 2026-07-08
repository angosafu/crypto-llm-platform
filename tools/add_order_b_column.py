import os
import sys

# Add project root to path
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import create_engine, text
from backend.app.config import DATABASE_URL

def add_column():
    print(f"🔌 Connecting to DB: {DATABASE_URL}")
    engine = create_engine(DATABASE_URL)
    
    with engine.connect() as conn:
        print("🔍 Checking if column 'okx_order_id_b' exists in 'signal_performance'...")
        try:
            # Check if column exists (SQLite specific check, adaptable)
            # For SQLite, we can just try to SELECT it, if fails, add it.
            # Or assume it doesn't exist if this script is run.
            conn.execute(text("SELECT okx_order_id_b FROM signal_performance LIMIT 1"))
            print("✅ Column 'okx_order_id_b' already exists. No action needed.")
        except Exception as e:
            print(f"⚠️ Column missing (Expected error: {str(e)}). Adding it now...")
            try:
                conn.execute(text("ALTER TABLE signal_performance ADD COLUMN okx_order_id_b VARCHAR(128)"))
                conn.commit()
                print("✅ APPROVED: Column 'okx_order_id_b' added successfully.")
            except Exception as e2:
                 print(f"❌ ERROR adding column: {e2}")

if __name__ == "__main__":
    add_column()
