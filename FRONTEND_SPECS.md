# Frontend Technical Specifications - PriceChart.tsx

## 1. Layout Blueprint (Estructural)

```text
+-----------------------------------------------------------------------+
|  ROOT CONTAINER                                                       |
|  CSS: display: flex, flexDirection: column, height: 100%              |
+-----------------------------------------------------------------------+
|                                                                       |
|  [HEADER TOOLBAR]                                                     |
|  CSS: display: flex, justifyContent: space-between, marginBottom: 5px |
|  Height: Flexible (~40px)                                             |
|                                                                       |
+-----------------------------------------------------------------------+
|                                                                       |
|  [CHART AREA CONTAINER]                                               |
|  CSS: flex: none, height: 500px, marginBottom: 0px                    |
|  Content: Canvas (Lightweight Charts)                                 |
|                                                                       |
|  <----------------------- 0px GAP ------------------------>           |
|                                                                       |
+-----------------------------------------------------------------------+
|                                                                       |
|  [SIGNAL HISTORY TABLE CONTAINER]                                     |
|  CSS: marginTop: 0px, padding: 0px                                    |
|                                                                       |
|  [HEADER Title]                                                       |
|  Tag: <h4> ... </h4> (Compact Size)                                   |
|  CSS: marginBottom: 0px                                               |
|                                                                       |
|  [TABLE GRID]                                                         |
|  CSS: width: 100%, borderCollapse: collapse, fontSize: 0.85rem        |
|                                                                       |
+-----------------------------------------------------------------------+
```

## 2. Configuración Detallada de Componentes

### A. Header Toolbar
*   **Alineación**: `space-between` (Elementos distribuidos a los extremos).
*   **Margen Inferior**: `5px` (Separación mínima con el gráfico).
*   **Controles**:
    *   **Selector Modo**: Botones `FUTURES` / `SPOT`.
    *   **Bot Status**: Botón Toggle Color Verde/Rojo (`#e8f5e9` / `#ffebee`).
    *   **Intervalos**: Botones `1m`, `5m` (Color Activo: `#2962FF`).

### B. Chart Area (Gráfico)
*   **Altura Fija**: `500px`.
*   **Ancho**: Dynamic `100%`.
*   **Márgenes**: Extrictamente `0px` abajo para pegar la tabla.
*   **Leyenda**: Flotante (`position: absolute`) en la parte superior central. Border Radius `20px`.

### C. Signal History Table (Tabla)
*   **Contenedor**: Sin padding (`padding: 0`).
*   **Título**: Etiqueta `<h4>`, sin margen inferior.
*   **Estilos de Tabla**:
    *   `min-width`: `1000px` (Scroll horizontal si es necesario).
    *   `font-size`: `0.85rem` (Compacto).
*   **Cabecera (`<thead>`)**:
    *   `background-color`: `#f9f9f9`.
    *   `border-bottom`: `2px solid #eee`.
    *   `color`: `#666`.
*   **Celdas (`<td>`)**:
    *   `padding`: `6px 8px`.
    *   `white-space`: `nowrap` (No romper líneas).

## 3. Glosario de Campos (Technical Definitions)

| Campo | Definición Técnica | Fuente de Datos |
| :--- | :--- | :--- |
| **Action** | Botón para ejecución manual de trade vía API. | `onManualTrade` callback |
| **KRYPTO** | Símbolo del activo (ej. BTCUSDT). | `s.asset.symbol` |
| **Time** | Timestamp de la señal (UTC -> Local). | `s.timestamp` |
| **Señal** | Dirección del trade (LONG/SHORT/BUY/SELL). | `s.signal` |
| **Score** | Calificación algorítmica de calidad (0-100). | `metrics.score_total` |
| **Precio Entrada** | Precio al momento de la señal. | `metrics.price` (Formatted) |
| **SL** | Stop Loss (Protección de pérdida). | `metrics.sl` (Formatted) |
| **TP1..3** | Take Profit Levels (1, 2, 3). | `metrics.tpX` (Formatted) |
| **SLTP** | **Live PnL Tracker**. Precio actual del activo. Se congela si toca SL o TP3. | `currentTicker` vs `metrics` |
| **Semaforo** | Indicador Visual de Resultado. Rojo = Loss, Verde = Win, Null = Running. | Lógica en frontend (`PriceChart.tsx`) |
| **Confianza %** | Nivel de confianza del modelo. | `s.confidence * 100` |

---
**Notas de Desarrollo:**
*   La separación visual entre Gráfico y Tabla está controlada por `marginBottom: 0` en el gráfico y `marginTop: 0` en la tabla.
*   Los valores de precio (SL, TP, SLTP) usan `formatPrice()` para soportar hasta 8 decimales en monedas de bajo valor (PEPE, SHIB).
