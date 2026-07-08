import sys
import os
from datetime import datetime, timedelta

# Path hack para importar módulos del backend/worker
sys.path.append(os.getcwd())

from backend.app.database import SessionLocal
from backend.app.models import Asset, PriceMinute
from worker.worker_bot import (
    calculate_ema, calculate_vwap, calculate_rsi, calculate_macd,
    analyze_structure_institutional, get_smart_fvgs, calculate_smart_orderflow,
    calculate_atr, resample_to_5m_ohlc, calculate_adx,
    CONFIG
)

def explain_missed_short():
    print("🕵️‍♂️ INVESTIGACIÓN: ¿Por qué no hubo SHORT en BTC (11:00-12:15 Local)?")
    
    # Rango UTC: 14:00 - 15:15
    start_utc = datetime.utcnow().replace(hour=14, minute=0, second=0, microsecond=0)
    end_utc = datetime.utcnow().replace(hour=15, minute=15, second=0, microsecond=0)
    
    db = SessionLocal()
    asset = db.query(Asset).filter(Asset.symbol == "BTCUSDT").first()
    
    if not asset:
        print("❌ BTCUSDT no encontrado.")
        return

    # Iterar cada 5 mins
    curr = start_utc
    while curr <= end_utc:
        print(f"\n⏰ {curr.strftime('%H:%M')} UTC --------------------------------")
        
        # 1. Obtener Datos Históricos hasta 'curr'
        rows = (
            db.query(PriceMinute)
            .filter(PriceMinute.asset_id == asset.id)
            .filter(PriceMinute.timestamp <= curr)
            .order_by(PriceMinute.timestamp.desc())
            .limit(CONFIG["fetch_limit"]) 
            .all()
        )
        
        if len(rows) < CONFIG["min_history"]:
            print("   ⚠️ Insuficientes datos.")
            curr += timedelta(minutes=5); continue
            
        # Preparar Arrays
        data_objs = list(reversed(rows))
        closes = [x.close for x in data_objs]
        highs  = [x.high for x in data_objs]
        lows   = [x.low for x in data_objs]
        volumes= [x.volume for x in data_objs]
        opens = [x.open for x in data_objs]
        price = closes[-1]
        
        # 2. Filtros Base (Chop, ATR)
        # ... (Simplificado: asumimos que pasó filtros si hubo movimiento, si no, lo indicamos)
        
        # 3. Indicadores Contexto
        ema50 = calculate_ema(closes, CONFIG["ema_trend"])
        ema200 = calculate_ema(closes, CONFIG["ema_macro"])
        vwap = calculate_vwap(closes, volumes)
        
        e50_val = ema50[-1]
        e200_val = ema200[-1]
        vwap_val = vwap[-1]
        
        # 4. Bias Check (CRÍTICO)
        # Short requiere: Price < EMA50 Y Price < VWAP
        bias_short = (price < e50_val) and (price < vwap_val)
        
        print(f"   💰 Precio: {price:.2f}")
        print(f"   📉 EMA50: {e50_val:.2f} | VWAP: {vwap_val:.2f}")
        
        if not bias_short:
            fail_reasons = []
            if price >= e50_val: fail_reasons.append("Price >= EMA50")
            if price >= vwap_val: fail_reasons.append("Price >= VWAP")
            print(f"   ❌ BIAS SHORT FAILED: {', '.join(fail_reasons)}")
            curr += timedelta(minutes=5); continue
        else:
            print("   ✅ Bias Short: OK")
            
        # 5. Puntuación Short
        score_short = 0
        
        # Macro Bear
        macro_bear = price < e200_val
        if macro_bear: 
            score_short += 1
            print("   +1 Macro Bear (Debajo EMA200)")
        else:
            print(f"   [!] Macro Bull (Sobre EMA200: {e200_val:.2f}) -> Requiere +2.5 pts extra")
        
        # Estructura
        structure = analyze_structure_institutional(highs, lows, closes)
        if structure and structure['is_bos_down']:
            score_short += 2
            print("   +2 BOS Down")
            
        # FVG Bearish Tap
        fvgs = get_smart_fvgs(highs, lows, closes, len(closes)-50, len(closes)-1)
        tap = False
        for fvg in fvgs:
            if fvg['type'] == 'BEARISH':
                # Chequear si toca zona
                if highs[-1] >= fvg['bottom'] and price <= fvg['top']:
                     # Chequear distancia
                     if (abs(price - fvg['bottom'])/price) < CONFIG["max_dist_fvg_tap"]:
                        tap = True
                        break
        if tap:
            score_short += 2
            print("   +2 FVG Bearish Tap")
            
        # Sweep High
        sweep_bear = (highs[-1] > structure['swing_high']) and (price < structure['swing_high'])
        if sweep_bear:
             score_short += 2.5
             print("   +2.5 Sweep High")
             
        # Orderflow
        buy_press, sell_press = calculate_smart_orderflow(closes, highs, lows, opens, volumes)
        if sell_press > buy_press:
            score_short += 1
            print("   +1 Orderflow Bear")
            
        # Confluence 5m
        c5, _, _, _ = resample_to_5m_ohlc(data_objs)
        if len(c5) > 30:
            _, _, hist_5m = calculate_macd(c5, 12, 26, 9)
            if hist_5m and hist_5m[-1] < hist_5m[-2]:
                score_short += 0.5
                print("   +0.5 MACD 5m Rojo")
                
        # Total
        req_score = 6.0
        if not macro_bear: req_score += 2.5 # Penalidad contra tendencia
        
        print(f"   🏁 Score Total: {score_short} / {req_score}")
        
        if score_short >= req_score:
            print("   🚀 ¡SEÑAL SHORT VÁLIDA!")
        else:
            print("   💤 Sin señal.")

        curr += timedelta(minutes=5)
        
    db.close()

if __name__ == "__main__":
    explain_missed_short()
