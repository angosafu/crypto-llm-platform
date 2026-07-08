"""
Profundiza en el hallazgo de tools/analyze_score_components_vs_outcome.py:
Market Structure, Trend Line, Orderflow y MTF Confirmation aparecen MÁS en
trades perdedores que ganadores — lo contrario de lo esperable de un filtro
de confluencia.

Hipótesis a probar: estos 4 componentes son los más "lagging" (requieren
estructura ya confirmada: fases HH/HL establecidas, línea de tendencia con
varios toques, MACD de 5m, presión acumulada de órdenes) frente a los que NO
mostraron diferencia (Structure/BOS, Momentum Breakout — el instante mismo
de la ruptura). Si son lagging, las señales donde disparan deberían estar
más "extendidas" (RSI más alto para LONG / más bajo para SHORT, precio más
lejos de la EMA rápida) — es decir, llegan tarde al movimiento, más cerca
de un agotamiento/reversión que de un inicio de tendencia.

Usa reason_text (JSON) de bot_signals, que guarda rsi/ema_fast/ema_slow al
momento de la señal, cruzado con bot_signal_scores (presencia de
componente) y signal_performance (outcome). Solo lectura.
"""
import sqlite3
import json
import statistics

DB_PATH = "cryptodb.sqlite"

BACKWARDS_COMPONENTS = ["Market Structure", "Trend Line", "Orderflow", "MTF Confirmation"]
NEUTRAL_COMPONENTS = ["Structure", "Momentum Breakout", "Macro Trend"]


def extension_pct(signal_type, price, ema_fast):
    """% de distancia del precio a la EMA rápida, en la dirección de 'extensión'.
    Positivo = más extendido (más lejos de la EMA rápida en la dirección del trade)."""
    if not price or not ema_fast:
        return None
    if signal_type == "ENTRY_LONG":
        return (price - ema_fast) / ema_fast * 100
    else:
        return (ema_fast - price) / ema_fast * 100


def rsi_extension(signal_type, rsi):
    """RSI reexpresado como 'qué tan extremo' en la dirección del trade.
    Para LONG, RSI alto = extendido. Para SHORT, RSI bajo = extendido (invertido a escala comparable)."""
    if rsi is None:
        return None
    if signal_type == "ENTRY_LONG":
        return rsi
    else:
        return 100 - rsi  # invierte para que "más alto" siempre signifique "más extendido"


def main():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()

    cur.execute("""
        SELECT bs.id as signal_id, bs.reason_text, sp.outcome
        FROM bot_signals bs
        JOIN signal_performance sp ON sp.signal_id = bs.id
        WHERE sp.outcome IN ('TP_HIT', 'TREND_GUARD_TP', 'SL_HIT', 'TREND_GUARD_SL')
          AND bs.reason_text IS NOT NULL AND bs.reason_text != ''
          AND bs.signal IN ('ENTRY_LONG', 'ENTRY_SHORT')
    """)
    signal_rows = cur.fetchall()
    print(f"Señales con reason_text + outcome válido: {len(signal_rows)}")

    parsed = {}
    for r in signal_rows:
        try:
            d = json.loads(r["reason_text"])
        except (json.JSONDecodeError, TypeError):
            continue
        parsed[r["signal_id"]] = {
            "outcome": r["outcome"],
            "signal_type": d.get("signal"),
            "rsi": d.get("rsi"),
            "price": d.get("price"),
            "ema_fast": d.get("ema_fast"),
            "score_total": d.get("score_total"),
        }

    cur.execute("SELECT DISTINCT signal_id, component FROM bot_signal_scores")
    components_by_signal = {}
    for r in cur.fetchall():
        components_by_signal.setdefault(r["signal_id"], set()).add(r["component"])

    def collect_stats(component_filter):
        """component_filter(components_set) -> bool: True si el trade cuenta como 'con componente'."""
        with_comp = {"rsi_ext": [], "price_ext": [], "score_total": []}
        without_comp = {"rsi_ext": [], "price_ext": [], "score_total": []}
        for sid, info in parsed.items():
            comps = components_by_signal.get(sid, set())
            st = info["signal_type"]
            if st not in ("ENTRY_LONG", "ENTRY_SHORT"):
                continue
            bucket = with_comp if component_filter(comps) else without_comp
            rext = rsi_extension(st, info["rsi"])
            pext = extension_pct(st, info["price"], info["ema_fast"])
            if rext is not None:
                bucket["rsi_ext"].append(rext)
            if pext is not None:
                bucket["price_ext"].append(pext)
            if info["score_total"] is not None:
                bucket["score_total"].append(info["score_total"])
        return with_comp, without_comp

    def report(label, component_filter):
        with_comp, without_comp = collect_stats(component_filter)
        print(f"\n=== {label} ===")
        for key, desc in (("rsi_ext", "RSI 'extensión' (más alto = más tarde/extendido)"),
                           ("price_ext", "% precio sobre/bajo EMA_fast en dirección del trade"),
                           ("score_total", "score_total (confluencia acumulada)")):
            w = with_comp[key]
            wo = without_comp[key]
            if len(w) < 5 or len(wo) < 5:
                continue
            print(f"  {desc}:")
            print(f"    con componente    (n={len(w):5d}): media={statistics.mean(w):.2f}  mediana={statistics.median(w):.2f}")
            print(f"    sin componente     (n={len(wo):5d}): media={statistics.mean(wo):.2f}  mediana={statistics.median(wo):.2f}")

    for comp in BACKWARDS_COMPONENTS:
        report(f"Componente '{comp}' (mostró MÁS presencia en perdedores)",
               lambda comps, c=comp: c in comps)

    for comp in NEUTRAL_COMPONENTS:
        report(f"Componente '{comp}' (sin diferencia significativa, control)",
               lambda comps, c=comp: c in comps)

    # Ganadores vs perdedores directamente, para ver si el patrón de "extensión"
    # ya se ve incluso sin mirar componentes (chequeo de la hipótesis general).
    print("\n=== Ganadores vs Perdedores directamente (sin filtrar por componente) ===")
    winners = {"rsi_ext": [], "price_ext": [], "score_total": []}
    losers = {"rsi_ext": [], "price_ext": [], "score_total": []}
    for sid, info in parsed.items():
        st = info["signal_type"]
        if st not in ("ENTRY_LONG", "ENTRY_SHORT"):
            continue
        bucket = winners if info["outcome"] in ("TP_HIT", "TREND_GUARD_TP") else losers
        rext = rsi_extension(st, info["rsi"])
        pext = extension_pct(st, info["price"], info["ema_fast"])
        if rext is not None:
            bucket["rsi_ext"].append(rext)
        if pext is not None:
            bucket["price_ext"].append(pext)
        if info["score_total"] is not None:
            bucket["score_total"].append(info["score_total"])
    for key, desc in (("rsi_ext", "RSI 'extensión'"), ("price_ext", "% sobre/bajo EMA_fast"),
                       ("score_total", "score_total")):
        w, l = winners[key], losers[key]
        if len(w) >= 5 and len(l) >= 5:
            print(f"  {desc}: ganadores media={statistics.mean(w):.2f} (n={len(w)})  "
                  f"perdedores media={statistics.mean(l):.2f} (n={len(l)})")

    conn.close()


if __name__ == "__main__":
    main()
