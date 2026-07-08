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
        print("🔍 Checking if column 'ml_probability_v2' exists in 'bot_signals'...")
        try:
            conn.execute(text("SELECT ml_probability_v2 FROM bot_signals LIMIT 1"))
            print("✅ Column 'ml_probability_v2' already exists. No action needed.")
        except Exception as e:
            print(f"⚠️ Column missing (Expected error: {str(e)}). Adding it now...")
            try:
                conn.execute(text("ALTER TABLE bot_signals ADD COLUMN ml_probability_v2 FLOAT"))
                conn.commit()
                print("✅ APPROVED: Column 'ml_probability_v2' added successfully.")
            except Exception as e2:
                print(f"❌ ERROR adding column: {e2}")

if __name__ == "__main__":
    add_column()
