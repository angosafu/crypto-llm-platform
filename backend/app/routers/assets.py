# backend/app/routers/assets.py
"""Router for managing crypto assets to track.
Provides endpoints to:
- POST   /assets   : add a new asset (symbol) to track.
- GET    /assets   : list all tracked assets.
- POST   /assets/activate   : activate tracking for a symbol.
- POST   /assets/deactivate : deactivate tracking for a symbol.
"""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from pydantic import BaseModel, Field

from .. import models
from ..deps import get_db
from .. import schemas

router = APIRouter(prefix="/assets", tags=["assets"])




class AssetToggle(BaseModel):
    symbol: str = Field(..., description="Symbol to activate/deactivate")


@router.post("", response_model=schemas.AssetOut, status_code=status.HTTP_201_CREATED)
def create_asset(payload: schemas.AssetCreate, db: Session = Depends(get_db)):
    symbol = payload.symbol.upper()
    existing = db.query(models.Asset).filter(models.Asset.symbol == symbol).first()
    if existing:
        raise HTTPException(status_code=400, detail="Asset already exists")
    asset = models.Asset(
        symbol=symbol, 
        base_asset=payload.base_asset.upper(),
        quote_asset=payload.quote_asset.upper(),
        is_active=True
    )
    db.add(asset)
    db.commit()
    db.refresh(asset)
    return asset


@router.get("", response_model=list[schemas.AssetOut])
def list_assets(db: Session = Depends(get_db)):
    return db.query(models.Asset).all()


@router.post("/activate", status_code=status.HTTP_200_OK)
def activate_asset(payload: AssetToggle, db: Session = Depends(get_db)):
    asset = db.query(models.Asset).filter(models.Asset.symbol == payload.symbol.upper()).first()
    if not asset:
        raise HTTPException(status_code=404, detail="Asset not found")
    
    # NEW LOGIC: Activation now means TRADING ACTIVATION
    # We ensure analysis is active too
    asset.is_active = True 
    asset.is_trading_active = True
    
    db.commit()
    return {"msg": f"{asset.symbol} TRADING activated"}


@router.post("/deactivate", status_code=status.HTTP_200_OK)
def deactivate_asset(payload: AssetToggle, db: Session = Depends(get_db)):
    asset = db.query(models.Asset).filter(models.Asset.symbol == payload.symbol.upper()).first()
    if not asset:
        raise HTTPException(status_code=404, detail="Asset not found")
    
    # NEW LOGIC: Deactivation now means TRADING DEACTIVATION ONLY
    # Asset remains active for analysis
    asset.is_trading_active = False
    
    db.commit()
    return {"msg": f"{asset.symbol} TRADING deactivated"}


@router.delete("/{symbol}", status_code=status.HTTP_204_NO_CONTENT)
def delete_asset(symbol: str, db: Session = Depends(get_db)):
    asset = db.query(models.Asset).filter(models.Asset.symbol == symbol.upper()).first()
    if not asset:
        raise HTTPException(status_code=404, detail="Asset not found")
    
    # Note: If cascade delete is not configured in SQLA models, this might fail if Prices depend on it.
    # Assuming standard cascade or loose constraints for now, or just delete.
    # Safe bet: Deleting an asset implies deleting its history? 
    # Usually yes. Let's assume standard deletion.
    
    db.delete(asset)
    db.commit()
    return None



