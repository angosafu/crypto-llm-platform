import sys
sys.path.append("/Users/angosafu_server/crypto-llm-platform")
from backend.app.database import SessionLocal
from backend.app import models
from sqlalchemy.orm import outerjoin
import datetime
from sqlalchemy import or_, and_

db = SessionLocal()

history = db.query(
    models.OkxOrderHistory,
    models.SignalPerformance.signal_id,
    models.SignalPerformance.outcome,
).outerjoin(
    models.SignalPerformance,
    (models.OkxOrderHistory.ord_id == models.SignalPerformance.okx_order_id) |
    (models.OkxOrderHistory.ord_id == models.SignalPerformance.okx_order_id_b)
).order_by(
    models.OkxOrderHistory.u_time.desc()
).limit(200).all()

entradas = {}
cierres = {}

for okx_hist, sig_id, outcome in history:
    pnl = okx_hist.pnl_order or 0.0
    fill = okx_hist.fill_pnl_sum or 0.0
    is_close = False
    
    if sig_id is None and (pnl or fill):
        is_close = True
        
        c_time_ms = int(okx_hist.c_time)
        try:
            c_time_dt = datetime.datetime.fromtimestamp(c_time_ms / 1000.0, datetime.timezone.utc).replace(tzinfo=None)
            symbol_formatted = str(okx_hist.inst_id).replace("-SWAP", "").replace("-", "")
            
            upper_bound = c_time_dt + datetime.timedelta(hours=8)
            lower_bound = c_time_dt - datetime.timedelta(hours=8)

            parent_sig = db.query(models.SignalPerformance).filter(
                models.SignalPerformance.symbol == symbol_formatted,
                models.SignalPerformance.entry_time <= c_time_dt,
                or_(
                    models.SignalPerformance.outcome.in_(["ACTIVE", "SL_HIT", "TP_HIT", "CLOSED"]),
                    and_(
                        models.SignalPerformance.outcome == "TREND_GUARD",
                        models.SignalPerformance.okx_order_id != None
                    )
                ),
                or_(
                    models.SignalPerformance.closed_at == None,
                    models.SignalPerformance.closed_at.between(lower_bound, upper_bound)
                )
            ).all()

            if parent_sig:
                def get_time_diff(rec):
                    if rec.closed_at:
                        return abs((rec.closed_at - c_time_dt).total_seconds())
                    return abs((rec.entry_time - c_time_dt).total_seconds())
                best_match = min(parent_sig, key=get_time_diff)
                sig_id = best_match.signal_id
                outcome = best_match.outcome
        except:
            pass

    if is_close:
        if sig_id is not None:
            cierres[sig_id] = cierres.get(sig_id, 0) + 1
    else:
        if sig_id is not None:
            entradas[sig_id] = outcome
            
closed_entries = {k: v for k, v in entradas.items() if v in ['SL_HIT', 'TP_HIT', 'TREND_GUARD']}
missing_closes = [k for k in closed_entries if k not in cierres]

print(f"Total Entries with CLOSED outcome: {len(closed_entries)}")
print(f"Total entries missing their CIERRE row in top 200: {len(missing_closes)}")

