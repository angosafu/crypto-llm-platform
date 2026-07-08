import ccxt
import os
from dotenv import load_dotenv

load_dotenv()

def debug_pepe():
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
    
    symbol = "PEPE/USDT:USDT"
    print(f"--- Debugging {symbol} ---")
    
    try:
        exchange.load_markets()
        market = exchange.market(symbol)
        
        entry = 0.00000450 # Typical PEPE price
        usdt_free = 900.0 # User approx balance
        leverage = 10
        
        # 1. Margin & Base Amount
        margin_amount = usdt_free * 0.10
        base_amount = (margin_amount * leverage) / entry
        
        ct_size = float(market.get("contractSize") or 1)
        contracts = base_amount / ct_size
        
        print(f"Entry: {entry}")
        print(f"Margin: {margin_amount}")
        print(f"Base Amount (Coins): {base_amount}")
        print(f"Contract Size: {ct_size}")
        print(f"Raw Contracts: {contracts}")
        
        # 2. Precision
        contracts_prec = exchange.amount_to_precision(symbol, contracts)
        price_prec = exchange.price_to_precision(symbol, entry)
        
        print(f"Contracts formatted: '{contracts_prec}' (Type: {type(contracts_prec)})")
        print(f"Price formatted: '{price_prec}' (Type: {type(price_prec)})")
        
        # 3. Check for Scientific Notation
        if "e" in str(contracts_prec).lower():
            print("❌ Scientific notation detected in contracts!")
        
        if "e" in str(price_prec).lower():
            print("❌ Scientific notation detected in price!")
            
        # 4. Limits
        min_amount = market['limits']['amount']['min']
        if float(contracts_prec) < min_amount:
            print(f"❌ Amount {contracts_prec} below min {min_amount}")
            
    except Exception as e:
        print(f"Error: {e}")

if __name__ == "__main__":
    debug_pepe()
