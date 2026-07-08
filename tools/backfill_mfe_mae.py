"""
Backfill one-off: recalcula mfe_pct / mae_pct en signal_performance para filas
ya existentes, usando entry_price / highest_price / lowest_price / signal_type
que YA estaban correctamente trackeados por process_active_signals.

Motivo: calculate_metrics() en signal_tracker_worker.py devolvía (0.0, 0.0)
hardcodeado (bug), por lo que mfe_pct/mae_pct quedaban en 0 aunque el
highest/lowest sí reflejaba el movimiento real de precio. Este script no
inventa datos nuevos: solo re-aplica la fórmula correcta sobre datos que
ya existían en la tabla.

Uso: python3 tools/backfill_mfe_mae.py [--dry-run]
"""
import sqlite3
import sys

DB_PATH = "cryptodb.sqlite"


def backfill(dry_run: bool = False):
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()

    cur.execute(
        """
        SELECT COUNT(*) AS n
        FROM signal_performance
        WHERE entry_price IS NOT NULL AND entry_price > 0
        """
    )
    eligible = cur.fetchone()["n"]
    print(f"Filas elegibles (entry_price > 0): {eligible}")

    # Cuántas filas cambiarán realmente (no solo 0 -> 0)
    cur.execute(
        """
        SELECT COUNT(*) AS n FROM signal_performance
        WHERE entry_price IS NOT NULL AND entry_price > 0
          AND (
            ROUND(MAX(
              CASE WHEN signal_type = 'ENTRY_SHORT'
                   THEN ((entry_price - lowest_price) / entry_price) * 100
                   ELSE ((highest_price - entry_price) / entry_price) * 100
              END, 0.0), 4) != COALESCE(mfe_pct, -1)
            OR
            ROUND(MAX(
              CASE WHEN signal_type = 'ENTRY_SHORT'
                   THEN ((highest_price - entry_price) / entry_price) * 100
                   ELSE ((entry_price - lowest_price) / entry_price) * 100
              END, 0.0), 4) != COALESCE(mae_pct, -1)
          )
        """
    )
    will_change = cur.fetchone()["n"]
    print(f"Filas cuyo mfe_pct/mae_pct cambiará: {will_change}")

    if dry_run:
        print("Dry-run: no se escribió nada.")
        conn.close()
        return

    cur.execute(
        """
        UPDATE signal_performance
        SET
          mfe_pct = ROUND(MAX(
              CASE WHEN signal_type = 'ENTRY_SHORT'
                   THEN ((entry_price - lowest_price) / entry_price) * 100
                   ELSE ((highest_price - entry_price) / entry_price) * 100
              END, 0.0), 4),
          mae_pct = ROUND(MAX(
              CASE WHEN signal_type = 'ENTRY_SHORT'
                   THEN ((highest_price - entry_price) / entry_price) * 100
                   ELSE ((entry_price - lowest_price) / entry_price) * 100
              END, 0.0), 4)
        WHERE entry_price IS NOT NULL AND entry_price > 0
        """
    )
    conn.commit()
    print(f"✅ Backfill aplicado. Filas actualizadas: {cur.rowcount}")
    conn.close()


if __name__ == "__main__":
    backfill(dry_run="--dry-run" in sys.argv)
