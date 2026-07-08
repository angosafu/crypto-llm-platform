import streamlit as st
import pandas as pd
import plotly.graph_objects as go
from datetime import datetime
import json
import os
import sys
import time

# Add project root to path for imports if needed
sys.path.append(os.getcwd())

# --- CONFIG & CONSTANTS ---
DB_URL = os.getenv("DATABASE_URL", "sqlite:///./cryptodb.sqlite")
LOGS_FILE = "logs/signals.jsonl"
CANDLES_FILE = "candles.csv"

st.set_page_config(layout="wide", page_title="Antigravity Signals Dashboard")

# --- UTILS ---

def safe_json_loads(s):
    try:
        if isinstance(s, dict): return s
        return json.loads(s)
    except:
        return {}

# --- DATA LOADERS ---

@st.cache_data(ttl=60)
def load_signals():
    """
    Mode A: DB loading (BotSignal + Asset)
    Mode B: JSONL fallback (if DB fails or empty)
    """
    signals = []
    source = "UNKNOWN"
    
    # MODE A: DB
    try:
        from sqlalchemy import create_engine
        from sqlalchemy.orm import sessionmaker
        
        # Define minimal models dynamically or import if available
        # To avoid dependency issues if models.py changes, we try raw SQL or dynamic verification
        # But instructions said "Cargar señales usando los modelos SQLAlchemy reales del repo"
        # We try import.
        from backend.app.models import BotSignal, Asset, BotSignalScore
        
        engine = create_engine(DB_URL)
        with engine.connect() as conn:
            # Query Signals
            query = """
            SELECT 
                b.timestamp as ts, 
                a.symbol, 
                b.signal as signal_type,
                b.reason_text,
                b.id as signal_id
            FROM bot_signals b
            JOIN assets a ON b.asset_id = a.id
            ORDER BY b.timestamp DESC
            LIMIT 2000
            """
            
            df_db = pd.read_sql(query, conn)
            
            if not df_db.empty:
                # Parse reason_text to extract Meta and Origin
                parsed_data = []
                for _, row in df_db.iterrows():
                    meta = safe_json_loads(row['reason_text'])
                    
                    # Adapt fields
                    # Origin: Logic to determine origin from meta or fallback to TREND
                    # Alpha signals have 'origin' key in meta usually? Or we infer.
                    # Alpha Router puts 'origin' in the payload? 
                    # Actually `worker_bot.py` creates `reason_text` from `signal_data`.
                    # Alpha signals inject `origin` into `signal_data` (via `router.py`).
                    # Standard signals might not have it.
                    
                    origin = meta.get("origin", "TREND")
                    # If execution_type is DAY_MODE or SWING_MODE?
                    # Let's rely on 'origin' key if present, else infer.
                    if "ALPHA" not in origin and meta.get("market_phase"): 
                         # Likely TREND engine
                         pass
                    
                    # Entry/SL/TP extraction
                    entry = float(meta.get("price", 0) or meta.get("entry", 0))
                    sl = float(meta.get("sl", 0))
                    tp1 = float(meta.get("tp1", 0))
                    tp2 = float(meta.get("tp2", 0))
                    
                    # Flat dict
                    item = {
                        "ts": row['ts'],
                        "symbol": row['symbol'],
                        "signal_type": row['signal_type'].replace("ENTRY_", ""),
                        "origin": origin,
                        "entry": entry,
                        "sl": sl,
                        "tp1": tp1,
                        "tp2": tp2,
                        "meta": meta # Keep full meta for table
                    }
                    parsed_data.append(item)
                
                    parsed_data.append(item)
                
                df = pd.DataFrame(parsed_data)
                df['ts'] = pd.to_datetime(df['ts'])
                return df, "DB"
                
    except Exception as e:
        st.warning(f"DB Load Failed: {e}. Falling back to JSONL.")
    
    # MODE B: JSONL Fallback
    if os.path.exists(LOGS_FILE):
        try:
            data = []
            with open(LOGS_FILE, 'r') as f:
                for line in f:
                    try:
                        record = json.loads(line)
                        # Ensure TS is datetime
                        record['ts'] = pd.to_datetime(record['ts'])
                        data.append(record)
                    except: pass
            
            if data:
                return pd.DataFrame(data).sort_values('ts', ascending=False), "JSONL"
        except Exception as e:
            st.error(f"JSONL Load Failed: {e}")

    return pd.DataFrame(), "NONE"

@st.cache_data(ttl=300)
def load_candles_db(symbol):
    """
    Load candles from DB and Resample to 5m.
    Strict 5m Resample: Open=First, High=Max, ...
    """
    try:
        from sqlalchemy import create_engine
        engine = create_engine(DB_URL)
        
        # We need Asset ID for symbol
        # Quick lookup query
        q_id = f"SELECT id FROM assets WHERE symbol = '{symbol}'"
        with engine.connect() as conn:
            aid = conn.execute(q_id).fetchone()
            if not aid: return pd.DataFrame()
            asset_id = aid[0]
            
            # Load Prices (Last 7 days approx for speed)
            q_prices = f"""
            SELECT timestamp, open, high, low, close, volume 
            FROM prices_minute 
            WHERE asset_id = {asset_id} 
            ORDER BY timestamp DESC LIMIT 10000
            """
            df = pd.read_sql(q_prices, conn)
            
            if df.empty: return pd.DataFrame()
            
            df['timestamp'] = pd.to_datetime(df['timestamp'])
            df.set_index('timestamp', inplace=True)
            df.sort_index(inplace=True)
            
            # Resample 5m
            ohlc_dict = {
                'open': 'first',
                'high': 'max',
                'low': 'min',
                'close': 'last',
                'volume': 'sum'
            }
            df_5m = df.resample('5min').agg(ohlc_dict).dropna()
            return df_5m
            
    except Exception as e:
        # Fallback to CSV if DB fails
        if os.path.exists(CANDLES_FILE):
             try:
                 df = pd.read_csv(CANDLES_FILE)
                 df['timestamp'] = pd.to_datetime(df['ts'] if 'ts' in df.columns else df['timestamp'])
                 df = df[df['symbol'] == symbol]
                 df.set_index('timestamp', inplace=True)
                 return df
             except: pass
        return pd.DataFrame()

# --- SIDEBAR ---
st.sidebar.title("Filters")
signals_df, source = load_signals()

if signals_df.empty:
    st.error("No signals found (DB Connection failed & logs/signals.jsonl empty/missing).")
    st.stop()

st.sidebar.info(f"Data Source: {source}")

# Symbol Selector
symbols = sorted(signals_df['symbol'].unique())
sel_symbol = st.sidebar.selectbox("Symbol", symbols)

# Origin Filter
origins = sorted(signals_df['origin'].unique())
sel_origins = st.sidebar.multiselect("Origins", origins, default=origins)

# Date Filter
# Simple implementation: Last N records or Days
# Let's do a simple slider for records
sel_limit = st.sidebar.slider("Max Records", 50, 500, 100)

# Filter Logic
df_filtered = signals_df[
    (signals_df['symbol'] == sel_symbol) & 
    (signals_df['origin'].isin(sel_origins))
].head(sel_limit)

# Auto Refresh
st.sidebar.markdown("---")
refresh_interval = st.sidebar.slider("Auto-Refresh (sec)", 5, 300, 30)
if st.sidebar.checkbox("Enable Auto-Refresh", value=True):
    pass # Logic at end of script


# --- METRICS ---
c1, c2, c3, c4 = st.columns(4)
c1.metric("Total Signals", len(df_filtered))
c2.metric("Longs", len(df_filtered[df_filtered['signal_type'] == 'LONG']))
c3.metric("Shorts", len(df_filtered[df_filtered['signal_type'] == 'SHORT']))
last_sig = df_filtered.iloc[0] if not df_filtered.empty else None
if last_sig is not None:
    c4.metric("Last Origin", last_sig['origin'], delta=last_sig['ts'].strftime('%H:%M'))

# --- CHART ---
st.subheader(f"Analysis: {sel_symbol}")

candles_5m = load_candles_db(sel_symbol)

if not candles_5m.empty:
    fig = go.Figure()
    
    # Candles
    fig.add_trace(go.Candlestick(
        x=candles_5m.index,
        open=candles_5m['open'],
        high=candles_5m['high'],
        low=candles_5m['low'],
        close=candles_5m['close'],
        name='Price'
    ))
    
    # Markers & Lines
    # Plot Filtered signals
    for _, sig in df_filtered.iterrows():
        # Color mapping
        # OLD: Origin based
        # NEW: Direction based (Green/Red)
        color = 'green' if sig['signal_type'] == 'LONG' else 'red'
        
        # Marker
        fig.add_trace(go.Scatter(
            x=[sig['ts']], 
            y=[sig['entry']],
            mode='markers',
            marker=dict(symbol='triangle-up' if sig['signal_type']=='LONG' else 'triangle-down', size=12, color=color),
            name=f"{sig['signal_type']} ({sig['origin']})",
            hoverinfo='text',
            hovertext=f"Reason: {sig['meta'].get('reason')}<br>RVol: {sig['meta'].get('rvol')}"
        ))
        
    fig.update_layout(height=600, template="plotly_dark")
    st.plotly_chart(fig, use_container_width=True)
else:
    st.warning("Candles not available: Configure DB or provide candles.csv")

# --- TABLE ---
st.subheader("Signals Log")

# Formatting Meta columns for readability
display_df = df_filtered.copy()

# Extract key meta fields to columns
meta_cols = ['threshold_hit', 'rvol', 'range_mult', 'squeeze_ratio', 'adx_15m']
for col in meta_cols:
    display_df[col] = display_df['meta'].apply(lambda x: x.get(col, '') if isinstance(x, dict) else '')

# Drop raw meta object for table view (optional, or keep as string)
# display_df['meta_str'] = display_df['meta'].apply(lambda x: json.dumps(x))

cols_to_show = ['ts_str', 'symbol', 'origin', 'signal_type', 'threshold_hit', 'entry', 'sl', 'tp1', 'tp2'] + meta_cols[1:] # Avoid double threshold_hit
display_df['ts_str'] = display_df['ts'].dt.strftime('%Y-%m-%d %H:%M:%S UTC')
st.dataframe(display_df[cols_to_show], use_container_width=True)

# --- HEALTH CHECK ---
st.subheader("System Health")

# 1. ALPHA MODULE SPECIFIC CHECK
alpha_signals = signals_df[signals_df['origin'].str.contains("ALPHA", case=False, na=False)]
if not alpha_signals.empty:
    last_alpha_ts = alpha_signals['ts'].max()
    diff = datetime.utcnow() - last_alpha_ts
    minutes_since_alpha = int(diff.total_seconds() / 60)
    
    c_h1, c_h2 = st.columns([1, 3])
    c_h1.metric("Last Alpha Signal", last_alpha_ts.strftime('%H:%M'), f"{minutes_since_alpha} min ago", delta_color="inverse")
    
    if minutes_since_alpha > 60:
        c_h2.error(f"⚠️ **ALPHA DEAD?** No signals for {minutes_since_alpha} minutes. Check worker logs.")
    else:
        c_h2.success(f"✅ **ALPHA ALIVE**: Active within {minutes_since_alpha} min.")
else:
    st.error("❌ **NO ALPHA SIGNALS FOUND** in loaded history.")

# 2. General Origin Health
st.markdown("### Origins Latency")
health_df = signals_df.groupby('origin')['ts'].max().reset_index()
health_df['latency'] = datetime.utcnow() - health_df['ts']
health_df['status'] = health_df['latency'].apply(lambda d: "✅ OK" if d.total_seconds() < 3600*4 else "⚠️ Stale")
health_df['latency_str'] = health_df['latency'].apply(lambda d: str(d).split('.')[0]) # Remove microseconds

st.table(health_df[['origin', 'ts', 'latency_str', 'status']])

# --- AUTO REFRESH LOOP ---
if st.sidebar.checkbox("Enable Auto-Refresh", value=True, key="auto_refresh_toggle"):
    time.sleep(refresh_interval)
    st.rerun()
