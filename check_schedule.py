
import sqlite3

DB_PATH = "cryptodb.sqlite"

def check_schedule_status():
    try:
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        
        # Check assets schedule config
        query = "SELECT symbol, enforce_schedule FROM assets"
        cursor.execute(query)
        rows = cursor.fetchall()
        conn.close()
        
        print("\n--- CONFIGURACIÓN DE HORARIO DE ACTIVOS ---")
        print(f"{'SYMBOL':<20} | {'ENFORCE_SCHEDULE':<20} | {'MODO'}")
        print("-" * 60)
        
        count_247 = 0
        count_restricted = 0
        
        for row in rows:
            symbol = row[0]
            enforce_schedule = row[1]
            
            # 0 -> 24/7 (Schedule Disabled)
            # 1 -> Restricted (Schedule Enabled)
            
            modo = "🚫 Restringido (Killzones)" if enforce_schedule else "✅ 24/7 (Full Time)"
            
            print(f"{symbol:<20} | {str(enforce_schedule):<20} | {modo}")
            
            if enforce_schedule:
                count_restricted += 1
            else:
                count_247 += 1
                
        print("\n--- RESUMEN ---")
        print(f"Activos Restringidos (Killzones): {count_restricted}")
        print(f"Activos 24/7: {count_247}")
            
    except Exception as e:
        print(f"❌ Error leyendo DB: {e}")

if __name__ == "__main__":
    check_schedule_status()
