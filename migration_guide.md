# Guía de Migración del Bot

Sigue estos pasos para mover tu BOT a otro Mac.

## 1. En tu MAC ACTUAL (Origen)

Hemos creado un script que empaqueta todo lo necesario y excluye archivos basura.

1. Abre la terminal en la carpeta del proyecto.
2. Ejecuta el script de preparación:
   ```bash
   ./tools/prepare_migration.sh
   ```
3. Esto creará un archivo llamado `bot_migration_YYYYMMDD.zip`.
4. Envía este archivo a tu nuevo Mac (usando AirDrop, Google Drive, USB, etc.).

## 2. En tu NUEVO MAC (Destino)

### Prerrequisitos
Asegúrate de tener instalado:
- **Python 3.10+** (descargar de python.org o instalar via brew `brew install python`).
- **Node.js** (para el frontend, descargar de nodejs.org o `brew install node`).
- **Git** (opcional pero recomendado, `brew install git`).

### Pasos de Instalación

1. **Descomprimir**:
   Crea una carpeta donde quieras tener el bot (ej: `Desktop/crypto-bot`) y descomprime ahí el archivo `.zip`.

2. **Configurar Backend (Python)**:
   Abre una terminal en la carpeta descomprimida y ejecuta:
   ```bash
   # Crear entorno virtual
   python3 -m venv venv
   
   # Activar entorno
   source venv/bin/activate
   
   # Instalar dependencias
   pip install -r backend/requirements.txt
   # (Si tienes dependencias extra en worker, ejecútalo también)
   # pip install -r worker/requirements.txt
   ```

3. **Configurar Frontend (React)**:
   En la misma terminal (o una nueva):
   ```bash
   cd frontend
   npm install
   cd ..
   ```

4. **Variables de Entorno**:
   El archivo `.env` se ha copiado automáticamente. Verifica que las claves de API (OKX, etc.) sean válidas en la nueva IP si tienes restricciones de IP.

5. **Iniciar el Bot**:
   Ahora deberías poder correr el bot como siempre:
   ```bash
   ./start_local.sh
   # O el comando que uses habitualmente
   ```

## Notas Importantes
- **Base de Datos**: Se ha copiado la base de datos principal (`cryptodb.sqlite`). El bot continuará con el historial que tenías.
- **Backups**: Los backups antiguos (`.tar.gz`) NO se copiaron para ahorrar espacio. Si los necesitas, cópialos manualmente.
- **Logs**: Los logs antiguos no se copiaron. Comenzarás con logs limpios.
