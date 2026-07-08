# ---------- Imagen base ----------
FROM python:3.11-slim
# ---------- Variables de entorno ----------
# Evita que Python escriba archivos .pyc y que haga buffering de salida
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1
# ---------- Directorio de trabajo ----------
WORKDIR /app
# ---------- Copiar requerimientos ----------
# El archivo requirements.txt está dentro de la carpeta backend/
COPY backend/requirements.txt .
# ---------- Instalar dependencias ----------
RUN pip install --upgrade pip && \
    pip install -r requirements.txt && \
    rm -rf /root/.cache
# ---------- Copiar todo el código ----------
# Copia todo el proyecto (Dockerfile está en la raíz, así que "." incluye todo)
COPY . .
# ---------- Exponer puerto (solo informativo) ----------
# En Railway el puerto real lo define la variable $PORT,
# pero dejamos 10000 como referencia para pruebas locales.
EXPOSE 10000
# ---------- Comando de arranque ----------
# Usa sh -c para que la shell expanda la variable $PORT.
# Si $PORT no está definida (ej. al ejecutar localmente), usamos 10000.
CMD ["sh", "-c", "uvicorn backend.app.main:app --host 0.0.0.0 --port ${PORT:-10000}"]
