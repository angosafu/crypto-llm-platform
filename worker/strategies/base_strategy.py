from abc import ABC, abstractmethod
from typing import Dict, Any, Tuple
import datetime
from sqlalchemy.orm import Session
from .strategies_db import StrategyPosition

class BaseStrategy(ABC):
    """
    Abstract Base Class for isolated Strategies running in the StrategyRouter.
    """
    
    def __init__(self, strategy_id: str, config: Dict[str, Any]):
        self.strategy_id = strategy_id
        self.config = config
        
    @abstractmethod
    def evaluate(self, symbol: str, db_strat: Session, context: Dict[str, Any]) -> Tuple[str, Dict[str, Any]]:
        """
        Evaluate the strategy for the given symbol.
        Returns: Tuple[action, metadata]
        action: 'ENTRY_LONG', 'ENTRY_SHORT', 'CLOSE_LONG', 'CLOSE_SHORT', 'HOLD', 'ERROR'
        metadata: Dictionary containing reasoning, price targets, signal score, etc.
        """
        pass
        
    def get_active_position(self, symbol: str, db_strat: Session) -> StrategyPosition:
        """
        Returns the active isolated position from strategies_db.
        """
        pos_id = f"{symbol}_{self.strategy_id}"
        pos = db_strat.query(StrategyPosition).filter(
            StrategyPosition.id == pos_id,
            StrategyPosition.status == "ACTIVE"
        ).first()
        return pos

