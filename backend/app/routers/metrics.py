from typing import List
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from .. import models, schemas
from ..database import get_db

router = APIRouter(
    prefix="/metrics",
    tags=["metrics"],
)

# OKX USDT-margined swap contract sizes (ctVal verified from OKX API)
# notional = acc_fill_sz × CT_VAL × avg_px
CT_VAL_MAP = {
    "BTC-USDT-SWAP":     0.01,
    "ETH-USDT-SWAP":     0.1,
    "SOL-USDT-SWAP":     1.0,
    "AVAX-USDT-SWAP":    1.0,
    "BNB-USDT-SWAP":     0.01,
    "ADA-USDT-SWAP":     100.0,
    "DOGE-USDT-SWAP":    1000.0,
    "XRP-USDT-SWAP":     100.0,
    "XLM-USDT-SWAP":     100.0,
    "SUI-USDT-SWAP":     1.0,
    "INJ-USDT-SWAP":     0.1,
    "TRX-USDT-SWAP":     1000.0,
    "W-USDT-SWAP":       1.0,
    "LINK-USDT-SWAP":    1.0,
    "NEAR-USDT-SWAP":    10.0,
    "BIGTIME-USDT-SWAP": 10.0,
    "SHIB-USDT-SWAP":    1000000.0,
    "PEPE-USDT-SWAP":    10000000.0,
}
DEFAULT_LEVERAGE = 10

@router.get("/okx-history", response_model=List[schemas.OkxOrderHistoryResponse])
def get_okx_history(limit: int = Query(100, ge=1, le=500), db: Session = Depends(get_db)):
    """
    Get the latest synced OKX order history, joined with signal_performance
    to expose the original signal_id when available.
    """
    try:
        from sqlalchemy.orm import outerjoin
        # We join on either cl_ord_id matched to okx_order_id OR okx_order_id_b
        history = db.query(
            models.OkxOrderHistory,
            models.SignalPerformance.signal_id,
            models.SignalPerformance.outcome,
            models.BotSignal.confidence,
            models.BotSignal.reason_text
        ).outerjoin(
            models.SignalPerformance,
            (models.OkxOrderHistory.ord_id == models.SignalPerformance.okx_order_id) |
            (models.OkxOrderHistory.ord_id == models.SignalPerformance.okx_order_id_b)
        ).outerjoin(
            models.BotSignal,
            models.SignalPerformance.signal_id == models.BotSignal.id
        ).order_by(
            models.OkxOrderHistory.u_time.desc()
        ).limit(limit).all()

        results = []
        for okx_hist, sig_id, outcome, conf, reason in history:
            row_dict = {c.name: getattr(okx_hist, c.name) for c in okx_hist.__table__.columns}
            row_dict["signal_id"] = sig_id
            row_dict["outcome"] = outcome
            row_dict["confidence"] = conf
            row_dict["reason_text"] = reason
            row_dict["is_close_order"] = False
            row_dict["entry_price_signal"] = None
            row_dict["tp1_price"] = None
            row_dict["margin_est"] = None
            row_dict["tp_profit_est"] = None

            # Compute margin_est and tp_profit_est for direct open orders (already linked via sig_id)
            if sig_id is not None and outcome not in ("SL_HIT", "TP_HIT", "TREND_GUARD_SL", "TREND_GUARD_TP"):
                # Open order matched directly via ord_id → signal_performance
                try:
                    sp_direct = db.query(models.SignalPerformance).filter(
                        models.SignalPerformance.signal_id == sig_id
                    ).first()
                    if sp_direct:
                        row_dict["entry_price_signal"] = sp_direct.entry_price
                        row_dict["tp1_price"] = sp_direct.tp1_price
                        # Estimate notional using ctVal map
                        ct_val = CT_VAL_MAP.get(str(row_dict.get("inst_id", "")), 1.0)
                        acc = float(row_dict.get("acc_fill_sz") or 0)
                        avg = float(row_dict.get("avg_px") or 0)
                        if acc > 0 and avg > 0:
                            notional = acc * ct_val * avg
                            row_dict["margin_est"] = round(notional / DEFAULT_LEVERAGE, 2)
                            if sp_direct.tp1_price and sp_direct.entry_price and sp_direct.entry_price > 0:
                                tp_pct = (sp_direct.tp1_price - sp_direct.entry_price) / sp_direct.entry_price
                                row_dict["tp_profit_est"] = round(notional * tp_pct, 2)
                except Exception:
                    pass

            # Strict Hedge-Mode identification of Close orders, safely handles $0.00 Breakeven exits
            pos_side = row_dict.get("pos_side", "")
            side = row_dict.get("side", "")
            is_close_direction = (side == "sell" and pos_side == "long") or (side == "buy" and pos_side == "short")

            # If this is a closing order direction, process its parent signal
            if sig_id is None and is_close_direction:
                row_dict["is_close_order"] = True
                try:
                    c_time_ms = int(okx_hist.c_time)
                    from datetime import datetime
                    c_time_dt = datetime.utcfromtimestamp(c_time_ms / 1000.0)

                    # Find the most recently opened signal for this symbol before this closing time
                    symbol_formatted = str(okx_hist.inst_id).replace("-SWAP", "").replace("-", "")

                    from sqlalchemy import or_, and_
                    from datetime import timedelta

                    # v2: Tighter window (-24h open / +1h close) to avoid cross-day false matches.
                    # The +1h upper bound accounts for any bot detection lag.
                    upper_bound = c_time_dt + timedelta(hours=1)
                    lower_bound = c_time_dt - timedelta(hours=24)

                    # Determine expected signal_type from the close order direction:
                    # sell+long closes an ENTRY_LONG; buy+short closes an ENTRY_SHORT
                    if side == "sell" and pos_side == "long":
                        expected_signal_type = "ENTRY_LONG"
                    elif side == "buy" and pos_side == "short":
                        expected_signal_type = "ENTRY_SHORT"
                    else:
                        expected_signal_type = None

                    parent_sig_q = db.query(models.SignalPerformance).filter(
                        models.SignalPerformance.symbol == symbol_formatted,
                        models.SignalPerformance.entry_time <= c_time_dt,
                        or_(
                            models.SignalPerformance.status.in_(["ACTIVE", "CLOSED"]),
                            models.SignalPerformance.outcome.in_(["SL_HIT", "TP_HIT", "TIMEOUT"]),
                            and_(
                                models.SignalPerformance.outcome.like("TREND_GUARD%"),
                                models.SignalPerformance.okx_order_id != None
                            )
                        )
                    )

                    # Filter by expected signal_type to avoid cross-direction false matches
                    if expected_signal_type:
                        parent_sig_q = parent_sig_q.filter(
                            models.SignalPerformance.signal_type == expected_signal_type
                        )

                    # Helper: closed_at may be stored as ISO string with 'T' separator, not datetime.
                    # SQLite string comparison breaks between() for this format (T > space in ASCII).
                    # We normalize in Python instead.
                    def _parse_dt(val):
                        if isinstance(val, datetime):
                            return val
                        if isinstance(val, str):
                            normed = val.replace("T", " ")
                            for fmt in ("%Y-%m-%d %H:%M:%S.%f", "%Y-%m-%d %H:%M:%S"):
                                try:
                                    return datetime.strptime(normed[:26], fmt)
                                except ValueError:
                                    continue
                        return None

                    # Python-side time window filter (avoids SQLite T vs space format bug)
                    records = parent_sig_q.all()
                    filtered = [
                        r for r in records
                        if _parse_dt(r.closed_at) is None or (lower_bound <= _parse_dt(r.closed_at) <= upper_bound)
                    ]

                    if filtered:
                        def get_time_diff(rec):
                            ca = _parse_dt(rec.closed_at)
                            if ca:
                                return abs((ca - c_time_dt).total_seconds())
                            et = _parse_dt(rec.entry_time)
                            return abs((et - c_time_dt).total_seconds()) if et else float("inf")

                        best_match = min(filtered, key=get_time_diff)
                        parent_sig = best_match
                    else:
                        parent_sig = None
                    
                    if parent_sig:
                         row_dict["signal_id"] = parent_sig.signal_id
                         row_dict["outcome"] = parent_sig.outcome
                         row_dict["entry_price_signal"] = parent_sig.entry_price
                         row_dict["tp1_price"] = parent_sig.tp1_price
                         # For close orders: compute margin_est and tp_profit_est using ctVal map
                         # (same approach as open orders — keeps both columns independent from pnl_order)
                         try:
                             ct_val = CT_VAL_MAP.get(str(row_dict.get("inst_id", "")), 1.0)
                             acc = float(row_dict.get("acc_fill_sz") or 0)
                             entry_p = float(parent_sig.entry_price or 0)
                             if acc > 0 and entry_p > 0:
                                 notional = acc * ct_val * entry_p
                                 row_dict["margin_est"] = round(notional / DEFAULT_LEVERAGE, 2)
                                 if parent_sig.tp1_price and parent_sig.entry_price > 0:
                                     tp_pct = (parent_sig.tp1_price - parent_sig.entry_price) / parent_sig.entry_price
                                     row_dict["tp_profit_est"] = round(notional * tp_pct, 2)
                         except Exception:
                             pass
                         # Also fetch BotSignal data for tags
                         parent_bot_sig = db.query(models.BotSignal).filter(models.BotSignal.id == parent_sig.signal_id).first()
                         if parent_bot_sig:
                             row_dict["confidence"] = parent_bot_sig.confidence
                             row_dict["reason_text"] = parent_bot_sig.reason_text


                             
                except Exception as ex:
                    pass

            results.append(row_dict)

        return results
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
