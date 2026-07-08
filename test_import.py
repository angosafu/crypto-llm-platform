
import os
import sys

# Add current directory to path so we can import worker
sys.path.append(os.getcwd())

from dotenv import load_dotenv
load_dotenv()

try:
    from worker.okx_client import OKXClient
    print("Import successful")
    client = OKXClient()
    print("Init successful")
    # Try a simple method if possible, or just checking init is often enough for syntax errors
    print("OKXClient instantiated")
except Exception as e:
    print(f"Error: {e}")
    import traceback
    traceback.print_exc()
