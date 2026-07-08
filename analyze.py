import json
import sqlite3
from datetime import datetime
import re

print("=== Analyzing worker_bot.log for BTC ===")
try:
    with open("logs/worker_bot.log", "r") as f:
        lines = f.readlines()
        btc_lines = [l for l in lines if "BTC" in l]
        print(f"Total BTC lines in worker_bot.log: {len(btc_lines)}")
        if btc_lines:
            print("Sample lines:")
            for l in btc_lines[-10:]:
                print(l.strip())
except Exception as e:
    print(f"Error reading log: {e}")

print("\n=== Checking SQLite DB for BTC Signals ===")
try:
    conn = sqlite3.connect("cryptodb.sqlite")
    conn.row_factory = sqlite3.Row
    c = conn.cursor()
    # Check signals table if it exists
    c.execute("SELECT name FROM sqlite_master WHERE type='table';")
    tables = [r[0] for r in c.fetchall()]
    print(f"Tables: {tables}")
    
    if "signals" in tables:
        c.execute("SELECT count(*) as c FROM signals WHERE symbol='BTCUSDT'")
        res = c.fetchone()
        print(f"Total BTC signals in DB: {res['c']}")
        
        c.execute("SELECT timestamp, action, strategy, reason FROM signals WHERE symbol='BTCUSDT' ORDER BY timestamp DESC LIMIT 5")
        print("Last 5 BTC signals:")
        for r in c.fetchall():
            print(dict(r))
except Exception as e:
    print(f"Error querying DB: {e}")

