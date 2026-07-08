# Plan Estratégico de Implementación de Machine Learning (ML)

Basado en la estructura de tu base de datos (`models.py`) y en la arquitectura de ejecución de tu bot (`worker_bot.py`), el sistema está en una posición inmejorable para implementar Machine Learning. Actualmente tienes una rica fuente de datos tanto de entrada (OHLC, scores de componentes) como de salida (MFE, MAE, resultados en OKX).

La idea de este plan es construir un sistema que **aprenda de sus propios errores y aciertos** sin tener que cambiar tus reglas de trading manualmente cada semana.

A continuación, detallo el diseño de arquitectura y el roadmap de implementación. **No se requieren cambios destructivos en el código actual**, el ML actuará como una capa adicional de inteligencia.

---

## 1. El Oleoducto de Datos (Data Pipeline)

Para que el bot aprenda, primero necesitamos ensamblar el "Dataset" histórico. Tenemos todo lo necesario en las tablas SQLite:

*   **Features (Variables de Entrada a aprender):**
    *   *Contexto del Mercado:* Volatilidad (ATR de 5m), Tendencia (Distancia del precio a la EMA200, MACD Histograma).
    *   *Fuerza del Setup:* Los puntajes de `BotSignalScore` (ej. cuánto score dio el "FVG Tap", "Orderflow", "Sweep").
    *   *Condición del Momento:* Día de la semana, hora UTC, sesión operativa (Asia, Londres, NY).
*   **Labels (Lo que queremos predecir):**
    *   *Éxito de la Operación:* De la tabla `SignalPerformance`, extraemos el `outcome` (`TP_HIT` o `SL_HIT`).
    *   *Excursión del Precio:* `mfe_pct` (Maximum Favorable Excursion) y `mae_pct` (Maximum Adverse Excursion). Esto nos dice "cuánto pudimos haber ganado" y "cuánto riesgo real corrimos".

---

## 2. Los 3 Modelos de Inteligencia Propuestos

Se proponen desarrollar tres modelos independientes que se complementen entre sí.

### Modelo A: Filtro Predictivo de Entradas (Clasificación)
*   **Problema Actual:** El bot entra porque la suma de puntos supera el `req_score_long`. Pero a veces, una suma de puntos en un mercado lateral termina en Stop Loss garantizado.
*   **Solución ML:** Entrenar un modelo **XGBoost Classifier**.
*   **Funcionamiento:** Justo antes de que el bot lance una orden, le pasa los features al modelo XGBoost. El modelo responde con un porcentaje: *"Hay un 82% de probabilidad estadística de que este setup termine en TP_HIT basado en los últimos 3 meses"*. Si la probabilidad es menor a tu umbral (ej. 60%), el bot aborta la entrada (Modo Shadow).

### Modelo B: Optimizador Dinámico de TP y SL (Regresión)
*   **Problema Actual:** Tienes un `sl_buffer_atr` estático y TPs definidos por un Risk/Reward fijo. Si el mercado está muy errático, te toca el SL antes de ir a tu favor. Si el mercado está explotando, cierras en TP1 y te pierdes el rally.
*   **Solución ML:** Entrenar un modelo **LightGBM Regressor**.
*   **Funcionamiento:** El modelo aprende a predecir el MAE (retroceso máximo esperado) y el MFE (impulso máximo esperado). Si el modelo detecta un setup explosivo, le indica al bot: *"Pon el SL a 1.5x ATR y el TP1 a 3x ATR, el MFE predicho es altísimo"*. Si detecta un setup débil, dice: *"Pon un TP cortísimo (Scalp) porque el precio suele devolverse rápido"*.

### Modelo C: Detector de Regímenes de Mercado (Clustering)
*   **Problema Actual:** Solo clasificamos el mercado en Tendencia o Rango usando reglas duras (EMA200, ADX).
*   **Solución ML:** Modelo No Supervisado (**K-Means** o **Hidden Markov Models**).
*   **Funcionamiento:** Analiza el OHLCV de los últimos 7 días y agrupa el comportamiento actual en "Clústeres Ocultos" (Ej. Régimen 1: Baja Liquidez Direccional, Régimen 2: Alta Volatilidad Tóxica). Le pasa esta "Fase" al `worker_bot.py` para que el bot active o desactive estrategias enteras (Ej. Apagar el "Day Mode" automáticamente en Regímenes Tóxicos).

---

## 3. Arquitectura de Implementación (Sin afectar producción)

La implementación se hará de forma modular para no romper tu `worker_bot.py`.

1.  **Carpeta `worker/ml_engine/`**: Se creará un submódulo independiente.
2.  **Job de Entrenamiento (Offline):** 
    *   Se creará un script `train_models.py`. 
    *   Correrá mediante un Cronjob cada domingo a las 00:00.
    *   Tomará toda la tabla `signal_performance` donde `status = 'CLOSED'`, limpiará los datos, entrenará el modelo XGBoost y guardará un archivo `xgboost_model_v1.pkl` (modelo empaquetado).
3.  **Motor de Inferencia (En vivo):**
    *   En `worker_bot.py`, se cargará el modelo `.pkl` en memoria al iniciar.
    *   Al final de la función `generate_signal_for_asset()`, antes de ejecutar en OKX, se llamará a `probability = ml_engine.predict_win_rate(features)`.

---

## 4. Roadmap de Ejecución (Paso a Paso)

Para llevar esto a la realidad de manera segura, te propongo este plan de acción de 4 fases:

*   **Fase 1: Extracción y EDA (Exploratory Data Analysis) [1 Semana]**
    *   Crear el script que exporte `prices_minute`, `bot_signals` y `signal_performance` a un DataFrame de Pandas.
    *   Graficar la matriz de correlación: Descubrir qué variables de tu `structure_analyzer` realmente impactan en ganar o perder.
*   **Fase 2: Desarrollo del Modelo Predictivo Base [1-2 Semanas]**
    *   Entrenar el XGBoost para predecir TP_HIT vs SL_HIT.
    *   Hacer un Backtest Histórico: *"Si el modelo ML hubiera bloqueado las entradas menores al 65% de probabilidad el mes pasado, ¿cuánto habría subido el PnL?"*.
*   **Fase 3: Despliegue en Modo "Shadow" (Prueba en vivo) [2 Semanas]**
    *   Conectar el modelo a `worker_bot.py`.
    *   El modelo evaluará todos los trades, pero **NO bloqueará ninguna ejecución real**. Solo guardará su predicción en una nueva columna de la BD (`ml_probability`).
    *   Tras dos semanas, comparar si las predicciones de la IA fueron correctas.
*   **Fase 4: Activación Live y TPs Dinámicos [Continuo]**
    *   Darle poder al modelo para bloquear trades (Filtro ML activado).
    *   Desarrollar el Modelo B (Regresión) para que asigne dinámicamente el multiplicador del Stop Loss (`sl_buffer_mult`) y los niveles de Take Profit antes de mandar la orden a OKX.

---

### Siguiente paso sugerido

Si estás de acuerdo con esta visión, el primer hito de código (Fase 1) consistiría en crear un script de Jupyter o Python (ej. `tools/ml_data_extractor.py`) que tome el archivo de la base de datos `cryptodb.sqlite` y construya el Dataset de entrenamiento limpio (X = Variables Técnicas, Y = PnL/Resultado de la orden). 

¿Te gustaría que comencemos a redactar los scripts de la Fase 1?
