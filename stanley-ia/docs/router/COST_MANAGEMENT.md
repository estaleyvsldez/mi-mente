# Gestión de costos y consumo

## Qué se registra (tabla `usage`, sin contenido)

Por cada llamada se registra:
- fecha, petición, proveedor, modelo, origen (`core`, `api`, `cli`), estado y tipo de error;
- **tokens de entrada y de salida**, con su origen:
  - `informado`: los devuelve el proveedor;
  - `estimado`: aproximadamente 4 caracteres por token, cuando no los devuelve;
- latencia;
- **costo**, con su tipo:

| `cost_kind` | Significado |
|---|---|
| `real` | Importe informado por el proveedor en la respuesta (p. ej. `usage.cost` de OpenRouter) |
| `estimado` | Tokens × precio conocido (del proveedor o declarado por el usuario con fuente) |
| `gratuito` | Precio 0 informado o declarado con condiciones |
| `local` | Ollama: sin costo de API (sí consume tu equipo) |
| `desconocido` | No hay precio: **no se inventa** y no suma al gastado |

**Consultas:**
- `GET /api/v1/router/usage` (`?day=AAAA-MM-DD`, `?month=AAAA-MM`): totales, por proveedor y por modelo, separando costo real y estimado, peticiones gratuitas, de costo desconocido y con tokens estimados;
- `/usage/history`: historial de llamadas;
- `stanley router usage`.

## Presupuestos

| Opción | Por defecto | Efecto |
|---|---|---|
| `budget.daily_usd` | 1,0 | Límite diario (real + estimado). `null` = sin límite |
| `budget.monthly_usd` | 10,0 | Límite mensual |
| `budget.on_limit` | `stop` | `stop`: no se llama al modelo (se prueba otro compatible y más barato o gratuito). `ask`: la petición queda `needs_approval` (HTTP 202) |
| `budget.unknown_price` | `block` | `block`: modelos sin precio conocido no se usan (salvo locales o gratuitos con fuente). `allow`: se usan y su costo queda `desconocido` |

- **Antes de cada llamada** se comprueba el **costo máximo posible**: entrada estimada + `max_tokens` de salida, al precio conocido.
- **Ampliación:** `POST /api/v1/router/budget/approve`:
  - solo una persona (una IA recibe **403**);
  - como máximo 100 USD;
  - solo para el día o mes en curso, y queda en la auditoría.

## Límites

- Los importes **estimados** dependen de que el precio registrado esté al día: revisa `pricing.verified_at` y `reference`.
- El costo **real** lo determina siempre la factura del proveedor.
- Una ampliación aprobada vive en memoria: se pierde al reiniciar el backend (fallo seguro).
