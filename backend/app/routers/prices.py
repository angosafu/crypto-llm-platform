# backend/app/routers/prices.py
"""Router for retrieving price data.
Provides endpoint:
- GET /prices?symbol=BTCUSDT&tf=1m : returns last N price candles for the symbol.
"""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session
from typing import List

from .. import models, schemas
from ..deps import get_db
from ..indicator_ssot import filter_closed_1m_candles, resample_ohlcv_by_time

router = APIRouter(prefix="/prices", tags=["prices"])

@router.get("/ticker", response_model=dict[str, float])
def get_ticker(db: Session = Depends(get_db)):
    """
    Returns the latest price for each active asset.
    Output: {"BTCUSDT": 98000.0, "ETHUSDT": 2700.0, ...}
    """
    assets = db.query(models.Asset).filter(models.Asset.is_active == True).all()
    ticker = {}
    for asset in assets:
        last_price = (
            db.query(models.PriceMinute)
            .filter(models.PriceMinute.asset_id == asset.id)
            .order_by(models.PriceMinute.timestamp.desc())
            .first()
        )
        if last_price:
            ticker[asset.symbol] = last_price.close
    return ticker


@router.get("", response_model=List[schemas.PriceMinuteSchema])
def get_prices(
    symbol: str = Query(..., description="Symbol, e.g., BTCUSDT"),
    limit: int = Query(30, ge=1, le=5000, description="Number of candles to return"),
    interval: str = Query("1m", regex="^(1m|5m|15m)$", description="Timeframe aggregation"),
    closed_only: bool | None = Query(None, description="Use only closed candles for aggregation"),
    db: Session = Depends(get_db),
):
    asset = db.query(models.Asset).filter(models.Asset.symbol == symbol.upper()).first()
    if not asset:
        raise HTTPException(status_code=404, detail="Asset not found")

    # Determine minutes multiplier
    mult = 1
    if interval == "5m": mult = 5
    elif interval == "15m": mult = 15
    
    # We need (limit * mult) source candles to build 'limit' aggregated candles
    fetch_limit = limit * mult
    
    # Fetch RAW 1m data (newest first)
    raw_prices = (
        db.query(models.PriceMinute)
        .filter(models.PriceMinute.asset_id == asset.id)
        .order_by(models.PriceMinute.timestamp.desc())
        .limit(fetch_limit)
        .all()
    )
    
    if closed_only is None:
        closed_only = interval in ("5m", "15m")

    if interval == "1m":
        if not closed_only:
            return raw_prices
        chronological = filter_closed_1m_candles(list(reversed(raw_prices)))
        return list(reversed(chronological))

    # Aggregation Logic
    if not raw_prices:
        return []

    # Process chronologically (oldest first)
    chronological = list(reversed(raw_prices))
    if closed_only:
        chronological = filter_closed_1m_candles(chronological)
    aggregated = resample_ohlcv_by_time(
        chronological,
        minutes=mult,
        complete_only=closed_only,
    )
        
    # Return last N
    return aggregated[-limit:]
