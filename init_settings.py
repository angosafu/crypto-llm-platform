
import sqlite3
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
import sys
import os

# Ensure backend path is in sys.path
sys.path.append(os.getcwd())

from backend.app.models import Base, BotSetting
from backend.app.config import DATABASE_URL

# Default Configuration derived from worker_bot.py
DEFAULT_CONFIG = [
    {
        "key": "trading_mode",
        "value": "FUTURES",
        "default_value": "FUTURES",
        "description": "Modo de operación del bot: 'SPOT' (solo compra) o 'FUTURES' (compra y venta con apalancamiento).",
        "category": "General"
    },
    {
        "key": "min_confidence_execute",
        "value": "0.25",
        "default_value": "0.25",
        "description": "Score mínimo de confianza (0.0 - 1.0) para ejecutar una señal. Subir para ser más conservador, bajar para más señales.",
        "category": "Confianza"
    },
    {
        "key": "min_confluence",
        "value": "1.0",
        "default_value": "1.0",
        "description": "Número mínimo de factores de confluencia técnica requeridos para validar una señal.",
        "category": "Confianza"
    },
    {
        "key": "adx_strong_trend",
        "value": "100",
        "default_value": "100",
        "description": "Valor de ADX considerado como 'tendencia fuerte'. Usado para filtrar contra-tendencias.",
        "category": "Indicadores"
    },
     {
        "key": "vol_expansion_factor",
        "value": "1.2",
        "default_value": "1.2",
        "description": "Factor de expansión de volumen (Volumen Actual / Promedio). Valores > 1.0 indican momentum.",
        "category": "Indicadores"
    },
    {
        "key": "atr_threshold_pct",
        "value": "0.0002",
        "default_value": "0.0002",
        "description": "Porcentaje mínimo del ATR respecto al precio para evitar mercados ultra-planos (ruido).",
        "category": "Filtros"
    },
    {
        "key": "leverage",
        "value": "10",
        "default_value": "10",
        "description": "Apalancamiento utilizado en OKX para señales de Futuros.",
        "category": "Riesgo"
    }
]

def init_settings():
    print("Initializing Bot Settings in DB...")
    
    # Create tables if not exist
    engine = create_engine(DATABASE_URL)
    Base.metadata.create_all(bind=engine)
    
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    session = SessionLocal()
    
    try:
        for setting in DEFAULT_CONFIG:
            # Check if exists
            existing = session.query(BotSetting).filter(BotSetting.key == setting["key"]).first()
            if not existing:
                print(f"Adding setting: {setting['key']}")
                new_setting = BotSetting(**setting)
                session.add(new_setting)
            else:
                # Optional: Update description if detailed changed, but keep value
                # print(f"Setting {setting['key']} already exists. Skipping.")
                pass
        
        session.commit()
        print("✅ Settings initialized successfully.")
        
    except Exception as e:
        print(f"❌ Error initializing settings: {e}")
        session.rollback()
    finally:
        session.close()

if __name__ == "__main__":
    init_settings()
