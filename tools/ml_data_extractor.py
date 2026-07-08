import os
import sqlite3
import pandas as pd
from datetime import datetime

DB_PATH = "cryptodb.sqlite"
OUTPUT_PATH = "data/ml_dataset.csv"

def extract_ml_data():
    if not os.path.exists(DB_PATH):
        print(f"Error: Base de datos no encontrada en {DB_PATH}")
        return

    os.makedirs("data", exist_ok=True)
    
    print("Conectando a la base de datos...")
    conn = sqlite3.connect(DB_PATH)

    # Consulta principal para obtener los trades cerrados
    query = """
    SELECT 
        sp.signal_id,
        sp.symbol,
        sp.signal_type,
        sp.execution_type,
        sp.entry_time,
        sp.entry_price,
        sp.sl_price,
        sp.tp1_price,
        sp.highest_price,
        sp.lowest_price,
        sp.mfe_pct,
        sp.mae_pct,
        sp.status,
        sp.outcome,
        sp.closed_at,
        bs.confidence,
        bs.timestamp as signal_timestamp
    FROM signal_performance sp
    JOIN bot_signals bs ON sp.signal_id = bs.id
    WHERE sp.status = 'CLOSED' AND sp.outcome IN ('TP_HIT', 'SL_HIT')
    """
    
    print("Extrayendo resultados de trades (Labels)...")
    df_trades = pd.read_sql_query(query, conn)
    
    if df_trades.empty:
        print("No hay trades completados para exportar.")
        conn.close()
        return
        
    print(f"Encontrados {len(df_trades)} trades cerrados.")

    # Filtro de calidad: descartar filas con precios en 0 (visto en activos de
    # precio muy chico, ej. SHIBUSDT, donde entry_price/sl_price/tp1_price
    # quedaron en 0.0 pese a tener highest_price/lowest_price reales) — con
    # precio 0 cualquier feature derivada de ratio/porcentaje es inválida.
    before = len(df_trades)
    df_trades = df_trades[
        (df_trades['entry_price'] > 0)
        & (df_trades['sl_price'] > 0)
        & (df_trades['tp1_price'] > 0)
    ]
    dropped = before - len(df_trades)
    if dropped:
        print(f"Descartadas {dropped} filas con entry_price/sl_price/tp1_price <= 0.")

    # Extraer los scores individuales (Features de entrada)
    print("Extrayendo scores de confluencia (Features)...")
    scores_query = """
    SELECT signal_id, component, score
    FROM bot_signal_scores
    """
    df_scores = pd.read_sql_query(scores_query, conn)
    
    # Pivotear los scores para que cada componente sea una columna
    if not df_scores.empty:
        df_scores_pivot = df_scores.pivot(index='signal_id', columns='component', values='score').fillna(0)
        df_scores_pivot.columns = [f"score_{c.replace(' ', '_').lower()}" for c in df_scores_pivot.columns]
        
        # Unir los scores con los trades
        df_final = df_trades.merge(df_scores_pivot, left_on='signal_id', right_index=True, how='left')
    else:
        df_final = df_trades
        
    # Calcular algunas variables adicionales de interés
    df_final['trade_duration_mins'] = (pd.to_datetime(df_final['closed_at']) - pd.to_datetime(df_final['entry_time'])).dt.total_seconds() / 60.0
    
    # Target Binario: 1 si fue TP, 0 si fue SL
    df_final['target_success'] = (df_final['outcome'] == 'TP_HIT').astype(int)

    # ------------------------------------------------------------------
    # NUEVO: EXTRAER Y CALCULAR INDICADORES BRUTOS (RSI, EMA, etc.)
    # ------------------------------------------------------------------
    print("Extrayendo precios históricos para calcular indicadores brutos...")
    prices_query = """
    SELECT a.symbol, p.timestamp, p.close, p.high, p.low
    FROM prices_minute p
    JOIN assets a ON p.asset_id = a.id
    ORDER BY a.symbol, p.timestamp
    """
    df_prices = pd.read_sql_query(prices_query, conn, parse_dates=['timestamp'])
    
    if not df_prices.empty:
        print("Calculando RSI y EMAs de forma vectorizada...")
        
        # Calcular RSI(14)
        def calc_rsi(group, window=14):
            delta = group['close'].diff()
            gain = (delta.where(delta > 0, 0)).rolling(window=window).mean()
            loss = (-delta.where(delta < 0, 0)).rolling(window=window).mean()
            rs = gain / loss
            return 100 - (100 / (1 + rs))

        df_prices['RSI_14'] = df_prices.groupby('symbol', group_keys=False).apply(calc_rsi)
        
        # Calcular EMAs
        df_prices['EMA_9'] = df_prices.groupby('symbol')['close'].transform(lambda x: x.ewm(span=9, adjust=False).mean())
        df_prices['EMA_21'] = df_prices.groupby('symbol')['close'].transform(lambda x: x.ewm(span=21, adjust=False).mean())
        df_prices['EMA_200'] = df_prices.groupby('symbol')['close'].transform(lambda x: x.ewm(span=200, adjust=False).mean())
        
        # Unir indicadores al dataset final basándonos en symbol y timestamp
        df_final['signal_timestamp'] = pd.to_datetime(df_final['signal_timestamp'])
        
        # Redondear timestamps al minuto para que coincidan (por si hay desfases de milisegundos)
        df_final['merge_time'] = df_final['signal_timestamp'].dt.floor('Min')
        df_prices['merge_time'] = df_prices['timestamp'].dt.floor('Min')
        
        print("Uniendo indicadores técnicos al dataset principal...")
        df_final = df_final.merge(
            df_prices[['symbol', 'merge_time', 'RSI_14', 'EMA_9', 'EMA_21', 'EMA_200', 'close']], 
            on=['symbol', 'merge_time'], 
            how='left'
        )
        
        # Cleanup column
        df_final.drop(columns=['merge_time'], inplace=True)
        # Renombrar close como signal_close_price
        df_final.rename(columns={'close': 'signal_close_price'}, inplace=True)
    
    # Guardar a CSV
    print(f"Guardando dataset ampliado en {OUTPUT_PATH}...")
    df_final.to_csv(OUTPUT_PATH, index=False)
    print("¡Extracción completada con éxito! El archivo está listo para ser procesado por XGBoost.")
    
    conn.close()

if __name__ == "__main__":
    extract_ml_data()
