import sys
import os
sys.path.append(os.getcwd())

from sqlalchemy import create_engine, desc
from sqlalchemy.orm import sessionmaker
from backend.app.models import BotSignal, Asset
from backend.app.config import DATABASE_URL

engine = create_engine(DATABASE_URL)
SessionLocal = sessionmaker(bind=engine)
db = SessionLocal()

print("🔍 Inspeccionando tabla bot_signals...\n")

total = db.query(BotSignal).count()
print(f"Total de señales registradas: {total}")

# Count by type
buys = db.query(BotSignal).filter(BotSignal.signal == 'BUY').count()
sells = db.query(BotSignal).filter(BotSignal.signal == 'SELL').count()
holds = db.query(BotSignal).filter(BotSignal.signal == 'HOLD').count()

print(f"🟢 BUYs: {buys}")
print(f"🔴 SELLs: {sells}")
print(f"⚪ HOLDs: {holds}")

print("\n--- Últimas 20 señales (Cualquiera) ---")
recent = db.query(BotSignal).order_by(desc(BotSignal.timestamp)).limit(20).all()
for s in recent:
    asset = db.query(Asset).filter(Asset.id == s.asset_id).first()
    symbol = asset.symbol if asset else "???"
    print(f"[{s.timestamp}] {symbol}: {s.signal} (Conf: {s.confidence})")

print("\n--- Últimas 10 señales BUY/SELL ---")
action_signals = db.query(BotSignal).filter(BotSignal.signal.in_(['BUY', 'SELL'])).order_by(desc(BotSignal.timestamp)).limit(10).all()

if not action_signals:
    print("⚠️ No se encontraron señales de BUY o SELL recientes.")
else:
    for s in action_signals:
        asset = db.query(Asset).filter(Asset.id == s.asset_id).first()
        symbol = asset.symbol if asset else "???"
        print(f"[{s.timestamp}] {symbol}: {s.signal} (Conf: {s.confidence})")

db.close()
