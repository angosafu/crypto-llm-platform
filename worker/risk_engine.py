import logging
from enum import Enum
from typing import Dict, List, Optional
from datetime import datetime

# ==============================================================================
# 1. ASSET CLASSIFICATION
# ==============================================================================

class CorrelationGroup(Enum):
    GROUP_A = "GROUP_A"  # High Correlation (Core)
    GROUP_B = "GROUP_B"  # Medium Correlation (Lagging)
    GROUP_C = "GROUP_C"  # High Beta (Speculative)
    UNKNOWN = "UNKNOWN"

ASSET_GROUPS = {
    # GROUP_A: High Correlation with BTC (Directores/Líderes)
    "BTC": CorrelationGroup.GROUP_A,
    "ETH": CorrelationGroup.GROUP_A,
    "SOL": CorrelationGroup.GROUP_A,
    "BNB": CorrelationGroup.GROUP_A,
    "ADA": CorrelationGroup.GROUP_A,
    "AVAX": CorrelationGroup.GROUP_A,
    "LINK": CorrelationGroup.GROUP_A,
    "NEAR": CorrelationGroup.GROUP_A,

    # GROUP_B: Medium Correlation (Followers/Lagging)
    "XRP": CorrelationGroup.GROUP_B,
    "XLM": CorrelationGroup.GROUP_B,
    "DOGE": CorrelationGroup.GROUP_B,
    "SUI": CorrelationGroup.GROUP_B,
    "INJ": CorrelationGroup.GROUP_B,
    "TRX": CorrelationGroup.GROUP_B,

    # GROUP_C: High Beta / Speculative / Low Correlation
    "SHIB": CorrelationGroup.GROUP_C,
    "PEPE": CorrelationGroup.GROUP_C,
    "BIGTIME": CorrelationGroup.GROUP_C,
    "W": CorrelationGroup.GROUP_C
}


def _normalize_symbol_base(symbol: str) -> str:
    if not isinstance(symbol, str):
        return ""
    sym = symbol.strip().upper()
    if not sym:
        return ""

    if "/" in sym:
        sym = sym.split("/")[0]
    if "-" in sym:
        sym = sym.split("-")[0]
    if sym.endswith("USDT"):
        sym = sym[:-4]
    if sym.endswith("USD"):
        sym = sym[:-3]
    return sym


def get_asset_group(symbol: str) -> CorrelationGroup:
    # Validate input type to prevent AttributeError
    if isinstance(symbol, dict):
        symbol = symbol.get("symbol", "")
    if not isinstance(symbol, str):
        return CorrelationGroup.UNKNOWN
        
    clean_sym = _normalize_symbol_base(symbol)
    return ASSET_GROUPS.get(clean_sym, CorrelationGroup.UNKNOWN)


# ==============================================================================
# 2. GLOBAL MARKET STATE (BTC BIAS)
# ==============================================================================

class MarketBias(Enum):
    BULLISH = "BULLISH"
    BEARISH = "BEARISH"
    RANGE = "RANGE"         # Low Volatility, Sideways
    VOLATILE = "VOLATILE"   # High Volatility, Undefined Direction
    UNDEFINED = "UNDEFINED"

class GlobalMarketState:
    def __init__(self):
        self.bias: MarketBias = MarketBias.UNDEFINED
        self.btc_price: float = 0.0
        self.btc_trend_strength: float = 0.0 # 0 to 100 (ADX-like)
        self.last_update: datetime = None

    def update(self, price: float, ema50: float, ema200: float, adx: float, vol_expansion: bool):
        self.btc_price = price
        self.btc_trend_strength = adx
        self.last_update = datetime.utcnow()

        # Determination Logic
        # 1. Macro Filter (EMA200)
        macro_bull = price > ema200
        
        # 2. Immediate Trend (EMA50)
        trend_bull = price > ema50

        # 3. Volatility Check
        is_strong_trend = adx > 25

        if macro_bull and trend_bull:
            self.bias = MarketBias.BULLISH
        elif not macro_bull and not trend_bull:
            self.bias = MarketBias.BEARISH
        else:
            # Conflict between Macro and Immediate
            if is_strong_trend:
                # Strong ADX but conflicting EMAs -> Volatile/Correction
                self.bias = MarketBias.VOLATILE
            else:
                self.bias = MarketBias.RANGE
        
        logging.info(f"🌍 GLOBAL BIAS UPDATED: {self.bias.value} | BTC: {price} | ADX: {adx}")


# ==============================================================================
# 3. RISK MANAGER (PORTFOLIO SIZING)
# ==============================================================================

class RiskManager:
    def __init__(self):
        self.active_clusters: Dict[CorrelationGroup, int] = {
            CorrelationGroup.GROUP_A: 0,
            CorrelationGroup.GROUP_B: 0,
            CorrelationGroup.GROUP_C: 0
        }
    
    def reset_clusters(self):
        self.active_clusters = {k: 0 for k in self.active_clusters}

    def register_active_trade(self, symbol: str):
        group = get_asset_group(symbol)
        if group != CorrelationGroup.UNKNOWN:
            self.active_clusters[group] += 1

    def calculate_position_sizing(self, symbol: str, global_bias: MarketBias) -> dict:
        """
        Returns a modifier for position size and priority based on:
        1. Asset Group vs Global Bias (Matrix v27.6.0)
        2. Cluster Saturation
        """
        group = get_asset_group(symbol)
        
        # Base settings
        size_multiplier = 1.0
        priority = "MEDIUM"
        aggressiveness = "NORMAL"
        status_msg = "OK"

        # --- MATRIZ DE PRIORIDAD v27.6.0 ---
        
        if global_bias == MarketBias.BULLISH:
            # Escenario 1: Tendencia Alcista
            if group == CorrelationGroup.GROUP_A:
                priority = "HIGH"
                aggressiveness = "HIGH"
            elif group == CorrelationGroup.GROUP_B:
                priority = "MEDIUM"
                aggressiveness = "NORMAL"
            elif group == CorrelationGroup.GROUP_C:
                priority = "MEDIUM-LOW"
                size_multiplier = 0.8
                aggressiveness = "NORMAL"

        elif global_bias == MarketBias.BEARISH:
            # Escenario 2: Tendencia Bajista
            if group == CorrelationGroup.GROUP_A:
                priority = "HIGH"
                aggressiveness = "NORMAL"
            elif group == CorrelationGroup.GROUP_B:
                priority = "MEDIUM"
                size_multiplier = 0.9
            elif group == CorrelationGroup.GROUP_C:
                priority = "LOW"
                size_multiplier = 0.6
                status_msg = "Risky Short"

        elif global_bias == MarketBias.RANGE:
            # March 2026: RANGE context = 35.3% WR. Full block via worker_bot veto,
            # but also zero out size here as belt-and-suspenders safety.
            if group in [CorrelationGroup.GROUP_A, CorrelationGroup.GROUP_B]:
                priority = "BLOCKED"
                size_multiplier = 0.0
                aggressiveness = "DEFENSIVE"
                status_msg = "Blocked: BTC RANGE"
            elif group == CorrelationGroup.GROUP_C:
                priority = "BLOCKED"
                size_multiplier = 0.0
                aggressiveness = "DEFENSIVE"
                status_msg = "Blocked: BTC RANGE"

        elif global_bias == MarketBias.VOLATILE:
            # Escenario 4: Alta Volatilidad
            # Oportunidad en Líderes (Liquidez Flight to Quality)
            if group == CorrelationGroup.GROUP_A:
                priority = "HIGH"
                aggressiveness = "HIGH"
            elif group == CorrelationGroup.GROUP_B:
                priority = "MEDIUM"
                size_multiplier = 0.7
            elif group == CorrelationGroup.GROUP_C:
                priority = "LOW"
                size_multiplier = 0.0 # EVITAR operar Alts en alta volatilidad
                status_msg = "AVOID in Volatility"

        # 2. CLUSTER RISK (Saturation) - v28.0: Flat 1.0x (sin penalización progresiva)
        # Penalización progresiva desactivada 2026-03-14.
        # El límite de posiciones por grupo (GROUP_MAX_ACTIVE en config) controla el acceso.
        # La penalización por saturación se reactivará tras análisis de datos en ~4 semanas.
        current_load = self.active_clusters.get(group, 0)
        _ = current_load  # Reservado para uso futuro (mejora de clustering direccional)

        return {
            "size_multiplier": round(size_multiplier, 2),
            "priority": priority,
            "aggressiveness": aggressiveness,
            "group": group.value,
            "bias": global_bias.value,
            "status": status_msg
        }

# ==============================================================================
# 4. SINGLETON INSTANCES
# ==============================================================================

GLOBAL_STATE = GlobalMarketState()
RISK_MANAGER = RiskManager()

def update_global_bias(price: float, ema50: float, ema200: float, adx: float):
    GLOBAL_STATE.update(price, ema50, ema200, adx, False)

def get_current_bias() -> MarketBias:
    return GLOBAL_STATE.bias

def reset_risk_counters():
    RISK_MANAGER.reset_clusters()

def calculate_risk_parameters(symbol: str) -> dict:
    return RISK_MANAGER.calculate_position_sizing(symbol, GLOBAL_STATE.bias)

def register_trade(symbol: str):
    RISK_MANAGER.register_active_trade(symbol)
