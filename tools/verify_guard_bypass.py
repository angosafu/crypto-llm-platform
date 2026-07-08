import sys
import os
import unittest
from unittest.mock import MagicMock
sys.path.append(os.getcwd())

from day_mode.session_guard import check_session_limits
from backend.app.config import DAY_CONFIG

# Ensure config is set to expectation
DAY_CONFIG["max_trades_per_day"] = 8

# Mock DB Session
mock_db = MagicMock()
# Mock the scalar result for count query
# First call (count) returns 1000 (way above limit 8)
mock_db.execute.return_value.scalar.side_effect = [1000, None] # 1000 trades, None for SL cooldown

print("Testing Session Guard w/ 1000 trades (Limit: 8)...")
result = check_session_limits(mock_db, 1)
print(f"Result: {result}")

if result["allowed"] == True:
    print("SUCCESS: Limit bypassed.")
    sys.exit(0)
elif "Daily Limit Reached" in result["reason"]:
    print("FAILURE: Daily Limit still enforced.")
    sys.exit(1)
else:
    print(f"FAILURE: Blocked for other reason: {result['reason']}")
    sys.exit(1)
