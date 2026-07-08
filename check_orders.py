
import os
from dotenv import load_dotenv
import ccxt

load_dotenv()

def check_orders():
    api_key = os.getenv("OKX_API_KEY")
    secret = os.getenv("OKX_SECRET")
    password = os.getenv("OKX_PASSPHRASE")
    
    exchange = ccxt.okx({
        "apiKey": api_key,
        "secret": secret,
        "password": password
    })
    
    try:
        orders = exchange.fetch_open_orders()
        print(f"--- Open Orders: {len(orders)} ---")
        for o in orders:
             print(f"Symbol: {o['symbol']}, Type: {o['type']}, Side: {o['side']}, Price: {o['price']}, Amount: {o['amount']}")
    except Exception as e:
        print(f"Error: {e}")

if __name__ == "__main__":
    check_orders()
