import sqlite3
import json

db = sqlite3.connect('cryptodb.sqlite')
cursor = db.cursor()

# Get BTC asset ID
cursor.execute("SELECT id FROM assets WHERE symbol='BTCUSDT'")
asset_id = cursor.fetchone()[0]

# Check signals
cursor.execute("""
    SELECT id, timestamp, signal, confidence, reason_text 
    FROM bot_signals 
    WHERE asset_id=? AND timestamp LIKE '2026-07-05 15:04%'
""", (asset_id,))
signal = cursor.fetchone()

if signal:
    sig_id = signal[0]
    print(f"Signal ID: {sig_id}")
    print(f"Reason: {json.loads(signal[4]).get('reason_msg')}")
    
    # Check signal_performance
    cursor.execute("SELECT execution_type, status, block_reason FROM signal_performance WHERE signal_id=?", (sig_id,))
    perf = cursor.fetchone()
    if perf:
        print(f"Execution Type: {perf[0]}")
        print(f"Status: {perf[1]}")
        print(f"Block Reason: {perf[2]}")
    else:
        print("No performance record found.")
        
    # Check score events
    cursor.execute("SELECT component, score FROM bot_signal_scores WHERE signal_id=?", (sig_id,))
    scores = cursor.fetchall()
    print("Scores:")
    for s in scores:
        print(f"  {s[0]}: {s[1]}")
else:
    print("No signal found")

db.close()
