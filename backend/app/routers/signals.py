# backend/app/routers/signals.py

from typing import List
from fastapi import APIRouter, Depends, HTTPException, Query, Path, status
from sqlalchemy.orm import Session

from .. import models, schemas
from ..deps import get_db

router = APIRouter(
    prefix="/signals",
    tags=["signals"],
)

from worker.structure_analyzer import StructureAnalyzer
from ..models import PriceMinute
from datetime import datetime, timedelta

# ---------------------------------------------------------
# 0) Market Structure Analysis (On Demand)
# ---------------------------------------------------------
@router.get("/structure/{symbol}")
def get_market_structure(symbol: str, interval: str = "5m", db: Session = Depends(get_db)):
    asset = db.query(models.Asset).filter(models.Asset.symbol == symbol.upper()).first()
    if not asset:
        raise HTTPException(404, "Asset not found")

    # Fetch data
    rows = (
        db.query(PriceMinute)
        .filter(PriceMinute.asset_id == asset.id)
        .order_by(PriceMinute.timestamp.desc())
        .limit(5000)
        .all()
    )
    if len(rows) < 50:
        return {"status": "error", "msg": "Not enough data"}

    data_objs = list(reversed(rows))
    closes = [x.close for x in data_objs]
    highs  = [x.high for x in data_objs]
    lows   = [x.low for x in data_objs]
    opens  = [x.open for x in data_objs]
    timestamps = [x.timestamp for x in data_objs] # datetime objects

    analyzer = StructureAnalyzer()
    
    # 1. Swings
    swings = analyzer.find_swings(highs, lows, timestamps)
    # 2. Classify
    st_swings_classified, market_phase = analyzer.classify_structure(swings)
    # 4. History Lines (Legacy)
    history_lines = analyzer.get_structure_history(st_swings_classified, closes, opens, highs, lows, market_phase)
    
    # 5. Trend Sessions (Robust)
    trend_sessions = analyzer.detect_trend_sequences(st_swings_classified, closes, opens, highs, lows, timestamps)
    
    # Serialize datetimes
    def serialize_pivot(p):
        p_copy = p.copy()
        if isinstance(p_copy.get('time'), (datetime)):
             p_copy['time'] = p_copy['time'].isoformat()
        return p_copy

    pivots_clean = [serialize_pivot(p) for p in st_swings_classified]
    
    lines_clean = []
    for line in history_lines:
        l_copy = line.copy()
        if isinstance(l_copy.get('start_time'), (datetime)):
             l_copy['start_time'] = l_copy['start_time'].isoformat()
        if isinstance(l_copy.get('end_time'), (datetime)):
             l_copy['end_time'] = l_copy['end_time'].isoformat()
        lines_clean.append(l_copy)
        
    sessions_clean = []
    for sess in trend_sessions:
        s_copy = sess.copy()
        if isinstance(s_copy.get('start_time'), (datetime)):
             s_copy['start_time'] = s_copy['start_time'].isoformat()
        if isinstance(s_copy.get('end_time'), (datetime)):
             s_copy['end_time'] = s_copy['end_time'].isoformat()
        sessions_clean.append(s_copy)
        
    # Active is the first one (most recent)
    active_trend_line = lines_clean[0] if lines_clean else None

    return {
        "market_phase": market_phase,
        "active_trend_line": active_trend_line,
        "trend_lines": lines_clean,
        "trend_sessions": sessions_clean, # New logic
        "pivots": pivots_clean[-100:] # Last 100 items for history
    }

# ---------------------------------------------------------
# 1) Última señal
# ---------------------------------------------------------
@router.get("", response_model=schemas.SignalOut)
def get_latest_signal(
    symbol: str = Query(...),
    only_actionable: bool = Query(False),
    db: Session = Depends(get_db),
):
    asset = db.query(models.Asset).filter(models.Asset.symbol == symbol.upper()).first()
    if not asset:
        raise HTTPException(404, "Asset not found")

    q = db.query(models.BotSignal).filter(models.BotSignal.asset_id == asset.id)

    if only_actionable:
        q = q.filter(models.BotSignal.signal.in_(["LONG", "SHORT", "BUY", "SELL", "ENTRY_LONG", "ENTRY_SHORT"]))

    signal = q.order_by(models.BotSignal.timestamp.desc()).first()
    if not signal:
        raise HTTPException(404, "No signal found")

    return signal


# ---------------------------------------------------------
# 2) Historial
# ---------------------------------------------------------
@router.get("/history", response_model=List[schemas.SignalOut])
def get_signal_history(
    symbol: str = Query(None),
    limit: int = Query(50, ge=1, le=5000),
    only_actionable: bool = Query(False),
    db: Session = Depends(get_db),
):
    from sqlalchemy.orm import joinedload
    
    q = db.query(models.BotSignal).options(joinedload(models.BotSignal.asset))

    if symbol:
        asset = db.query(models.Asset).filter(models.Asset.symbol == symbol.upper()).first()
        if not asset:
            # Si piden simbolo especifico y no existe, 404
            raise HTTPException(404, "Asset not found")
        q = q.filter(models.BotSignal.asset_id == asset.id)

    if only_actionable:
        q = q.filter(models.BotSignal.signal.in_(["LONG", "SHORT", "BUY", "SELL", "ENTRY_LONG", "ENTRY_SHORT"]))

    return q.order_by(models.BotSignal.timestamp.desc()).limit(limit).all()


# ---------------------------------------------------------
# 5) PERFORMANCE TRACKER
# ---------------------------------------------------------
@router.get("/performance", tags=["performance"])
def get_signal_performance(
    limit: int = 100,
    symbol: str = Query(None),
    status: str = Query(None),
    db: Session = Depends(get_db)
):
    from sqlalchemy import text
    
    # Raw SQL compatible with our independent worker's table
    # Added JOIN to bot_signals to get reason_text (for origin)
    query_str = """
        SELECT sp.*, bs.reason_text, bs.ml_probability, bs.ml_probability_v2
        FROM signal_performance sp
        LEFT JOIN bot_signals bs ON sp.signal_id = bs.id
        WHERE 1=1
    """
    params = {}
    
    if symbol:
        query_str += " AND sp.symbol = :symbol"
        params["symbol"] = symbol.upper()
        
    if status:
        query_str += " AND sp.status = :status"
        params["status"] = status.upper()
        
    query_str += " ORDER BY sp.signal_id DESC LIMIT :limit"
    params["limit"] = limit
    
    try:
        import json
        result = db.execute(text(query_str), params)
        rows = result.mappings().all()
        
        # Process rows to extract origin from reason_text
        processed_rows = []
        for row in rows:
            row_dict = dict(row)
            origin = "TREND" # Default
            if row_dict.get("reason_text"):
                try:
                    data = json.loads(row_dict["reason_text"])
                    if isinstance(data, dict):
                         origin = data.get("origin", "TREND")
                except:
                    pass
            row_dict["origin"] = origin
            # Ensure ml_probability is explicitly included in the final dict if available
            row_dict["ml_probability"] = row_dict.get("ml_probability", None)
            row_dict["ml_probability_v2"] = row_dict.get("ml_probability_v2", None)
            processed_rows.append(row_dict)
            
        return processed_rows
    except Exception as e:
        # Table might not exist yet if worker hasn't run
        print(f"Error fetching performance: {e}")
        return []

# ---------------------------------------------------------
# 3) Señal por ID
# ---------------------------------------------------------
@router.get("/{signal_id}", response_model=schemas.SignalOut)
def get_signal_by_id(signal_id: int, db: Session = Depends(get_db)):
    signal = db.query(models.BotSignal).filter(models.BotSignal.id == signal_id).first()
    if not signal:
        raise HTTPException(404, "Signal not found")
    return signal

@router.get("/{signal_id}/scores", response_model=List[schemas.ScoreOut])
def get_signal_scores(signal_id: int, db: Session = Depends(get_db)):
    scores = db.query(models.BotSignalScore).filter(models.BotSignalScore.signal_id == signal_id).all()
    # If empty, it returns [], which is fine
    return scores


# ---------------------------------------------------------
# 4) EJECUCIÓN MANUAL OKX (FIX DEFINITIVO)
# ---------------------------------------------------------
@router.post("/execute")
def execute_trade(
    trade: schemas.TradeExecute,
    db: Session = Depends(get_db),
):
    from worker.okx_client import OKXClient

    asset = db.query(models.Asset).filter(models.Asset.symbol == trade.symbol.upper()).first()
    if not asset:
        raise HTTPException(404, f"Asset {trade.symbol} not found")

    # 🔥 NORMALIZACIÓN ÚNICA Y DEFINITIVA
    signal_ui = trade.signal.upper()

    if signal_ui not in ("LONG", "SHORT"):
        raise HTTPException(
            status_code=400,
            detail=f"signal debe ser LONG o SHORT. Recibido: {signal_ui}"
        )

    executor = OKXClient()

    signal_data = {
        "signal": signal_ui,             # ✅ SOLO LONG / SHORT
        "price": trade.entry_price or 0,
        "sl": trade.sl_price or 0,
        "tp": trade.tp_price or 0,
        "order_type": trade.order_type,  # Soporte para Limit vs Market
    }

    response = executor.execute_order(
        signal_data=signal_data,
        symbol_raw=asset.symbol
    )

    if isinstance(response, dict) and response.get("status") == "error":
        raise HTTPException(500, response.get("message"))

    return {
        "msg": "Orden enviada correctamente",
        "details": response,
        "payload_sent": {
            "symbol": asset.symbol,
            "signal": signal_ui,
            "leverage": trade.leverage,
        }
    }

