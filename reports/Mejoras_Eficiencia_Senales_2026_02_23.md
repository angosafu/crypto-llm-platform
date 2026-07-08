# Análisis Técnico y Mejoras de Eficiencia de Señales (2026-02-23)

Tras una revisión exhaustiva de la arquitectura del bot (Worker, Processor, Filters, Risk), destaco las siguientes apreciaciones y propuestas para escalar la **eficiencia, precisión (win rate) y adaptabilidad** de las señales generadas:

---

## 🏗️ 1. Arquitectura y Orquestación (`worker_bot.py` & `processor.py`)

### Apreciaciones:
- El pipeline ha evolucionado hacia un sistema modular con un **módulo Alpha** (`try_generate_alpha_signal`) como generador temprano de señales que se inyectan en el sistema estándar.
- Existen mecanismos avanzados como `Dual VWAP` (shadow/legacy) y overrides dinámicos por símbolo (F4) que demuestran una arquitectura madura.
- **Cuello de botella en latencia de datos (`max_data_delay`):** Si una vela tarda más del límite estricto establecido, el bot ignora el activo. En cryptos de baja capitalización o latencias de exchange, esto resulta en señales "perdidas".

### 🔧 Mejoras Propuestas:
1. **Fallback Dinámico para Datos Atrasados:** En lugar de abortar abruptamente por `max_data_delay`, implementar un relleno de velas ausentes ("forward-fill") usando el último precio disponible si el atraso es marginal (ej. < 3 velas de 1m) o utilizar un umbral dinámico de atraso basado en la liquidez histórica del activo.
2. **Priorización de Confirmación del Módulo Alpha:** Asegurar que si el módulo Alpha encuentra una señal ("TREND" o "ALPHA" origin), los filtros estándar (como el límite de Chop basado en historial de 30 velas) asuman la confirmación del nuevo régimen sin requerir tanta historia precalculada, evitando bloqueos por "inconsistencias temporales".

---

## 📊 2. Filtros Técnicos y de Calidad de Tendencia (`day_mode/filters.py`)

### Apreciaciones:
- La validación `check_trend_quality` protege al capital en situaciones de *squeeze*, *flat slope*, *whipsaw* y *BB width*. 
- El chequeo de bandas de Bollinger (BB width) usa el precio para estandarizar (ej. `(4 * std_dev) / price < 0.012`), pero establece un mínimo estático de `0.012`. 
- El `check_structure_gate` castiga (Hard/Soft block) fuertemente cualquier discordancia contra la EMA200, a menos que se active el `soft_override_enabled`.

### 🔧 Mejoras Propuestas:
1. **Dinamización del Filtro de Volatilidad (Squeeze / BB Width):** Los valores estáticos como `0.012` en `min_width` pueden ser restrictivos en activos maduros (ej. BTC o ETH) o muy permisivos en memecoins (ej. PEPE). Este umbral debe ser ajustado dinámicamente utilizando el ATR% promedio de los últimos N días o configuraciones específicas (SSOT) por activo/tier.
2. **Asimetría de Tolerancia VWAP (`check_timing_filters`):** Hay mucha configuración cruzada entre el modo dual, legacy, y vwap clásico. Se recomienda consolidar la validación VWAP a un **Dual Framework Simplificado:** Si el precio cruza el VWAP de corto plazo, permitir la entrada siempre y cuando la pendiente (slope) del VWAP primario acompañe la dirección, reduciendo las denegaciones en "rebotes engañosos" (fakeouts).

---

## 🛡️ 3. Gestión de Riesgo y Operativa (`day_mode/risk.py`)

### Apreciaciones:
- La asignación de *Take Profit parcial* se encuentra estrictamente delimitada por un switch global `DAY_TP_MODE` y un mínimo de ADX (`adx_15m >= 30`).
- Si el ADX es entre 20 y 29, la directiva explícitamente fuerza un "TP1_ONLY" desactivando asimétricamente el TP2 a pesar de ser operaciones en tendencia.
- La protección direccional de SL utiliza `sl_buffer_atr`.

### 🔧 Mejoras Propuestas:
1. **Sliding Take-Profit en ADX Medio:** Los regímenes de ADX entre 20 y 29 ("MID") poseen fuerza suficiente para continuación. Desactivar el TP2 y forzar TP1 excluye la captura de recorridos largos ("runners"). Sugerencia: Implementar un TP particionado modificado para ADX Medio (ej. 80% en TP1 y 20% en TP2 o *Trailing Stop* activado post-TP1) en lugar de un único cierre (100%/0%).
2. **Scaling Automático del Buffer SL:** Cuando un activo está en un régimen impulsivo fuerte (ADX > 35), el `sl_buffer_atr` estático puede hacer que el bot salga prematuramente debido al *noise* o volatilidad extra. Propuesta: Escalar dinámicamente el `sl_buffer_atr` si el ADX es extremo (aumentar para dar margen de respiración) o si el activo está en "anti-climax".

---

### Resumen del Plan de Ejecución Prioritario:
1. Re-calibrar el bloque y log de `max_data_delay` para recuperar señales en activos rezagados o de bajo print.
2. Refactorizar la estandarización del `min_width` de Bollinger utilizando cálculos relativos (Volatilidad Implícita o ATR Persistente) para evitar bloqueos innecesarios en activos top-cap.
3. Actualizar la gestión de salidas en `day_mode/risk.py` para aprovechar movimientos mayores a TP1 en escenarios de mercado "MID-tending" (ADX 20-30).
