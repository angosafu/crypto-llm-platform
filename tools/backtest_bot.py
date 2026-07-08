import sys
import os
from datetime import datetime

# Añadir directorio raíz al path para importar backend
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from backend.app.models import Asset, PriceMinute
from backend.app.config import DATABASE_URL

# Copiamos las funciones de indicadores de worker_bot.py para asegurar paridad
def calculate_ema(values, period):
    if len(values) < period:
        return []
    k = 2 / (period + 1)
    ema_vals = []
    current_ema = values[0] 
    ema_vals.append(current_ema)
    for v in values[1:]:
        current_ema = v * k + current_ema * (1 - k)
        ema_vals.append(current_ema)
    return ema_vals

def calculate_rsi(prices, period=14):
    if len(prices) < period + 1:
        return []
    gains = []
    losses = []
    for i in range(1, len(prices)):
        change = prices[i] - prices[i-1]
        if change > 0:
            gains.append(change)
            losses.append(0)
        else:
            gains.append(0)
            losses.append(abs(change))
            
    avg_gain = sum(gains[:period]) / period
    avg_loss = sum(losses[:period]) / period
    
    rsi_vals = []
    if avg_loss == 0:
        rsi_vals.append(100)
    else:
        rs = avg_gain / avg_loss
        rsi_vals.append(100 - (100 / (1 + rs)))
        
    for i in range(period, len(gains)):
        avg_gain = (avg_gain * (period - 1) + gains[i]) / period
        avg_loss = (avg_loss * (period - 1) + losses[i]) / period
        if avg_loss == 0:
            rsi_vals.append(100)
        else:
            rs = avg_gain / avg_loss
            rsi_vals.append(100 - (100 / (1 + rs)))
    return rsi_vals

def run_backtest(symbol: str):
    engine = create_engine(DATABASE_URL)
    Session = sessionmaker(bind=engine)
    db = Session()
    
    try:
        asset = db.query(Asset).filter(Asset.symbol == symbol.upper()).first()
        if not asset:
            print(f"Error: Asset {symbol} no encontrado.")
            return

        print(f"--- Iniciando Backtest para {symbol} ---")
        
        # Obtener todos los precios históricos ordenados
        prices = db.query(PriceMinute).filter(
            PriceMinute.asset_id == asset.id
        ).order_by(PriceMinute.timestamp.asc()).all()
        
        print(f"Total velas encontradas: {len(prices)}")
        
        if len(prices) < 50:
            print("No hay suficientes datos para backtesting (mínimo 50).")
            return

        signals_found = 0
        
        # Iterar simulando el paso del tiempo
        # Empezamos en el índice 30 para tener datos previos suficientes
        for i in range(30, len(prices)):
            # Simular que solo vemos hasta el momento 'i'
            current_slice = prices[:i+1]
            closes = [p.close for p in current_slice]
            
            # Calcular indicadores sobre este slice
            ema9_list = calculate_ema(closes, 9)
            ema21_list = calculate_ema(closes, 21)
            rsi_list = calculate_rsi(closes, 14)

            if not rsi_list or not ema9_list:
                continue
                
            # Logica de Trading (Copia exacta de worker_bot.py)
            current_price = closes[-1]
            current_ts = current_slice[-1].timestamp
            
            # Indices: -1 es Current, -2 es Previous
            ema9_curr = ema9_list[-1]
            ema21_curr = ema21_list[-1]
            rsi_curr = rsi_list[-1]
            
            ema9_prev = ema9_list[-2]
            ema21_prev = ema21_list[-2]
            
            bullish_cross = ema9_prev <= ema21_prev and ema9_curr > ema21_curr
            bearish_cross = ema9_prev >= ema21_prev and ema9_curr < ema21_curr
            trend_bullish = ema9_curr > ema21_curr
            rsi_oversold = rsi_curr < 30
            rsi_overbought = rsi_curr > 70
            
            signal = None
            reason = ""
            
            if bullish_cross and not rsi_overbought:
                signal = "BUY"
                reason = "Cruce alcista EMA9/EMA21"
                if rsi_curr < 50: reason += f" + RSI favorable ({rsi_curr:.1f})"
            elif trend_bullish and rsi_oversold:
                signal = "BUY"
                reason = "Buy Dip (Tendencia alcista + RSI Sobrevendido)"
            elif bearish_cross:
                signal = "SELL"
                reason = "Cruce bajista EMA9/EMA21"
            elif rsi_curr > 80:
                signal = "SELL"
                reason = f"RSI Extremo ({rsi_curr:.1f}) - Take Profit"

            if signal:
                signals_found += 1
                color = "\033[92m" if signal == "BUY" else "\033[91m"
                reset = "\033[0m"
                print(f"[{current_ts}] {color}{signal}{reset} @ {current_price:.2f} | {reason} | RSI: {rsi_curr:.1f}")

        print(f"--- Fin del Backtest: {signals_found} señales encontradas ---")

    finally:
        db.close()

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Uso: python tools/backtest_bot.py <SYMBOL>")
    else:
        run_backtest(sys.argv[1])
