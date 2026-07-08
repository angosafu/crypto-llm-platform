PROPUESTA DE MEJORA SL Y TP

Aquí tienes mis recomendaciones directas basadas en la lógica de tu plataforma:

### 1. Estrategias para disminuir los Stop Loss (SL)

El objetivo aquí es evitar entrar en "falsos positivos" y colocar el SL en lugares lógicamente más seguros, no solo matemáticamente más amplios.

* **Filtro de Volumen en la Vela Gatillo (Day Mode):** El sistema actualmente exige que la vela gatillo tenga un fuerte rechazo con una mecha igual o superior al 50% del tamaño total para denotar absorción institucional. Sin embargo, una mecha sin volumen no es absorción, es falta de liquidez. Añadir un filtro que exija que el volumen relativo (RVOL) de esta vela sea mayor a 1.2 o 1.5 reducirá drásticamente las entradas en mechas "falsas" que luego terminan en SL.
* **Ajuste del Nivel de Entrada Limit (Day Mode):** La estrategia coloca la entrada Limit al 50% del cuerpo de la vela de rechazo, o 0.25 si la tendencia es muy fuerte. Si acercas esta orden Limit más hacia el extremo de la mecha (por ejemplo, al 70% de la mecha de rechazo), el precio tocará tu orden menos veces, pero cuando lo haga, estarás más cerca del punto de invalidación estructural. Esto te permite reducir el multiplicador del Stop Loss (que actualmente es de 1.15 a 1.45 veces el ATR de 5 minutos) sin asfixiar el trade.
* **Confirmación Estructural Post-Barrido (Alpha Reversal):** Para las reversiones, el motor entra en contra de la última vela tras romper el mínimo/máximo de los últimos 20 periodos y exige un rechazo con ratio de al menos 0.50. Exigir que el RSI de 14 periodos esté por debajo de 45 antes de la reversión LONG es un buen paso, pero sigues operando un cuchillo cayendo. Podrías disminuir enormemente los SL si exiges que la *siguiente* vela de 1 minuto cierre por encima del máximo de la vela de rechazo. Es decir, esperar confirmación de giro en lugar de atrapar la caída en seco.

### 2. Estrategias para mejorar los Take Profit (TP)

Los Take Profits fijos asumen que el mercado siempre dará el mismo recorrido, lo cual es irreal. Mejorar los TP significa adaptarlos a lo que el mercado ofrece en ese momento.

* **Transición de TP Fijo a Trailing Stop Basado en EMA (Day Mode):** Actualmente usas un TP1 fijo de 1.4R (alts) o 1.8R (BTC), y un TP2 de 2.6R a 3.0R si el ADX es fuerte. Ya que operas a favor de la estructura macro utilizando la EMA 50 y la EMA 200 en temporalidad de 5 minutos, en lugar de cerrar el 100% en TP2, podrías activar un *Trailing Stop* dinámico que siga la EMA 20 o la EMA 50 de 1 minuto. Esto te permite capturar tendencias extendidas masivas cuando el ADX supera los 30 puntos.
* **TP Basado en Estructura (SMC):** El motor "Day Mode" se describe como "escalado y continuación SMC". Los conceptos de Smart Money Concepts (SMC) se basan en la liquidez. En lugar de proyectar un 1.4R o 2.6R ciegamente, proyecta los TPs hacia los máximos/mínimos previos (Swing Highs/Swing Lows) relevantes en la temporalidad de 5m o 15m. El precio suele buscar esa liquidez antes de revertir.
* **Gestión de Breakouts (Alpha Expansion):** En esta estrategia, buscas rupturas violentas con expansión de rango superior a 1.80x y un RVOL mayor a 1.50, después de una compresión donde el ratio del ATR es menor a 0.80. La naturaleza de los breakouts es que a menudo experimentan un "re-test" (retroceso al nivel roto). Para mejorar la rentabilidad aquí, es vital tomar un TP parcial agresivo en el primer impulso fuerte para asegurar ganancias, y luego mover el SL a *breakeven* (precio de entrada) para evitar que el re-test te convierta un trade ganador en un Stop Loss.



PROPUESTAS DE MEJORA SEÑALES

Aquí tienes propuestas algorítmicas directas para purificar la calidad de las señales de tus motores:

### 1. Mejoras de Calidad para el "Day Mode" (SMC & Tendencia)

Actualmente, este motor tiene buenos fundamentos direccionales, pero puede estar entrando en retrocesos que en realidad son cambios de tendencia.

* **Integración Estricta del VWAP como Filtro de Régimen:** La documentación menciona que calculas el VWAP Intra-diario, pero no detallas una regla de bloqueo con él.
* **Propuesta:** Exigir que para compras (LONG), el precio no solo tenga la `EMA 50 > EMA 200`, sino que *obligatoriamente* el precio actual de 1m esté por encima del VWAP. El VWAP es el precio promedio institucional; operar en su contra en temporalidades cortas destruye el Win Rate.


* **Confirmación de Micro-Estructura (mBOS) antes del Limit:** Actualmente, tras identificar la vela gatillo con un rechazo superior al 50%, colocas la orden Limit ciega al 50% de la mecha.
* **Propuesta:** No actives la orden Limit inmediatamente. Exige que la vela *siguiente* a la vela gatillo cierre a favor de tu dirección (por encima del máximo de la vela gatillo para un LONG). Una vez ocurra esta confirmación de giro (micro-Break of Structure), recién ahí lanzas el Limit al 50% de la mecha original. Esto te salvará de que el precio simplemente siga de largo ignorando el agotamiento.


### 2. Mejoras de Calidad para "Alpha" (Breakouts & Reversals)

El motor Alpha opera escenarios de alta volatilidad donde el precio se mueve rápido, lo que significa que las señales falsas ("Fakeouts") son tu mayor enemigo.

* **Filtro de "Correlación de Mercado" para Expansiones:** La estrategia Alpha Expansion busca rupturas violentas con un RVOL > 1.50 tras una compresión. Sin embargo, si un altcoin rompe al alza mientras Bitcoin está cayendo, ese breakout tiene más del 60% de probabilidades de fallar.
* **Propuesta:** Agrega un filtro de correlación macro. Si la señal es un LONG en una altcoin, verifica que el precio de BTC en 15m esté por encima de su propia EMA 50. Si BTC no apoya el movimiento, bloquea la expansión de la altcoin.


* **Mejora del RSI Exhaustion con Divergencias (Reversals):** Para las reversiones, actualmente exiges que para un LONG se venga de una fuerte caída con un RSI(14) por debajo de 45. Un RSI de 45 aún permite mucha fuerza bajista.
* **Propuesta:** Cambia la condición estática de "RSI < 45" por una búsqueda de **Divergencia Alcista/Bajista**. Exige que el precio haya roto el mínimo de 20 periodos (haciendo un *Lower Low*), pero que el valor del RSI en ese nuevo mínimo sea *mayor* que el valor del RSI en el mínimo anterior (*Higher Low*). La divergencia confirma matemáticamente que la fuerza del movimiento se ha secado.



### 3. Filtro de Contexto Global (Afecta a ambos motores)

* **Filtro de Hora/Volumen de Sesión (Kill Zones):** Los motores de 1m y 5m sufren mucho durante la sesión asiática temprana o en fines de semana por falta de liquidez direccional.
* **Propuesta:** Implementar "Kill Zones" de alta probabilidad (por ejemplo, solapamiento de sesión Londres/Nueva York). Puedes programar el bot para que sea mucho más restrictivo (exigiendo un ADX de 15m > 30 en lugar de 20) durante las horas de bajo volumen histórico.

Implementando la confirmación de giro en Day Mode y la divergencia en Alpha Reversals, vas a notar que el bot abrirá menos operaciones al día (quizás bajes la frecuencia a la mitad), pero esas operaciones tendrán una probabilidad matemática de tocar el TP mucho más alta.


1. Integración del Perfil de Volumen en "Day Mode"
Actualmente, el motor "Day Mode" calcula la entrada Limit de forma estática: la coloca al 50% del cuerpo de la vela de rechazo (o al 0.25 si la tendencia es muy fuerte) tras identificar una mecha de agotamiento.

Para afinar esto y aumentar tu Win Rate, debemos hacer que el bot busque el Point of Control (POC) o los High Volume Nodes (HVN) dentro de esa mecha.

Lógica de Ejecución (Paso a Paso)
Cálculo del Perfil: El sistema ya calcula el VWAP anclado al inicio del "día" configurado. Debes añadir el cálculo del Session Volume Profile (SVP) anclado al mismo periodo temporal.

Detección de Nodos: El algoritmo debe identificar los niveles de precio con mayor densidad de transacciones (HVN) de las últimas 4 a 6 horas operativas.

Condición de Intersección (Filtro de Calidad):

Se forma la vela gatillo con un rechazo igual o superior al 50% del tamaño de la vela.

El bot proyecta el rango de precio de esa mecha y verifica si existe un HVN relevante dentro de ese espacio.

Ajuste Dinámico del Entry Limit:

Escenario A (Confluencia): Si hay un nodo de alto volumen dentro de la mecha, la orden Limit ya no va al 50% del cuerpo, sino que se ancla exactamente al nivel de precio de ese HVN. Aquí es donde están las órdenes institucionales limitadas esperando ser llenadas.

Escenario B (Vacío de Liquidez): Si la mecha de rechazo se formó en una zona de bajo volumen (Low Volume Node), significa que la mecha fue solo ruido por falta de liquidez. El bot cancela la orden y evita un Stop Loss casi seguro.

