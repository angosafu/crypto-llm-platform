# backend/app/routers/signals.py
"""
Router para recuperar señales del bot de trading y ejecutar órdenes manuales.

Endpoints:
- GET /signals
- GET /signals/history
- GET /signals/{signal_id}
- POST /signals/execute
"""

from typing import List
from fastapi import APIRouter, Depends, HTTPException, Query, Path, status
from sqlalchemy.orm import Session

from .. import models, schemas
from ..deps import get_db

router = APIRouter(
    prefix="/signals",
    tags=["signals"],
)

# ============================================================================
# 1) OBTENER ÚLTIMA SEÑAL
# ============================================================================
@router.get(
    "",
    response_model=schemas.SignalOut,
    summary="Obtener la última señal para un símbolo"
)
def get_latest_signal(
    symbol: str = Query(...),
    only_actionable: bool = Query(False),
    db: Session = Depends(get_db),
):
    symbol_norm = symbol.upper()

    asset = db.query(models.Asset).filter(models.Asset.symbol == symbol_norm).first()
    if not asset:
        raise HTTPException(status_code=404, detail="Asset not found")

    query = db.query(models.BotSignal).filter(models.BotSignal.asset_id == asset.id)

    if only_actionable:
        query = query.filter(models.BotSignal.signal.in_(["BUY", "SELL", "ENTRY_LONG", "ENTRY_SHORT"]))

    signal = query.order_by(models.BotSignal.timestamp.desc()).first()

    if not signal:
        raise HTTPException(status_code=404, detail="No signal found")

    return signal


# ============================================================================
# 2) HISTORIAL DE SEÑALES
# ============================================================================
@router.get(
    "/history",
    response_model=List[schemas.SignalOut],
    summary="Historial de señales para un símbolo"
)
def get_signal_history(
    symbol: str = Query(...),
    limit: int = Query(50, ge=1, le=1000),
    only_actionable: bool = Query(False),
    db: Session = Depends(get_db),
):
    symbol_norm = symbol.upper()

    asset = db.query(models.Asset).filter(models.Asset.symbol == symbol_norm).first()
    if not asset:
        raise HTTPException(status_code=404, detail="Asset not found")

    query = db.query(models.BotSignal).filter(models.BotSignal.asset_id == asset.id)

    if only_actionable:
        query = query.filter(models.BotSignal.signal.in_(["BUY", "SELL", "ENTRY_LONG", "ENTRY_SHORT"]))

    signals = (
        query
        .order_by(models.BotSignal.timestamp.desc())
        .limit(limit)
        .all()
    )

    return signals


# ============================================================================
# 3) OBTENER UNA SEÑAL POR ID
# ============================================================================
@router.get(
    "/{signal_id}",
    response_model=schemas.SignalOut,
    summary="Obtener una señal específica por ID",
)
def get_signal_by_id(
    signal_id: int = Path(...),
    db: Session = Depends(get_db),
):
    signal = db.query(models.BotSignal).filter(models.BotSignal.id == signal_id).first()
    if not signal:
        raise HTTPException(status_code=404, detail="Signal not found")
    return signal


# ============================================================================
# 4) EJECUTAR ORDEN MANUAL EN OKX (CORREGIDO)
# ============================================================================
@router.post(
    "/execute",
    summary="Ejecutar operación manual en Exchange (OKX)",
    description="Envía una orden MARKET LONG/SHORT a OKX usando OKXExecutor."
)
def execute_trade(
    trade: schemas.TradeExecute,
    db: Session = Depends(get_db),
):
    """
    FIXES APLICADOS:
    - Se corrige ordType para OKX ("market").
    - Se construye correctamente el pair: BTC/USDT:USDT
    - LONG/BUY -> "buy", SHORT/SELL -> "sell"
    - Se valida leverage, sl y tp.
    """

    try:
        from worker.okx_client import OKXClient
    except ImportError:
        raise HTTPException(
            status_code=500,
            detail="No se pudo importar OKXClient backend worker."
        )

    # --- Buscar activo ---
    asset = db.query(models.Asset).filter(models.Asset.symbol == trade.symbol.upper()).first()
    if not asset:
        raise HTTPException(status_code=404, detail=f"Asset {trade.symbol} not found")

        percentage_balance=trade.percentage,
        leverage=trade.leverage,
        sl_price=trade.sl_price or None,
        tp_price=trade.tp_price or None,
        entry_price=trade.entry_price or None,
        order_type="market",       # <--- FIX ordType ERROR
        mode="isolated"            # Recomendado
    )

    # Manejo de error de OKX
    if isinstance(response, dict) and response.get("status") == "error":
        raise HTTPException(status_code=500, detail=response.get("message"))

    # --- Retorno al frontend ---
    return {
        "msg": "Orden enviada correctamente",
        "exchange_payload": {
            "symbol": formatted_symbol,
            "side": side,
            "leverage": trade.leverage,
        },
        "exchange_response": response
    }
