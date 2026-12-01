# Bloque 8 — STANLEY MODEL ROUTER · Informe final

**Versión:** STANLEY 0.7.0 · **Fecha:** 2026-12-01 · **Entorno de prueba:** contenedor Ubuntu 24.04 en la nube, Python 3.12 y 3.13. **No probado todavía en el Dell Latitude 5420.**

**Criterio de finalización.** El router puede:
- seleccionar modelos compatibles;
- comunicarse con proveedores configurados mediante adaptadores a sus APIs oficiales;
- detectar fallos;
- ejecutar un fallback controlado;
- registrar el consumo.

Todo está probado con 81 pruebas automáticas y una demostración HTTP real ([DEMOSTRACION-BLOQUE-08.md](DEMOSTRACION-BLOQUE-08.md)).

**Límite honesto: hoy no hay ningún proveedor realmente conectado.** STANLEY no tiene claves, la red de este entorno bloquea las APIs y Ollama no está instalado. La comunicación con cada proveedor está verificada contra el formato documentado de su API (transporte simulado **solo en pruebas**), **no contra el servicio real**. Por eso **ningún proveedor se declara terminado**.

---

## 1. Arquitectura implementada

Es el paquete `stanley.router`: 12 componentes independientes, cada uno en su módulo, más la transferencia de contexto, los adaptadores y el transporte. Detalle y diagrama: [docs/router/MODEL_ROUTER.md](../docs/router/MODEL_ROUTER.md).

- Model Registry · Provider Manager · Model Selector · Routing Engine
- Fallback Manager · Rate Limit Manager · Token Usage Tracker · Cost Manager
- Health Monitor · Capability Analyzer · Model Response Evaluator · Provider Configuration Manager

**Integración:**
- con el núcleo: auditoría, permisos de archivos 0600/0700 y `.env`;
- con CORE: `RouterModelProvider`;
- con el backend: `/api/v1/router` y el registro de módulos;
- con la CLI: `stanley router …`.

**Sin dependencias nuevas:** HTTP con la biblioteca estándar.

**Contratos:**
- `ModelRouter` **no cambia**;
- en CORE, `ModelRequest`/`ModelResponse` se amplían de forma **aditiva**.

## 2. Proveedores compatibles

| Proveedor | Adaptador (API oficial) |
|---|---|
| OpenAI | Chat Completions (`max_completion_tokens`) |
| Anthropic | Messages (`x-api-key`, `anthropic-version`) |
| Google Gemini | `generateContent` (`x-goog-api-key`) |
| DeepSeek, Groq, OpenRouter | Compatible con OpenAI |
| Ollama | `/api/chat`, `/api/tags`, `/api/show` (local) |
| Otros | Compatibles con una API existente: solo configuración. API nueva: un adaptador registrado, sin tocar el núcleo |

Ver [PROVIDERS.md](../docs/router/PROVIDERS.md).

## 3. Proveedores realmente conectados

**Ninguno.**

| Proveedor | Intento real | Resultado |
|---|---|---|
| Groq (clave falsa, solo para probar la red) | `GET /models` | `provider_down`: el proxy del entorno bloquea el host |
| Ollama | `GET /api/tags` | `provider_down`: no instalado (conexión rechazada) |
| OpenAI, Anthropic, Gemini, DeepSeek, OpenRouter | — | Sin clave: no se intentó |

Para conectarlos hace falta:
1. una clave del usuario en `.env` (`STANLEY_*_API_KEY`);
2. habilitar el proveedor en la configuración;
3. tener red hacia el proveedor (en el Dell, la habitual).

## 4. Modelos registrados

**0.** El registro **no trae un catálogo inventado**: se llena con el listado oficial de cada proveedor al descubrirlos (`stanley router refresh`), o con modelos que declare el usuario con fuente.

Cada modelo guarda:
- nombre, proveedor e identificador oficial;
- capacidades con su origen;
- contexto máximo y modalidades;
- estado;
- precio con fuente y fecha;
- límites;
- velocidad y tasa de éxito medidas;
- fecha de última verificación.

Ver [MODEL_REGISTRY.md](../docs/router/MODEL_REGISTRY.md).

## 5. Sistema de selección

1. **Filtros con motivo:**
   - proveedor habilitado y con clave, y sano;
   - modelo no retirado;
   - sin enfriamiento;
   - contexto sensible solo a proveedores autorizados o locales;
   - ventana suficiente;
   - precio conocido, según la política;
   - visión si hace falta.
2. **Puntuación con datos reales:** capacidad declarada o medida (nunca por el nombre), calidad declarada y tasa de éxito, latencia medida y precio.
3. **Prioridades:** los pesos de calidad, velocidad y economía los configura el usuario. Una tarea compleja sube la calidad; una sencilla, la velocidad y la economía.
4. **Estrategias:** recomendado, específico, más barato compatible, más rápido compatible, mayor capacidad y multimodelo. En las tres «compatibles» la capacidad es el primer criterio.

Las tareas del enunciado (programación, trading, ciberseguridad, investigación, sencillas y complejas) tienen perfiles propios y están probadas.

## 6. Sistema de fallback

- **Clasificación de errores:** rate limit, cuota o saldo agotado, autenticación, error temporal, caída, timeout, modelo inexistente o descontinuado, contexto excedido, respuesta incompatible y petición rechazada.
- **Decisión:**
  - reintento acotado (1 por defecto; espera ≤ 10 s, respetando `Retry-After`);
  - o cambio de modelo (como máximo 2);
  - o parada.
- **Al cambiar de modelo:** se transfiere el contexto, se adapta a la nueva ventana y se registra en el resultado y en la auditoría.
- **Nunca hay bucles:** como máximo (1 + reintentos) × (1 + cambios) llamadas. Probado.

Ver [FALLBACK_SYSTEM.md](../docs/router/FALLBACK_SYSTEM.md).

## 7. Gestión de cuotas

- Solo se aplican **límites conocidos**: configurados con fuente, o informados por el proveedor en cabeceras.
- **Enfriamiento:**
  - por modelo ante un 429;
  - por **proveedor** ante cuota o saldo agotado (es de la cuenta).
- Se respeta `Retry-After`, o la espera crece: 30 s → 10 min, y 1 h → 24 h para cuotas.
- **Recuperación automática** al vencer el enfriamiento, y cortacircuitos de salud.
- **Modelos gratuitos:**
  - solo con datos reales: precio 0 informado, modelos locales, o declaración del usuario con URL de condiciones;
  - **gratuito ≠ ilimitado**;
  - al agotarse se cambia de modelo y se vuelve después.
- **Sin evasión:** la configuración rechaza varias cuentas del mismo servicio.

## 8. Gestión de costos

- **Por cada llamada:**
  - tokens de entrada y salida (informados o estimados);
  - latencia y estado;
  - costo `real` (informado por el proveedor), `estimado` (con precio con fuente), `gratuito`, `local` o `desconocido` (nunca inventado).
- **Agregados:** por proveedor, por modelo, por día y por mes, con historial.
- **Presupuestos:**
  - diario y mensual (1 y 10 USD por defecto), comprobados **antes** de cada llamada con el costo máximo posible;
  - `stop` prueba otro modelo más barato o gratuito, o se detiene; `ask` deja la petición pendiente (202);
  - solo una persona puede ampliar el presupuesto: una IA recibe 403.

Ver [COST_MANAGEMENT.md](../docs/router/COST_MANAGEMENT.md).

## 9. Transferencia de contexto

`ContextPacket` reúne:
- objetivo, instrucciones y contexto relevante;
- archivos y resultados anteriores;
- estado de ejecución;
- restricciones y formato esperado.

**Se adapta a la ventana de cada modelo:**
- recorta primero los resultados antiguos, luego los archivos y el contexto, e informa de qué recortó;
- **nunca** recorta el objetivo, las instrucciones, las restricciones ni el formato.

**Al cambiar de proveedor** añade el estado y el motivo del cambio.

**Datos sensibles:**
- los secretos reconocibles se eliminan **siempre** antes de enviar;
- un contexto sensible solo va a proveedores autorizados (`allow_sensitive`) o locales.

## 10. Pruebas ejecutadas

- **81 pruebas nuevas**, en `tests/router/` y `tests/backend/test_model_router_api.py`:
  - configuración y seguridad (claves fuera de la configuración, solo `STANLEY_*`, sin secretos en registros, varias cuentas rechazadas, archivos 0600);
  - formato de los 4 adaptadores y clasificación de 11 tipos de error HTTP y 2 de transporte;
  - registro, retirada y datos medidos;
  - analizador, selección y estrategias;
  - fallback (cuota, autenticación, 404, caída, conexión, respuesta incompatible, timeouts con límite, fallback desactivado);
  - cortacircuitos y recuperación, enfriamiento, límites conocidos;
  - presupuesto `stop`/`ask` con aprobación humana;
  - multimodelo, contrato, contexto sensible;
  - contexto y evaluador;
  - API e integración con CORE;
  - transporte real contra un servidor HTTP local.
- **Suite completa:** 353 pruebas, cobertura del 93 %; mypy estricto y ruff sin errores.
- **Demostración HTTP real** con el backend en marcha.
- **Proveedores simulados:** solo en `tests/` (`SimulatedHttp_SOLO_PRUEBAS`).
- **Sin pruebas reales con proveedores:** no hay credenciales autorizadas.

## 11. Resultados

| Verificación | Resultado |
|---|---|
| Selección, fallback, cuotas, costos y evaluación (con el formato oficial de cada API) | Correctos en las pruebas |
| CORE consulta al router y recibe modelo, motivo, costo y cambios | Correcto (prueba de integración) |
| CORE sin modelos utilizables | Sigue con reglas y lo declara (demostración real) |
| Router sin proveedores | 503 «No se simula ninguna respuesta» (real) |
| Conexiones reales desde este entorno | Bloqueadas por la red: clasificadas `provider_down` y salud actualizada (real) |
| Clave en la configuración | Rechazada, 422 (real) |
| La clave aparece en la API, los archivos o la auditoría | 0 apariciones (real) |
| Ampliar el presupuesto como IA | 403 (real) |

**CI (GitHub Actions `stanley-ci`):**
- La ejecución 46564373024 detectó un fallo **solo en Windows**: al conectar a un puerto cerrado, Windows reintenta unos 2 s antes de rechazar, y la prueba usaba ese mismo límite. Se amplió el margen de la prueba; el comportamiento del router era correcto en ambos casos.
- La ejecución 46565094593 terminó **7/7 en verde**: calidad en Ubuntu y Windows con Python 3.12 y 3.13 (353 pruebas en Ubuntu; 349 + 4 omitidas propias de POSIX en Windows), seguridad (pip-audit + detect-secrets) e instalación.

**Fallos encontrados y corregidos durante el bloque:**
- la economía puntuaba igual un modelo gratuito y el de pago más barato;
- un modelo de chat sin capacidades declaradas no contaba para tareas generales;
- un enfriamiento informado por cabecera escalaba las esperas como si fuera un fallo;
- la comparación multimodelo no pedía revisión en tareas importantes.

## 12. Problemas pendientes

1. **0 proveedores realmente conectados y 0 modelos registrados.** Falta una prueba real con credenciales autorizadas de al menos un proveedor. Lo más sencillo en el Dell es **Ollama** (local, sin costo ni claves) o un proveedor con plan gratuito.
2. Los precios, límites y capacidades de los proveedores que no los publican en su API los debe declarar el usuario con fuente. No se incluyen valores por defecto para no inventarlos.
3. **Tokens estimados:** con aproximadamente 4 caracteres por token cuando el proveedor no los informa. Es una aproximación y se marca así.
4. **Aprobaciones del presupuesto:** viven en memoria y la identidad de quien aprueba es un campo de la API local. Falta autenticación (interfaz, Bloque 6).
5. **Claves:** en `.env` en texto plano. El almacén del sistema (`keyring` / Credential Manager) no se añadió para no introducir dependencias sin evaluarlas.
6. **Sin streaming:** las respuestas llegan completas.
7. **Herramientas en modelos:** a propósito, los modelos no reciben herramientas.
8. **Datos que las APIs no publican:** OpenAI y DeepSeek no informan contexto ni precio en su listado, así que los modelos quedan con «precio desconocido». Con la política por defecto (`unknown_price: block`) no se usan hasta declarar su precio.
9. Sin probar en el Dell (Windows): solo lo cubre la CI de Windows.
10. Siguen pendientes las etapas E2–E8 del Bloque 3, el diagnóstico real del Bloque 1 y el frontend (Bloque 6).

**No se ha empezado el Bloque 9.**
