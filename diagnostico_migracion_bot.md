# Informe técnico del bot de inversión

## 1. Resumen ejecutivo
El sistema evaluado es una plataforma integral de trading algorítmico (Crypto-LLM Platform). Está compuesta por múltiples componentes: un motor de ingesta de datos (worker_ingest), un motor de ejecución y análisis (worker_bot), un backend de gestión de API (FastAPI), un frontend en React (Vite) para visualización/control, y un microservicio proxy (llm-service) que se conecta a Ollama para integrar IA local. Actualmente, el proyecto se ejecuta en un entorno local (macOS) mediante scripts bash en segundo plano (nohup) utilizando bases de datos SQLite locales de gran tamaño. 

## 2. Arquitectura detectada
*   **Tipo de Aplicación:** Plataforma distribuida (Bot/Worker + Backend API + Frontend Dashboard + Microservicio de IA).
*   **Lenguaje Principal:** Python (Workers, Backend, LLM-Service) y TypeScript/JavaScript (Frontend).
*   **Frameworks Principales:** FastAPI (Backend), React/Vite (Frontend).
*   **Estructura de Carpetas:**
    *   `/backend/`: API principal con FastAPI y SQLAlchemy.
    *   `/frontend/`: Aplicación React + Vite + Chart.js/Lightweight-charts.
    *   `/worker/`: Scripts principales de trading (`worker_bot.py`, `worker_ingest.py`).
    *   `/llm-service/`: Proxy para conexión con Ollama.
    *   `/tools/`: Scripts de mantenimiento y sincronización.
*   **Iniciación:** Actualmente se arranca mediante scripts bash (`start_daemon.sh`, `start_app.command`, `start_local.sh`) que ejecutan procesos de Python y Node.js en segundo plano usando `nohup`.
*   **Entorno:** Corre como múltiples procesos locales (demonios).

## 3. Stack tecnológico
*   **Lenguaje:** Python 3.x (requiere entorno virtual `venv`) y Node.js para el frontend.
*   **Gestores de Paquetes:** `pip` (Python via `requirements.txt`) y `npm` (Node.js via `package.json`).
*   **Dependencias Críticas:** 
    *   Python: `fastapi`, `uvicorn`, `sqlalchemy`, `ccxt` (para exchanges), `psycopg2-binary`.
    *   Frontend: `react`, `vite`, `chart.js`, `lightweight-charts`, `firebase`.
*   **Uso de IA / Machine Learning:** Se detecta un uso claro de IA local. El servicio `llm-service/server.py` actúa como proxy que se comunica con **Ollama** (específicamente hace un llamado al modelo `llama3.1:8b` en el puerto 11434).

## 4. Base de datos y almacenamiento
*   **Tipo de Base de Datos:** Actualmente en modo local usa **SQLite** intensivamente. Está preparado para usar **PostgreSQL** según lo indicado en el `docker-compose.yml`.
*   **Archivos de Datos Detectados:** 
    *   `cryptodb.sqlite` (Aprox 880 MB).
    *   Archivos WAL (Write-Ahead Logging) muy grandes detectados (`cryptodb.sqlite-wal`), indicando alta concurrencia de escritura.
    *   `strategies.sqlite`
*   **Riesgos de Migración:** Se han detectado bases de datos corruptas en el repositorio (`cryptodb_corrupted.sqlite`). Migrar un archivo SQLite de este tamaño y con este nivel de escrituras a un servidor puede causar problemas. 
*   **Recomendación:** Durante la migración, se debe pasar a PostgreSQL (como ya sugiere el `docker-compose.yml`) o usar copias de seguridad consistentes con la base de datos detenida (`.dump`).

## 5. Uso de GPU / CPU / RAM
*   **GPU:** El bot de trading en sí (workers) usa CPU. Sin embargo, la dependencia de **Ollama (`llama3.1:8b`)** requiere idealmente GPU (NVIDIA CUDA o Apple Silicon) para inferencia rápida, o una cantidad significativa de RAM (mínimo 8GB-16GB dedicados al modelo) si corre por CPU.
*   **Recursos Estimados:**
    *   **RAM:** Alta. FastAPI + Frontend + Workers pueden consumir 1-2GB. Si se incluye Ollama, el consumo subirá a +10GB.
    *   **Disco:** Alto debido a la base de datos de precios tick a tick / velas (ya pesa casi 1GB).
    *   **CPU:** Moderada/Alta por el cálculo de indicadores (EMA, MACD, etc.) en bucles continuos en el `worker_bot.py`.

## 6. Integraciones externas
*   **Exchanges:** Integración profunda con **OKX** mediante la librería `ccxt`.
*   **Otras APIs:** Se detecta el uso de `firebase` en el frontend, probablemente para analíticas, hosting o autenticación secundaria.
*   **Modelos de IA:** Conexión local a la API de Ollama (`http://127.0.0.1:11434`).

## 7. Variables de entorno y secretos detectados
Se encontraron archivos con credenciales en texto plano que no deben subirse a un servidor sin protección:
*   `.env`: Contiene credenciales maestras de OKX (`OKX_API_KEY`, `OKX_SECRET`, `OKX_PASSPHRASE`).
*   `.env.dev`: Probables credenciales de desarrollo.
*   `credenciales_okx.txt`: Archivo de texto plano con credenciales.
*   `settings.json`: Podría contener variables de configuración del sistema (revisar si hay claves).

## 8. Forma actual de ejecución
*   **Instalación:** `python3 -m venv venv`, `pip install -r backend/requirements.txt`, `npm install` en frontend.
*   **Inicio:** `./start_daemon.sh` (Ejecuta `nohup` para 5 procesos distintos y guarda PIDs en `/logs`).
*   **Puertos usados:** 8000 (Backend FastAPI), 8002 (LLM Service), 3000 (Frontend Vite).
*   **Ejecución Continua:** Los workers de ingestión y trading son scripts en Python que corren en bucles infinitos (`while True`) manejados por `nohup`.

## 9. Riesgos técnicos y de seguridad
*   **Persistencia y Resiliencia:** `nohup` no es adecuado para producción real. Si un worker falla por un error de red o timeout, morirá silenciosamente sin reiniciarse automáticamente.
*   **Concurrencia SQLite:** El modo WAL ayuda, pero correr múltiples workers y un backend atacando el mismo `.sqlite` gigante es propenso a bloqueos de base de datos (`database is locked`).
*   **Gestión de Secretos:** Existen archivos `.txt` con claves API en texto plano en la raíz del proyecto.
*   **Costo Servidor:** Levantar `llama3.1` en un VPS de la nube requiere instancias caras con GPU.

## 10. Recomendación de migración a servidor
*   **Sistema Operativo:** Ubuntu 22.04 o 24.04 LTS.
*   **Estructura:** **Dockerizar** por completo el proyecto utilizando el `docker-compose.yml` base que ya tienes. 
*   **Base de datos:** Migrar obligatoriamente de SQLite a PostgreSQL en Docker para soportar la concurrencia de los workers y el backend.
*   **IA (LLM):** Si el presupuesto del servidor es limitado, reemplazar Ollama local por una API externa (Groq, OpenAI, o TogetherAI) modificando levemente el `llm-service`. Si se requiere mantener privado, alquilar VPS con GPU (ej. RunPod, LambdaLabs o AWS g4dn).
*   **Gestor de Procesos:** En caso de no usar Docker, reemplazar `nohup` por `PM2`, `Systemd` o `Supervisor` para asegurar el reinicio automático de los workers ante caídas.

## 11. Checklist de respaldo
* [ ] Detener todos los procesos (`./stop_daemon.sh`).
* [ ] Hacer backup del archivo `cryptodb.sqlite` usando comandos de SQLite (`sqlite3 cryptodb.sqlite ".backup cryptodb.sqlite.bak"`), NO copiarlo en caliente.
* [ ] Hacer backup de archivos de secretos (.env, credenciales_okx.txt).
* [ ] Asegurarse de que no haya un `.git` con las credenciales comiteadas (Si lo hay, purgar el historial).

## 12. Checklist de puesta en marcha segura
* [ ] Instalar Docker y Docker Compose en el servidor VPS.
* [ ] Cargar los secretos en un `.env` seguro con permisos `600`.
* [ ] Construir contenedores (`docker-compose build`).
* [ ] Levantar en modo simulado/paper trading primero verificando logs.
* [ ] Habilitar Firewall (UFW) bloqueando acceso externo directo a las bases de datos y backend, exponiendo solo el puerto del Frontend (o un Nginx reverso).

## 13. Comandos sugeridos de diagnóstico
Para evaluar la salud antes de migrar (correr localmente):
* `tail -f logs/bot.log`
* `ps aux | grep python` (para ver workers huérfanos).
* `sqlite3 cryptodb.sqlite "PRAGMA integrity_check;"` (Comprobar si la DB está sana).

## 14. Preguntas pendientes para el dueño del sistema
1. ¿El LLM (Ollama con Llama3.1) se utiliza de manera intensiva (cada minuto) o esporádicamente? Esto definirá si necesitamos un servidor con GPU o no.
2. ¿Deseas mantener el historial de la base de datos actual (880MB) al migrar, o el servidor puede iniciar con una base de datos en blanco y acumular data nueva?
3. El frontend de React corre en modo desarrollo (`vite --host`). ¿Prefieres compilarlo en archivos estáticos (`npm run build`) y servirlo con NGINX para mayor rendimiento y seguridad en producción?

---

### Resumen Rápido (Tabla)

| Área | Detectado | Evidencia | Riesgo | Recomendación |
|---|---|---|---|---|
| **Base de Datos** | SQLite enorme | `cryptodb.sqlite` (~880MB) + archivos corruptos. | **Alto** | Migrar a PostgreSQL para producción. |
| **Seguridad** | Claves en texto plano | Archivo `credenciales_okx.txt` y `.env` en raíz. | **Crítico** | Borrar `.txt` y cargar `.env` de forma segura en servidor. |
| **Estabilidad** | Procesos `nohup` | Script `start_daemon.sh` usa nohup. | **Medio** | Si se cae un proceso, no reinicia. Usar Docker o PM2. |
| **Recursos (IA)** | Ollama / LLama3.1 | `llm-service/server.py` | **Alto** | Costos de VPS pueden dispararse. Evaluar si se puede usar API externa o VPS con GPU. |
| **Frontend** | Ejecución dev | `npm run dev -- --host` | **Bajo** | Pobre rendimiento. Hacer `npm run build` y usar NGINX. |
