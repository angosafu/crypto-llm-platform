# MODULO 12: frontend/ — Dashboard React

---

## Que Hace

Es la interfaz visual del sistema. Permite ver en tiempo real que esta haciendo el BOT: que senales genero, como les fue, el estado de los servicios, graficos de precio con indicadores, y configurar parametros sin tocar codigo.

---

## Las Paginas

### Dashboard (pagina principal)
Muestra la lista de activos monitoreados con su estado. Desde aqui puedes entrar al detalle de cada activo.

### Performance
Tabla interactiva que muestra TODAS las senales ejecutadas con sus resultados:
- Cada fila es una senal: simbolo, direccion, entry, SL, TPs, resultado
- Codigo de colores: verde para TP_HIT, rojo para SL_HIT, naranja para TIMEOUT
- Filtro por simbolo
- Columnas configurables (puedes ocultar las que no necesitas)
- Se actualiza automaticamente cada 10 segundos

### Detalle de Activo (PriceChart)
Grafico interactivo de velas japonesas con:
- Indicadores tecnicos: SMA, EMA, Bollinger Bands, RSI, VWAP
- Marcadores de senales (entry, SL, TP)
- Export a PDF o Excel

### Configuracion (Settings)
Panel para modificar la configuracion del BOT en runtime:
- Rollout stage (FULL, CANARY_1, CANARY_3, SHADOW)
- Activar/desactivar DAY_MODE y SWING_MODE enforcement
- Guardrails (enable/disable, parametros)
- Sub-80 execution (simbolos permitidos)
- Overrides por simbolo

### Historial OKX
Tabla con las ordenes reales sincronizadas desde el exchange: fills, PnL, comisiones.

### Chat LLM
Interfaz de chat con el modelo local (llama3.1:8b via Ollama). Permite hacer preguntas sobre el mercado y obtener analisis.

---

## Monitor de Salud (siempre visible)

En la barra superior de todas las paginas hay indicadores de estado de los servicios:

| Servicio | Verde | Naranja | Rojo |
|---|---|---|---|
| Backend API | Respondiendo | - | No responde |
| LLM Service | Ollama activo | - | No disponible |
| Bot Worker | Heartbeat reciente | Heartbeat >60s | Sin heartbeat |
| Ingest Worker | Heartbeat reciente | Heartbeat >60s | Sin heartbeat |

Se actualiza cada 5 segundos consultando `/system/status`.

---

## Como Se Conecta

```
Frontend (React en browser)
    ↕ HTTP/JSON
Backend API (FastAPI en localhost:8000)
    ↕ SQLAlchemy
Base de datos (cryptodb.sqlite)
```

El frontend NUNCA accede a la base de datos directamente. Todo pasa por la API.

---

## Stack Tecnico

- React + TypeScript + Vite
- Axios para llamadas HTTP
- lightweight-charts para graficos
- jsPDF + XLSX para exports
