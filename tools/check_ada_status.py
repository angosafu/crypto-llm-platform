import sys
import os
sys.path.append(os.getcwd())

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from backend.app.config import DATABASE_URL
from backend.app.models import Asset
from backend.app.dynamic_settings import DynamicSettings

engine = create_engine(DATABASE_URL)
SessionLocal = sessionmaker(bind=engine)
db = SessionLocal()

asset = db.query(Asset).filter(Asset.symbol == "ADAUSDT").first()
if asset:
    print(f"Asset: {asset.symbol}")
    print(f"Is Active: {asset.is_active}")
    print(f"Is Trading Active: {asset.is_trading_active}")
else:
    print("Asset ADAUSDT not found!")

try:
    day_mode = DynamicSettings.get_day_mode()
    print(f"Dynamic Day Mode: {day_mode}")
except Exception as e:
    print(f"Error checking Day Mode: {e}")
