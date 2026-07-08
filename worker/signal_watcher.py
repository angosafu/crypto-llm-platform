import time
import json
import sched
from datetime import datetime
from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy import text
import sys
import os

# Ensure backend path is in sys.path
sys.path.append(os.getcwd())

from backend.app.models import Asset, PriceMinute, BotSignal
from backend.app.config import DATABASE_URL

engine = create_engine(
    DATABASE_URL,
    pool_pre_ping=True,
    connect_args={"timeout": 30} if "sqlite" in DATABASE_URL else {}
)

@event.listens_for(Engine, "connect")
def set_sqlite_pragma(dbapi_connection, connection_record):
    if "sqlite" in DATABASE_URL:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.execute("PRAGMA synchronous=FULL")
        cursor.execute("PRAGMA busy_timeout=30000")
        cursor.close()

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

def get_signal_metrics(signal_obj):
    """Parse JSON reason_text to get critical levels."""
    try:
        if not signal_obj.reason_text:
            return None
        data = json.loads(signal_obj.reason_text)
        return {
            "sl": float(data.get("sl", 0)),
            "tp3": float(data.get("tp3", 0)),
            "entry": float(data.get("price", 0)),
            "is_long": "BUY" in signal_obj.signal or "LONG" in signal_obj.signal
        }
    except Exception as e:
        print(f"Error parsing signal {signal_obj.id}: {e}")
        return None

def check_signals():
    session = SessionLocal()
    try:
        # Get active signals (OPEN or ACTIVE)
        # We also need to check NULL just in case
        signals = session.query(BotSignal).filter(
            (BotSignal.status == "OPEN") | 
            (BotSignal.status == "ACTIVE") | 
            (BotSignal.status == None)
        ).all()
        
        if not signals:
            print(f"[{datetime.now().strftime('%H:%M:%S')}] No active signals to monitor.")
            return

        print(f"[{datetime.now().strftime('%H:%M:%S')}] Monitoring {len(signals)} active signals...")

        for s in signals:
            metrics = get_signal_metrics(s)
            if not metrics:
                continue
                
            sl = metrics["sl"]
            tp3 = metrics["tp3"]
            entry = metrics["entry"]
            is_long = metrics["is_long"]
            
            # Default status if None
            current_status = s.status if s.status else "OPEN"
            
            # Fetch subsequent candles
            # Ideally we only fetch candles AFTER the signal timestamp
            # Optimization: only fetch candles after the last check? 
            # For simplicity now: fetch all candles > signal.timestamp
            candles = session.query(PriceMinute).filter(
                PriceMinute.asset_id == s.asset_id,
                PriceMinute.timestamp >= s.timestamp
            ).order_by(PriceMinute.timestamp.asc()).all()
            
            if not candles:
                continue

            # Re-evaluate state from start of signal to ensure consistency
            # Or continue from current state?
            # Re-evaluating allows us to correct missed events if the watcher was off.
            
            # State Machine
            # OPEN -> ACTIVE -> [SL_HIT | TP_HIT]
            
            temp_status = "OPEN" # Start fresh assumption for re-play
            
            for c in candles:
                # Check Entry Trigger (Phase 1)
                if temp_status == "OPEN":
                    # Did we touch entry?
                    # LONG: Low <= Entry <= High
                    # SHORT: Low <= Entry <= High
                    if c.low <= entry <= c.high:
                        temp_status = "ACTIVE"
                    
                    # Also, if we are already seeing price BEYOND entry (e.g. gaps), maybe activate?
                    # For now strict touch or cross.

                # Check Outcomes (Phase 2)
                if temp_status == "ACTIVE":
                    if is_long:
                        if c.low <= sl:
                            temp_status = "SL_HIT"
                            break
                        if c.high >= tp3:
                            temp_status = "TP_HIT"
                            break
                    else: # SHORT
                        if c.high >= sl:
                            temp_status = "SL_HIT"
                            break
                        if c.low <= tp3:
                            temp_status = "TP_HIT"
                            break
            
            # Update DB if changed
            if temp_status != current_status:
                print(f"🔄 Signal {s.id} ({s.asset_id}) {current_status} -> {temp_status}")
                s.status = temp_status
                
        session.commit()
        
    except Exception as e:
        print(f"Error in watcher loop: {e}")
        session.rollback()
    finally:
        session.close()

if __name__ == "__main__":
    print("🚀 Signal Watcher Started (Ctrl+C to stop)")
    while True:
        check_signals()
        time.sleep(10) # Run every 10 seconds
