import sqlite3
import json
import time
from datetime import datetime
import os

# --- CONFIGURATION ---
DB_PATH = "cryptodb.sqlite"
POLL_INTERVAL_SECONDS = 60
TIMEOUT_MINUTES = 60 * 24  # 24 hours stats tracking
MAX_HISTORY_LOOKBACK = 500 # When starting, how far back to look for signals (signals)

# --- DATABASE SETUP ---
def get_db_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # Create tracking table if not exists
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS signal_performance (
        signal_id INTEGER PRIMARY KEY,
        asset_id INTEGER,
        symbol TEXT,
        signal_type TEXT, 
        entry_time DATETIME,
        entry_price REAL,
        sl_price REAL,
        tp1_price REAL,
        tp2_price REAL,
        tp3_price REAL,
        
        highest_price REAL,
        lowest_price REAL,
        current_price REAL,
        
        mfe_pct REAL,
        mae_pct REAL,
        
        status TEXT DEFAULT 'ACTIVE', -- ACTIVE, CLOSED, TIMEOUT
        outcome TEXT,                 -- TP_HIT, SL_HIT, TIMEOUT
        closed_at DATETIME,
        position_size_usd REAL, -- Added for investment tracking
        is_paper_trade BOOLEAN DEFAULT 0,
        execution_type TEXT DEFAULT 'PENDING',
        okx_order_id TEXT,
        okx_order_id_b TEXT,
        
        FOREIGN KEY(signal_id) REFERENCES bot_signals(id)
    );
    """)
    
    conn.commit()
    conn.close()
    print("✅ Signal Tracker DB Initialized.")

# --- UTILS ---
def parse_signal_reason(reason_text):
    try:
        return json.loads(reason_text)
    except:
        return {}

def calculate_metrics(entry_price, current_price, highest, lowest, signal_type):
    """
    MFE (Maximum Favorable Excursion) / MAE (Maximum Adverse Excursion),
    expresados como % de entry_price, usando el highest/lowest acumulado
    desde la entrada (actualizado incrementalmente en process_active_signals
    y reconciliado al cierre via backfill_signal_stats).

    LONG:  favorable = precio subiendo (highest), adverso = precio bajando (lowest)
    SHORT: favorable = precio bajando (lowest),  adverso = precio subiendo (highest)
    """
    if not entry_price or entry_price <= 0:
        return 0.0, 0.0

    highest = highest if highest is not None else entry_price
    lowest = lowest if lowest is not None else entry_price

    if signal_type == "ENTRY_SHORT":
        mfe = ((entry_price - lowest) / entry_price) * 100
        mae = ((highest - entry_price) / entry_price) * 100
    else:
        # ENTRY_LONG (y fallback para tipos legacy como "BUY")
        mfe = ((highest - entry_price) / entry_price) * 100
        mae = ((entry_price - lowest) / entry_price) * 100

    # La excursión es por definición >= 0; el max() cubre ruido de redondeo.
    return round(max(mfe, 0.0), 4), round(max(mae, 0.0), 4)

def get_latest_price(cursor, asset_id):
    cursor.execute("""
        SELECT close, timestamp FROM prices_minute 
        WHERE asset_id = ? 
        ORDER BY timestamp DESC LIMIT 1
    """, (asset_id,))
    return cursor.fetchone()



def backfill_signal_stats(conn, signal_id, asset_id, entry_time_str):
    """
    Query historical price data to find the TRUE Highest/Lowest price 
    since entry, for accurate MFE/MAE on imported signals.
    """
    cursor = conn.cursor()
    cursor.execute("""
        SELECT MAX(high) as highest, MIN(low) as lowest
        FROM prices_minute
        WHERE asset_id = ? AND timestamp >= ?
    """, (asset_id, entry_time_str))
    
    row = cursor.fetchone()
    if row and row['highest'] is not None:
        return row['highest'], row['lowest']
    return None, None

def process_active_signals(conn):
    cursor = conn.cursor()
    
    # 1. Fetch ACTIVE executed signals only (avoid tracking blocked/pending/non-executed)
    cursor.execute("""
        SELECT *
        FROM signal_performance
        WHERE status = 'ACTIVE'
          AND execution_type IN ('DAY_MODE', 'SWING_MODE')
          AND (okx_order_id IS NOT NULL OR okx_order_id_b IS NOT NULL)
    """)
    active_signals = cursor.fetchall()
    
    if not active_signals:
        return
    
    print(f"🔄 Updating {len(active_signals)} active signals...")
    
    for row in active_signals:
        sig_id = row['signal_id']
        asset_id = row['asset_id']
        entry_price = row['entry_price']
        sl = row['sl_price']
        tp1 = row['tp1_price']
        tp2 = row['tp2_price']
        # If TP2 is disabled (e.g. TP1_ONLY), use TP1 as win target.
        win_target = tp2 if (tp2 is not None and float(tp2) > 0) else tp1
        signal_type = row['signal_type']
        entry_time_str = row['entry_time']
        
        # Get Latest Price
        price_row = get_latest_price(cursor, asset_id)
        if not price_row:
            continue
            
        current_price = price_row['close']
        last_update = price_row['timestamp']
        
        # Update High/Low
        new_high = max(row['highest_price'] or -999999, current_price)
        new_low = min(row['lowest_price'] or 999999, current_price)
        
        # Check Exit Conditions
        status = 'ACTIVE'
        outcome = None
        closed_at = None
        
        # Timeout Check
        try:
            entry_dt = datetime.fromisoformat(entry_time_str)
            now_dt = datetime.utcnow() # Assuming UTC DB timestamps
            duration_minutes = (now_dt - entry_dt).total_seconds() / 60
        except:
             duration_minutes = 0

        # Logic
        if signal_type == "ENTRY_LONG":
            if current_price <= sl:
                status = 'CLOSED'
                outcome = 'SL_HIT'
                # Freeze price at SL level since we hit it
                current_price = sl 
            elif win_target and current_price >= win_target:
                status = 'CLOSED'
                outcome = 'TP_HIT'
                # Freeze price at target level
                current_price = win_target
        elif signal_type == "ENTRY_SHORT":
            if current_price >= sl:
                status = 'CLOSED'
                outcome = 'SL_HIT'
                # Freeze price at SL level
                current_price = sl
            elif win_target and current_price <= win_target:
                status = 'CLOSED'
                outcome = 'TP_HIT'
                # Freeze price at target level
                current_price = win_target
                
        if status == 'ACTIVE' and duration_minutes > TIMEOUT_MINUTES:
             status = 'CLOSED'
             outcome = 'TIMEOUT'
        
        if status == 'CLOSED':
            closed_at = datetime.utcnow().isoformat()
            
        if status == 'CLOSED':
            closed_at = datetime.utcnow().isoformat()
            
            # FINAL CHECK: If we just closed it, ensure High/Low reflects the entire history 
            # (including the backfill check if we missed minutes between polls)
            hist_high, hist_low = backfill_signal_stats(conn, sig_id, asset_id, entry_time_str)
            if hist_high is not None:
                new_high = max(new_high, hist_high)
                new_low = min(new_low, hist_low)
            
        # Calc Metrics
        mfe, mae = calculate_metrics(entry_price, current_price, new_high, new_low, signal_type)
        
        # Update DB
        cursor.execute("""
            UPDATE signal_performance SET
                current_price = ?,
                highest_price = ?,
                lowest_price = ?,
                mfe_pct = ?,
                mae_pct = ?,
                status = ?,
                outcome = ?,
                closed_at = ?
            WHERE signal_id = ?
        """, (current_price, new_high, new_low, mfe, mae, status, outcome, closed_at, sig_id))
        
        if status == 'CLOSED':
            print(f"🏁 Signal {sig_id} CLOSED: {outcome} | High: {new_high} | Low: {new_low}")

    conn.commit()

# def import_new_signals(conn):
#     cursor = conn.cursor()
#     
#     # Find last imported signal ID
#     cursor.execute("SELECT MAX(signal_id) FROM signal_performance")
#     last_id = cursor.fetchone()[0] or 0
#     
#     # Fetch NEW signals from main table
#     # Only fetch signals that have JSON reason_text with TP/SL info
#     cursor.execute("""
#         SELECT b.id, b.asset_id, b.signal, b.timestamp, b.reason_text, a.symbol 
#         FROM bot_signals b
#         JOIN assets a ON b.asset_id = a.id
#         WHERE b.id > ? AND b.confidence >= 0.5
#         ORDER BY b.id ASC
#     """, (last_id,))
#     
#     new_signals = cursor.fetchall()
#     
#     count = 0
#     for sig in new_signals:
#         reason_data = parse_signal_reason(sig['reason_text'])
#         
#         # Only process if we have price data schema in JSON
#         if 'price' not in reason_data or 'sl' not in reason_data:
#             continue
#             
#         try:
#             entry = float(reason_data.get('price', 0))
#             sl = float(reason_data.get('sl', 0))
#             tp1 = float(reason_data.get('tp1', 0))
#             tp2 = float(reason_data.get('tp2', 0))
#             tp3 = float(reason_data.get('tp3', 0))
#             
#             # Convert signal names if needed
#             s_type = sig['signal']
#             if s_type == 'LONG': s_type = 'ENTRY_LONG'
#             if s_type == 'SHORT': s_type = 'ENTRY_SHORT'
            
#             # Extract executed size explicitly
#             pos_size = float(reason_data.get('executed_size_usd', 0))

#             # Initial Insert
#             cursor.execute("""
#                 INSERT INTO signal_performance 
#                 (signal_id, asset_id, symbol, signal_type, entry_time, entry_price, sl_price, tp1_price, tp2_price, tp3_price, highest_price, lowest_price, current_price, position_size_usd)
#                 VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
#             """, (
#                 sig['id'], sig['asset_id'], sig['symbol'], s_type, sig['timestamp'],
#                 entry, sl, tp1, tp2, tp3,
#                 entry, entry, entry, pos_size
#             ))
#             
#             # IMMEDIATE BACKFILL: Check if we have history for this signal already
#             # This fixes "MFE=0" for signals imported late
#             hist_high, hist_low = backfill_signal_stats(conn, sig['id'], sig['asset_id'], sig['timestamp'])
#             
#             if hist_high is not None:
#                  # Update immediately
#                  mfe, mae = calculate_metrics(entry, entry, hist_high, hist_low, s_type)
#                  cursor.execute("""
#                     UPDATE signal_performance 
#                     SET highest_price=?, lowest_price=?, mfe_pct=0, mae_pct=0
#                     WHERE signal_id=?
#                  """, (hist_high, hist_low, sig['id']))
#             
#             count += 1
#             
#         except Exception as e:
#             print(f"⚠️ Failed to import signal {sig['id']}: {e}")
#             
#     if count > 0:
#         conn.commit()
#         print(f"📥 Imported {count} new signals.")

def run_loop():
    print("🚀 Signal Tracker Worker Started.")
    init_db()
    
    while True:
        conn = None
        try:
            conn = get_db_connection()
            # import_new_signals(conn) # DEPRECATED: Created by worker_bot now
            process_active_signals(conn)
        except Exception as e:
            print(f"💥 Error in main loop: {e}")
        finally:
            if conn is not None:
                conn.close()

        time.sleep(POLL_INTERVAL_SECONDS)

if __name__ == "__main__":
    run_loop()
