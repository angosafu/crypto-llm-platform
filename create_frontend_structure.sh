#!/bin/bash

echo "📁 Creando estructura del FRONTEND..."

# Crear carpeta raíz
mkdir -p frontend

# Subcarpetas principales
mkdir -p frontend/src
mkdir -p frontend/public
mkdir -p frontend/src/pages
mkdir -p frontend/src/components
mkdir -p frontend/src/hooks
mkdir -p frontend/src/styles
mkdir -p frontend/src/assets

# Crear archivos base
touch frontend/index.html
touch frontend/package.json
touch frontend/vite.config.ts

# Crear archivos principales React
touch frontend/src/main.tsx
touch frontend/src/App.tsx
touch frontend/src/api.ts

# Pages
touch frontend/src/pages/Dashboard.tsx
touch frontend/src/pages/AssetDetail.tsx
touch frontend/src/pages/Settings.tsx

# Components
touch frontend/src/components/AssetList.tsx
touch frontend/src/components/PriceChart.tsx
touch frontend/src/components/LLMChat.tsx

echo "✔️ Frontend creado correctamente."
echo "Ubicación: ./frontend/"
