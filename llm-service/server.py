from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
import requests
import os

# CONFIGURACIÓN OLLAMA
OLLAMA_URL = os.getenv("OLLAMA_URL", "http://127.0.0.1:11434/api/generate")
# Nombre del modelo en Ollama. 
# IMPORTANTE: Asegúrate de que coincida con lo que dice `ollama list`
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "llama3.1:8b")

app = FastAPI(title="GPT-OSS 20B Service (Ollama Proxy)")

class GenerateRequest(BaseModel):
    prompt: str
    max_tokens: int = 512

class GenerateResponse(BaseModel):
    text: str


@app.get("/health")
def health_check():
    return {"status": "ok", "model": OLLAMA_MODEL}

@app.post("/generate", response_model=GenerateResponse)
def generate(req: GenerateRequest):
    """
    Recibe el prompt del backend, lo envía a Ollama local y devuelve la respuesta.
    """
    try:
        # Payload para Ollama
        payload = {
            "model": OLLAMA_MODEL,
            "prompt": req.prompt,
            "stream": False,
            "options": {
                "num_predict": req.max_tokens,
                "temperature": 0.7, "num_ctx": 4096
            }
        }
        
        print(f"📡 Enviando Prompt a Ollama ({OLLAMA_MODEL})...")
        
        resp = requests.post(OLLAMA_URL, json=payload, timeout=120)
        resp.raise_for_status()
        
        data = resp.json()
        generated_text = data.get("response", "")
        
        print(f"✅ Respuesta recibida ({len(generated_text)} chars).")
        return GenerateResponse(text=generated_text)
        
    except requests.exceptions.ConnectionError:
        print("❌ Error: No se pudo conectar con Ollama en 127.0.0.1:11434")
        raise HTTPException(status_code=503, detail="Ollama no está disponible. Asegúrate de que esté corriendo ('ollama serve').")
    except Exception as e:
        import traceback
        traceback.print_exc()
        print(f"❌ Error invocado a Ollama: {e}")
        raise HTTPException(status_code=500, detail=str(e))
