"""
Punto 2 de la propuesta: auditar los filtros DUROS (pasa/no-pasa) del motor
de entrada compartido (generate_signal_for_asset, worker/worker_bot.py) —
no los componentes de score que ya se probó que no discriminan (AUC~0.50).

Filtros duros confirmados en el código y realmente activos en SWING_MODE
(el único motor en vivo, ya que generate_signal_for_asset es compartido):
  - VWAP hard block (~worker_bot.py:1845-1848, 1891-1894): bloquea el
    lado del trade si el precio no está del lado "correcto" del VWAP.
  - RSI anti-extremo (~worker_bot.py:1945-1955): bloquea LONG si RSI>82,
    SHORT si RSI<18.
  - Kill Zones horarias (~worker_bot.py:1766-1791): penaliza/bloquea por
    hora UTC y fin de semana.
NOTA: RVOL mínimo (day_mode/filters.py) es exclusivo de DAY_MODE (dormant)
y no aplica a SWING_MODE — se excluye de este audit por no ser parte del
motor en vivo.

Como estos son gates duros, todo trade EJECUTADO ya pasó el filtro — no hay
contraejemplos "bloqueados" en signal_performance para comparar. Lo que sí
se puede medir es si la MAGNITUD de la variable subyacente (qué tan lejos
del VWAP, qué tan cerca del límite de RSI, en qué hora) sigue prediciendo
outcome DENTRO de los trades que ya pasaron el filtro — eso indica si el
punto de corte actual está bien calibrado o deja valor sobre la mesa.

Solo lectura: no modifica cryptodb.sqlite.
"""
import sqlite3
import json
from datetime import datetime

DB_PATH = "cryptodb.sqlite"


def auc_score(scores_labels):
    pos = [s for s, l in scores_labels if l == 1]
    neg = [s for s, l in scores_labels if l == 0]
    if not pos or not neg:
        return None
    combined = sorted(scores_labels, key=lambda x: x[0])
    n = len(combined)
    ranks = [0.0] * n
    i = 0
    while i < n:
        j = i
        while j < n and combined[j][0] == combined[i][0]:
            j += 1
        avg_rank = (i + 1 + j) / 2.0
        for k in range(i, j):
            ranks[k] = avg_rank
        i = j
    rank_sum_pos = sum(ranks[idx] for idx, (s, l) in enumerate(combined) if l == 1)
    n_pos, n_neg = len(pos), len(neg)
    u = rank_sum_pos - n_pos * (n_pos + 1) / 2.0
    return u / (n_pos * n_neg)


def vwap_extension(signal_type, price, vwap):
    if not price or not vwap:
        return None
    if signal_type == "ENTRY_LONG":
        return (price - vwap) / vwap * 100
    else:
        return (vwap - price) / vwap * 100


def rsi_directional(signal_type, rsi):
    if rsi is None:
        return None
    return rsi if signal_type == "ENTRY_LONG" else (100 - rsi)


def main():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()

    # Restringido a execution_type='SWING_MODE': es el único motor realmente en
    # vivo hoy. Mezclar STANDARD/DAY_MODE (histórico, ya dormido) distorsiona
    # las conclusiones -- una primera pasada sin este filtro mostró Kill Zones
    # con win rate alto, pero al aislar SWING_MODE se invierte por completo.
    cur.execute("""
        SELECT bs.reason_text, bs.timestamp, sp.outcome
        FROM bot_signals bs
        JOIN signal_performance sp ON sp.signal_id = bs.id
        WHERE sp.outcome IN ('TP_HIT', 'TREND_GUARD_TP', 'SL_HIT', 'TREND_GUARD_SL')
          AND sp.execution_type = 'SWING_MODE'
          AND bs.reason_text IS NOT NULL AND bs.reason_text != ''
    """)
    rows = cur.fetchall()
    print(f"Trades con outcome decidido + reason_text: {len(rows)}")

    vwap_pairs, rsi_pairs = [], []
    hour_buckets = {}  # hour -> [wins, total]

    for r in rows:
        try:
            d = json.loads(r["reason_text"])
        except (json.JSONDecodeError, TypeError):
            continue
        st = d.get("signal")
        if st not in ("ENTRY_LONG", "ENTRY_SHORT"):
            continue
        label = 1 if r["outcome"] in ("TP_HIT", "TREND_GUARD_TP") else 0

        vext = vwap_extension(st, d.get("price"), d.get("vwap"))
        if vext is not None:
            vwap_pairs.append((vext, label))

        rdir = rsi_directional(st, d.get("rsi"))
        if rdir is not None:
            rsi_pairs.append((rdir, label))

        ts = None
        try:
            if r["timestamp"]:
                ts = datetime.fromisoformat(str(r["timestamp"]).replace("Z", ""))
        except ValueError:
            ts = None
        if ts is not None:
            hour_buckets.setdefault(ts.hour, [0, 0])
            hour_buckets[ts.hour][1] += 1
            hour_buckets[ts.hour][0] += label

    print("\n=== 1) VWAP hard block: ¿la distancia a favor del VWAP predice outcome? ===")
    auc_v = auc_score(vwap_pairs)
    print(f"n={len(vwap_pairs)}  AUC={auc_v:.4f}" if auc_v else "sin datos suficientes")
    print("(mide si estar MÁS lejos del VWAP a favor del trade, dentro de los ya aprobados, predice mejor outcome)")
    vwap_pairs.sort(key=lambda x: x[0])
    nv = len(vwap_pairs)
    bucket_size_v = nv // 5
    print("Win rate por rango de distancia al VWAP (%, a favor del trade):")
    for b in range(5):
        start = b * bucket_size_v
        end = (b + 1) * bucket_size_v if b < 4 else nv
        bucket = vwap_pairs[start:end]
        if not bucket:
            continue
        wr = sum(l for _, l in bucket) / len(bucket) * 100
        print(f"  VWAP_ext {bucket[0][0]:6.2f}-{bucket[-1][0]:6.2f}% (n={len(bucket):4d}): win_rate={wr:5.1f}%")

    print("\n=== 2) RSI anti-extremo: ¿el RSI direccional predice outcome dentro del rango permitido? ===")
    auc_r = auc_score(rsi_pairs)
    print(f"n={len(rsi_pairs)}  AUC={auc_r:.4f}" if auc_r else "sin datos suficientes")
    rsi_pairs.sort(key=lambda x: x[0])
    n = len(rsi_pairs)
    print("Win rate por rango de RSI direccional (bajo=cerca de neutral, alto=cerca del límite 82/18):")
    bucket_size = n // 5
    for b in range(5):
        start = b * bucket_size
        end = (b + 1) * bucket_size if b < 4 else n
        bucket = rsi_pairs[start:end]
        if not bucket:
            continue
        wr = sum(l for _, l in bucket) / len(bucket) * 100
        print(f"  RSI_dir {bucket[0][0]:5.1f}-{bucket[-1][0]:5.1f} (n={len(bucket):4d}): win_rate={wr:5.1f}%")

    print("\n=== 3) Kill Zones horarias: win rate real por hora UTC ===")
    risky_hours = {17, 22, 23, 0, 1}
    asian_hours = set(range(0, 8))
    print(f"{'Hora UTC':>9} {'n':>6} {'win_rate':>10}  flags")
    for hour in sorted(hour_buckets):
        wins, total = hour_buckets[hour]
        wr = wins / total * 100 if total else 0
        flags = []
        if hour in risky_hours:
            flags.append("KILL_ZONE_DURA")
        if hour in asian_hours:
            flags.append("ASIAN")
        print(f"{hour:>9} {total:>6} {wr:>9.1f}%  {' '.join(flags)}")

    conn.close()


if __name__ == "__main__":
    main()
