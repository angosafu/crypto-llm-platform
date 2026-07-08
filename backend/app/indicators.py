
def calculate_sma(values, period):
    if len(values) < period:
        return []
    sma = []
    for i in range(len(values) - period + 1):
        sma.append(sum(values[i : i + period]) / period)
    return sma

def calculate_ema(values, period):
    if len(values) < period:
        return []
    k = 2 / (period + 1)
    ema_vals = []
    # Initialize with simple average of first 'period' elements to be more stable, 
    # or just first element as per lightweight version. Standard practice is SMA of first N.
    # But for consistency with worker_bot which used simple first element:
    # ema_vals.append(values[0]) # This is very unstable for short starts.
    # Let's use SMA of first 'period' elements as seed.
    seed = sum(values[:period]) / period
    ema_vals.append(seed)
    
    # We started at index 'period-1' (conceptually). 
    # We need to calculate for the rest.
    # If values has N elements, we want N-period+1 EMAs or just aligned?
    # worker_bot implementation was: ema = values[0], then loop.
    # Let's stick to a robust implementation aligned with end of data.
    
    current_ema = seed
    # Loop from period to end
    for v in values[period:]:
        current_ema = v * k + current_ema * (1 - k)
        ema_vals.append(current_ema)
        
    return ema_vals

def calculate_rsi(prices, period=14):
    if len(prices) < period + 1:
        return []
    gains = []
    losses = []
    for i in range(1, len(prices)):
        change = prices[i] - prices[i-1]
        gains.append(max(change, 0))
        losses.append(abs(min(change, 0)))
            
    avg_gain = sum(gains[:period]) / period
    avg_loss = sum(losses[:period]) / period
    
    rsi_vals = []
    if avg_loss == 0:
        rsi_vals.append(100)
    else:
        rs = avg_gain / avg_loss
        rsi_vals.append(100 - (100 / (1 + rs)))
        
    for i in range(period, len(gains)):
        avg_gain = (avg_gain * (period - 1) + gains[i]) / period
        avg_loss = (avg_loss * (period - 1) + losses[i]) / period
        if avg_loss == 0:
            rsi_vals.append(100)
        else:
            rs = avg_gain / avg_loss
            rsi_vals.append(100 - (100 / (1 + rs)))
    return rsi_vals

def calculate_macd(closes, fast=12, slow=26, signal=9):
    if len(closes) < slow + signal:
        return [], [], []
        
    # We need full length EMAs to correspond to closes for correct steps
    # But our calculate_ema returns shortened list.
    # Let's do a simple full-length generator for internal use
    def get_ema_full(data, window):
        c = 2.0 / (window + 1.0)
        current = sum(data[:window]) / window
        result = [current] * (window - 1) # Padding
        result.append(current)
        for val in data[window:]:
            current = (val - current) * c + current
            result.append(current)
        return result

    ema_fast = get_ema_full(closes, fast)
    ema_slow = get_ema_full(closes, slow)
    
    macd_line = [f - s for f, s in zip(ema_fast, ema_slow)]
    
    # Signal line is EMA of MACD Line
    # Signal line is valid only after 'slow' periods + 'signal' periods
    # We just compute EMA of the macd_line
    # But macd_line has garbage/padding at start.
    # Let's slice valid part
    valid_start = slow - 1
    valid_macd = macd_line[valid_start:]
    
    if len(valid_macd) < signal:
        return [], [], []
        
    signal_line_vals = calculate_ema(valid_macd, signal)
    
    # Pad signal to match original size or return aligned suffix?
    # Let's return only the "valid" overlapping suffix for all 3
    # valid macd starts at 'slow-1'
    # valid signal starts at 'slow-1' + 'signal-1' (relative to valid_macd)
    
    # To keep it simple for the LLM context: just give the LAST few values.
    # We return lists aligned with the END of data.
    
    # Signal line has length: len(valid_macd) - signal + 1
    # We need to trim macd_line and histogram to match signal_line length
    
    final_len = len(signal_line_vals)
    macd_trim = valid_macd[-final_len:]
    hist_trim = [m - s for m, s in zip(macd_trim, signal_line_vals)]
    
    return macd_trim, signal_line_vals, hist_trim

def calculate_atr(highs, lows, closes, period=14):
    if len(closes) < period + 1:
        return []
    
    tr_list = []
    # TR = max(H-L, abs(H-Cp), abs(L-Cp))
    for i in range(1, len(closes)):
        h = highs[i]
        l = lows[i]
        cp = closes[i-1]
        tr = max(h - l, abs(h - cp), abs(l - cp))
        tr_list.append(tr)
        
    # ATR is SMA(TR, period) initially, then smoothed
    # RMA/Wilder usually.
    return calculate_ema(tr_list, period) # Approximation with EMA

def calculate_vwap(highs, lows, closes, volumes):
    # Typical Price = (H+L+C)/3
    tp = [(h+l+c)/3 for h,l,c in zip(highs, lows, closes)]
    
    # Cumulative (TP * V) / Cumulative V
    # Since we don't have daily reset logic easily here, we do "Session VWAP" of loaded data
    cum_tp_v = 0
    cum_v = 0
    vwap = []
    for i in range(len(tp)):
        cum_tp_v += tp[i] * volumes[i]
        cum_v += volumes[i]
        if cum_v == 0:
            vwap.append(tp[i])
        else:
            vwap.append(cum_tp_v / cum_v)
    return vwap

def calculate_supertrend(highs, lows, closes, period=10, multiplier=3.0):
    length = len(closes)
    supertrend = [None] * length
    direction = [1] * length # 1 for bull, -1 for bear
    
    if length < period + 1:
        return supertrend, direction

    tr = [0.0] * length
    tr[0] = highs[0] - lows[0]
    for i in range(1, length):
        h, l, prev_c = highs[i], lows[i], closes[i-1]
        tr[i] = max(h - l, abs(h - prev_c), abs(l - prev_c))
        
    atr = [0.0] * length
    atr[period] = sum(tr[1:period+1]) / period
    for i in range(period+1, length):
        atr[i] = (atr[i-1] * (period - 1) + tr[i]) / period
        
    upperband = [0.0] * length
    lowerband = [0.0] * length
    
    for i in range(period, length):
        hl2 = (highs[i] + lows[i]) / 2.0
        basic_upper = hl2 + (multiplier * atr[i])
        basic_lower = hl2 - (multiplier * atr[i])
        
        if i == period:
            upperband[i] = basic_upper
            lowerband[i] = basic_lower
            supertrend[i] = basic_upper
            direction[i] = -1
        else:
            if basic_upper < upperband[i-1] or closes[i-1] > upperband[i-1]:
                upperband[i] = basic_upper
            else:
                upperband[i] = upperband[i-1]
                
            if basic_lower > lowerband[i-1] or closes[i-1] < lowerband[i-1]:
                lowerband[i] = basic_lower
            else:
                lowerband[i] = lowerband[i-1]
                
            if supertrend[i-1] == upperband[i-1] and closes[i] > upperband[i]:
                direction[i] = 1
            elif supertrend[i-1] == lowerband[i-1] and closes[i] < lowerband[i]:
                direction[i] = -1
            else:
                direction[i] = direction[i-1]
                
            if direction[i] == 1:
                supertrend[i] = lowerband[i]
            else:
                supertrend[i] = upperband[i]
                
    return supertrend, direction

