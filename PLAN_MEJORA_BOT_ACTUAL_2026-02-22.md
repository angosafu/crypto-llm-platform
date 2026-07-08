# Plan de Mejora BOT Actual (DAY/SWING)

Fecha: 22/02/2026
Objetivo: mejorar performance inmediata del BOT actual, reduciendo entradas tardias y SL rapidos.

## 1. Diagnostico operativo

1. El flujo actual esta orientado a intradia rapido.
2. Hay episodios de ejecucion en rafaga (varios simbolos en pocos minutos).
3. Se observan entradas de baja calidad relativa en live.
4. El setup actual favorece stop-outs tempranos en ruido de mercado.

Muestra revisada (19/02/2026):

1. 19 ejecuciones OKX.
2. 14 `SL_HIT`, 3 `TP_HIT`, 2 `TREND_GUARD`.
3. Bloque 15:12-15:13 con predominio de SL en `SHORT`.

## 2. Plan faseado de mejora

### A0. Control de ejecucion (0-2 dias)

Objetivo: cortar sobre-ejecucion y señales de baja calidad.

Cambios:

1. Umbral minimo de ejecucion para DAY_MODE separado del umbral de almacenamiento.
2. Limite de nuevas entradas por ventana corta (ejemplo: max 2 por 5 minutos).
3. Limite de entradas simultaneas por grupo de correlacion (A/B/C).
4. Allowlist live por liquidez/volatilidad (majors live, alts en shadow).

KPIs:

1. Reducir `SL_HIT` diario al menos 20% vs baseline.
2. Reducir rafagas multi-simbolo en misma ventana.

### A1. Timing de entrada (2-5 dias)

Objetivo: evitar entradas tardias.

Cambios:

1. Regla anti-chase por distancia dinamica (ATR%).
2. Tiempo maximo de validez de setup (si no se llena, cancelar).
3. Ranking de señales por calidad y ejecucion solo de top-N por ciclo.
4. Ajustes por simbolo de `entry_retrace_ratio` y `max_entry_gap_pct`.

KPIs:

1. Menor MAE inicial en primeros 5-10 minutos.
2. Menos trades cerrados por SL antes de 5 minutos.

### A2. Riesgo y salida (3-7 dias)

Objetivo: mejorar supervivencia de posiciones validas.

Cambios:

1. Reducir leverage efectivo por lane/simbolo y por regimen volatil.
2. Sizing por riesgo fijo por trade (no porcentaje plano con leverage fijo).
3. Gestion activa: mover a BE tras +1R y trailing por estructura.
4. SL por contexto (tendencia/lateral) en vez de unico multiplicador.

KPIs:

1. Mayor tiempo medio antes de SL.
2. Mejora de profit factor y menor drawdown.

### A3. Calibracion estadistica (5-10 dias)

Objetivo: mejorar precision con evidencia.

Cambios:

1. Calibracion de confianza por simbolo y por origen (TREND/ALPHA).
2. Umbrales de ejecucion por bucket de volatilidad y liquidez.
3. Scorecard semanal por simbolo (winrate, MFE, MAE, tiempo en trade).

KPIs:

1. Winrate ejecutado > 50-52% sostenido.
2. Menor dispersion de resultados entre simbolos.

## 3. Riesgos y mitigaciones

Riesgos:

1. Sobre-filtrado y caida excesiva de señales.
2. Cambios simultaneos que dificultan atribucion de mejora.
3. Sobreajuste por simbolo.

Mitigaciones:

1. Feature flags por lane.
2. Cambios faseados con ventana fija de observacion.
3. Shadow obligatorio antes de ampliar live.

## 4. Entregables sugeridos por PR

1. PR-A0: umbral ejecucion DAY_MODE + anti-rafaga + limite por correlacion.
2. PR-A1: anti-chase + expiracion setup + ranking top-N.
3. PR-A2: sizing por riesgo fijo + leverage por lane/simbolo + BE/trailing.
4. PR-A3: scorecard/calibracion por simbolo y origen.

