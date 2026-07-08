
import os
from dotenv import load_dotenv
import ccxt

load_dotenv()

def check_balance():
    api_key = os.getenv("OKX_API_KEY")
    secret = os.getenv("OKX_SECRET")
    password = os.getenv("OKX_PASSPHRASE")
    
    if not api_key:
        print("No API Key found")
        return

    exchange = ccxt.okx({
        "apiKey": api_key,
        "secret": secret,
        "password": password
    })
    
    try:
        balance = exchange.fetch_balance()
        usdt = balance.get("USDT", {})
        print(f"USDT Free: {usdt.get('free', 0)}")
        print(f"USDT Total: {usdt.get('total', 0)}")
    except Exception as e:
        print(f"Error: {e}")

if __name__ == "__main__":
    check_balance()
