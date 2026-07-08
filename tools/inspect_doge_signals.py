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

# Search for signals in the last 2 hours
start_time = datetime.datetime.utcnow() - datetime.timedelta(hours=2)

print(f"Searching for DOGE signals since {start_time} UTC...")

query = text("""
    SELECT s.id, s.timestamp, s.signal, s.confidence, s.reason_text, a.symbol
    FROM bot_signals s
    JOIN assets a ON s.asset_id = a.id
    WHERE a.symbol = 'DOGEUSDT'
    AND s.timestamp > :start
    ORDER BY s.timestamp DESC
    LIMIT 10
""")

signals = db.execute(query, {"start": start_time}).fetchall()

for s in signals:
    print(f"--------------------------------------------------")
    print(f"ID: {s.id}")
    print(f"Time (UTC): {s.timestamp}")
    print(f"Signal: {s.signal}")
    print(f"Confidence: {s.confidence}")
    try:
        reason = json.loads(s.reason_text)
        print(f"Tier: {reason.get('tier')}")
        print(f"Reason Msg: {reason.get('reason_msg')}")
        executed_size = reason.get('executed_size_usd')
        if executed_size:
            print(f"✅ EXECUTED SIZE: ${executed_size}")
    except:
        pass
