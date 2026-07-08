from sqlalchemy.orm import Session
from backend.app.models import SignalPerformance

def check_active_impulse(db: Session, symbol: str) -> bool:
    """
    Verifica si ya existe un "Impulso Activo" (Trade abierto) para este símbolo.
    Regla: SOLO UN TRADE AL MISMO TIEMPO POR SÍMBOLO.
    """
    # Phase E: Strict Impulse Control
    # Ensure no active trade exists (Status 'ACTIVE' or 'OPEN')
    active_trade = (
        db.query(SignalPerformance)
        .filter(SignalPerformance.symbol == symbol)
        .filter(SignalPerformance.status.in_(["ACTIVE", "OPEN"])) 
        .first()
    )
    return active_trade is not None
