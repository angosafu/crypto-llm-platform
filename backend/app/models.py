from sqlalchemy import Column, Integer, String, Boolean, Float, DateTime, ForeignKey, UniqueConstraint
from sqlalchemy.orm import relationship
from .database import Base
from datetime import datetime

class SystemStatus(Base):
    __tablename__ = "system_status"
    service_name = Column(String, primary_key=True)
    last_heartbeat = Column(DateTime, default=lambda: datetime.utcnow())
    status = Column(String, default="running")
    details = Column(String, nullable=True)

class Asset(Base):
    __tablename__ = "assets"
    id = Column(Integer, primary_key=True, index=True)
    symbol = Column(String, unique=True, index=True)   # BTCUSDT
    base_asset = Column(String)
    quote_asset = Column(String)
    is_active = Column(Boolean, default=True)
    is_trading_active = Column(Boolean, default=False) # Bot Analysis ON/OFF vs Execution ON/OFF
    enforce_schedule = Column(Boolean, default=True) # New column

    prices = relationship("PriceMinute", back_populates="asset")
    signals = relationship("BotSignal", back_populates="asset")


class PriceMinute(Base):
    __tablename__ = "prices_minute"
    id = Column(Integer, primary_key=True, index=True)
    asset_id = Column(Integer, ForeignKey("assets.id"))
    timestamp = Column(DateTime, index=True)
    open = Column(Float)
    high = Column(Float)
    low = Column(Float)
    close = Column(Float)
    volume = Column(Float)
    # PR1 VWAP standardization: preserve legacy `volume` and add canonical volume fields.
    volume_raw = Column(Float, nullable=True)
    volume_base = Column(Float, nullable=True)
    volume_quote = Column(Float, nullable=True)

    asset = relationship("Asset", back_populates="prices")

    __table_args__ = (
        UniqueConstraint("asset_id", "timestamp", name="uix_asset_timestamp"),
    )


class BotSignal(Base):
    __tablename__ = "bot_signals"
    id = Column(Integer, primary_key=True, index=True)
    asset_id = Column(Integer, ForeignKey("assets.id"))
    timestamp = Column(DateTime, index=True)
    signal = Column(String)     # BUY / SELL / HOLD
    confidence = Column(Float)
    reason_text = Column(String)
    ml_probability = Column(Float, nullable=True) # Probabilidad predicha por el modelo RandomForest (Phase 3)
    ml_probability_v2 = Column(Float, nullable=True) # Punto 5 (2026-07-07): shadow del módulo entry-scoring v2

    asset = relationship("Asset", back_populates="signals")
    scores = relationship("BotSignalScore", back_populates="signal_rel", cascade="all, delete-orphan")
    performance = relationship("SignalPerformance", uselist=False, back_populates="signal_rel")


class BotSignalScore(Base):
    __tablename__ = "bot_signal_scores"
    id = Column(Integer, primary_key=True, index=True)
    signal_id = Column(Integer, ForeignKey("bot_signals.id"))
    component = Column(String)  # e.g. "Trend Bias", "BOS"
    score = Column(Float)       # e.g. 1.0, 2.5
    description = Column(String, nullable=True) # e.g. "Price > EMA200"

    signal_rel = relationship("BotSignal", back_populates="scores")


class SignalPerformance(Base):
    __tablename__ = "signal_performance"
    signal_id = Column(Integer, ForeignKey("bot_signals.id"), primary_key=True)
    asset_id = Column(Integer) # Denormalized redundancy for speed
    symbol = Column(String)
    signal_type = Column(String) 
    execution_type = Column(String, default="SWING_MODE") # SWING_MODE, DAY_MODE, DAY_MODE_BLOCKED 
    okx_order_id = Column(String, nullable=True) # New column to track exchange order ID 
    okx_order_id_b = Column(String, nullable=True) # Secondary order ID for split execution (runner)
    
    entry_time = Column(DateTime)
    entry_price = Column(Float)
    sl_price = Column(Float)
    tp1_price = Column(Float)
    tp2_price = Column(Float)
    tp3_price = Column(Float)
    
    highest_price = Column(Float)
    lowest_price = Column(Float)
    current_price = Column(Float)
    
    mfe_pct = Column(Float, default=0.0)
    mae_pct = Column(Float, default=0.0)
    
    status = Column(String, default='ACTIVE') # ACTIVE, CLOSED, TIMEOUT
    outcome = Column(String, nullable=True)   # TP_HIT, SL_HIT, TIMEOUT
    closed_at = Column(DateTime, nullable=True)
    
    position_size_usd = Column(Float, default=0.0)
    is_paper_trade = Column(Boolean, default=False)
    
    signal_rel = relationship("BotSignal", back_populates="performance")


class OkxOrderHistory(Base):
    """
    Sync OKX Historical Orders and their related Fills
    """
    __tablename__ = "okx_orders_history"
    
    ord_id = Column(String, primary_key=True)
    cl_ord_id = Column(String, index=True, nullable=True) # Linked to signal_performance
    inst_id = Column(String, index=True) # e.g. BTC-USDT-SWAP
    
    side = Column(String)     # buy / sell
    pos_side = Column(String) # long / short
    ord_type = Column(String) # limit / market / post_only
    state = Column(String)    # filled / canceled / live / partially_filled
    category = Column(String, nullable=True)
    
    avg_px = Column(Float, nullable=True)
    fill_px_last = Column(Float, nullable=True)
    acc_fill_sz = Column(Float, nullable=True)
    
    pnl_order = Column(Float, nullable=True)
    fee_order = Column(Float, nullable=True)
    
    fill_count = Column(Integer, default=0)
    fill_pnl_sum = Column(Float, nullable=True)
    fee_sum_fills = Column(Float, nullable=True)
    
    c_time = Column(String, index=True) # Unix ms local creation
    u_time = Column(String, index=True) # Unix ms last update - critical for incremental sync

class OkxActivePosition(Base):
    """
    Sync OKX Real-time Active Positions
    To be used as the absolute Source of Truth for group exposure and auto-healing
    """
    __tablename__ = "okx_active_positions"
    
    inst_id = Column(String, primary_key=True) # e.g. BTC-USDT-SWAP
    symbol = Column(String, index=True)        # e.g. BTCUSDT (normalized)
    
    pos_side = Column(String)  # long / short / net
    pos_size = Column(Float, default=0.0) # Number of contracts
    avg_px = Column(Float, nullable=True) # Average open price
    
    upl = Column(Float, nullable=True) # Unrealized PnL
    upl_ratio = Column(Float, nullable=True) # Unrealized PnL Ratio
    
    c_time = Column(String, nullable=True) # Position creation time
    u_time = Column(String, nullable=True) # Position last update time
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow) # Local DB sync time
