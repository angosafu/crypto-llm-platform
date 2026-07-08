
# ☀️ DAY_MODE: Módulo de Trading Intradía

Este documento describe la implementación del modo operativo **Day Trading (Intradía)** para el bot de criptomonedas.

## 🎯 Objetivo
Habilitar una lógica de ejecución específica para operaciones de corta duración (Intradía/Scalping) sin alterar el comportamiento "Legacy" del bot para señales swing convencionales.

## 🚀 Cómo Habilitar
El modo se controla mediante variables de entorno en el archivo `.env`. Por defecto está **DESACTIVADO**.

```bash
# Activar Modo Día
DAY_MODE=true

# Configuración Específica
DAY_FILTER_TF=5m            # Timeframe para filtro de tendencia (EMA200)
DAY_EXEC_TF=1m              # Timeframe de análisis de entrada
DAY_MAX_TRADES_PER_DAY=8    # Límite de seguridad diario
DAY_COOLDOWN_AFTER_SL_MIN=15 # Minutos de pausa tras un SL
DAY_LIMIT_BUFFER_BPS=2      # Buffer para orden LIMIT (bps)
```

## 🏗️ Arquitectura
El sistema implementa un patrón **Wrapper** en `worker_bot.py`.

1.  **Intercepción**: Justo antes de la ejecución de una orden, el bot verifica si `DAY_MODE=true`.
2.  **Procesador**: Si está activo, delega el análisis al módulo `day_mode.processor`.
3.  **Filtros**:
    *   **Trend Filter (5m)**: Solo opera LONG si Precio > EMA200 (5m).
    *   **Anti-Climax**: Rechaza velas de señal con volumen/rango excesivo (evita comprar el top).
4.  **Ejecución**:
    *   Si pasa los filtros, genera una orden **LIMIT** en la zona de retest (50% del cuerpo de la vela).
    *   Si NO pasa, rechaza la operación (no hace fallback a Legacy).
5.  **Legacy**: Si `DAY_MODE=false`, el bot ignora toda esta lógica y opera con órdenes a mercado como siempre.

## 🔍 Verificación
Se ha incluido un test de regresión para asegurar que activar/desactivar el modo no rompe nada.

```bash
# Ejecutar test de regresión / feature
python3 tests/test_day_mode_regression.py
```

## 📂 Estructura de Archivos
*   `day_mode/`
    *   `filters.py`: Lógica de aprobación técnica.
    *   `entry.py`: Cálculo de precios LIMIT.
    *   `risk.py`: Gestión de SL/TP dinámico.
    *   `session_guard.py`: Límites diarios.
    *   `processor.py`: Fachada principal.
*   `backend/app/config.py`: Definición de nuevas variables.
