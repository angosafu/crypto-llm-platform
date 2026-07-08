import os
import time
import base64
import hashlib
import hmac
import json
import logging
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from urllib.parse import urlencode

import requests
from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import sys
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from backend.app.models import OkxOrderHistory, OkxActivePosition
from backend.app.database import engine

# ------------------------------------------------------------------------------
# SETUP
# ------------------------------------------------------------------------------
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger("OkxSync")

load_dotenv()

API_KEY = os.getenv("OKX_API_KEY")
API_SECRET = os.getenv("OKX_SECRET")
PASSPHRASE = os.getenv("OKX_PASSPHRASE")
IS_DEMO = os.getenv("OKX_DEMO", "false").lower() == "true"

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

# ------------------------------------------------------------------------------
# API CLIENT
# ------------------------------------------------------------------------------
class OKXClient:
    """Cliente REST mínimo para OKX API v5"""
    def __init__(self, api_key: str, api_secret: str, passphrase: str, base_url: str = "https://www.okx.com", demo: bool = False, timeout: int = 15):
        self.api_key = api_key
        self.api_secret = api_secret
        self.passphrase = passphrase
        self.base_url = base_url.rstrip("/")
        self.demo = demo
        self.timeout = timeout
        self.session = requests.Session()

    @staticmethod
    def _iso_timestamp() -> str:
        return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")

    def _sign(self, timestamp: str, method: str, request_path: str, body: str = "") -> str:
        prehash = f"{timestamp}{method.upper()}{request_path}{body}"
        digest = hmac.new(self.api_secret.encode("utf-8"), prehash.encode("utf-8"), hashlib.sha256).digest()
        return base64.b64encode(digest).decode("utf-8")

    def _headers(self, timestamp: str, signature: str) -> Dict[str, str]:
        headers = {
            "OK-ACCESS-KEY": self.api_key,
            "OK-ACCESS-SIGN": signature,
            "OK-ACCESS-TIMESTAMP": timestamp,
            "OK-ACCESS-PASSPHRASE": self.passphrase,
            "Content-Type": "application/json",
        }
        if self.demo: headers["x-simulated-trading"] = "1"
        return headers

    def _request(self, method: str, path: str, params: Optional[Dict[str, Any]] = None, body: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        method = method.upper()
        params = {k: v for k, v in (params or {}).items() if v is not None}
        query = f"?{urlencode(params)}" if params else ""
        request_path = f"{path}{query}"
        body_str = json.dumps(body, separators=(",", ":")) if (body and method != "GET") else ""
        ts = self._iso_timestamp()
        sign = self._sign(ts, method, request_path, body_str)
        headers = self._headers(ts, sign)
        url = f"{self.base_url}{request_path}"
        
        resp = self.session.request(method=method, url=url, headers=headers, data=body_str if body_str else None, timeout=self.timeout)
        resp.raise_for_status()
        data = resp.json()
        if str(data.get("code")) != "0":
            raise RuntimeError(f"OKX API error: code={data.get('code')} msg={data.get('msg')}")
        return data

    def get_orders_history_archive(self, inst_type: str, inst_id: Optional[str] = None, begin: Optional[int] = None, end: Optional[int] = None, limit: int = 100, after: Optional[str] = None) -> Dict[str, Any]:
        return self._request("GET", "/api/v5/trade/orders-history-archive", params={"instType": inst_type, "instId": inst_id, "begin": begin, "end": end, "limit": limit, "after": after})

    def get_account_positions(self, inst_type: str = "SWAP") -> Dict[str, Any]:
        """Fetch current open positions."""
        return self._request("GET", "/api/v5/account/positions", params={"instType": inst_type})

    def get_orders_history_recent(self, inst_type: str, inst_id: Optional[str] = None, begin: Optional[int] = None, end: Optional[int] = None, limit: int = 100, after: Optional[str] = None) -> Dict[str, Any]:
        """Fetch orders from the last 7 days (non-archived)."""
        return self._request("GET", "/api/v5/trade/orders-history", params={"instType": inst_type, "instId": inst_id, "begin": begin, "end": end, "limit": limit, "after": after})

    def get_fills_history(self, inst_type: str, inst_id: Optional[str] = None, begin: Optional[int] = None, end: Optional[int] = None, limit: int = 100, after: Optional[str] = None) -> Dict[str, Any]:
        """Fills history automatically handles last 3 months, older than 3 days."""
        return self._request("GET", "/api/v5/trade/fills-history", params={"instType": inst_type, "instId": inst_id, "begin": begin, "end": end, "limit": limit, "after": after})

    def get_fills_recent(self, inst_type: str, inst_id: Optional[str] = None, begin: Optional[int] = None, end: Optional[int] = None, limit: int = 100, after: Optional[str] = None) -> Dict[str, Any]:
        """Fills from the last 3 days."""
        return self._request("GET", "/api/v5/trade/fills", params={"instType": inst_type, "instId": inst_id, "begin": begin, "end": end, "limit": limit, "after": after})

    def iter_orders_history(self, inst_type: str, inst_id: Optional[str] = None, begin: Optional[int] = None, end: Optional[int] = None, max_pages: int = 50, page_limit: int = 100) -> List[Dict[str, Any]]:
        """Iterates over both RECENT (last 7 days) and ARCHIVED orders to combine them."""
        all_rows = []
        
        # 1. Fetch Recent History (Last 7 days full scan, we rely on upsert to avoid duplicates)
        after = None
        for _ in range(max_pages):
            res = self.get_orders_history_recent(inst_type=inst_type, inst_id=inst_id, limit=page_limit, after=after)
            rows = res.get("data", [])
            if not rows: break
            all_rows.extend(rows)
            after = rows[-1].get("ordId")
            if not after or len(rows) < page_limit: break
            time.sleep(0.5)
            
        # 2. Fetch Archived History
        after = None
        for _ in range(max_pages):
            res = self.get_orders_history_archive(inst_type=inst_type, inst_id=inst_id, begin=begin, end=end, limit=page_limit, after=after)
            rows = res.get("data", [])
            if not rows: break
            all_rows.extend(rows)
            after = rows[-1].get("ordId")
            if not after or len(rows) < page_limit: break
            time.sleep(0.5) 
            
        return all_rows

    def iter_fills_history(self, inst_type: str, inst_id: Optional[str] = None, begin: Optional[int] = None, end: Optional[int] = None, max_pages: int = 50, page_limit: int = 100) -> List[Dict[str, Any]]:
        all_rows = []
        
        # 1. Fetch Recent Fills (Last 3 days)
        after = None
        for _ in range(max_pages):
            res = self.get_fills_recent(inst_type=inst_type, inst_id=inst_id, limit=page_limit, after=after)
            rows = res.get("data", [])
            if not rows: break
            all_rows.extend(rows)
            after = rows[-1].get("billId")
            if not after or len(rows) < page_limit: break
            time.sleep(0.5)
            
        # 2. Fetch Archived Fills (3 months)
        after = None
        for _ in range(max_pages):
            res = self.get_fills_history(inst_type=inst_type, inst_id=inst_id, begin=begin, end=end, limit=page_limit, after=after)
            rows = res.get("data", [])
            if not rows: break
            all_rows.extend(rows)
            after = rows[-1].get("billId")
            if not after or len(rows) < page_limit: break
            time.sleep(0.5) # RATE LIMIT BALANCE
        return all_rows

# ------------------------------------------------------------------------------
# DATA BUILDER
# ------------------------------------------------------------------------------
def build_clordid_report(orders: List[Dict[str, Any]], fills: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    fills_by_ordid: Dict[str, List[Dict[str, Any]]] = {}
    for f in fills:
        if ord_id := f.get("ordId", ""):
            fills_by_ordid.setdefault(ord_id, []).append(f)
            
    report: List[Dict[str, Any]] = []
    for o in orders:
        ord_id = o.get("ordId", "")
        related_fills = fills_by_ordid.get(ord_id, [])
        total_fill_pnl, total_fee, fill_count, fill_times, subtypes = 0.0, 0.0, 0, [], []
        
        for f in related_fills:
            fill_count += 1
            try: total_fill_pnl += float(f.get("fillPnl") or 0)
            except ValueError: pass
            try: total_fee += float(f.get("fee") or 0)
            except ValueError: pass
            try: fill_times.append(int(f.get("fillTime")))
            except (TypeError, ValueError): pass
            if st := f.get("subType"):
                subtypes.append(str(st))

        report.append({
            "cl_ord_id": o.get("clOrdId", "") or "",
            "ord_id": ord_id,
            "inst_id": o.get("instId"),
            "side": o.get("side"),
            "pos_side": o.get("posSide"),
            "ord_type": o.get("ordType"),
            "state": o.get("state"),            
            "category": o.get("category"),      
            "avg_px": float(o.get("avgPx") or 0) if o.get("avgPx") else None,
            "fill_px_last": float(o.get("fillPx") or 0) if o.get("fillPx") else None,
            "acc_fill_sz": float(o.get("accFillSz") or 0) if o.get("accFillSz") else None,
            "pnl_order": float(o.get("pnl") or 0) if o.get("pnl") else None,
            "fee_order": float(o.get("fee") or 0) if o.get("fee") else None,
            "fill_count": fill_count,
            "fill_pnl_sum": total_fill_pnl,
            "fee_sum_fills": total_fee,
            "c_time": o.get("cTime"),
            "u_time": o.get("uTime"),
        })

    report.sort(key=lambda x: int(x["u_time"]) if str(x.get("u_time", "")).isdigit() else 0, reverse=False)
    
    # Deduplicate by ord_id keeping the latest version
    dedup_report = {}
    for r in report:
        if r["ord_id"]:
            dedup_report[r["ord_id"]] = r
            
    return list(dedup_report.values())

# ------------------------------------------------------------------------------
# SYNC LOGIC
# ------------------------------------------------------------------------------
def get_last_sync_time(db) -> Optional[int]:
    # Obtener el u_time mas alto
    last_record = db.query(OkxOrderHistory.u_time).order_by(OkxOrderHistory.u_time.desc()).first()
    if last_record and last_record[0]:
        return int(last_record[0])
    return None

def upsert_report_to_db(db, report: List[Dict[str, Any]]):
    upserted = 0
    for row in report:
        ord_id = row["ord_id"]
        if not ord_id: continue
        
        existing = db.query(OkxOrderHistory).filter(OkxOrderHistory.ord_id == ord_id).first()
        if existing:
            # Update attributes
            for k, v in row.items():
                setattr(existing, k, v)
        else:
            # Insert new
            new_record = OkxOrderHistory(**row)
            db.add(new_record)
        upserted += 1
        
    db.commit()
    return upserted

def sync_active_positions(db, client: OKXClient):
    logger.info("Fetching real-time active positions...")
    try:
        res = client.get_account_positions()
        data = res.get("data", [])
        
        db.query(OkxActivePosition).delete()
        
        saved_count = 0
        for pos in data:
            inst = pos.get("instId", "")
            if "-SWAP" not in inst:
                continue
                
            symbol = inst.split("-")[0] + "USDT"
            
            new_pos = OkxActivePosition(
                inst_id=inst,
                symbol=symbol,
                pos_side=pos.get("posSide", ""),
                pos_size=float(pos.get("pos") or 0.0),
                avg_px=float(pos.get("avgPx") or 0.0) if pos.get("avgPx") else None,
                upl=float(pos.get("upl") or 0.0) if pos.get("upl") else None,
                upl_ratio=float(pos.get("uplRatio") or 0.0) if pos.get("uplRatio") else None,
                c_time=str(pos.get("cTime", "")),
                u_time=str(pos.get("uTime", ""))
            )
            db.add(new_pos)
            saved_count += 1
            
        db.commit()
        logger.info(f"Successfully synced {saved_count} active SWAP positions.")
    except Exception as e:
        db.rollback()
        logger.exception(f"Error syncing active positions: {e}")

def run_sync():
    logger.info("Starting OKX History Sync")
    if not API_KEY or not API_SECRET or not PASSPHRASE:
        logger.error("Missing API Credentials in ENV")
        return
        
    db = SessionLocal()
    try:
        last_ms = get_last_sync_time(db)
        if last_ms:
            # OKX Archive returns things updated >= begin
            # Add 1ms to avoid duplicated exactly equal boundaries
            begin_ms = last_ms + 1 
            logger.info(f"Incremental sync: begin={begin_ms} (Last Update)")
            max_pages = 20 # Limite diario normal
        else:
            begin_ms = None
            logger.info("Full history sync initialized (up to 3 months)")
            max_pages = 100 # Historico pesado
            
        client = OKXClient(
            api_key=API_KEY,
            api_secret=API_SECRET,
            passphrase=PASSPHRASE,
            demo=IS_DEMO
        )
        
        # 1. Sync Live Positions globally
        sync_active_positions(db, client)
        
        inst_type = "SWAP" # Target our perp swaps
        
        orders = client.iter_orders_history(
            inst_type=inst_type,
            begin=begin_ms,
            max_pages=max_pages,
            page_limit=100
        )
        logger.info(f"Fetched {len(orders)} historical orders (Recent + Archive).")
        
        fills = client.iter_fills_history(
            inst_type=inst_type,
            begin=begin_ms,
            max_pages=max_pages,
            page_limit=100
        )
        logger.info(f"Fetched {len(fills)} historical fills.")
        
        if not orders and not fills:
            logger.info("No new records to sync.")
            return

        report = build_clordid_report(orders, fills)
        logger.info(f"Built {len(report)} merged reports. Upserting to DB...")
        
        saved = upsert_report_to_db(db, report)
        logger.info(f"Sync complete. Upserted {saved} valid records.")

    except Exception as e:
        logger.exception(f"Error during OKX Sync: {e}")
    finally:
        db.close()

if __name__ == "__main__":
    logger.info("Initializing OKX History Daemon (Syncing every 1 minute)...")
    while True:
        try:
            run_sync()
        except Exception as e:
            logger.error(f"Critical daemon loop error: {e}")
        
        logger.info("Sleeping for 1 minute before next sync cycle...")
        time.sleep(60)
