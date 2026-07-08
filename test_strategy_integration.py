import os
import sys

# Ensure paths
sys.path.append(os.getcwd())

try:
    from worker.strategies.strategy_router import StrategyRouter
    from worker.strategies.supertrend_mtf import SuperTrendMTFStrategy
    from worker.strategies.strategies_db import SessionStratLocal, engine_strat
    from sqlalchemy import inspect
    
    print("Imports successful!")
    
    inspector = inspect(engine_strat)
    tables = inspector.get_table_names()
    print("Created tables in strategies.sqlite:", tables)
    
    # Try initializing strategy logic
    strat = SuperTrendMTFStrategy(config={
        "atr_length": 10,
        "multiplier": 3.0,
        "main_tf_bar": "4H",
        "confirm_tf1_bar": "1H",
        "confirm_tf2_bar": "15m"
    })
    
    print(f"Strategy {strat.strategy_id} initialized.")
    
except Exception as e:
    print(f"Error: {e}")
