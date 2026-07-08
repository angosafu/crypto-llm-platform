import os
import json
import pandas as pd
from sqlalchemy import create_engine
from datetime import datetime, timezone
import sys
import argparse
from pathlib import Path

# --- Configuration & Defaults ---
DEFAULT_DB_URL = os.getenv("DATABASE_URL", "sqlite:///./cryptodb.sqlite")
# Normalize paths to ensure comparison works regardless of current directory
LIVE_JSONL = Path("logs/signals.jsonl").resolve()
DEFAULT_OUT = Path("logs/signals_export.jsonl").resolve()

def to_iso8601_z(ts_val):
    """
    Helper to normalize timestamp to ISO8601 UTC with 'Z' suffix.
    Handles datetime objects and strings.
    """
    if isinstance(ts_val, datetime):
        # Assumes native datetimes from DB are UTC if naive, or converts if aware
        # Ideally, ensure it's UTC
        if ts_val.tzinfo is None:
            # Assume UTC for DB records
            return ts_val.isoformat() + "Z"
        else:
            return ts_val.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
    
    # If it's a string, try to clean/parse or return as is + Z if missing
    s = str(ts_val)
    if not s.endswith("Z") and "T" in s:
        return s + "Z"
    return s

def json_serial(obj):
    if isinstance(obj, (datetime, pd.Timestamp)):
        return obj.isoformat()
    return str(obj)

def run():
    parser = argparse.ArgumentParser(description="Export trading signals from DB to JSONL safely.")
    
    parser.add_argument("--db-url", type=str, default=DEFAULT_DB_URL, help="Database URL")
    parser.add_argument("--out", type=str, default=str(DEFAULT_OUT), help="Output JSONL file path")
    parser.add_argument("--append", action="store_true", default=False, help="Append to output file instead of overwriting")
    parser.add_argument("--limit", type=int, default=500, help="Number of records to export")
    parser.add_argument("--force-live-overwrite", action="store_true", default=False, help="Allow writing to the LIVE log file (NOT RECOMMENDED)")

    args = parser.parse_args()

    # --- Safety Guardrail (STRICT) ---
    try:
        out_path = Path(args.out).expanduser().resolve()
    except Exception as e:
         print(f"❌ Invalid output path: {e}")
         sys.exit(2)
         
    # Check if target is the LIVE log
    if out_path == LIVE_JSONL:
        if not args.force_live_overwrite:
            print(f"❌ Refusing to write to {LIVE_JSONL} (LIVE log).")
            print(f"   Matches: {out_path}")
            print(f"   Use --out {DEFAULT_OUT} or pass --force-live-overwrite (not recommended).")
            print("   Aborting.")
            sys.exit(2)
        else:
            print(f"⚠️ WARNING: Forcing write to LIVE log {LIVE_JSONL}. Bot appending overlap may occur.")

    print(f"--- Exporting Signals ---")
    print(f"Target: {out_path}")
    print(f"Mode: {'APPEND' if args.append else 'OVERWRITE'}")
    
    # 1. Directory Check
    out_dir = os.path.dirname(out_norm)
    if out_dir and not os.path.exists(out_dir):
        print(f"Creating {out_dir} directory...")
        os.makedirs(out_dir, exist_ok=True)

    # 2. DB Connect
    try:
        print(f"Connecting to DB: {args.db_url}")
        engine = create_engine(args.db_url)
        conn = engine.connect()
    except Exception as e:
        print(f"No DB Access: {e}. Skipping export.")
        return # Exit 0 per spec

    # 3. Query
    try:
        # Use LIMIT from args
        query = f"""
        SELECT 
            b.timestamp as ts, 
            a.symbol, 
            b.signal,
            b.reason_text
        FROM bot_signals b
        JOIN assets a ON b.asset_id = a.id
        ORDER BY b.timestamp DESC
        LIMIT {args.limit}
        """
        df = pd.read_sql(query, conn)
        conn.close()
        
        if df.empty:
            print("DB connected but NO SIGNALS found to export.")
            return

        print(f"Found {len(df)} signals. Processing...")
        
        records = []
        # Reverse to chronological order if appending? 
        # Usually logs are append-time based. DB query is DESC (newest first).
        # If we overwrite, we might want newest last? 
        # "ORDER BY b.timestamp DESC" -> df[0] is newest.
        # JSONL usually has oldest at top if it's a history log?
        # Let's keep DESC order from query for "Last N" exports, 
        # but often logs are chronological. 
        # Let's sort values by TS asc before writing if we are building a history file.
        df.sort_values(by="ts", ascending=True, inplace=True)
        
        for _, row in df.iterrows():
            try:
                meta = {}
                if row['reason_text']:
                     meta = json.loads(row['reason_text'])
                
                # Reformat to strict Schema
                ts_str = to_iso8601_z(row['ts'])
                
                # Extract Dashboard Compatibility Fields
                # Prefer explicit 'origin' in meta, default to TREND
                origin = meta.get("origin", "TREND")
                
                # execution_type (e.g. DAY_MODE, BLOCKED)
                execution_type = meta.get("execution_type") # None if missing
                
                # threshold_hit
                threshold_hit = meta.get("threshold_hit")
                
                # Prices
                entry = float(meta.get("price", 0) or meta.get("entry", 0))
                sl = float(meta.get("sl", 0))
                tp1 = float(meta.get("tp1", 0))
                tp2 = float(meta.get("tp2", 0))

                item = {
                    "ts": ts_str,
                    "symbol": row['symbol'],
                    "signal_type": row['signal'].replace("ENTRY_", ""),
                    "origin": origin,
                    "execution_type": execution_type,
                    "threshold_hit": threshold_hit,
                    "entry": entry,
                    "sl": sl,
                    "tp1": tp1,
                    "tp2": tp2,
                    "meta": meta
                }
                records.append(item)
            except Exception as e:
                print(f"Skipping row due to parse error: {e}")

        # Write JSONL
        # Mode logic
        mode = "a" if args.append else "w"
        
        with open(out_norm, mode, encoding='utf-8') as f:
            for rec in records:
                f.write(json.dumps(rec, default=json_serial) + "\n")
                
        print(f"✅ Export complete. {len(records)} records written to {out_norm}.")

    except Exception as e:
        print(f"Error during query/export: {e}")
        # sys.exit(1) # Optional, strictly we might want to just print error

if __name__ == "__main__":
    run()
