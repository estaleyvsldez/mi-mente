# Model Registry

Registro central en `STANLEY_HOME/router/router.db` (tabla `models`), consultable con `GET /api/v1/router/models` y `stanley router models`.

## Campos y origen de cada dato

| Campo | Contenido | Origen permitido |
|---|---|---|
| `name`, `provider`, `model_id`, `key` | Nombre, proveedor, identificador oficial, clave `proveedor/id` | Listado oficial o usuario |
| `capabilities` | `{capacidad: origen}` | `proveedor` (p. ej. `tools`/`json`/`vision` de OpenRouter), `usuario` o `medido` |
| `context_window`, `context_source` | Contexto máximo conocido | `proveedor` (Groq `context_window`, OpenRouter `context_length`, Gemini `inputTokenLimit`, Ollama `/api/show`) o `usuario` |
| `max_output_tokens` | Salida máxima conocida | `proveedor` |
| `input_modalities`, `output_modalities` | Modalidades | `proveedor` |
| `status` | `unknown` · `available` · `unavailable` · `retired` | Descubrimiento y llamadas reales |
| `pricing` | USD por Mtok de entrada y salida + `source`, `reference`, `verified_at` | `proveedor` (OpenRouter `pricing`) o `usuario` con referencia |
| `free`, `free_source` | Acceso gratuito | Precio 0 informado por el proveedor o declaración del usuario **con URL de condiciones** |
| `limits` | Peticiones por minuto y día, tokens por minuto | `usuario` (con referencia) o cabeceras del proveedor |
| `quality` | 1–5 | Solo `usuario` |
| `avg_latency_ms`, `output_tokens_per_s` | Velocidad | `medido` (media móvil de llamadas reales) |
| `calls`, `successes` | Uso y tasa de éxito | `medido` |
| `last_verified` | Última verificación | Descubrimiento o llamada real con éxito |

**No se inventan precios, límites ni capacidades.** Lo desconocido es `null` y el selector lo trata como neutro, indicándolo en el motivo. El nombre del modelo nunca se usa para deducir capacidades.

## Actualización

- **Descubrimiento** (`refresh`):
  - añade los modelos nuevos y actualiza los existentes, conservando lo medido;
  - pasa a `retired` los que ya no aparecen en el listado oficial (descontinuados).
- **Declaraciones del usuario** (`router.json` → `models`): se aplican al leer, así que cambiar la configuración actualiza el registro sin redescubrir.
  - Un modelo declarado que el proveedor no lista aparece como «declarado por el usuario (sin verificar)».
  - `disabled: true` lo excluye.
- **Uso real:** cada llamada actualiza latencia, tasa de éxito y `last_verified`. La primera respuesta correcta registra `general: medido`. Un 404 del proveedor marca el modelo `unavailable`.

## Añadir o anotar un modelo

```json
{
  "provider": "groq",
  "model_id": "<id exacto del listado oficial>",
  "capabilities": ["programming", "reasoning"],
  "quality": 4,
  "pricing": {"input_per_mtok": 0.0, "output_per_mtok": 0.0, "source": "usuario",
              "reference": "<URL de precios del proveedor>"},
  "limits": {"requests_per_minute": 30, "requests_per_day": 1000, "source": "usuario",
             "reference": "<URL de límites del proveedor>"}
}
```

Los valores del ejemplo son de forma, no datos reales: usa los publicados por el proveedor.

## Selección (resumen)

| Tarea | Capacidades principales (basta una) | Secundarias (suman) |
|---|---|---|
| programming | programming | reasoning |
| trading | trading · analysis · math | reasoning · math |
| cybersecurity | cybersecurity | analysis · reasoning · programming |
| research | research (+ ventana grande preferida) | analysis · writing |
| general | general o cualquier capacidad de texto | — |

La puntuación es 0,4 × capacidad + 0,6 × (calidad · velocidad · economía), ponderadas con los pesos del usuario:
- **Tarea compleja:** calidad × 1,5 y economía × 0,5.
- **Tarea sencilla:** calidad × 0,5 y velocidad y economía × 1,5.
- **`cheapest`, `fastest` y `most_capable`:** ordenan primero por capacidad, para no sacrificar calidad por economía.
- **`multi`:** compara varios modelos, priorizando proveedores distintos.
