Es una excelente pregunta. En la versión **v26.0 SMC QUANT MODEL**, la gestión de salida (TP y SL) dejó de ser estática (números fijos) y pasó a ser **Estructural y Dinámica**.

Aquí tienes el desglose exacto de cómo el script define estos precios matemáticamente:

### 1. Definición del Stop Loss (SL) 🛑
El SL es la base de todo. No se define arbitrariamente, sino por **Estructura de Mercado** con un límite de seguridad.

* **Paso A: Ubicación Estructural (SMC)**
    * **LONG:** Se busca el último **Swing Low** (mínimo de las últimas 20 velas).
    * **SHORT:** Se busca el último **Swing High** (máximo de las últimas 20 velas).
    * *Lógica:* Si el precio rompe ese nivel, la tesis del trade se invalida (Market Structure Shift en contra).

* **Paso B: El "Aire" (Buffer)**
    * Al nivel estructural se le agrega/resta un pequeño margen para evitar ser sacado por volatilidad (mechas).
    * **Fórmula:** `Buffer = ATR actual * 0.2` (Configurable en `sl_buffer_atr`).

* **Paso C: El "Hard Cap" (Protección de Cuenta)**
    * Si el Swing High/Low está demasiado lejos (porque la vela es gigante), el bot corta el SL para no arriesgar demasiado.
    * **Regla:** El SL nunca puede estar a más del **0.7%** de distancia del precio de entrada (`max_sl_pct: 0.007`). Si el cálculo estructural da 1.5%, el bot lo fuerza a 0.7%.

### 2. Cálculo del Riesgo ("R") ⚖️
Una vez definido el SL, el bot calcula la distancia de riesgo unitaria.
* **Fórmula:** `Riesgo = | Precio Entrada - Precio SL |`
* *Ejemplo:* Si entras en 100 y tu SL es 99, tu Riesgo (R) es 1.

### 3. Definición de Take Profits (TP) 🎯
Los TPs se proyectan como multiplicadores de ese Riesgo (R), adaptándose a la "energía" del mercado.

* **TP1 (Asegurar): Ratio 1:1**
    * **Fórmula:** `Entrada + (1 * Riesgo)`
    * *Objetivo:* Llegar aquí permite mover el Stop a Breakeven o tomar parciales rápidos. Es la meta conservadora.

* **TP2 (Target Principal - Dinámico): Ratio 1.5 o 2.0**
    * Aquí entra la **Inteligencia Adaptativa**.
    * Si el mercado está "Lento" (`is_low_vol` = True): El bot baja sus expectativas y pone el TP2 en **1.5x Riesgo**.
    * Si el mercado es "Normal/Fuerte": El bot busca el estándar institucional de **2.0x Riesgo**.
    * *Lógica:* No pedirle 2R al mercado si apenas tiene fuerza para moverse.

* **TP3 (Moonbag): Ratio 1:3**
    * **Fórmula:** `Entrada + (3 * Riesgo)`
    * *Objetivo:* Capturar movimientos expansivos (Home Runs).

---

### Ejemplo Numérico Real (BTC Futures)

Imagina que **BTC está en 90.000**.
1.  **Señal:** `ENTRY_LONG`.
2.  **Estructura:** El último mínimo (Swing Low) fue en **89.800**.
3.  **ATR:** El ATR es de 50 USD.

**Cálculo del Bot:**
1.  **Buffer:** `50 * 0.2 = 10 USD`.
2.  **SL Preliminar:** `89.800 - 10 = 89.790`.
3.  **Check Cap:** La distancia es 210 USD (0.23%). Es menor al tope de 0.7% (630 USD). **SL Aprobado en 89.790**.
4.  **Riesgo (R):** `90.000 - 89.790 = 210 USD`.

**Salidas:**
* **TP1:** 90.000 + 210 = **90.210** (Ratio 1:1)
* **TP2:** 90.000 + (210 * 2) = **90.420** (Ratio 1:2, asumiendo volatilidad normal)
* **TP3:** 90.000 + (210 * 3) = **90.630** (Ratio 1:3)

Esta lógica hace que tu bot deje de "adivinar" precios y empiece a operar basándose en la **geometría real** del gráfico en ese momento exacto.