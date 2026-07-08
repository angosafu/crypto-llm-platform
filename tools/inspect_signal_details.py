import sys
import os
sys.path.append(os.getcwd())

from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker
import json
import datetime
from backend.app.config import DATABASE_URL
from backend.app.models import BotSignal

engine = create_engine(DATABASE_URL)
SessionLocal = sessionmaker(bind=engine)
db = SessionLocal()

# Target time range: 11:45 to 12:00 UTC (assuming user meant 11:52 UTC)
# Also check 14:45 to 15:00 UTC just in case? No, future.

start_time = datetime.datetime(2026, 1, 30, 11, 40, 0)
end_time = datetime.datetime(2026, 1, 30, 12, 0, 0)

print(f"Searching for ADAUSDT signals between {start_time} and {end_time} UTC...")

query = text("""
    SELECT s.id, s.timestamp, s.signal, s.confidence, s.reason_text, a.symbol
    FROM bot_signals s
    JOIN assets a ON s.asset_id = a.id
    WHERE a.symbol = 'ADAUSDT'
    AND s.timestamp BETWEEN :start AND :end
    ORDER BY s.timestamp DESC
""")

signals = db.execute(query, {"start": start_time, "end": end_time}).fetchall()

if not signals:
    print("No signals found in 11:40-12:00 UTC range.")
    # Try broader search
    print("Trying broader search for today...")
    query_broad = text("""
        SELECT s.id, s.timestamp, s.signal, s.confidence, s.reason_text, a.symbol
        FROM bot_signals s
        JOIN assets a ON s.asset_id = a.id
        WHERE a.symbol = 'ADAUSDT'
        AND s.timestamp > '2026-01-30 00:00:00'
        ORDER BY s.timestamp DESC
        LIMIT 5
    """)
    signals = db.execute(query_broad).fetchall()

for s in signals:
    print(f"--------------------------------------------------")
    print(f"ID: {s.id}")
    print(f"Time: {s.timestamp}")
    print(f"Signal: {s.signal}")
    print(f"Confidence: {s.confidence}")
    try:
        reason = json.loads(s.reason_text)
        print("Reason JSON:")
        print(json.dumps(reason, indent=2))
    except:
        print(f"Reason raw: {s.reason_text}")
