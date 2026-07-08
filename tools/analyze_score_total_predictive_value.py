"""
¿score_total (y su derivado, confidence) realmente predicen el outcome de un
trade, o son ruido? Antes solo comparamos promedios (7.16 ganadores vs 7.27
perdedores, casi iguales) — eso solo prueba que la MEDIA no separa, pero un
predictor puede no separar en la media y aun así ordenar razonablemente bien
(o puede que efectivamente no aporte nada). Este script mide:

1. AUC (capacidad de discriminación) de score_total y de confidence contra
   el outcome real (TP_HIT+TREND_GUARD_TP = 1, SL_HIT+TREND_GUARD_SL = 0).
   AUC 0.5 = no mejor que azar. AUC 1.0 = discriminación perfecta.
2. Win rate por decil de score_total — si score_total aportara valor real,
   el win rate debería subir de forma más o menos monótona de decil 1 a 10.

Solo lectura: no modifica cryptodb.sqlite.
"""
import sqlite3
import json

DB_PATH = "cryptodb.sqlite"


def auc_score(scores_labels):
    """AUC vía Mann-Whitney U, sin dependencias externas.
    scores_labels: lista de (score, label) con label en {0,1}."""
    pos = [s for s, l in scores_labels if l == 1]
    neg = [s for s, l in scores_labels if l == 0]
    if not pos or not neg:
        return None
    # Rank de todos los valores (con manejo de empates: rank promedio)
    combined = sorted(scores_labels, key=lambda x: x[0])
    ranks = {}
    i = 0
    n = len(combined)
    while i < n:
        j = i
        while j < n and combined[j][0] == combined[i][0]:
            j += 1
        avg_rank = (i + 1 + j) / 2.0  # rank 1-indexado, promedio para empates
        for k in range(i, j):
            ranks.setdefault(id(combined[k]), avg_rank)
        i = j
    # Re-mapear ranks a la lista original preservando duplicados de score
    # (usamos una copia con índice para no perder el mapeo con id())
    rank_sum_pos = 0.0
    idx_map = {}
    for idx, item in enumerate(combined):
        idx_map[idx] = ranks[id(item)]
    for idx, (s, l) in enumerate(combined):
        if l == 1:
            rank_sum_pos += idx_map[idx]
    n_pos, n_neg = len(pos), len(neg)
    u = rank_sum_pos - n_pos * (n_pos + 1) / 2.0
    return u / (n_pos * n_neg)


def main():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()

    cur.execute("""
        SELECT bs.id as signal_id, bs.reason_text, bs.confidence, sp.outcome
        FROM bot_signals bs
        JOIN signal_performance sp ON sp.signal_id = bs.id
        WHERE sp.outcome IN ('TP_HIT', 'TREND_GUARD_TP', 'SL_HIT', 'TREND_GUARD_SL')
          AND bs.reason_text IS NOT NULL AND bs.reason_text != ''
    """)
    rows = cur.fetchall()
    print(f"Trades con outcome decidido + reason_text: {len(rows)}")

    score_label = []
    conf_label = []
    for r in rows:
        label = 1 if r["outcome"] in ("TP_HIT", "TREND_GUARD_TP") else 0
        try:
            d = json.loads(r["reason_text"])
            st = d.get("score_total")
        except (json.JSONDecodeError, TypeError):
            st = None
        if st is not None:
            score_label.append((float(st), label))
        if r["confidence"] is not None:
            conf_label.append((float(r["confidence"]), label))

    print(f"\nMuestras válidas: score_total={len(score_label)}  confidence={len(conf_label)}")

    auc_st = auc_score(score_label)
    auc_conf = auc_score(conf_label)
    print(f"\nAUC score_total vs outcome:  {auc_st:.4f}" if auc_st else "AUC score_total: n/a")
    print(f"AUC confidence  vs outcome:  {auc_conf:.4f}" if auc_conf else "AUC confidence: n/a")
    print("(0.50 = no mejor que una moneda; 1.00 = discrimina perfecto; se considera")
    print(" útil en la práctica a partir de ~0.65-0.70 para trading real)")

    # Win rate por decil de score_total
    score_label.sort(key=lambda x: x[0])
    n = len(score_label)
    decile_size = n // 10
    print(f"\nWin rate por decil de score_total (n~{decile_size} por decil):")
    for d in range(10):
        start = d * decile_size
        end = (d + 1) * decile_size if d < 9 else n
        bucket = score_label[start:end]
        if not bucket:
            continue
        wins = sum(l for _, l in bucket)
        wr = wins / len(bucket) * 100
        lo, hi = bucket[0][0], bucket[-1][0]
        print(f"  Decil {d+1:2d} (score {lo:5.2f}-{hi:5.2f}, n={len(bucket):4d}): win_rate={wr:5.1f}%")

    conn.close()


if __name__ == "__main__":
    main()
