from typing import Dict, Any, Tuple
import datetime
from sqlalchemy.orm import Session

from .base_strategy import BaseStrategy
from .strategies_db import StrategyPosition
from .okx_market_data import OKXMarketData

# We import calculate_supertrend from worker_bot or indicator_ssot. 
# For encapsulation, let's implement the pure Ta.SuperTrend as used by TradingView (ATR based)
# TV Supertrend matches standard logic: hl2 +/- (mult * atr).

def calc_st_arrays(df_klines: list, period: int, mult: float):
    # Matches the exact worker_bot.calculate_supertrend but safely handles dictionaries
    if len(df_klines) < period + 1:
        return [], []
        
    highs = [k['high'] for k in df_klines]
    lows = [k['low'] for k in df_klines]
    closes = [k['close'] for k in df_klines]
    
    length = len(closes)
    supertrend = [None] * length
    direction = [1] * length 
    
    tr = [0.0] * length
    tr[0] = highs[0] - lows[0]
    for i in range(1, length):
        h, l, prev_c = highs[i], lows[i], closes[i-1]
        tr[i] = max(h - l, abs(h - prev_c), abs(l - prev_c))
        
    atr = [0.0] * length
    atr[period] = sum(tr[1:period+1]) / period
    for i in range(period+1, length):
        atr[i] = (atr[i-1] * (period - 1) + tr[i]) / period
        
    upperband = [0.0] * length
    lowerband = [0.0] * length
    
    for i in range(period, length):
        hl2 = (highs[i] + lows[i]) / 2.0
        basic_upper = hl2 + (mult * atr[i])
        basic_lower = hl2 - (mult * atr[i])
        
        if i == period:
            upperband[i] = basic_upper
            lowerband[i] = basic_lower
            supertrend[i] = basic_upper
            direction[i] = -1
        else:
            if basic_upper < upperband[i-1] or closes[i-1] > upperband[i-1]:
                upperband[i] = basic_upper
            else:
                upperband[i] = upperband[i-1]
                
            if basic_lower > lowerband[i-1] or closes[i-1] < lowerband[i-1]:
                lowerband[i] = basic_lower
            else:
                lowerband[i] = lowerband[i-1]
                
            if supertrend[i-1] == upperband[i-1] and closes[i] > upperband[i]:
                direction[i] = 1
            elif supertrend[i-1] == lowerband[i-1] and closes[i] < lowerband[i]:
                direction[i] = -1
            else:
                direction[i] = direction[i-1]
                
            if direction[i] == 1:
                supertrend[i] = lowerband[i]
            else:
                supertrend[i] = upperband[i]
                
    return supertrend, direction

class SuperTrendMTFStrategy(BaseStrategy):
    """
    Long Only SuperTrend MTF Master
    PineScript Mapping:
    atrLength = 10, multiplier = 3.0
    mainTF, confirmTF1, confirmTF2
    """
    
    def __init__(self, strategy_id: str = "STRAT_ST_MTF_V1_LONG", config: Dict[str, Any] = None):
        super().__init__(strategy_id, config or {})
        self.market_data = OKXMarketData()
        
        self.atr_len = int(self.config.get("atr_length", 10))
        self.mult = float(self.config.get("multiplier", 3.0))
        self.main_tf = self.config.get("main_tf_bar", "4H")
        self.confirm_tf1 = self.config.get("confirm_tf1_bar", "1H")
        self.confirm_tf2 = self.config.get("confirm_tf2_bar", "15m")
        self.use_c1 = bool(self.config.get("use_confirm_tf1", True))
        self.use_c2 = bool(self.config.get("use_confirm_tf2", False))
        
        self.fetch_limit = 100 
        self._last_evals = {}

    def evaluate(self, symbol: str, db_strat: Session, context: Dict[str, Any]) -> Tuple[str, Dict[str, Any]]:
        # Rate limit OKX calls to once per 60s per symbol
        import time
        now = time.time()
        if symbol in self._last_evals and now - self._last_evals[symbol] < 60:
            return "HOLD", {"reason": "Throttled API"}
        self._last_evals[symbol] = now
        
        active_pos = self.get_active_position(symbol, db_strat)
        
        # 1. Fetch MTF Klines directly from OKX
        df_main = self.market_data.fetch_klines(symbol, self.main_tf, limit=self.fetch_limit)
        
        # Optimization: If no active position, we only care to fetch CF1/CF2 if main flipped green.
        # But for state logging we fetch anyway.
        df_c1 = self.market_data.fetch_klines(symbol, self.confirm_tf1, limit=self.fetch_limit) if self.use_c1 else []
        df_c2 = self.market_data.fetch_klines(symbol, self.confirm_tf2, limit=self.fetch_limit) if self.use_c2 else []
        
        if len(df_main) < self.atr_len + 5:
            return "HOLD", {"reason": "Not enough data in Main TF"}
            
        # 2. Calculate
        _, dirMain = calc_st_arrays(df_main, self.atr_len, self.mult)
        dirC1 = []
        if self.use_c1 and len(df_c1) > self.atr_len + 1:
            _, dirC1 = calc_st_arrays(df_c1, self.atr_len, self.mult)
            
        dirC2 = []
        if self.use_c2 and len(df_c2) > self.atr_len + 1:
            _, dirC2 = calc_st_arrays(df_c2, self.atr_len, self.mult)
            
        # Direction mapping logic from TV: dir < 0 is Bullish (Green). 
        # TV format returns dir = 1 for bearish, -1 for bullish, similar to Python translation above.
        # Wait, let's verify our calc_st_arrays.
        # When basic_upper is crossed, dir=1 (downtrend). When basic_lower is crossed dir=-1 (uptrend).
        # So direction=-1 means Bullish, direction=1 means Bearish. This matches Pine: `dirMain < 0` => `bullMain`.
        
        current_dir_main = dirMain[-1]
        prev_dir_main = dirMain[-2]
        
        bullMain = current_dir_main == -1
        bullMain_prev = prev_dir_main == -1
        
        mainFlipGreen = bullMain and not bullMain_prev
        mainFlipRed = not bullMain and bullMain_prev
        
        confirm1Ok = not self.use_c1 or (len(dirC1) > 0 and dirC1[-1] == -1)
        confirm2Ok = not self.use_c2 or (len(dirC2) > 0 and dirC2[-1] == -1)
        
        longCondition = mainFlipGreen and confirm1Ok and confirm2Ok
        exitCondition = mainFlipRed
        
        current_price = df_main[-1]['close'] if df_main else 0.0
        
        meta = {
            "price": current_price,
            "main_tf": self.main_tf,
            "main_st_state": "GREEN" if bullMain else "RED",
            "c1_tf": self.confirm_tf1,
            "c1_st_state": "GREEN" if (len(dirC1) > 0 and dirC1[-1] == -1) else "RED",
            "c2_tf": self.confirm_tf2,
            "c2_st_state": "GREEN" if (len(dirC2) > 0 and dirC2[-1] == -1) else "RED",
            "flip_green": mainFlipGreen,
            "flip_red": mainFlipRed,
            "c1_ok": confirm1Ok,
            "c2_ok": confirm2Ok,
        }
        
        if longCondition:
            if not active_pos:
                return "ENTRY_LONG", meta
            else:
                return "HOLD", {**meta, "reason": "Already in active LONG position"}
                
        if exitCondition:
            if active_pos and active_pos.side == "ENTRY_LONG":
                return "EXECUTE_CLOSE", meta
            else:
                return "HOLD", {**meta, "reason": "No active position to close on Red Flip"}
                
        return "HOLD", meta
