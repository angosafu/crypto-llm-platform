import math

class StructureAnalyzer:
    """
    Motor de análisis de estructura de mercado y Price Action.
    Detecta Swings (Fractales), Clasifica Estructura (HH, HL, LH, LL)
    y Genera Líneas de Tendencia válidas.
    """

    def __init__(self):
        pass

    def find_swings(self, highs, lows, timestamps, allow_micro_swings=False):
        """
        Identifica Swing Highs y Swing Lows.
        Por defecto usa patrón fractal de 5 velas (2 izq, 1 centro, 2 der).
        Si allow_micro_swings=True, permite patrón de 3 velas (1 izq, 1 centro, 1 der).
        """
        swings = []
        
        # Patrón Normal (5 velas)
        if not allow_micro_swings:
            if len(highs) < 5:
                return swings
            for i in range(2, len(highs) - 2):
                if (highs[i] > highs[i-1] and highs[i] > highs[i-2] and
                    highs[i] > highs[i+1] and highs[i] > highs[i+2]):
                    swings.append({"index": i, "price": highs[i], "type": "HIGH", "time": timestamps[i] if timestamps else None})
                
                if (lows[i] < lows[i-1] and lows[i] < lows[i-2] and
                    lows[i] < lows[i+1] and lows[i] < lows[i+2]):
                    swings.append({"index": i, "price": lows[i], "type": "LOW", "time": timestamps[i] if timestamps else None})
        else:
            # Micro-Swings (3 velas) para periodos de alto momentum / caídas libres
            if len(highs) < 3:
                return swings
            for i in range(1, len(highs) - 1):
                if highs[i] > highs[i-1] and highs[i] > highs[i+1]:
                    swings.append({"index": i, "price": highs[i], "type": "HIGH", "time": timestamps[i] if timestamps else None})
                
                if lows[i] < lows[i-1] and lows[i] < lows[i+1]:
                    swings.append({"index": i, "price": lows[i], "type": "LOW", "time": timestamps[i] if timestamps else None})
                    
        
        return sorted(swings, key=lambda x: x['index'])

    def classify_structure(self, swings):
        """
        Clasifica los swings en HH, HL, LH, LL comparándolos con el swing previo del mismo tipo.
        Agrega el campo 'class' a cada swing en la lista.
        Retorna la lista enriquecida y el estado actual del mercado.
        """
        if not swings:
            return swings, "UNDEFINED"

        last_high = None
        last_low = None

        classified_swings = []

        for swing in swings:
            classification = None
            
            if swing['type'] == 'HIGH':
                if last_high is None:
                    classification = "H" # Primer High
                else:
                    classification = "HH" if swing['price'] > last_high['price'] else "LH"
                last_high = swing
            
            elif swing['type'] == 'LOW':
                if last_low is None:
                    classification = "L" # Primer Low
                else:
                    classification = "HL" if swing['price'] > last_low['price'] else "LL"
                last_low = swing
            
            # Crear copia simple con clasificación
            s_copy = swing.copy()
            s_copy['class'] = classification
            classified_swings.append(s_copy)

        # Determinar Fase de Mercado basado en la secuencia reciente (últimos 4-5 swings)
        # Lógica simplificada: si los ultimos Highs son HH y Lows son HL -> UPTREND
        # Si ultimos Highs son LH y Lows son LL -> DOWNTREND
        market_phase = "RANGE"
        
        # Obtenemos los últimos validos
        recent_highs = [s for s in classified_swings if s['type'] == 'HIGH'][-3:]
        recent_lows = [s for s in classified_swings if s['type'] == 'LOW'][-3:]
        
        if len(recent_highs) >= 2 and len(recent_lows) >= 2:
            last_h_class = recent_highs[-1]['class']
            prev_h_class = recent_highs[-2]['class']
            last_l_class = recent_lows[-1]['class']
            prev_l_class = recent_lows[-2]['class']

            if (last_h_class == 'HH' or prev_h_class == 'HH') and (last_l_class == 'HL' or prev_l_class == 'HL'):
                 market_phase = "UPTREND"
            elif (last_h_class == 'LH' or prev_h_class == 'LH') and (last_l_class == 'LL' or prev_l_class == 'LL'):
                 market_phase = "DOWNTREND"

        return classified_swings, market_phase

    def get_valid_trend_line(self, swings, closes, opens, highs, lows, trend_type="UPTREND"):
        """
        Genera UNA línea de tendencia válida.
        Si trend_type == 'UPTREND', usa Swing Lows (HL preferred).
        Si trend_type == 'DOWNTREND', usa Swing Highs (LH preferred).
        
        Validación:
        1. Conectar 2 puntos.
        2. Proyectar línea.
        3. Verificar que NO haya cierres (closes/opens body) que rompan la línea entre el punto A y el final.
        4. Contar toques (rebotes).
        
        Retorna: { 'start_idx', 'end_idx', 'slope', 'intercept', 'touches' } o None
        """
        
        candidates = []
        
        # 1. Filtrar pivotes relevantes
        relevant_swings = []
        if trend_type == "UPTREND":
             # Usamos Lows, idealmente HL, pero L también puede servir de ancla inicial
             relevant_swings = [s for s in swings if s['type'] == 'LOW']
        else:
             # Usamos Highs
             relevant_swings = [s for s in swings if s['type'] == 'HIGH']

        if len(relevant_swings) < 2:
            return None

        # 2. Iterar pares de puntos (de más reciente a más antiguo para encontrar la vigente)
        # Queremos la línea que "sostiene" el precio actual, así que buscamos desde atrás.
        # Pivote B (más reciente), Pivote A (más antiguo)
        
        best_line = None
        
        # Limitamos la búsqueda a los últimos N pivotes para eficiencia
        search_window = min(len(relevant_swings), 10)
        
        for i in range(len(relevant_swings) - 1, 0, -1):
            pivot_b = relevant_swings[i]
            
            for j in range(i - 1, max(-1, i - search_window), -1):
                pivot_a = relevant_swings[j]
                
                # Calcular Ecuación de la Recta: y = mx + c
                # x es el índice
                x1 = pivot_a['index']
                x2 = pivot_b['index']

                # --- INSTITUTIONAL ANCHORING (v27.8.0) ---
                # Usar CUERPOS en lugar de MECHAS para definir la línea
                if trend_type == "UPTREND":
                    # Soporte: Anclar al MIN(Open, Close)
                    y1 = min(opens[x1], closes[x1])
                    y2 = min(opens[x2], closes[x2])
                else:
                    # Resistencia: Anclar al MAX(Open, Close)
                    y1 = max(opens[x1], closes[x1])
                    y2 = max(opens[x2], closes[x2])
                
                if x2 == x1: continue 
                
                m = (y2 - y1) / (x2 - x1)
                c = y1 - (m * x1)
                
                # Regla Básica de Pendiente
                if trend_type == "UPTREND" and m <= 0: continue 
                if trend_type == "DOWNTREND" and m >= 0: continue 

                # 3. Validación Geométrica (Break Check)
                is_broken = False
                touches = 0
                
                last_idx_data = len(closes) - 1
                
                for k in range(x1, last_idx_data + 1):
                    line_y = m * k + c
                    
                    # Datos de la vela k
                    ck = closes[k]
                    ok = opens[k]
                    lk = lows[k]
                    hk = highs[k]
                    
                    if trend_type == "UPTREND":
                        # Línea es Soporte.
                        # RUPTURA: Solo si el CIERRE está por DEBAJO de la línea.
                        # Las mechas (Lows) pueden perforar sin invalidar.
                        if ck < line_y: 
                            is_broken = True
                            break
                        
                        # Toque: Si el Low llega a la línea (tolerancia 0.05%)
                        if lk <= (line_y * 1.0005): 
                            touches += 1
                            
                    else: # DOWNTREND
                        # Línea es Resistencia.
                        # RUPTURA: Solo si el CIERRE está por ENCIMA de la línea.
                        if ck > line_y:
                            is_broken = True
                            break
                        
                        # Toque
                        if hk >= (line_y * 0.9995):
                             touches += 1

                if not is_broken:
                    # Validar requisitos mínimos
                    # "Mínimo 3 puntos -> línea válida" (touches >= 3)
                    # Los pivotes A y B cuentan como toques si respetan (que lo hacen por definición)
                    # Aseguramos que counts sean reales.
                    
                    # Score de calidad: Cantidad de toques + Recencia
                    score = touches
                    
                    # Calcular Canal Paralelo
                    # Si corrección (Uptrend): buscar el Max High más alto entre x1 y x2
                    # Si corrección (Downtrend): buscar el Min Low más bajo entre x1 y x2
                    max_dist_idx = -1
                    max_dist_val = -float('inf') if trend_type == "UPTREND" else float('inf')
                    
                    search_end_idx = min(x2, len(highs)-1)
                    for k in range(x1, search_end_idx + 1):
                        if trend_type == "UPTREND":
                            if highs[k] > max_dist_val:
                                max_dist_val = highs[k]
                                max_dist_idx = k
                        else:
                            if lows[k] < max_dist_val:
                                max_dist_val = lows[k]
                                max_dist_idx = k
                                
                    channel_p1 = 0
                    channel_p2 = 0
                    
                    if max_dist_idx != -1:
                        # La línea canal pasa por (max_dist_idx, max_dist_val) con pendiente m
                        # y = m*x + c_channel
                        # c_channel = y - m*x
                        c_channel = max_dist_val - (m * max_dist_idx)
                        
                        channel_p1 = m * x1 + c_channel
                        channel_p2 = m * x2 + c_channel
                    
                    line_obj = {
                        "start_idx": x1,
                        "end_idx": x2,
                        "start_time": pivot_a['time'],
                        "end_time": pivot_b['time'],
                        "slope": m,
                        "intercept": c,
                        "touches": touches,
                        "score": score,
                        "type": trend_type,
                        "p1_price": y1,
                        "p2_price": y2,
                        "channel_p1_price": channel_p1,
                        "channel_p2_price": channel_p2
                    }
                    
                    if best_line is None or score > best_line['score']:
                        best_line = line_obj
        
        # Retornar solo si cumple mínimo de validación (ej. 2 toques es la linea en si, 3 es validada)
        if best_line and best_line['touches'] >= 3:
            return best_line
            
        return None

    def get_structure_history(self, swings, closes, opens, highs, lows, market_phase="UPTREND"):
        """
        Recupera el historial recursivo de líneas de tendencia.
        Encuentra la línea activa, luego busca la anterior en los datos pasados, etc.
        """
        history_lines = []
        
        # Copias para slicing
        current_swings = swings[:]
        # Importante: para que los índices coincidan con closes/opens globales,
        # debemos manejar "end_index" virtual para limitar la búsqueda, 
        # pero los índices de los swings deben ser absolutos.
        
        # Límite derecho de búsqueda (inicialmente todo)
        search_limit_idx = len(closes) - 1
        
        while True:
            # Filtrar swings que estén antes del límite
            valid_swings = [s for s in current_swings if s['index'] <= search_limit_idx]
            if len(valid_swings) < 2:
                break
                
            # Determinar fase local? O usar la global?
            # Idealmente la fase cambia, pero para simplificar asumimos la fase global
            # O mejor: alternamos si encontramos que la estructura cambia.
            # Por ahora, usamos el trend_type que el usuario pidió (o inferido).
            
            # Buscamos línea en este segmento
            # Hack: get_valid_trend_line revisa "hasta el final de closes".
            # Debemos pasar un slice de closes hasta search_limit_idx para que la validación no falle con futuro
            
            # Slice data
            # Nota: los indices de swings son absolutos. Al pasar closes[:limit+1], los indices siguen siendo validos
            # siempre que search_limit_idx sea el ultimo indice real
            
            # Pero get_valid_trend_line usa len(closes) para iterar check.
            # Así que pasamos data recortada.
            
            data_slice_len = search_limit_idx + 1
            closes_slice = closes[:data_slice_len]
            opens_slice = opens[:data_slice_len]
            highs_slice = highs[:data_slice_len]
            lows_slice = lows[:data_slice_len]
            
            # Swings ya tienen indices absolutos. Funcionarán bien con el array sliceado 
            # PORQUE x1, x2 son indices. array[x1] es correcto.
            
            # Intentar encontrar UPTREND
            found_line = self.get_valid_trend_line(valid_swings, closes_slice, opens_slice, highs_slice, lows_slice, "UPTREND")
            
            # Si no, intentar DOWNTREND
            if not found_line:
                found_line = self.get_valid_trend_line(valid_swings, closes_slice, opens_slice, highs_slice, lows_slice, "DOWNTREND")
                
            if found_line:
                history_lines.append(found_line)
                # Recurse: El nuevo límite es el inicio de esta línea menos 1
                search_limit_idx = found_line['start_idx'] - 1
                if search_limit_idx < 0: break
            else:
                # Si no encontramos línea en este bloque, quizás retrocedemos un poco ciegamente?
                # O simplemente terminamos.
                # Si hay mucho gap sin linea, deberiamos saltar?
                # Estrategia: Retroceder el limite en 50 velas y reintentar?
                # Por ahora, stop.
                break
                
        return history_lines
    def detect_trend_sequences(self, swings, closes, opens, highs, lows, timestamps):
        """
        Detecta secuencias de tendencias continuas (Trend Sessions).
        Cada sesion es un objeto que define un canal valido desde un punto A hasta B (ruptura).
        No hay superposicion.
        
        Retorna: List[TrendSession]
        """
        sessions = []
        if not swings: return sessions
        
        key_swings = [s for s in swings if s['class'] in ['HH', 'HL', 'LH', 'LL', 'H', 'L']]
        if len(key_swings) < 2: return sessions
        
        total_candles = len(closes)
        active_search_idx = 0
        iter_safety = 0
        
        while active_search_idx < len(swings) - 2 and iter_safety < 100:
            iter_safety += 1
            pivot_a = swings[active_search_idx]
            best_session = None
            
            # Look ahead for a pair
            for j in range(active_search_idx + 1, min(len(swings), active_search_idx + 20)):
                pivot_b = swings[j]
                
                for t_type in ["UPTREND", "DOWNTREND"]:
                    if t_type == "UPTREND":
                        if pivot_a['type'] != 'LOW' or pivot_b['type'] != 'LOW': continue
                        if pivot_b['price'] <= pivot_a['price']: continue 
                    else:
                        if pivot_a['type'] != 'HIGH' or pivot_b['type'] != 'HIGH': continue
                        if pivot_b['price'] >= pivot_a['price']: continue
                        
                    x1 = pivot_a['index']
                    x2 = pivot_b['index']
                    
                    # Use Bodies for Trend Line Construction
                    if t_type == "UPTREND":
                        y1 = min(opens[x1], closes[x1])
                        y2 = min(opens[x2], closes[x2])
                    else:
                        y1 = max(opens[x1], closes[x1])
                        y2 = max(opens[x2], closes[x2])
                    
                    if x2 <= x1: continue
                    m = (y2 - y1) / (x2 - x1)
                    c = y1 - (m * x1)
                    
                    # Validate Start (Body check)
                    is_valid_start = True
                    for k in range(x1, x2 + 1):
                         line_y = m * k + c
                         if t_type == "UPTREND":
                             if min(closes[k], opens[k]) < line_y: is_valid_start = False; break
                         else:
                             if max(closes[k], opens[k]) > line_y: is_valid_start = False; break
                    if not is_valid_start: continue
                    
                    # Find Break
                    break_idx = total_candles - 1
                    for k in range(x2 + 1, total_candles):
                        line_y = m * k + c
                        if t_type == "UPTREND":
                            if min(closes[k], opens[k]) < line_y: 
                                break_idx = k
                                break
                        else:
                             if max(closes[k], opens[k]) > line_y: 
                                break_idx = k
                                break
                    
                    duration = break_idx - x1
                    if duration < 5: continue # Minimum duration filter
                    
                    # Calculate Channel
                    max_dist_val = -float('inf') if t_type == "UPTREND" else float('inf')
                    max_dist_idx = -1
                    search_limit = min(break_idx, total_candles - 1)
                    
                    for k in range(x1, search_limit + 1):
                        if t_type == "UPTREND":
                            if highs[k] > max_dist_val: max_dist_val = highs[k]; max_dist_idx = k
                        else:
                            if lows[k] < max_dist_val: max_dist_val = lows[k]; max_dist_idx = k
                                
                    channel_p1 = y1
                    channel_term_price = y1 # Default to flat if failure
                    
                    if max_dist_idx != -1:
                         c_channel = max_dist_val - (m * max_dist_idx)
                         # Calculate parallel line value at x1 and x_end
                         # y = mx + c_channel
                         channel_p1 = m * x1 + c_channel
                         channel_term_price = m * break_idx + c_channel

                    # End Price of main line
                    term_price = m * break_idx + c
                    
                    sess_obj = {
                        "start_idx": x1,
                        "end_idx": break_idx,
                        "start_time": timestamps[x1] if x1 < len(timestamps) else None,
                        "end_time": timestamps[break_idx] if break_idx < len(timestamps) else None,
                        "type": t_type,
                        "p1": y1,
                        "p2": term_price, # Endpoint value
                        "channel_p1": channel_p1,
                        "channel_p2": channel_term_price,
                        "duration": duration
                    }
                    
                    if best_session is None or duration > best_session['duration']:
                        best_session = sess_obj

            if best_session:
                sessions.append(best_session)
                # Advance search to AFTER the break
                next_swing_idx = -1
                for s_idx in range(active_search_idx + 1, len(swings)):
                    if swings[s_idx]['index'] >= best_session['end_idx']:
                         next_swing_idx = s_idx
                         break
                
                if next_swing_idx != -1:
                    active_search_idx = next_swing_idx
                else:
                    break
            else:
                active_search_idx += 1
                
        return sessions
