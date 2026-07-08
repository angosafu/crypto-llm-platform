

def _to_decimal_str(val_str: str) -> str:
    if "e" in str(val_str).lower():
        # 12 decimales es seguro para PEPE (tick 1e-9)
        return "{:.12f}".format(float(val_str)).rstrip("0").rstrip(".")
    return str(val_str)

def test_helper():
    test_cases = [
        "5.27e-06",
        "1.23e-09",
        "0.00000527",
        "4.5e-7"
    ]
    
    print("\n--- Testing Helper Function ---")
    for t in test_cases:
        res = _to_decimal_str(t)
        print(f"Input: {t} -> Output: '{res}'")
        if "e" in res.lower():
            print("❌ FAILED")
        else:
            print("✅ PASSED")

if __name__ == "__main__":
    test_helper()

