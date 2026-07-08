
from typing import Dict, Any, Optional
from backend.app.config import DAY_CONFIG

def build_limit_order(signal: str, trigger_candle: Dict[str, Any], cfg: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """
    Calcula el precio para una orden LIMIT en retroceso (pullback).
    
    Estrategia:
    - No entrar a mercado en la ruptura.
    - Esperar retroceso al 50% del cuerpo de la vela de impulso (trigger candle).
    - Agregar un buffer (bps) para asegurar llenado si el precio toca la zona.
    
    Args:
        signal (str): "ENTRY_LONG" o "ENTRY_SHORT"
        trigger_candle (Dict): Última vela cerrada (1m) que gatilló la señal.
        cfg (Dict, optional): Configuración inyectada (SSOT). Si None, usa DAY_CONFIG.
        
    Returns:
        Dict: Estructura de orden preparada para OKXWrapper (price, etc) o None si inválido.
    """
    # SSOT: Use injected config or fallback to default
    config = cfg if cfg else DAY_CONFIG
    
    # Calcular rango de vela
    high = trigger_candle['high']
    low = trigger_candle['low']
    # body_top = max(trigger_candle['open'], trigger_candle['close'])
    # body_bottom = min(trigger_candle['open'], trigger_candle['close'])
    
    # Usamos todo el rango high-low para definir el "impulso" en 1m
    range_val = high - low
    
    if range_val <= 0:
        return None # Vela inválida

    # Fix: Get bps from config with default fallback to avoid KeyError
    buffer_bps = config.get("limit_buffer_bps", 10)
    buffer_val = (trigger_candle['close'] * buffer_bps) / 10000

    # F2: entry híbrida configurable (retrace + límite máximo de distancia al close)
    retrace_ratio = float(config.get("entry_retrace_ratio", 0.50))
    max_entry_gap_pct = float(config.get("max_entry_gap_pct", 0.0020))

    limit_price = 0.0

    if signal == "ENTRY_LONG":
        # Estrategia: Entrar en el retroceso al 50% de la vela
        # Zona esperada: Low + 50% del rango
        retest_level = low + (range_val * retrace_ratio)
        
        # Limit Price = Retest Level + Buffer (Pagamos un poco más para asegurar fill)
        limit_price = retest_level + buffer_val
        
        # Safety: No poner limit por encima del cierre actual (sería market taker)
        if limit_price > trigger_candle['close']:
            limit_price = trigger_candle['close']

        # No dejar la entrada demasiado lejos en tendencias fuertes
        min_allowed = trigger_candle['close'] * (1 - max_entry_gap_pct)
        if limit_price < min_allowed:
            limit_price = min_allowed

    elif signal == "ENTRY_SHORT":
        # Estrategia: Entrar en el retroceso al 50% superior
        retest_level = high - (range_val * retrace_ratio)
        
        # Limit Price = Retest Level - Buffer
        limit_price = retest_level - buffer_val
        
        # Safety
        if limit_price < trigger_candle['close']:
            limit_price = trigger_candle['close']

        # No dejar la entrada demasiado lejos en tendencias fuertes
        max_allowed = trigger_candle['close'] * (1 + max_entry_gap_pct)
        if limit_price > max_allowed:
            limit_price = max_allowed
            
    else:
        return None

    return {
        "order_type": "limit",
        "price": limit_price,
        "reduce_only": False,
        # Timeout para cancelar si no se llena (ej. 15 mins)
        "cancel_after_min": config.get("cooldown_min", 15) 
    }
