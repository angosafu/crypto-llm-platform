# backend/app/routers/health.py
"""Simple health‑check router.
Provides a GET /health that returns a JSON payload confirming the service is alive.
Useful for Docker healthchecks and monitoring tools.
"""

from fastapi import APIRouter, status

router = APIRouter(tags=["health"])

@router.get("/health", status_code=status.HTTP_200_OK)
async def health_check():
    return {"status": "ok"}
