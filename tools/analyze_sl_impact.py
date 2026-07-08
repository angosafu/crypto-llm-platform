
import sqlite3
import sqlite3
# import pandas as pd
import sys
import os
import ccxt

# Add root to path
sys.path.append(os.getcwd())

from worker.okx_client import OKXClient

def analyze():
    print("🔍 Analyzing last 20 DAY_MODE signals...")
    
    conn = sqlite3.connect('cryptodb.sqlite')
    
    query = """
    SELECT 
        signal_id, symbol, signal_type, entry_price, sl_price, entry_time, status, outcome
    FROM signal_performance 
    WHERE execution_type = 'DAY_MODE' 
    ORDER BY entry_time DESC 
    LIMIT 20
    """
    
    cursor = conn.cursor()
    cursor.execute(query)
    rows = cursor.fetchall()
    
    if not rows:
        print("No DAY_MODE signals found.")
        return

    print(f"📉 Found {len(rows)} signals. Fetching current prices...")
    
    # Init OKX for prices
    try:
        okx = OKXClient()
    except:
        print("Could not init OKX Client. Using DB prices?")
        okx = None
        
    results = []
    
    for r in rows:
        sig_id, symbol, side, entry, sl, time, status, outcome = r
        
        # Determine direction
        is_long = "LONG" in side
        
        # Get Current Price
        curr_price = entry # Default
        if okx:
            try:
                ticker = okx.exchange.fetch_ticker(f"{symbol.replace('USDT','')}-USDT-SWAP")
                curr_price = float(ticker['last'])
            except:
                pass
        
        # Calculate Original Risk %
        risk_pct = abs(entry - sl) / entry
        
        # Hypothetical PnL if held
        if is_long:
            hypo_pnl = (curr_price - entry) / entry
        else:
            hypo_pnl = (entry - curr_price) / entry
            
        hypo_pnl_pct = hypo_pnl * 100
        
        # Would it be saved by 0.4% floor?
        saved_by_floor = False
        if outcome == 'SL_HIT' and risk_pct < 0.004:
            # Check if price actually went against heavily
            # Hard to know EXACT lowest/highest point without minute history, 
            # but we can see if current status is profitable.
            saved_by_floor = True
            
        results.append({
            "Symbol": symbol,
            "Side": "LONG" if is_long else "SHORT",
            "Entry": entry,
            "Orig SL": sl,
            "Risk %": f"{risk_pct*100:.2f}%",
            "Outcome": outcome if outcome else status,
            "Curr Price": curr_price,
            "Hypo PnL %": f"{hypo_pnl_pct:.2f}%",
            "Comment": "Was Tight (<0.4%)" if risk_pct < 0.004 else "Normal Risk"
        })
        
    # Print Table
    import tabulate
    # Fallback if tabulate missing
    print(f"{'Symbol':<10} {'Side':<6} {'Entry':<10} {'Risk %':<8} {'Outcome':<10} {'Hypo PnL':<10} {'Comment'}")
    print("-" * 80)
    for res in results:
        print(f"{res['Symbol']:<10} {res['Side']:<6} {res['Entry']:<10} {res['Risk %']:<8} {res['Outcome']:<10} {res['Hypo PnL %']:<10} {res['Comment']}")

if __name__ == "__main__":
    analyze()
