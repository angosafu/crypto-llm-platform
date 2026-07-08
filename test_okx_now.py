
import os
import sys

# Add project root to path
sys.path.append(os.getcwd())

from worker.okx_client import OKXClient

def test_okx():
    print("Testing OKX Connection...")
    try:
        client = OKXClient()
        print("✅ OKX Client initialized successfully!")
        
        # Try a simple read call
        print("Fetching tickers...")
        # Assuming there is a verify_connection or similar method, or just wait.
        # Check balance to really verify auth
        if hasattr(client, 'get_balance'):
            bal = client.get_balance()
            print(f"💰 Balance info: {bal}")
        else:
            print("⚠️ No get_balance method found on OKXClient, checking attributes...")
            print(dir(client))
            
    except Exception as e:
        print(f"❌ Failed to initialize OKX Client: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    test_okx()
