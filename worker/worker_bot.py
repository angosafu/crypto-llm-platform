import os
import time
import math
import json
import statistics
import re
import uuid
from types import SimpleNamespace
from datetime import datetime, timedelta, date
from sqlalchemy import create_engine, text, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import sessionmaker

from backend.app.models import Asset, PriceMinute, BotSignal, BotSignalScore, SystemStatus, SignalPerformance
from backend.app.config import DATABASE_URL, DAY_MODE, DAY_CONFIG, BTC_DAY_CONFIG, DAY_TP_MODE, EXECUTION_EXPERIMENTS
from backend.app.dynamic_settings import DynamicSettings
from backend.app.indicator_ssot import (
    calculate_vwap_series,
    filter_closed_1m_candles,
    resample_ohlcv_by_time,
)

# --- SPRINT D: VOLUME PROFILE (HVN) ---
def calculate_session_hvn(candles, lookback_candles=120, tick_size=0.5):
    """
    Calcula el Point of Control (POC) / High Volume Node (HVN)
    de las últimas N velas 1m construyendo un perfil de volumen básico.
    """
    if not candles:
        return None
    recent = candles[-lookback_candles:] if len(candles) > lookback_candles else candles
    profile = {}
    for c in recent:
        # Simplificación: Asignamos todo el volumen al precio Típico ((H+L+C)/3)
        typ_price = (c.high + c.low + c.close) / 3.0
        # Redondear al tick size más cercano para agrupar
        bucket = round(typ_price / tick_size) * tick_size
        profile[bucket] = profile.get(bucket, 0) + c.volume
        
    if not profile: return None
    # Encontrar la celda de precio con más volumen
    hvn_price = max(profile.items(), key=lambda x: x[1])[0]
    return hvn_price
# --------------------------------------

# -------------------------------------------------------------------
# 🔌 INTEGRACIÓN OKX
# -------------------------------------------------------------------
from worker.okx_client import OKXClient 
from worker.structure_analyzer import StructureAnalyzer 
from worker import risk_engine
from day_mode.processor import process_day_signal
from day_mode.alpha.router import try_generate_alpha_signal

# Cache de salud OKX
_OKX_HEALTH_LAST_TS = None
_OKX_HEALTH_OK = True
_OKX_HEALTH_TTL_SEC = 60

try:
    okx_bot = OKXClient()
    print("✅ Cliente OKX inicializado correctamente.")
except Exception as e:
    print(f"⚠️ Error inicializando OKX: {e}")
    okx_bot = None

# ===================================================================
# ⚙️ CONFIGURACIÓN LEGACY (Variables no migradas aún)
# ===================================================================

CONFIG = {
    "trading_mode": "FUTURES", 
    "min_history": 400, 
    "fetch_limit": 5000, 
    # ... (Rest of legacy config kept for safety of other modes)
    # Day Mode parameters removed from here to enforce Single Source of Truth from config.py
    
    # --- Tendencia ---
    "adx_strong_trend": 100,
    "counter_trend_penalty": 2.5, 

    # --- Confianza ---
    "min_confidence_execute": 0.80, 
    "score_divisor": 12.0,          

    # --- Filtros Base ---
    "atr_threshold_pct": 0.0002, 
    "min_bb_width": 0.015,
    "chop_range_period": 30,
    "chop_min_range_pct": 0.002,
    "max_candle_body_atr": 5.0, 

    # --- Orderflow ---
    "min_delta_ratio": 0.6,
    "vol_expansion_factor": 1.2,

    # --- SMC ---
    "fvg_lookback": 50,
    "displacement_threshold": 0.002, 
    "max_dist_fvg_tap": 0.0015,
    "liquidity_scan_window": 30,
    "liquidity_zone_pct": 0.002,

    # --- Contexto ---
    "ema_trend": 50,
    "ema_macro": 200,
    "mtf_ema_trend": 50, 

    # --- Killzones ---
    "allowed_hours": list(range(24)), 

    # --- Indicadores ---
    "rsi_period": 14,
    "macd_fast": 12,
    "macd_slow": 26,
    "macd_signal": 9,

    # --- 🛡️ GESTIÓN DE RIESGO LEGACY (NO DAY MODE) ---
    "atr_period": 14,
    "sl_buffer_atr": 1.5,  # v27.9: Ampliado de 0.5 a 1.5 ATR (audit 31-03: SL promedio 0.94% vs MAE 3.84%)
    "max_sl_pct": 0.015, 
    "tp1_ratio": 1.3,
    "tp2_ratio": 2.5,
    "tp3_ratio": 4.0,

    # --- Ejecución ---
    "min_confluence": 0.5,
    "min_confidence_store": 0.25, 
    "cooldown_minutes": 15,
    "max_data_delay": 10,
    # F6: fallback controlado para atraso de datos (evita perder setups por micro-cortes).
    "stale_data_soft_grace_minutes": 3,
    "stale_data_forward_fill_enabled": True,
    "stale_data_max_fill_candles": 3,
    "stale_data_liquidity_dynamic_enabled": True,
    "stale_data_low_liquidity_quote_usd": 250000.0,
    "stale_data_mid_liquidity_quote_usd": 1500000.0,
    "stale_data_extra_grace_low_liquidity": 3,
    "stale_data_extra_grace_mid_liquidity": 1,

     # --- 🧠 SMART RISK ENGINE (Cluster & Correlation) ---
    "risk_engine_enabled": True,
    "cluster_limit_warning": 2,   # Reduce size if > 2 in same group
    "cluster_limit_critical": 4,  # Halve size if > 4 in same group
    "bias_bull_adx_threshold": 25 # Min ADX to consider strong bias
}

# F3/F4 experiment flags (se mantienen separados de CONFIG legacy para evitar acoples)
def _normalize_exec_symbol(raw: str) -> str:
    s = str(raw or "").strip().upper()
    if not s:
        return ""
    if "/" in s:
        s = s.split("/")[0]
    if "-" in s:
        s = s.split("-")[0]
    if s.endswith("USDT"):
        s = s[:-4]
    return f"{s}USDT" if s else ""


PRIMARY_EXEC_THRESHOLD = float(EXECUTION_EXPERIMENTS.get("SWING_PRIMARY_EXEC_THRESHOLD", 0.75))
ENABLE_SHADOW_SUB80 = bool(EXECUTION_EXPERIMENTS.get("ENABLE_SHADOW_SUB80", True))
SHADOW_SUB80_THRESHOLD = float(EXECUTION_EXPERIMENTS.get("SHADOW_SUB80_THRESHOLD", 0.75))
SHADOW_SUB80_ADX_MIN = float(EXECUTION_EXPERIMENTS.get("SHADOW_SUB80_ADX_MIN", 30.0))
SHADOW_SUB80_ALLOW_ORIGINS = set(EXECUTION_EXPERIMENTS.get("SHADOW_SUB80_ALLOW_ORIGINS", ["TREND"]))
ALLOW_SUB80_EXECUTION = bool(EXECUTION_EXPERIMENTS.get("ALLOW_SUB80_EXECUTION", False))
ALLOW_SUB80_SYMBOLS = set(EXECUTION_EXPERIMENTS.get("ALLOW_SUB80_SYMBOLS", []))
GUARDRAIL_ENABLED = bool(EXECUTION_EXPERIMENTS.get("GUARDRAIL_ENABLED", True))
GUARDRAIL_LOOKBACK_TRADES = int(EXECUTION_EXPERIMENTS.get("GUARDRAIL_LOOKBACK_TRADES", 6))
GUARDRAIL_MAX_SL_HIT_IN_LOOKBACK = int(EXECUTION_EXPERIMENTS.get("GUARDRAIL_MAX_SL_HIT_IN_LOOKBACK", 3))
ROLLOUT_STAGE = str(EXECUTION_EXPERIMENTS.get("ROLLOUT_STAGE", "FULL")).upper()
ROLLOUT_CANARY_1_SYMBOLS = set(EXECUTION_EXPERIMENTS.get("ROLLOUT_CANARY_1_SYMBOLS", ["BTCUSDT"]))
ROLLOUT_CANARY_3_SYMBOLS = set(
    EXECUTION_EXPERIMENTS.get("ROLLOUT_CANARY_3_SYMBOLS", ["BTCUSDT", "ETHUSDT", "SOLUSDT"])
)
ROLLOUT_ENFORCE_DAY_MODE = bool(EXECUTION_EXPERIMENTS.get("ROLLOUT_ENFORCE_DAY_MODE", True))
ROLLOUT_ENFORCE_SWING_MODE = bool(EXECUTION_EXPERIMENTS.get("ROLLOUT_ENFORCE_SWING_MODE", True))
ROLLOUT_AUTO_GUARD_ENABLED = bool(EXECUTION_EXPERIMENTS.get("ROLLOUT_AUTO_GUARD_ENABLED", True))
ROLLOUT_AUTO_GUARD_LOOKBACK = int(EXECUTION_EXPERIMENTS.get("ROLLOUT_AUTO_GUARD_LOOKBACK", 6))
ROLLOUT_AUTO_GUARD_MAX_SL = int(EXECUTION_EXPERIMENTS.get("ROLLOUT_AUTO_GUARD_MAX_SL", 4))
ROLLOUT_AUTO_GUARD_MIN_TRADES = int(EXECUTION_EXPERIMENTS.get("ROLLOUT_AUTO_GUARD_MIN_TRADES", 4))
ROLLOUT_AUTO_GUARD_WINDOW_HOURS = int(EXECUTION_EXPERIMENTS.get("ROLLOUT_AUTO_GUARD_WINDOW_HOURS", 24))
DAY_MIN_EXEC_CONFIDENCE = float(EXECUTION_EXPERIMENTS.get("DAY_MIN_EXEC_CONFIDENCE", 0.60))
ENTRY_BURST_GUARD_ENABLED = bool(EXECUTION_EXPERIMENTS.get("ENTRY_BURST_GUARD_ENABLED", True))
ENTRY_BURST_WINDOW_MINUTES = int(EXECUTION_EXPERIMENTS.get("ENTRY_BURST_WINDOW_MINUTES", 5))
ENTRY_BURST_MAX_ENTRIES = int(EXECUTION_EXPERIMENTS.get("ENTRY_BURST_MAX_ENTRIES", 2))
ENTRY_BURST_SCOPE = str(EXECUTION_EXPERIMENTS.get("ENTRY_BURST_SCOPE", "LANE")).upper().strip()
GROUP_EXPOSURE_GUARD_ENABLED = bool(EXECUTION_EXPERIMENTS.get("GROUP_EXPOSURE_GUARD_ENABLED", True))
_GROUP_MAX_ACTIVE_RAW = EXECUTION_EXPERIMENTS.get("GROUP_MAX_ACTIVE", {"GROUP_A": 2, "GROUP_B": 2, "GROUP_C": 1})
if isinstance(_GROUP_MAX_ACTIVE_RAW, dict):
    GROUP_MAX_ACTIVE = {
        "GROUP_A": max(0, int(_GROUP_MAX_ACTIVE_RAW.get("GROUP_A", 2))),
        "GROUP_B": max(0, int(_GROUP_MAX_ACTIVE_RAW.get("GROUP_B", 2))),
        "GROUP_C": max(0, int(_GROUP_MAX_ACTIVE_RAW.get("GROUP_C", 1))),
    }
else:
    GROUP_MAX_ACTIVE = {"GROUP_A": 2, "GROUP_B": 2, "GROUP_C": 1}
HIGH_VOL_SHADOW_ENABLED = bool(EXECUTION_EXPERIMENTS.get("HIGH_VOL_SHADOW_ENABLED", True))
HIGH_VOL_ATR_PCT_THRESHOLD = float(EXECUTION_EXPERIMENTS.get("HIGH_VOL_ATR_PCT_THRESHOLD", 0.55))
HIGH_VOL_ALLOWLIST_SYMBOLS = {
    _normalize_exec_symbol(x)
    for x in EXECUTION_EXPERIMENTS.get("HIGH_VOL_ALLOWLIST_SYMBOLS", ["BTCUSDT", "ETHUSDT", "SOLUSDT"])
    if _normalize_exec_symbol(x)
}
HIGH_VOL_ENFORCE_DAY_MODE = bool(EXECUTION_EXPERIMENTS.get("HIGH_VOL_ENFORCE_DAY_MODE", True))
HIGH_VOL_ENFORCE_SWING_MODE = bool(EXECUTION_EXPERIMENTS.get("HIGH_VOL_ENFORCE_SWING_MODE", True))
ANTI_CHASE_ENABLED = bool(EXECUTION_EXPERIMENTS.get("ANTI_CHASE_ENABLED", True))
ANTI_CHASE_ATR_MULT = float(EXECUTION_EXPERIMENTS.get("ANTI_CHASE_ATR_MULT", 0.80))
ANTI_CHASE_MIN_PCT = float(EXECUTION_EXPERIMENTS.get("ANTI_CHASE_MIN_PCT", 0.0008))
ANTI_CHASE_MAX_PCT = float(EXECUTION_EXPERIMENTS.get("ANTI_CHASE_MAX_PCT", 0.0035))
ANTI_CHASE_ENFORCE_DAY_MODE = bool(EXECUTION_EXPERIMENTS.get("ANTI_CHASE_ENFORCE_DAY_MODE", True))
ANTI_CHASE_ENFORCE_SWING_MODE = bool(EXECUTION_EXPERIMENTS.get("ANTI_CHASE_ENFORCE_SWING_MODE", False))
EXEC_LEVERAGE_DAY = int(EXECUTION_EXPERIMENTS.get("EXEC_LEVERAGE_DAY", 6))
EXEC_LEVERAGE_SWING = int(EXECUTION_EXPERIMENTS.get("EXEC_LEVERAGE_SWING", 8))
EXEC_MARGIN_PCT_DAY = float(EXECUTION_EXPERIMENTS.get("EXEC_MARGIN_PCT_DAY", 0.10))
EXEC_MARGIN_PCT_SWING = float(EXECUTION_EXPERIMENTS.get("EXEC_MARGIN_PCT_SWING", 0.10))
EXEC_MARGIN_PCT_MIN = float(EXECUTION_EXPERIMENTS.get("EXEC_MARGIN_PCT_MIN", 0.02))
EXEC_MARGIN_PCT_MAX = float(EXECUTION_EXPERIMENTS.get("EXEC_MARGIN_PCT_MAX", 0.12))
DAY_SYMBOL_OVERRIDES_EXEC = EXECUTION_EXPERIMENTS.get("DAY_SYMBOL_OVERRIDES", {})

# Fase 1 (2026-07-06): salidas tempranas, shadow-first (ver ENABLE_SHADOW_SUB80
# arriba para el mismo patrón de flag + allowlist antes de tocar capital real).
EARLY_EXIT_M1_ENABLED = bool(EXECUTION_EXPERIMENTS.get("EARLY_EXIT_M1_ENABLED", True))
EARLY_EXIT_M1_LIVE = bool(EXECUTION_EXPERIMENTS.get("EARLY_EXIT_M1_LIVE", False))
EARLY_EXIT_M1_LIVE_SYMBOLS = set(EXECUTION_EXPERIMENTS.get("EARLY_EXIT_M1_LIVE_SYMBOLS", []))
EARLY_EXIT_M1_LOOKBACK = int(EXECUTION_EXPERIMENTS.get("EARLY_EXIT_M1_LOOKBACK", 20))
EARLY_EXIT_M1_RVOL_MIN = float(EXECUTION_EXPERIMENTS.get("EARLY_EXIT_M1_RVOL_MIN", 1.5))
EARLY_EXIT_M1_MIN_ADVERSE_PCT = float(EXECUTION_EXPERIMENTS.get("EARLY_EXIT_M1_MIN_ADVERSE_PCT", 0.0015))
EARLY_EXIT_M1_COOLDOWN_MINUTES = int(EXECUTION_EXPERIMENTS.get("EARLY_EXIT_M1_COOLDOWN_MINUTES", 3))

BE_ADX_REVERSAL_ENABLED = bool(EXECUTION_EXPERIMENTS.get("BE_ADX_REVERSAL_ENABLED", True))
BE_ADX_REVERSAL_LIVE = bool(EXECUTION_EXPERIMENTS.get("BE_ADX_REVERSAL_LIVE", False))
BE_ADX_REVERSAL_LIVE_SYMBOLS = set(EXECUTION_EXPERIMENTS.get("BE_ADX_REVERSAL_LIVE_SYMBOLS", []))
BE_ADX_REVERSAL_MIN_ADX = float(EXECUTION_EXPERIMENTS.get("BE_ADX_REVERSAL_MIN_ADX", 25.0))
BE_ADX_REVERSAL_DI_MARGIN = float(EXECUTION_EXPERIMENTS.get("BE_ADX_REVERSAL_DI_MARGIN", 5.0))

SWING_TP1_RR_MULT = float(EXECUTION_EXPERIMENTS.get("SWING_TP1_RR_MULT", 3.0))
SWING_TP2_RR_MULT = float(EXECUTION_EXPERIMENTS.get("SWING_TP2_RR_MULT", 4.5))
SWING_TP3_RR_MULT = float(EXECUTION_EXPERIMENTS.get("SWING_TP3_RR_MULT", 7.5))

# F2: evita reprocesar múltiples veces la misma vela cerrada por símbolo.
LAST_EVAL_CANDLE_TS: dict[str, datetime] = {}

# Fase 1: cooldown anti-spam para check_early_structure_exit (por símbolo+lado).
EARLY_EXIT_LAST_TRIGGER: dict[str, datetime] = {}

engine = create_engine(
    DATABASE_URL, 
    pool_pre_ping=True,
    connect_args={"timeout": 30} if "sqlite" in DATABASE_URL else {}
)

@event.listens_for(Engine, "connect")
def set_sqlite_pragma(dbapi_connection, connection_record):
    if "sqlite" in DATABASE_URL:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.execute("PRAGMA synchronous=FULL")
        cursor.execute("PRAGMA busy_timeout=30000")
        cursor.close()

SessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False)

# ===================================================================
# 📐 MOTORES MATEMÁTICOS
# ===================================================================

def calculate_percentile(data, percentile):
    if not data: return 0
    size = len(data)
    sorted_data = sorted(data)
    index = int((percentile / 100) * size)
    return sorted_data[min(index, size - 1)]

def get_smart_fvgs(highs, lows, closes, start_idx, end_idx):
    fvgs = []
    for i in range(start_idx, end_idx):
        if lows[i] > highs[i-2]: # Bullish
            gap_zone = {'top': lows[i], 'bottom': highs[i-2], 'type': 'BULLISH', 'idx': i}
            mitigated = False
            for j in range(i+1, end_idx + 1):
                if lows[j] <= gap_zone['top']: mitigated = True; break
            if not mitigated: fvgs.append(gap_zone)
        if highs[i] < lows[i-2]: # Bearish
            gap_zone = {'top': lows[i-2], 'bottom': highs[i], 'type': 'BEARISH', 'idx': i}
            mitigated = False
            for j in range(i+1, end_idx + 1):
                if highs[j] >= gap_zone['bottom']: mitigated = True; break
            if not mitigated: fvgs.append(gap_zone)
    return fvgs

def analyze_structure_institutional(highs, lows, closes):
    lb = 20
    if len(highs) < lb: return None
    recent_highs = highs[-lb:-1]
    recent_lows = lows[-lb:-1]
    swing_high = max(recent_highs)
    swing_low = min(recent_lows)
    curr_price = closes[-1]
    price_3_ago = closes[-3]
    displacement_pct = abs(curr_price - price_3_ago) / price_3_ago
    is_displacement = displacement_pct > CONFIG["displacement_threshold"]
    return {
        "swing_high": swing_high, "swing_low": swing_low,
        "is_displacement": is_displacement,
        "is_bos_up": curr_price > swing_high and is_displacement,
        "is_bos_down": curr_price < swing_low and is_displacement
    }

def calculate_bollinger_bands(prices, period=20, multiplier=2):
    if len(prices) < period: return [], [], []
    sma_simple = []
    for i in range(len(prices)):
        if i < period - 1: sma_simple.append(None)
        else:
            sub = prices[i-period+1 : i+1]
            sma_simple.append(sum(sub) / period)
    upper, lower = [], []
    for i in range(len(prices)):
        if sma_simple[i] is None: upper.append(None); lower.append(None)
        else:
            sub = prices[i-period+1 : i+1]
            avg = sma_simple[i]
            variance = sum([(x - avg) ** 2 for x in sub]) / period
            std_dev = math.sqrt(variance)
            upper.append(avg + (multiplier * std_dev))
            lower.append(avg - (multiplier * std_dev))
    return upper, lower, sma_simple

def calculate_ema(values, period):
    valid = [v for v in values if v is not None]
    if len(valid) < period: return [None]*len(values)
    k = 2/(period+1)
    ema = [None]*(period-1)
    sma = sum(valid[:period])/period
    ema.append(sma)
    curr = sma
    for i in range(period, len(values)):
        val = values[i]
        if val is None: ema.append(curr)
        else:
            curr = val*k + curr*(1-k)
            ema.append(curr)
    return ema

def calculate_atr(highs, lows, closes, period=14):
    if len(closes) < period+1: return []
    tr_list = [highs[0]-lows[0]]
    for i in range(1, len(closes)):
        tr_list.append(max(highs[i]-lows[i], abs(highs[i]-closes[i-1]), abs(lows[i]-closes[i-1])))
    if len(tr_list) < period: return []
    atr = []
    curr = sum(tr_list[:period])/period
    atr.append(curr)
    for i in range(period, len(tr_list)):
        curr = ((curr*(period-1)) + tr_list[i])/period
        atr.append(curr)
    return atr

def calculate_rsi(prices, period=14):
    if len(prices) < period+1: return []
    gains, losses = [], []
    for i in range(1, len(prices)):
        ch = prices[i] - prices[i-1]
        if ch > 0: gains.append(ch); losses.append(0)
        else: gains.append(0); losses.append(abs(ch))
    avg_g = sum(gains[:period])/period
    avg_l = sum(losses[:period])/period
    rsi = []
    rs = 100 if avg_l == 0 else 100 - (100/(1+avg_g/avg_l))
    rsi.append(rs)
    for i in range(period, len(prices)-1):
        avg_g = (avg_g*(period-1) + gains[i])/period
        avg_l = (avg_l*(period-1) + losses[i])/period
        rs = 100 if avg_l == 0 else 100 - (100/(1+avg_g/avg_l))
        rsi.append(rs)
    return rsi

def calculate_vwap(
    closes,
    volumes,
    highs=None,
    lows=None,
    timestamps=None,
    reset_daily_utc=False,
):
    """
    VWAP compatible con firma legacy:
    - Legacy: calculate_vwap(closes, volumes) -> usa close*vol sin reset.
    - Preferido: pasar highs/lows/timestamps para usar Typical Price y reset diario UTC.
    """
    return calculate_vwap_series(
        closes=closes,
        volumes=volumes,
        highs=highs,
        lows=lows,
        timestamps=timestamps,
        reset_daily_utc=reset_daily_utc,
    )

def calculate_supertrend(highs, lows, closes, period=10, multiplier=3.0):
    length = len(closes)
    supertrend = [None] * length
    direction = [1] * length 
    
    if length < period + 1:
        return supertrend, direction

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
        basic_upper = hl2 + (multiplier * atr[i])
        basic_lower = hl2 - (multiplier * atr[i])
        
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

def calculate_macd(prices, fast=12, slow=26, signal=9):
    ema_f = calculate_ema(prices, fast)
    ema_s = calculate_ema(prices, slow)
    macd_line = []
    for f, s in zip(ema_f, ema_s):
        if f is None or s is None: macd_line.append(None)
        else: macd_line.append(f - s)
    valid_macd = [x for x in macd_line if x is not None]
    if not valid_macd: return [], [], []
    sig_line_raw = calculate_ema(valid_macd, signal)
    padding = [None] * (len(macd_line) - len(sig_line_raw))
    sig_line = padding + sig_line_raw
    hist = []
    for m, s in zip(macd_line, sig_line):
        if m is None or s is None: hist.append(None)
        else: hist.append(m - s)
    return macd_line, sig_line, hist

def calculate_adx(highs, lows, closes, period=14):
    if len(closes) < period*2: return []
    plus_dm, minus_dm, tr = [], [], []
    for i in range(1, len(closes)):
        h, l, pc = highs[i], lows[i], closes[i-1]
        tr_val = max(h-l, abs(h-pc), abs(l-pc))
        tr.append(tr_val)
        up = h - highs[i-1]
        down = lows[i-1] - l
        plus_dm.append(up if up > down and up > 0 else 0.0)
        minus_dm.append(down if down > up and down > 0 else 0.0)
    if len(tr) < period: return []
    def smooth(data, p):
        res = []
        curr = sum(data[:p])/p
        res.append(curr)
        for i in range(p, len(data)):
            curr = ((curr*(p-1)) + data[i])/p
            res.append(curr)
        return res
    tr_s = smooth(tr, period)
    plus_s = smooth(plus_dm, period)
    minus_s = smooth(minus_dm, period)
    dx = []
    min_len = min(len(tr_s), len(plus_s), len(minus_s))
    for i in range(min_len):
        div = plus_s[i] + minus_s[i]
        val = 100 * abs(plus_s[i] - minus_s[i]) / div if div != 0 else 0
        dx.append(val)
    if len(dx) < period: return []
    return smooth(dx, period)

def calculate_adx_with_di(highs, lows, closes, period=14):
    """
    Extensión no-invasiva de calculate_adx: además del ADX (fuerza de tendencia)
    devuelve +DI/-DI (dirección), que calculate_adx calcula internamente pero
    descarta. No se modifica la firma de calculate_adx para no afectar sus
    llamadores existentes (usado en varios puntos del bot).
    Returns: (adx_series, plus_di_series, minus_di_series), alineados por la cola.
    """
    if len(closes) < period * 2:
        return [], [], []
    plus_dm, minus_dm, tr = [], [], []
    for i in range(1, len(closes)):
        h, l, pc = highs[i], lows[i], closes[i-1]
        tr_val = max(h - l, abs(h - pc), abs(l - pc))
        tr.append(tr_val)
        up = h - highs[i-1]
        down = lows[i-1] - l
        plus_dm.append(up if up > down and up > 0 else 0.0)
        minus_dm.append(down if down > up and down > 0 else 0.0)
    if len(tr) < period:
        return [], [], []

    def smooth(data, p):
        res = []
        curr = sum(data[:p]) / p
        res.append(curr)
        for i in range(p, len(data)):
            curr = ((curr * (p - 1)) + data[i]) / p
            res.append(curr)
        return res

    tr_s = smooth(tr, period)
    plus_s = smooth(plus_dm, period)
    minus_s = smooth(minus_dm, period)
    min_len = min(len(tr_s), len(plus_s), len(minus_s))

    plus_di, minus_di, dx = [], [], []
    for i in range(min_len):
        div = tr_s[i] if tr_s[i] != 0 else 1e-9
        pdi = 100 * plus_s[i] / div
        mdi = 100 * minus_s[i] / div
        plus_di.append(pdi)
        minus_di.append(mdi)
        denom = pdi + mdi
        dx.append(100 * abs(pdi - mdi) / denom if denom != 0 else 0.0)

    if len(dx) < period:
        return [], [], []
    adx_series = smooth(dx, period)
    offset = len(plus_di) - len(adx_series)
    return adx_series, plus_di[offset:], minus_di[offset:]

def calculate_smart_orderflow(closes, highs, lows, opens, volumes, period=3):
    if len(closes) < period: return 0, 0
    buy_pressure, sell_pressure = 0.0, 0.0
    for i in range(len(closes)-period, len(closes)):
        range_len = highs[i] - lows[i]
        if range_len == 0: continue
        wick_top = highs[i] - max(closes[i], opens[i])
        wick_bottom = min(closes[i], opens[i]) - lows[i]
        buy_factor = wick_bottom / range_len
        sell_factor = wick_top / range_len
        if closes[i] > opens[i]: buy_factor += 0.5
        else: sell_factor += 0.5
        buy_pressure += volumes[i] * buy_factor
        sell_pressure += volumes[i] * sell_factor
    return buy_pressure, sell_pressure

def resample_to_5m_ohlc(data_objs, include_volume: bool = False):
    if not data_objs:
        return ([], [], [], [], []) if include_volume else ([], [], [], [])
    agg = resample_ohlcv_by_time(data_objs, minutes=5, complete_only=True)
    closes_5m = [x["close"] for x in agg]
    opens_5m = [x["open"] for x in agg]
    highs_5m = [x["high"] for x in agg]
    lows_5m = [x["low"] for x in agg]
    volumes_5m = [x["volume"] for x in agg]
    if include_volume:
        return closes_5m, opens_5m, highs_5m, lows_5m, volumes_5m
    return closes_5m, opens_5m, highs_5m, lows_5m

def resample_to_15m_ohlc(data_objs):
    if not data_objs:
        return [], [], [], []
    agg = resample_ohlcv_by_time(data_objs, minutes=15, complete_only=True)
    closes = [x["close"] for x in agg]
    opens = [x["open"] for x in agg]
    highs = [x["high"] for x in agg]
    lows = [x["low"] for x in agg]
    return closes, opens, highs, lows

def analyze_global_context(db):
    """
    Pass 1: Analyze BTC to determine Global Bias.
    """
    try:
        btc = db.query(Asset).filter(Asset.symbol == "BTCUSDT").first()
        if not btc: return

        # Reuse existing data fetch logic (duplicated slightly for independence)
        rows = (
            db.query(PriceMinute)
            .filter(PriceMinute.asset_id == btc.id)
            .order_by(PriceMinute.timestamp.desc())
            .limit(500)
            .all()
        )
        if len(rows) < 300: return

        data_objs = list(reversed(rows))
        closes = [x.close for x in data_objs]
        highs  = [x.high for x in data_objs]
        lows   = [x.low for x in data_objs]
        
        # Calc Indicators for Bias
        ema50 = calculate_ema(closes, CONFIG["ema_trend"])
        ema200 = calculate_ema(closes, CONFIG["ema_macro"])
        adx_list = calculate_adx(highs, lows, closes, 14)
        
        if not ema50[-1] or not ema200[-1] or not adx_list: return

        risk_engine.update_global_bias(
            price=closes[-1],
            ema50=ema50[-1],
            ema200=ema200[-1],
            adx=adx_list[-1]
        )
        
        # Reset and Sync Active Clusters
        risk_engine.reset_risk_counters()
        
        if okx_bot:
            open_positions = okx_bot.get_open_positions()
            for pos in open_positions:
                sym = pos.get("symbol")
                if sym:
                    risk_engine.register_trade(sym)
            if open_positions:
                print(f"🧩 Risk Engine synced: {len(open_positions)} active positions.")

    except Exception as e:
        print(f"⚠️ Error analyzing Global Context: {e}")

# ===================================================================
# 🧠 LÓGICA DE TRADING
# ===================================================================

def persist_execution_metadata(
    bs,
    db,
    execution_type: str,
    day_result: dict = None,
    block_reason: str = None,
    executed_live: bool = False,
    execution_meta: dict = None,
):
    """
    Helper SSOT para actualizar reason_text y DB con el resultado de la ejecución.
    """
    try:
        def json_serial(obj):
            if isinstance(obj, (datetime, date)):
                return obj.isoformat()
            raise TypeError (f"Type {type(obj)} not serializable")

        # Load existing (or empty)
        rd = json.loads(bs.reason_text) if bs.reason_text else {}
        
        # 1. Update Execution Type
        rd["execution_type"] = execution_type
        rd["executed_live"] = bool(executed_live)

        # 2. Extract Origin (Strict Priority)
        # Priority: day_result["origin"] -> day_result["order_plan"]["meta"]["origin"] -> day_result["meta"]["origin"] -> Existing -> "TREND"
        new_origin = None
        if isinstance(day_result, dict):
            if day_result.get("origin"):
                new_origin = day_result.get("origin")
            elif day_result.get("order_plan", {}).get("meta", {}).get("origin"):
                new_origin = day_result.get("order_plan", {}).get("meta", {}).get("origin")
            elif day_result.get("meta", {}).get("origin"):
                new_origin = day_result.get("meta", {}).get("origin")
        
        if new_origin:
            rd["origin"] = new_origin
        # If not found, keep existing 'origin' in rd. If missing there too, dashboard defaults to TREND.

        # 3. Extract Threshold Hit (Strict Priority)
        # Priority: meta["threshold_hit"] -> order_plan["meta"]["threshold_hit"] -> Existing
        new_thresh = None
        if isinstance(day_result, dict):
             meta = day_result.get("meta")
             if isinstance(meta, dict) and meta.get("threshold_hit") is not None:
                 new_thresh = meta.get("threshold_hit")
             else:
                 op_meta = day_result.get("order_plan", {}).get("meta")
                 if isinstance(op_meta, dict) and op_meta.get("threshold_hit") is not None:
                     new_thresh = op_meta.get("threshold_hit")
        
        if new_thresh is not None:
            rd["threshold_hit"] = new_thresh

        # 3.1 F4: Block Policy metadata from DAY processor
        if isinstance(day_result, dict):
            for k in ("block_class", "reason_code", "safety_action"):
                v = day_result.get(k)
                if v is not None:
                    rd[k] = v

            op_meta = day_result.get("order_plan", {}).get("meta")
            if isinstance(op_meta, dict):
                for k in ("entry_mode", "safety_action", "block_policy_version"):
                    v = op_meta.get(k)
                    if v is not None:
                        rd[k] = v

        # 4. Block Reason
        if block_reason:
            rd["block_reason"] = block_reason

        # 5. Execution Error Metadata (F3)
        if isinstance(execution_meta, dict):
            for k, v in execution_meta.items():
                if v is not None:
                    rd[k] = v

        # 6. Consistencia bloqueos vs reason_code:
        # evita casos como execution_type=DAY_MODE_BLOCKED con reason_code=DAY_MODE_APPROVED.
        exec_type_upper = str(execution_type or "").upper()
        is_blocked_type = ("BLOCKED" in exec_type_upper) or exec_type_upper.startswith("SIGNAL_ONLY_")
        if is_blocked_type:
            # Si quedó sin motivo textual, usar fallback defensivo.
            if not rd.get("block_reason"):
                rd["block_reason"] = str(block_reason or "Execution blocked (detalle ausente)")
                # Marcar explícitamente que faltó detalle para depuración
                rd["missing_block_detail"] = True

            # Class por defecto para bloqueos si falta.
            if not rd.get("block_class"):
                rd["block_class"] = "INFO" if exec_type_upper.startswith("SIGNAL_ONLY_") else "HARD"

            # Si falta reason_code pero existe en meta (resultado de filtros), copiarlo para no perder el detalle.
            if not rd.get("reason_code"):
                meta_rc = None
                if isinstance(rd.get("meta"), dict):
                    meta_rc = rd["meta"].get("reason_code")
                if meta_rc:
                    rd["reason_code"] = meta_rc

            current_rc = str(rd.get("reason_code") or "").upper()
            invalid_block_codes = {
                "",
                "DAY_MODE_APPROVED",
                "SWING_MODE_APPROVED",
                "DAY_MODE",
                "SWING_MODE",
                "STRUCTURE_OK",
                "QUALITY_OK",
            }
            if current_rc in invalid_block_codes:
                br = str(rd.get("block_reason") or "")
                inferred_rc = "EXECUTION_BLOCKED"
                if "DAY CONFIDENCE GATE" in br.upper():
                    inferred_rc = "DAY_CONFIDENCE_GATE"
                elif "ROLLOUT AUTO-GUARD" in br.upper():
                    inferred_rc = "ROLLOUT_AUTO_GUARD_BLOCK"
                elif "ROLLOUT BLOCK" in br.upper():
                    inferred_rc = "ROLLOUT_STAGE_BLOCK"
                elif "HIGHVOL SHADOW" in br.upper():
                    inferred_rc = "HIGH_VOL_SHADOW"
                elif "ANTI-CHASE" in br.upper():
                    inferred_rc = "ANTI_CHASE"
                elif "ENTRY BURST GUARD" in br.upper():
                    inferred_rc = "ENTRY_BURST_GUARD"
                elif "GROUP EXPOSURE GUARD" in br.upper():
                    inferred_rc = "GROUP_EXPOSURE_GUARD"
                elif "GUARDRAIL BLOCK" in br.upper():
                    inferred_rc = "GUARDRAIL_BLOCK"
                elif "OKX ERROR" in br.upper():
                    inferred_rc = "OKX_ERROR"
                elif "INVALID OKX RESPONSE" in br.upper():
                    inferred_rc = "INVALID_OKX_RESPONSE"
                elif "EXECUTION EXCEPTION" in br.upper():
                    inferred_rc = "EXECUTION_EXCEPTION"
                elif "APPROVED WITHOUT ORDER PAYLOAD" in br.upper():
                    inferred_rc = "DAY_MODE_INVALID_NO_PAYLOAD"
                elif "DETALLE AUSENTE" in br.upper() or "MISSING" in br.upper():
                    inferred_rc = "EXECUTION_BLOCKED_MISSING_DETAIL"
                rd["reason_code"] = inferred_rc

        bs.reason_text = json.dumps(rd, ensure_ascii=False, default=json_serial)
        
        # Update Performance Table
        try:
             if executed_live:
                 db.execute(
                     text(
                         """
                         UPDATE signal_performance
                         SET execution_type = :et, status = 'ACTIVE', outcome = NULL, closed_at = NULL
                         WHERE signal_id = :id
                         """
                     ),
                     {"et": execution_type, "id": bs.id}
                 )
             else:
                 db.execute(
                     text(
                         """
                         UPDATE signal_performance
                         SET execution_type = :et,
                             status = 'CLOSED',
                             outcome = COALESCE(outcome, 'NOT_EXECUTED'),
                             closed_at = COALESCE(closed_at, :closed_at)
                         WHERE signal_id = :id
                         """
                     ),
                     {"et": execution_type, "id": bs.id, "closed_at": datetime.utcnow()},
                 )
        except Exception as e_sql:
             print(f"⚠️ persist_execution_metadata SQL update failed: {e_sql}")

        db.commit()
    except Exception as e:
        print(f"⚠️ persist_execution_metadata failed: {e}")


def _append_shadow_eval(payload: dict):
    """F0/F3: telemetría para evaluar umbral sub-0.80 sin ejecutar por defecto."""
    try:
        os.makedirs("logs", exist_ok=True)
        with open("logs/swing_shadow_eval.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps(payload, ensure_ascii=False, default=str) + "\n")
    except Exception:
        pass


def _append_early_exit_shadow(payload: dict):
    """Fase 1: telemetría shadow para el exit temprano M1 (structure break + volumen)."""
    try:
        os.makedirs("logs", exist_ok=True)
        with open("logs/early_exit_shadow.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps(payload, ensure_ascii=False, default=str) + "\n")
    except Exception:
        pass


def _append_be_adx_shadow(payload: dict):
    """Fase 1: telemetría shadow para activar Breakeven vía reversión de ADX 15m."""
    try:
        os.makedirs("logs", exist_ok=True)
        with open("logs/be_adx_reversal_shadow.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps(payload, ensure_ascii=False, default=str) + "\n")
    except Exception:
        pass


def _append_execution_latency(payload: dict):
    """F0: latencia de decisión por señal (vela cerrada -> decisión final)."""
    try:
        os.makedirs("logs", exist_ok=True)
        with open("logs/execution_latency.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps(payload, ensure_ascii=False, default=str) + "\n")
    except Exception:
        pass


def _append_block_decision(payload: dict):
    """F0/F4: trazabilidad de bloqueos duros/blandos y su causa."""
    try:
        os.makedirs("logs", exist_ok=True)
        with open("logs/block_decisions.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps(payload, ensure_ascii=False, default=str) + "\n")
    except Exception:
        pass


def _append_stale_data_event(payload: dict):
    """F6: trazabilidad de atrasos de data y fallback aplicado."""
    try:
        os.makedirs("logs", exist_ok=True)
        with open("logs/stale_data_events.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps(payload, ensure_ascii=False, default=str) + "\n")
    except Exception:
        pass


def _liquidity_extra_grace_minutes(data_objs: list) -> int:
    if not bool(CONFIG.get("stale_data_liquidity_dynamic_enabled", True)):
        return 0
    try:
        sample = data_objs[-120:] if len(data_objs) > 120 else data_objs
        quote_vals = []
        for c in sample:
            close = float(getattr(c, "close", 0.0) or 0.0)
            vol = float(getattr(c, "volume", 0.0) or 0.0)
            if close > 0 and vol >= 0:
                quote_vals.append(close * vol)
        if not quote_vals:
            return 0
        med_quote = float(statistics.median(quote_vals))
        low_thr = float(CONFIG.get("stale_data_low_liquidity_quote_usd", 250000.0))
        mid_thr = float(CONFIG.get("stale_data_mid_liquidity_quote_usd", 1500000.0))
        if med_quote <= low_thr:
            return max(0, int(CONFIG.get("stale_data_extra_grace_low_liquidity", 3)))
        if med_quote <= mid_thr:
            return max(0, int(CONFIG.get("stale_data_extra_grace_mid_liquidity", 1)))
    except Exception:
        return 0
    return 0


def _forward_fill_recent_gap(data_objs: list, fill_count: int) -> list:
    count = max(0, int(fill_count))
    if count <= 0 or not data_objs:
        return data_objs
    out = list(data_objs)
    last = out[-1]
    ts = getattr(last, "timestamp", None)
    if not isinstance(ts, datetime):
        return out

    close = float(getattr(last, "close", 0.0) or 0.0)
    for i in range(1, count + 1):
        out.append(
            SimpleNamespace(
                timestamp=ts + timedelta(minutes=i),
                open=close,
                high=close,
                low=close,
                close=close,
                volume=0.0,
            )
        )
    return out


def _normalize_symbol_key(symbol: str) -> str:
    s = str(symbol or "").strip().upper()
    if not s:
        return ""
    if "/" in s:
        s = s.split("/")[0]
    if "-" in s:
        s = s.split("-")[0]
    if s.endswith("USDT"):
        s = s[:-4]
    return f"{s}USDT" if s else ""


def _build_client_order_id(signal_id: int | None, symbol: str, suffix: str = "A") -> str:
    """Genera un clOrdId determinístico por señal.
    Formato: SIG<signalId>_<SYM>_<suffix>_<ts>
    Se limpia a [A-Za-z0-9] y se trunca a 32 chars.
    """
    import uuid
    ts = datetime.utcnow().strftime("%m%d%H%M%S")
    base_sig = f"SIG{signal_id}" if signal_id else f"SIG{uuid.uuid4().hex[:6]}"
    sym = _normalize_symbol_key(symbol).replace("USDT", "")[:8]
    raw = f"{base_sig}_{sym}_{suffix}_{ts}"
    clean = re.sub(r"[^A-Za-z0-9]", "", raw)
    return clean[:32]

def _clamp(value: float, low: float, high: float) -> float:
    lo = float(min(low, high))
    hi = float(max(low, high))
    return max(lo, min(hi, float(value)))

def _okx_health_ok() -> bool:
    global _OKX_HEALTH_LAST_TS, _OKX_HEALTH_OK
    now = datetime.utcnow()
    if _OKX_HEALTH_LAST_TS and (now - _OKX_HEALTH_LAST_TS).total_seconds() < _OKX_HEALTH_TTL_SEC:
        return _OKX_HEALTH_OK
    _OKX_HEALTH_LAST_TS = now
    try:
        if okx_bot:
            # fetch algo ligero (ticker) para validar credenciales/red
            okx_bot.exchange.fetch_ticker("BTC/USDT:USDT")
            _OKX_HEALTH_OK = True
        else:
            _OKX_HEALTH_OK = False
    except Exception as e:
        print(f"⚠️ OKX health check failed: {e}")
        _OKX_HEALTH_OK = False
    return _OKX_HEALTH_OK


def _resolve_day_min_exec_confidence(symbol: str) -> float:
    base = float(DAY_MIN_EXEC_CONFIDENCE)
    if isinstance(DAY_SYMBOL_OVERRIDES_EXEC, dict):
        symbol_cfg = DAY_SYMBOL_OVERRIDES_EXEC.get(_normalize_symbol_key(symbol), {})
        if isinstance(symbol_cfg, dict) and "day_min_exec_confidence" in symbol_cfg:
            try:
                base = float(symbol_cfg.get("day_min_exec_confidence"))
            except Exception:
                pass
    return _clamp(base, 0.0, 1.0)


def _entry_burst_guard_blocked(db, lane: str):
    if not ENTRY_BURST_GUARD_ENABLED:
        return False, "", {}

    lane_norm = str(lane or "").upper()
    window_min = max(1, int(ENTRY_BURST_WINDOW_MINUTES))
    max_entries = max(1, int(ENTRY_BURST_MAX_ENTRIES))
    scope = ENTRY_BURST_SCOPE if ENTRY_BURST_SCOPE in {"LANE", "GLOBAL"} else "LANE"
    window_start = datetime.utcnow() - timedelta(minutes=window_min)

    where_lane = ""
    params = {"window_start": window_start, "max_rows": max_entries + 1}
    if scope == "LANE":
        exec_type = "DAY_MODE" if lane_norm == "DAY_MODE" else "SWING_MODE"
        where_lane = "AND execution_type = :exec_type"
        params["exec_type"] = exec_type

    try:
        count = int(
            db.execute(
                text(
                    f"""
                    SELECT COUNT(*)
                    FROM signal_performance
                    WHERE (okx_order_id IS NOT NULL OR okx_order_id_b IS NOT NULL)
                      AND entry_time >= :window_start
                      {where_lane}
                    LIMIT :max_rows
                    """
                ),
                params,
            ).scalar()
            or 0
        )
    except Exception as e:
        print(f"⚠️ Entry burst guard query error {lane_norm}: {e}")
        return False, "", {}

    if count >= max_entries:
        reason = (
            f"Entry Burst Guard: {count} entries/{window_min}m "
            f"(limit {max_entries}, scope={scope}, lane={lane_norm})"
        )
        meta = {
            "reason_code": "ENTRY_BURST_GUARD",
            "block_class": "HARD",
            "entry_burst_scope": scope,
            "entry_burst_window_min": window_min,
            "entry_burst_max_entries": max_entries,
            "entry_burst_count": count,
        }
        return True, reason, meta

    return False, "", {}


def _group_exposure_guard_blocked(db, symbol: str, lane: str):
    if not GROUP_EXPOSURE_GUARD_ENABLED:
        return False, "", {}

    symbol_key = _normalize_symbol_key(symbol)
    target_group = risk_engine.get_asset_group(symbol_key)
    group_name = target_group.value if hasattr(target_group, "value") else str(target_group)
    if group_name not in {"GROUP_A", "GROUP_B", "GROUP_C"}:
        return False, "", {}

    max_allowed = int(GROUP_MAX_ACTIVE.get(group_name, 0))
    if max_allowed <= 0:
        return False, "", {}

    try:
        rows = db.execute(
            text(
                """
                SELECT symbol, 1 AS qty
                FROM okx_active_positions
                """
            )
        ).fetchall()
    except Exception as e:
        print(f"⚠️ Group exposure guard query error {symbol_key}: {e}")
        return False, "", {}

    group_count = 0
    for row in rows:
        row_symbol = _normalize_symbol_key(row[0])
        row_qty = int(row[1] or 0)
        row_group = risk_engine.get_asset_group(row_symbol)
        row_group_name = row_group.value if hasattr(row_group, "value") else str(row_group)
        if row_group_name == group_name:
            group_count += row_qty

    if group_count >= max_allowed:
        reason = (
            f"Group Exposure Guard: {group_name} {group_count} activos "
            f"(max {max_allowed}) para {symbol_key}"
        )
        meta = {
            "reason_code": "GROUP_EXPOSURE_GUARD",
            "block_class": "HARD",
            "risk_group": group_name,
            "group_active_count": group_count,
            "group_max_active": max_allowed,
            "lane": str(lane or "").upper(),
        }
        return True, reason, meta

    return False, "", {}


def _is_high_vol_live_allowed(symbol: str, lane: str, atr_5m: float, price: float):
    # Devuelve blocked=True sólo cuando debemos BLOQUEAR por alta volatilidad
    if not HIGH_VOL_SHADOW_ENABLED:
        return False, "", {}

    lane_norm = str(lane or "").upper()
    enforce = HIGH_VOL_ENFORCE_DAY_MODE if lane_norm == "DAY_MODE" else HIGH_VOL_ENFORCE_SWING_MODE
    if not enforce:
        return False, "", {}

    px = float(price or 0.0)
    atr = float(atr_5m or 0.0)
    if px <= 0 or atr <= 0:
        return False, "", {}

    atr_pct = (atr / px) * 100.0
    threshold = float(HIGH_VOL_ATR_PCT_THRESHOLD)
    symbol_key = _normalize_symbol_key(symbol)

    if atr_pct < threshold:
        return False, "", {
            "high_vol_atr_pct": atr_pct,
            "high_vol_threshold_pct": threshold,
            "high_vol_allowed": True,
        }

    if symbol_key in HIGH_VOL_ALLOWLIST_SYMBOLS:
        return False, "", {
            "high_vol_atr_pct": atr_pct,
            "high_vol_threshold_pct": threshold,
            "high_vol_allowed": True,
            "high_vol_allowlist_hit": True,
        }

    reason = (
        f"HighVol Shadow: {symbol_key} ATR% {atr_pct:.2f} >= {threshold:.2f} "
        "y no está en allowlist live"
    )
    meta = {
        "reason_code": "HIGH_VOL_SHADOW",
        "block_class": "SOFT",
        "high_vol_atr_pct": atr_pct,
        "high_vol_threshold_pct": threshold,
        "high_vol_allowed": False,
        "high_vol_allowlist": sorted(HIGH_VOL_ALLOWLIST_SYMBOLS),
    }
    return True, reason, meta


def _anti_chase_blocked(
    lane: str,
    signal: str,
    entry_price: float,
    current_price: float,
    atr_5m: float,
):
    if not ANTI_CHASE_ENABLED:
        return False, "", {}

    lane_norm = str(lane or "").upper()
    if lane_norm == "DAY_MODE" and not ANTI_CHASE_ENFORCE_DAY_MODE:
        return False, "", {}
    if lane_norm == "SWING_MODE" and not ANTI_CHASE_ENFORCE_SWING_MODE:
        return False, "", {}

    px = float(current_price or 0.0)
    ep = float(entry_price or 0.0)
    atr = float(atr_5m or 0.0)
    if px <= 0 or ep <= 0:
        return False, "", {}

    atr_ratio = (atr / px) if atr > 0 else 0.0
    allowed = _clamp(atr_ratio * float(ANTI_CHASE_ATR_MULT), ANTI_CHASE_MIN_PCT, ANTI_CHASE_MAX_PCT)

    side = str(signal or "").upper()
    if side.startswith("ENTRY_"):
        side = side.replace("ENTRY_", "")

    adverse_drift = 0.0
    if side in {"LONG", "BUY"}:
        adverse_drift = max(0.0, (ep - px) / px)
    elif side in {"SHORT", "SELL"}:
        adverse_drift = max(0.0, (px - ep) / px)

    if adverse_drift > allowed:
        reason = (
            f"Anti-Chase: drift {adverse_drift:.4f} > {allowed:.4f} "
            f"(lane={lane_norm}, side={side})"
        )
        meta = {
            "reason_code": "ANTI_CHASE",
            "block_class": "SOFT",
            "anti_chase_drift_pct": adverse_drift,
            "anti_chase_allowed_pct": allowed,
            "anti_chase_atr_ratio": atr_ratio,
            "anti_chase_atr_mult": float(ANTI_CHASE_ATR_MULT),
        }
        return True, reason, meta

    return False, "", {}


def _pre_execution_guard_check(
    db,
    symbol: str,
    lane: str,
    atr_5m: float,
    current_price: float,
    signal: str,
    entry_price: float | None = None,
    btc_bias: str = "",
):
    if lane == "DAY_MODE" and btc_bias == "VOLATILE":
        return False, "Volatility Bias Veto: Macro conditions are VOLATILE.", {
            "reason_code": "BTC_VOLATILITY_VETO",
            "block_class": "HARD",
            "safety_action": "WATCHLIST_ONLY",
        }
    # March 2026 data: BTC RANGE context produced 35.3% WR (worst of all bias states).
    # RANGE = EMA50 vs EMA200 conflict + low ADX = no directional conviction in BTC.
    # Altcoins cannot sustain trend entries without macro leadership.
    if lane == "DAY_MODE" and btc_bias == "RANGE":
        return False, "Range Bias Veto: BTC is in non-directional RANGE. No trend entries.", {
            "reason_code": "BTC_RANGE_VETO",
            "block_class": "HARD",
            "safety_action": "WATCHLIST_ONLY",
        }

    blocked, reason, meta = _entry_burst_guard_blocked(db, lane)
    if blocked:
        return False, reason, meta

    blocked, reason, meta = _group_exposure_guard_blocked(db, symbol, lane)
    if blocked:
        return False, reason, meta

    blocked, reason, meta = _is_high_vol_live_allowed(symbol, lane, atr_5m, current_price)
    if blocked:
        return False, reason, meta

    if entry_price is not None:
        blocked, reason, meta = _anti_chase_blocked(
            lane=lane,
            signal=signal,
            entry_price=entry_price,
            current_price=current_price,
            atr_5m=atr_5m,
        )
        if blocked:
            return False, reason, meta

    return True, "", {}


def _lane_exec_profile(lane: str) -> tuple[int, float]:
    lane_norm = str(lane or "").upper()
    if lane_norm == "DAY_MODE":
        lev = max(1, int(EXEC_LEVERAGE_DAY))
        pct = float(EXEC_MARGIN_PCT_DAY)
    else:
        lev = max(1, int(EXEC_LEVERAGE_SWING))
        pct = float(EXEC_MARGIN_PCT_SWING)
    pct = _clamp(pct, EXEC_MARGIN_PCT_MIN, EXEC_MARGIN_PCT_MAX)
    return lev, pct


def _rollout_allowed_symbols(stage: str):
    st = str(stage or "FULL").upper()
    if st == "CANARY_1":
        return {_normalize_symbol_key(x) for x in ROLLOUT_CANARY_1_SYMBOLS if _normalize_symbol_key(x)}
    if st == "CANARY_3":
        return {_normalize_symbol_key(x) for x in ROLLOUT_CANARY_3_SYMBOLS if _normalize_symbol_key(x)}
    if st == "SHADOW":
        return set()
    return None


def _is_rollout_live_allowed(symbol: str, lane: str):
    lane_norm = str(lane or "").upper()
    enforce = ROLLOUT_ENFORCE_DAY_MODE if lane_norm == "DAY_MODE" else ROLLOUT_ENFORCE_SWING_MODE
    if not enforce:
        return True, ""

    stage = str(ROLLOUT_STAGE or "FULL").upper()
    if stage == "FULL":
        return True, ""
    if stage == "SHADOW":
        return False, f"Rollout Block: SHADOW_STAGE ({lane_norm})"

    allowed = _rollout_allowed_symbols(stage)
    if allowed is None:
        return True, ""

    sym_key = _normalize_symbol_key(symbol)
    if sym_key in allowed:
        return True, ""

    return False, f"Rollout Block: {lane_norm} {sym_key} not enabled in {stage}"


def _is_rollout_health_allowed(db, symbol: str, lane: str):
    """
    F5: guarda dinámica para rollout live.
    Bloquea ejecución por símbolo/lane si el desempeño reciente está degradado.
    """
    if not ROLLOUT_AUTO_GUARD_ENABLED:
        return True, ""

    lane_norm = str(lane or "").upper()
    exec_type = "DAY_MODE" if lane_norm == "DAY_MODE" else "SWING_MODE"
    symbol_key = _normalize_symbol_key(symbol)

    try:
        window_start = datetime.utcnow() - timedelta(hours=ROLLOUT_AUTO_GUARD_WINDOW_HOURS)
        rows = db.execute(
            text(
                """
                SELECT outcome
                FROM signal_performance
                WHERE symbol = :symbol
                  AND execution_type = :exec_type
                  AND (okx_order_id IS NOT NULL OR okx_order_id_b IS NOT NULL)
                  AND entry_time >= :window_start
                ORDER BY entry_time DESC
                LIMIT :lookback
                """
            ),
            {
                "symbol": symbol_key,
                "exec_type": exec_type,
                "window_start": window_start,
                "lookback": max(1, int(ROLLOUT_AUTO_GUARD_LOOKBACK)),
            },
        ).fetchall()
    except Exception as e:
        print(f"⚠️ Rollout health guard error {symbol_key}/{exec_type}: {e}")
        return True, ""

    trades = len(rows)
    if trades < max(1, int(ROLLOUT_AUTO_GUARD_MIN_TRADES)):
        return True, ""

    sl_hits = sum(1 for r in rows if (r[0] or "") == "SL_HIT")
    if sl_hits >= max(1, int(ROLLOUT_AUTO_GUARD_MAX_SL)):
        return (
            False,
            (
                f"Rollout Auto-Guard: {exec_type} {symbol_key} "
                f"SL_HIT {sl_hits}/{trades} ({ROLLOUT_AUTO_GUARD_WINDOW_HOURS}h)"
            ),
        )
    return True, ""


def _append_alpha_scorecard(payload: dict):
    """F4: scorecard de señales ALPHA por símbolo/régimen."""
    try:
        os.makedirs("logs", exist_ok=True)
        with open("logs/alpha_scorecard.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps(payload, ensure_ascii=False, default=str) + "\n")
    except Exception:
        pass


def _swing_guardrail_blocked(db, symbol: str):
    if not GUARDRAIL_ENABLED:
        return False, ""
    try:
        window_hours = int(EXECUTION_EXPERIMENTS.get("GUARDRAIL_WINDOW_HOURS", 24))
        window_start = datetime.utcnow() - timedelta(hours=window_hours)
        rows = db.execute(
            text(
                """
                SELECT outcome
                FROM signal_performance
                WHERE symbol = :symbol
                  AND execution_type = 'SWING_MODE'
                  AND (okx_order_id IS NOT NULL OR okx_order_id_b IS NOT NULL)
                  AND entry_time >= :window_start
                ORDER BY entry_time DESC
                LIMIT :lookback
                """
            ),
            {
                "symbol": symbol,
                "lookback": GUARDRAIL_LOOKBACK_TRADES,
                "window_start": window_start,
            }
        ).fetchall()
        sl_hits = sum(1 for r in rows if (r[0] or "") == "SL_HIT")
        if sl_hits >= GUARDRAIL_MAX_SL_HIT_IN_LOOKBACK:
            return True, f"Guardrail Block: SL_HIT {sl_hits}/{GUARDRAIL_LOOKBACK_TRADES}"
    except Exception as e:
        print(f"⚠️ Guardrail check error {symbol}: {e}")
    return False, ""

def append_signal_jsonl_from_bs(bs, asset_symbol: str):
    """
    Escribe en logs/signals.jsonl usando bs.reason_text como SOURCE OF TRUTH.
    Se debe llamar AL FINAL, despues de persist_execution_metadata.
    """
    try:
        log_dir = "logs"
        os.makedirs(log_dir, exist_ok=True)
        log_file = os.path.join(log_dir, "signals.jsonl")
        
        # SSOT: Read from DB object
        final_meta = json.loads(bs.reason_text) if bs.reason_text else {}
        
        # Prepare Flat Record
        ts_str = bs.timestamp.isoformat()
        if not ts_str.endswith("Z"): ts_str += "Z"

        flat_record = {
            "ts": ts_str,
            "symbol": asset_symbol,
            "signal_type": bs.signal.replace("ENTRY_", ""),
            "origin": final_meta.get("origin", "TREND"),
            "execution_type": final_meta.get("execution_type", "PENDING"),
            "entry": float(final_meta.get("price", 0) or final_meta.get("entry", 0)),
            "sl": float(final_meta.get("sl", 0)),
            "tp1": float(final_meta.get("tp1", 0)),
            "tp2": float(final_meta.get("tp2", 0)),
            "threshold_hit": final_meta.get("threshold_hit"),
            "meta": final_meta 
        }
        
        # Safe Dump
        line = json.dumps(flat_record, default=str) + "\n"
        
        # Write with Lock
        try:
            import portalocker
            with open(log_file, "a") as f:
                portalocker.lock(f, portalocker.LOCK_EX)
                f.write(line)
        except ImportError:
            with open(log_file, "a") as f:
                f.write(line)
                
    except Exception as e:
        print(f"⚠️ JSONL Append Failed: {e}")

def generate_signal_for_asset(db, asset):
    server_hour = datetime.utcnow().hour
    if server_hour not in CONFIG["allowed_hours"]: return

    rows = (
        db.query(PriceMinute)
        .filter(PriceMinute.asset_id == asset.id)
        .order_by(PriceMinute.timestamp.desc())
        .limit(max(CONFIG.get("fetch_limit", 5000), CONFIG.get("min_history", 400) + 50))
        .all()
    )
    if len(rows) < CONFIG["min_history"]:
        return

    data_objs = filter_closed_1m_candles(list(reversed(rows)))
    if len(data_objs) < CONFIG["min_history"]:
        return

    last_real_ts = data_objs[-1].timestamp
    now_utc = datetime.utcnow()
    diff = now_utc - last_real_ts
    max_delay_min = max(1, int(CONFIG.get("max_data_delay", 10)))
    max_delay_td = timedelta(minutes=max_delay_min)
    stale_fill_count = 0
    stale_soft_limit = max_delay_min
    stale_mode = "FRESH"

    if diff > max_delay_td:
        diff_min = max(0.0, diff.total_seconds() / 60.0)
        base_grace = max(0, int(CONFIG.get("stale_data_soft_grace_minutes", 3)))
        liq_grace = _liquidity_extra_grace_minutes(data_objs)
        stale_soft_limit = max_delay_min + base_grace + liq_grace
        stale_mode = "SOFT_ALLOWED" if diff_min <= stale_soft_limit else "HARD_BLOCKED"

        if diff_min > stale_soft_limit:
            print(
                f"⚠️ {asset.symbol}: Datos viejos (hard block). Última: {last_real_ts} | "
                f"Ahora: {now_utc} | Diff: {diff} > soft_limit {stale_soft_limit}m"
            )
            _append_stale_data_event(
                {
                    "ts": now_utc.isoformat(),
                    "symbol": asset.symbol,
                    "mode": "HARD_BLOCKED",
                    "last_real_ts": last_real_ts.isoformat() if hasattr(last_real_ts, "isoformat") else str(last_real_ts),
                    "diff_min": round(diff_min, 3),
                    "max_data_delay_min": max_delay_min,
                    "soft_limit_min": stale_soft_limit,
                }
            )
            return

        if bool(CONFIG.get("stale_data_forward_fill_enabled", True)):
            fill_needed = max(0, int(math.ceil(diff_min - max_delay_min)))
            max_fill = max(0, int(CONFIG.get("stale_data_max_fill_candles", 3)))
            stale_fill_count = min(fill_needed, max_fill)
            if stale_fill_count > 0:
                data_objs = _forward_fill_recent_gap(data_objs, stale_fill_count)
                print(
                    f"🛠️ {asset.symbol}: stale fallback aplicado (+{stale_fill_count} velas sintéticas, "
                    f"diff {diff_min:.2f}m, soft_limit {stale_soft_limit}m)"
                )

        _append_stale_data_event(
            {
                "ts": now_utc.isoformat(),
                "symbol": asset.symbol,
                "mode": stale_mode,
                "last_real_ts": last_real_ts.isoformat() if hasattr(last_real_ts, "isoformat") else str(last_real_ts),
                "diff_min": round(diff_min, 3),
                "max_data_delay_min": max_delay_min,
                "soft_limit_min": stale_soft_limit,
                "synthetic_fill_count": stale_fill_count,
            }
        )

    last_ts = data_objs[-1].timestamp if data_objs else last_real_ts

    # F2: evitar recalcular múltiples veces sobre la misma vela cerrada.
    # Se usa timestamp REAL para evitar loops sobre velas sintéticas.
    prev_eval_ts = LAST_EVAL_CANDLE_TS.get(asset.symbol)
    if prev_eval_ts and last_real_ts <= prev_eval_ts:
        return
    LAST_EVAL_CANDLE_TS[asset.symbol] = last_real_ts

    closes = [x.close for x in data_objs]
    highs  = [x.high for x in data_objs]
    lows   = [x.low for x in data_objs]
    volumes= [x.volume for x in data_objs]
    opens = [x.open for x in data_objs]
    timestamps = [x.timestamp for x in data_objs]

    price = closes[-1]
    
    # --- DATA PREP (Moved Up for Alpha) ---
    c5, o5, h5, l5, v5 = resample_to_5m_ohlc(data_objs, include_volume=True)
    c15, o15, h15, l15 = resample_to_15m_ohlc(data_objs)
    adx_15m_list = calculate_adx(h15, l15, c15, 14)
    adx_15m_val = adx_15m_list[-1] if adx_15m_list else 0.0
    
    atr_5m_list = calculate_atr(h5, l5, c5, 14)
    atr_5m_val = atr_5m_list[-1] if atr_5m_list else None
    macd_5m, _, hist_5m = calculate_macd(c5, 12, 26, 9)

    # --- ALPHA EARLY CHECK ---
    alpha_signal_found = False
    current_origin = "TREND" # Default Origin
    dm_status = DynamicSettings.get_day_mode()
    
    if not data_objs: return
    
    if dm_status:
        alpha_cfg = BTC_DAY_CONFIG if "BTC" in asset.symbol else DAY_CONFIG
        if alpha_cfg.get("ALPHA_ENABLED", True):
            try:
                # Prepare Candles for Router
                c1m_alpha = [
                    {"open": x.open, "high": x.high, "low": x.low, "close": x.close, "volume": x.volume, "timestamp": x.timestamp}
                    for x in data_objs
                ]
                c5m_alpha = [
                    {"open": o, "high": h, "low": l, "close": c, "volume": v}
                    for o, h, l, c, v in zip(o5, h5, l5, c5, v5)
                ]
                
                alpha_sig = try_generate_alpha_signal(asset.symbol, c5m_alpha, c1m_alpha, adx_15m_val, alpha_cfg)
                
                if alpha_sig:
                    alpha_signal_found = True
                    current_origin = alpha_sig.get("origin", "ALPHA")
                    signal_type_raw = alpha_sig.get("signal_type", "LONG")
                    signal_type = str(signal_type_raw).upper()
                    signal = signal_type if signal_type.startswith("ENTRY_") else f"ENTRY_{signal_type}"
                    confidence = 0.95
                    reasons = [f"ALPHA: {alpha_sig.get('reason')}"]
                    score_events = [{"component": "Alpha Module", "score": 10, "description": alpha_sig.get("reason")}]
                    
                    # Need to populate things that Standard Logic usually does
                    # risk_engine params are calculated later (line 665), that's fine.
                    # But variables used in filters need to exist or be bypassed.
            except Exception as e_a:
                print(f"⚠️ Alpha Early Check Error: {e_a}")

    # --- Chop Filter ---
    # Bypass if alpha_signal_found
    if not alpha_signal_found and len(highs) > 30:
        range_30 = max(highs[-30:]) - min(lows[-30:])
        if (range_30 / price) < CONFIG["chop_min_range_pct"]: return

    # --- ATR Filter ---
    atr_list = calculate_atr(highs, lows, closes, CONFIG["atr_period"])
    if not atr_list: return
    curr_atr = atr_list[-1]
    if atr_5m_val is None:
        atr_5m_val = curr_atr
    
    atr_pcts = [a / c for a, c in zip(atr_list[-50:], closes[-50:])]
    min_vol_allowed = calculate_percentile(atr_pcts, 20)
    if not alpha_signal_found and (curr_atr / price) < min_vol_allowed: return 

    # --- INDICADORES ---
    ema50 = calculate_ema(closes, CONFIG["ema_trend"])
    ema200 = calculate_ema(closes, CONFIG["ema_macro"])
    vwap = calculate_vwap(
        closes,
        volumes,
        highs=highs,
        lows=lows,
        timestamps=timestamps,
        reset_daily_utc=True,
    )
    rsi = calculate_rsi(closes, CONFIG["rsi_period"])
    macd, sig, hist = calculate_macd(closes, CONFIG["macd_fast"], CONFIG["macd_slow"], CONFIG["macd_signal"])
    bb_up, bb_low, bb_mid = calculate_bollinger_bands(closes, 20, 2)
    
    adx_list = calculate_adx(highs, lows, closes, 14)
    curr_adx = adx_list[-1] if adx_list else 0
    

    
    if not alpha_signal_found and (not ema200[-1] or not vwap[-1] or not hist_5m): return

    op = opens[-1]
    hi = highs[-1]
    lo = lows[-1]
    e50, e200_val, vwap_val = ema50[-1], ema200[-1], vwap[-1]
    m_hist = hist[-1]
    m_hist_prev = hist[-2] if len(hist)>1 else 0

    # --- SMC & STRUCTURE ---
    structure = analyze_structure_institutional(highs, lows, closes)
    if not structure:
        if not alpha_signal_found:
            return
        # Fallback defensivo para ALPHA cuando no hay estructura institucional suficiente.
        lb = min(20, len(highs))
        if lb < 2:
            return
        structure = {
            "swing_high": max(highs[-lb:]),
            "swing_low": min(lows[-lb:]),
            "is_displacement": False,
            "is_bos_up": False,
            "is_bos_down": False,
        }
    
    # NEW: Advanced Structure Analysis
    st_analyzer = StructureAnalyzer()
    allow_micro = adx_15m_val >= 22.0
    st_swings = st_analyzer.find_swings(highs, lows, timestamps, allow_micro_swings=allow_micro)
    st_swings_classified, market_phase = st_analyzer.classify_structure(st_swings)
    
    # Trend Line detection
    active_trend_line = None
    if market_phase in ["UPTREND", "DOWNTREND"]:
        active_trend_line = st_analyzer.get_valid_trend_line(
            st_swings_classified, closes, opens, highs, lows, market_phase
        ) 
    
    fvgs = get_smart_fvgs(highs, lows, closes, len(closes)-CONFIG["fvg_lookback"], len(closes)-1)
    fvg_bullish_tap, fvg_bearish_tap = False, False
    fvg_score_bonus = 0
    fvg_bottom_limit, fvg_top_limit = None, None # Para uso en SL
    
    for fvg in fvgs:
        is_fresh = fvg['idx'] > (len(closes) - 10)
        if fvg['type'] == 'BULLISH':
            if lows[-1] <= fvg['top'] and price >= fvg['bottom']:
                if (abs(price - fvg['top'])/price) < CONFIG["max_dist_fvg_tap"]: 
                    fvg_bullish_tap = True
                    fvg_bottom_limit = fvg['bottom'] # Guardar referencia
                    if is_fresh: fvg_score_bonus += 0.5
        elif fvg['type'] == 'BEARISH':
            if highs[-1] >= fvg['bottom'] and price <= fvg['top']:
                if (abs(price - fvg['bottom'])/price) < CONFIG["max_dist_fvg_tap"]: 
                    fvg_bearish_tap = True
                    fvg_top_limit = fvg['top'] # Guardar referencia
                    if is_fresh: fvg_score_bonus += 0.5

    # Liquidez Hard Filter
    near_eqh, near_eql = False, False
    eq_tol = CONFIG["liquidity_zone_pct"]
    for i in range(len(highs)-CONFIG["liquidity_scan_window"], len(highs)-5):
        if abs(hi - highs[i])/price < eq_tol: near_eqh = True
        if abs(lo - lows[i])/price < eq_tol: near_eql = True

    # Orderflow
    buy_press, sell_press = calculate_smart_orderflow(closes, highs, lows, opens, volumes)
    of_bull = buy_press > sell_press
    of_bear = sell_press > buy_press
    
    candle_mid = (hi + lo) / 2
    strong_bull_close = price > candle_mid
    strong_bear_close = price < candle_mid
    is_strong_candle = strong_bull_close if price > op else strong_bear_close

    # Volumen Expansion Check
    vol_sma = sum(volumes[-20:]) / 20
    vol_expansion = volumes[-1] > (vol_sma * CONFIG["vol_expansion_factor"])

    sweep_bull = (lo < structure['swing_low']) and (price > structure['swing_low'])
    sweep_bear = (hi > structure['swing_high']) and (price < structure['swing_high'])

    m5_bull = (
        len(hist_5m) >= 2 and
        hist_5m[-1] is not None and
        hist_5m[-2] is not None and
        hist_5m[-1] > hist_5m[-2]
    )
    m5_bear = (
        len(hist_5m) >= 2 and
        hist_5m[-1] is not None and
        hist_5m[-2] is not None and
        hist_5m[-1] < hist_5m[-2]
    )

    # --- ANTI-FLIP RELAJADO ---
    candle_body = abs(price - op)
    if not alpha_signal_found and (candle_body > (curr_atr * CONFIG["max_candle_body_atr"])):
        return 

    # --- SCORING v27.4 ---
    bias_long = price > e50 and price > vwap_val
    bias_short = price < e50 and price < vwap_val
    
    macro_bull = price > e200_val
    macro_bear = price < e200_val
    
    req_score_long = CONFIG["min_confluence"]
    req_score_short = CONFIG["min_confluence"]
    
    if macro_bull:
        req_score_short += CONFIG["counter_trend_penalty"]
        if curr_adx > CONFIG["adx_strong_trend"]: req_score_short = 99.0
            
    if macro_bear:
        req_score_long += CONFIG["counter_trend_penalty"]
        if curr_adx > CONFIG["adx_strong_trend"]: req_score_long = 99.0

    score_long = 0
    score_short = 0
    if not alpha_signal_found:
        score_events = [] # List of dicts: {component: str, score: float, description: str}
        reasons = []
        
        # --- SPRINT D: SESSION KILL ZONES (Updated March 2026) ---
        # Penaliza operar en sesiones de baja liquidez o con bajo Win Rate histórico
        now_utc = datetime.utcnow()
        is_weekend = now_utc.weekday() >= 5
        # Sesión Asiática: 00:00 a 08:00 UTC (bloqueo parcial por ADX)
        is_asian_session = 0 <= now_utc.hour < 8
        # NY Mid-Session Slowdown (17:00-18:00 UTC): 0% WR en Marzo. Bloqueo total.
        is_ny_slowdown = now_utc.hour == 17
        # NY Close / Asia Pre-Open (22:00-02:00 UTC): 0-12.5% WR. Bloqueo total.
        is_ny_close_zone = now_utc.hour >= 22 or now_utc.hour < 2
        # 2026-07-07: horas adicionales con 0-1.5% win rate real en SWING_MODE
        # (ver tools/analyze_hard_filters_predictive_value.py). La hora 7 ya
        # recibe penalización blanda vía is_asian_session, pero no alcanza.
        is_extra_hard_kill_hour = now_utc.hour in (7, 9, 16)

        # Bloqueo total (sin excepción por ADX) para ventanas con WR histórico < 15%
        if is_ny_slowdown or is_ny_close_zone or is_extra_hard_kill_hour:
            req_score_long += 99.0   # Bloqueo efectivo total
            req_score_short += 99.0
            print(f"[{asset.symbol}] Hard Kill Zone ({now_utc.hour}:xx UTC). Trading blocked.")

        # Si estamos en Asian Session o Fin de semana (baja liquidez), ser más estrictos según ADX
        if is_weekend or is_asian_session:
            # Exigir un ADX muy fuerte (>30) para no penalizar, de lo contrario aumentar req_score
            kill_zone_adx_threshold = 30.0
            if curr_adx < kill_zone_adx_threshold:
                req_score_long += 2.0  # Penalización fuerte
                req_score_short += 2.0
                context_name = "Weekend" if is_weekend else "Asian Session"
                print(f"[{asset.symbol}] Low Liquidity Context ({context_name}) - ADX {curr_adx:.1f} < {kill_zone_adx_threshold}. Increased entry requirements.")
        # ------------------------------------

    # LONG/SHORT scoring applies only to TREND engine.
    # When ALPHA pre-emits a signal, preserve its score rationale and avoid mixing models.
    if not alpha_signal_found and bias_long:
        if near_eqh: return
        
        # Structure Filter (Long needs Uptrend or strong reversal)
        if market_phase == "DOWNTREND" and not active_trend_line: 
             # Only allow if we are breaking OUT of downtrend? 
             # For now, just logging score.
             pass

        if macro_bull: 
            score_events.append({"component": "Macro Trend", "score": 1, "description": "Price > EMA200"})
        
        if structure['is_bos_up']:
            if is_strong_candle and vol_expansion:
                 score_events.append({"component": "Momentum Breakout", "score": 4.0, "description": "BOS + Strong Candle + Vol Exp"})
                 reasons.append("Momentum Breakout")
            else:
                 score_events.append({"component": "Structure", "score": 2, "description": "BOS Up"})
                 reasons.append("BOS")
        
        if fvg_bullish_tap:
            pts = 2 + fvg_score_bonus
            desc = "FVG Tap"
            if is_strong_candle and price > op: 
                pts += 1.5; desc += " + PwrCandle"
                reasons.append(desc)
            else: reasons.append("FVG Tap")
            score_events.append({"component": "FVG", "score": pts, "description": desc})
            
        if sweep_bull:
            pts = 2.5
            desc = "Sweep Low"
            if is_strong_candle and price > op: 
                 pts += 1.5; desc += " + PwrCandle"
                 reasons.append(desc)
            else: reasons.append("Sweep Low")
            score_events.append({"component": "Liquidity Sweep", "score": pts, "description": desc})

        if of_bull: score_events.append({"component": "Orderflow", "score": 1, "description": "Buy Pressure > Sell Pressure"})
        if m5_bull: score_events.append({"component": "MTF Confirmation", "score": 0.5, "description": "5m MACD Bullish"})
        
        if market_phase == "UPTREND":
             score_events.append({"component": "Market Structure", "score": 2, "description": "Confirmed UPTREND (HH+HL)"})
        if active_trend_line and active_trend_line['type'] == "UPTREND":
             score_events.append({"component": "Trend Line", "score": 1.5, "description": f"Valid Support Line ({active_trend_line['touches']} touches)"})

        # Sum total
        score_long = sum(e["score"] for e in score_events)
        
        # SPRINT C: VWAP Hard Block
        if price < vwap_val:
            print(f"[{asset.symbol}] Day Mode LONG signal hard-blocked (Price {price} < VWAP {vwap_val})")
            score_long = 0

    if not alpha_signal_found and bias_short:
        if near_eql: return 
        if macro_bear: score_events.append({"component": "Macro Trend", "score": 1, "description": "Price < EMA200"})
        
        if structure['is_bos_down']:
            if is_strong_candle and vol_expansion:
                 score_events.append({"component": "Momentum Breakout", "score": 4.0, "description": "BOS + Strong Candle + Vol Exp"})
                 reasons.append("Momentum Breakout")
            else:
                 score_events.append({"component": "Structure", "score": 2, "description": "BOS Down"})
                 reasons.append("BOS")
            
        if fvg_bearish_tap:
            pts = 2 + fvg_score_bonus
            desc = "FVG Tap"
            if is_strong_candle and price < op: 
                pts += 1.5; desc += " + PwrCandle"
                reasons.append(desc)
            else: reasons.append("FVG Tap")
            score_events.append({"component": "FVG", "score": pts, "description": desc})
            
        if sweep_bear:
            pts = 2.5
            desc = "Sweep High"
            if is_strong_candle and price < op: 
                pts += 1.5; desc += " + PwrCandle"
                reasons.append(desc)
            else: reasons.append("Sweep High")
            score_events.append({"component": "Liquidity Sweep", "score": pts, "description": desc})

        if of_bear: score_events.append({"component": "Orderflow", "score": 1, "description": "Sell Pressure > Buy Pressure"})
        if m5_bear: score_events.append({"component": "MTF Confirmation", "score": 0.5, "description": "5m MACD Bearish"})

        if market_phase == "DOWNTREND":
             score_events.append({"component": "Market Structure", "score": 2, "description": "Confirmed DOWNTREND (LH+LL)"})
        if active_trend_line and active_trend_line['type'] == "DOWNTREND":
             score_events.append({"component": "Trend Line", "score": 1.5, "description": f"Valid Resistance Line ({active_trend_line['touches']} touches)"})

        # Sum total
        score_short = sum(e["score"] for e in score_events)

        # SPRINT C: VWAP Hard Block
        if price > vwap_val:
            print(f"[{asset.symbol}] Day Mode SHORT signal hard-blocked (Price {price} > VWAP {vwap_val})")
            score_short = 0

    # --- EXECUTION ---
    mode = CONFIG.get("trading_mode", "FUTURES")
    SIG_UP = "ENTRY_LONG" if mode == "FUTURES" else "BUY"
    SIG_DOWN = "ENTRY_SHORT" if mode == "FUTURES" else "SELL"

    if not alpha_signal_found:
        signal = None
        confidence = 0.0
        
        # --- SPRINT B: MICRO-BOS CONFIRMATION (DAY MODE TREND) ---
        # Si la tendencia/Day Mode sumó puntaje por un barrido o patrón,
        # exigiremos que la VELA ACTUAL de 1 minuto (Confirmation) haya cerrado a favor
        # superando el extremo de la vela ANTERIOR (Trigger).
        # Esto retrasa la entrada 1 minuto pero confirma la reversión.
        
        c_confirm = data_objs[-1]
        c_trigger = data_objs[-2] if len(data_objs) > 1 else None
        
        is_long_mbos_confirmed = False
        is_short_mbos_confirmed = False
        
        if c_trigger and c_confirm:
            # Long mBOS: Confirm candle close > Trigger candle high
            if float(c_confirm.close) > float(c_trigger.high):
                is_long_mbos_confirmed = True
            # Short mBOS: Confirm candle close < Trigger candle low
            if float(c_confirm.close) < float(c_trigger.low):
                is_short_mbos_confirmed = True
        
        if score_long >= req_score_long:
            if is_long_mbos_confirmed:
                signal = SIG_UP
                confidence = min(score_long / CONFIG["score_divisor"], 1.0)
            else:
                print(f"[{asset.symbol}] Day Mode LONG signal paused: Waiting for mBOS Confirmation.")
                signal = None # Bloquear la salida
                
        elif score_short >= req_score_short:
            if is_short_mbos_confirmed:
                signal = SIG_DOWN
                confidence = min(score_short / CONFIG["score_divisor"], 1.0)
            else:
                print(f"[{asset.symbol}] Day Mode SHORT signal paused: Waiting for mBOS Confirmation.")
                signal = None # Bloquear la salida
        
        



    # v27.9: Filtro RSI Anti-Extremo (recalibrado v28.4 — trader agresivo Nivel 1)
    # Umbral original 70/30 era demasiado conservador: bloqueaba momentum en tendencias
    # fuertes donde RSI 70-82 es el rango normal de continuación.
    # Nuevo umbral 82/18 = sobreextensión real con riesgo alto de reversión violenta.
    rsi_current = rsi[-1] if rsi else 50
    if signal == SIG_UP and rsi_current > 82:
        print(f"[{asset.symbol}] RSI Anti-Extremo: LONG bloqueado (RSI={rsi_current:.1f} > 82, sobreextensión extrema)")
        signal = None
    elif signal == SIG_DOWN and rsi_current < 18:
        print(f"[{asset.symbol}] RSI Anti-Extremo: SHORT bloqueado (RSI={rsi_current:.1f} < 18, sobreventa extrema)")
        signal = None

    # Filtro Final
    if signal and confidence >= CONFIG["min_confidence_store"]:
        
        last_signal = (
            db.query(BotSignal)
            .filter(BotSignal.asset_id == asset.id)
            .filter(BotSignal.signal == signal)
            .order_by(BotSignal.timestamp.desc())
            .first()
        )
        if last_signal:
            time_diff = datetime.utcnow() - last_signal.timestamp
            if time_diff < timedelta(minutes=CONFIG["cooldown_minutes"]):
                return

        # -----------------------------------------------------------
        # 🧠 SMART RISK & CORRELATION
        # -----------------------------------------------------------
        risk_params = risk_engine.calculate_risk_parameters(asset.symbol)
        
        # Default values if engine disabled
        if not CONFIG.get("risk_engine_enabled", False):
            risk_params = {
                "size_multiplier": 1.0,
                "priority": "NORMAL",
                "aggressiveness": "NORMAL",
                "group": "DISABLED",
                "bias": "DISABLED"
            }

        # 🛡️ GESTIÓN DE RIESGO INTELIGENTE (SMART RISK) Y VOLUME PROFILE
        # -----------------------------------------------------------
        # SPRINT D: Buscar HVN como punto de entrada preferido
        tick_mapping = {"BTCUSDT": 0.5, "ETHUSDT": 0.1, "SOLUSDT": 0.01}
        tick_z = tick_mapping.get(asset.symbol, price * 0.0001)
        
        poc_price = calculate_session_hvn(data_objs, lookback_candles=180, tick_size=tick_z)
        
        if poc_price is not None:
             # Solo ajustar si el POC tiene sentido direccional
             if signal == SIG_UP and poc_price < price and poc_price > (price * 0.98): # No más de 2% abajo
                 entry = poc_price
                 print(f"[{asset.symbol}] Day Mode LONG Entry adjusted to HVN: {entry}")
             elif signal == SIG_DOWN and poc_price > price and poc_price < (price * 1.02):
                 entry = poc_price
                 print(f"[{asset.symbol}] Day Mode SHORT Entry adjusted to HVN: {entry}")
             else:
                 entry = price
        else:
             entry = price
        
        
        # Buffer de SL Dinámico
        sl_buffer_mult = CONFIG["sl_buffer_atr"] 
        sl_dist = curr_atr * sl_buffer_mult

        min_profit_dist = entry * 0.002 

        sl, tp1, tp2, tp3 = 0.0, 0.0, 0.0, 0.0
        
        if signal == SIG_UP:
            sl_structural = structure['swing_low'] - sl_dist

            if fvg_bottom_limit and fvg_bottom_limit < entry:
                sl = max(sl_structural, fvg_bottom_limit - sl_dist)
            else:
                sl = sl_structural

            # Max SL Cap: 4% (Option A: Swing Realista)
            max_sl_dist = entry * 0.04
            if (entry - sl) > max_sl_dist:
                sl = entry - max_sl_dist

            # Min SL Floor: al menos 0.5% para evitar SL demasiado ajustados
            min_sl_dist = entry * 0.005
            if (entry - sl) < min_sl_dist:
                sl = entry - min_sl_dist

            # v28.4: TP agresivo — R:R ampliado para capturar tendencias fuertes
            # TP1=1:5 (hold primero), TP2=1:6.5, TP3=1:10 (runner máximo)
            actual_sl_dist = entry - sl
            tp1 = entry + (actual_sl_dist * SWING_TP1_RR_MULT)
            tp2 = entry + (actual_sl_dist * SWING_TP2_RR_MULT)
            tp3 = entry + (actual_sl_dist * SWING_TP3_RR_MULT)

        elif signal == SIG_DOWN:
            sl_structural = structure['swing_high'] + sl_dist

            if fvg_top_limit and fvg_top_limit > entry:
                sl = min(sl_structural, fvg_top_limit + sl_dist)
            else:
                sl = sl_structural

            # Max SL Cap: 4% (Option A: Swing Realista)
            max_sl_dist = entry * 0.04
            if (sl - entry) > max_sl_dist:
                sl = entry + max_sl_dist

            # Min SL Floor: al menos 0.5% para evitar SL demasiado ajustados
            min_sl_dist = entry * 0.005
            if (sl - entry) < min_sl_dist:
                sl = entry + min_sl_dist

            # v28.4: TP agresivo — R:R ampliado para capturar tendencias fuertes
            actual_sl_dist = sl - entry
            tp1 = entry - (actual_sl_dist * SWING_TP1_RR_MULT)
            tp2 = entry - (actual_sl_dist * SWING_TP2_RR_MULT)
            tp3 = entry - (actual_sl_dist * SWING_TP3_RR_MULT)

        def smart_round(val):
            if val is None: return None
            try:
                if val == 0: return 0
                abs_val = abs(val)
                digits = 2
                if abs_val < 0.001: digits = 8
                elif abs_val < 1.0: digits = 6
                elif abs_val < 10.0: digits = 4
                return round(val, digits)
            except: return None

        total_score = (
            sum(e.get("score", 0.0) for e in score_events)
            if alpha_signal_found else max(score_long, score_short)
        )
        
        quality_tier = "BRONZE"
        if confidence >= 0.85: quality_tier = "DIAMOND"
        elif confidence >= 0.50: quality_tier = "GOLD"
        elif confidence >= 0.25: quality_tier = "SILVER"

        # --- Punto 5 (2026-07-07): captura de features ya calculadas y
        # descartadas, para el módulo predictivo v2. Puro agregado, no cambia
        # signal/confidence/score_total ni ninguna key existente de abajo.
        v2_features = {
            "atr_pct_1m": smart_round((curr_atr / price) * 100) if (curr_atr and price) else None,
            "atr_pct_5m": smart_round((atr_5m_val / price) * 100) if (atr_5m_val and price) else None,
            "adx_15m": smart_round(adx_15m_val),
            "adx_1m": smart_round(curr_adx),
            "macd_hist_1m": smart_round(hist[-1]) if hist else None,
            "macd_hist_5m": smart_round(hist_5m[-1]) if hist_5m else None,
            "bb_width_pct": smart_round(((bb_up[-1] - bb_low[-1]) / price) * 100)
                if (bb_up and bb_low and bb_up[-1] is not None and bb_low[-1] is not None and price) else None,
            "vol_expansion_ratio": smart_round(volumes[-1] / vol_sma) if vol_sma else None,
            "of_buy_pressure": smart_round(buy_press),
            "of_sell_pressure": smart_round(sell_press),
            "dist_vwap_pct": smart_round(((price - vwap_val) / vwap_val) * 100) if vwap_val else None,
            "dist_ema50_pct": smart_round(((price - e50) / e50) * 100) if e50 else None,
            "dist_ema200_pct": smart_round(((price - e200_val) / e200_val) * 100) if e200_val else None,
            "dist_bbmid_pct": smart_round(((price - bb_mid[-1]) / bb_mid[-1]) * 100)
                if (bb_mid and bb_mid[-1]) else None,
            "candle_body_pct": smart_round((candle_body / price) * 100) if price else None,
            "candle_pos_in_range": smart_round((price - lo) / (hi - lo)) if (hi - lo) else None,
            "rsi_directional": smart_round(rsi_current if signal == SIG_UP else (100 - rsi_current)) if signal else None,
            "hour_utc": now_utc.hour,
        }

        signal_data = {
            "mode": mode,
            "origin": current_origin, 
            "signal": signal, 
            "tier": quality_tier,
            "confidence_pct": round(confidence * 100, 1),
            "score_total": total_score,
            "price": smart_round(price),
            "rsi": smart_round(rsi[-1]),
            "ema_fast": smart_round(e50),
            "ema_slow": smart_round(e200_val),
            "bb_low": smart_round(bb_low[-1] if bb_low else 0),
            "bb_up": smart_round(bb_up[-1] if bb_up else 0),
            "vwap": smart_round(vwap_val),
            "sl": smart_round(sl),
            "tp1": smart_round(tp1),
            "tp2": smart_round(tp2),
            "tp3": smart_round(tp3),
            "tp": smart_round(tp2),
            "reason_msg": "; ".join(reasons),
            "market_phase": market_phase,
            "trend_line": active_trend_line,
            "pivots": st_swings_classified[-5:], # Store last 5 pivots to save space
            
            # --- RISK ENGINE DATA ---
            "risk_group": risk_params.get("group"),
            "btc_bias": risk_params.get("bias"),
            "priority": risk_params.get("priority"),
            "size_multiplier": risk_params.get("size_multiplier", 1.0),

            "v2_features": v2_features,
        }
        
        # Helper to serialize datetimes
        def json_serial(obj):
            if isinstance(obj, (datetime, date)):
                return obj.isoformat()
            raise TypeError (f"Type {type(obj)} not serializable")
        
        reason_text_json = json.dumps(signal_data, ensure_ascii=False, default=json_serial)
        print(f"⚡ {asset.symbol} [{quality_tier}]: {signal} ({signal_data['confidence_pct']}%) -> {signal_data['reason_msg']}")
        
        # --- SHADOW MODE ML PREDICTION ---
        ml_prob = None
        try:
            from worker.ml_engine import ml_engine
            ema9_list = calculate_ema(closes, 9)
            ema21_list = calculate_ema(closes, 21)
            curr_ema9 = ema9_list[-1] if ema9_list else price
            curr_ema21 = ema21_list[-1] if ema21_list else price
            # ema200 ya está calculada arriba en la función
            curr_ema200 = ema200[-1] if ema200 else price
            
            scores_dict = {evt['component']: evt['score'] for evt in score_events}
            
            ml_prob = ml_engine.predict_success(
                scores_dict=scores_dict,
                rsi_14=rsi_current,
                ema_9=curr_ema9,
                ema_21=curr_ema21,
                ema_200=curr_ema200,
                current_price=price
            )
            
            if ml_prob is not None:
                print(f"🤖 [ML SHADOW MODE] La IA predice un {ml_prob*100:.1f}% de éxito para este {signal}")
        except Exception as e:
            print(f"⚠️ [ML SHADOW MODE] Error al predecir: {e}")
            ml_prob = None
        # ---------------------------------

        # --- SHADOW MODE ML PREDICTION v2 (punto 5, módulo de entry-scoring) ---
        ml_prob_v2 = None
        try:
            from worker.ml_engine_v2 import ml_engine_v2
            ml_prob_v2 = ml_engine_v2.predict_v2(v2_features)
            if ml_prob_v2 is not None:
                print(f"🤖 [ML SHADOW MODE v2] Predicted {ml_prob_v2*100:.1f}% for this {signal}")
        except Exception as e:
            print(f"⚠️ [ML SHADOW MODE v2] Error: {e}")
            ml_prob_v2 = None
        # ---------------------------------

        bs = BotSignal(
            asset_id=asset.id,
            timestamp=datetime.utcnow(),
            signal=signal,
            confidence=confidence,
            reason_text=reason_text_json,
            ml_probability=ml_prob,
            ml_probability_v2=ml_prob_v2,
        )
        db.add(bs)
        db.commit() # Commit to get the ID

        # Save Score Details
        for evt in score_events:
            score_rec = BotSignalScore(
                signal_id=bs.id,
                component=evt['component'],
                score=evt['score'],
                description=evt['description']
            )
            db.add(score_rec)
        db.commit()

        # Fix: Create Initial Performance Record
        # This was missing, causing updates to fail silently.
        sp = SignalPerformance(
            signal_id=bs.id,
            asset_id=asset.id,
            symbol=asset.symbol,
            signal_type=signal,
            execution_type="PENDING", # Will be updated by Day/Swing logic
            entry_time=datetime.utcnow(),
            entry_price=signal_data.get('price'),
            sl_price=signal_data.get('sl'),
            tp1_price=signal_data.get('tp1'),
            tp2_price=signal_data.get('tp2'),
            tp3_price=signal_data.get('tp3'),
            status="PENDING_EXECUTION",
            current_price=signal_data.get('price'),
            highest_price=signal_data.get('price'),
            lowest_price=signal_data.get('price')
        )
        db.add(sp)
        db.commit()
        


        # ----------------------------------------------------
        # 🔌 AUTO-EXECUTION OKX & LOGGING (DECOUPLED)
        # ----------------------------------------------------
        print(f"🔍 DEBUG BOT: Checking Auto-Execution for {asset.symbol}. Active: {asset.is_trading_active}, Conf: {confidence:.2f}")

        # Initialize Execution Variables (valor temporal, se normaliza antes de persistir)
        execution_type_final = "PENDING"
        day_result_ref = None
        block_reason_ref = None
        executed_flag = False
        execution_meta_ref = None

            # --- EXECUTION LOGIC (Gated) ---
        if okx_bot and asset.is_trading_active:
            # Chequeo de salud OKX antes de evaluar ejecución
            if not _okx_health_ok():
                execution_type_final = "DAY_MODE_BLOCKED"
                block_reason_ref = "Bot OFF: cliente OKX no disponible"
                execution_meta_ref = {
                    "reason_code": "OKX_CLIENT_UNAVAILABLE",
                    "block_class": "HARD",
                    "safety_action": "SKIP_EXECUTION",
                }
                print("🛑 Bloqueado por salud OKX: cliente no disponible.")
                _persist_execution(
                    db=db,
                    signal_rec=bs,
                    execution_type=execution_type_final,
                    block_reason=block_reason_ref,
                    block_meta=execution_meta_ref,
                    executed=executed_flag,
                )
                return  # salir de la rutina actual si OKX no está disponible

            # --- ML PREDICTION BLOCK (Fase 4) ---
            ml_active_mode = DynamicSettings.get_ml_active_mode()
            
            if ml_active_mode and ml_prob is not None:
                if ml_prob < 0.50:
                    execution_type_final = "ML_BLOCKED"
                    block_reason_ref = f"IA Predictiva TP_HIT < 50% ({ml_prob*100:.1f}%)"
                    execution_meta_ref = {
                        "reason_code": "ML_PREDICTION_LOW",
                        "block_class": "HARD",
                        "safety_action": "SKIP_EXECUTION",
                    }
                    print(f"⛔ [IA BLOCK] Operación rechazada por probabilidad baja: {ml_prob*100:.1f}%")
                    _persist_execution(
                        db=db,
                        signal_rec=bs,
                        execution_type=execution_type_final,
                        block_reason=block_reason_ref,
                        block_meta=execution_meta_ref,
                        executed=executed_flag,
                    )
                    return # Abort here!
            # ------------------------------------

            # --- DAY_MODE INTERCEPTION ---
            day_execution_data = None
            should_execute_legacy = True # Default to Legacy

            # Check Dynamic Setting directly
            day_mode_active = DynamicSettings.get_day_mode()

            if day_mode_active:
                print(f"☀️ DAY_MODE Processing for {asset.symbol}...")
                
                # 1. Prepare Data
                candles_1m_list = [
                    {"open": x.open, "high": x.high, "low": x.low, "close": x.close, "volume": x.volume, "timestamp": x.timestamp}
                    for x in data_objs
                ]
                # c5 came from resample_to_5m_ohlc earlier
                candles_5m_list = [
                    {"open": o, "high": h, "low": l, "close": c, "volume": v}
                    for o, h, l, c, v in zip(o5, h5, l5, c5, v5)
                ] 
                
                # 2. Process
                signal_info = {
                    "symbol": asset.symbol,
                    "signal": signal,
                    "confidence": confidence,
                    "score_total": total_score,
                    "origin": current_origin,
                }
                
                day_result = process_day_signal(
                    db, 
                    signal_info, 
                    candles_1m_list, 
                    candles_5m_list, 
                    atr_5m_val,
                    adx_15m = adx_15m_val
                )
                
                day_result_ref = day_result # Capture for persistence

                if day_result["executed"]:
                    day_execution_data = day_result.get("order_data") or day_result.get("order_plan")
                    should_execute_legacy = False 
                    if day_execution_data:
                        day_min_conf = _resolve_day_min_exec_confidence(asset.symbol)
                        if confidence < day_min_conf:
                            execution_type_final = "DAY_MODE_BLOCKED"
                            block_reason_ref = (
                                f"DAY Confidence Gate: {confidence:.3f} < {day_min_conf:.2f}"
                            )
                            execution_meta_ref = {
                                "block_class": "SOFT",
                                "reason_code": "DAY_CONFIDENCE_GATE",
                                "safety_action": "SKIP_LOW_CONF_DAY",
                                "day_min_exec_confidence": day_min_conf,
                            }
                            day_execution_data = None
                            print(f"🛑 DAY_MODE Blocked (confidence): {block_reason_ref}")
                        else:
                            execution_type_final = "DAY_MODE"
                            print(f"✅ DAY_MODE Approved: {day_result['reason']}")
                    else:
                        execution_type_final = "DAY_MODE_BLOCKED"
                        block_reason_ref = "DAY_MODE approved without order payload"
                        print("🛑 DAY_MODE inválido: approved sin payload de orden")
                else:
                    should_execute_legacy = False 
                    execution_type_final = "DAY_MODE_BLOCKED"
                    block_reason_ref = day_result['reason']
                    execution_meta_ref = {
                        "block_class": day_result.get("block_class", "HARD"),
                        "reason_code": day_result.get("reason_code"),
                        "safety_action": day_result.get("safety_action"),
                    }
                    print(f"🛑 DAY_MODE Blocked: {day_result['reason']}")

            # --- EXECUTION ROUTING ---
            swing_guard_blocked = False
            can_execute_primary = False
            shadow_candidate = False
            allow_sub80_live = False
            if should_execute_legacy:
                guard_blocked, guard_reason = _swing_guardrail_blocked(db, asset.symbol)
                if guard_blocked:
                    swing_guard_blocked = True
                    execution_type_final = "SWING_MODE_BLOCKED"
                    block_reason_ref = guard_reason
                else:
                    can_execute_primary = confidence >= PRIMARY_EXEC_THRESHOLD
                    shadow_candidate = (
                        ENABLE_SHADOW_SUB80
                        and confidence >= SHADOW_SUB80_THRESHOLD
                        and confidence < PRIMARY_EXEC_THRESHOLD
                        and adx_15m_val >= SHADOW_SUB80_ADX_MIN
                        and current_origin in SHADOW_SUB80_ALLOW_ORIGINS
                    )
                    allow_sub80_live = (
                        ALLOW_SUB80_EXECUTION
                        and asset.symbol in ALLOW_SUB80_SYMBOLS
                        and shadow_candidate
                    )
                    _append_shadow_eval({
                        "ts": datetime.utcnow().isoformat(),
                        "symbol": asset.symbol,
                        "confidence": round(confidence, 4),
                        "primary_threshold": PRIMARY_EXEC_THRESHOLD,
                        "shadow_threshold": SHADOW_SUB80_THRESHOLD,
                        "adx_15m": round(adx_15m_val, 2),
                        "origin": current_origin,
                        "signal": signal,
                        "shadow_candidate": shadow_candidate,
                        "allow_sub80_live": allow_sub80_live,
                        "would_execute": can_execute_primary or allow_sub80_live,
                    })
                    if (not can_execute_primary) and shadow_candidate and (not allow_sub80_live):
                        execution_type_final = "SIGNAL_ONLY_SUB80"
                        block_reason_ref = (
                            f"Sub80 Signal (shadow): conf {confidence:.3f} "
                            f"< {PRIMARY_EXEC_THRESHOLD:.2f} (shadow {SHADOW_SUB80_THRESHOLD:.2f})"
                        )
                        execution_meta_ref = {
                            "block_class": "SOFT",
                            "reason_code": "CONFIDENCE_SUB80_SHADOW",
                            "safety_action": "WATCHLIST_ONLY",
                            "primary_exec_threshold": PRIMARY_EXEC_THRESHOLD,
                            "shadow_threshold": SHADOW_SUB80_THRESHOLD,
                        }

            # A) Legacy Execution (Market Orders)
            if should_execute_legacy and (can_execute_primary or allow_sub80_live) and not swing_guard_blocked:
                pre_ok, pre_reason, pre_meta = _pre_execution_guard_check(
                    db=db,
                    symbol=asset.symbol,
                    lane="SWING_MODE",
                    atr_5m=atr_5m_val,
                    current_price=price,
                    signal=signal,
                    entry_price=price,
                    btc_bias=risk_params.get("bias", ""),
                )
                if not pre_ok:
                    execution_type_final = "SWING_MODE_BLOCKED"
                    block_reason_ref = pre_reason
                    execution_meta_ref = pre_meta
                else:
                    rollout_ok, rollout_reason = _is_rollout_live_allowed(asset.symbol, "SWING_MODE")
                    if not rollout_ok:
                        execution_type_final = "SWING_MODE_BLOCKED"
                        block_reason_ref = rollout_reason
                        execution_meta_ref = {
                            "rollout_stage": ROLLOUT_STAGE,
                            "rollout_lane": "SWING_MODE",
                            "rollout_allowed": False,
                            "reason_code": "ROLLOUT_STAGE_BLOCK",
                            "block_class": "HARD",
                        }
                    else:
                        health_ok, health_reason = _is_rollout_health_allowed(db, asset.symbol, "SWING_MODE")
                        if not health_ok:
                            execution_type_final = "SWING_MODE_BLOCKED"
                            block_reason_ref = health_reason
                            execution_meta_ref = {
                                "rollout_stage": ROLLOUT_STAGE,
                                "rollout_lane": "SWING_MODE",
                                "rollout_allowed": True,
                                "rollout_health_allowed": False,
                                "block_class": "HARD",
                                "reason_code": "ROLLOUT_AUTO_GUARD_BLOCK",
                                "safety_action": "AUTO_ROLLBACK_SYMBOL_LANE",
                            }
                        else:
                            try:
                                print(f"🚀 DEBUG BOT: Initiating execution for {asset.symbol}...")
                                execution_type_final = "SWING_MODE"

                                # Adaptar signal para OKXClient
                                exec_data = signal_data.copy()
                                
                                # --- INICIO Reversa SWING_MODE_18032026 ---
                                # 1. Pullback Tolerance (0.25%) & 2. SL Expansion (ATR x 2)
                                pullback_pct = 0.0025
                                original_price = float(exec_data.get("price") or 0.0)
                                original_sl = float(exec_data.get("sl") or 0.0)
                                original_size_mult = float(exec_data.get("size_multiplier", 1.0) or 1.0)
                                
                                if original_price > 0 and original_sl > 0:
                                    if exec_data["signal"] in ("ENTRY_LONG", "LONG", "SIG_UP"):
                                        exec_data["price"] = original_price * (1.0 - pullback_pct)
                                        sl_dist = (original_price - original_sl) * 2.0
                                        exec_data["sl"] = exec_data["price"] - sl_dist
                                    elif exec_data["signal"] in ("ENTRY_SHORT", "SHORT", "SIG_DOWN"):
                                        exec_data["price"] = original_price * (1.0 + pullback_pct)
                                        sl_dist = (original_sl - original_price) * 2.0
                                        exec_data["sl"] = exec_data["price"] + sl_dist
                                    
                                    # Compensar Position Sizing para arriesgar el mismo % de margin
                                    exec_data["size_multiplier"] = original_size_mult * 0.5
                                # --- FIN Reversa SWING_MODE_18032026 ---

                                if exec_data["signal"] == "ENTRY_LONG": exec_data["signal"] = "LONG"
                                if exec_data["signal"] == "ENTRY_SHORT": exec_data["signal"] = "SHORT"
                                lev, margin_pct = _lane_exec_profile("SWING_MODE")
                                exec_data["leverage"] = lev
                                exec_data["margin_pct"] = margin_pct
                                # clOrdId determinístico por señal
                                cl_single = _build_client_order_id(bs.id, asset.symbol, suffix="S")
                                exec_data["clOrdId"] = cl_single
                                exec_data["client_order_id"] = cl_single
                                
                                _close_contrary_position_if_active(db, asset.symbol, signal, okx_bot)
                                resp = okx_bot.execute_order(exec_data, asset.symbol)
                                if isinstance(resp, dict) and resp.get("status") == "error":
                                    print(f"❌ Error OKX devuelto: {resp.get('message')}")
                                    execution_type_final = "SWING_MODE_BLOCKED"
                                    block_reason_ref = f"OKX Error: {resp.get('message', 'unknown')}"
                                    execution_meta_ref = {
                                        "reason_code": "OKX_ERROR",
                                        "block_class": "HARD",
                                        "okx_error_class": resp.get("error_class"),
                                        "okx_error_code": resp.get("error_code"),
                                        "okx_retryable": resp.get("retryable"),
                                        "okx_attempts": resp.get("attempts"),
                                        "okx_mode": resp.get("mode"),
                                        "okx_clOrdId": resp.get("clOrdId"),
                                        "rollout_stage": ROLLOUT_STAGE,
                                        "rollout_lane": "SWING_MODE",
                                        "rollout_allowed": True,
                                        "rollout_health_allowed": True,
                                    }
                                else:
                                    print(f"✅ Orden OKX enviada: {resp.get('id', 'Unknown')}")
                                    executed_flag = True
                                    risk_engine.register_trade(asset.symbol)
                                    
                                    # SAVE ORDER ID
                                    try:
                                        oid = str(resp.get('id'))
                                        db.execute(text("UPDATE signal_performance SET okx_order_id = :oid WHERE signal_id = :id"), {"oid": oid, "id": bs.id})
                                        db.commit()
                                    except Exception as e_oid:
                                        print(f"⚠️ Failed to store OKX order id: {e_oid}")

                                    # --- CAPTURE & SYNC POSITION SIZE ---
                                    try:
                                        # Calculate USD Size
                                        filled_qty = float(resp.get('amount', 0))
                                        filled_px = float(resp.get('average', 0) or resp.get('price', 0))
                                        
                                        market_info = okx_bot.exchange.market(okx_bot._normalize_symbol(asset.symbol))
                                        ct_size = float(market_info.get('contractSize', 1))
                                        pos_usd = filled_qty * ct_size * filled_px
                                        
                                        if pos_usd > 0:
                                            print(f"💰 Real Position Size: ${pos_usd:.2f}")
                                            
                                            # 1. Update BotSignal (Persistence)
                                            reason_dict = json.loads(bs.reason_text)
                                            reason_dict['executed_size_usd'] = pos_usd
                                            bs.reason_text = json.dumps(reason_dict, ensure_ascii=False, default=json_serial)
                                            
                                            # 2. Update Performance Record
                                            if pos_usd > 0:
                                                db.execute(
                                                    text("UPDATE signal_performance SET position_size_usd = :size WHERE signal_id = :id"),
                                                    {"size": pos_usd, "id": bs.id}
                                                )
                                            db.commit()
                                    except Exception as ex_sz:
                                        print(f"⚠️ Failed to sync position size: {ex_sz}")

                            except Exception as e:
                                print(f"❌ Error al disparar orden: {e}")
                                execution_type_final = "SWING_MODE_BLOCKED"
                                block_reason_ref = f"Execution Exception: {e}"
                                execution_meta_ref = {
                                    "reason_code": "EXECUTION_EXCEPTION",
                                    "block_class": "HARD",
                                    "okx_error_class": "EXECUTION_EXCEPTION",
                                    "okx_retryable": False,
                                    "rollout_stage": ROLLOUT_STAGE,
                                    "rollout_lane": "SWING_MODE",
                                    "rollout_allowed": True,
                                    "rollout_health_allowed": True,
                                }

            elif should_execute_legacy and not swing_guard_blocked and not (can_execute_primary or allow_sub80_live):
                execution_type_final = "SIGNAL_ONLY_SUB80"
                if not block_reason_ref:
                    block_reason_ref = (
                        f"Sub80 Signal: conf {confidence:.3f} < exec {PRIMARY_EXEC_THRESHOLD:.2f}"
                    )
                if not execution_meta_ref:
                    execution_meta_ref = {
                        "block_class": "SOFT",
                        "reason_code": "CONFIDENCE_SUB80",
                        "safety_action": "WATCHLIST_ONLY",
                        "primary_exec_threshold": PRIMARY_EXEC_THRESHOLD,
                    }

            # B) DAY_MODE Execution (Limit Orders)
            elif day_execution_data:
                pay_a_base = day_execution_data.get("payload_a") if isinstance(day_execution_data, dict) else None
                day_entry_price = (
                    float(pay_a_base.get("price", 0) or 0)
                    if isinstance(pay_a_base, dict)
                    else float(price or 0)
                )
                if day_entry_price <= 0:
                    day_entry_price = float(price or 0)

                pre_ok, pre_reason, pre_meta = _pre_execution_guard_check(
                    db=db,
                    symbol=asset.symbol,
                    lane="DAY_MODE",
                    atr_5m=atr_5m_val,
                    current_price=price,
                    signal=signal,
                    entry_price=day_entry_price,
                    btc_bias=risk_params.get("bias", ""),
                )
                if not pre_ok:
                    execution_type_final = "DAY_MODE_BLOCKED"
                    block_reason_ref = pre_reason
                    execution_meta_ref = pre_meta
                else:
                    rollout_ok, rollout_reason = _is_rollout_live_allowed(asset.symbol, "DAY_MODE")
                    if not rollout_ok:
                        execution_type_final = "DAY_MODE_BLOCKED"
                        block_reason_ref = rollout_reason
                        execution_meta_ref = {
                            "rollout_stage": ROLLOUT_STAGE,
                            "rollout_lane": "DAY_MODE",
                            "rollout_allowed": False,
                            "reason_code": "ROLLOUT_STAGE_BLOCK",
                            "block_class": "HARD",
                        }
                    else:
                        health_ok, health_reason = _is_rollout_health_allowed(db, asset.symbol, "DAY_MODE")
                        if not health_ok:
                            execution_type_final = "DAY_MODE_BLOCKED"
                            block_reason_ref = health_reason
                            execution_meta_ref = {
                                "rollout_stage": ROLLOUT_STAGE,
                                "rollout_lane": "DAY_MODE",
                                "rollout_allowed": True,
                                "rollout_health_allowed": False,
                                "block_class": "HARD",
                                "reason_code": "ROLLOUT_AUTO_GUARD_BLOCK",
                                "safety_action": "AUTO_ROLLBACK_SYMBOL_LANE",
                            }
                        else:
                            try:
                                print(f"🚀 DAY_MODE: Initiating LIMIT execution for {asset.symbol}...")
                                lev, margin_pct = _lane_exec_profile("DAY_MODE")
                                pay_a = dict(pay_a_base or {})
                                pay_b = (
                                    dict(day_execution_data.get("payload_b") or {})
                                    if isinstance(day_execution_data.get("payload_b"), dict)
                                    else None
                                )
                                pay_a["leverage"] = lev
                                pay_a["margin_pct"] = margin_pct
                                if isinstance(pay_b, dict):
                                    pay_b["leverage"] = lev
                                    pay_b["margin_pct"] = margin_pct

                                # clOrdId determinístico por señal (A/B)
                                if "clOrdId" not in pay_a or not pay_a.get("clOrdId"):
                                    cl_a = _build_client_order_id(bs.id, asset.symbol, suffix="A")
                                    pay_a["clOrdId"] = cl_a
                                    pay_a["client_order_id"] = cl_a
                                if isinstance(pay_b, dict) and (not pay_b.get("clOrdId")):
                                    cl_b = _build_client_order_id(bs.id, asset.symbol, suffix="B")
                                    pay_b["clOrdId"] = cl_b
                                    pay_b["client_order_id"] = cl_b

                                # --- EXECUTION ROUTING (Option A) ---
                                _close_contrary_position_if_active(db, asset.symbol, signal, okx_bot)
                                
                                # Use effective mode determined by processor
                                tp_mode_effective = day_execution_data.get("mode", "TP1_ONLY")
                                resp = None
                                val_order_b = None

                                if tp_mode_effective in ["SPLIT", "TP1_PARTIAL_TP2"]:
                                    print(f"⚡ DAY_MODE: Engaging SPLIT ENTRY (Option A) for {asset.symbol}")
                                    # Execute Split via OKX Client
                                    split_res = okx_bot.execute_split_order(pay_a, pay_b)

                                    resp = split_res.get("order_a")
                                    val_order_b = split_res.get("order_b")

                                    if split_res.get("status") not in ["split_success", "partial_success", "split_success_single"]:
                                         print(f"❌ DAY_MODE Split Failed: {split_res.get('reason')}")
                                else:
                                    # Standard TP1 ONLY
                                    if "FALLBACK" in day_execution_data.get("meta", {}).get("regime", ""):
                                         print(f"⚠️ DAY_MODE: Executing TP1_ONLY due to Fallback.")
                                    else:
                                         print(f"⚡ DAY_MODE: Executing TP1_ONLY for {asset.symbol}")

                                    resp = okx_bot.execute_order(pay_a, asset.symbol)
                                    val_order_b = None

                                # Validar éxito (Order A es mandatoria)
                                if isinstance(resp, dict) and resp.get("status") == "error":
                                    print(f"❌ Error OKX (DAY_MODE): {resp.get('message')}")
                                    execution_type_final = "DAY_MODE_BLOCKED"
                                    block_reason_ref = f"OKX Error: {resp.get('message', 'unknown')}"
                                    execution_meta_ref = {
                                        "reason_code": "OKX_ERROR",
                                        "block_class": "HARD",
                                        "okx_error_class": resp.get("error_class"),
                                        "okx_error_code": resp.get("error_code"),
                                        "okx_retryable": resp.get("retryable"),
                                        "okx_attempts": resp.get("attempts"),
                                        "okx_mode": resp.get("mode"),
                                        "okx_clOrdId": resp.get("clOrdId"),
                                        "rollout_stage": ROLLOUT_STAGE,
                                        "rollout_lane": "DAY_MODE",
                                        "rollout_allowed": True,
                                        "rollout_health_allowed": True,
                                    }
                                elif resp and isinstance(resp, dict) and resp.get("id"):
                                    print(f"✅ Orden DAY_MODE enviada: {resp.get('id', 'Unknown')}")
                                    executed_flag = True

                                    # SAVE ORDER IDs + sincronizar niveles reales DAY_MODE
                                    try:
                                        oid = str(resp.get('id'))
                                        oid_b = None
                                        entry_lvl = float(pay_a.get("price", 0) or 0)
                                        sl_lvl = float(pay_a.get("sl_price", 0) or 0)
                                        tp1_lvl = float(pay_a.get("tp1_price", pay_a.get("tp", 0)) or 0)
                                        tp2_lvl = float(pay_a.get("tp2_price", 0) or 0)

                                        if val_order_b and isinstance(val_order_b, dict) and val_order_b.get('id'):
                                            oid_b = str(val_order_b.get('id'))
                                            if tp2_lvl <= 0 and isinstance(pay_b, dict):
                                                tp2_lvl = float(pay_b.get("tp", pay_b.get("tp1_price", 0)) or 0)

                                        if oid_b:
                                            print(f"🧾 Stored OKX IDs: A={oid} B={oid_b}")
                                            db.execute(
                                                text(
                                                    """
                                                    UPDATE signal_performance
                                                    SET okx_order_id = :oid,
                                                        okx_order_id_b = :oid_b,
                                                        entry_price = :entry,
                                                        sl_price = :sl,
                                                        tp1_price = :tp1,
                                                        tp2_price = :tp2
                                                    WHERE signal_id = :id
                                                    """
                                                ),
                                                {
                                                    "oid": oid,
                                                    "oid_b": oid_b,
                                                    "entry": entry_lvl,
                                                    "sl": sl_lvl,
                                                    "tp1": tp1_lvl,
                                                    "tp2": tp2_lvl,
                                                    "id": bs.id,
                                                }
                                            )
                                        else:
                                            db.execute(
                                                text(
                                                    """
                                                    UPDATE signal_performance
                                                    SET okx_order_id = :oid,
                                                        okx_order_id_b = NULL,
                                                        entry_price = :entry,
                                                        sl_price = :sl,
                                                        tp1_price = :tp1,
                                                        tp2_price = :tp2
                                                    WHERE signal_id = :id
                                                    """
                                                ),
                                                {
                                                    "oid": oid,
                                                    "entry": entry_lvl,
                                                    "sl": sl_lvl,
                                                    "tp1": tp1_lvl,
                                                    "tp2": tp2_lvl,
                                                    "id": bs.id,
                                                }
                                            )

                                        db.commit()
                                    except Exception as e_db:
                                        print(f"⚠️ DB Update Error (IDs): {e_db}")

                                    risk_engine.register_trade(asset.symbol)
                                else:
                                    print(f"❌ Error crítico DAY_MODE: Respuesta inválida de OKX {resp}")
                                    execution_type_final = "DAY_MODE_BLOCKED"
                                    block_reason_ref = f"Invalid OKX response: {resp}"
                                    execution_meta_ref = {
                                        "reason_code": "INVALID_OKX_RESPONSE",
                                        "block_class": "HARD",
                                        "okx_error_class": "INVALID_OKX_RESPONSE",
                                        "okx_retryable": False,
                                        "rollout_stage": ROLLOUT_STAGE,
                                        "rollout_lane": "DAY_MODE",
                                        "rollout_allowed": True,
                                        "rollout_health_allowed": True,
                                    }

                            except Exception as e_day:
                                print(f"❌ Error crítico DAY_MODE (Exception): {e_day}")
                                execution_type_final = "DAY_MODE_BLOCKED"
                                block_reason_ref = f"Execution Exception: {e_day}"
                                execution_meta_ref = {
                                    "reason_code": "EXECUTION_EXCEPTION",
                                    "block_class": "HARD",
                                    "okx_error_class": "EXECUTION_EXCEPTION",
                                    "okx_retryable": False,
                                    "rollout_stage": ROLLOUT_STAGE,
                                    "rollout_lane": "DAY_MODE",
                                    "rollout_allowed": True,
                                    "rollout_health_allowed": True,
                                }
        
        else:
             # Case: Bot OFF or Asset Inactive
             if not okx_bot:
                 execution_type_final = "SIGNAL_ONLY_BOT_OFF"
                 block_reason_ref = "Bot OFF: cliente OKX no disponible"
                 execution_meta_ref = {
                     "block_class": "INFO",
                     "reason_code": "BOT_OFF",
                     "safety_action": "NO_EXECUTION",
                 }
             elif not asset.is_trading_active:
                 execution_type_final = "SIGNAL_ONLY_ASSET_OFF"
                 block_reason_ref = "Asset OFF: ejecución desactivada para este símbolo"
                 execution_meta_ref = {
                     "block_class": "INFO",
                     "reason_code": "ASSET_TRADING_INACTIVE",
                     "safety_action": "NO_EXECUTION",
                 }
             else:
                 execution_type_final = "SIGNAL_ONLY_SKIPPED"
                 block_reason_ref = "Execution skipped by routing"
                 execution_meta_ref = {
                     "block_class": "INFO",
                     "reason_code": "EXECUTION_SKIPPED",
                     "safety_action": "NO_EXECUTION",
                 }
             print(f"⏸️ Execution Skipped for {asset.symbol} ({execution_type_final})")

        # ----------------------------------------------------
        # 💾 PERSISTENCE & LOGGING (ALWAYS RUNS)
        # ----------------------------------------------------
        
        # Fallback defensivo: evitar que queden señales en PENDING.
        if execution_type_final == "PENDING":
            execution_type_final = "SIGNAL_ONLY_UNROUTED"
            if not block_reason_ref:
                block_reason_ref = "Signal registrada sin ruta de ejecución final"
            if not execution_meta_ref:
                execution_meta_ref = {
                    "block_class": "INFO",
                    "reason_code": "UNROUTED_SIGNAL",
                    "safety_action": "NO_EXECUTION",
                }

        # 1. Update DB (Metadata)
        persist_execution_metadata(
            bs, 
            db, 
            execution_type=execution_type_final, 
            day_result=day_result_ref, 
            block_reason=block_reason_ref,
            executed_live=executed_flag,
            execution_meta=execution_meta_ref,
        )

        # 2. Write JSONL (SSOT)
        append_signal_jsonl_from_bs(bs, asset.symbol)

        # 2.1 F0: métricas de latencia / bloqueo (diagnóstico operativo)
        try:
            final_meta = json.loads(bs.reason_text) if bs.reason_text else {}
            candle_ref_ts = last_real_ts if "last_real_ts" in locals() else last_ts
            decision_lag_sec = max(
                0.0,
                (datetime.utcnow() - candle_ref_ts).total_seconds(),
            )
            _append_execution_latency(
                {
                    "ts": datetime.utcnow().isoformat(),
                    "signal_id": bs.id,
                    "symbol": asset.symbol,
                    "signal": bs.signal,
                    "execution_type": execution_type_final,
                    "executed_live": bool(executed_flag),
                    "candle_ts": candle_ref_ts.isoformat() if hasattr(candle_ref_ts, "isoformat") else str(candle_ref_ts),
                    "decision_lag_sec": round(decision_lag_sec, 3),
                    "confidence": round(float(bs.confidence or 0.0), 4),
                    "origin": final_meta.get("origin"),
                    "block_reason": final_meta.get("block_reason"),
                    "block_class": final_meta.get("block_class"),
                    "reason_code": final_meta.get("reason_code"),
                }
            )
            if "BLOCKED" in str(execution_type_final) or str(execution_type_final).startswith("SIGNAL_ONLY_"):
                _append_block_decision(
                    {
                        "ts": datetime.utcnow().isoformat(),
                        "signal_id": bs.id,
                        "symbol": asset.symbol,
                        "signal": bs.signal,
                        "execution_type": execution_type_final,
                        "block_reason": final_meta.get("block_reason"),
                        "block_class": final_meta.get("block_class", "HARD"),
                        "reason_code": final_meta.get("reason_code"),
                        "rollout_stage": ROLLOUT_STAGE,
                    }
                )
        except Exception:
            pass

        # 3. F4 ALPHA Scorecard
        try:
            final_meta = json.loads(bs.reason_text) if bs.reason_text else {}
            origin = str(final_meta.get("origin", "")).upper()
            if origin.startswith("ALPHA"):
                op = {}
                if isinstance(day_result_ref, dict):
                    op = day_result_ref.get("order_plan") or day_result_ref.get("order_data") or {}
                op_meta = op.get("meta", {}) if isinstance(op, dict) else {}
                _append_alpha_scorecard(
                    {
                        "ts": datetime.utcnow().isoformat(),
                        "signal_id": bs.id,
                        "symbol": asset.symbol,
                        "origin": final_meta.get("origin"),
                        "signal": bs.signal,
                        "confidence": round(float(bs.confidence or 0.0), 4),
                        "execution_type": execution_type_final,
                        "executed_live": bool(executed_flag),
                        "block_reason": block_reason_ref,
                        "okx_error_class": final_meta.get("okx_error_class"),
                        "okx_error_code": final_meta.get("okx_error_code"),
                        "threshold_hit": final_meta.get("threshold_hit"),
                        "adx_15m": op.get("adx_15m"),
                        "adx_regime": op.get("adx_regime"),
                        "tp_mode": op.get("effective_tp_mode"),
                        "alpha_reason": op_meta.get("reason"),
                        "score_total": final_meta.get("score_total"),
                        "rollout_stage": ROLLOUT_STAGE,
                    }
                )
        except Exception:
            pass

# ===================================================================
# 🔄 STOP AND REVERSE (CONTRARY POSITION CLOSURE)
# ===================================================================
def _close_contrary_position_if_active(db, asset_symbol: str, incoming_signal: str, okx_bot_client):
    """
    Checks if there's an active contrary position in the local DB.
    If so, closes it via OKX API and marks it as REVERSAL_EXIT.
    """
    if not okx_bot_client: return
    
    # 1. Determine contrary direction
    target_side = "long" if incoming_signal in ["ENTRY_LONG", "BUY"] else "short"
    contrary_side_type = "ENTRY_SHORT" if target_side == "long" else "ENTRY_LONG"
    
    try:
        # 2. Query DB first to save rate limits
        active_contrary = db.query(SignalPerformance).filter(
            SignalPerformance.symbol == asset_symbol,
            SignalPerformance.status == "ACTIVE",
            SignalPerformance.signal_type == contrary_side_type
        ).first()
        
        if active_contrary:
            import time
            from datetime import datetime
            print(f"🔄 SAR DETECTED: Closing contrary {contrary_side_type} position for {asset_symbol} via Market order.")
            pos_side_okx = "short" if contrary_side_type == "ENTRY_SHORT" else "long"
            
            # 3. Get exact Margin Mode from OKX to execute close correctly
            okx_positions = okx_bot_client.get_open_positions()
            target_pos = next((p for p in okx_positions if p["symbol"] == asset_symbol and p["side"] == pos_side_okx), None)
            
            if target_pos:
                try:
                    okx_bot_client.close_position(asset_symbol, target_pos["mgnMode"], pos_side_okx)
                    print(f"✅ Executed Market Close for contrary OKX position {asset_symbol} ({pos_side_okx})")
                    time.sleep(1.5) # Allow OKX balance/equity math to settle before opening new one
                except Exception as e:
                    print(f"⚠️ Error closing contrary position: {e}")
            else:
                 print(f"ℹ️ Contrary DB position active, but no OKX position matched. Proceeding to update local state.")
                 
            # 4. Clear DB State
            active_contrary.status = "CLOSED"
            active_contrary.outcome = "REVERSAL_EXIT"
            active_contrary.closed_at = datetime.utcnow()
            db.commit()
    except Exception as e:
        print(f"⚠️ Error in _close_contrary_position_if_active: {e}")

# ===================================================================
# 🛡️ TREND GUARD (PANIC CLOSE)
# ===================================================================
MORNING_SHIELD_TRACKER = {}

def check_morning_shield(db, asset, positions_by_symbol: dict | None = None):
    """
    Morning Shield: Autoajusta salidas en madrugada (03:00 a 09:30 UTC).
    Phase 1: Salida Estructural si UPL > $5 y revierte SuperTrend M5
    Phase 2: Salida Trailing si UPL > $30 y cae 20%
    """
    if not DynamicSettings.get_morning_shield_enabled():
        return

    # Comprobar horario (03:00 - 09:30 UTC)
    now_utc = datetime.utcnow()
    time_float = now_utc.hour + (now_utc.minute / 60.0)
    if not (3.0 <= time_float <= 9.5):
        return

    min_profit_p1 = float(os.getenv("SHIELD_MIN_PROFIT_USD", "5.0"))
    min_profit_p2 = float(os.getenv("SHIELD_PHASE2_PROFIT_USD", "30.0"))
    drop_pct_p2 = float(os.getenv("SHIELD_TRAILING_DROP_PCT", "0.20"))

    if not okx_bot: return

    my_pos = None
    if isinstance(positions_by_symbol, dict):
        my_pos = positions_by_symbol.get(asset.symbol)
    if not my_pos:
        return

    upl = float(my_pos.get("upl", 0))
    if upl <= 0: return

    track_key = f"{asset.symbol}_{my_pos['side']}"
    max_upl = max(MORNING_SHIELD_TRACKER.get(track_key, 0), upl)
    MORNING_SHIELD_TRACKER[track_key] = max_upl

    side = my_pos["side"]
    
    if max_upl >= min_profit_p2:
        drawdown = max_upl - upl
        max_drawdown = max_upl * drop_pct_p2
        if drawdown >= max_drawdown:
            print(f"🛡️ MORNING SHIELD (Phase 2): Closing {side} {asset.symbol}. UPL dropped from {max_upl:.2f} to {upl:.2f}")
            okx_bot.close_position(asset.symbol, my_pos["mgnMode"], side)
            MORNING_SHIELD_TRACKER.pop(track_key, None)
            return

    if max_upl >= min_profit_p1:
        from collections import namedtuple
        LiteCandle = namedtuple('LiteCandle', ['timestamp', 'open', 'high', 'low', 'close', 'volume'])
        rows_raw = db.query(
            PriceMinute.timestamp, PriceMinute.open, PriceMinute.high, PriceMinute.low, PriceMinute.close, PriceMinute.volume
        ).filter(PriceMinute.asset_id == asset.id).order_by(PriceMinute.timestamp.desc()).limit(1500).all()
        rows = filter_closed_1m_candles([LiteCandle(*r) for r in rows_raw])
        closes_5m, highs_5m, lows_5m, _ = resample_to_5m_ohlc(rows)
        if not closes_5m or len(closes_5m) < 40: return

        st_series, _, dir_series = calculate_supertrend(highs_5m, lows_5m, closes_5m, 10, 3.0)
        if not st_series or len(dir_series) == 0: return

        current_st_dir = dir_series[-1]

        should_close = False
        if side == "long" and current_st_dir == -1:
            should_close = True
        elif side == "short" and current_st_dir == 1:
            should_close = True

        if should_close:
            print(f"🛡️ MORNING SHIELD (Phase 1): Structural Reversal close {side} {asset.symbol} at UPL {upl:.2f}")
            okx_bot.close_position(asset.symbol, my_pos["mgnMode"], side)
            MORNING_SHIELD_TRACKER.pop(track_key, None)
            return


# ===================================================================
def check_early_structure_exit(db, asset, positions_by_symbol: dict):
    """
    Fase 1 (2026-07-06) — Exit temprano en M1: detecta ruptura de estructura
    de 1 minuto con volumen en contra de la posición abierta, sin esperar la
    confirmación de 2 velas de 5m que usa check_trend_guard (que sigue
    existiendo intacto como red de seguridad de fondo).

    Shadow-first: siempre evalúa y loguea a logs/early_exit_shadow.jsonl.
    Solo cierra la posición de verdad si EARLY_EXIT_M1_LIVE=True y el símbolo
    está en EARLY_EXIT_M1_LIVE_SYMBOLS (mismo patrón que ALLOW_SUB80_EXECUTION
    / ALLOW_SUB80_SYMBOLS).
    """
    if not EARLY_EXIT_M1_ENABLED or not okx_bot:
        return

    my_pos = positions_by_symbol.get(asset.symbol)
    if not my_pos:
        return

    side = my_pos["side"]  # long / short
    target_type = "ENTRY_LONG" if side == "long" else "ENTRY_SHORT"

    perf = (
        db.query(SignalPerformance)
        .filter(SignalPerformance.symbol == asset.symbol)
        .filter(SignalPerformance.status == "ACTIVE")
        .filter(SignalPerformance.signal_type == target_type)
        .filter(SignalPerformance.okx_order_id != None)
        .order_by(SignalPerformance.entry_time.desc())
        .first()
    )
    if not perf or not perf.entry_price:
        return

    # Cooldown anti-spam: no re-evaluar/re-loguear en cada tick de ~60s mientras
    # la condición se mantenga.
    track_key = f"{asset.symbol}_{side}"
    last_trigger = EARLY_EXIT_LAST_TRIGGER.get(track_key)
    if last_trigger and (datetime.utcnow() - last_trigger) < timedelta(minutes=EARLY_EXIT_M1_COOLDOWN_MINUTES):
        return

    # Velas M1 crudas (mismo patrón de fetch que check_trend_guard).
    from collections import namedtuple
    LiteCandle = namedtuple('LiteCandle', ['timestamp', 'open', 'high', 'low', 'close', 'volume'])
    rows_raw = (
        db.query(PriceMinute.timestamp, PriceMinute.open, PriceMinute.high, PriceMinute.low, PriceMinute.close, PriceMinute.volume)
        .filter(PriceMinute.asset_id == asset.id)
        .order_by(PriceMinute.timestamp.desc())
        .limit(max(EARLY_EXIT_M1_LOOKBACK + 10, 60))
        .all()
    )
    rows = filter_closed_1m_candles([LiteCandle(*r) for r in rows_raw])
    if len(rows) < EARLY_EXIT_M1_LOOKBACK + 3:
        return

    closes = [r.close for r in rows]
    highs = [r.high for r in rows]
    lows = [r.low for r in rows]
    volumes = [r.volume or 0.0 for r in rows]
    current_price = closes[-1]

    # Solo considerar exit temprano si la posición ya está adversa más allá de
    # un piso de ruido (evita disparar cerca de la entrada).
    if side == "long":
        adverse_pct = (perf.entry_price - current_price) / perf.entry_price
    else:
        adverse_pct = (current_price - perf.entry_price) / perf.entry_price
    if adverse_pct < EARLY_EXIT_M1_MIN_ADVERSE_PCT:
        return

    # Reutiliza analyze_structure_institutional (ya usado en lógica de entrada)
    # sobre velas M1 — mismo umbral de displacement compartido (CONFIG).
    structure = analyze_structure_institutional(highs, lows, closes)
    if not structure:
        return

    # RVOL de la vela gatillo (mismo cálculo inline que day_mode/filters.py).
    vol_now = volumes[-1]
    vol_window = volumes[-21:-1] if len(volumes) >= 21 else volumes[:-1]
    vol_sma = (sum(vol_window) / len(vol_window)) if vol_window else 1.0
    if vol_sma == 0:
        vol_sma = 1.0
    rvol = vol_now / vol_sma

    is_break_against_position = (
        (side == "long" and structure["is_bos_down"]) or
        (side == "short" and structure["is_bos_up"])
    )
    volume_confirms = rvol >= EARLY_EXIT_M1_RVOL_MIN
    would_trigger = is_break_against_position and volume_confirms
    live_allowed = EARLY_EXIT_M1_LIVE and asset.symbol in EARLY_EXIT_M1_LIVE_SYMBOLS

    _append_early_exit_shadow({
        "ts": datetime.utcnow().isoformat(),
        "symbol": asset.symbol,
        "side": side,
        "entry_price": perf.entry_price,
        "current_price": current_price,
        "adverse_pct": round(adverse_pct, 5),
        "is_displacement": structure["is_displacement"],
        "is_bos_against": is_break_against_position,
        "rvol": round(rvol, 3),
        "rvol_min": EARLY_EXIT_M1_RVOL_MIN,
        "would_trigger": would_trigger,
        "live_enabled": live_allowed,
    })

    if not would_trigger:
        return

    EARLY_EXIT_LAST_TRIGGER[track_key] = datetime.utcnow()

    if not live_allowed:
        print(f"👁️ [SHADOW] Early Exit M1 hubiera cerrado {asset.symbol} {side} (rvol={rvol:.2f})")
        return

    print(f"🚨 EARLY EXIT M1 TRIGGERED for {asset.symbol}. CLOSING {side.upper()}...")
    okx_bot.close_position(asset.symbol, my_pos["mgnMode"], side)

    perf.status = "CLOSED"
    perf.outcome = "EARLY_EXIT_TP" if (
        (side == "long" and current_price > perf.entry_price) or
        (side == "short" and current_price < perf.entry_price)
    ) else "EARLY_EXIT_SL"
    perf.closed_at = datetime.utcnow()
    perf.current_price = current_price
    db.commit()
    print(f"✅ Performance updated: {asset.symbol} marked as {perf.outcome} (Early Exit M1).")


# ===================================================================
def check_trend_guard(db, asset, positions_by_symbol: dict | None = None):
    """
    Verifica si la tendencia (5m EMA) se ha revertido CONTRA una posición abierta.
    Si detecta conflicto (ej: Tenemos Short pero precio > EMA200 5m), CIERRA la posición.
    """
    if not okx_bot: return
    # DEBUG: Guard Check Entry
    print(f"🛡️ Guard check: {asset.symbol}")

    # 1) Obtener posición abierta primero para evitar escaneo costoso innecesario.
    my_pos = None
    if isinstance(positions_by_symbol, dict):
        my_pos = positions_by_symbol.get(asset.symbol)
    else:
        positions = okx_bot.get_open_positions() # Returns list of dicts {symbol, side, size...}
        my_pos = next((p for p in positions if p["symbol"] == asset.symbol), None)

    if not my_pos:
        return

    # 2) Obtener Data 5m (solo si hay posición abierta).
    from collections import namedtuple
    LiteCandle = namedtuple('LiteCandle', ['timestamp', 'open', 'high', 'low', 'close', 'volume'])
    rows_raw = (
        db.query(PriceMinute.timestamp, PriceMinute.open, PriceMinute.high, PriceMinute.low, PriceMinute.close, PriceMinute.volume)
        .filter(PriceMinute.asset_id == asset.id)
        .order_by(PriceMinute.timestamp.desc())
        .limit(CONFIG["fetch_limit"]) 
        .all()
    )
    rows = filter_closed_1m_candles([LiteCandle(*r) for r in rows_raw])
    
    if len(rows) < 3000: return # Need history for accurate EMA
    
    # Resample 5m
    closes_5m, _, _, _ = resample_to_5m_ohlc(rows)
    if not closes_5m or len(closes_5m) < 202: return

    # Calc EMA 200 5m
    ema200_series = calculate_ema(closes_5m, 200)
    if not ema200_series or ema200_series[-1] is None: return
    ema200 = ema200_series[-1]
    current_price  = closes_5m[-1]
    prev_price     = closes_5m[-2]  # Vela anterior confirmada

    # 3. Check Conflict — requiere 2 velas confirmadas + penetración mínima del 0.15%
    side = my_pos["side"]  # long / short
    violation = False

    MIN_PENETRATION_PCT = 0.0015  # 0.15% mínimo de penetración real

    if side == "short":
        # Precio sobre EMA200: ambas velas deben estar sobre EMA200 con penetración mínima
        pen_current = (current_price - ema200) / ema200
        pen_prev    = (prev_price    - ema200) / ema200
        if pen_current >= MIN_PENETRATION_PCT and pen_prev >= MIN_PENETRATION_PCT:
            print(f"🛡️ GUARD: SHORT confirmado! Price({current_price:.4f}) > EMA200({ema200:.4f}) "
                  f"| Penetración: {pen_current*100:.2f}% (prev {pen_prev*100:.2f}%) — 2/2 velas")
            violation = True
        elif pen_current > 0:
            print(f"🛡️ GUARD: SHORT precio sobre EMA200 — esperando confirmación 2da vela "
                  f"(pen_current={pen_current*100:.2f}%, pen_prev={pen_prev*100:.2f}%)")

    if side == "long":
        # Precio bajo EMA200: ambas velas deben estar bajo EMA200 con penetración mínima
        pen_current = (ema200 - current_price) / ema200
        pen_prev    = (ema200 - prev_price)    / ema200
        if pen_current >= MIN_PENETRATION_PCT and pen_prev >= MIN_PENETRATION_PCT:
            print(f"🛡️ GUARD: LONG confirmado! Price({current_price:.4f}) < EMA200({ema200:.4f}) "
                  f"| Penetración: {pen_current*100:.2f}% (prev {pen_prev*100:.2f}%) — 2/2 velas")
            violation = True
        elif pen_current > 0:
            print(f"🛡️ GUARD: LONG precio bajo EMA200 — esperando confirmación 2da vela "
                  f"(pen_current={pen_current*100:.2f}%, pen_prev={pen_prev*100:.2f}%)")

    if violation:
        print(f"🚨 TREND GUARD TRIGGERED for {asset.symbol}. CLOSING {side.upper()}...")
        
        # 1. Close Position on OKX
        okx_bot.close_position(asset.symbol, my_pos["mgnMode"], side)

        # 2. Register EXIT Signal for Visibility
        exit_signal_type = "EXIT_LONG_GUARD" if side == "long" else "EXIT_SHORT_GUARD"
        
        reason_data = {
            "reason": "Trend Reversal",
            "trigger": "Price vs EMA200 (5m)",
            "description": f"Price {current_price} crossed EMA200 {ema200:.2f} against {side.upper()} position.",
            "price": current_price,
            "ema200": round(ema200, 2),
            "timestamp": datetime.utcnow().isoformat()
        }
        
        def json_serial_local(obj):
            if isinstance(obj, (datetime, date)): return obj.isoformat()
            raise TypeError (f"Type {type(obj)} not serializable")

        bs = BotSignal(
            asset_id=asset.id,
            timestamp=datetime.utcnow(),
            signal=exit_signal_type,
            confidence=1.0, # Forced exit
            reason_text=json.dumps(reason_data, default=json_serial_local)
        )
        db.add(bs)
        db.commit()

        # 3. Update Performance History (Mark as CLOSED with TREND_GUARD outcome)
        target_type = "ENTRY_LONG" if side == "long" else "ENTRY_SHORT"
        
        last_perf = (
            db.query(SignalPerformance)
            .filter(SignalPerformance.symbol == asset.symbol)
            .filter(SignalPerformance.status == "ACTIVE")
            .filter(SignalPerformance.signal_type == target_type)
            .order_by(SignalPerformance.entry_time.desc())
            .first()
        )
        
        if last_perf:
            last_perf.status = "CLOSED"
            
            # Determinar si el corte de emergencia fue en ganancia o pérdida
            if last_perf.entry_price:
                if (target_type == "ENTRY_LONG" and current_price > last_perf.entry_price) or \
                   (target_type == "ENTRY_SHORT" and current_price < last_perf.entry_price):
                    last_perf.outcome = "TREND_GUARD_TP"
                else:
                    last_perf.outcome = "TREND_GUARD_SL"
            else:
                last_perf.outcome = "TREND_GUARD"
                
            last_perf.closed_at = datetime.utcnow()
            last_perf.current_price = current_price
            db.commit()
            print(f"✅ Performance updated: {asset.symbol} marked as {last_perf.outcome}.")
        else:
             print(f"⚠️ Could not find active Performance record for {asset.symbol} {side} to close.")

from sqlalchemy import func

def check_breakeven_stops(db, asset, positions_by_symbol: dict):
    """
    Gestión de Breakouts: Mueve el SL a Breakeven tras alcanzar el TP1
    o cuando el MFE alcanza 1x la distancia original del SL.
    Aplica a TODOS los trades activos (split y no-split).
    """
    if not okx_bot: return

    my_pos = positions_by_symbol.get(asset.symbol)
    if not my_pos: return

    side = my_pos["side"] # long / short
    target_type = "ENTRY_LONG" if side == "long" else "ENTRY_SHORT"

    # Buscar performance activa — sin filtro de split para cubrir TODOS los trades
    perf = (
        db.query(SignalPerformance)
        .filter(SignalPerformance.symbol == asset.symbol)
        .filter(SignalPerformance.status == "ACTIVE")
        .filter(SignalPerformance.signal_type == target_type)
        .filter(SignalPerformance.okx_order_id != None)
        .order_by(SignalPerformance.entry_time.desc())
        .first()
    )

    if not perf or not perf.tp1_price or not perf.entry_price:
        return

    # Evitar spam: si el SL ya se ajusto al BE en DB, no iterar mas.
    if abs(perf.sl_price - perf.entry_price) < (perf.entry_price * 0.0001):
        return

    # Verificar precio maximo/minimo desde la entrada
    agg = db.query(func.max(PriceMinute.high).label('max_h'), func.min(PriceMinute.low).label('min_l')).filter(
        PriceMinute.asset_id == asset.id,
        PriceMinute.timestamp >= perf.entry_time
    ).first()

    if not agg or agg.max_h is None: return

    # Calcular distancia original del SL
    original_sl_dist = abs(perf.entry_price - perf.sl_price)

    # Criterio 1: TP1 alcanzado
    tp1_hit = False
    if side == "long" and agg.max_h >= perf.tp1_price:
        tp1_hit = True
    elif side == "short" and agg.min_l <= perf.tp1_price:
        tp1_hit = True

    # Criterio 2: MFE >= 1x distancia SL (breakeven anticipado)
    mfe_trigger = False
    if side == "long":
        mfe = agg.max_h - perf.entry_price
        if mfe >= original_sl_dist:
            mfe_trigger = True
    else:
        mfe = perf.entry_price - agg.min_l
        if mfe >= original_sl_dist:
            mfe_trigger = True

    # Criterio 3 (Fase 1, shadow-first): ADX 15m se invierte fuertemente en contra.
    adx_reversal_trigger = False
    if BE_ADX_REVERSAL_ENABLED:
        from collections import namedtuple
        LiteCandle15 = namedtuple('LiteCandle15', ['timestamp', 'open', 'high', 'low', 'close', 'volume'])
        rows_raw_15 = (
            db.query(PriceMinute.timestamp, PriceMinute.open, PriceMinute.high, PriceMinute.low, PriceMinute.close, PriceMinute.volume)
            .filter(PriceMinute.asset_id == asset.id)
            .order_by(PriceMinute.timestamp.desc())
            .limit(3000)
            .all()
        )
        rows_15 = filter_closed_1m_candles([LiteCandle15(*r) for r in rows_raw_15])
        c15, o15, h15, l15 = resample_to_15m_ohlc(rows_15)
        adx15, plus_di15, minus_di15 = calculate_adx_with_di(h15, l15, c15, 14)
        if adx15 and plus_di15 and minus_di15:
            adx_val = adx15[-1]
            di_diff = plus_di15[-1] - minus_di15[-1]
            if side == "long" and adx_val >= BE_ADX_REVERSAL_MIN_ADX and di_diff <= -BE_ADX_REVERSAL_DI_MARGIN:
                adx_reversal_trigger = True
            elif side == "short" and adx_val >= BE_ADX_REVERSAL_MIN_ADX and di_diff >= BE_ADX_REVERSAL_DI_MARGIN:
                adx_reversal_trigger = True

            live_adx_allowed = BE_ADX_REVERSAL_LIVE and asset.symbol in BE_ADX_REVERSAL_LIVE_SYMBOLS
            _append_be_adx_shadow({
                "ts": datetime.utcnow().isoformat(),
                "symbol": asset.symbol,
                "side": side,
                "adx_15m": round(adx_val, 2),
                "plus_di_15m": round(plus_di15[-1], 2),
                "minus_di_15m": round(minus_di15[-1], 2),
                "would_trigger_be": adx_reversal_trigger,
                "live_enabled": live_adx_allowed and adx_reversal_trigger,
            })

    live_adx_trigger = (
        adx_reversal_trigger
        and BE_ADX_REVERSAL_LIVE
        and asset.symbol in BE_ADX_REVERSAL_LIVE_SYMBOLS
    )

    if tp1_hit or mfe_trigger or live_adx_trigger:
        if tp1_hit:
            trigger_reason = "TP1"
        elif mfe_trigger:
            trigger_reason = "MFE >= 1x SL"
        else:
            trigger_reason = "ADX 15m Reversal"
        print(f"🎯 Breakeven activado para {asset.symbol} ({side}) por {trigger_reason}. Moviendo SL a {perf.entry_price}...")
        success = okx_bot.move_sl_to_breakeven(asset.symbol, side, perf.entry_price)
        if success:
            perf.sl_price = perf.entry_price # Marcar como actualizado
            db.commit()


def check_trailing_stop(db, asset, positions_by_symbol: dict):
    """
    Trailing SL dinámico post-TP1.
    
    Se activa SÓLO cuando el SL ya fue movido a Breakeven (check_breakeven_stops ya corrió).
    Detecta si el precio actual se alejó suficientemente del SL actual (>= 1x ATR)
    y si es así sube el SL 0.5x ATR por debajo del precio actual para seguir el movimiento.
    
    Esto captura la corrida hacia TP2 sin arriesgar las ganancias del TP1.
    """
    if not okx_bot: return

    my_pos = positions_by_symbol.get(asset.symbol)
    if not my_pos: return

    side = my_pos["side"]  # long / short
    target_type = "ENTRY_LONG" if side == "long" else "ENTRY_SHORT"

    # Buscar posicion activa — sin filtro de split para cubrir TODOS los trades
    perf = (
        db.query(SignalPerformance)
        .filter(SignalPerformance.symbol == asset.symbol)
        .filter(SignalPerformance.status == "ACTIVE")
        .filter(SignalPerformance.signal_type == target_type)
        .filter(SignalPerformance.okx_order_id != None)
        .order_by(SignalPerformance.entry_time.desc())
        .first()
    )

    if not perf or not perf.entry_price or not perf.sl_price or not perf.tp1_price:
        return

    # Solo activar si el SL está en Breakeven (ya pasó por check_breakeven_stops)
    sl_is_at_be = abs(perf.sl_price - perf.entry_price) < (perf.entry_price * 0.0005)
    if not sl_is_at_be:
        return

    # Obtener precio actual de la posición
    current_price = float(my_pos.get("mark_price") or my_pos.get("last_price") or 0.0)
    if current_price <= 0:
        return

    # Calcular ATR actual (últimas 14 velas de 5m)
    recent_candles = (
        db.query(PriceMinute)
        .filter(PriceMinute.asset_id == asset.id)
        .order_by(PriceMinute.timestamp.desc())
        .limit(20)
        .all()
    )
    if len(recent_candles) < 5:
        return

    tr_values = [
        max(float(c.high) - float(c.low),
            abs(float(c.high) - float(recent_candles[i + 1].close if i + 1 < len(recent_candles) else c.close)),
            abs(float(c.low) - float(recent_candles[i + 1].close if i + 1 < len(recent_candles) else c.close)))
        for i, c in enumerate(recent_candles[:14])
    ]
    atr = sum(tr_values) / len(tr_values) if tr_values else 0.0
    if atr <= 0:
        return

    trail_step = float(atr) * 0.5   # Move SL every 0.5 ATR of price advance
    trail_gap  = float(atr) * 1.0   # Minimum distance from current price to SL

    current_sl = float(perf.sl_price)

    # For LONG: price must be above SL by at least trail_gap before we move
    if side == "long":
        new_sl_candidate = current_price - trail_gap
        if new_sl_candidate <= current_sl + trail_step:
            return  # Price hasn't moved enough to justify a move
        new_sl = new_sl_candidate
    else:  # SHORT
        new_sl_candidate = current_price + trail_gap
        if new_sl_candidate >= current_sl - trail_step:
            return
        new_sl = new_sl_candidate

    print(f"📈 TrailingStop {asset.symbol} ({side}): Price={current_price:.4f} | "
          f"Current SL={current_sl:.4f} → New SL={new_sl:.4f} | ATR={atr:.4f}")

    success = okx_bot.move_sl_to_breakeven(asset.symbol, side, new_sl)
    if success:
        perf.sl_price = new_sl
        db.commit()
        print(f"✅ Trailing SL actualizado para {asset.symbol}: {current_sl:.4f} → {new_sl:.4f}")


def run():
    mode = CONFIG.get("trading_mode", "FUTURES")
    print("🤖 BOT v27.8.0 INSTITUTIONAL TRENDLINES (FUTURES)")
    
    # 🔍 Detectar Modo de Ejecución (Para Debugging)
    import sys
    is_module = "__main__.py" not in sys.argv[0] and "worker_bot" in sys.modules
    boot_mode = "module (python -m worker.worker_bot)" if is_module else "script (legacy python worker/worker_bot.py)"
    # En realidad, si se ejecuta con -m, sys.argv[0] suele ser la ruta completa al archivo pero __package__ está seteado.
    if __package__ == "worker":
        boot_mode = "module (python -m worker.worker_bot)"
    else:
        boot_mode = "script (DEPRECATED: python worker/worker_bot.py)"
        
    print(f"   [BOOT_MODE={boot_mode}]")
    print("   [Engine: Momentum + Risk v27.7 + Body-Based Trendlines]")
    
    # --- STRATEGY ROUTER INIT ---
    from worker.strategies.strategy_router import StrategyRouter
    from worker.strategies.supertrend_mtf import SuperTrendMTFStrategy
    from worker.strategies.strategies_db import SessionStratLocal
    
    db_strat = SessionStratLocal()
    strat_router = StrategyRouter(db_main=SessionLocal(), db_strat=db_strat, okx_client=okx_bot, config=CONFIG)
    strat_router.register(SuperTrendMTFStrategy(config={
        "atr_length": 10,
        "multiplier": 3.0,
        "main_tf_bar": "4H",
        "confirm_tf1_bar": "1H",
        "confirm_tf2_bar": "15m",
        "use_confirm_tf1": True,
        "use_confirm_tf2": False,
        "risk": {"mode": "FIXED_MARGIN", "margin_usd": 50, "leverage": 5}
    }))
    # ----------------------------

    last_hb_time = 0
    last_guard_time = 0
    
    while True:
        # MODO LIVE: Ciclo de 5 segundos
        time.sleep(5)
        
        db = SessionLocal()
        try:
            # 1. Analyze Global Context (BTC Bias)
            if CONFIG.get("risk_engine_enabled", False):
                analyze_global_context(db)

            assets = db.query(Asset).filter(Asset.is_active == True).all()
            for asset in assets:
                try:
                    generate_signal_for_asset(db, asset)
                except Exception as e:
                    # import traceback
                    print(f"❌ Error en {asset.symbol}: {e}") # Reduce noise
                    
                # --- STRATEGY ROUTER EVALUATION ---
                try:
                    # Rate limiting is handled inside the strategy's evaluate method (once per 60s per symbol)
                    strat_router.evaluate_all(asset.symbol)
                except Exception as e:
                    print(f"❌ Error in StrategyRouter for {asset.symbol}: {e}")
                    
            db.commit()
            
            # --- MANTENIMIENTO: ZOMBIE HEALING & GUARDIA DE TENDENCIA (Cada 60s approx) ---
            if time.time() - last_guard_time > 60: 
                 print("🛡️ Ejecutando Trend Guard & Auto-Healing Scan...")
                 last_guard_time = time.time()
                 
                 # 1. AUTO-HEALING: Limpia señales ACTIVAS en DB sin respaldo en OKX real
                 try:
                     from sqlalchemy import text
                     db.execute(text("""
                         UPDATE signal_performance 
                         SET status = 'CLOSED', outcome = 'CLOSED_BY_OKX_SYNC', closed_at = datetime('now')
                         WHERE status = 'ACTIVE' 
                           AND is_paper_trade = 0 
                           AND entry_time <= datetime('now', '-12 hours')
                           AND symbol NOT IN (SELECT symbol FROM okx_active_positions)
                     """))
                     db.commit()
                 except Exception as e_heal:
                     print(f"⚠️ Error Auto-Healing zombies: {e_heal}")
                     db.rollback()

                 positions_map = {}
                 try:
                     if okx_bot:
                         open_positions = okx_bot.get_open_positions()
                         positions_map = {p.get("symbol"): p for p in open_positions if p.get("symbol")}
                 except Exception as e_pos:
                     print(f"⚠️ Error fetching positions for Guard Scan: {e_pos}")

                 if positions_map:
                     for asset in assets:
                         if asset.symbol not in positions_map:
                             continue
                         try:
                             check_morning_shield(db, asset, positions_by_symbol=positions_map)
                             check_early_structure_exit(db, asset, positions_by_symbol=positions_map)
                             check_trend_guard(db, asset, positions_by_symbol=positions_map)
                             check_breakeven_stops(db, asset, positions_by_symbol=positions_map)
                             check_trailing_stop(db, asset, positions_by_symbol=positions_map)
                         except Exception as e:
                             print(f"⚠️ Error Guard/BE for {asset.symbol}: {e}")

            # 💓 HEARTBEAT (Every 60s approx)
            if time.time() - last_hb_time > 60:
                try:
                     # Check/Create entry
                     status_entry = db.query(SystemStatus).filter(SystemStatus.service_name == "worker_bot").first()
                     if not status_entry:
                         status_entry = SystemStatus(service_name="worker_bot")
                         db.add(status_entry)
                     
                     status_entry.last_heartbeat = datetime.utcnow()
                     status_entry.status = "running"
                     status_entry.details = json.dumps({"active_assets": len(assets)})
                     db.commit()
                     last_hb_time = time.time()
                except Exception as hib_e:
                    print(f"⚠️ Heartbeat Error: {hib_e}")

        except Exception as e:
            print(f"🔥 Error Global: {e}")
            db.rollback()

        finally:
            db.close()

if __name__ == "__main__":
    run()
