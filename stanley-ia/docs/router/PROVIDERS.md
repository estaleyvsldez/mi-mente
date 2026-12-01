# Proveedores de IA

## Compatibles (adaptadores a las APIs oficiales)

| Proveedor | Tipo de adaptador | URL base oficial | Variable de la clave | Estado aquí |
|---|---|---|---|---|
| OpenAI | `openai_compatible` (`max_completion_tokens`) | `https://api.openai.com/v1` | `STANLEY_OPENAI_API_KEY` | Sin clave · no probado en real |
| Anthropic | `anthropic` (Messages API, `anthropic-version: 2023-06-01`) | `https://api.anthropic.com/v1` | `STANLEY_ANTHROPIC_API_KEY` | Sin clave · no probado en real |
| Google Gemini | `gemini` (`generateContent`, `x-goog-api-key`) | `https://generativelanguage.googleapis.com/v1beta` | `STANLEY_GEMINI_API_KEY` | Sin clave · no probado en real |
| DeepSeek | `openai_compatible` | `https://api.deepseek.com` | `STANLEY_DEEPSEEK_API_KEY` | Sin clave · no probado en real |
| Groq | `openai_compatible` | `https://api.groq.com/openai/v1` | `STANLEY_GROQ_API_KEY` | Sin clave · intento real bloqueado por la red del entorno |
| OpenRouter | `openai_compatible` | `https://openrouter.ai/api/v1` | `STANLEY_OPENROUTER_API_KEY` | Sin clave · no probado en real |
| Ollama (local) | `ollama` (`/api/chat`, `/api/tags`, `/api/show`) | `http://127.0.0.1:11434` | — (local) | No instalado en este entorno: conexión rechazada (real) |

**«No probado en real»** significa que se verificó con pruebas automáticas que reproducen el formato documentado de cada API (transporte simulado, **solo en pruebas**), pero **no** contra el servicio real. Ningún proveedor se declara terminado sin una prueba real con credenciales autorizadas.

## Conectar un proveedor (sin tocar código)

1. Crea una cuenta con el proveedor y una clave, aceptando sus condiciones.
2. Pon la clave en `.env`: `STANLEY_GROQ_API_KEY=...`. El archivo está fuera de Git, con permisos 0600 recomendados.
3. Habilítalo:
   - en `STANLEY_HOME/router/router.json` (`"enabled": true`),
   - o con `GET`/`PUT /api/v1/router/config`.
4. Descubre los modelos: `stanley router refresh`, o `POST /api/v1/router/models/refresh`. Usa el listado oficial y **no consume tokens**.
5. Declara lo que el listado no informa, **con fuente**, en `models`:
   - capacidades;
   - calidad (1–5);
   - precio (`pricing`, con `source: "usuario"` y `reference`);
   - límites;
   - plan gratuito (`free` + `free_terms_url`).
6. Prueba: `stanley router ask "hola"` (consume tokens). Revisa `stanley router usage`.

### Ollama (local, sin costo, sin enviar datos fuera del equipo)

En el Dell (16 GB, sin GPU CUDA):
1. Instala Ollama desde su web oficial.
2. Descarga un modelo pequeño (p. ej. de 1–4 B parámetros): `ollama pull <modelo>`.
3. Habilita `ollama` y ejecuta `stanley router refresh`.

El contexto máximo se lee del propio modelo (`/api/show`). Recomendación por el historial de sobrecalentamiento: modelos pequeños y pocas peticiones simultáneas.

## Añadir un proveedor nuevo

- **Compatible con una API existente** (p. ej. otro servicio con la API de OpenAI Chat Completions): añade una entrada en `providers` con `kind: "openai_compatible"`, su `base_url` oficial (https) y, en `api_key_env`, el nombre de la variable `STANLEY_<NOMBRE>_API_KEY`. No hace falta código.
- **Con una API propia**: crea un adaptador que implemente `ProviderAdapter`:
  - `list_models()`, `complete()` y `health()`, normalmente heredando de `HttpAdapter`;
  - debe clasificar errores con `classify()`.

  Regístralo y cubre su formato con pruebas:

```python
from stanley.router.providers import register_adapter_kind
from stanley.router.providers.base import HttpAdapter


class MiProveedorAdapter(HttpAdapter):
    def list_models(self): ...
    def complete(self, request): ...


register_adapter_kind("mi_api", MiProveedorAdapter)
```

## Embeddings (Bloque 9)

`ModelRouter.embed(textos, "proveedor/id")` da vectores a STANLEY MEMORY si se configura `external_embedding_model`:
- APIs compatibles con OpenAI: `POST /embeddings`;
- Gemini: `batchEmbedContents`;
- Ollama: `POST /api/embed`.

Anthropic no ofrece embeddings. El consumo se registra con origen `memory`. Sin modelo configurado o si falla, la memoria usa su vector local.

## Clasificación de errores

| Señal del proveedor | Tipo | Acción por defecto |
|---|---|---|
| 429 | `rate_limit` | Reintento si `Retry-After` ≤ `max_wait_s`; si no, enfriamiento y cambio de modelo |
| 429 con *quota/insufficient_quota/credit/per day*, 402 | `quota_exhausted` | Enfriamiento **del proveedor** (cuota de la cuenta) y cambio de modelo |
| 401, 403, «API key not valid» | `auth` | Proveedor en `auth_error`; cambio de modelo |
| 404, `model_not_found` | `model_not_found` | Modelo `unavailable`; cambio de modelo |
| 413, `context_length` | `context_too_long` | Cambio a un modelo con más ventana |
| 503, conexión rechazada | `provider_down` | Cortacircuitos; cambio de modelo |
| 5xx, 529 | `temporary` | Reintento acotado; luego cambio de modelo |
| Tiempo agotado | `timeout` | Reintento acotado; luego cambio de modelo |
| Respuesta sin el formato esperado | `incompatible_response` | Cambio de modelo |
| Otro 4xx | `bad_request` | Cambio de modelo (otra API puede aceptarla) |

**Nota:** detrás de un proxy, la negativa del proxy llega como error de conexión y se clasifica `provider_down`. Así ocurrió en el intento real de este entorno.
