import os
from sqlalchemy import create_engine, Column, String, Float, DateTime, Boolean, JSON
from sqlalchemy.orm import declarative_base, sessionmaker
from datetime import datetime

DATABASE_URL_STRAT = "sqlite:///strategies.sqlite"

engine_strat = create_engine(
    DATABASE_URL_STRAT, 
    pool_pre_ping=True,
    connect_args={"timeout": 15}
)

BaseStrat = declarative_base()

class StrategyPosition(BaseStrat):
    """
    Isolated state tracker for independent strategies.
    Tracks active/closed positions explicitly launched by the Strategy modules.
    """
    __tablename__ = "strategy_positions"
    
    id = Column(String, primary_key=True) # symbol + "_" + strategy_id
    symbol = Column(String, index=True)
    strategy_id = Column(String, index=True)
    
    status = Column(String, default="CLOSED") # ACTIVE, CLOSED
    side = Column(String) # ENTRY_LONG, ENTRY_SHORT
    
    entry_price = Column(Float, nullable=True)
    size_usd = Column(Float, nullable=True)
    cl_ord_id = Column(String, nullable=True)
    
    entry_time = Column(DateTime, nullable=True)
    close_time = Column(DateTime, nullable=True)
    
    extra_meta = Column(JSON, default=dict)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

BaseStrat.metadata.create_all(bind=engine_strat)

SessionStratLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine_strat)

def get_strat_db():
    db = SessionStratLocal()
    try:
        yield db
    finally:
        db.close()
