from datetime import datetime, timedelta
import sys
import os

# Asegurar que el path raíz está disponible
sys.path.append(os.getcwd())

from backend.app.database import SessionLocal
from backend.app.models import Asset
from worker.worker_bot import generate_signal_for_asset, CONFIG

# Forzar configuración por si acaso (aunque archivo ya tiene 6.0)
CONFIG["min_confluence"] = 6.0

def run_reprocess():
    print("🚀 Iniciando Reprocesamiento Histórico de Señales")
    print(f"Target Min Confluence: {CONFIG['min_confluence']}")
    
    db = SessionLocal()
    try:
        assets = db.query(Asset).filter(Asset.is_active == True).all()
        print(f"Activos a analizar: {len(assets)}")
        
        # DEFINIR RANGO DE TIEMPO (UTC) - Últimas 12 horas
        end_time = datetime.utcnow()
        start_time = end_time - timedelta(hours=12)
        
        print(f"Rango UTC: {start_time} - {end_time}")
        
        current = start_time
        # Paso de 5 minutos para balancear velocidad y detalle
        step = timedelta(minutes=5)
        
        found_signals = 0
        
        while current <= end_time:
            time_str = current.strftime('%H:%M')
            print(f"\r⏳ Analizando {time_str}...", end="")
            
            for asset in assets:
                try:
                    # Invocamos la función modificada con ref_time
                    generate_signal_for_asset(db, asset, ref_time=current)
                except Exception as e:
                    pass # Ignorar errores puntuales de datos faltantes
            
            # Commit por bloque de tiempo para ir guardando
            db.commit()
            
            current += step
            
        print(f"\n✅ Reprocesamiento completado.")
        
    except Exception as e:
        print(f"\n❌ Error fatal: {e}")
    finally:
        db.close()

if __name__ == "__main__":
    run_reprocess()
