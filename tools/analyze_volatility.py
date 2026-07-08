import ccxt
import pandas as pd
import numpy as np
import os
from dotenv import load_dotenv

load_dotenv()

def analyze_volatility():
    try:
        exchange = ccxt.okx()
        print("Fetching daily candles for BTC/USDT and BNB/USDT...")
        
        # Fetch Daily candles (Timeframe '1d', Limit 30)
        # To see how much price moves in a SINGLE DAY on average.
        
        for symbol in ["BTC/USDT", "BNB/USDT"]:
            ohlcv = exchange.fetch_ohlcv(symbol, '1d', limit=30)
            df = pd.DataFrame(ohlcv, columns=['ts', 'open', 'high', 'low', 'close', 'vol'])
            
            # Calculate Daily Range % (High - Low) / Open
            df['range_pct'] = ((df['high'] - df['low']) / df['open']) * 100
            
            avg_range = df['range_pct'].mean()
            max_range = df['range_pct'].max()
            current_price = df['close'].iloc[-1]
            
            print(f"\n--- {symbol} (Last 30 Days) ---")
            print(f"Current Price: {current_price}")
            print(f"Avg Daily Move: {avg_range:.2f}%")
            print(f"Max Daily Move: {max_range:.2f}%")
            
            # Calculate realistic targets based on ATR/Range
            # A conservative intraday target is usually 30-50% of daily range.
            # A swing target is 1x-2x daily range.
            
            print(f"-> Realistic Intraday TP: {avg_range * 0.3:.2f}% - {avg_range * 0.5:.2f}%")
            print(f"-> Realistic Swing TP:    {avg_range:.2f}% - {avg_range * 1.5:.2f}%")
            
    except Exception as e:
        print(f"Error: {e}")

if __name__ == "__main__":
    analyze_volatility()
