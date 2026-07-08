import sqlite3

def migrate():
    conn = sqlite3.connect('cryptodb.sqlite')
    c = conn.cursor()
    try:
        c.execute("ALTER TABLE assets ADD COLUMN enforce_schedule BOOLEAN DEFAULT 1")
        print("✅ Column 'enforce_schedule' added successfully.")
    except sqlite3.OperationalError as e:
        if "duplicate column" in str(e):
            print("⚠️ Column 'enforce_schedule' already exists.")
        else:
            print(f"❌ Error adding column: {e}")
    conn.commit()
    conn.close()

if __name__ == "__main__":
    migrate()
