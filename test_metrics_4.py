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

import datetime

for okx_hist, sig_id, outcome in history:
    pnl = okx_hist.pnl_order or 0.0
    fill = okx_hist.fill_pnl_sum or 0.0
    
    is_close = False
    if sig_id is None and (pnl or fill):
        is_close = True

    # Filter by date 2026-03-11
    dt = datetime.datetime.utcfromtimestamp(int(okx_hist.c_time)/1000)
    if dt.strftime('%Y-%m-%d') == '2026-03-11':
        if is_close:
            cierres += 1
        else:
            entradas += 1

print(f"ON 2026-03-11 -> Entradas: {entradas} | Cierres: {cierres}")

entradas_12 = 0
cierres_12 = 0
for okx_hist, sig_id, outcome in history:
    pnl = okx_hist.pnl_order or 0.0
    fill = okx_hist.fill_pnl_sum or 0.0
    is_close = False
    if sig_id is None and (pnl or fill): is_close = True
    dt = datetime.datetime.utcfromtimestamp(int(okx_hist.c_time)/1000)
    if dt.strftime('%Y-%m-%d') == '2026-03-12':
        if is_close: cierres_12 += 1
        else: entradas_12 += 1

print(f"ON 2026-03-12 -> Entradas: {entradas_12} | Cierres: {cierres_12}")

