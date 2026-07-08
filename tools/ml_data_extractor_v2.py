"""
Punto 5 (2026-07-07): extractor de dataset para el módulo predictivo v2.

Paralelo a tools/ml_data_extractor.py, que queda congelado sin tocar (para
poder reproducir el modelo v1 tal cual). Corrige dos cosas respecto a v1:

1. Filtra execution_type='SWING_MODE' — v1 no filtraba por execution_type y
   mezclaba DAY_MODE/STANDARD (motor dormido) con SWING_MODE (el único motor
   en vivo), lo que hoy comprobamos que invierte conclusiones (ver
   tools/analyze_hard_filters_predictive_value.py).
2. Primer alcance de features: solo las 3 validadas hoy con datos reales
   (RSI direccional, distancia % a VWAP, hora UTC de riesgo) — no se pivotea
   bot_signal_scores (los componentes de confluencia, ya comprobados sin
   valor predictivo, AUC~0.50). Se extraen directamente de reason_text
   (rsi, price, vwap) + bs.timestamp, con la misma lógica ya usada en
   tools/analyze_hard_filters_predictive_value.py.

Guarda entry_time explícito para el split cronológico de ml_train_model_v2.py.

Solo lectura: no modifica cryptodb.sqlite.
"""
import os
import sqlite3
import json
import pandas as pd

DB_PATH = "cryptodb.sqlite"
OUTPUT_PATH = "data/ml_dataset_v2.csv"

HARD_KILL_HOURS = {0, 1, 7, 9, 16, 17, 22, 23}  # incluye los agregados 2026-07-07


def rsi_directional(signal_type, rsi):
    if rsi is None:
        return None
    return rsi if signal_type == "ENTRY_LONG" else (100 - rsi)


def vwap_extension(signal_type, price, vwap):
    if not price or not vwap:
        return None
    if signal_type == "ENTRY_LONG":
        return (price - vwap) / vwap * 100
    return (vwap - price) / vwap * 100


def extract_ml_data_v2():
    if not os.path.exists(DB_PATH):
        print(f"Error: Base de datos no encontrada en {DB_PATH}")
        return

    os.makedirs("data", exist_ok=True)
    conn = sqlite3.connect(DB_PATH)

    query = """
    SELECT
        sp.signal_id, sp.symbol, sp.signal_type, sp.execution_type,
        sp.entry_time, sp.entry_price, sp.sl_price, sp.tp1_price,
        sp.status, sp.outcome, sp.closed_at,
        bs.confidence, bs.timestamp as signal_timestamp, bs.reason_text
    FROM signal_performance sp
    JOIN bot_signals bs ON sp.signal_id = bs.id
    WHERE sp.status = 'CLOSED'
      AND sp.outcome IN ('TP_HIT', 'SL_HIT')
      AND sp.execution_type = 'SWING_MODE'
      AND sp.entry_price > 0 AND sp.sl_price > 0 AND sp.tp1_price > 0
    """
    df = pd.read_sql_query(query, conn)
    print(f"Trades SWING_MODE cerrados (TP_HIT/SL_HIT) con precios válidos: {len(df)}")

    if df.empty:
        print("Dataset vacío tras el filtro de SWING_MODE.")
        conn.close()
        return

    rsi_dir_vals, vwap_ext_vals, hour_vals, hour_risk_vals = [], [], [], []
    for _, row in df.iterrows():
        try:
            d = json.loads(row["reason_text"]) if row["reason_text"] else {}
        except (json.JSONDecodeError, TypeError):
            d = {}
        st = d.get("signal")
        rsi_dir_vals.append(rsi_directional(st, d.get("rsi")))
        vwap_ext_vals.append(vwap_extension(st, d.get("price"), d.get("vwap")))
        try:
            hour = pd.Timestamp(row["signal_timestamp"]).hour
        except (ValueError, TypeError):
            hour = None
        hour_vals.append(hour)
        hour_risk_vals.append(1 if (hour is not None and hour in HARD_KILL_HOURS) else 0)

    df["rsi_directional"] = rsi_dir_vals
    df["dist_vwap_pct"] = vwap_ext_vals
    df["hour_utc"] = hour_vals
    df["hour_risk_flag"] = hour_risk_vals
    df["target_success"] = (df["outcome"] == "TP_HIT").astype(int)

    df.drop(columns=["reason_text"], inplace=True)
    df.to_csv(OUTPUT_PATH, index=False)
    print(f"Dataset v2 guardado en {OUTPUT_PATH} ({len(df)} filas).")
    print(f"target_success == 1 (TP_HIT): {df['target_success'].sum()} "
          f"({df['target_success'].mean()*100:.1f}%)")

    conn.close()


if __name__ == "__main__":
    extract_ml_data_v2()
