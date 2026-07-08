from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker
import datetime
import os

# Connect to DB
DATABASE_URL = "sqlite:///./cryptodb.sqlite"
engine = create_engine(DATABASE_URL)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

def clean_stuck_trades():
    db = SessionLocal()
    try:
        # Define threshold: Trades older than 1 hour that are still ACTIVE
        limit_time = datetime.datetime.utcnow() - datetime.timedelta(hours=1)
        
        query = text("""
            UPDATE signal_performance 
            SET status = 'CLOSED', outcome = 'MANUAL_CLEANUP', closed_at = :now 
            WHERE status = 'ACTIVE' AND entry_time < :limit_time
        """)
        
        result = db.execute(query, {"now": datetime.datetime.utcnow(), "limit_time": limit_time})
        db.commit()
        print(f"✅ Closed {result.rowcount} stuck trades.")
        
    except Exception as e:
        print(f"❌ Error: {e}")
        db.rollback()
    finally:
        db.close()

if __name__ == "__main__":
    clean_stuck_trades()
