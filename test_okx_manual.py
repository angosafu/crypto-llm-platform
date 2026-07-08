
import os
import sys
from dotenv import load_dotenv
import ccxt
import pytest

# Load env from .env file
load_dotenv()

symbol = "ETH/USDT:USDT"


def _build_exchange():
    api_key = os.getenv("OKX_API_KEY")
    # Preferimos OKX_SECRET; mantenemos OKX_SECRET_KEY como alias legacy
    secret = os.getenv("OKX_SECRET") or os.getenv("OKX_SECRET_KEY")
    passphrase = os.getenv("OKX_PASSPHRASE")

    if not api_key:
        return None

    return ccxt.okx({
        'apiKey': api_key,
        'secret': secret,
        'password': passphrase,
        'options': {'defaultType': 'swap'}
    })

def run_order_check(exchange):
    print(f"Testing order on {symbol}...")
    
    # 1. Fetch Price
    ticker = exchange.fetch_ticker(symbol)
    price = ticker['last']
    print(f"Current Price: {price}")
    
    # 2. Limit Price (slightly below market for buy to not fill immediately if testing, or use market)
    limit_price = price * 0.95
    price_str = exchange.price_to_precision(symbol, limit_price)
    print(f"Limit Price String: {price_str}")
    
    # 3. Amount
    # Min amount check
    market = exchange.market(symbol)
    min_amount = market['limits']['amount']['min']
    amount = min_amount * 2 # Safe margin
    amount_str = exchange.amount_to_precision(symbol, amount)
    print(f"Amount: {amount} -> {amount_str}")

    # 4. Params
    params = {
        'tdMode': 'isolated',
        'posSide': 'long', # for buy
    }
    
    # 5. Create Order
    try:
        print("Sending LIMIT order...")
        order = exchange.create_order(
            symbol=symbol,
            type='limit',
            side='buy',
            amount=float(amount_str),
            price=price_str, # Passing as string
            params=params
        )
        print("Order result:", order)
        
        # Cancel immediately
        exchange.cancel_order(order['id'], symbol)
        print("Order cancelled.")
        
    except Exception as e:
        print(f"Error creating order: {e}")

def test_order():
    if os.getenv("RUN_OKX_INTEGRATION_TESTS", "0") != "1":
        pytest.skip("OKX integration test deshabilitado. Usa RUN_OKX_INTEGRATION_TESTS=1")

    exchange = _build_exchange()
    if exchange is None:
        pytest.skip("Credenciales OKX no disponibles para test de integracion")

    run_order_check(exchange)

if __name__ == "__main__":
    ex = _build_exchange()
    if ex is None:
        print("No credentials provided in .env")
        sys.exit(1)
    run_order_check(ex)
