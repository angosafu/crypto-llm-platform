from fastapi.testclient import TestClient
from sqlalchemy import create_engine, StaticPool
from sqlalchemy.orm import sessionmaker
import pytest

from backend.app.main import app
from backend.app.database import Base
from backend.app.deps import get_db

# Use in-memory SQLite for testing
SQLALCHEMY_DATABASE_URL = "sqlite:///:memory:"

engine = create_engine(
    SQLALCHEMY_DATABASE_URL, 
    connect_args={"check_same_thread": False}, 
    poolclass=StaticPool
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

def override_get_db():
    try:
        db = TestingSessionLocal()
        yield db
    finally:
        db.close()

app.dependency_overrides[get_db] = override_get_db

@pytest.fixture(scope="module")
def client():
    # Create tables
    Base.metadata.create_all(bind=engine)
    with TestClient(app) as c:
        yield c
    # Drop tables (optional for in-memory)
    Base.metadata.drop_all(bind=engine)

def test_health_check(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}

def test_create_asset(client):
    response = client.post("/assets", json={"symbol": "BTCUSDT", "base_asset": "BTC", "quote_asset": "USDT"})
    assert response.status_code == 201
    data = response.json()
    assert data["symbol"] == "BTCUSDT"
    assert data["is_active"] is True
    assert "id" in data

def test_create_duplicate_asset(client):
    response = client.post("/assets", json={"symbol": "BTCUSDT", "base_asset": "BTC", "quote_asset": "USDT"})
    assert response.status_code == 400

def test_list_assets(client):
    response = client.get("/assets")
    assert response.status_code == 200
    data = response.json()
    assert len(data) >= 1
    assert data[0]["symbol"] == "BTCUSDT"
