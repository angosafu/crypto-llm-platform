import os
import sys

# Change to the backend directory so absolute imports work
backend_path = "/Users/angosafu_server/crypto-llm-platform/backend"
sys.path.append(backend_path)

from app.database import SessionLocal
from app import models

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

for okx_hist, sig_id, outcome in history:
    pnl = okx_hist.pnl_order or 0.0
    fill = okx_hist.fill_pnl_sum or 0.0
    
    # Simulate metrics.py logic
    is_close = False
    if sig_id is None and (pnl or fill):
        is_close = True
        
    # If not a close, but it has no sig_id, it renders as ENTRADA in UI!
    if sig_id is None and not is_close:
        print(f"SUSPECT ENTRADA (No Pnl?): {okx_hist.ord_id} {okx_hist.inst_id} {okx_hist.side} {okx_hist.pos_side} PnL={okx_hist.pnl_order} FillPnl={okx_hist.fill_pnl_sum} State={okx_hist.state}")
