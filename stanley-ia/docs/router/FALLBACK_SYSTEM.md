# Sistema de fallback y cuotas

## Flujo

1. CORE (u otro origen) solicita una tarea.
2. El selector ordena los modelos compatibles.
3. Se llama al primero.
4. Si falla, el error se **clasifica** (ver [PROVIDERS.md](PROVIDERS.md)).
5. El Fallback Manager decide:
   - **`retry`**: mismo modelo, si el error es temporal, un timeout o un 429 con espera corta. Como máximo `max_retries_same_model` veces (1 por defecto), con espera acotada por `max_wait_s` (10 s).
   - **`switch`**: siguiente modelo compatible. Como máximo `max_switches` cambios (2 por defecto).
   - **`stop`**: agotados los límites o el fallback está desactivado.
6. Al cambiar, se **transfiere el contexto**:
   - objetivo, instrucciones, contexto, archivos, resultados anteriores y restricciones;
   - en «Estado de la ejecución», una nota con el modelo que falló y el motivo.
7. El contexto se adapta a la ventana del nuevo modelo.
8. La operación continúa.
9. El cambio queda en `switches` y en la auditoría (`router.fallback`).

**Nunca hay reintentos infinitos.** Como máximo: (1 + `max_retries_same_model`) × (1 + `max_switches`) llamadas por petición. Probado en `test_timeouts_retry_then_switch_and_never_loop`.

`strategy: "preferred_only"` limita el fallback a los modelos preferidos y alternativos del usuario.

## Cuotas, límites y modelos gratuitos

- **Límites conocidos:** por minuto (peticiones y tokens) y por día (peticiones, contadas en el historial real). Solo se aplican los configurados con fuente o los que informa el proveedor en cabeceras (`x-ratelimit-*`, `anthropic-ratelimit-*`). **No se suponen límites.**
- **Enfriamiento:**
  - ante un **429**, el modelo espera lo que diga `Retry-After`, o 30 s → 120 s → 600 s si no lo dice;
  - ante una **cuota o saldo agotado**, espera el **proveedor** entero (la cuota es de la cuenta): `Retry-After`, o 1 h → 6 h → 24 h;
  - si una respuesta correcta trae «0 peticiones restantes», el modelo espera hasta el reinicio indicado.
- **Recuperación automática:** al vencer el enfriamiento, el modelo o proveedor vuelve a ser elegible.
- **Cortacircuitos de salud:**
  - 3 fallos de disponibilidad seguidos → `unavailable`, durante 60 s × 2ⁿ (máximo 15 min);
  - al vencer → `degraded`, con un intento permitido;
  - si acierta → `available`.
- **Modelos gratuitos:**
  - se identifican solo con datos reales: precio 0 informado por el proveedor (p. ej. OpenRouter), modelos locales, o declaración del usuario con la URL de las condiciones;
  - `prefer_free: true` sube el peso de la economía;
  - **gratuito no significa ilimitado**: se aplican sus límites y, al agotarse, se cambia de modelo y se vuelve cuando se recupera.
- **Lo que STANLEY no hace:**
  - no rota cuentas: la configuración **rechaza** dos proveedores habilitados contra el mismo servicio;
  - no evade límites ni ignora `Retry-After`;
  - no reintenta en bucle.
