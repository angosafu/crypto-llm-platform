import sys
import os
from datetime import datetime, timedelta

# Asegurar path
sys.path.append(os.getcwd())

from backend.app.database import SessionLocal
from backend.app.models import Asset, PriceMinute
from worker.worker_bot import (
    calculate_ema, calculate_vwap, calculate_rsi, calculate_macd,
    analyze_structure_institutional, get_smart_fvgs, calculate_smart_orderflow,
    resample_to_5m_ohlc, CONFIG
)

def explain_btc_long_now():
    # Rango: 21:15 UTC a 21:35 UTC (aprox ahora)
    start_utc = datetime.utcnow().replace(hour=21, minute=15, second=0, microsecond=0)
    end_utc = datetime.utcnow()
    
    print(f"🕵️‍♂️ ANALIZANDO POSIBLE LONG BTC ({start_utc.strftime('%H:%M')} - {end_utc.strftime('%H:%M')} UTC)")
    
    db = SessionLocal()
    asset = db.query(Asset).filter(Asset.symbol == "BTCUSDT").first()
    if not asset: return

    # Iterar cada 5 mins
    curr = start_utc
    while curr <= end_utc:
        print(f"\n⏰ {curr.strftime('%H:%M')} UTC")
        
        rows = (
            db.query(PriceMinute)
            .filter(PriceMinute.asset_id == asset.id)
            .filter(PriceMinute.timestamp <= curr)
            .order_by(PriceMinute.timestamp.desc())
            .limit(1000) 
            .all()
        )
        if len(rows) < 400:
            print("   ⚠️ Faltan datos.")
            curr += timedelta(minutes=5); continue
            
        data_objs = list(reversed(rows))
        closes = [x.close for x in data_objs]
        highs  = [x.high for x in data_objs]
        lows   = [x.low for x in data_objs]
        volumes= [x.volume for x in data_objs]
        opens = [x.open for x in data_objs]
        price = closes[-1]

        # Indicadores
        ema50 = calculate_ema(closes, CONFIG["ema_trend"])
        vwap = calculate_vwap(closes, volumes)
        ema200 = calculate_ema(closes, CONFIG["ema_macro"])
        
        e50_val = ema50[-1]
        vwap_val = vwap[-1]
        e200_val = ema200[-1]
        
        print(f"   💰 Precio: {price:.2f}")
        print(f"   📈 EMA50: {e50_val:.2f} | VWAP: {vwap_val:.2f} | EMA200: {e200_val:.2f}")

        # 1. BIAS LONG CHECK
        # Requiere: Precio > EMA50 Y Precio > VWAP
        bias_long = (price > e50_val) and (price > vwap_val)
        
        if not bias_long:
            fail = []
            if price <= e50_val: fail.append(f"Precio <= EMA50 ({e50_val:.2f})")
            if price <= vwap_val: fail.append(f"Precio <= VWAP ({vwap_val:.2f})")
            print(f"   ❌ BIAS LONG FALLÓ: {', '.join(fail)}")
            print("      (Sin Bias favorable, no se calcula Score)")
        else:
            print("   ✅ BIAS LONG: OK")
            
            # 2. SCORE LONG
            score = 0
            
            # Macro
            if price > e200_val:
                score += 1
                print("   +1 Macro Bull")
            
            # Estructura
            st = analyze_structure_institutional(highs, lows, closes)
            if st and st['is_bos_up']:
                score += 2
                print("   +2 BOS Up")
            
            # FVG Bullish
            fvgs = get_smart_fvgs(highs, lows, closes, len(closes)-50, len(closes)-1)
            tap = False
            for f in fvgs:
                if f['type'] == 'BULLISH': # Low toca top zona
                    if lows[-1] <= f['top'] and price >= f['bottom']:
                         if (abs(price - f['top'])/price) < CONFIG["max_dist_fvg_tap"]:
                             tap = True
            if tap:
                score += 2
                print("   +2 FVG Bull Tap")
                
            # Sweep Low
            sweep = (lows[-1] < st['swing_low']) and (price > st['swing_low'])
            if sweep:
                score += 2.5
                print("   +2.5 Sweep Low")
                
            # Orderflow
            buy, sell = calculate_smart_orderflow(closes, highs, lows, opens, volumes)
            if buy > sell:
                score += 1
                print("   +1 Orderflow Bull")
                
            print(f"   🏁 Score Acumulado: {score} / {CONFIG['min_confluence']}")

        curr += timedelta(minutes=5)

if __name__ == "__main__":
    explain_btc_long_now()
