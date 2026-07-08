import sys
import os
from sqlalchemy import create_engine, text, inspect

# Adjust path to find backend
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

try:
    from backend.app.database import DATABASE_URL
except ImportError:
    DATABASE_URL = "sqlite:///./sql_app.db" # Default fallback

def upgrade_db():
    print(f"Connecting to {DATABASE_URL}...")
    engine = create_engine(DATABASE_URL)
    
    inspector = inspect(engine)
    columns = [c['name'] for c in inspector.get_columns('signal_performance')]
    
    if 'okx_order_id_b' in columns:
        print("Column 'okx_order_id_b' already exists. Skipping.")
    else:
        print("Adding column 'okx_order_id_b'...")
        with engine.connect() as conn:
            conn.execute(text("ALTER TABLE signal_performance ADD COLUMN okx_order_id_b VARCHAR(128)"))
            conn.commit() # Important for some drivers
            print("Column added successfully.")

if __name__ == "__main__":
    upgrade_db()
