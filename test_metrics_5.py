import sys
sys.path.append("/Users/angosafu_server/crypto-llm-platform")
from backend.app.database import SessionLocal
from backend.app import models

db = SessionLocal()

# Get recent entries (last 2 days)
entries = db.query(models.OkxOrderHistory).join(
    models.SignalPerformance,
    (models.OkxOrderHistory.ord_id == models.SignalPerformance.okx_order_id)
).filter(
    models.SignalPerformance.entry_time >= '2026-03-11'
).all()

for e in entries:
    # Look for a closing order
    closes = db.query(models.OkxOrderHistory).filter(
        models.OkxOrderHistory.inst_id == e.inst_id,
        models.OkxOrderHistory.c_time >= e.c_time,
        models.OkxOrderHistory.ord_id != e.ord_id,
        # Opposite side
        models.OkxOrderHistory.side == ('sell' if e.side == 'buy' else 'buy')
    ).all()
    
    if not closes:
        print(f"MISSING CLOSE: {e.inst_id} Entry_Ord={e.ord_id} c_time={e.c_time}")

print(f"Total entries checked: {len(entries)}")
