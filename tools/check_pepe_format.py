price = 0.00000469
price_str = str(price)
print(f"Float: {price}")
print(f"Str: {price_str}")

if "e" in price_str:
    print("⚠️ Scientific notation detected! This will break OKX API.")
else:
    print("✅ No scientific notation.")

# Fix verification
def float_to_str(f):
    ctx = __import__('decimal').Context()
    ctx.prec = 20
    d1 = ctx.create_decimal(repr(f))
    return format(d1, 'f')

print(f"Fixed: {float_to_str(price)}")
