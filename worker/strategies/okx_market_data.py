import time
import hmac
import base64
import json
import requests
from datetime import datetime, timezone

class OKXMarketData:
    def __init__(self, use_live=False):
        # We only need public endpoints for Candlesticks (Klines)
        self.base_url = "https://www.okx.com" 
        
    def fetch_klines(self, symbol: str, bar: str, limit: int = 100) -> list:
        """
        Fetches candlesticks from OKX public API.
        `bar` can be '1m', '15m', '1H', '4H', '1D', etc.
        Returns a list of OHLCV dicts sorted chronologically (oldest to newest).
        """
        # Normalize symbol for OKX: BTCUSDT -> BTC-USDT-SWAP (assuming Futures)
        inst_id = self._normalize_inst_id(symbol)
        
        endpoint = f"/api/v5/market/candles?instId={inst_id}&bar={bar}&limit={limit}"
        url = self.base_url + endpoint
        
        try:
            resp = requests.get(url, timeout=10)
            data = resp.json()
            
            if str(data.get("code")) != "0":
                print(f"⚠️ OKX Kline Fetch error for {symbol} ({bar}): {data.get('msg')}")
                return []
                
            klines = data.get("data", [])
            # OKX returns [ts, o, h, l, c, vol, volCcy, volCcyQuote, confirm] in descending order (newest first)
            # We want them in ascending order (oldest first)
            
            formatted = []
            for k in reversed(klines):
                formatted.append({
                    "timestamp": int(k[0]),
                    "open": float(k[1]),
                    "high": float(k[2]),
                    "low": float(k[3]),
                    "close": float(k[4]),
                    "volume": float(k[5])
                })
            return formatted
            
        except Exception as e:
            print(f"⚠️ Exception fetching klines from OKX for {symbol} ({bar}): {e}")
            return []
            
    def _normalize_inst_id(self, symbol: str) -> str:
        if symbol.endswith("USDT"):
            return f"{symbol[:-4]}-USDT-SWAP"
        if symbol.endswith("-USDT-SWAP"):
            return symbol
        return f"{symbol}-USDT-SWAP"

