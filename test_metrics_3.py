import sys
sys.path.append("/Users/angosafu_server/crypto-llm-platform")
from backend.app.database import SessionLocal
from backend.app import models

db = SessionLocal()
from sqlalchemy.orm import outerjoin

history = db.query(
    models.OkxOrderHistory,
    models.SignalPerformance.signal_id,
    models.SignalPerformance.outcome
).outerjoin(
    models.SignalPerformance,
    (models.OkxOrderHistory.ord_id == models.SignalPerformance.okx_order_id) |
    (models.OkxOrderHistory.ord_id == models.SignalPerformance.okx_order_id_b)
).order_by(
    models.OkxOrderHistory.u_time.desc()
).limit(100).all()

entradas = 0
cierres = 0

for okx_hist, sig_id, outcome in history:
    pnl = okx_hist.pnl_order or 0.0
    fill = okx_hist.fill_pnl_sum or 0.0
    
    is_close = False
    if sig_id is None and (pnl or fill):
        is_close = True
        
    if is_close:
        cierres += 1
    else:
        entradas += 1

print(f"Total: {len(history)} | Entradas: {entradas} | Cierres: {cierres}")
