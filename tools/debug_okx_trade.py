import sys
import os

# Asegurar path ANTES de imports locales
sys.path.append(os.getcwd())

from worker.okx_client import OKXClient

def debug_trade():
    print("🔌 Iniciando Debug de Trade Manual (SOL LONG)...")
    
    client = OKXClient() # dry_run=False para probar validaciones reales de API, 
                         # PERO usaremos un precio imposible para que no se llene si conecta?
                         # Mejor confiemos en el error que devuelva.
                         # Ojo: Si la orden entra, se creará. 
                         # Usare dry_run=True en el cliente si es posible, o precio muy lejos.
                         
    # Datos de la orden fallida
    signal_data = {
        "signal": "LONG",
        "price": 132.92,  # Precio Limit
        "sl": 132.21,
        "tp": 134.34
    }
    symbol = "SOL"
    
    print(f"📋 Parámetros de orden simulada: {signal_data}")
    
    # Intentar ejecutar con la misma logica del backend
    try:
        # Nota: execute_order tiene logica interna.
        # Si queremos ver el error RAW de OKX, necesitamos que execute_order no capture todo silenciosamente
        # o que imprima lo que captura.
        
        # Como execute_order devuelve un dict con 'status': 'error', lo imprimiremos.
        result = client.execute_order(signal_data, symbol)
        
        print("\n👇 RESULTADO DE LA EJECUCIÓN:")
        print(result)
        
    except Exception as e:
        print(f"\n❌ Excepción no manejada: {e}")

if __name__ == "__main__":
    debug_trade()
