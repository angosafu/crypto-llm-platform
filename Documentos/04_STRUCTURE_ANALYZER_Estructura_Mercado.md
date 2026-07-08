# MODULO 4: worker/structure_analyzer.py — Analisis de Estructura de Mercado

---

## Que Hace

Lee las velas de precio y determina la estructura del mercado usando conceptos de Smart Money Concepts (SMC). Responde tres preguntas fundamentales que el worker_bot necesita para generar senales:

1. **Donde estan los puntos de giro?** (Swing Highs y Swing Lows)
2. **En que fase esta el mercado?** (UPTREND, DOWNTREND, o RANGE)
3. **Hay lineas de tendencia validas que el precio este respetando?**

---

## Paso 1: Encontrar los Swings

Un swing es un punto de giro en el precio — un maximo local (Swing High) o un minimo local (Swing Low). El modulo los detecta usando fractales:

```
Fractal estandar (5 velas):
La vela del centro tiene el high mas alto (o low mas bajo) que las 2 velas a cada lado.

    *          ← Swing High
   / \
  /   \
 /     \

Micro-fractal (3 velas):
Solo necesita 1 vela a cada lado. Se usa para mercados rapidos.
```

---

## Paso 2: Clasificar la Estructura

Una vez identificados los swings, el modulo los clasifica comparandolos entre si:

```
Swing Highs:
  Si el nuevo High > High anterior → HH (Higher High)
  Si el nuevo High < High anterior → LH (Lower High)

Swing Lows:
  Si el nuevo Low > Low anterior → HL (Higher Low)
  Si el nuevo Low < Low anterior → LL (Lower Low)
```

Con esto determina la fase del mercado:

| Patron | Fase | Significado |
|---|---|---|
| HH + HL | **UPTREND** | Maximos y minimos cada vez mas altos — alcista |
| LH + LL | **DOWNTREND** | Maximos y minimos cada vez mas bajos — bajista |
| Mezcla | **RANGE** | Sin direccion clara — lateral |

El worker_bot usa esta fase para el componente "Market Structure" del score (2.0 puntos).

---

## Paso 3: Generar Lineas de Tendencia

El modulo busca lineas de tendencia que el precio este respetando. No cualquier linea vale — tiene un proceso de validacion estricto:

```
1. Seleccionar pivots: usa los 10 swings mas recientes
   → UPTREND: usa Swing Lows (preferiblemente HL)
   → DOWNTREND: usa Swing Highs (preferiblemente LH)

2. Trazar linea entre 2 pivots usando bodies (open/close), no wicks
   → Esto simula como operan las instituciones (v27.8.0)
   → Las mechas son liquidez momentanea, los bodies son decision real

3. Validar pendiente:
   → UPTREND: la linea debe subir (pendiente > 0)
   → DOWNTREND: la linea debe bajar (pendiente < 0)

4. Verificar que no este rota:
   → Solo un CIERRE atravesando la linea la invalida
   → Las mechas (wicks) NO invalidan — pueden picar y volver

5. Contar toques:
   → Minimo 3 toques para que sea valida
   → Cada toque confirma que el mercado respeta ese nivel

6. Calcular canal paralelo:
   → Traza linea paralela por el punto mas lejano
   → Define el "canal" dentro del cual se mueve el precio
```

Si encuentra una linea valida, el worker_bot le da 1.5 puntos en el score (componente "Trend Line").

---

## Que es un BOS (Break of Structure)

Un BOS ocurre cuando el precio CIERRA por encima/debajo de un swing previo o una linea de tendencia. No basta con que la mecha toque — el body del cierre debe cruzar el nivel. Esto indica un cambio potencial en la estructura del mercado.

El worker_bot usa el BOS como parte del componente "Momentum Breakout" (4.0 puntos cuando se combina con vela fuerte + expansion de volumen).

---

## Conexiones

| Lo usa | Para que |
|---|---|
| **worker_bot.py** | Obtiene fase de mercado, lineas de tendencia, y BOS para el scoring |
| **day_mode/filters.py** | Usa la fase para validar alineacion de EMAs |
