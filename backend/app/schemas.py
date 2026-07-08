from pydantic import BaseModel
from datetime import datetime

class AssetBase(BaseModel):
    symbol: str
    base_asset: str
    quote_asset: str

class AssetCreate(AssetBase):
    pass

class AssetOut(AssetBase):
    id: int
    is_active: bool
    is_trading_active: bool = False
    enforce_schedule: bool = True
    class Config:
        from_attributes = True

class PriceOut(BaseModel):
    timestamp: datetime
    open: float
    high: float
    low: float
    close: float
    volume: float
    class Config:
        from_attributes = True

class SignalOut(BaseModel):
    id: int
    timestamp: datetime
    signal: str
    confidence: float
    reason_text: str
    ml_probability: float | None = None
    ml_probability_v2: float | None = None
    asset: AssetOut | None = None
    class Config:
        from_attributes = True

class LLMChatRequest(BaseModel):
    message: str
    symbols: list[str] = []

class PriceMinuteSchema(PriceOut):
    """Schema for PriceMinute model used in API responses."""
    class Config:
        from_attributes = True

class TradeExecute(BaseModel):
    symbol: str
    signal: str  # 'LONG' or 'SHORT'
    leverage: int = 10
    percentage: float = 1.0  # 1% risk usually, or balance pct
    sl_price: float = 0.0
    tp_price: float = 0.0
    entry_price: float = 0.0
    order_type: str = "limit"

class PerformanceOut(BaseModel):
    symbol: str
    signal_type: str
    execution_type: str | None = "STANDARD"
    okx_order_id: str | None = None
    entry_time: datetime
    entry_price: float
    current_price: float
    pnl_pct: float = 0.0 # Calculated field or from DB
    status: str
    is_paper_trade: bool
    position_size_usd: float
    origin: str | None = None # Extracted from reason_text
    ml_probability: float | None = None
    ml_probability_v2: float | None = None

    class Config:
        from_attributes = True

class ScoreOut(BaseModel):
    id: int
    component: str
    score: float
    description: str | None = None
    class Config:
        from_attributes = True

class OkxOrderHistoryResponse(BaseModel):
    ord_id: str
    cl_ord_id: str | None = None
    signal_id: int | None = None
    outcome: str | None = None
    confidence: float | None = None
    reason_text: str | None = None
    inst_id: str
    side: str | None = None
    pos_side: str | None = None
    state: str | None = None
    avg_px: float | None = None
    fill_px_last: float | None = None
    acc_fill_sz: float | None = None
    pnl_order: float | None = None
    fill_count: int | None = None
    c_time: str | None = None
    u_time: str | None = None
    is_close_order: bool = False

    # Signal-derived fields for investment & TP display
    entry_price_signal: float | None = None
    tp1_price: float | None = None
    margin_est: float | None = None      # Estimated margin invested (USD)
    tp_profit_est: float | None = None   # Estimated profit at TP (USD), or actual PnL for closes

    class Config:
        from_attributes = True
