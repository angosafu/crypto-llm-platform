"""
Fase 2 audit: cuántas señales SIGNAL_ONLY_SUB80 (bloqueadas por confianza <80%)
habrían terminado en TP si se hubieran ejecutado.

Replica exactamente la misma lógica de cierre que tools/signal_tracker_worker.py
process_active_signals() (SL/TP por precio de cierre de minuto, win_target =
tp2 si tp2>0 si no tp1, timeout 24h) para que el resultado sea comparable con
los outcomes reales de señales SI ejecutadas.

Solo lectura: no modifica cryptodb.sqlite.
"""
import sqlite3
from datetime import datetime, timedelta

DB_PATH = "cryptodb.sqlite"
TIMEOUT_MINUTES = 60 * 24


def simulate(entry_time, entry_price, sl, tp1, tp2, signal_type, prices):
    """prices: list of (timestamp_str, close) sorted ascending, already filtered to
    asset_id and timestamp > entry_time."""
    win_target = tp2 if (tp2 is not None and tp2 > 0) else tp1
    entry_dt = datetime.fromisoformat(entry_time)
    deadline = entry_dt + timedelta(minutes=TIMEOUT_MINUTES)

    for ts_str, close in prices:
        ts = datetime.fromisoformat(ts_str)
        if ts > deadline:
            return "TIMEOUT", None
        if signal_type == "ENTRY_LONG":
            if close <= sl:
                return "SL_HIT", ts
            if win_target and close >= win_target:
                return "TP_HIT", ts
        else:  # ENTRY_SHORT
            if close >= sl:
                return "SL_HIT", ts
            if win_target and close <= win_target:
                return "TP_HIT", ts
    return "NO_DATA_YET", None


def main():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()

    cur.execute("""
        SELECT signal_id, asset_id, symbol, signal_type, entry_time,
               entry_price, sl_price, tp1_price, tp2_price
        FROM signal_performance
        WHERE execution_type = 'SIGNAL_ONLY_SUB80'
          AND signal_type IN ('ENTRY_LONG', 'ENTRY_SHORT')
          AND entry_price > 0 AND sl_price > 0
        ORDER BY entry_time ASC
    """)
    rows = cur.fetchall()
    print(f"Total señales SIGNAL_ONLY_SUB80 a simular: {len(rows)}")

    # Cache price series per asset_id to avoid re-querying per signal
    price_cache = {}

    def get_prices(asset_id, start_ts):
        key = asset_id
        if key not in price_cache:
            cur2 = conn.cursor()
            cur2.execute("""
                SELECT timestamp, close FROM prices_minute
                WHERE asset_id = ?
                ORDER BY timestamp ASC
            """, (asset_id,))
            price_cache[key] = cur2.fetchall()
        return price_cache[key]

    results = {}
    detail_rows = []
    for r in rows:
        all_prices = get_prices(r["asset_id"], r["entry_time"])
        # Binary-search-ish: filter to after entry_time (simple linear ok given cache reuse)
        entry_time = r["entry_time"]
        future_prices = [(ts, c) for ts, c in all_prices if ts > entry_time]
        outcome, hit_ts = simulate(
            entry_time, r["entry_price"], r["sl_price"], r["tp1_price"], r["tp2_price"],
            r["signal_type"], future_prices
        )
        results[outcome] = results.get(outcome, 0) + 1
        detail_rows.append((r["symbol"], entry_time, r["signal_type"], outcome))

    print("\n=== Resultado hipotético (SIGNAL_ONLY_SUB80) ===")
    total = len(rows)
    for outcome, count in sorted(results.items(), key=lambda x: -x[1]):
        print(f"{outcome:15s} {count:6d}  ({count/total*100:.1f}%)")

    tp = results.get("TP_HIT", 0)
    sl = results.get("SL_HIT", 0)
    to = results.get("TIMEOUT", 0)
    decided = tp + sl
    if decided:
        print(f"\nWin rate (TP / (TP+SL)), excluyendo timeout/no-data: {tp/decided*100:.1f}% (n={decided})")

    # Breakdown by symbol
    print("\n=== Por símbolo (top 15 por volumen) ===")
    by_symbol = {}
    for symbol, _, _, outcome in detail_rows:
        by_symbol.setdefault(symbol, {}).setdefault(outcome, 0)
        by_symbol[symbol][outcome] += 1
    for symbol, counts in sorted(by_symbol.items(), key=lambda x: -sum(x[1].values()))[:15]:
        tp_s = counts.get("TP_HIT", 0)
        sl_s = counts.get("SL_HIT", 0)
        to_s = counts.get("TIMEOUT", 0)
        nd_s = counts.get("NO_DATA_YET", 0)
        dec_s = tp_s + sl_s
        wr = f"{tp_s/dec_s*100:.0f}%" if dec_s else "n/a"
        print(f"{symbol:15s} n={sum(counts.values()):4d}  TP={tp_s:4d} SL={sl_s:4d} TIMEOUT={to_s:4d} NO_DATA={nd_s:3d}  win_rate={wr}")

    conn.close()


if __name__ == "__main__":
    main()
