import sys
import os

sys.path.append(os.getcwd())
from worker.okx_client import OKXClient

def test_log():
    # Evita llamadas de red: no ejecutamos __init__ (que hace load_markets).
    client = OKXClient.__new__(OKXClient)
    print("Testing log writing...")
    client._log_trade("TEST-USDT", "LONG", 100, 90, 110, 10, "12345-TEST")
    assert os.path.exists("logs/okx_trades.csv")

if __name__ == "__main__":
    test_log()
