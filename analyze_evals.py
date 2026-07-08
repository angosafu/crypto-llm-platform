import json
from datetime import datetime

print("Analyzing day_mode_evals.jsonl for BTCUSDT from 2026-04-09/10:")
try:
    with open('logs/day_mode_evals.jsonl', 'r') as f:
        reasons = {}
        for line in f:
            try:
                data = json.loads(line)
                if data.get('symbol') == 'BTCUSDT':
                    ts = data.get('ts', '')
                    # only care about times in 2026-04-09 or 2026-04-10
                    if '2026-04-09' in ts or '2026-04-10' in ts:
                        reason = data.get('reason')
                        # filter time between 10:30 and 19:30 UTC
                        ts_parsed = datetime.fromisoformat(ts)
                        
                        # count reasons
                        if reason not in reasons:
                            reasons[reason] = 0
                        reasons[reason] += 1
            except:
                pass

    for r, c in reasons.items():
        print(f"Reason: {r} - Count: {c}")

except Exception as e:
    print(e)
