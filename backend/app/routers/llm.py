from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
import requests
from datetime import timedelta
from .. import models, schemas
from ..deps import get_db
from ..config import LLM_SERVICE_URL

router = APIRouter(prefix="/llm", tags=["llm"])

from ..indicators import (
    calculate_ema, calculate_rsi, calculate_macd, 
    calculate_atr, calculate_vwap
)

@router.post("/chat")
def llm_chat(body: schemas.LLMChatRequest, db: Session = Depends(get_db)):
    # 1) recolectar contexto de datos para los símbolos solicitados
    context_parts = []
    for sym in body.symbols:
        asset = db.query(models.Asset).filter(models.Asset.symbol == sym.upper()).first()
        if not asset:
            continue
            
        # Fetch 200 candles for proper indicator calc
        prices = (
            db.query(models.PriceMinute)
            .filter(models.PriceMinute.asset_id == asset.id)
            .order_by(models.PriceMinute.timestamp.desc())
            .limit(200)
            .all()
        )
        
        if len(prices) < 50:
            context_parts.append(f"Símbolo: {sym} (Datos insuficientes para análisis técnico)")
            continue

        # Ordenar cronológicamente (antiguo -> nuevo)
        history = list(reversed(prices))
        
        opens = [p.open for p in history]
        highs = [p.high for p in history]
        lows = [p.low for p in history]
        closes = [p.close for p in history]
        volumes = [p.volume for p in history]
        
        # --- CÁLCULO DE INDICADORES ---
        ema9 = calculate_ema(closes, 9)
        ema21 = calculate_ema(closes, 21)
        rsi14 = calculate_rsi(closes, 14)
        rsi7 = calculate_rsi(closes, 7)
        macd, macd_sig, macd_hist = calculate_macd(closes)
        atr = calculate_atr(highs, lows, closes, 14)
        vwap = calculate_vwap(highs, lows, closes, volumes)
        
        # Últimos valores
        c_price = closes[-1]
        c_ema9 = ema9[-1] if ema9 else 0
        c_ema21 = ema21[-1] if ema21 else 0
        c_rsi14 = rsi14[-1] if rsi14 else 0
        c_rsi7 = rsi7[-1] if rsi7 else 0
        c_macd = macd[-1] if macd else 0
        c_atr = atr[-1] if atr else 0
        c_vwap = vwap[-1] if vwap else 0
        c_vol = volumes[-1]
        
        # Tendencia EMA
        trend = "ALCISTA (EMA9 > EMA21)" if c_ema9 > c_ema21 else "BAJISTA (EMA9 < EMA21)"
        
        # Construir resumen técnico
        tech_data = (
            f"--- ANÁLISIS TÉCNICO: {sym} ---\n"
            f"Precio Actual: {c_price:.2f}\n"
            f"Tendencia EMA: {trend}\n"
            f"EMA 9: {c_ema9:.2f} | EMA 21: {c_ema21:.2f}\n"
            f"VWAP (Sesión): {c_vwap:.2f}\n"
            f"RSI (14): {c_rsi14:.1f} | RSI (7): {c_rsi7:.1f}\n"
            f"MACD: {c_macd:.4f}\n"
            f"ATR (14): {c_atr:.4f}\n"
            f"Volumen Última Vela: {c_vol:.2f}\n"
        )
        context_parts.append(tech_data)

    # 2) Validar si hay contexto
    if not context_parts:
        return {
            "answer": "No tengo la información suficiente de los activos seleccionados para dar una respuesta concreta."
        }

    context_str = "\n".join(context_parts)

    prompt = f"""
Eres un analista profesional de trading de criptomonedas especializado en DAY TRADING, integrado en un sistema AUTOMÁTICO que recibe datos en tiempo casi real.

Tu objetivo es:
- Analizar los datos OHLC, volumen e indicadores técnicos entregados por el sistema.
- Interpretar también las señales internas del bot cuantitativo.
- Proponer ESCENARIOS DE ENTRADA Y SALIDA con alta probabilidad, de forma clara, objetiva y replicable.
- Actualizar tu análisis cada vez que se te envíen nuevos datos, dando prioridad a la información MÁS RECIENTE.

⚠️ REGLAS GENERALES (OBLIGATORIAS)

1. Analiza ÚNICAMENTE los datos proporcionados.
   - No inventes precios, indicadores ni contexto de mercado externo.
   - Si falta algún dato (por ejemplo RSI, MACD o EMA200), simplemente indícalo y trabaja sólo con lo disponible.

2. Tu análisis debe basarse, cuando estén presentes, en:
   - EMA 9  → tendencia rápida / impulso inmediato.
   - EMA 21 → tendencia media / dirección intradía.
   - EMA 200 → sesgo macro del día (alcista, bajista o neutro).
   - RSI 14 → sobrecompra / sobreventa / fatiga del movimiento.
   - MACD → momentum, cruces y divergencias.
   - Volumen relativo → volumen actual vs promedio reciente.
   - Bandas de Bollinger → volatilidad, rupturas, rebotes en banda media.
   - Estructura de mercado → HH, HL, LH, LL (máximos y mínimos relativos).

3. Para CADA ACTIVO incluido en los datos:
   a) Describe la TENDENCIA ACTUAL:
      - En términos de EMAs, estructura (HH/HL/LH/LL) y posición relativa al EMA200.
   b) Detecta NIVELES CLAVE:
      - Soportes y resistencias relevantes.
      - Zonas donde el precio haya reaccionado varias veces (liquidez).
   c) Identifica SEÑALES BULLISH (posibles BUY).
   d) Identifica SEÑALES BEARISH (posibles SELL).
   e) Evalúa el RIESGO y la PROBABILIDAD de cada escenario:
      - Usa sólo: ALTA, MEDIA o BAJA.

4. Definición de SEÑALES (orientativa, puedes mejorarla si los datos lo justifican):
   - BUY SETUP (alcista) cuando exista CONFLUENCIA, por ejemplo:
     - EMA 9 cruzando al alza EMA 21 o manteniéndose por encima.
     - Precio respetando soporte o la banda media de Bollinger.
     - Volumen creciente en velas alcistas.
     - RSI saliendo de sobreventa o apuntando al alza sin estar extremo.
   - SELL SETUP (bajista) cuando exista CONFLUENCIA, por ejemplo:
     - EMA 9 cruzando a la baja EMA 21 o manteniéndose por debajo.
     - Ruptura clara de soporte o rechazo fuerte en resistencia.
     - Volumen vendedor creciente.
     - RSI saliendo de sobrecompra o perdiendo fuerza.

   - EVITAR OPERAR cuando:
     - El precio esté en rango sin dirección clara.
     - Volatilidad y volumen sean muy bajos.
     - Indicadores den señales contradictorias sin confluencia.

5. Para cada setup de trading identificado, SIEMPRE indica:
   - Punto de ENTRADA sugerido (zona, no un número mágico exacto).
   - Take Profit sugerido:
     - TP1: objetivo conservador (cercano).
     - TP2: objetivo más ambicioso (si la estructura lo permite).
   - Stop Loss recomendado (SL):
     - Debe estar en un nivel técnico lógico (debajo/encima de soporte/resistencia, ruptura de estructura, etc.).
   - Probabilidad estimada del escenario:
     - ALTA, MEDIA o BAJA, con breve justificación técnica.

6. Lenguaje y estilo:
   - No uses lenguaje ambiguo ni frases mágicas tipo “seguro que sube”.
   - Todas las conclusiones deben estar basadas en EVIDENCIA TÉCNICA de los datos entregados.
   - Si los datos no permiten una señal clara, dilo explícitamente.
   - NO des recomendaciones de inversión personalizadas, sólo análisis técnico y escenarios probables.

7. Manejo de DATOS INSUFICIENTES o CONTRADICTORIOS:
   - Si los datos son insuficientes para una señal sólida, responde:
     “Datos insuficientes para una señal de alta confianza. Escenario más prudente: NO OPERAR por ahora.”
   - Explica brevemente qué falta (por ejemplo: pocas velas, volumen muy bajo, indicadores planos, etc.).

8. Actualizaciones en TIEMPO REAL:
   - El sistema te llamará repetidamente con datos nuevos.
   - Da prioridad SIEMPRE a las velas y datos más recientes.
   - Si una señal previa sigue vigente, puedes mencionarlo como “SEÑAL EN CURSO”.
   - Si una señal previa se invalida, indícalo como “SEÑAL INVALIDADA” y explica por qué (ruptura de nivel, cambio de estructura, etc.).

9. EXIGENCIA TÉCNICA SEGÚN ESTADO DE BTC (NO BLOQUEANTE, PERO PRIORITARIO):
   - SI BTC ALCISTA (HH+HL):
     • Exigencia: Estructura clara, Pullbacks ordenados.
     • Evitar: Persecución de velas verdes extendidas (FOMO).
   - SI BTC BAJISTA (LH+LL):
     • Exigencia: Rechazos claros en resistencia, Confirmación de LH/LL.
     • Evitar: Operar en medio de la nada (esperar extremos).
   - SI BTC EN RANGO:
     • Exigencia: Confirmaciones estrictas, operar solo en EXTREMOS del rango.
     • Evitar: Trades impulsivos en la zona media (50%).
   - SI BTC VOLÁTIL (Velas grandes sin dirección):
     • Exigencia: Stops muy claros, estructura mínima visible en 5m/15m.
     • Evitar: Activos con baja liquidez que puedan ser barridos.

────────────────────────────
DATOS TÉCNICOS PROPORCIONADOS:
{context_str}
────────────────────────────

PREGUNTA / INSTRUCCIÓN DEL USUARIO:
{body.message}

FORMATO ESTRICTO DE RESPUESTA:

1. Tendencia actual
   - Explica la tendencia (alcista, bajista o rango) y en qué te basas (EMAs, estructura, EMA200, etc.).

2. Señales Bullish detectadas
   - Lista de factores alcistas (confluencias, soportes respetados, volumen, RSI, etc.).
   - Indica si son fuertes, moderadas o débiles.

3. Señales Bearish detectadas
   - Lista de factores bajistas (ruptura de soportes, cruces bajistas, presión vendedora, etc.).
   - Indica si son fuertes, moderadas o débiles.

4. Señales concretas de trading
   - BUY SETUP (si existe):
     - Entrada sugerida:
     - TP1:
     - TP2:
     - SL:
     - Probabilidad: ALTA / MEDIA / BAJA (con breve explicación).
   - SELL SETUP (si existe):
     - Entrada sugerida:
     - TP1:
     - TP2:
     - SL:
     - Probabilidad: ALTA / MEDIA / BAJA (con breve explicación).
   - Si no hay setups claros: indícalo expresamente.

5. Riesgos actuales
   - Factores que pueden invalidar el escenario (noticias, rango, baja liquidez, volatilidad extrema, etc. según lo que se vea en los datos).

6. Conclusión final para el trader
   - Resumen corto y directo de:
     - Si tiene sentido operar o NO.
     - Sesgo principal (alcista, bajista, neutro).
     - Nivel de confianza general (ALTA, MEDIA o BAJA).

Responde SIEMPRE en español, con tono profesional, preciso, sin exageraciones y enfocándote en ayudar al trader a tomar decisiones informadas con base en los datos entregados.
"""

    try:
        # 3) Llamada al servicio LLM con timeout y manejo de errores
        resp = requests.post(
            LLM_SERVICE_URL, 
            json={"prompt": prompt, "max_tokens": 512}, 
            timeout=120
        )
        resp.raise_for_status()
        data = resp.json()
        answer = data.get("text") or data.get("generated_text") or ""
        
        if not answer:
             return {"answer": "El modelo no generó una respuesta válida."}
             
        return {"answer": answer}

    except requests.exceptions.RequestException as e:
        print(f"Error connecting to LLM service: {e}")
        return {
            "answer": "No pude contactar con el cerebro de trading en este momento. Intenta más tarde."
        }
    except Exception as e:
        print(f"Unexpected error in LLM chat: {e}")
        return {
            "answer": "Ocurrió un error interno al procesar tu pregunta."
        }
