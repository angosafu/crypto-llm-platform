Documentación del Sistema de Trading
1. Sistema de Puntuación (Score Breakdown)
Esta sección detalla cómo el bot (
worker_bot.py
) evalúa el mercado para generar señales de compra (LONG) o venta (SHORT).

🚦 El Filtro "Portero" (Condición Obligatoria)
Antes de sumar cualquier punto, el precio debe cumplir condiciones básicas de alineación de tendencia. Si esto no se cumple, el puntaje es 0.

Tipo de Señal	Condición 1 (EMA 50)	Condición 2 (VWAP)
LONG (Compra)	Precio > EMA 50	Precio > VWAP
SHORT (Venta)	Precio < EMA 50	Precio < VWAP
📊 Componentes del Score
Si pasa el filtro anterior, se suman puntos según los siguientes criterios. La suma total determina la confianza de la señal.

A. Tendencia Macro (+1 Punto)
Alineación con la tendencia de largo plazo.

Criterio: Precio por encima (Long) o debajo (Short) de la EMA 200.
Nota: Otorga mayor probabilidad de éxito al operar a favor de la corriente principal.
B. Estructura y Momentum
Analiza la estructura del mercado (Higher Highs / Lower Lows). Solo se suma UNO de los siguientes:

Estructura Base (+2 Puntos): Quiebre simple de estructura (BOS - Break of Structure).
Momentum Breakout (+4 Puntos): Quiebre de estructura CON fuerza. Requiere:
BOS (Break of Structure).
Vela Fuerte: Cierre cerca del máximo/mínimo.
Expansión de Volumen: Volumen actual > 1.2x el promedio de 20 periodos.
C. Liquidez / Sweep
Detecta "trampas" o barridas de stops en niveles clave. Solo se suma UNO de los siguientes:

Sweep Base (+2.5 Puntos): El precio rompe un mínimo/máximo anterior pero cierra dentro del rango (rechazo).
Sweep + Power Candle (+4.0 Puntos): Barrido de liquidez seguido inmediatamente por una vela de fuerza en la dirección opuesta. (+2.5 base + 1.5 bonus).
D. FVG (Fair Value Gap)
Testeo de zonas de ineficiencia de precio.

FVG Tap (+2 Puntos): El precio entra en una zona FVG identificada.
FVG + Power Candle (+3.5 Puntos): Reacción fuerte al tocar el FVG (+2 base + 1.5 bonus).
E. Orderflow (+1 Punto)
Análisis de presión de compra vs venta intrabarra.

Criterio: Delta de volumen positivo (para Long) o negativo (para Short) significativo.
F. Confirmación MTF (+0.5 Puntos)
Alineación con temporalidad menor (5 minutos).

Criterio: Histograma MACD de 5m alineado con la dirección de la señal.
🛑 Filtros de Anulación (Veto)
La señal se descarta inmediatamente si ocurre cualquiera de estos eventos, sin importar el puntaje:

Vela "Anti-Flip": El cuerpo de la vela es > 5 veces el ATR (volatilidad extrema/peligrosa).
Proximidad a Resistencia/Soporte: (Ej: Intentar Long justo debajo de un techo doble "Equal Highs").
Datos Obsoletos: Datos de mercado con > 10 minutos de retraso.
Cooldown: Ya se generó una señal idéntica en los últimos 15 minutos.
2. Arquitectura del Sistema: Flujo de Datos
El sistema opera con una arquitectura modular donde el "Cerebro" (Bot) y los "Brazos" (Cliente OKX/Frontend) están desacoplados.

⚠️ Failed to render Mermaid diagram: Parse error on line 5
graph TD
    %% Base de Datos y APIs Externas
    DB[(PostgreSQL\nDB)]
    OKX_API[OKX Exchange API]
    
    %% Backend Components
    subgraph "Backend System"
        BOT[worker_bot.py\n(Cerebro / Análisis)]
        OKX_CLIENT[okx_client.py\n(Gestor Conexión)]
        API[main.py / FastAPI\n(Servidor Datos)]
    end

    %% Frontend Components
    subgraph "Frontend User Interface"
        UI_HIST[Tabla Historial]
        UI_MODAL[Modal Auditoría Score]
        UI_CHART[Gráfico Precios]
        BTN_EXEC[Botón Ejecutar]
    end

    %% Relaciones Lógicas
    
    %% Flujo 1: Generación de Señales
    BOT -->|1. Solicita Velas| OKX_CLIENT
    OKX_CLIENT -->|2. HTTP Request| OKX_API
    BOT -->|3. Calcula Score| BOT
    BOT -->|4. Guarda Señal y Score| DB
    
    %% Flujo 2: Auto-Trading
    BOT -->|5. Si Trading ON -> Orden| OKX_CLIENT
    OKX_CLIENT -->|6. Ejecuta Orden| OKX_API

    %% Flujo 3: Visualización Usuario
    UI_CHART -->|Solicita Data| API
    UI_HIST -->|Solicita Desglose| API
    API -->|Consulta SQL| DB

    %% Flujo 4: Ejecución Manual
    BTN_EXEC -->|POST /execute| API
    API -->|Instancia| OKX_CLIENT
    OKX_CLIENT -->|Envía Orden| OKX_API
Descripción de Componentes
worker_bot.py (El Cerebro):

Ejecuta el bucle infinito de análisis.
Calcula indicadores, aplica la lógica de Score y decide cuándo comprar/vender.
No habla HTTP directamente: Usa 
okx_client.py
 para cualquier comunicación con el exterior.
Escritura: Es el único componente que escribe nuevas señales en la Base de Datos.
okx_client.py (El Traductor):

Abstrae la complejidad de la API de OKX.
Maneja autenticación, reintentos y formato de datos.
Usado tanto por el Bot (automático) como por la API Backend (manual).
Backend API (El Servidor):

Sirve los datos al Frontend.

No toma decisiones de trading.

Permite al usuario interactuar con el sistema (activar/desactivar bots, ejecución manual).

Almacena el historial, permitiendo que el Frontend muestre datos sin depender de que el Bot esté activo en ese milisegundo.

3. Mapa Global de Archivos e Interacciones
A continuación se detalla la función de cada archivo clave y cómo se conectan entre sí. Úsalo como referencia antes de modificar 
worker_bot.py
 o cualquier otro módulo.

📂 Carpeta worker/ (El Motor de Trading)
worker_bot.py

Rol: Script principal de trading automático.
Interactúa con:
okx_client.py
: Importa la clase 
OKXClient
 para pedir velas y ejecutar órdenes.
db (SQLAlchemy): Escribe en tablas bot_signals y bot_signal_scores.
Lógica Clave: Contiene el bucle while True, la configuración CONFIG, y la función central 
generate_signal_for_asset
.
okx_client.py

Rol: Capa de abstracción para la API de OKX.
Interactúa con: Librería externa ccxt.
Lógica Clave: Autenticación, obtención de datos de mercado (fetch_ohlcv) y envío de órdenes (
execute_order
).
Quién lo llama: 
worker_bot.py
 (automático) y 
backend/app/main.py
 (manual).
📂 Carpeta backend/app/ (La API y Datos)
main.py (y api/api_v1/endpoints/)

Rol: Punto de entrada del servidor FastAPI.
Interactúa con:
models.py: Lee/Escribe en la DB.
okx_client.py: Lo instancia momentáneamente cuando el usuario hace click en "Ejecutar" desde el Frontend (POST /trade/execute).
Quién lo llama: El Frontend mediante peticiones HTTP (fetch/axios).
models.py

Rol: Define la estructura de la Base de Datos (Tablas).
Tablas Clave:
Asset: Lista de criptos activas.
BotSignal: Registro histórico de señales.
BotSignalScore: Desglose detallado de puntajes (Nuevo).
PriceMinute: Histórico de velas (usado para gráficos si no se pide directo a OKX).
schemas.py

Rol: Define qué datos se envían/reciben en la API (Pydantic models).
Nota: Define las reglas de validación de datos entre Frontend y Backend.
📂 Carpeta frontend/src/ (La Interfaz Visual)
components/PriceChart.tsx
Rol: Componente visual principal. Renderiza el gráfico y gestiona la lógica de UI.
Interactúa con:
API Backend: Hace fetch a /signals, /assets, /scores.
Lógica Clave:
initChart/updateChart: Dibuja velas, indicadores (RSI, MACD) y líneas.
handleExecuteTrade: Envía la orden manual al Backend.
🔄 Resumen de Ciclo de Cambio
Si quieres "cambiar la lógica de trading":

Editas `worker/worker_bot.py`: Cambias las reglas de `generate_signal_for_asset`.
Para probarlo: `python3 -m worker.worker_bot`
Reinicias el Bot: Para que tome los cambios.
(Opcional) Editas schemas.py/models.py: Si decides guardar nuevos datos que antes no existían.
(Opcional) Editas frontend/...: Si quieres visualizar esos nuevos datos.