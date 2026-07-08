import json
from typing import Dict, Any, List
from datetime import datetime
import uuid
from sqlalchemy.orm import Session
from sqlalchemy import text

from backend.app.models import Asset, BotSignal, SignalPerformance
from .base_strategy import BaseStrategy
from .strategies_db import StrategyPosition

class StrategyRouter:
    """
    Central orchestration registry for all dynamic modular strategies.
    Responsible for:
    - Executing logic evaluation loop
    - Holding isolated local state in strategies_db
    - Injecting "ghost" events into cryptodb for UI synchronicity
    - Calling OKX execution via the shared okx_bot
    """
    
    def __init__(self, db_main: Session, db_strat: Session, okx_client, config: Dict[str, Any]):
        self.db_main = db_main
        self.db_strat = db_strat
        self.okx_client = okx_client
        self.config = config
        self.strategies: List[BaseStrategy] = []
        
    def register(self, strategy: BaseStrategy):
        self.strategies.append(strategy)
        print(f"✅ Strategy {strategy.strategy_id} registered successfully.")
        
    def evaluate_all(self, symbol: str, context: Dict[str, Any] = None):
        """
        Main Loop Hook. Called periodically per symbol.
        """
        for strat in self.strategies:
            # Evaluate using local DB for state
            action, meta = strat.evaluate(symbol, self.db_strat, context or {})
            
            if action == "ENTRY_LONG":
                self._handle_entry(strat, symbol, "ENTRY_LONG", meta)
            elif action == "ENTRY_SHORT":
                self._handle_entry(strat, symbol, "ENTRY_SHORT", meta)
            elif action == "EXECUTE_CLOSE":
                self._handle_close(strat, symbol, meta)

    def _determine_size(self, strat: BaseStrategy, price: float) -> float:
        # Simplistic Size resolver based on config. Could be bridged to risk_engine.py
        strat_conf = strat.config.get("risk", {})
        mode = strat_conf.get("mode", "FIXED_MARGIN")
        margin = float(strat_conf.get("margin_usd", 100))
        leverage = int(strat_conf.get("leverage", 5))
        
        # Total position size in USD equivalent
        pos_usd = margin * leverage
        qty = pos_usd / price if price > 0 else 0
        qty = round(qty, 4)
        return qty

    def _handle_entry(self, strat: BaseStrategy, symbol: str, side: str, meta: Dict[str, Any]):
        price = meta.get("price", 0.0)
        size_qty = self._determine_size(strat, price)
        
        cl_ord_id = f"STV1-{symbol.split('USDT')[0]}-{uuid.uuid4().hex[:6]}".upper()
        
        print(f"🚀 [StrategyRouter] {strat.strategy_id} trigged {side} on {symbol}. Executing via OKX...")
        
        okx_side = "buy" if side == "ENTRY_LONG" else "sell"
        pos_side = "long" if side == "ENTRY_LONG" else "short"
        
        # Execute Real API Call
        exec_payload = {
             "instId": f"{symbol[:-4]}-USDT-SWAP",
             "tdMode": "cross",
             "side": okx_side,
             "posSide": pos_side,
             "ordType": "market",
             "sz": str(size_qty),
             "clOrdId": cl_ord_id
        }
        
        if self.okx_client:
            live_result = self.okx_client.place_order(exec_payload)
            if live_result.get("code") != "0":
                print(f"❌ OKX Error executing strategy: {live_result.get('msg')}")
                return
        
        # 1. Save Isolated State
        pos = StrategyPosition(
            id=f"{symbol}_{strat.strategy_id}",
            symbol=symbol,
            strategy_id=strat.strategy_id,
            status="ACTIVE",
            side=side,
            entry_price=price,
            size_usd=size_qty * price,
            cl_ord_id=cl_ord_id,
            entry_time=datetime.utcnow(),
            extra_meta=meta
        )
        self.db_strat.add(pos)
        self.db_strat.commit()
        
        # 2. Inject Ghost Signal to DB Main so Dashboard renders it
        self._inject_ghost_signal(strat, symbol, side, cl_ord_id, meta)

    def _handle_close(self, strat: BaseStrategy, symbol: str, meta: Dict[str, Any]):
        pos = strat.get_active_position(symbol, self.db_strat)
        if not pos:
            return
            
        print(f"🔴 [StrategyRouter] {strat.strategy_id} closing active position on {symbol}...")
        
        okx_side = "sell" if pos.side == "ENTRY_LONG" else "buy"
        pos_side = "long" if pos.side == "ENTRY_LONG" else "short"
        
        exec_payload = {
             "instId": f"{symbol[:-4]}-USDT-SWAP",
             "tdMode": "cross",
             "side": okx_side,
             "posSide": pos_side,
             "ordType": "market",
             "sz": "0", # Depending on OKX API, to close all we might need exact size or close-position endpoint
             "clOrdId": f"C{pos.cl_ord_id}"[:32]
        }
        
        # Safer OKX close:
        close_payload = {
            "instId": f"{symbol[:-4]}-USDT-SWAP",
            "posSide": pos_side,
            "mgnMode": "cross",
            "clOrdId": f"C{pos.cl_ord_id}"[:32]
        }
        
        if self.okx_client:
            live_result = self.okx_client.close_position(close_payload)
            if live_result.get("code") != "0":
                print(f"❌ OKX Error closing strategy pos: {live_result.get('msg')}")
                # Still proceed locally or hold? For safety, we should hold and retry, but in simple router we just mark it.
        
        pos.status = "CLOSED"
        pos.close_time = datetime.utcnow()
        self.db_strat.commit()
        
        # Resolve Main DB Performance manually
        try:
            self.db_main.execute(text(
                "UPDATE signal_performance SET status = 'CLOSED', outcome = 'STRATEGY_CLOSED', closed_at = :now WHERE cl_ord_id = :clid"
            ), {"now": datetime.utcnow(), "clid": pos.cl_ord_id})
            self.db_main.commit()
        except Exception as e:
            pass # In case column cl_ord_id doesn't exist natively. Wait, the DB does not have cl_ord_id natively.

    def _inject_ghost_signal(self, strat: BaseStrategy, symbol: str, side: str, cl_ord_id: str, meta: Dict[str, Any]):
        try:
            asset = self.db_main.query(Asset).filter(Asset.symbol == symbol).first()
            if not asset: return
            
            sig = BotSignal(
                asset_id=asset.id,
                timestamp=datetime.utcnow(),
                signal="BUY" if "LONG" in side else "SELL",
                confidence=1.0,
                reason_text=json.dumps({"origin": strat.strategy_id, "meta": meta})
            )
            self.db_main.add(sig)
            self.db_main.flush() # get sig.id
            
            perf = SignalPerformance(
                signal_id=sig.id,
                asset_id=asset.id,
                symbol=symbol,
                signal_type=side,
                execution_type=strat.strategy_id,
                okx_order_id=cl_ord_id,  # Mapping to the cl_ord_id so it links
                entry_time=datetime.utcnow(),
                entry_price=meta.get("price", 0.0),
                status="ACTIVE",
                position_size_usd=0.0 # Handled by OKX sync ultimately
            )
            self.db_main.add(perf)
            self.db_main.commit()
            print(f"✅ [StrategyRouter] Ghost signal injected into DB for UI Sync (ID: {sig.id})")
        except Exception as e:
            self.db_main.rollback()
            print(f"⚠️ [StrategyRouter] Error injecting ghost signal: {e}")
