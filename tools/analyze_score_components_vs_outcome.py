"""
Fase de análisis (2026-07-06), punto 2: ¿qué componentes de score de
confluencia (bot_signal_scores) distinguen realmente un trade ganador de uno
perdedor? Estadística simple, sin ML, tal como lo sugería el propio plan de
mejora para esta etapa.

Nota de diseño: cada componente en bot_signal_scores es en la práctica un
flag binario con un puntaje FIJO cuando dispara (ver worker/worker_bot.py
~1806-1840, ej. "Macro Trend" siempre aporta 1 punto si dispara) — no un
score continuo. Por eso lo que separa ganadores de perdedores no es la
MAGNITUD del score (que casi no varía) sino la TASA DE PRESENCIA: ¿en qué
% de los ganadores aparece este componente vs en qué % de los perdedores?
Se reporta con un test de dos proporciones (z-test) para saber si la
diferencia es significativa dado el tamaño de muestra, no solo un número
que "se ve distinto".

Solo lectura: no modifica cryptodb.sqlite.
"""
import sqlite3
import math

DB_PATH = "cryptodb.sqlite"


def two_proportion_z_test(count_a, n_a, count_b, n_b):
    """Devuelve (p_a, p_b, z, p_value_approx). Aproximación normal estándar."""
    if n_a == 0 or n_b == 0:
        return None
    p_a = count_a / n_a
    p_b = count_b / n_b
    p_pool = (count_a + count_b) / (n_a + n_b)
    se = math.sqrt(p_pool * (1 - p_pool) * (1 / n_a + 1 / n_b))
    if se == 0:
        return (p_a, p_b, 0.0, 1.0)
    z = (p_a - p_b) / se
    # Aproximación de la función de error para la p bilateral (sin scipy)
    p_value = math.erfc(abs(z) / math.sqrt(2))
    return (p_a, p_b, z, p_value)


def main():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()

    cur.execute("""
        SELECT sp.signal_id, sp.outcome
        FROM signal_performance sp
        WHERE sp.outcome IN ('TP_HIT', 'TREND_GUARD_TP', 'SL_HIT', 'TREND_GUARD_SL')
    """)
    outcomes = {r["signal_id"]: r["outcome"] for r in cur.fetchall()}
    winner_ids = {sid for sid, o in outcomes.items() if o in ("TP_HIT", "TREND_GUARD_TP")}
    loser_ids = {sid for sid, o in outcomes.items() if o in ("SL_HIT", "TREND_GUARD_SL")}
    n_winners, n_losers = len(winner_ids), len(loser_ids)
    print(f"Ganadores (TP_HIT+TREND_GUARD_TP): {n_winners}  "
          f"Perdedores (SL_HIT+TREND_GUARD_SL): {n_losers}")

    cur.execute("SELECT DISTINCT signal_id, component FROM bot_signal_scores")
    rows = cur.fetchall()

    present_in_winners = {}
    present_in_losers = {}
    for r in rows:
        sid, comp = r["signal_id"], r["component"]
        if sid in winner_ids:
            present_in_winners[comp] = present_in_winners.get(comp, 0) + 1
        elif sid in loser_ids:
            present_in_losers[comp] = present_in_losers.get(comp, 0) + 1

    all_components = set(present_in_winners) | set(present_in_losers)
    results = []
    for comp in all_components:
        cw = present_in_winners.get(comp, 0)
        cl = present_in_losers.get(comp, 0)
        test = two_proportion_z_test(cw, n_winners, cl, n_losers)
        if test is None:
            continue
        p_w, p_l, z, p_value = test
        results.append((comp, p_w, p_l, cw, cl, z, p_value))

    results.sort(key=lambda x: x[6])  # menor p_value primero (más significativo)

    print(f"\n{'Componente':<22}{'%_ganadores':>12}{'%_perdedores':>13}{'n_gan':>8}{'n_perd':>8}{'z':>8}{'p_value':>10}")
    print("-" * 85)
    for comp, p_w, p_l, cw, cl, z, p_value in results:
        sig = "***" if p_value < 0.01 else ("*" if p_value < 0.05 else "")
        print(f"{comp:<22}{p_w*100:>11.1f}%{p_l*100:>12.1f}%{cw:>8}{cl:>8}{z:>8.2f}{p_value:>9.4f} {sig}")

    print("\n*** p<0.01  * p<0.05 — diferencia estadísticamente significativa entre tasa de")
    print("presencia en ganadores vs perdedores. Signo de z positivo = más presente en ganadores.")

    conn.close()


if __name__ == "__main__":
    main()
