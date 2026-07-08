
import sqlite3
from tabulate import tabulate

DB_PATH = "cryptodb.sqlite"

def check_bot_status():
    try:
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        
        # Check if column exists to avoid error if script runs before schema update is effective
        cursor.execute("PRAGMA table_info(assets)")
        cols = [c[1] for c in cursor.fetchall()]
        
        has_trading_col = "is_trading_active" in cols
        
        if has_trading_col:
            cursor.execute("SELECT symbol, is_active, is_trading_active FROM assets")
            headers = ["Symbol", "Analysis (is_active)", "Trading (is_trading_active)"]
        else:
            cursor.execute("SELECT symbol, is_active FROM assets")
            headers = ["Symbol", "Analysis (is_active)"]
            
        rows = cursor.fetchall()
        
        # Formatting for readability
        formatted_rows = []
        for row in rows:
            r = list(row)
            # Convert booleans to icons
            r[1] = "✅ ON" if r[1] else "❌ OFF"
            if has_trading_col:
                r[2] = "✅ ON" if r[2] else "❌ OFF"
            formatted_rows.append(r)
            
        print(tabulate(formatted_rows, headers=headers, tablefmt="grid"))
        
        conn.close()
    except Exception as e:
        print(f"Error checking DB: {e}")

if __name__ == "__main__":
    check_bot_status()
