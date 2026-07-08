Plan de Ejecución por Fases
Fase 1: Cimientos y Desacople (Refactor Seguro) frontend-focus
Objetivo: Romper el componente monolítico de 1000 líneas en piezas manejables, introduciendo tipos estrictos.

Definición de Tipos (types/):
Crear archivo frontend/src/types/chart.ts.
Definir interfaces estrictas: ICandle, ISignal, IChartConfig, IIndicatorSettings.
Extracción de Utilidades:
Mover lógica matemática actual a frontend/src/utils/indicators.ts (temporalmente, sabiendo sus límites).
Escribir tests unitarios básicos para asegurar que no rompemos cálculos al moverlos.
Modularización de Componentes:
Extraer tabla de señales a components/Chart/SignalHistoryTable.tsx.
Extraer controles (botones de TF, toggles) a components/Chart/ChartControls.tsx.
Crear el wrapper ChartContainer.tsx en components/Chart/.
Fase 2: Gestión de Estado y Datos (Custom Hooks) frontend-focus
Objetivo: Limpiar la lógica de negocio del componente visual.

Crear Hook useChartData:
Encapsular la lógica de getPrices, getSignals y el polling (setInterval).
El hook devolverá { candles, signals, loading, error } usando los tipos definidos en Fase 1.
Implementar ChartCanvas.tsx:
Componente "tonto" que solo recibe datos y pinta usando lightweight-charts.
Eliminar toda lógica de petición de datos de aquí.
Integración:
Ensamblar todo en 

AssetDetail.tsx
 usando el nuevo ChartContainer.
Verificar que funciona visualmente igual que antes (Paridad Funcional).
Fase 3: La "Fuente de la Verdad" (Migración al Backend) fullstack
Objetivo: Eliminar discrepancias de cálculo moviendo la lógica al servidor.

Actualizar Modelos Backend (

backend/app/schemas.py
):
Extender el modelo de respuesta PriceSchema para incluir campos opcionales: ema50, ema200, 

rsi
, 

macd
.
Lógica en Router (

backend/app/routers/prices.py
):
Implementar cálculo de indicadores "on-the-fly" usando pandas-ta cuando se piden velas.
Opcional: Cachear estos cálculos si afecta el rendimiento.
Limpieza Frontend:
Eliminar utils/indicators.ts.
Actualizar useChartData para consumir los indicadores que ya vienen el JSON de la API.
Resultado: El gráfico mostrará EXACTAMENTE lo que ve el bot.
Fase 4: Tiempo Real (WebSockets) advanced
Objetivo: Reducir latencia y mejorar UX.

Backend WebSocket Endpoint:
Crear endpoint WS en FastAPI que emita velas nuevas conforme se insertan en DB (desde 

stream_ingest.py
).
Actualizar useChartData:
Cambiar lógica de Polling a WebSocket.
El resto de componentes NO se enteran del cambio (ventaja de haber hecho la Fase 2).
🚦 Recomendación de Inicio
Sugiero comenzar ejecutando la Fase 1 y Fase 2 de una sola vez. Son puramente refactorización de código Frontend y dejarán la casa lista para los cambios más profundos de Backend.

¿Te parece bien este roadmap? Si apruebas, puedo comenzar creando la estructura de carpetas y los tipos (Fase 1, paso 1).