import sys
import os

# Add root to path so we can import worker
sys.path.append(os.getcwd())

from worker.okx_client import OKXClient

def run_connection_check():
    print("🔍 Testing OKX Connection...")
    
    # Check if env vars are present (mask them)
    key = os.getenv("OKX_API_KEY")
    # Aceptamos alias legacy OKX_SECRET_KEY pero preferimos OKX_SECRET
    secret = os.getenv("OKX_SECRET") or os.getenv("OKX_SECRET_KEY")
    passphrase = os.getenv("OKX_PASSPHRASE")
    
    if not key:
        print("❌ Error: OKX_API_KEY not found in environment variables.")
        return
    else:
        print(f"✅ OKX_API_KEY found: {key[:4]}...{key[-4:]}")
        
    if not secret:
        print("❌ Error: OKX_SECRET no encontrada (ni OKX_SECRET_KEY).")
    else:
        print(f"✅ OKX_SECRET encontrada (o alias): {secret[:4]}...{secret[-4:]}")
    if not passphrase:
        print("❌ Error: OKX_PASSPHRASE not found.")

    try:
        # Init in Demo Mode first to be safe, or as configured
        # Using demo=False to test real connection if keys are for real
        # But usually users might want to test connectivity regardless of demo/real
        # The executor defaults to swap/perpetual
        
        executor = OKXClient()
        
        print("\n⏳ Fetching BTC/USDT:USDT ticker...")
        ticker = executor.exchange.fetch_ticker("BTC/USDT:USDT")
        
        if ticker:
            print(f"✅ Connection Successful!")
            print(f"   Ticker: {ticker['symbol']}")
            print(f"   Last Price: {ticker['last']}")
            print(f"   Timestamp: {ticker['datetime']}")
            
            # Check Balance
            print("\n⏳ Fetching Balance...")
            try:
                balance = executor.exchange.fetch_balance()
                usdt = balance['USDT']
                print(f"✅ Balance Retrieved:")
                print(f"   USDT Free: {usdt['free']}")
                print(f"   USDT Total: {usdt['total']}")
            except Exception as e:
                print(f"⚠️ Could not fetch balance (Permissions?): {e}")

        else:
            print("❌ Failed to fetch ticker.")
            
    except Exception as e:
        print(f"❌ Exception during connection test: {e}")

if __name__ == "__main__":
    run_connection_check()
