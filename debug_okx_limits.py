from worker.okx_client import OKXExecutor
import json

def inspect_btc_market():
    exc = OKXExecutor(demo=False)
    print("Fetching market info for BTC/USDT:USDT...")
    markets = exc.exchange.load_markets()
    symbol = "BTC/USDT:USDT"
    
    if symbol in markets:
        m = markets[symbol]
        info = {
            "id": m['id'],
            "symbol": m['symbol'],
            "contract": m.get('contract'),
            "contractSize": m.get('contractSize'),
            "precision": m.get('precision'),
            "limits": m.get('limits'),
            "spot": m.get('spot'),
            "swap": m.get('swap'),
            "future": m.get('future'),
        }
        print(json.dumps(info, indent=2))
        
        # Check conversion for current price
        price = exc.exchange.fetch_ticker(symbol)['last']
        print(f"Current Price: {price}")
        
        # Check what 1 contract costs
        contract_size = m.get('contractSize') or 1.0 # Default if None
        one_contract_cost = price * contract_size
        print(f"Cost of 1 contract (notional): {one_contract_cost} USDT")
        print(f"Minimum trade (limits.amount.min): {m['limits']['amount']['min']}")
        
    else:
        print(f"Symbol {symbol} not found in markets.")

if __name__ == "__main__":
    inspect_btc_market()
