"""
Audit de SIGNAL_ONLY_ASSET_OFF: cuántas señales generadas para símbolos NO
activados para trading real habrían terminado en TP si se hubieran ejecutado.

Mismo método que tools/audit_signal_only_sub80.py: replica la lógica de
cierre de tools/signal_tracker_worker.py (SL/TP por precio de cierre de
minuto, win_target = tp2 si tp2>0 si no tp1, timeout 24h) para que el
resultado sea comparable con los outcomes reales de señales sí ejecutadas.

Este dataset (16k+ señales) es mucho más grande que SIGNAL_ONLY_SUB80 (2.4k)
y da una base cuantitativa por símbolo para decidir el próximo batch de
símbolos a activar (Fase 2, punto 1 del plan de mejora).

Solo lectura: no modifica cryptodb.sqlite.
"""
import sqlite3
from datetime import datetime, timedelta

DB_PATH = "cryptodb.sqlite"
TIMEOUT_MINUTES = 60 * 24


def simulate(entry_time, sl, tp1, tp2, signal_type, prices):
    win_target = tp2 if (tp2 is not None and tp2 > 0) else tp1
    entry_dt = datetime.fromisoformat(entry_time)
    deadline = entry_dt + timedelta(minutes=TIMEOUT_MINUTES)

    for ts_str, close in prices:
        ts = datetime.fromisoformat(ts_str)
        if ts > deadline:
            return "TIMEOUT"
        if signal_type == "ENTRY_LONG":
            if close <= sl:
                return "SL_HIT"
            if win_target and close >= win_target:
                return "TP_HIT"
        else:
            if close >= sl:
                return "SL_HIT"
            if win_target and close <= win_target:
                return "TP_HIT"
    return "NO_DATA_YET"


def main():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()

    cur.execute("""
        SELECT signal_id, asset_id, symbol, signal_type, entry_time,
               entry_price, sl_price, tp1_price, tp2_price
        FROM signal_performance
        WHERE execution_type = 'SIGNAL_ONLY_ASSET_OFF'
          AND signal_type IN ('ENTRY_LONG', 'ENTRY_SHORT')
          AND entry_price > 0 AND sl_price > 0
        ORDER BY entry_time ASC
    """)
    rows = cur.fetchall()
    print(f"Total señales SIGNAL_ONLY_ASSET_OFF a simular: {len(rows)}")

    price_cache = {}

    def get_prices(asset_id):
        if asset_id not in price_cache:
            cur2 = conn.cursor()
            cur2.execute("""
                SELECT timestamp, close FROM prices_minute
                WHERE asset_id = ?
                ORDER BY timestamp ASC
            """, (asset_id,))
            price_cache[asset_id] = cur2.fetchall()
        return price_cache[asset_id]

    by_symbol = {}
    totals = {}
    for r in rows:
        all_prices = get_prices(r["asset_id"])
        future_prices = [(ts, c) for ts, c in all_prices if ts > r["entry_time"]]
        outcome = simulate(r["entry_time"], r["sl_price"], r["tp1_price"], r["tp2_price"],
                            r["signal_type"], future_prices)
        totals[outcome] = totals.get(outcome, 0) + 1
        by_symbol.setdefault(r["symbol"], {}).setdefault(outcome, 0)
        by_symbol[r["symbol"]][outcome] += 1

    total = len(rows)
    print("\n=== Resultado hipotético global (SIGNAL_ONLY_ASSET_OFF) ===")
    for outcome, count in sorted(totals.items(), key=lambda x: -x[1]):
        print(f"{outcome:15s} {count:6d}  ({count/total*100:.1f}%)")
    tp, sl = totals.get("TP_HIT", 0), totals.get("SL_HIT", 0)
    if tp + sl:
        print(f"\nWin rate global (TP / (TP+SL)): {tp/(tp+sl)*100:.1f}% (n={tp+sl})")

    print("\n=== Por símbolo (ordenado por win rate desc, min 20 señales decididas) ===")
    ranked = []
    for symbol, counts in by_symbol.items():
        tp_s = counts.get("TP_HIT", 0)
        sl_s = counts.get("SL_HIT", 0)
        to_s = counts.get("TIMEOUT", 0)
        dec_s = tp_s + sl_s
        if dec_s >= 20:
            ranked.append((symbol, tp_s, sl_s, to_s, sum(counts.values()), tp_s / dec_s))
    ranked.sort(key=lambda x: -x[5])
    for symbol, tp_s, sl_s, to_s, n, wr in ranked:
        print(f"{symbol:15s} n={n:5d}  TP={tp_s:4d} SL={sl_s:4d} TIMEOUT={to_s:4d}  win_rate={wr*100:.1f}%")

    conn.close()


if __name__ == "__main__":
    main()
