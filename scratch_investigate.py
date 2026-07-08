import sqlite3
from datetime import datetime, timedelta

db = sqlite3.connect('cryptodb.sqlite')
cursor = db.cursor()

# Get BTC asset ID
cursor.execute("SELECT id FROM assets WHERE symbol='BTCUSDT'")
asset_id = cursor.fetchone()[0]

# Check prices between 2026-07-05 14:00 and 17:00 (UTC)
cursor.execute("""
    SELECT timestamp, open, high, low, close 
    FROM prices_minute 
    WHERE asset_id=? AND timestamp LIKE '2026-07-05 1%' 
    ORDER BY timestamp ASC
""", (asset_id,))
prices = cursor.fetchall()

if prices:
    print(f"Found {len(prices)} price minutes. Range: {prices[0][0]} to {prices[-1][0]}")
    for p in prices:
        if '15:00' <= p[0].split()[1] <= '16:00':
            pass # We could print them all, but let's just see max min
            
    # Find min and max in that window
    window_prices = [p for p in prices if '15:00' <= p[0].split()[1] <= '16:00']
    if window_prices:
        min_p = min(x[3] for x in window_prices)
        max_p = max(x[2] for x in window_prices)
        print(f"Window 15:00-16:00: Min={min_p}, Max={max_p}")
else:
    print("No prices found for 2026-07-05")

# Check signals
cursor.execute("""
    SELECT timestamp, signal, confidence, reason_text 
    FROM bot_signals 
    WHERE asset_id=? AND timestamp LIKE '2026-07-05 1%'
    ORDER BY timestamp ASC
""", (asset_id,))
signals = cursor.fetchall()
print(f"\nSignals found: {len(signals)}")
for s in signals:
    print(f"[{s[0]}] {s[1]} (Conf: {s[2]})")

db.close()
