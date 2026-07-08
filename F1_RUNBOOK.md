# F1 Runbook Operativo (Diagnóstico Controlado)

Fecha: 16/02/2026  
Objetivo F1: consistencia técnica entre cálculo de decisión (worker/DAY_MODE) y visualización (frontend/API), sin relajar umbrales de estrategia.

## 1) Reporte principal de consistencia

```bash
cd /Users/angosafu_server/crypto-llm-platform
chmod +x tools/run_f1_consistency.sh
./tools/run_f1_consistency.sh
```

Salida esperada:

1. `reports/f1_indicator_consistency_YYYY-MM-DD_HHMM.json`
2. `reports/f1_indicator_consistency_YYYY-MM-DD_HHMM.md`

## 2) Pruebas mínimas F1

```bash
cd /Users/angosafu_server/crypto-llm-platform
./venv/bin/python3 -m pytest -q tests/test_indicator_ssot.py tests/test_day_mode_regression.py
```

## 3) Validación API de velas cerradas

`closed_only` queda por defecto en `true` para `5m/15m`, y opcional para `1m`.

Ejemplos:

```bash
curl "http://127.0.0.1:8000/prices?symbol=BTCUSDT&limit=200&interval=5m"
curl "http://127.0.0.1:8000/prices?symbol=BTCUSDT&limit=500&interval=1m&closed_only=true"
```

## 4) Semáforos F1 (control)

1. Delta EMA backend/frontend <= `0.10%` por símbolo.
2. Sin discrepancias reproducibles de EMA50/EMA200 entre gráfico y decisión.
3. Sin regresión en suite mínima de DAY_MODE.

