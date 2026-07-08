import sys
import os
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

# Add parent directory to path to import config
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
from backend.app.config import DATABASE_URL

def check_data():
    try:
        engine = create_engine(DATABASE_URL)
        with engine.connect() as conn:
            # Check assets
            result = conn.execute(text("SELECT count(*) FROM assets"))
            asset_count = result.scalar()
            
            # Check prices
            result = conn.execute(text("SELECT count(*) FROM prices_minute"))
            price_count = result.scalar()
            
            # Check most recent price
            result = conn.execute(text("SELECT timestamp, close FROM prices_minute ORDER BY timestamp DESC LIMIT 1"))
            last_price = result.fetchone()
            
            print(f"\n📊 ESTADO DE LA BASE DE DATOS")
            print(f"==============================")
            print(f"✅ Activos monitoreados: {asset_count}")
            print(f"✅ Total de velas (minutos) guardadas: {price_count}")
            
            if last_price:
                print(f"🕒 Último dato guardado: {last_price[0]} (Cierre: {last_price[1]})")
            else:
                print(f"⚠️ No hay datos de precios todavía.")
                
    except Exception as e:
        print(f"❌ Error al leer la base de datos: {e}")

if __name__ == "__main__":
    check_data()
