# Plan de Desarrollo Trading INTER_DAY

Fecha: 22/02/2026
Objetivo: incorporar un carril `INTER_DAY` para operaciones de mayor duracion y mejor relacion riesgo/beneficio.

## 1. Principios de diseno

1. `INTER_DAY` debe ser un lane separado de DAY/SWING.
2. No reutilizar timing rapido de DAY_MODE para tesis interday.
3. Riesgo, ejecucion, guardrails y salida deben ser propios.

## 2. Arquitectura propuesta

### B0. Lane y contrato tecnico (1-2 dias)

1. Nuevos `execution_type`: `INTER_DAY` y `INTER_DAY_BLOCKED`.
2. Nueva configuracion dedicada: `INTER_DAY_CONFIG`.
3. Telemetria y log separado para evaluacion y rollout.
4. Integracion con panel/settings sin interferir DAY/SWING.

## 3. Motor de senales INTER_DAY

### B1. Modelo MTF (3-6 dias)

Marco temporal recomendado:

1. Sesgo macro en `4H`.
2. Confirmacion direccional en `1H`.
3. Entrada en `15m` (pullback o breakout confirmado).

Reglas base:

1. Operar solo a favor de tendencia macro.
2. Evitar anti-climax y compresion extrema.
3. Bloquear entradas en regimen lateral.

## 4. Riesgo y gestion de posicion

### B2. Risk model INTER_DAY (3-5 dias)

1. SL por invalidacion estructural + ATR de `1H`.
2. TP por multiples de R (ejemplo 1.5R, 2.5R, runner 4R).
3. Leverage menor (1x-3x) y riesgo fijo por trade.
4. Time-stop y salida por perdida de estructura `1H`.

### B3. Ejecucion y posicion viva (3-5 dias)

1. Ordenes limit con ventana de llenado mas amplia.
2. Parciales + trailing estructural en `1H`.
3. Guardrails INTER_DAY independientes de DAY_MODE.

## 5. Rollout controlado

### B4. Shadow -> Canary -> Full (2-4 semanas)

1. Shadow 10-14 dias.
2. Canary_1: BTCUSDT.
3. Canary_3: BTCUSDT, ETHUSDT, SOLUSDT.
4. Full solo si supera baseline en winrate, PF y drawdown.

## 6. KPIs de exito INTER_DAY

1. Holding medio > 2-6 horas.
2. Menor frecuencia, mayor calidad de entradas.
3. Profit factor > 1.2 en shadow/canary.
4. Drawdown dentro de limite definido de cuenta.

## 7. Riesgos y mitigaciones

Riesgos:

1. Mezcla accidental de reglas DAY e INTER_DAY.
2. Sobre-ajuste de parametros por simbolo.
3. Menor frecuencia inicial y falsa percepcion de inactividad.

Mitigaciones:

1. Separacion de lane por config y execution_type.
2. Rollout gradual con evidencia estadistica.
3. Dashboard dedicado para KPIs INTER_DAY.

## 8. Entregables sugeridos por PR

1. PR-B0: esqueleto lane `INTER_DAY` + config + telemetria.
2. PR-B1: motor MTF (4H/1H/15m) con filtros base.
3. PR-B2: riesgo interday (SL/TP/sizing/leverage).
4. PR-B3: ejecucion, parciales, trailing y guardrails propios.
5. PR-B4: rollout canary y reporte operativo.

