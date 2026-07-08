# Levantamiento Técnico de IA en Crypto-LLM Platform

A continuación, presento el análisis arquitectónico basado **estrictamente en el código fuente encontrado en el proyecto**, sin suposiciones.

## 1. INVENTARIO DE IA
Se ha escaneado la totalidad del proyecto y solo se ha encontrado una tecnología de IA en uso:

*   **Ollama (Llama)**
    *   **Archivo:** `server.py`
    *   **Ruta completa:** `/Users/angosafu_server/crypto-llm-platform/llm-service/server.py`
    *   **Función encontrada:** `generate(req: GenerateRequest)`
    *   **Descripción de su propósito:** Actúa como un servidor Proxy (FastAPI) que recibe peticiones del backend principal y las reenvía a una instancia local de Ollama (`http://127.0.0.1:11434/api/generate`). El modelo configurado por defecto es `llama3.1:8b`.

*(No se encontraron integraciones con OpenAI, Mistral, Claude, Gemini, LangChain, RAG ni Vector Databases en el código de producción).*

## 2. MAPA DE LLAMADAS
Los componentes que llaman al servicio de IA están exclusivamente vinculados al Frontend (interfaz de usuario).

**Flujo completo detectado:**
Usuario interactuando en Frontend (Dashboard/Chat)
↓
Backend FastAPI (`backend/app/routers/llm.py` -> `llm_chat()`)
↓
LLM Service Proxy (`llm-service/server.py` -> `generate()`)
↓
Ollama API local (`127.0.0.1:11434`)
↓
Respuesta en texto vuelve al Frontend

## 3. IMPACTO REAL EN EL TRADING

*   **Pregunta 1: ¿La IA participa directamente en decisiones de compra?**
    *   **NO.**
*   **Pregunta 2: ¿La IA participa directamente en decisiones de venta?**
    *   **NO.**
*   **Pregunta 3: ¿La IA genera señales de trading?**
    *   **SÍ** (Pero de forma pasiva y puramente informativa/consultiva. No ejecuta ni inserta órdenes en la base de datos).
    *   **Archivo:** `backend/app/routers/llm.py`
    *   **Función:** `llm_chat()`
    *   **Prompt utilizado (Línea 92-232):** *"Eres un analista profesional de trading de criptomonedas... Proponer ESCENARIOS DE ENTRADA Y SALIDA con alta probabilidad..."*
    *   **Entrada enviada al modelo:** Un resumen estadístico de las últimas velas, EMAs, VWAP, RSI, MACD + el mensaje de texto del usuario.
    *   **Salida esperada:** Un análisis textual con un BUY SETUP o SELL SETUP sugerido.
*   **Pregunta 4: ¿La IA modifica parámetros del bot?**
    *   **NO.** Todos los parámetros (RSI, EMA, SL, TP) están definidos estáticamente en variables de configuración o calculados de forma determinista en `worker_bot.py`. La IA no tiene capacidad de escritura sobre estos.

## 4. QUÉ OCURRE SI APAGAMOS OLLAMA
Tras revisar el acoplamiento de los módulos, si el servicio Ollama deja de funcionar:
*   **¿El bot sigue operando?** SÍ.
*   **¿El bot deja de operar?** NO.
*   **¿Se desactiva alguna funcionalidad?** SÍ, el chatbot o asistente de análisis del Frontend.
*   **¿Se pierden reportes?** NO.
*   **¿Se pierde generación de señales algorítmicas?** NO.
*   **¿Se produce error fatal?** NO.

**Módulos que fallarían:**
*   El endpoint `POST /llm/chat` en el backend fallará devolviendo un código `503 Service Unavailable` o un mensaje de error genérico. 
*(Evidencia: `llm-service/server.py` líneas 54-61 manejan las excepciones de red si Ollama está caído, impidiendo que el backend explote).*

## 5. FRECUENCIA DE USO DEL LLM
*   **¿Cada cuánto se invoca la IA?** Solo cuando el usuario consulta (Bajo demanda).
*   **Evidencia:** El llamado a la IA está encapsulado dentro del router `@router.post("/chat")` en el backend. No hay ningún ciclo `while` ni *cronjob* en los workers de trading (`worker_bot.py`, `worker_ingest.py`) que apunten al `LLM_SERVICE_URL`.

## 6. COSTO COMPUTACIONAL
*   **Consumo esperado de CPU:** **Alto** (si se corre sin GPU, el procesamiento de inferencia saturará todos los núcleos).
*   **Consumo esperado de RAM:** **Alto** (Aprox. 6GB a 8GB de RAM bloqueados solo para mantener `llama3.1:8b` en memoria).
*   **Consumo esperado de GPU:** **Alto** (Aprox. 6GB+ VRAM requerida para inferencia fluida).
*   **Clasificación General:** **Alto**.

## 7. DEPENDENCIA DEL NEGOCIO
**Categoría C**
*La IA solo genera explicaciones, reportes o análisis. No afecta el trading.*

**Justificación técnica:** El motor de trading (`worker/worker_bot.py`) basa sus decisiones de apertura y cierre mediante la función `generate_signal_for_asset()` en la línea 1366. Esta función utiliza algoritmos matemáticos duros (`calculate_ema`, `calculate_rsi`, análisis de estructura SMC) de manera local. No hay ninguna librería de IA importada ni request HTTP hacia el `llm-service` en toda la fase de ejecución de la orden. El LLM actúa estrictamente como una capa de "Asesor de Texto" encapsulada.

## 8. RECOMENDACIÓN DE MIGRACIÓN
*   **¿Se requiere GPU para producción?** Si mantienes Ollama, SÍ, es altamente recomendable para evitar respuestas que tarden más de 30-60 segundos.
*   **¿Cuánta VRAM mínima se necesita?** 8GB VRAM (Ej. NVIDIA RTX 3090, A4000 o equivalente) para cargar `llama3.1:8b`.
*   **¿Puede ejecutarse solo con CPU?** Sí, pero el rendimiento de la experiencia del chat será extremadamente lento y el servidor podría colgarse temporalmente bajo carga.
*   **¿Puede reemplazarse Ollama por API externa?** Sí, de manera muy sencilla. Puesto que el sistema actualiza texto contra texto, basta cambiar el código de `llm-service/server.py` para enrutar el "prompt" a OpenAI (GPT-4o-mini) o Anthropic.
*   **¿Qué servidor recomiendas para producción?**
    *   **Si apagas/descartas Ollama:** Un VPS Linux Básico (2 vCores, 4GB RAM) por ~$10-$20 USD al mes.
    *   **Si mantienes Ollama local:** Un servidor Cloud GPU (AWS EC2 g4dn, RunPod, o DigitalOcean GPU Droplet) por ~$100-$300 USD al mes.

## 9. EVIDENCIA OBLIGATORIA (Resumen de Trazabilidad)

*   **Archivo:** `llm-service/server.py`
    *   **Ruta:** `/Users/angosafu_server/crypto-llm-platform/llm-service/server.py`
    *   **Función:** `generate()`
    *   **Fragmento:** `resp = requests.post(OLLAMA_URL, json=payload, timeout=120)` (Demuestra conexión a API local en lugar de nube externa).
*   **Archivo:** `backend/app/routers/llm.py`
    *   **Ruta:** `/Users/angosafu_server/crypto-llm-platform/backend/app/routers/llm.py`
    *   **Función:** `llm_chat()`
    *   **Fragmento:** `@router.post("/chat")` y `resp = requests.post(LLM_SERVICE_URL, json={"prompt": prompt, "max_tokens": 512})` (Demuestra que la única vía de activación de la IA es mediante una petición HTTP POST originada manualmente, no programáticamente por el bot de operaciones).
