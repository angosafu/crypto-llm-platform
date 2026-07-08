import ccxt
import os
from dotenv import load_dotenv

load_dotenv()

def check_setup():
    api_key = os.getenv("OKX_API_KEY")
    secret = os.getenv("OKX_SECRET")
    password = os.getenv("OKX_PASSPHRASE")
    
    exchange = ccxt.okx({
        "apiKey": api_key,
        "secret": secret,
        "password": password,
        "enableRateLimit": True,
        "options": {"defaultType": "swap"}
    })
    
    print("--- Balance ---")
    try:
        balance = exchange.fetch_balance()
        usdt = balance.get("USDT", {})
        free = usdt.get("free", 0)
        total = usdt.get("total", 0)
        print(f"USDT Total: {total}")
        print(f"USDT Free:  {free}")
        
        # Simulacion logic
        margin_10pct = free * 0.10
        print(f"10% Margin: {margin_10pct}")
    except Exception as e:
        print(f"Error fetching balance: {e}")

    print("\n--- Market Specs ---")
    for symbol in ["BTC/USDT:USDT", "BNB/USDT:USDT"]:
        try:
            market = exchange.market(symbol)
            ct_size = market.get("contractSize")
            print(f"{symbol} Contract Size: {ct_size}")
            
            # Simulacion Contracts
            price = 90000 if "BTC" in symbol else 600
            leverage = 10
            
            if margin_10pct > 0:
                base_amount = (margin_10pct * leverage) / price
                contracts = base_amount / float(ct_size or 1)
                
                print(f"  Simulated Entry @ {price}")
                print(f"  Base Amount (Coin): {base_amount}")
                print(f"  Contracts to Buy: {contracts}")
                print(f"  Resulting Notional (size*price): {base_amount * price}")
        except Exception as e:
            print(f"Error market {symbol}: {e}")

if __name__ == "__main__":
    check_setup()
