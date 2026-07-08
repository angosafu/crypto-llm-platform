from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from .routers import health
from .database import Base, engine
from .routers import assets, prices, signals, llm, settings, system

Base.metadata.create_all(bind=engine)

app = FastAPI(title="Crypto LLM Platform")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Permitir todo para desarrollo local
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(assets.router)
app.include_router(prices.router)
app.include_router(signals.router)
app.include_router(health.router)
app.include_router(llm.router)
app.include_router(settings.router)
app.include_router(system.router)
from .routers import metrics
app.include_router(metrics.router)

@app.get("/debug_check")
def debug_check():
    return {"status": "ok", "message": "main.py is live"}
