Actúa como un Arquitecto Senior de Software, IA y Sistemas Distribuidos.

Tu objetivo es analizar TODO el proyecto y responder con evidencia técnica exacta cuál es la función real de la Inteligencia Artificial dentro del sistema.

NO asumas nada.

Debes basarte únicamente en el código fuente encontrado.

1. INVENTARIO DE IA

Identifica:

Todos los archivos que utilicen:
Ollama
OpenAI
Llama
Mistral
Qwen
Claude
Gemini
LangChain
LlamaIndex
Transformers
SentenceTransformers
Embeddings
RAG
Vector Database
Machine Learning
Deep Learning

Para cada hallazgo indicar:

Archivo
Ruta completa
Función encontrada
Descripción de su propósito
2. MAPA DE LLAMADAS

Determina:

¿Qué componentes llaman al servicio de IA?

Mostrar flujo completo:

Worker
↓
Backend
↓
LLM Service
↓
Ollama
↓
Respuesta

o cualquier otro flujo detectado.

Generar diagrama textual.

3. IMPACTO REAL EN EL TRADING

Responder con evidencia:

Pregunta 1

¿La IA participa directamente en decisiones de compra?

SI / NO

Si la respuesta es SI:

Mostrar:

Archivo
Función
Código involucrado
Variables utilizadas
Pregunta 2

¿La IA participa directamente en decisiones de venta?

SI / NO

Si la respuesta es SI:

Mostrar evidencia.

Pregunta 3

¿La IA genera señales de trading?

SI / NO

Si la respuesta es SI:

Mostrar:

Prompt utilizado
Entrada enviada al modelo
Salida esperada
Pregunta 4

¿La IA modifica parámetros del bot?

Ejemplos:

RSI
EMA
MACD
Stop Loss
Take Profit
Apalancamiento
Tamaño de posición

SI / NO

Mostrar evidencia.

4. QUÉ OCURRE SI APAGAMOS OLLAMA

Analiza el código y responde:

Si el servicio Ollama deja de funcionar:

¿El bot sigue operando?
¿El bot deja de operar?
¿Se desactiva alguna funcionalidad?
¿Se pierden reportes?
¿Se pierde generación de señales?
¿Se produce error fatal?

Mostrar exactamente qué módulos fallarían.

5. FRECUENCIA DE USO DEL LLM

Determinar:

¿Cada cuánto se invoca la IA?

Cada tick
Cada vela
Cada minuto
Cada hora
Bajo demanda
Solo cuando el usuario consulta

Mostrar evidencia.

6. COSTO COMPUTACIONAL

Calcular aproximadamente:

Consumo esperado de CPU
Consumo esperado de RAM
Consumo esperado de GPU

Clasificar:

Bajo
Medio
Alto
Crítico
7. DEPENDENCIA DEL NEGOCIO

Clasificar la IA en una sola categoría:

Categoría A

La IA es crítica.
Sin IA el bot no puede operar.

Categoría B

La IA mejora las decisiones.
El bot puede operar sin ella.

Categoría C

La IA solo genera explicaciones, reportes o análisis.
No afecta el trading.

Justificar técnicamente la clasificación.

8. RECOMENDACIÓN DE MIGRACIÓN

Indicar:

¿Se requiere GPU para producción?
¿Cuánta VRAM mínima se necesita?
¿Puede ejecutarse solo con CPU?
¿Puede reemplazarse Ollama por API externa?
¿Qué servidor recomiendas para producción?

Justificar con evidencia del código.

9. EVIDENCIA OBLIGATORIA

Toda conclusión debe incluir:

Archivo
Ruta
Función
Fragmento de código relevante

No entregar opiniones.

Solo conclusiones respaldadas por evidencia encontrada en el proyecto.