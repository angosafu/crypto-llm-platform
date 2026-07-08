"""
Punto 5 (2026-07-07): comparación manual v1 vs v2, sin infraestructura de A/B.

Correr periódicamente (ej. semanal) una vez que se acumulen señales SWING_MODE
con ambas predicciones (ml_probability y ml_probability_v2) logueadas, para
decidir si v2 reemplaza a v1 — decisión humana, no automatizada.

Solo lectura: no modifica cryptodb.sqlite.
"""
import sqlite3
from sklearn.metrics import roc_auc_score

DB_PATH = "cryptodb.sqlite"


def main():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()

    cur.execute("""
        SELECT bs.ml_probability, bs.ml_probability_v2, sp.outcome
        FROM bot_signals bs
        JOIN signal_performance sp ON sp.signal_id = bs.id
        WHERE sp.execution_type = 'SWING_MODE'
          AND sp.outcome IN ('TP_HIT', 'SL_HIT')
          AND bs.ml_probability IS NOT NULL
          AND bs.ml_probability_v2 IS NOT NULL
    """)
    rows = cur.fetchall()
    print(f"Señales SWING_MODE con ambas predicciones (v1 y v2) y outcome: {len(rows)}")

    if len(rows) < 20:
        print("Muy pocas filas todavía para comparar con confianza — v2_features/ml_probability_v2 "
              "solo se pobló desde que se desplegó este cambio. Volver a correr más adelante.")
        conn.close()
        return

    labels = [1 if r["outcome"] == "TP_HIT" else 0 for r in rows]
    v1_probs = [r["ml_probability"] for r in rows]
    v2_probs = [r["ml_probability_v2"] for r in rows]

    print(f"\nAUC v1: {roc_auc_score(labels, v1_probs):.4f}")
    print(f"AUC v2: {roc_auc_score(labels, v2_probs):.4f}")

    print("\nWin rate por umbral:")
    for threshold in (0.50, 0.55, 0.60, 0.65):
        for name, probs in (("v1", v1_probs), ("v2", v2_probs)):
            sel = [l for p, l in zip(probs, labels) if p >= threshold]
            if sel:
                print(f"  {name} @ {threshold}: n={len(sel):4d}  win_rate={sum(sel)/len(sel)*100:.1f}%")
            else:
                print(f"  {name} @ {threshold}: n=0")

    conn.close()


if __name__ == "__main__":
    main()
