import os
import sys

# Add project root to path
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import create_engine, text
from backend.app.config import DATABASE_URL

def verify_column():
    print(f"🔌 Connecting to DB: {DATABASE_URL}")
    engine = create_engine(DATABASE_URL)
    
    with engine.connect() as conn:
        print("🔍 Verifying 'okx_order_id_b' in 'signal_performance'...")
        try:
            # Try to select the column. If it succeeds, the column exists.
            result = conn.execute(text("SELECT okx_order_id, okx_order_id_b FROM signal_performance LIMIT 5"))
            print("✅ Query Successful. Column exists.")
            rows = result.fetchall()
            for row in rows:
                print(f"   Row: A={row[0]}, B={row[1]}")
        except Exception as e:
            print(f"❌ Verification Failed: {e}")

if __name__ == "__main__":
    verify_column()
