import sqlite3
import csv
import datetime
from dateutil import parser

# Ajuste de zona horaria si es necesario (Logs vs DB)
# Asumimos que ambos están en UTC o local consistente para simpleza inicial, 
# pero idealmente usamos timedelta para buscar coincidencias.

DB_PATH = "cryptodb.sqlite"
LOG_PATH = "logs/okx_trades.csv"

# Helper to get contract sizes
def get_contract_sizes():
    try:
        import ccxt
        import os
        from dotenv import load_dotenv
        load_dotenv()
        
        exchange = ccxt.okx({
            "apiKey": os.getenv("OKX_API_KEY"),
            "secret": os.getenv("OKX_SECRET"),
            "password": os.getenv("OKX_PASSPHRASE"),
        })
        print("Fetching market info from OKX...")
        exchange.load_markets()
        sizes = {}
        for symbol, market in exchange.markets.items():
            # Map "BTC/USDT:USDT" -> "BTC/USDT:USDT"
            # Map "BTC-USDT-SWAP" -> "BTC/USDT:USDT"
            sizes[symbol] = float(market.get('contractSize') or 1)
            sizes[market['id']] = float(market.get('contractSize') or 1)
        return sizes
    except Exception as e:
        print(f"⚠️ Failed to fetch markets: {e}")
        return {}

def get_trades_from_log(contract_sizes):
    trades = []
    try:
        with open(LOG_PATH, 'r') as f:
            reader = csv.DictReader(f)
            for row in reader:
                try:
                    ts_str = row['Timestamp']
                    symbol_raw = row['Symbol'] # "BTC/USDT:USDT"
                    symbol = symbol_raw.replace('/USDT:USDT', 'USDT') # "BTCUSDT" for DB
                    contracts = float(row['Contracts'])
                    entry = float(row['EntryPrice'])
                    
                    # Resolve Contract Size
                    ct_size = contract_sizes.get(symbol_raw, 1.0)
                    # Try OKX ID if not found
                    if ct_size == 1.0 and "SWAP" not in symbol_raw:
                         # Maybe construct swap id
                         swap_id = symbol_raw.replace('/', '-').replace(':USDT', '-SWAP')
                         ct_size = contract_sizes.get(swap_id, 1.0)

                    # CORRECT FORMULA: Contracts * ContractSize * Price
                    usd_size = contracts * ct_size * entry
                    
                    trades.append({
                        'ts': parser.parse(ts_str), 
                        'symbol': symbol,
                        'usd_size': usd_size
                    })
                except Exception as e:
                    pass
    except FileNotFoundError:
        print("No log file found.")
    return trades

def backfill():
    # ... setup ...
    ct_sizes = get_contract_sizes()
    if not ct_sizes:
         print("Warning: specific contract sizes not found, assuming 1.0 (might be wrong for BTC/BNB)")
         
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    # Get all signals
    cursor.execute("SELECT signal_id, symbol, entry_time FROM signal_performance")
    signals = cursor.fetchall()
    
    trades = get_trades_from_log(ct_sizes)
    print(f"Loaded {len(trades)} trades from log.")
    
    updates = 0
    # ... matching loop ...
    for sig in signals:
        sig_id, symbol, entry_time_str = sig
        
        # Parse DB time (tiene milisegundos a veces)
        try:
            sig_ts = parser.parse(entry_time_str)
        except:
            continue
            
        # Buscar match en log (mismo symbol, tiempo < 120 seg diferencia)
        match = None
        for t in trades:
            if t['symbol'] == symbol:
                delta = abs((t['ts'] - sig_ts).total_seconds())
                if delta < 120: # 2 minutos tolerancia
                    match = t
                    break
        
        if match:
            # Update DB
            cursor.execute("UPDATE signal_performance SET position_size_usd = ? WHERE signal_id = ?", (match['usd_size'], sig_id))
            updates += 1
            # print(f"Match! Signal {sig_id} {symbol} -> ${match['usd_size']:.2f} (Time diff)")

    conn.commit()
    conn.close()
    print(f"✅ Backfill complete. Updated {updates} signals with real position size.")

if __name__ == "__main__":
    backfill()
