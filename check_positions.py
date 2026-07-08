
import os
from dotenv import load_dotenv
import ccxt

load_dotenv()

def check_positions():
    api_key = os.getenv("OKX_API_KEY")
    secret = os.getenv("OKX_SECRET")
    password = os.getenv("OKX_PASSPHRASE")
    
    exchange = ccxt.okx({
        "apiKey": api_key,
        "secret": secret,
        "password": password
    })
    
    try:
        positions = exchange.fetch_positions()
        print(f"--- Open Positions: {len(positions)} ---")
        for p in positions:
            if float(p['contracts']) > 0 or float(p['info'].get('pos',0)) != 0:
                print(f"Symbol: {p['symbol']}, Size: {p['contracts']} ({p['side']})")
    except Exception as e:
        print(f"Error: {e}")

if __name__ == "__main__":
    check_positions()
