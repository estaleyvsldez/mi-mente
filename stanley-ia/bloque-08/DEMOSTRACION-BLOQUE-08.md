# Bloque 8 — Demostración real de STANLEY MODEL ROUTER

Transcripción **literal**, ejecutada el 2026-12-01 en el contenedor de desarrollo (Ubuntu 24.04, Python 3.13):
- backend real arrancado con `stanley backend serve`;
- peticiones HTTP (`curl`) a `/api/v1/router` y `/api/v1/core`;
- un **directorio de datos nuevo**.

**Qué demuestra y qué no.** STANLEY no tiene claves de ningún proveedor y la red de este entorno bloquea sus APIs. Por eso esta demostración enseña el comportamiento **real** sin proveedores conectados:
- informa con honestidad y no simula respuestas;
- rechaza claves en la configuración;
- intenta conexiones **reales** y clasifica sus fallos;
- actualiza la salud;
- protege el presupuesto y no filtra secretos.

La selección, el fallback, las cuotas, los costos y la evaluación con respuestas de proveedores se verificaron con 81 pruebas automáticas. Usan un transporte HTTP **simulado solo en pruebas** que reproduce el formato documentado de cada API. **Ningún proveedor se declara probado en real.**

Para el intento de conexión se definió una clave **falsa** (`STANLEY_GROQ_API_KEY=clave-falsa-de-demostracion`). Al final se comprueba que no aparece en ninguna respuesta, archivo ni registro.

```text
$ stanley backend serve --port 8774

$ GET /modules   (registro real de módulos)
   {'core': 'available', 'model_router': 'available', 'memory': 'not_implemented', 'mission_engine': 'not_implemented', 'computer': 'not_implemented', 'dev': 'not_implemented', 'quant': 'not_implemented', 'media': 'not_implemented', 'brain_lab': 'not_implemented', 'cyber': 'available'}

$ GET /router/status
   proveedores compatibles: ['anthropic', 'deepseek', 'gemini', 'groq', 'ollama', 'openai', 'openrouter']
   utilizables: [] · modelos registrados: 0
   capacidades disponibles: []
   presupuesto: 1.0 USD/día, 10.0 USD/mes · on_limit=stop · unknown_price=block

$ POST /router/complete  {"prompt": "Hola"}
  HTTP 503
   status: failed · No hay ningún proveedor utilizable: habilita uno en la configuración y define su clave (o arranca Ollama). No se simula ninguna respuesta.

$ POST /core/instructions  «Dime cómo va la plataforma, porfa»  (CORE consulta al router)
   misión: NEEDS_CLARIFICATION
   decisión model: reglas deterministas — No hay ningún proveedor conectado con la capacidad 'analysis' (el Model Router no tiene modelos utilizables co
   decisión interpretation: ninguno — Fuente: rules; objetivos detectados: 0; módulos no disponibles: ninguno; acciones sensibles: ninguna

$ PUT /router/config   con una CLAVE dentro (debe rechazarse)
  HTTP 422
   validation_error · providers.groq.api_key_env: Value error, api_key_env es el NOMBRE de una variable de entorno STANLEY_* (p. ej. STANLEY_GROQ_API_KEY), nunca la clave

$ PUT /router/config   habilitar groq (clave falsa en el entorno) y ollama (local)
  HTTP 200

$ POST /router/models/refresh   (conexión REAL a las APIs; sin tokens)
   groq: ok=False · provider_down · No se pudo conectar: Tunnel connection failed: 403 Forbidden (agent proxy: no rule or network setting allows this host)
   ollama: ok=False · provider_down · No se pudo conectar: [Errno 111] Connection refused

$ GET /router/health
   groq: degraded · fallos seguidos=1
   ollama: degraded · fallos seguidos=1

$ POST /router/complete  {"prompt": "Hola"}   (con proveedores habilitados pero inalcanzables)
  HTTP 503
   status: failed · No hay modelos registrados: el descubrimiento no se ha ejecutado o falló (ver /router/health). No se simula ninguna respuesta.

$ POST /router/budget/approve  approved_by=ai
  HTTP 403
   forbidden · Una IA no puede ampliar el presupuesto
$ POST /router/budget/approve  approved_by=Stanley
   {"period": "2026-12-01", "extra_usd": 5.0, "approved_by": "Stanley"}
   restante hoy: 6.0 USD · ampliaciones: {'2026-12-01': 5.0}

$ GET /router/usage
   {"period": "todo", "total": {"requests": 0}, "by_provider": [], "by_model": []}

$ ¿Aparece la clave en algún sitio? (respuestas de la API, router.json, router.db, auditoría)
  apariciones: 0
```

| Comprobación | Resultado real |
|---|---|
| `model_router` en el registro de módulos | `available` (contrato `ModelRouter`) |
| Sin proveedores: ¿inventa una respuesta? | No: HTTP 503 «No se simula ninguna respuesta» |
| CORE ante una frase que no entiende | Consulta al router, que no tiene modelos con `analysis`: **reglas deterministas** y pide aclaración |
| Clave escrita en la configuración | Rechazada (422) |
| Conexión real a Groq desde este entorno | `provider_down`: el proxy del entorno bloquea el host |
| Conexión real a Ollama local | `provider_down`: no está instalado (conexión rechazada) |
| Salud tras los fallos | `degraded` (1 fallo); con 3 seguidos pasaría a `unavailable` (cortacircuitos, probado) |
| Ampliar el presupuesto como IA | 403 |
| Ampliarlo como persona | Aprobado y auditado (5 USD solo para hoy) |
| ¿La clave aparece en la API, `router.json`, `router.db` o la auditoría? | **0 apariciones** |
