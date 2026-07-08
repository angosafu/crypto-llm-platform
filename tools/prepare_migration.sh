#!/bin/bash

# Nombre del archivo de salida
OUTPUT_FILE="bot_migration_$(date +%Y%m%d).zip"
PROJECT_DIR="/Users/angosafu_server/crypto-llm-platform"

echo "📦 Preparando paquete de migración..."
echo "📂 Carpeta del proyecto: $PROJECT_DIR"
echo "🚫 Excluyendo: node_modules, venv, logs, backups, cache..."

# Comprobamos que estamos en el directorio correcto o navegamos a él
cd "$PROJECT_DIR" || exit

# Eliminar archivo anterior si existe para evitar mezclas
rm -f "$OUTPUT_FILE"

# Comando zip con exclusiones robustas
# Nota: agregamos patrones con y sin */ para cubrir raíz y subdirectorios
zip -r "$OUTPUT_FILE" . \
    -x "node_modules/*" -x "*/node_modules/*" \
    -x "venv/*" -x "*/venv/*" \
    -x "__pycache__/*" -x "*/__pycache__/*" \
    -x ".git/*" -x "*/.git/*" \
    -x "*.log" \
    -x "*.tar.gz" \
    -x "*.zip" \
    -x ".DS_Store" \
    -x "cryptodb.sqlite.bak" \
    -x "cryptodb.sqlite.pre_*" \
    -x "backend/cryptodb.sqlite"

echo ""
if [ -f "$OUTPUT_FILE" ]; then
    echo "✅ Éxito! Archivo creado: $OUTPUT_FILE"
    echo "📏 Tamaño: $(du -h "$OUTPUT_FILE" | cut -f1)"
    echo ""
    echo "🚀 Pasos siguientes:"
    echo "1. Envía este archivo a tu otro Mac (AirDrop es lo más rápido)."
    echo "2. Descomprímelo allá."
    echo "3. Sigue las instrucciones en 'migration_guide.md'."
else
    echo "❌ Error al crear el archivo zip."
fi
