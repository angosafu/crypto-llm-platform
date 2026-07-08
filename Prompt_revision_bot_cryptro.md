Actúa como arquitecto de software senior y auditor técnico. 
Necesito levantar un diagnóstico completo de este bot de inversión que está corriendo localmente en este computador, con el objetivo de migrarlo después a un servidor seguro.

REGLAS IMPORTANTES:
1. NO modifiques archivos.
2. NO ejecutes operaciones reales de inversión, trading, compra, venta, retiro, depósito ni llamadas productivas a exchanges/brokers.
3. NO muestres claves, tokens, API keys, contraseñas, seed phrases ni datos sensibles completos.
4. Si encuentras secretos o credenciales, solo indica en qué archivo o variable están referenciados, enmascarando el valor.
5. Antes de ejecutar cualquier comando destructivo o que pueda alterar datos, detenerse y pedir autorización.
6. Prioriza comandos de solo lectura.
7. El resultado debe ser un informe técnico claro para migración a servidor Linux/Docker.

OBJETIVO:
Analizar el proyecto local y generar un informe que responda:

1. Arquitectura general
- Qué tipo de aplicación es: bot, API, app web, script, worker, dashboard, etc.
- Lenguaje principal usado.
- Frameworks principales.
- Estructura de carpetas.
- Archivos de entrada principales.
- Cómo se inicia actualmente.
- Si corre como proceso local, servicio, tarea programada, Docker, Node, Python, etc.

2. Tecnologías usadas
- Lenguaje y versión requerida.
- Frameworks/librerías principales.
- Gestor de paquetes: npm, pnpm, yarn, pip, poetry, conda, cargo, etc.
- Dependencias críticas.
- Si usa IA, machine learning, modelos locales, APIs externas o librerías de análisis financiero.
- Si usa navegador automatizado, scraping, Playwright, Selenium, Puppeteer u otro.

3. Base de datos y almacenamiento
- Identificar si usa base de datos.
- Tipo: SQLite, PostgreSQL, MySQL, MongoDB, Redis, archivos JSON, CSV, Parquet, DuckDB, etc.
- Ubicación de la base de datos o archivos de datos.
- Tablas, colecciones o estructura principal si se puede detectar.
- Si guarda logs, histórico de operaciones, precios, señales, órdenes, usuarios o configuración.
- Riesgos de pérdida de datos al migrar.
- Recomendación de respaldo.

4. GPU / CPU / recursos
- Verificar si el proyecto usa GPU.
- Buscar uso de CUDA, PyTorch, TensorFlow, ONNX Runtime GPU, llama.cpp, Ollama, Transformers, XGBoost GPU u otra tecnología acelerada.
- Indicar si realmente requiere GPU o si puede correr solo con CPU.
- Estimar consumo probable de RAM, CPU, disco y GPU según el código y dependencias.
- Detectar si hay modelos locales pesados.

5. Integraciones externas
- Identificar exchanges, brokers, APIs financieras, proveedores de datos, Telegram, Discord, WhatsApp, correo u otros servicios conectados.
- Listar endpoints o SDKs usados sin revelar credenciales.
- Separar ambiente demo/sandbox de producción si existe.
- Indicar variables de entorno necesarias.

6. Seguridad
- Buscar archivos .env, config, keys, certificados, tokens o credenciales.
- Reportar nombres de variables sensibles sin mostrar valores.
- Revisar si hay logs que puedan guardar claves o datos sensibles.
- Revisar si el bot tiene modo paper trading / simulación / producción.
- Identificar riesgos críticos antes de migrar.
- Recomendar buenas prácticas: .env seguro, secretos en servidor, usuario sin privilegios, firewall, backups, logs, monitoreo.

7. Ejecución actual
- Detectar comandos para instalar dependencias.
- Detectar comandos para iniciar el bot.
- Detectar si requiere procesos múltiples.
- Detectar puertos usados.
- Detectar si hay frontend/backend separados.
- Detectar si usa cron, scheduler, worker, cola o ejecución continua.

8. Migración a servidor
Proponer un plan de migración con:
- Sistema operativo recomendado.
- Dependencias necesarias.
- Estructura recomendada en servidor.
- Variables de entorno necesarias.
- Base de datos recomendada.
- Dockerfile/docker-compose sugerido si aplica.
- Estrategia de backup.
- Estrategia de logs.
- Monitoreo recomendado.
- Pasos para probar primero en modo seguro/sandbox.
- Checklist antes de producción.

9. Entregables
Genera un informe en Markdown con estas secciones:

# Informe técnico del bot de inversión

## 1. Resumen ejecutivo
## 2. Arquitectura detectada
## 3. Stack tecnológico
## 4. Base de datos y almacenamiento
## 5. Uso de GPU / CPU / RAM
## 6. Integraciones externas
## 7. Variables de entorno y secretos detectados
## 8. Forma actual de ejecución
## 9. Riesgos técnicos y de seguridad
## 10. Recomendación de migración a servidor
## 11. Checklist de respaldo
## 12. Checklist de puesta en marcha segura
## 13. Comandos sugeridos de diagnóstico
## 14. Preguntas pendientes para el dueño del sistema

Además, si puedes, genera una tabla resumen como esta:

| Área | Detectado | Evidencia | Riesgo | Recomendación |
|---|---|---|---|---|

Empieza inspeccionando archivos como:
- README
- package.json
- requirements.txt
- pyproject.toml
- docker-compose.yml
- Dockerfile
- .env.example
- archivos config
- scripts de inicio
- carpetas backend, frontend, src, app, bot, services, database, prisma, migrations, models, logs y data

No hagas cambios. Solo analiza y reporta.