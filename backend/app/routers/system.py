from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from datetime import datetime, timedelta
import requests
import json
from ..database import get_db
from ..models import SystemStatus
from ..config import LLM_SERVICE_URL

router = APIRouter(prefix="/system", tags=["System"])

@router.get("/status")
def get_system_status(db: Session = Depends(get_db)):
    # 1. Check Workers (DB Heartbeats)
    workers = db.query(SystemStatus).all()
    worker_status = {}
    now = datetime.utcnow()
    
    # Pre-fill expected workers to show "stopped" if missing
    expected_workers = ["worker_bot", "worker_ingest"]
    for w_name in expected_workers:
        worker_status[w_name] = {
            "status": "stopped",
            "last_heartbeat": None,
            "details": {}
        }
    
    for w in workers:
        # If heartbeat older than 2 mins -> Stuck/Dead
        age = (now - w.last_heartbeat).total_seconds()
        is_alive = age < 120 # 2 minutes
        
        status_str = "running"
        if not is_alive:
            status_str = "stalled"
        
        worker_status[w.service_name] = {
            "status": status_str,
            "last_heartbeat": w.last_heartbeat,
            "age_seconds": int(age),
            "details": json.loads(w.details) if w.details else {}
        }

    # 2. Check LLM Service (Http Ping)
    llm_status = "unknown"
    try:
        # LLM_SERVICE_URL usually is http://localhost:8002/generate
        # We want http://localhost:8002/health
        base_url = LLM_SERVICE_URL.replace("/generate", "")
        # Remove trailing slash if exists
        if base_url.endswith("/"): base_url = base_url[:-1]
            
        resp = requests.get(f"{base_url}/health", timeout=2) # Short timeout
        if resp.status_code == 200:
            llm_status = "running"
        else:
            llm_status = "error"
    except Exception as e:
        print(f"LLM Check Error: {e}")
        llm_status = "stopped"

    return {
        "workers": worker_status,
        "llm_service": llm_status,
        "backend": "running", # Implicit since this code runs
        "timestamp": now.isoformat()
    }
