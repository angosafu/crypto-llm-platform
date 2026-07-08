# F0 Runbook Operativo

Fecha: 16/02/2026  
Objetivo F0: estabilizar baseline, observabilidad y criterio Go/No-Go antes de tocar logica de señales.

## 1) Comando principal (reporte diario)

```bash
cd /Users/angosafu_server/crypto-llm-platform
chmod +x tools/run_f0_report.sh
./tools/run_f0_report.sh
```

Salida esperada:

1. `reports/f0_report_YYYY-MM-DD_HHMM.md`
2. `reports/f0_report_YYYY-MM-DD_HHMM.json`

## 2) Consultas SQL estandarizadas

```bash
cd /Users/angosafu_server/crypto-llm-platform
sqlite3 cryptodb.sqlite < tools/sql/f0_kpi_queries.sql
```

## 3) Frecuencia operativa recomendada

1. `Cada 12h`: ejecutar reporte F0.
2. `Diario`: revisar bloqueos top y winrate 7d.
3. `Semanal`: consolidar baseline y comparar tendencia.

## 4) Semaforos F0 (control)

1. `WinRate 7d` (ordenes ejecutadas): alerta si `< 48%`.
2. `Day Mode Block Ratio`: alerta si `> 70%`.
3. `Execution Reject Rate`: alerta si `> 5%`.
4. `Guardrail dominante`: alerta si > 60% de bloqueos en 24h.

## 5) Accion recomendada ante alertas

1. No activar cambios de F2/F3 sin pasar shadow de 72h.
2. Si guardrail domina bloqueos, revisar ventana y reglas antes de relajar umbrales de confianza.
3. Si reject-rate sube, priorizar fixes de precision/parametros exchange antes de calibrar estrategia.

## 6) Validacion de entorno Python

Usar siempre venv del proyecto:

```bash
cd /Users/angosafu_server/crypto-llm-platform
source venv/bin/activate
python3 --version
```

Esperado: Python 3.11.x (no Python 3.14 del sistema).
