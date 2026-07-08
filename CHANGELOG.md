# Registro de Cambios (Changelog)

Formato basado en [Keep a Changelog](https://keepachangelog.com/en/1.0.0/).
Las versiones siguen el formato vMAJOR.MINOR.PATCH.

## [v28.0.0] - 2026-03-12 — Sprint DAY_MODE: Optimización de Performance
> Ajustes basados en análisis estadístico de marzo 2026 (DAY_MODE). Objetivo: reducir SL_HIT en horas/condiciones de bajo WR y capturar más ganancia en trades ganadores.

### NUEVO
- **Trailing SL dinámico post-TP1:** Nueva función `check_trailing_stop()`. Activa solo cuando el SL ya está en Breakeven (TP1 alcanzado). Si el precio avanza ≥ 1x ATR sobre el SL actual → lo sube a (precio − 0.5x ATR). Corre en el Guard Scan de 60s junto a Trend Guard y Breakeven.
- **Kill Zone NY Slowdown (17:00 UTC):** Bloqueo total de entradas (`req_score += 99`). 0% WR en marzo.
- **Kill Zone NY Close (22:00–02:00 UTC):** Bloqueo total de entradas (`req_score += 99`). 0–12.5% WR en marzo.
- **Modo Defensivo BTC RANGE:** Veto duro `BTC_RANGE_VETO` que bloquea todas las entradas DAY_MODE cuando BTC está en contexto lateral (EMA conflicto + ADX bajo). 35.3% WR en marzo bajo esa condición. Reforzado con `size_multiplier = 0.0` en `risk_engine.py`.

### MODIFICACIÓN
- **Filtro RSI BREAKOUT_FOLLOW:** Bloqueado cuando RSI > 60 (`breakout_follow_max_rsi`). Evita entradas tardías cuando el momentum ya está agotado (RSI promedio de 69 en SL_HIT de este modo en marzo).
- **rr_ratio_tp2 reducido a niveles alcanzables:** Config estándar: 2.6x → 1.8x. Config BTC: 3.0x → 2.2x. TP2 queda a ~3.7–4.5% de la entrada. En marzo 0 de 117 operaciones PULLBACK_LIMIT llegaron al antiguo TP2.
- **RSI Exhaustion SHORT:** `pullback_rsi_min_short` elevado de 30 → 40. 34 de 35 SL_HIT en SHORT tenían RSI < 35 (promedio 28.3). Se fijó también `pullback_rsi_max_long` = 65.

### Archivos modificados
- `day_mode/processor.py` — Filtro RSI BREAKOUT_FOLLOW
- `worker/worker_bot.py` — Kill Zones, BTC RANGE veto, `check_trailing_stop()`
- `worker/risk_engine.py` — `size_multiplier = 0.0` para RANGE bias
- `backend/app/config.py` — `rr_ratio_tp2`, `pullback_rsi_min_short`, `pullback_rsi_max_long`

### Kill Zones vigentes
| Ventana (UTC) | Tipo | Motivo |
|---|---|---|
| 00:00–08:00 | 🟡 Parcial (ADX-gated) | Sesión Asiática — permite alta tendencia |
| 08:00–17:00 | 🟢 Libre | Londres + NY overlap |
| 17:00–18:00 | 🔴 Total | 0% WR histórico |
| 18:00–22:00 | 🟢 Libre | Tarde NY activa |
| 22:00–02:00 | 🔴 Total | 0–12.5% WR histórico |

### Puntos a evaluar (próximas 3 semanas)
- Sesión Asiática (00–08h): si WR < 40% sostenido → convertir a bloqueo total
- SUI / XRP / DOGE: verificar si los filtros globales mejoran su WR
- Trailing SL: cuántas activaciones y cuánto ganancia extra vs Breakeven estático

---

## [v27.8.0] - 2026-01-19
### NUEVO
- **Trendlines Institucionales:** El motor de geometría ahora ancla las líneas de tendencia a los CUERPOS de las velas (Open/Close) en lugar de las mechas.
- **Validación Estricta:** Las rupturas de tendencia ahora requieren un cierrre de vela (`Close`) confirmado más allá de la línea; las mechas ("wicks") se consideran tolerancia y no rompen la estructura.

### MODIFICACIÓN
- **Structure Analyzer:** Refactorización de `get_valid_trend_line` para usar coordenadas de cuerpo y lógica de ruptura por cierre.

## [v27.7.0] - 2026-01-19
### NUEVO
- **Riesgo Agregado:** Implementación de "Curva de Penalización Progresiva" para posiciones correlacionadas.
  - 1ª Posición: 100%
  - 2ª Posición: 70%
  - 3ª Posición: 50%
  - 4ª+ Posición: 30%

### MODIFICACIÓN
- **Risk Engine:** Reemplazo de la lógica escalonada anterior (80%/50%) por la nueva curva suave.

## [v27.6.0] - 2026-01-19
### NUEVO
- **Motor de Riesgo (Evolución):** Implementación de matriz de selección de activos basada en estados de mercado (Tendencia, Rango, Volatilidad).
- **Prompting:** Inyección de reglas cualitativas ("Exigencia Técnica") en el prompt del LLM para filtrar señales.

### MODIFICACIÓN
- **Priorización:** Ajuste de lógica en `risk_engine.py`. Ahora Grupo A tiene prioridad ALTA en volatilidad, mientras Grupo C se restringe severamente.
- **Backend:** Actualización de `routers/llm.py` con el nuevo Base Prompt enriquecido.

### Riesgo
- **Medio:** Cambia la lógica de selección de activos. Se recomienda supervisión en primeras horas.

## [v27.5.0] - 2026-01-19
### NUEVO
- **Gobernanza:** Se establece la "Configuración Base del Agente" con reglas estrictas de idioma (Español), control de cambios, versionado y logs.
- **Documentación:** Creación de `system_governance.md` como fuente de verdad para las reglas del agente.
- **Registro:** Creación de este archivo `CHANGELOG.md` para trazar todos los cambios futuros.

### MODIFICACIÓN
- **Protocolo:** El agente pasa a operar bajo la directiva de "Sistema profesional de ingeniería de software".

### Riesgo
- **Bajo:** Cambio puramente administrativo y documental. No afecta la lógica de trading en producción.

---
*Nota: Versión inicial bajo el nuevo esquema de gobernanza. La versión v27.5.0 se alinea con la numeración previa del bot (v27.4).*
