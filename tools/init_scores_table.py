from sqlalchemy import create_engine
from backend.app.config import DATABASE_URL
from backend.app.models import Base

def init_db():
    engine = create_engine(DATABASE_URL)
    print("Creating all tables (including new BotSignalScore)...")
    Base.metadata.create_all(bind=engine)
    print("Done.")

if __name__ == "__main__":
    init_db()
