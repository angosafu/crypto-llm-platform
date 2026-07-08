import sys
import os

# Asegurar path ANTES de imports locales
sys.path.append(os.getcwd())

from worker.okx_client import OKXClient

def check_balance():
    print("🔌 Conectando a OKX...")
    try:
        client = OKXClient()
        if not client.api_key:
            print("❌ Error: No se encontraron API KEYS en el entorno.")
            return

        balance = client.exchange.fetch_balance()
        usdt = balance.get("USDT", {})
        free = usdt.get("free", 0)
        total = usdt.get("total", 0)
        
        print("\n💰 BALANCE OKX (USDT):")
        print(f"   Total: {total} USDT")
        print(f"   Libre: {free} USDT (Disponible para operar)")
        
        if free < 5:
            print("\n⚠️ ADVERTENCIA: Saldo muy bajo (< 5 USDT). Las órdenes podrían fallar por mínimo de contrato.")
        else:
            print("\n✅ Saldo suficiente para operar.")
            
    except Exception as e:
        print(f"\n❌ Error al conectar o consultar saldo: {e}")

if __name__ == "__main__":
    check_balance()
