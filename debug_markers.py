import requests
import datetime
import math

BASE_URL = "http://localhost:8000"
SYMBOL = "BTCUSDT"
INTERVAL = "1m"

def get_seconds(time_val):
    if isinstance(time_val, str):
        # Handle "2026-02-12 00:00:00" -> ISO -> Timestamp
        clean_time = time_val.replace(' ', 'T')
        if not clean_time.endswith('Z'):
            clean_time += 'Z'
        try:
            dt = datetime.datetime.fromisoformat(clean_time.replace('Z', '+00:00'))
            return dt.timestamp()
        except ValueError as e:
            print(f"Error parsing time {time_val}: {e}")
            return 0
    return time_val

def debug_marker_matching():
    print(f"--- Debugging Marker Matching for {SYMBOL} ---")
    
    # 1. Fetch Prices
    print("Fetching prices...")
    try:
        r_prices = requests.get(f"{BASE_URL}/prices", params={"symbol": SYMBOL, "limit": 5000, "interval": INTERVAL})
        r_prices.raise_for_status()
        prices_data = r_prices.json()
        print(f"Fetched {len(prices_data)} candles.")
    except Exception as e:
        print(f"Failed to fetch prices: {e}")
        return

    # Prepare uniqueData map like frontend
    # Frontend logic: sort by time, unique
    unique_data = []
    seen = set()
    for p in prices_data:
        t = get_seconds(p['timestamp'])
        if t not in seen:
            seen.add(t)
            # Mimic frontend object
            unique_data.append({'time': t, 'raw_time': p['timestamp']})
    
    unique_data.sort(key=lambda x: x['time'])
    print(f"Processed {len(unique_data)} unique candles.")
    if unique_data:
        print(f"Range: {unique_data[0]['raw_time']} to {unique_data[-1]['raw_time']}")

    # 2. Fetch Structure
    print("\nFetching structure...")
    try:
        r_struct = requests.get(f"{BASE_URL}/signals/structure/{SYMBOL}", params={"interval": INTERVAL})
        r_struct.raise_for_status()
        struct_data = r_struct.json()
        pivots = struct_data.get('pivots', [])
        print(f"Fetched {len(pivots)} pivots.")
    except Exception as e:
        print(f"Failed to fetch structure: {e}")
        return

    # 3. Simulate Matching Logic
    matches_found = 0
    duration = 60 if INTERVAL == '1m' else 300 # Simple mapping
    
    print("\nSimulating Frontend Matching...")
    
    for i, p in enumerate(pivots):
        p_time_str = p['time']
        p_time = get_seconds(p_time_str)
        
        # Linear search as per frontend (PriceChart.tsx)
        # const findClosestIndex = ...
        closest_idx = -1
        min_dt = float('inf')
        
        # Optimization: Don't search entire array every time if we were building real code, 
        # but here we copy frontend logic which loops for logic verification.
        # Actually frontend implementation is O(N*M) roughly.
        
        # Let's target the backend of the array for speed in python
        start_search = max(0, len(unique_data) - 5000) # Search all
        
        for j in range(start_search, len(unique_data)):
            candle = unique_data[j]
            diff = abs(candle['time'] - p_time)
            if diff < min_dt:
                min_dt = diff
                closest_idx = j
        
        threshold = duration * 2.0
        
        if min_dt <= threshold:
            matches_found += 1
            # print(f"MATCH: Pivot {p['class']} @ {p_time_str} matched Candle {unique_data[closest_idx]['raw_time']} (Diff: {min_dt:.2f}s)")
        else:
            if i > len(pivots) - 10: # Print failure for last few only
                print(f"FAIL: Pivot {p['class']} @ {p_time_str} (Target: {p_time}). Min Diff: {min_dt}s > {threshold}")

    print(f"\nTotal Matches: {matches_found} / {len(pivots)}")
    
    if matches_found == 0:
        print("CRITICAL: No markers matched. Timestamp issue confirmed.")
    elif matches_found < len(pivots) * 0.9:
        print("WARNING: Significant number of orphaned markers.")
    else:
        print("SUCCESS: Logic matches most markers. Issue is likely in Rendering (React/Canvas).")

if __name__ == "__main__":
    debug_marker_matching()
