import sys
sys.path.append("/Users/angosafu_server/crypto-llm-platform")
from backend.app.database import SessionLocal
from backend.app import models

db = SessionLocal()

history = db.query(models.OkxOrderHistory).order_by(models.OkxOrderHistory.u_time.desc()).limit(200).all()

ord_ids_in_limit = {h.ord_id for h in history}

entries = [h for h in history if db.query(models.SignalPerformance).filter(models.SignalPerformance.okx_order_id == h.ord_id).first()]

for e in entries:
    closes = db.query(models.OkxOrderHistory).filter(
        models.OkxOrderHistory.inst_id == e.inst_id,
        models.OkxOrderHistory.c_time >= e.c_time,
        models.OkxOrderHistory.ord_id != e.ord_id,
        models.OkxOrderHistory.side == ('sell' if e.side == 'buy' else 'buy')
    ).all()
    
    for c in closes:
        if c.ord_id not in ord_ids_in_limit:
            print(f"ANOMALY: Entry {e.ord_id} IS IN LIMIT (u_time={e.u_time}), but its Close {c.ord_id} IS NOT IN LIMIT (u_time={c.u_time})!")

