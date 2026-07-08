
import sqlite3
from backend.app.config import DATABASE_URL

# DATABASE_URL is usually 'sqlite:///./cryptodb.sqlite'
# Extract path
db_path = DATABASE_URL.replace("sqlite:///", "")
if db_path.startswith("./"):
    db_path = db_path[2:]

print(f"Migrating database at: {db_path}")

try:
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    # Check if table exists
    cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='system_status';")
    result = cursor.fetchone()
    
    if not result:
        print("Creating table 'system_status'...")
        cursor.execute("""
            CREATE TABLE system_status (
                service_name TEXT PRIMARY KEY,
                last_heartbeat TIMESTAMP,
                status TEXT,
                details TEXT
            )
        """)
        conn.commit()
        print("✅ Table created successfully.")
    else:
        print("ℹ️ Table 'system_status' already exists. Skipping.")

    conn.close()

except Exception as e:
    print(f"❌ Migration failed: {e}")
