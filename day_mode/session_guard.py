
from datetime import datetime
from sqlalchemy.orm import Session
from sqlalchemy import text
from backend.app.config import DAY_CONFIG

def _to_dt(value):
    if not value:
        return None
    if isinstance(value, datetime):
        return value
    try:
        return datetime.fromisoformat(str(value))
    except Exception:
        return None


def _effective_directional_window_hours(adx_15m: float, cfg: dict) -> float:
    base_h = float(cfg.get("directional_cooldown_hours", 6.0))
    mid_h = float(cfg.get("directional_cooldown_hours_mid", base_h))
    strong_h = float(cfg.get("directional_cooldown_hours_strong", mid_h))
    mid_th = float(cfg.get("directional_cooldown_adx_mid", 20.0))
    strong_th = float(cfg.get("directional_cooldown_adx_strong", 30.0))

    if adx_15m >= strong_th:
        return strong_h
    if adx_15m >= mid_th:
        return mid_h
    return base_h


def check_session_limits(
    db: Session,
    asset_id: int,
    symbol: str,
    side: str,
    adx_15m: float,
    cfg: dict | None = None,
) -> dict:
    """
    Verifica límites de sesión: Max Trades Diarios y Cooldown tras SL.
    Refinement B: Cooldown Direccional de 6h (salvo ADX > 30).
    
    Args:
        db: Sesión de BD.
        asset_id: ID del activo.
        symbol: Símbolo (ej. BTCUSDT).
        side: Dirección (ENTRY_LONG/ENTRY_SHORT).
        adx_15m: Fuerza de tendencia actual.
                  
    Returns:
        {"allowed": bool, "reason": str}
    """
    
    config = cfg if cfg else DAY_CONFIG

    # 1) Límite diario opcional
    enforce_day_cap = bool(config.get("enforce_max_trades_per_day", False))
    if enforce_day_cap:
        max_trades = int(config.get("max_trades_per_day", 8))
        scope = str(config.get("session_limit_scope", "symbol")).lower()
        if scope == "global":
            query_count = text(
                """
                SELECT COUNT(*) FROM signal_performance
                WHERE date(entry_time) = date('now')
                  AND execution_type = 'DAY_MODE'
                  AND (okx_order_id IS NOT NULL OR okx_order_id_b IS NOT NULL)
                """
            )
            params_count = {}
        else:
            query_count = text(
                """
                SELECT COUNT(*) FROM signal_performance
                WHERE date(entry_time) = date('now')
                  AND execution_type = 'DAY_MODE'
                  AND symbol = :symbol
                  AND (okx_order_id IS NOT NULL OR okx_order_id_b IS NOT NULL)
                """
            )
            params_count = {"symbol": symbol}

        today_trades = int(db.execute(query_count, params_count).scalar() or 0)
        if max_trades > 0 and today_trades >= max_trades:
            return {"allowed": False, "reason": f"Daily Limit Reached: {today_trades}/{max_trades}"}

    # 2) Cooldown tras SL (direccional por defecto)
    cooldown_enabled = bool(config.get("cooldown_on_sl_enabled", True))
    if cooldown_enabled:
        cooldown_min = float(config.get("cooldown_min", 15))
        strong_adx_th = float(config.get("cooldown_on_sl_skip_if_adx", 30.0))
        bypass_in_strong = bool(config.get("cooldown_on_sl_bypass_strong_adx", True))
        directional = bool(config.get("cooldown_on_sl_directional", True))

        if cooldown_min > 0 and not (bypass_in_strong and adx_15m >= strong_adx_th):
            if directional:
                query_last_sl = text(
                    """
                    SELECT closed_at
                    FROM signal_performance
                    WHERE outcome = 'SL_HIT'
                      AND symbol = :symbol
                      AND signal_type = :side
                      AND execution_type = 'DAY_MODE'
                      AND (okx_order_id IS NOT NULL OR okx_order_id_b IS NOT NULL)
                    ORDER BY closed_at DESC
                    LIMIT 1
                    """
                )
                params_sl = {"symbol": symbol, "side": side}
            else:
                query_last_sl = text(
                    """
                    SELECT closed_at
                    FROM signal_performance
                    WHERE outcome = 'SL_HIT'
                      AND symbol = :symbol
                      AND execution_type = 'DAY_MODE'
                      AND (okx_order_id IS NOT NULL OR okx_order_id_b IS NOT NULL)
                    ORDER BY closed_at DESC
                    LIMIT 1
                    """
                )
                params_sl = {"symbol": symbol}

            last_sl_time = _to_dt(db.execute(query_last_sl, params_sl).scalar())
            if last_sl_time:
                minutes_since = (datetime.utcnow() - last_sl_time).total_seconds() / 60.0
                if minutes_since < cooldown_min:
                    return {
                        "allowed": False,
                        "reason": f"Cooldown Active: {int(minutes_since)}m < {int(cooldown_min)}m since last SL",
                    }

    # 3) Anti-overtrading direccional adaptativo por régimen
    directional_enabled = bool(config.get("directional_cooldown_enabled", True))
    if directional_enabled:
        limit_hours = _effective_directional_window_hours(adx_15m, config)
        if limit_hours > 0:
            query_last_dir = text(
                """
                SELECT entry_time
                FROM signal_performance
                WHERE symbol = :symbol
                  AND signal_type = :side
                  AND execution_type = 'DAY_MODE'
                  AND (okx_order_id IS NOT NULL OR okx_order_id_b IS NOT NULL)
                ORDER BY entry_time DESC
                LIMIT 1
                """
            )
            last_dir_time = _to_dt(db.execute(query_last_dir, {"symbol": symbol, "side": side}).scalar())
            if last_dir_time:
                hours_since = (datetime.utcnow() - last_dir_time).total_seconds() / 3600.0
                if hours_since < limit_hours:
                    return {
                        "allowed": False,
                        "reason": f"Directional Limit: {hours_since:.1f}h < {limit_hours:.1f}h (ADX {adx_15m:.1f})",
                    }

    return {"allowed": True, "reason": "Session limits OK"}
