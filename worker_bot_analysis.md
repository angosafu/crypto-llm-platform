# Análisis de `worker_bot.py`

Este documento detalla el funcionamiento de cada función y componente dentro del script `worker_bot.py`, responsable de la generación de señales de trading y ejecución automática en la plataforma.

## 1. Configuración e Inicialización

### Imports y Cliente OKX
- **Líneas 1-20**: Importa librerías estándar (`math`, `json`, `datetime`) y de base de datos (`sqlalchemy`).
- **OKX Client**: Intenta inicializar `OKXClient`. Si falla (como en el error reportado), el bot continúa con `okx_bot = None`, lo que deshabilita la ejecución de órdenes pero permite la generación de señales simuladas.

### Configuración Global (`CONFIG`)
- **Líneas 26-84**: Diccionario central que define parámetros de estrategia:
  - **Tendencia**: Definiciones para ADX y penalizaciones contra-tendencia.
  - **Filtros**: ATR threshold, Chop Index, Orderflow (delta ratio).
  - **SMC**: Lookback para Fair Value Gaps (FVG), threshold de desplazamiento.
  - **Indicadores**: Periodos para EMA, RSI, MACD, ATR.
  - **Gestión de Riesgo ("Smart Risk")**: Ratios de TP (1.3R, 2.5R, 4.0R), Buffer de SL basado en ATR (0.5), Max SL (1.5%).
  - **Ejecución**: Umbrales de confianza (`min_confidence_execute` = 0.54) y cooldown (15 min).

## 2. Motores Matemáticos (Helpers)

Funciones puras para cálculos estadísticos y técnicos.

| Función | Descripción |
| :--- | :--- |
| `calculate_percentile` | Calcula el percentil N de una lista de datos. Usado para filtros dinámicos de volatilidad. |
| `get_smart_fvgs` | Identifica **Fair Value Gaps (FVG)** alcistas y bajistas en un rango, verificando si han sido mitigados por velas posteriores. |
| `analyze_structure_institutional` | Analiza la estructura de mercado en las últimas 20 velas para detectar **Break of Structure (BOS)** y desplazamientos fuertes. |
| `calculate_bollinger_bands` | Devuelve bandas superior, inferior y media (SMA) usando 2 desviaciones estándar. |
| `calculate_ema` | Media Móvil Exponencial (EMA). Maneja valores `None` iniciales. |
| `calculate_atr` | Average True Range (ATR) para medir volatilidad. |
| `calculate_rsi` | Relative Strength Index (RSI) estándar de 14 periodos. |
| `calculate_vwap` | Volume Weighted Average Price (VWAP) acumulativo. |
| `calculate_macd` | Moving Average Convergence Divergence. Retorna línea MACD, señal e histograma. |
| `calculate_adx` | Average Directional Index (ADX) para medir fuerza de tendencia. |
| `calculate_smart_orderflow` | Estima presión de compra/venta analizando la posición del cierre dentro del rango de la vela (wicks) y el volumen. |
| `resample_to_5m_ohlc` | Convierte velas de 1 minuto (base de datos) a velas de 5 minutos para análisis multi-timeframe de MACD. |

## 3. Lógica de Trading (`generate_signal_for_asset`)

Función principal que evalúa un activo específico. Se ejecuta en cada ciclo para cada moneda activa.

### Flujo de Ejecución:
1.  **Validación de Tiempo y Datos**:
    *   Verifica si la hora actual está permitida.
    *   Obtiene las últimas 1000 velas (`PriceMinute`).
    *   **Control de "Datos Viejos"**: Si la última vela tiene más de `max_data_delay` (10 min) de antigüedad, aborta para evitar señales con data obsoleta (Líneas 310-314).
2.  **Cálculo de Indicadores**: Genera todas las series técnicas (ATR, EMA50, EMA200, VWAP, RSI, MACD, Orderflow, SMC).
3.  **Filtros de Mercado**:
    *   **Chop Filter**: Evita operar si el rango de las últimas 30 velas es muy pequeño (<0.2%).
    *   **Low Volatility Filter**: Evita operar si el ATR actual está en el 20% inferior histórico.
    *   **Anti-Flip**: Evita velas excesivamente grandes (>5x ATR).
4.  **Análisis SMC y Contexto**:
    *   Detecta FVGs y si el precio los está "tocando" (tap).
    *   Detecta Liquidez (Equal Highs/Lows).
    *   Define sesgo (Bias) Alcista/Bajista comparando precio con EMA50 y VWAP.
5.  **Sistema de Puntuación (Scoring)**:
    *   Suma puntos por confluencias: Tendencia Macro (EMA200), BOS, FVG Tap, Sweep de Liquidez, Orderflow Bull/Bear, Momentum de 5m.
    *   Penaliza operaciones contra tendencia macro.
6.  **Generación de Señal**:
    *   Si el puntaje supera el umbral (`min_confluence`), define `ENTRY_LONG` o `ENTRY_SHORT`.
    *   Calcula % de confianza.
    *   Verifica **Cooldown**: No repite señal si hubo una igual en los últimos 15 min.
7.  **Smart Risk (Gestión de Riesgo)**:
    *   Calcula SL basado en estructura (Swing High/Low) o límites de FVG, con un buffer de ATR.
    *   Define TP1 (1.3R), TP2 (2.5R), TP3 (4.0R).
8.  **Persistencia y Ejecución**:
    *   Guarda la señal en la base de datos (`BotSignal`).
    *   **Auto-Ejecución**: Si `okx_bot` existe Y el activo tiene `is_trading_active` Y la confianza > 0.54, envía la orden a OKX.

## 4. Ciclo Principal (`run`)

Bucle infinito que orquesta el worker.
- Imprime banner de inicio.
- **Loop**:
    - Espera 5 segundos.
    - Abre sesión de base de datos.
    - Itera sobre todos los activos con `is_active=True`.
    - Llama a `generate_signal_for_asset` para cada uno.
    - Maneja excepciones globales y por activo para evitar que el bot muera por un error en una sola moneda.

---
**Nota sobre el Estado Actual**:
El log muestra `⚠️ Error inicializando OKX: ...`. Esto significa que la variable `okx_bot` es `None`. El script está diseñado para manejar esto: **seguirá analizando y guardando señales en la base de datos**, pero saltará el bloque de ejecución de órdenes (Líneas 627-635), operando efectivamente en modo "Solo Señales" (Paper Trading).
