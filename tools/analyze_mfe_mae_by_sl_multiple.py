"""
Fase 1 (paso 5): calibrar TP1/TP2/TP3 con datos reales de MFE.

IMPORTANTE: sl_price en signal_performance se SOBREESCRIBE cuando el
breakeven/trailing mueven el stop (check_breakeven_stops /
check_trailing_stop en worker/worker_bot.py), así que para trades ganadores
ya no representa la distancia de SL ORIGINAL usada para dimensionar
TP1/TP2/TP3 al momento de la entrada. Por eso este script NO expresa nada
como "múltiplo de sl_price actual" (esa versión anterior daba múltiplos
negativos/absurdos para varios TP_HIT reales).

En cambio, compara directamente el MFE alcanzado (mfe_pct, % de entry_price,
ya no depende de sl_price) contra la distancia real a tp1_price/tp2_price/
tp3_price (también % de entry_price, columnas que SÍ quedan fijas desde la
entrada — solo sl_price se actualiza post-entrada). Esto responde la
pregunta que importa: "¿qué % de los ganadores llega a cada nivel de TP?"
sin depender de una columna que cambia con el tiempo.

Solo lectura: no modifica cryptodb.sqlite.
"""
import sqlite3

DB_PATH = "cryptodb.sqlite"


def percentile(sorted_vals, pct):
    if not sorted_vals:
        return None
    k = (len(sorted_vals) - 1) * (pct / 100)
    f = int(k)
    c = min(f + 1, len(sorted_vals) - 1)
    if f == c:
        return sorted_vals[f]
    return sorted_vals[f] + (sorted_vals[c] - sorted_vals[f]) * (k - f)


def main():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()

    cur.execute("""
        SELECT entry_price, tp1_price, tp2_price, tp3_price, mfe_pct, outcome
        FROM signal_performance
        WHERE symbol IN ('BTCUSDT', 'ETHUSDT')
          AND execution_type = 'SWING_MODE'
          AND okx_order_id IS NOT NULL
          AND entry_price > 0 AND tp1_price > 0 AND tp2_price > 0 AND tp3_price > 0
          AND mfe_pct IS NOT NULL
          AND outcome IN ('TP_HIT', 'TREND_GUARD_TP', 'SL_HIT', 'TREND_GUARD_SL', 'TIMEOUT')
    """)
    rows = cur.fetchall()
    print(f"Total trades SWING_MODE ejecutados (BTC/ETH) con TP1/2/3 válidos: {len(rows)}")

    tp1_pct, tp2_pct, tp3_pct, mfe_pct_all = [], [], [], []
    winners_mfe_pct = []

    reached_tp1 = reached_tp2 = reached_tp3 = 0

    for r in rows:
        entry = r["entry_price"]
        d_tp1 = abs(r["tp1_price"] - entry) / entry * 100
        d_tp2 = abs(r["tp2_price"] - entry) / entry * 100
        d_tp3 = abs(r["tp3_price"] - entry) / entry * 100
        mfe = r["mfe_pct"]

        tp1_pct.append(d_tp1)
        tp2_pct.append(d_tp2)
        tp3_pct.append(d_tp3)
        mfe_pct_all.append(mfe)

        if r["outcome"] in ("TP_HIT", "TREND_GUARD_TP"):
            winners_mfe_pct.append(mfe)

        if mfe >= d_tp1:
            reached_tp1 += 1
        if mfe >= d_tp2:
            reached_tp2 += 1
        if mfe >= d_tp3:
            reached_tp3 += 1

    n = len(rows)
    print(f"\nDistancia promedio configurada (% de entry_price): TP1={sum(tp1_pct)/n:.2f}% "
          f"TP2={sum(tp2_pct)/n:.2f}% TP3={sum(tp3_pct)/n:.2f}%")
    print(f"MFE promedio alcanzado (todos los trades, no solo ganadores): {sum(mfe_pct_all)/n:.2f}%")

    print(f"\n% de TODOS los trades (ganadores y perdedores) cuyo MFE llegó a tocar cada nivel:")
    print(f"  TP1: {reached_tp1/n*100:.1f}% ({reached_tp1}/{n})")
    print(f"  TP2: {reached_tp2/n*100:.1f}% ({reached_tp2}/{n})")
    print(f"  TP3: {reached_tp3/n*100:.1f}% ({reached_tp3}/{n})")

    winners_mfe_pct.sort()
    print(f"\nMFE de trades GANADORES (TP_HIT + TREND_GUARD_TP, n={len(winners_mfe_pct)}), percentiles (% de entry_price):")
    for p in (25, 50, 75, 90):
        v = percentile(winners_mfe_pct, p)
        print(f"  p{p}: {v:.2f}%" if v is not None else f"  p{p}: n/a")

    conn.close()


if __name__ == "__main__":
    main()
