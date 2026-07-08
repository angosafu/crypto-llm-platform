from datetime import datetime, timedelta
import sys
import os

# Asegurar path
sys.path.append(os.getcwd())

from backend.app.database import SessionLocal
from backend.app.models import Asset, PriceMinute
from worker.worker_bot import CONFIG, calculate_atr, calculate_percentile

# Sobreescribir configuración para ver TODO
CONFIG["min_confluence"] = 6.0

def debug_asset_logic(symbol="BTC-USDT-SWAP"):
    print(f"\n🔍 DIAGNÓSTICO PROFUNDO PARA: {symbol}")
    print(f"Configuración actual: Min Confluence {CONFIG['min_confluence']}")
    # Configurar Activo y Rango de Tiempo para Diagnóstico
    symbol_target = "BTCUSDT"
    
    # Hora Local 11:00 - 12:15 => UTC 14:00 - 15:15 (aprox, asumiendo UTC-3)
    start_utc = datetime.utcnow().replace(hour=14, minute=0, second=0, microsecond=0)
    end_utc = datetime.utcnow().replace(hour=15, minute=15, second=0, microsecond=0)

    # Si la fecha actual ya pasó (ej. es otro día), ajustar a HOY.
    # Asumimos que el usuario habla de hoy.
    
    print(f"🔍 DIAGNÓSTICO PROFUNDO: {symbol_target}")
    print(f"🕒 Rango UTC: {start_utc.strftime('%H:%M')} - {end_utc.strftime('%H:%M')}")

    db = SessionLocal()
            print("❌ No hay datos de precios (PriceMinute está vacío)")
            return
            
        print(f"✅ Datos recuperados: {len(rows)} velas")
        print(f"   Última vela: {rows[0].timestamp} UTC")
        
        # PROCESO MANUAL PASO A PASO (Replicando generate_signal_for_asset)
        
        # 1. Chequeo de Hora
        server_hour = datetime.utcnow().hour
        if server_hour not in CONFIG["allowed_hours"]:
            print(f"⚠️ Fuera de horario operativo (Hora actual: {server_hour}, Permitidas: {CONFIG['allowed_hours']})")
        else:
            print(f"✅ Horario operativo OK ({server_hour}h)")

        # 2. Chop Filter
        data_objs = list(reversed(rows))
        highs = [x.high for x in data_objs]
        lows = [x.low for x in data_objs]
        closes = [x.close for x in data_objs]
        price = closes[-1]
        
        range_30 = max(highs[-30:]) - min(lows[-30:])
        chop_ratio = range_30 / price
        if chop_ratio < CONFIG["chop_min_range_pct"]: 
            print(f"🛑 RECHAZADO por Chop Filter: {chop_ratio:.5f} < {CONFIG['chop_min_range_pct']}")
        else:
            print(f"✅ Chop Filter OK ({chop_ratio:.5f})")

        # 3. ATR Filter
        atr_list = calculate_atr(highs, lows, closes, CONFIG["atr_period"])
        curr_atr = atr_list[-1]
        atr_pct = curr_atr / price
        
        print(f"ℹ️ ATR Actual: {atr_pct:.5f} (Threshold fijo: {CONFIG['atr_threshold_pct']})")
        
        # Percentile check logic
        if len(atr_list) > 50:
            atr_pcts = [a / c for a, c in zip(atr_list[-50:], closes[-50:])]
            min_vol_allowed = calculate_percentile(atr_pcts, 20)
            if atr_pct < min_vol_allowed:
                 print(f"🛑 RECHAZADO por ATR Percentile: {atr_pct:.5f} < {min_vol_allowed:.5f}")
            else:
                 print(f"✅ ATR Filter OK")
        
        # 4. Imports locales de calculo para ver puntajes
        from worker.worker_bot import (
            calculate_ema, calculate_vwap, calculate_rsi, calculate_macd, calculate_adx,
            resample_to_5m_ohlc, analyze_structure_institutional, get_smart_fvgs,
            calculate_smart_orderflow
        )

        ema50 = calculate_ema(closes, CONFIG["ema_trend"])
        ema200 = calculate_ema(closes, CONFIG["ema_macro"])
        vwap = calculate_vwap(closes, [x.volume for x in data_objs])
        
        e50_val = ema50[-1]
        e200_val = ema200[-1]
        vwap_val = vwap[-1]
        
        print(f"\n📊 INDICADORES CLAVE:")
        print(f"   Precio: {price}")
        print(f"   EMA50: {e50_val:.2f} | EMA200: {e200_val:.2f} | VWAP: {vwap_val:.2f}")
        
        bias_long = price > e50_val and price > vwap_val
        bias_short = price < e50_val and price < vwap_val
        
        print(f"   Bias Long: {bias_long}")
        print(f"   Bias Short: {bias_short}")
        
        if not bias_long and not bias_short:
            print("🛑 RECHAZADO: Precio atrapado entre EMA50 y VWAP (Sin Bias claro)")
            
        # Analisis de Score
        structure = analyze_structure_institutional(highs, lows, closes)
        print(f"\n🏗️ ESTRUCTURA:")
        print(f"   BOS Up: {structure['is_bos_up']}")
        print(f"   BOS Down: {structure['is_bos_down']}")
        
        # Calcular Score simulado
        score_long = 0
        score_short = 0
        
        macro_bull = price > e200_val
        if macro_bull: score_long += 1
        else: score_short += 1
        
        if structure['is_bos_up']: score_long += 2
        if structure['is_bos_down']: score_short += 2
        
        print(f"\n🏆 SCORE PRELIMINAR:")
        print(f"   Score Long: {score_long}")
        print(f"   Score Short: {score_short}")
        print(f"   Requerido: {CONFIG['min_confluence']}")
        
        if max(score_long, score_short) < CONFIG['min_confluence']:
            print(f"\n📉 CONCLUSIÓN: No alcanza el puntaje mínimo de {CONFIG['min_confluence']}")
        else:
            print(f"\n🎉 CONCLUSIÓN: ¡Debería haber señal! (Si no aparece, revisa condiciones hard-filter extras como Liquidez o FVG)")

    finally:
        db.close()

if __name__ == "__main__":
    debug_asset_logic("BTCUSDT")
    debug_asset_logic("ETHUSDT")
