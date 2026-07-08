
import logging
from datetime import datetime, timedelta
from typing import Dict, Optional, Any

# Configuración básica de logging para este módulo
logging.basicConfig(level=logging.INFO, format='[%(asctime)s] %(levelname)s - %(message)s')
logger = logging.getLogger("CandleBuilder")

class Candle:
    """
    Representa una vela OHLCV individual en construcción o finalizada.
    """
    def __init__(self, symbol: str, interval: str, start_time: datetime):
        self.symbol = symbol
        self.interval = interval
        self.start_time = start_time
        self.open: float = 0.0
        self.high: float = -float('inf')
        self.low: float = float('inf')
        self.close: float = 0.0
        self.volume: float = 0.0
        self.ticks_count: int = 0
        self.is_closed: bool = False

    def update(self, price: float, volume: float):
        """
        Actualiza el estado de la vela con un nuevo trade/tick.
        """
        if self.is_closed:
            logger.warning(f"Intento de actualizar vela cerrada para {self.symbol} @ {self.start_time}")
            return

        if self.ticks_count == 0:
            self.open = price
        
        self.high = max(self.high, price)
        self.low = min(self.low, price)
        self.close = price
        self.volume += volume
        self.ticks_count += 1

    def close_candle(self):
        """Marca la vela como cerrada."""
        self.is_closed = True

    def to_dict(self) -> Dict[str, Any]:
        """Retorna una representación serializable de la vela."""
        return {
            "symbol": self.symbol,
            "timestamp": self.start_time.isoformat(),
            "open": self.open,
            "high": self.high,
            "low": self.low,
            "close": self.close,
            "volume": self.volume,
            "ticks": self.ticks_count
        }

    def __repr__(self):
        return (f"<Candle {self.symbol} {self.start_time.strftime('%H:%M')} "
                f"O:{self.open:.2f} H:{self.high:.2f} L:{self.low:.2f} C:{self.close:.2f} V:{self.volume:.4f}>")


class CandleBuilder:
    """
    Gestor principal para construir velas.
    Mantiene el estado de las velas activas por símbolo.
    """
    def __init__(self, interval_minutes: int = 1):
        self.interval_minutes = interval_minutes
        self.active_candles: Dict[str, Candle] = {}
        logger.info(f"CandleBuilder inicializado. Intervalo: {interval_minutes}m")

    def process_trade(self, symbol: str, price: float, volume: float, timestamp: datetime) -> Optional[Candle]:
        """
        Procesa un trade entrante.
        
        Args:
            symbol: Par del activo (ej. BTC-USDT)
            price: Precio de ejecución
            volume: Cantidad ejecutada
            timestamp: Momento del trade (datetime UTC)
            
        Returns:
            Candle: Si una vela se cierra con este trade, retorna la vela cerrada.
            None: Si el trade solo actualizó la vela actual.
        """
        # Normalizar timestamp al inicio del intervalo (floor)
        # Para 1m, segundos=0. Para 5m, minutos%5 == 0, etc.
        # Aquí asumimos lógica simple de 1 minuto para empezar.
        floor_minute = timestamp.replace(second=0, microsecond=0)
        
        closed_candle = None
        current = self.active_candles.get(symbol)

        if not current:
            # Caso 1: Primera vela para este símbolo
            self._start_new_candle(symbol, floor_minute, price, volume)
        
        elif floor_minute > current.start_time:
            # Caso 2: El nuevo trade pertenece a un intervalo futuro -> CERRAR anterior
            # Nota: Esto maneja el cierre "lazy". La vela se cierra cuando llega el primer tick de la siguiente.
            closed_candle = current
            current.close_candle()
            
            # Emitir/Retornar vela cerrada
            logger.info(f"🕯️ Vela cerrada: {closed_candle}")
            
            # Iniciar la nueva
            self._start_new_candle(symbol, floor_minute, price, volume)
            
        elif floor_minute < current.start_time:
            # Caso 3: Trade atrasado (llegó tarde).
            # En sistemas rigurosos se actualizaría la vela histórica o se descarta.
            logger.warning(f"Trade descartado por latencia (timestamp viejo): {symbol} {timestamp} < {current.start_time}")
            return None
            
        else:
            # Caso 4: El trade es de la vela actual
            current.update(price, volume)

        return closed_candle

    def _start_new_candle(self, symbol: str, start_time: datetime, price: float, volume: float):
        new_candle = Candle(symbol, f"{self.interval_minutes}m", start_time)
        new_candle.update(price, volume)
        self.active_candles[symbol] = new_candle

    def force_close_all(self) -> list[Candle]:
        """Fuerza el cierre de todas las velas activas (ej. al apagar el bot)."""
        closed = []
        for symbol, candle in self.active_candles.items():
            candle.close_candle()
            closed.append(candle)
        self.active_candles.clear()
        return closed

# ==========================================
# BLOQUE DE PRUEBA (SOLO SI SE EJECUTA DIRECTO)
# ==========================================
if __name__ == "__main__":
    import random
    
    print("🧪 Iniciando prueba de CandleBuilder...")
    builder = CandleBuilder(interval_minutes=1)
    
    # Simular tiempo base: Hoy 10:00:00
    base_time = datetime.utcnow().replace(minute=0, second=0, microsecond=0)
    
    # Generar trades simulando 2 minutos de actividad
    price = 100.0
    
    for i in range(150): # 150 trades
        # Avanzar tiempo aleatoriamente (0 a 1.5 seg)
        base_time += timedelta(seconds=random.uniform(0.1, 1.5))
        
        # Mover precio (Random Walk)
        price += random.uniform(-0.5, 0.5)
        volume = random.uniform(0.1, 5.0)
        
        closed = builder.process_trade("BTC-USDT", price, volume, base_time)
        
        if closed:
            print(f"✅ RECIBIDO EVENTO DE CIERRE: {closed.to_dict()}")
            
    print("🏁 Prueba finalizada.")
